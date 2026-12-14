"""Idea 43: swinging across a gap on vines, or on a whip.

The side is where you are in the swing. The strain in the hands is your weight: it
builds as you rush through the bottom and fades to nothing at the top. The trigger
is your grip. Letting go is silence until the next vine comes within reach.
"""

import math

import numpy

from .. import triggers
from ..feel import SAMPLE_RATE as RATE
from ..textures import GRAVEL, Ground, footstep, grains, rushing_air, sides, smooth_step
from .base import LEFT, MIDDLE, OFF, RIGHT, Idea, Out, Player, air, chime, joined, layered, place, rest, tap

VINE, WHIP = 1, 2
# What runs under the hands: coarse, stringy bark, or the fine, tight braid of a whip.
BARK = Ground((85.0, 320.0), (0.004, 0.013), 230, 0, 0, 0)
BRAID = Ground((170.0, 420.0), (0.002, 0.006), 480, 0, 0, 0)
GRIT_EVERY, GRIT_SECONDS = 0.04, 0.07  # a fresh handful of grains this often; the rest is for the last ones to fade
HOLDS_AT, LETS_GO_AT = 0.5, 0.25
DROP = 0.3  # how far below the hands, in rope lengths, the next vine can still be caught


def creak(random, where: float, strength: float):
    """A rope under load sticks and slips: quick knocks that spread out as it comes to rest."""
    parts, gap = [], 0.016
    while gap < 0.075:
        knock = tap(float(random.uniform(150, 215)), 0.006, strength * float(random.uniform(0.6, 1.0)), where)
        parts.append(knock[: int(gap * RATE)] if len(knock) > gap * RATE else joined(knock, rest(gap - len(knock) / RATE)))
        gap *= 1.22
    return joined(*parts)


def grit(random, surface: Ground, load: float, strength: float, where: float, seconds: float = GRIT_EVERY, tail: float = GRIT_SECONDS - GRIT_EVERY):
    """Rough rope dragging on the skin: more load, more and stronger grains."""
    times = numpy.arange(int((seconds + tail) * RATE)) / RATE
    rough = grains(surface.density * (0.25 + 0.75 * load) * (times < seconds), random, surface)
    fade = numpy.minimum(1, (seconds + tail - times) / 0.01)
    return numpy.tanh(0.75 * strength * (0.3 + 0.7 * load) * rough * fade)[:, None] * sides(numpy.array([where]))


def chain(random, where: float, strength: float):
    """Links shifting: a few small bright ticks."""
    return layered(*(joined(rest(0.06 * n + float(random.uniform(0, 0.03))), tap(318, 0.012, strength * 0.8**n, where)) for n in range(4)))


def sweep(random, seconds: float, start_hz: float, end_hz: float, strength: float, start_side: float, end_side: float):
    """Air rushing past, moving from one side to the other."""
    times = numpy.arange(int(seconds * RATE)) / RATE
    along = times / seconds
    rush = rushing_air(start_hz + (end_hz - start_hz) * along, 45, random) * numpy.sin(numpy.pi * along) ** 1.5
    felt = rush[:, None] * sides(start_side + (end_side - start_side) * along)
    return strength * felt / max(1e-9, numpy.abs(felt).max())


def falling(random):
    """A tone that drops away, then the ground."""
    times = numpy.arange(int(0.7 * RATE)) / RATE
    tone = numpy.sin(2 * numpy.pi * numpy.cumsum(230 - 220 * times) / RATE) * smooth_step(times, 0, 0.08) * (1 - 0.7 * times)
    drop = 0.6 * tone[:, None] * sides(numpy.array([MIDDLE]))
    return joined(drop, layered(tap(62, 0.09, 1.0), place(footstep(random, GRAVEL), MIDDLE, 0.7)))


