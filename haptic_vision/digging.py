"""Digging through sand: a dog with its paws, and a drill."""

import numpy

from .feel import SAMPLE_RATE
from .textures import GRAVEL, SAND, grains, rushing_air, sides, smooth_step, struck, together


def clock(seconds: float):
    return numpy.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE


class Tracks:
    """What is felt and what is heard, built up piece by piece."""

    def __init__(self, seconds: float):
        self.felt, self.heard = (numpy.zeros((int(seconds * SAMPLE_RATE), 2)) for _ in range(2))

    def add(self, when: float, mono, where, heard=None, loudness: float = 0.4):
        first = int(when * SAMPLE_RATE)
        balance = sides(numpy.atleast_1d(where))
        for track, signal in ((self.felt, mono), (self.heard, loudness * (mono if heard is None else heard))):
            part = track[first : first + len(signal)]
            part += (signal[:, None] * balance)[: len(part)]

    def finish(self, volume: float):
        return together(numpy.tanh(1.2 * self.felt), volume), 0.6 * self.heard / numpy.abs(self.heard).max()


def scoop(random, depth: float, seconds: float = 0.15):
    """One paw: claws go in, sand drags past them, then flies off behind."""
    times = clock(seconds + 0.12)
    claws = numpy.zeros(len(times))
    for claw in range(3):
        start = int((0.007 * claw + random.uniform(0, 0.004)) * SAMPLE_RATE)
        tick = struck([(random.uniform(210, 300), 0.5, 0.004)], 0.03)
        claws[start : start + len(tick)] += tick
    drag = numpy.sin(numpy.pi * numpy.clip(times / seconds, 0, 1)) ** 0.8
    thrown = 0.25 * numpy.exp(-(((times - seconds - 0.04) / 0.03) ** 2))
    body = 0.55 * numpy.sin(2 * numpy.pi * (105 - 25 * depth) * times) * drag  # deeper sand is heavier
    ends = numpy.minimum(1, times[::-1] / 0.02)
    return (claws + body + (0.45 + 0.2 * depth) * grains(SAND.density * (drag + thrown), random, SAND)) * ends


def sniff(random, strength: float = 0.18):
    times = clock(0.11)
    return strength * rushing_air(230 + 500 * times, 40, random) * numpy.sin(numpy.pi * times / 0.11) ** 2 * 3


def dog(volume: float, seed: int = 21):
    """Paw over paw in bursts, a sniff between them, deeper each time, until something is found."""
    random = numpy.random.default_rng(seed)
    out = Tracks(13.5)
    now, paw = 0.2, 0
    for burst, scoops in enumerate((9, 13, 17)):
        depth = burst / 2
        for number in range(scoops):
            eager = numpy.sin(numpy.pi * (number + 0.5) / scoops)  # each burst speeds up, then tires
            strength = (0.65 + 0.35 * eager) * random.uniform(0.85, 1.1)
            out.add(now, strength * scoop(random, depth), 0.04 if paw else 0.96)
            paw = 1 - paw
            now += (0.165 - 0.035 * eager) * random.uniform(0.94, 1.06)
        now += 0.4
        if burst < 2:
            for _ in range(3 + burst):
                out.add(now, sniff(random), 0.5, loudness=0.5)
                now += 0.19
            now += 0.3
    # Claws on something hard: a hollow knock, a careful second one, then joy.
    for strength in (1.0, 0.7):
        out.add(now, 1.8 * strength * struck([(140, 1.0, 0.06), (322, 0.6, 0.03)], 0.35), 0.5)
        now += 0.42
    now += 0.2
    for wag in range(12):
        times = clock(0.12)
        brush = 0.5 * struck([(120, 1.0, 0.016)], 0.12) + 0.8 * rushing_air(200 + 0 * times, 45, random) * numpy.sin(numpy.pi * times / 0.12) ** 2
        out.add(now, brush * (1 - 0.04 * wag), 0.05 if wag % 2 else 0.95)
        now += 0.125
    out.felt, out.heard = (track[: int((now + 0.4) * SAMPLE_RATE)] for track in (out.felt, out.heard))
    return out.finish(volume)


def drill(volume: float, seed: int = 22):
    """Spins up, bites into sand, grinds through a stony layer, breaks through and spins down."""
    random = numpy.random.default_rng(seed)
    times = clock(12.5)
    power = smooth_step(times, 0.1, 1.0) * (1 - smooth_step(times, 10.6, 12.2))
    sand = smooth_step(times, 1.6, 2.4) * (1 - smooth_step(times, 9.45, 9.5))
    stones = smooth_step(times, 5.2, 5.6) * (1 - smooth_step(times, 8.0, 8.4))
    strain = 1 - smooth_step(times, 9.45, 9.5)  # gone the moment it breaks through
    strain = sand * (0.75 + 0.25 * smooth_step(times, 8.2, 9.4)) * strain
    # The motor sags under load and races when there is nothing left to cut.
    wander = numpy.convolve(numpy.repeat(random.normal(0, 1, len(times) // 2400 + 1), 2400)[: len(times)], numpy.ones(2400) / 2400, "same")
    hz = power * (235 - 70 * strain - 30 * stones + 7 * wander * (strain + stones))
    turn = 2 * numpy.pi * numpy.cumsum(hz) / SAMPLE_RATE
    blades = 0.5 + 0.5 * numpy.cos(turn / 7)  # the bit coming round: a fast flutter
    flutter = 1 - (0.25 + 0.45 * strain) * blades
    motor = (numpy.sin(turn) + 0.35 * numpy.sin(2 * turn)) * flutter * power * (0.4 + 0.4 * strain)
    cutting = grains(SAND.density * 1.3 * strain * power * (0.5 + blades), random, SAND) * 0.42
    chatter = grains(GRAVEL.density * 0.9 * stones * power, random, GRAVEL) * 0.75
    balance = sides(0.5 + (0.1 + 0.28 * strain) * numpy.sin(turn / 45))  # the twist wanders round the grip
    felt = (motor + cutting + chatter)[:, None] * balance
    high = turn * 3
    heard = ((numpy.sin(high) + 0.4 * numpy.sin(2 * high)) * 0.25 * flutter * power + 0.6 * (cutting + chatter))[:, None] * balance
    for when in random.uniform(5.5, 8.0, 5):  # it catches on a stone and kicks
        kick = struck([(85, 1.0, 0.035), (260, 0.5, 0.01)], 0.2)[:, None] * sides(numpy.array([random.choice((0.1, 0.9))]))
        first = int(when * SAMPLE_RATE)
        felt[first : first + len(kick)] += kick
        heard[first : first + len(kick)] += 0.4 * kick
    through = struck([(66, 1.0, 0.07)], 0.4)[:, None] * sides(numpy.array([0.5]))
    first = int(9.46 * SAMPLE_RATE)
    felt[first : first + len(through)] += 1.3 * through
    heard[first : first + len(through)] += 0.5 * through
    felt = numpy.tanh(1.3 * felt)  # rare big grains would otherwise leave the rest faint
    return together(felt, volume), 0.6 * heard / numpy.abs(heard).max()


SCENES = {"dog-dig": dog, "drill": drill}
