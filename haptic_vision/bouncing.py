"""Springy, bouncy motion: a trampoline, a pogo stick and a wobbly jelly.

Every bounce has the same four parts. You land, sink in while the spring tightens
(pitch and strength rise), get thrown off with a wobble, and hang weightless in
silence. The harder the landing, the deeper the sink and the longer the air.

Things can also roll away after the last bounce: one heavy place comes round each
turn, slower and slower, until they rock to a stop.
"""

from dataclasses import dataclass

import numpy

from .feel import SAMPLE_RATE
from .textures import GRAVEL, grains, rushing_air, sides, struck, together


@dataclass(frozen=True)
class Spring:
    contact_seconds: float  # how long you sink in and come back up at full height
    air_seconds: float  # how long the highest bounce stays up
    slack_hz: float  # the spring at rest
    tight_hz: float  # and fully squeezed
    thump: tuple  # the landing itself: (Hz, strength, fade) parts
    wobbles: float  # a second, after letting go
    wobble_seconds: float  # how soon the wobble dies away
    wobble_depth: float  # how far its pitch swings, in Hz
    coils: int = 0  # clicks felt while the spring squeezes
    sways: bool = False  # the wobble rocks from hand to hand
    air: float = 0.0  # strength of the air rushing up before landing


TRAMPOLINE = Spring(0.36, 1.0, 70, 175, ((62, 1.0, 0.05),), 11, 0.16, 60, air=0.3)
POGO = Spring(0.17, 0.5, 120, 290, ((95, 0.8, 0.02), (318, 0.6, 0.03)), 19, 0.09, 90, coils=5)
JELLY = Spring(0.30, 0.65, 60, 120, ((75, 0.5, 0.06),), 6.5, 0.3, 35, sways=True)

BARREL = Spring(0.12, 0.55, 90, 150, ((80, 1.0, 0.03), (230, 0.6, 0.012)), 15, 0.05, 25)


@dataclass(frozen=True)
class Roller:
    turns_a_second: float  # at the start
    roll_seconds: float  # until it stops turning over
    still_hz: float  # pitch when nearly stopped
    fast_hz: float  # and at full speed
    lump: float  # how much heavier one side is, 0 to 1
    knocks: tuple = ()  # hard places felt as they come round: (place in the turn, Hz, strength)
    grit: float = 0.0  # ground crunching underneath


JELLY_ROLL = Roller(2.2, 3.6, 62, 120, 0.85)
BARREL_ROLL = Roller(2.6, 4.2, 66, 130, 0.5, ((0.0, 105, 1.0), (0.36, 210, 0.45), (0.68, 235, 0.45)), grit=0.4)


def clock(seconds: float):
    return numpy.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE


def squeeze(spring: Spring, height: float, octave: float):
    """Landing and sinking in, then being pushed back up."""
    seconds = spring.contact_seconds * (0.75 + 0.25 * height)
    times = clock(seconds)
    depth = numpy.sin(numpy.pi * times / seconds) * (0.35 + 0.65 * height)
    hz = spring.slack_hz + (spring.tight_hz - spring.slack_hz) * depth
    turn = 2 * numpy.pi * numpy.cumsum(hz * octave) / SAMPLE_RATE
    out = 0.9 * depth * (numpy.sin(turn) + 0.3 * numpy.sin(2 * turn))
    hit = struck([(pitch * octave, level * (0.4 + 0.6 * height), fade) for pitch, level, fade in spring.thump], seconds)
    out += hit[: len(out)]
    for coil in range(spring.coils):  # evenly spaced in depth, so they crowd together at first and spread out
        start = int(numpy.arcsin((coil + 0.5) / spring.coils) / numpy.pi * seconds * SAMPLE_RATE)
        click = struck([(330 * octave, 0.55, 0.003)], 0.02)[: len(out) - start]
        out[start : start + len(click)] += click
    return out


def boing(spring: Spring, height: float, octave: float):
    """Let go: the spring shakes itself still. Returns (tone, wobble phase)."""
    times = clock(5 * spring.wobble_seconds)
    fade = numpy.exp(-times / spring.wobble_seconds)
    phase = 2 * numpy.pi * spring.wobbles * times
    middle = (spring.slack_hz + spring.tight_hz) / 2
    hz = middle + spring.wobble_depth * fade * numpy.cos(phase)
    tone = numpy.sin(2 * numpy.pi * numpy.cumsum(hz * octave) / SAMPLE_RATE)
    start, end = numpy.minimum(1, times / 0.004), numpy.minimum(1, times[::-1] / 0.02)
    return (0.4 + 0.5 * height) * tone * fade * (0.55 + 0.45 * numpy.cos(phase)) * start * end, phase