class Vines(Idea):
    number, name = 43, "vines"
    summary = "Swing over a gap from vine to vine, or on a whip: rush through the bottom, weightless at the top, let go and catch."
    how = (
        "Hold a trigger to grab on. Let go after the rush, on the way up to the right: two light ticks mark the moment. "
        "When the next vine taps your right hand, grab again. Leaning with the swing takes you higher."
    )
    settings = {
        "style": (1, 1, 2, "1 for vines, 2 for a whip on hooks"),
        "vines": (4, 1, 30, "how many to cross"),
        "swing_seconds": (2.6, 1.4, 6, "time to swing there and back"),
        "reach_degrees": (45.0, 20, 70, "how far it swings to each side"),
        "gap": (0.7, 0.2, 0.95, "how good the jump must be; smaller is easier"),
        "catch_seconds": (0.8, 0.2, 3, "how long the next one stays within reach"),
        "rush": (0.8, 0, 1, "strength of your weight and the air rushing past"),
        "roughness": (0.7, 0, 1, "how rough the rope is in your hands; 0 is smooth"),
        "creak": (0.55, 0, 1, "strength of the creaking rope or chain"),
        "hint": (0.6, 0, 1, "strength of the two ticks that say when to let go; 0 is off"),
        "grip": (6, 0, 8, "how hard the trigger pulls against you at the bottom; 0 is off"),
    }

    def begin(self, player, out):
        self.whip = self.config["style"] == WHIP
        self.pace = 2 * math.pi / self.config["swing_seconds"]
        self.reach = math.radians(self.config["reach_degrees"])
        self.needed = self.config["gap"] * self.best_jump()
        self.crossed, self.angle, self.speed, self.swings = 0, 0.0, 0.0, 0
        self.phase, self.next_tap, self.stiffness = "ready", player.now, None
        self.must_let_go, self.next_grit = False, 0.0
        self.surface = BRAID if self.whip else BARK

    # --- the pendulum: lengths are in ropes, angles to the right are positive ---

    def speed_at(self, angle: float) -> float:
        return self.pace * math.sqrt(max(0.0, 2 * (math.cos(angle) - math.cos(self.reach))))

    def jump(self, angle: float, speed: float) -> float:
        """How far to the right of the rope's middle you would be at the height of the next one."""
        across, up = speed * math.cos(angle), speed * math.sin(angle)
        gravity = self.pace**2
        flight = (up + math.sqrt(max(0.0, up * up + 2 * gravity * DROP))) / gravity
        return math.sin(angle) + across * flight

    def best_jump(self) -> float:
        return max(self.jump(angle, self.speed_at(angle)) for angle in numpy.linspace(0, self.reach, 60))

    def good_moment(self) -> bool:
        return self.speed > 0 and self.angle > 0 and self.jump(self.angle, self.speed) >= self.needed

    @property
    def side(self) -> float:
        return min(1.0, max(0.0, 0.5 + 0.48 * math.sin(self.angle) / math.sin(self.reach)))

    def move(self, player):
        lean = max(-1.0, min(1.0, player.lean / 30))
        goal = min(math.radians(80), self.reach * (1 + 0.3 * lean * math.copysign(1, self.speed)))
        remaining = player.step
        while remaining > 1e-9:  # small steps keep the swing true however late a report is
            step = min(0.004, remaining)
            remaining -= step
            energy = self.speed**2 / 2 + self.pace**2 * (1 - math.cos(self.angle))
            wanted = self.pace**2 * (1 - math.cos(goal))
            self.speed += (1.5 * (1 - energy / wanted) * self.speed - self.pace**2 * math.sin(self.angle)) * step
            self.angle += self.speed * step

    # --- what happens ---

    def step(self, player, out):
        if player.pull < LETS_GO_AT:
            self.must_let_go = False
        return bool(getattr(self, self.phase)(player, out))

    def ready(self, player, out):
        """Standing at the edge with a vine in front of you."""
        if player.pull > HOLDS_AT and not self.must_let_go:
            self.catch(out)
        elif player.now >= self.next_tap:
            self.next_tap = player.now + 1.2
            self.within_reach(out)

    def within_reach(self, out):
        brush = joined(tap(250, 0.01, 0.7, RIGHT), tap(300, 0.008, 0.5, RIGHT))
        out.play(brush, 0.4 * brush)

    def catch(self, out):
        """The hands close, slide a little, and the rope takes the weight."""
        if self.whip:
            throw = sweep(self.random, 0.2, 150, 330, 0.8, MIDDLE, RIGHT)
            latch = layered(tap(325, 0.004, 1.0), joined(rest(0.014), tap(95, 0.05, 1.0)), joined(rest(0.05), chain(self.random, MIDDLE, 0.4)))
            felt = joined(throw, latch)
        else:
            slide = joined(*(tap(260 - 18 * n, 0.005, 0.7 - 0.08 * n)[: int(0.026 * RATE)] for n in range(5)))
            felt = layered(tap(90, 0.05, 1.0), joined(rest(0.03), slide), joined(rest(0.17), creak(self.random, LEFT, self.config["creak"])))
        if self.config["roughness"]:  # the hands skid before they hold
            skid = grit(self.random, self.surface, 1.0, 1.4 * self.config["roughness"], MIDDLE, 0.12 if self.whip else 0.22)
            felt = layered(felt, joined(rest(0.21 if self.whip else 0.02), skid))
        out.play(felt, 0.35 * felt)
        out.say(f"holding {'hook' if self.whip else 'vine'} {self.crossed + 1}")
        self.angle, self.speed, self.swings = -0.95 * self.reach, 0.05, 0
        self.hinted = self.rushed = False
        self.phase = "swinging"

    def swinging(self, player, out):
        before_angle, before_speed = self.angle, self.speed
        self.move(player)
        fast = min(1.0, abs(self.speed) / self.speed_at(0))
        rush = self.config["rush"]
        low = 95 if self.whip else 68
        out.drone(low + 75 * fast, rush * (0.05 + 0.6 * fast**2), self.side, wobble=0 if self.whip else 9, heard=0.12)
        if self.config["roughness"] and player.now >= self.next_grit:
            self.next_grit = player.now + GRIT_EVERY
            rough = grit(self.random, self.surface, fast, self.config["roughness"], self.side)
            out.play(rough, 0.25 * rough)
        self.hold_tight(fast, out)
        if before_angle * self.angle < 0 and rush:
            way = 1 if self.speed > 0 else -1
            felt = sweep(self.random, 0.4, 210, 290, 0.7 * rush, 0.5 - 0.1 * way, 0.5 + 0.4 * way)
            out.play(felt, air(self.random, 0.5, 700, 300, MIDDLE, 0.25 * rush))
        if before_speed * self.speed < 0:  # the top: no weight, and the rope settles
            self.swings += 1
            self.hinted = False
            if self.config["creak"]:
                felt = (chain if self.whip else creak)(self.random, self.side, self.config["creak"])
                out.play(felt, 0.3 * felt)
        if self.good_moment() and not self.hinted:
            self.hinted = True
            if self.config["hint"]:
                tick = tap(330, 0.004, self.config["hint"], RIGHT)
                out.play(joined(tick, tick), 0.5 * joined(tick, tick))
                self.next_grit = player.now + 0.14  # smooth for a moment, so the ticks stand out
        if player.pull < LETS_GO_AT:
            self.let_go(player, out)

    def hold_tight(self, fast: float, out):
        stiffness = round(self.config["grip"] * (0.15 + 0.85 * fast**2))
        if stiffness != self.stiffness:
            self.stiffness = stiffness
            out.lock(triggers.resistance([stiffness] * 10) if stiffness else OFF)

    def let_go(self, player, out):
        good, backwards = self.good_moment(), self.speed <= 0
        out.drone(120, 0, self.side)
        out.lock(OFF)
        self.stiffness = None
        snap = tap(300, 0.005, 0.6, self.side)
        if not good:
            out.say("you were swinging back" if backwards else "not enough swing")
            self.fall(player, out, after=snap)
            return
        out.play(layered(snap, sweep(self.random, 0.3, 250, 180, 0.35, self.side, RIGHT)), air(self.random, 0.4, 900, 300, RIGHT, 0.2))
        self.crossed += 1
        self.arrives, self.offered = player.now + 0.6, False
        self.phase = "flying"

    def flying(self, player, out):
        if player.now < self.arrives:
            return False
        if self.crossed >= self.config["vines"]:
            landing = layered(tap(78, 0.06, 1.0), place(footstep(self.random, GRAVEL), MIDDLE, 0.8))
            felt, heard = chime()
            out.play(joined(landing, rest(0.15), felt), joined(0.4 * landing, rest(0.15), heard))
            out.say("across")
            return True
        if not self.offered:
            self.offered = True
            self.within_reach(out)
        if player.pull > HOLDS_AT and not self.must_let_go:
            self.catch(out)
        elif player.now > self.arrives + self.config["catch_seconds"]:
            out.say("missed it")
            self.crossed -= 1
            self.fall(player, out)
        return False

    def fall(self, player, out, after=None):
        drop = falling(self.random)
        out.play(drop if after is None else joined(after, drop), 0.3 * drop)
        self.phase, self.next_tap, self.must_let_go = "ready", player.now + 1.8, player.pull > LETS_GO_AT


