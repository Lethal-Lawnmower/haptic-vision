"""What every idea is built from: the player's state, the outputs, and common cues."""

from dataclasses import dataclass, field

import numpy

from .. import triggers
from ..feel import SAMPLE_RATE, limit
from ..textures import rushing_air, sides, struck

LEFT, MIDDLE, RIGHT = 0.0, 0.5, 1.0
OFF = triggers.OFF
LOCKED = triggers.resistance([8] * 10)
GUN = triggers.breaking_point(2, 4, 4)


@dataclass
class Player:
    """Everything the controller reports at one moment."""

    now: float = 0.0
    step: float = 0.0  # seconds since the last one
    heading: float = 0.0  # degrees turned right
    nose: float = 0.0  # degrees the front is raised
    lean: float = 0.0  # degrees leaning right
    turn_speed: float = 0.0  # degrees a second, right positive
    nose_speed: float = 0.0  # degrees a second, up positive
    left: float = 0.0  # trigger pulls, 0 to 1
    right: float = 0.0
    stick: tuple[float, float] = (0.0, 0.0)  # left stick, right and forward positive
    buttons: frozenset = field(default_factory=frozenset)
    pressed: frozenset = field(default_factory=frozenset)  # only those that went down just now

    @property
    def pull(self) -> float:
        return max(self.left, self.right)


class Hum:
    """A continuous tone whose pitch, strength and side can change at any time without clicks."""

    def __init__(self, octave: float = 1.0):
        self.octave = octave
        self.quick = 0.2  # how much of a change happens in one block; more follows faster swings
        self.target = (150.0, 0.0, 0.5, 0.0)  # Hz, strength, side, wobbles a second
        self._current = numpy.array(self.target)
        self._phase = self._wobble = 0.0
        self.extra = None  # optional: another continuous source, an object with block(count), mixed in

    def set(self, hz: float, strength: float, where: float = MIDDLE, wobble: float = 0.0) -> None:
        self.target = (float(hz), float(strength), float(where), float(wobble))

    def block(self, count: int):
        after = self._current + self.quick * (numpy.array(self.target) - self._current)
        hz, strength, where, wobble = (numpy.linspace(a, b, count) for a, b in zip(self._current, after))
        self._current = after
        phase = self._phase + 2 * numpy.pi * numpy.cumsum(hz * self.octave) / SAMPLE_RATE
        swing = self._wobble + 2 * numpy.pi * numpy.cumsum(wobble) / SAMPLE_RATE
        self._phase, self._wobble = phase[-1] % (2 * numpy.pi), swing[-1] % (2 * numpy.pi)
        depth = numpy.minimum(1, wobble)  # a steady tone when the wobble stops
        level = strength * (1 - depth * (0.5 - 0.5 * numpy.cos(swing)))
        tone = (level * (numpy.sin(phase) + 0.2 * numpy.sin(2 * phase)) / 1.2)[:, None] * sides(where)
        return tone if self.extra is None else tone + self.extra.block(count)


class Out:
    """Collects what an idea wants to happen; the runner sends it to the hardware."""

    def __init__(self):
        self.felt, self.heard, self.notes = [], [], []
        self.effect = None
        self.hum = Hum()
        self.hum_heard = Hum(octave=3.0)

    def play(self, felt, heard=None) -> None:
        if felt is not None:
            self.felt.append(felt)
        if heard is not None:
            self.heard.append(heard)

    def lock(self, effect: bytes) -> None:
        self.effect = effect

    def drone(self, hz: float, strength: float, where: float = MIDDLE, wobble: float = 0.0, heard: float = 0.35) -> None:
        self.hum.set(hz, strength, where, wobble)
        self.hum_heard.set(hz, strength * heard, where, wobble)

    def say(self, text: str) -> None:
        """A line for the log, never needed to play."""
        self.notes.append(text)


class Idea:
    number, name, summary, how = 0, "", "", ""
    settings: dict = {}  # name: (normal, lowest, highest, what it does)

    def __init__(self, config: dict, random, options: dict | None = None):
        self.config, self.random, self.options = config, random, options or {}

    def begin(self, player: Player, out: Out) -> None:
        pass

    def step(self, player: Player, out: Out) -> bool:
        """Advance; returns True when finished."""
        raise NotImplementedError


class Scene(Idea):
    """An idea that plays by itself: script() gives (title, felt, heard) one after another."""

    gap = 0.7

    def script(self):
        raise NotImplementedError

    def begin(self, player, out):
        self.parts = list(self.script())
        self.next_at = player.now

    def step(self, player, out):
        if player.now < self.next_at:
            return False
        if not self.parts:
            return True
        title, felt, heard = self.parts.pop(0)
        out.say(title)
        out.play(felt, heard)
        self.next_at = player.now + max(len(felt), 0 if heard is None else len(heard)) / SAMPLE_RATE + self.gap
        return False


