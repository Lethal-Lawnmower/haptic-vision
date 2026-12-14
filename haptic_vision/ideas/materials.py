"""Ideas 46 to 50: stiff, springy, loose and wobbly things that answer to the hands.

Nothing here is a recording. Each thing is a small simulation that is pushed by the
trigger and shaken by the controller's own movement, so it is only felt when it is moved.
"""

import math
from dataclasses import dataclass

import numpy

from .. import triggers
from ..feel import SAMPLE_RATE as RATE
from .base import LEFT, MIDDLE, OFF, RIGHT, Idea, chime, joined, rest, tap

FLICK = 220.0  # degrees a second; a flick this fast swings a normal spring all the way
SUBSTEP = 0.001


class Showcase(Idea):
    """Several kinds of one thing, one after another. D-pad left and right choose, and then it stays."""

    kinds: tuple = ()
    settings = {
        "kind_seconds": (12.0, 4, 60, "how long each kind lasts"),
        "strength": (0.9, 0.1, 1, "strength of the effect"),
    }

    def begin(self, player, out):
        self.which, self.chosen = 0, False
        self.lean, self.pull = player.lean, player.pull
        self.swing = (0.0, 0.0)  # degrees a second to the right and upward
        self.change(player, out)

    @property
    def kind(self):
        return self.kinds[self.which]

    def change(self, player, out):
        self.until = player.now + self.config["kind_seconds"]
        out.drone(100, 0)
        out.lock(OFF)
        out.say(self.kind.name)
        self.start(player, out)

    def step(self, player, out):
        way = ("right" in player.pressed) - ("left" in player.pressed)
        if way:
            self.chosen = True
            self.which = (self.which + way) % len(self.kinds)
            self.change(player, out)
        elif not self.chosen and player.now >= self.until:
            if self.which == len(self.kinds) - 1:
                out.drone(100, 0)
                out.lock(OFF)
                out.play(*chime())
                return True
            self.which += 1
            self.change(player, out)
        leaning = (player.lean - self.lean) / player.step if player.step else 0.0
        swing = (player.turn_speed + leaning, player.nose_speed)
        shove = (swing[0] - self.swing[0], swing[1] - self.swing[1])
        self.move(player, out, shove)
        self.lean, self.pull, self.swing = player.lean, player.pull, swing
        return False

    def start(self, player, out):
        pass

    def move(self, player, out, shove):
        """One moment. shove: how much faster the controller got, to the right and upward."""
        raise NotImplementedError

    def tap(self, out, hz, fade, strength, where=MIDDLE):
        strength *= self.config["strength"]
        if strength > 0.02:
            felt = tap(hz, fade, min(1.0, strength), where)
            out.play(felt, 0.25 * felt)


# --- 46: one spring, many materials ---------------------------------------------------


@dataclass(frozen=True)
class Material:
    name: str
    swings: float  # a second, when it swings freely
    damping: float  # 0 swings for ever, 1 does not swing at all
    hz: float  # its tone at rest
    stretch: float  # octaves the tone climbs (below 0: sags) when fully squeezed or swung
    give: float  # how far the same flick moves it
    resist: tuple  # the trigger, zone by zone
    coils: int = 0  # ticks along the squeeze
    coil: tuple = (320, 0.004, 0.5)  # Hz, fade, strength of each
    slap: tuple | None = None  # (Hz, fade) when it hits its end


MATERIALS = (
    Material("steel rod", 16, 0.10, 270, 0.05, 0.5, (0, 8, 8, 8, 8, 8, 8, 8, 8, 8), slap=(330, 0.06)),
    Material("hard rubber", 8, 0.30, 105, 0.5, 0.9, (1, 2, 3, 4, 5, 6, 7, 8, 8, 8), slap=(95, 0.03)),
    Material("coil spring", 5.5, 0.05, 140, 0.9, 1.1, (1, 1, 2, 2, 3, 3, 4, 4, 5, 6), coils=9, slap=(300, 0.02)),
    Material("jelly", 3.2, 0.08, 78, -0.35, 1.5, (0, 0, 1, 1, 1, 1, 1, 2, 2, 3), slap=(70, 0.06)),
    Material("floppy ruler", 10, 0.035, 95, -0.5, 1.4, (0, 1, 1, 2, 2, 2, 3, 3, 3, 4), coils=0, slap=(180, 0.012)),
)


