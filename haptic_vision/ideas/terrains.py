"""Idea 45: the ball from idea 44, rolling over different kinds of ground.

A ground is felt in three ways: what crunches under the ball, what it runs over at
regular distances, and how the ball behaves on it (how soon it slows, how it bounces).
"""

import math
from dataclasses import dataclass

import numpy

from ..textures import GRAVEL, SAND, Ground
from .base import perform, tap
from .juggling import Juggle
from .ropes import GRIT_EVERY, grit


@dataclass(frozen=True)
class Terrain:
    name: str
    drag: float  # how soon the ball slows; a hard tray is 0.45
    bounce: float  # times the normal bounce
    body: float  # strength of the ball's own rolling tone
    loose: Ground | None = None  # grains under the ball
    loose_strength: float = 0.0
    every: float = 0.0  # turns of the ball between the things it runs over
    knock: tuple = ()  # (Hz, fade, strength) of each of them
    uneven: float = 0.0  # how irregular their strength is
    bubbles: float = 0.0  # soft low pops a second at full speed


BLADES = Ground((150.0, 330.0), (0.002, 0.005), 260, 0, 0, 0)
FROST = Ground((300.0, 420.0), (0.001, 0.003), 45, 0, 0, 0)
DROPS = Ground((190.0, 420.0), (0.012, 0.030), 55, 0, 0, 0)

TERRAINS = (
    Terrain("gravel", 0.9, 0.6, 0.35, GRAVEL, 1.0, every=0.23, knock=(88, 0.018, 0.5), uneven=0.9),
    Terrain("wooden boards", 0.4, 1.1, 0.6, every=0.5, knock=(125, 0.026, 0.95), uneven=0.15),
    Terrain("sand", 1.5, 0.3, 0.15, SAND, 0.6),
    Terrain("metal grating", 0.35, 1.25, 0.3, every=0.085, knock=(315, 0.014, 0.7), uneven=0.1),
    Terrain("grass", 1.0, 0.7, 0.25, BLADES, 0.4, every=0.6, knock=(80, 0.03, 0.3), uneven=0.8),
    Terrain("ice", 0.06, 1.0, 0.12, FROST, 0.4),
    Terrain("mud", 2.2, 0.12, 0.5, bubbles=9.0),
    Terrain("a puddle", 1.2, 0.35, 0.2, DROPS, 0.7, bubbles=3.0),
)


class Rolling(Juggle):
    number, name = 45, "terrain"
    summary = "The same ball on eight grounds: gravel, boards, sand, metal grating, grass, ice, mud and a puddle."
    how = (
        "Lean to roll it, flick up to toss it, and feel the ground change by itself. "
        "Left and right on the D-pad choose a ground, and then it stays."
    )
    settings = {
        "play_seconds": (72.0, 10, 170, "how long it lasts"),
        "ground_seconds": (9.0, 3, 60, "how long each ground lasts"),
        "texture": (0.8, 0, 1, "strength of the ground"),
        **{name: entry for name, entry in Juggle.settings.items() if name != "play_seconds"},
    }

    def begin(self, player, out):
        self.which, self.chosen, self.next_grit, self.over = 0, False, 0.0, 0.0
        self.next_ground = player.now + self.config["ground_seconds"]
        super().begin(player, out)
        out.say(self.ground.name)

    @property
    def ground(self) -> Terrain:
        return TERRAINS[self.which]

    @property
    def drag(self) -> float:
        return self.ground.drag

    @property
    def bounce(self) -> float:
        return min(0.9, self.config["bounce"] * self.ground.bounce)

    @property
    def body(self) -> float:
        return self.ground.body

    def change(self, way: int, out):
        self.which = (self.which + way) % len(TERRAINS)
        self.over = self.turned
        out.say(self.ground.name)

    def step(self, player, out):
        way = ("right" in player.pressed) - ("left" in player.pressed)
        if way:
            self.chosen = True
            self.change(way, out)
        elif not self.chosen and player.now >= self.next_ground and player.now < self.ends:
            self.next_ground += self.config["ground_seconds"]
            self.change(1, out)
        return super().step(player, out)

    def roll(self, player, out):
        super().roll(player, out)
        if self.lands is not None or not self.config["texture"]:  # just tossed
            return
        fast, level = min(1.0, abs(self.speed) / 2), self.config["texture"]
        if fast < 0.02:
            return
        ground, random = self.ground, self.random
        if ground.every and abs(self.turned - self.over) >= ground.every:
            self.over = self.turned
            hz, fade, strength = ground.knock
            strength *= level * (0.35 + 0.65 * fast) * (1 - ground.uneven * float(random.random()))
            bump = tap(hz * float(random.uniform(0.95, 1.05)), fade, max(0.02, strength), self.side)
            out.play(bump, 0.3 * bump)
        if player.now >= self.next_grit:
            self.next_grit = player.now + GRIT_EVERY
            if ground.loose:
                rough = grit(random, ground.loose, fast, level * ground.loose_strength * min(1.0, 5 * fast), self.side, tail=0.06)
                out.play(rough, 0.3 * rough)
            if random.random() < ground.bubbles * (0.3 + 0.7 * fast) * GRIT_EVERY:  # it lets go with a soft pop
                self.pop(out, level * (0.4 + 0.6 * fast))

    def pop(self, out, strength: float):
        low = float(self.random.uniform(70, 110))
        soft = tap(low, 0.035, 0.8 * strength, self.side)
        out.play(soft, 0.3 * soft)

    def landed_on(self, out, height: float):
        """What the ground adds when the ball hits it."""
        ground, level = self.ground, self.config["texture"]
        if not level:
            return
        if ground.loose:
            spray = grit(self.random, ground.loose, 1.0, 1.5 * level * ground.loose_strength * (0.3 + 0.7 * height), self.side, 0.09, 0.1)
            out.play(spray, 0.3 * spray)
        if ground.knock and ground.uneven < 0.5:  # something solid rings
            hz, fade, strength = ground.knock
            ring = tap(hz, 2.5 * fade, level * strength * (0.3 + 0.7 * height), self.side)
            out.play(ring, 0.3 * ring)
        if ground.bubbles:
            self.pop(out, level * (0.5 + 0.5 * height))


def show(volume: float, seconds_each: float = 4.5, seed: int = 9):
    """The ball rolling from hand to hand over every ground, dropped once on each."""
    config = {name: entry[0] for name, entry in Rolling.settings.items()}
    config |= {"ground_seconds": seconds_each, "play_seconds": seconds_each * len(TERRAINS), "slope": 1.6}
    idea = Rolling(config, numpy.random.default_rng(seed))

    def drive(player):
        player.lean = 34 * math.copysign(1, -idea.at) if abs(idea.at) > 0.75 else (player.lean or 34)
        since = player.now % seconds_each
        player.nose_speed = 130.0 if 0.3 < since < 0.36 and player.now > seconds_each else 0.0

    return perform(idea, drive, volume)


IDEAS = [Rolling]
