"""Springy, bouncy motion: a trampoline, a pogo stick and a wobbly jelly.

Every bounce has the same four parts. You land, sink in while the spring tightens
(pitch and strength rise), get thrown off with a wobble, and hang weightless in
silence. The harder the landing, the deeper the sink and the longer the air.
"""

from dataclasses import dataclass

import numpy

from .feel import SAMPLE_RATE
from .textures import rushing_air, sides, struck, together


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


SCENES = {"trampoline": trampoline, "pogo": pogo, "jelly": jelly}