def perform(idea: Idea, drive, volume: float):
    """An idea playing itself, as one effect to feel and one to hear. drive(player) moves the player."""
    block = 240
    out, player = Out(), Player(step=block / SAMPLE_RATE)
    idea.begin(player, out)
    hums, hums_heard, effects, finished = [], [], [], False
    while not finished:
        player.now += player.step
        drive(player)
        finished = idea.step(player, out)
        hums.append(out.hum.block(block))
        hums_heard.append(out.hum_heard.block(block))
        effects += [(len(hums) - 1, which, effect) for which, new in enumerate((out.felt, out.heard)) for effect in new]
        out.felt, out.heard = [], []
    length = max([len(hums) * block, *(start * block + len(effect) for start, _, effect in effects)]) + SAMPLE_RATE // 4
    tracks = [numpy.zeros((length, 2)) for _ in range(2)]
    for track, hum in zip(tracks, (hums, hums_heard)):
        track[: len(hum) * block] += numpy.concatenate(hum)
    for start, which, effect in effects:
        tracks[which][start * block : start * block + len(effect)] += effect
    felt, heard = (numpy.tanh(track) for track in tracks)
    return felt / numpy.abs(felt).max() * volume, heard


# --- cues ---------------------------------------------------------------------------


def place(mono, where: float = MIDDLE, strength: float = 1.0):
    """A mono effect at one side, scaled so its loudest moment is `strength`."""
    return (limit(mono, strength) if strength > 0 else mono * 0)[:, None] * sides(numpy.array([where])) * numpy.sqrt(
        2 if where == MIDDLE else 1
    )


def tap(hz: float = 180, fade: float = 0.018, strength: float = 1.0, where: float = MIDDLE):
    return place(struck([(hz, 1.0, fade), (hz * 1.7, 0.4, fade / 2)], max(0.06, fade * 6)), where, strength)


def joined(*parts):
    return numpy.concatenate(parts)


def rest(seconds: float):
    return numpy.zeros((int(seconds * SAMPLE_RATE), 2))


def layered(*parts):
    out = numpy.zeros((max(map(len, parts)), 2))
    for part in parts:
        out[: len(part)] += part
    return out


def click(strength: float = 1.0):
    """Into place: a sharp snap with a solid body behind it. (felt, heard)"""
    felt = layered(tap(330, 0.004, 0.9 * strength), joined(rest(0.012), tap(110, 0.022, strength)))
    return felt, layered(tap(1900, 0.003, 0.8), joined(rest(0.012), tap(620, 0.012, 0.6)))


def unclick(strength: float = 1.0):
    """Out of place: the same two parts, reversed and softer."""
    felt = joined(tap(110, 0.012, 0.45 * strength), tap(300, 0.004, 0.35 * strength))
    return felt, joined(tap(620, 0.008, 0.3), tap(1500, 0.003, 0.25))


def clunk(strength: float = 1.0, where: float = MIDDLE):
    return tap(82, 0.05, strength, where), tap(240, 0.03, 0.7, where)


def chime(strength: float = 0.9):
    """Done well: three rising notes."""
    felt = joined(*(tap(hz, 0.05, strength)[: int(0.12 * SAMPLE_RATE)] for hz in (165, 208, 247)))
    return felt, joined(*(tap(hz, 0.09, 0.5)[: int(0.12 * SAMPLE_RATE)] for hz in (660, 830, 990)))


def failure(strength: float = 0.9):
    """Not this time: two falling, dull notes."""
    felt = joined(tap(130, 0.05, strength), tap(85, 0.08, strength))
    return felt, joined(tap(330, 0.07, 0.5), tap(233, 0.1, 0.5))


def air(random, seconds: float, hz: float, breadth: float, where: float = MIDDLE, strength: float = 0.6):
    """A soft puff of air that swells and fades."""
    times = numpy.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    return place(rushing_air(hz + 0 * times, breadth, random) * numpy.sin(numpy.pi * times / seconds) ** 2, where, strength)


def heartbeat(hz: float = 80, strength: float = 1.0, where: float = MIDDLE, space: float = 0.16):
    beat = tap(hz, 0.035, strength, where)
    return layered(beat, joined(rest(space), 0.7 * beat))


def turn_to(target: float, heading: float) -> float:
    """Shortest turn from heading to target, -180 to 180, right positive."""
    return (target - heading + 180) % 360 - 180