def bounces(spring: Spring, heights, path, octave: float = 1.0, seed: int = 11):
    """Bounces of the given heights (0 to 1); `path` is the side each one lands on."""
    random = numpy.random.default_rng(seed)
    out = numpy.zeros((int((len(heights) * (spring.contact_seconds + spring.air_seconds) + 2) * SAMPLE_RATE), 2))
    position = last = 0

    def add(start, mono, balance):
        nonlocal last
        out[start : start + len(mono)] += mono[:, None] * balance
        last = max(last, start + len(mono))

    for number, (height, where) in enumerate(zip(heights, path)):
        here = sides(numpy.array([where]))
        down = squeeze(spring, height, octave)
        add(position, down, here)
        position += len(down)
        tone, phase = boing(spring, height, octave)
        add(position, tone, sides(where + 0.4 * numpy.sin(phase)) if spring.sways else here)
        if number + 1 == len(heights):
            break
        after = heights[number + 1]
        aloft = int(spring.air_seconds * after**0.5 * SAMPLE_RATE)  # falling from twice as high takes 1.4 times as long
        if spring.air and after > 0.4:  # the ground coming up: the only warning of the landing
            times = clock(min(0.3, 0.4 * aloft / SAMPLE_RATE))
            along = times / times[-1]
            rush = rushing_air((130 + 120 * along) * octave, 45, random) * along**2 * numpy.minimum(1, (1 - along) / 0.05)
            add(position + aloft - len(rush), spring.air * after * rush / numpy.abs(rush).max(), sides(numpy.array([path[number + 1]])))
        position += aloft
    return out[: last + SAMPLE_RATE // 5]


def roll(roller: Roller, start_side: float, end_side: float, octave: float = 1.0, seed: int = 12):
    """Rolling from one side to the other, slowing down, then rocking to a stop."""
    times = clock(roller.roll_seconds)
    rocking = clock(2.4)
    speed = numpy.concatenate([  # turns a second; negative is rolling back
        roller.turns_a_second * (1 - times / roller.roll_seconds) ** 0.8,
        -0.75 * numpy.exp(-rocking / 0.65) * numpy.sin(2 * numpy.pi * 1.15 * rocking),
    ])  # fmt: skip
    turned = numpy.cumsum(speed) / SAMPLE_RATE
    fast = numpy.abs(speed) / roller.turns_a_second
    travelled = turned / turned[len(times) - 1]
    heavy = 0.5 + 0.5 * numpy.cos(2 * numpy.pi * turned)  # 1 when the heavy side is underneath
    hz = roller.still_hz + (roller.fast_hz - roller.still_hz) * fast - 18 * roller.lump * heavy
    turn = 2 * numpy.pi * numpy.cumsum(hz * octave) / SAMPLE_RATE
    strength = numpy.minimum(1, 3 * fast) * (0.4 + 0.6 * fast) * (1 - roller.lump + roller.lump * heavy**1.5)
    mono = 0.85 * strength * (numpy.sin(turn) + 0.3 * numpy.sin(2 * turn))
    for place, pitch, level in roller.knocks:
        for start in numpy.flatnonzero(numpy.diff(numpy.floor(turned - place))):
            hit = struck([(pitch * octave, level * (0.25 + 0.75 * fast[start]), 0.018)], 0.1)[: len(mono) - start]
            mono[start : start + len(hit)] += hit
    if roller.grit:
        mono += roller.grit * grains(GRAVEL.density * fast, numpy.random.default_rng(seed), GRAVEL)
    mono *= numpy.minimum(1, (len(mono) - numpy.arange(len(mono))) / (0.2 * SAMPLE_RATE))
    sway = 0.1 * numpy.sin(2 * numpy.pi * turned)  # the weight leans from hand to hand as it turns over
    where = start_side + (end_side - start_side) * travelled + sway
    return mono[:, None] * sides(numpy.clip(where, 0, 1))


def bounce_and_roll(spring: Spring, roller: Roller, volume: float):
    """Four smaller and smaller bounces from the left, then rolling away to the right."""
    heights, path = [1.0, 0.6, 0.3, 0.1], [0.05, 0.12, 0.19, 0.25]
    tracks = []
    for octave in (1.0, 3.0):
        down = bounces(spring, heights, path, octave)
        away = roll(roller, 0.25, 0.92, octave)
        # It starts to turn as the last bounce lands.
        landing = sum(spring.contact_seconds * (0.75 + 0.25 * height) for height in heights)
        begin = int((landing + spring.air_seconds * sum(height**0.5 for height in heights[1:])) * SAMPLE_RATE)
        whole = numpy.zeros((max(len(down), begin + len(away)), 2))
        whole[: len(down)] += down
        whole[begin : begin + len(away)] += away
        tracks.append(whole)
    felt, heard = tracks
    return together(felt, volume), 0.6 * heard / numpy.abs(heard).max()


def scene(spring: Spring, heights, path, volume: float):
    felt = bounces(spring, heights, path)
    heard = bounces(spring, heights, path, octave=3.0)
    return together(felt, volume), 0.6 * heard / numpy.abs(heard).max()


def trampoline(volume: float):
    """Higher and higher, then left to settle."""
    heights = [0.2, 0.4, 0.6, 0.8, 1.0, 1.0, 0.5, 0.22, 0.09, 0.03]
    return scene(TRAMPOLINE, heights, [0.5] * len(heights), volume)


def pogo(volume: float):
    """Quick, tight hops from the left hand to the right and back."""
    path = [*numpy.linspace(0.05, 0.95, 7), *numpy.linspace(0.8, 0.05, 6)]
    return scene(POGO, [0.7, 0.8, 0.9, 1.0, 0.9, 0.8, 1.0, 0.8, 0.9, 1.0, 0.9, 0.8, 1.0], path, volume)


def jelly(volume: float):
    """Something soft that wobbles between the hands after every bounce."""
    heights = [0.5, 0.75, 1.0, 1.0, 0.55, 0.25, 0.1]
    return scene(JELLY, heights, [0.5] * len(heights), volume)


SCENES = {
    "trampoline": trampoline,
    "pogo": pogo,
    "jelly": jelly,
    "jelly-roll": lambda volume: bounce_and_roll(JELLY, JELLY_ROLL, volume),
    "barrel-roll": lambda volume: bounce_and_roll(BARREL, BARREL_ROLL, volume),
}