def show(style: int, count: int, volume: float, seed: int = 8, **changes):
    """The idea playing itself, as one effect to feel and one to hear."""
    config = {name: entry[0] for name, entry in Vines.settings.items()} | {"style": style, "vines": count} | changes
    if style == WHIP:
        config["swing_seconds"] = 2.1
    idea, out, block = Vines(config, numpy.random.default_rng(seed)), Out(), 240
    player = Player(step=block / RATE)
    idea.begin(player, out)
    hums, hums_heard, effects, pull, finished, reached = [], [], [], 0.0, False, None
    while not finished:
        player.now += player.step
        swings = 2 if idea.crossed else 4  # a longer first ride, to get the feel of it
        if idea.phase == "ready":
            pull = float(player.now > 1.0)
        elif idea.phase == "swinging" and idea.swings >= swings and idea.hinted and math.sin(idea.angle) > 0.55 * math.sin(idea.reach):
            pull = 0.0
        elif idea.phase == "flying":
            reached = reached or (player.now if idea.offered else None)
            if reached and player.now > reached + 0.18 and idea.crossed < count:
                pull, reached = 1.0, None
        player.right = pull
        finished = idea.step(player, out)
        hums.append(out.hum.block(block))
        hums_heard.append(out.hum_heard.block(block))
        effects += [(len(hums) - 1, 0, effect) for effect in out.felt] + [(len(hums) - 1, 1, effect) for effect in out.heard]
        out.felt, out.heard = [], []
    length = max(start * block + len(effect) for start, _, effect in effects) + RATE // 4
    tracks = [numpy.zeros((length, 2)) for _ in range(2)]
    for track, hum in zip(tracks, (joined(*hums), joined(*hums_heard))):
        track[: len(hum)] += hum[:length]
    for start, which, effect in effects:
        tracks[which][start * block : start * block + len(effect)] += effect
    felt, heard = (numpy.tanh(track) for track in tracks)
    return felt / numpy.abs(felt).max() * volume, heard


IDEAS = [Vines]