class Spring(Showcase):
    number, name = 46, "spring"
    summary = "One simulated spring as five materials: steel rod, hard rubber, coil spring, jelly and a floppy ruler."
    how = "Squeeze a trigger and let go quickly, or flick the controller. It swings, overshoots and settles."
    kinds = MATERIALS

    def begin(self, player, out):
        out.hum.quick = 0.7  # follow fast swings
        super().begin(player, out)

    def start(self, player, out):
        self.side = self.side_speed = 0.0  # where the weight is, -1 left to 1 right
        self.down, self.down_speed = player.pull, 0.0  # and how far it is squeezed
        self.coil = self.ended = None
        out.lock(triggers.resistance(self.kind.resist))

    def move(self, player, out, shove):
        kind = self.kind
        quick = 2 * math.pi * kind.swings
        push = kind.give * quick / FLICK
        self.side_speed -= push * shove[0]  # it lags behind the hands
        self.down_speed += push * shove[1]
        for _ in range(max(1, round(player.step / SUBSTEP))) if player.step else ():
            for axis, goal in (("side", 0.0), ("down", player.pull)):
                at, speed = getattr(self, axis), getattr(self, axis + "_speed")
                speed += (quick**2 * (goal - at) - 2 * kind.damping * quick * speed) * SUBSTEP
                setattr(self, axis + "_speed", speed)
                setattr(self, axis, at + speed * SUBSTEP)
        hit = max(abs(self.side), abs(self.down - player.pull))
        self.keep_inside(player)
        if kind.slap and hit > 1 and self.ended is None:
            self.tap(out, *kind.slap, 0.8, RIGHT if self.side > 0.9 else LEFT if self.side < -0.9 else MIDDLE)
        self.ended = True if hit > 1 else None if hit < 0.8 else self.ended
        off = self.down - player.pull
        energy = math.hypot(self.side, self.side_speed / quick, off, self.down_speed / quick)
        bend = max(-1.0, min(1.0, off + self.side))
        strength = 0.0 if energy < 0.08 else min(1.0, 1.3 * energy**0.8) * (0.45 + 0.55 * min(1.0, abs(bend) / energy))
        squeezed = max(-0.5, min(1.5, player.pull + 0.8 * off + 0.5 * abs(self.side)))
        out.drone(kind.hz * 2 ** (kind.stretch * squeezed), self.config["strength"] * strength, 0.5 + 0.48 * max(-1.0, min(1.0, self.side)), heard=0.15)
        if kind.coils:
            coil = int(max(0.0, min(0.999, self.down)) * kind.coils)
            if self.coil is not None and coil != self.coil:
                hz, fade, level = kind.coil
                self.tap(out, hz * (0.75 + 0.25 * coil / kind.coils), fade, level)
            self.coil = coil

    def keep_inside(self, player):  # both ways it can only go so far
        if abs(self.side) > 1:
            self.side, self.side_speed = math.copysign(1, self.side), -0.3 * self.side_speed
        off = self.down - player.pull
        if abs(off) > 1:
            self.down, self.down_speed = player.pull + math.copysign(1, off), -0.3 * self.down_speed


# --- 47: things you press -------------------------------------------------------------


@dataclass(frozen=True)
class Pressed:
    name: str
    resist: tuple
    ticks: int  # along the whole pull
    low: float  # Hz of each tick
    high: float
    fade: float
    level: float
    uneven: float = 0.0  # 0 is like a machine, 1 comes anywhere
    back: float = 0.0  # strength of the ticks while letting go
    breaks_at: float = 2.0  # how far it goes before it snaps
    pops: bool = False  # each tick gives way with a small thump


PRESSED = (
    Pressed("ratchet", (4,) * 10, 11, 320, 330, 0.005, 0.9),
    Pressed("foam", (1, 1, 1, 2, 2, 3, 3, 4, 5, 6), 70, 100, 210, 0.006, 0.28, uneven=0.9, back=0.5),
    Pressed("stiff leather", (3, 3, 4, 4, 5, 5, 6, 6, 7, 7), 30, 130, 200, 0.007, 0.5, uneven=1.0, back=0.4),
    Pressed("bubble wrap", (2, 3, 2, 3, 2, 3, 2, 3, 2, 3), 6, 240, 300, 0.006, 0.95, uneven=0.4, pops=True),
    Pressed("dry stick", (3, 4, 5, 6, 7, 8, 8, 0, 0, 0), 16, 260, 400, 0.004, 0.4, uneven=0.8, breaks_at=0.72),
)


class Press(Showcase):
    number, name = 47, "press"
    summary = "Five things to squeeze: a ratchet, foam, stiff leather, bubble wrap, and a dry stick that snaps."
    how = "Pull either trigger slowly, then quickly. Let go completely for a new one."
    kinds = PRESSED

    def start(self, player, out):
        self.renew(player, out)

    def renew(self, player, out):
        kind = self.kind
        gaps = 1 + kind.uneven * (2 * self.random.random(kind.ticks) - 1) * 0.95
        self.places = (numpy.cumsum(gaps) / gaps.sum() * 0.97).tolist()
        self.broken, self.fresh = False, True
        out.lock(triggers.resistance(kind.resist))

    def move(self, player, out, shove):
        kind, before, now = self.kind, self.pull, player.pull
        if now < 0.03:
            if not self.fresh:
                self.renew(player, out)
            return
        self.fresh = False
        if self.broken:
            return
        if now >= kind.breaks_at:
            self.broken = True
            self.snap(out)
            return
        low, high = min(before, now), max(before, now)
        passed = [place_ for place_ in self.places if low < place_ <= high]
        level = kind.level if now > before else kind.level * kind.back
        for at in passed[:: max(1, len(passed) // 4 + 1)]:  # a sudden pull: a few stand for all
            hz = float(self.random.uniform(kind.low, kind.high))
            strong = level * (0.6 + 0.4 * at) * (1 - 0.5 * kind.uneven * float(self.random.random()))
            self.tap(out, hz, kind.fade, strong * min(1.6, 1 + 0.15 * (len(passed) - 1)))
            if kind.pops and now > before:
                self.tap(out, 105, 0.02, 0.8)
        if kind.pops and now > before:
            self.places = [place_ for place_ in self.places if place_ not in passed]  # popped for good

    def snap(self, out):
        self.tap(out, 330, 0.012, 1.0)
        self.tap(out, 120, 0.03, 1.0)
        for number in range(3):  # splinters
            felt = joined(rest(0.03 + 0.04 * number), tap(380, 0.004, 0.4 * self.config["strength"] * 0.7**number))
            out.play(felt, 0.25 * felt)
        out.lock(OFF)


# --- 48: loose things in a box ----------------------------------------------------------


@dataclass(frozen=True)
class Loose:
    name: str
    count: int
    hz: float
    fade: float
    level: float
    bounce: float  # speed kept at a wall
    drag: float


LOOSE = (
    Loose("one heavy bolt", 1, 120, 0.030, 1.0, 0.35, 0.8),
    Loose("five marbles", 5, 235, 0.012, 0.7, 0.65, 0.3),
    Loose("a box of matches", 24, 320, 0.004, 0.4, 0.2, 2.5),
    Loose("a loose hinge", 1, 185, 0.010, 0.9, 0.55, 0.1),
)


class Rattle(Showcase):
    number, name = 48, "rattle"
    summary = "Loose parts in a box: a heavy bolt, marbles, matches, and a hinge with too much play."
    how = "Shake the controller from side to side, or lean it slowly and let things slide."
    kinds = LOOSE

    def start(self, player, out):
        self.at = self.random.uniform(-1, 1, self.kind.count)
        self.speed = numpy.zeros(self.kind.count)
        self.room = 0.25 if self.kind.name == "a loose hinge" else 1.0

    def move(self, player, out, shove):
        kind = self.kind
        pull = 14.0 * math.sin(math.radians(player.lean))
        differ = self.random.uniform(0.7, 1.3, kind.count)  # they do not all move as one
        self.speed -= shove[0] / FLICK * 8 * differ
        self.speed += (pull * differ - kind.drag * self.speed) * player.step
        self.speed = numpy.clip(self.speed, -25, 25)
        self.at = self.at + self.speed * player.step
        hits = numpy.abs(self.at) > self.room
        struck = numpy.abs(self.speed) * hits
        walls = numpy.sign(self.at)
        self.at = numpy.clip(self.at, -self.room, self.room)
        self.speed = numpy.where(hits, -kind.bounce * self.speed, self.speed)
        for which in numpy.argsort(-struck)[:3]:  # more at once cannot be told apart
            if struck[which] > 0.5:
                hard = min(1.0, (struck[which] / 9) ** 0.7)
                hz = kind.hz * float(self.random.uniform(0.92, 1.08))
                self.tap(out, hz, kind.fade, kind.level * hard, RIGHT if walls[which] > 0 else LEFT)


# --- 49: grip, strain, slip ---------------------------------------------------------------


@dataclass(frozen=True)
class Stuck:
    name: str
    holds: float  # degrees of strain before it slips
    keeps: float  # share of the strain left after a slip
    hz: float
    fade: float
    level: float
    hum: float  # strength of the strain itself
    opens: float = 0.0  # degrees until it comes free


STUCK = (
    Stuck("a tight jar lid", 14, 0.25, 105, 0.030, 1.0, 0.35, opens=75),
    Stuck("a rusty hinge", 2.6, 0.45, 190, 0.010, 0.75, 0.15),
    Stuck("a rubber band", 40, 0.0, 88, 0.060, 1.0, 0.6),
    Stuck("a finger on wet glass", 0.9, 0.5, 290, 0.005, 0.5, 0.1),
)


class Slip(Showcase):
    number, name = 49, "slip"
    summary = "Things that grip, strain and suddenly let go: a jar lid, a rusty hinge, a rubber band, wet glass."
    how = "Turn the controller like a steering wheel lying flat: slowly to one side, then back."
    kinds = STUCK

    def start(self, player, out):
        self.held_at, self.turned, self.free = player.heading, 0.0, False
        self.holds = self.kind.holds

    def move(self, player, out, shove):
        kind = self.kind
        if self.free:  # spins easily now, until the next kind
            out.drone(150, 0.12 * min(1.0, abs(player.turn_speed) / 100), heard=0.1)
            return
        strain = player.heading - self.held_at
        share = min(1.0, abs(strain) / self.holds)
        side = RIGHT if strain > 0 else LEFT
        moving = min(1.0, abs(player.turn_speed) / 20)  # holding it still is silent
        out.drone(62 + 70 * share, self.config["strength"] * kind.hum * share**1.5 * moving, 0.5 + 0.4 * (side - 0.5) * share, heard=0.12)
        if abs(strain) < self.holds:
            return
        self.turned += abs(strain)
        self.held_at = player.heading - kind.keeps * strain
        hard = 0.75 + 0.25 * float(self.random.random())
        self.tap(out, kind.hz * float(self.random.uniform(0.9, 1.1)), kind.fade, kind.level * hard, 0.5 + 0.35 * (side - 0.5) * 2)
        self.holds = kind.holds * float(self.random.uniform(0.7, 1.3))
        if kind.opens and self.turned >= kind.opens:
            self.free = True
            self.tap(out, 80, 0.06, 1.0)
            out.say("It is open")


# --- 50: an experiment ---------------------------------------------------------------------


@dataclass(frozen=True)
class Tug:
    name: str
    left: int  # which way each hand is tugged: 1, -1 or 0
    right: int


TUGS = (Tug("tug one way", 1, 1), Tug("tug the other way", -1, -1), Tug("twist one way", 1, -1), Tug("twist the other way", -1, 1))


def tugging(seconds: float, hz: float, way: int):
    """A quick stroke one way and a slow return. Skin notices the quick one, so it can feel like a pull."""
    if not way:
        return numpy.zeros(int(seconds * RATE))
    turn = 2 * numpy.pi * hz * numpy.arange(int(seconds * RATE)) / RATE
    wave = sum(numpy.sin(number * turn) / number for number in range(1, 9))
    edge = numpy.minimum(1, numpy.minimum(numpy.arange(len(wave)), len(wave) - 1 - numpy.arange(len(wave))) / (0.03 * RATE))
    return way * edge * wave / numpy.abs(wave).max()


class Pull(Showcase):
    number, name = 50, "tug"
    summary = "An experiment: lopsided vibration that may feel like a pull to one side, or like a twist."
    how = "Hold the controller very loosely and do nothing. It may only feel like buzzing; that is an answer too."
    kinds = TUGS
    settings = {**Showcase.settings, "kind_seconds": (6.0, 4, 60, "how long each kind lasts"), "pulses": (45.0, 20, 90, "strokes a second")}

    def start(self, player, out):
        self.next = player.now + 1.5  # after its name

    def move(self, player, out, shove):
        if player.now < self.next or player.now + 0.6 > self.until and not self.chosen:
            return
        self.next = player.now + 0.9
        both = numpy.stack([tugging(0.6, self.config["pulses"], way) for way in (self.kind.left, self.kind.right)], axis=1)
        out.play(0.8 * self.config["strength"] * both)


IDEAS = [Spring, Press, Rattle, Slip, Pull]
