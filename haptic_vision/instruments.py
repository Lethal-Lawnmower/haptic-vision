"""Instruments that are heard on the headset and felt on the DualSense together.

What tells instruments apart by touch is less the pitch than how a note starts,
how it dies away, and how rough it is. Each one here is made from scratch with its
own start, fade and roughness, and plays the same tune so they can be compared.
"""

import numpy

from .feel import SAMPLE_RATE
from .music import pitch_to_hz
from .textures import rushing_air, sides, together

# Ode to Joy (Beethoven): (pitch, beats), then the bass notes as (beat, pitch).
TUNE = ((64, 1), (64, 1), (65, 1), (67, 1), (67, 1), (65, 1), (64, 1), (62, 1),
        (60, 1), (60, 1), (62, 1), (64, 1), (62, 1.5), (60, 0.5), (60, 2))  # fmt: skip
BASS = ((0, 48), (2, 55), (4, 48), (6, 55), (8, 45), (10, 52), (12, 43), (14, 48))
FELT_SHIFT = -12  # an octave down puts the tune at 130-200 Hz, where it is easy to feel
TAIL_SECONDS = 1.2
LEFT, MIDDLE, RIGHT = 0.15, 0.5, 0.85


def add(target, start: float, sound, where) -> None:
    """Mix a mono sound into a stereo target at `start` seconds; `where` 0 left to 1 right."""
    first = int(start * SAMPLE_RATE)
    part = target[first : first + len(sound)]
    balance = sides(numpy.atleast_1d(numpy.asarray(where, dtype=float)))
    part += (sound[:, None] * balance)[: len(part)]


def seconds(length: float):
    return numpy.arange(int(length * SAMPLE_RATE)) / SAMPLE_RATE


def closing(times, release: float = 0.03):
    return numpy.minimum(1, times[::-1] / release)


def piano_note(pitch: float, length: float):
    """A felt hammer: quick knock, then a clear tone that fades in two stages."""
    times, hz, low = seconds(length + 0.25), pitch_to_hz(pitch), pitch_to_hz(pitch + FELT_SHIFT)
    fade = 0.6 * numpy.exp(-times / 0.18) + 0.4 * numpy.exp(-times / 0.9)
    heard = sum(
        numpy.sin(2 * numpy.pi * hz * n * (1 + 0.0004 * n * n) * times) * numpy.exp(-times * n / 1.6) / n**1.3
        for n in range(1, 8)
    )
    knock = numpy.exp(-times / 0.008)
    felt = fade * (numpy.sin(2 * numpy.pi * low * times) + 0.25 * numpy.sin(4 * numpy.pi * low * times))
    felt += 0.8 * knock * numpy.sin(2 * numpy.pi * 110 * times)
    start = numpy.minimum(1, times / 0.002) * closing(times, 0.12)
    return felt * start, (heard * fade + 0.15 * knock * numpy.sin(2 * numpy.pi * 180 * times)) * start


def guitar_note(pitch: float, length: float):
    """A plucked string: a sharp snap, bright and buzzy at first, mellowing as it rings."""
    times, hz, low = seconds(length + 0.5), pitch_to_hz(pitch), pitch_to_hz(pitch + FELT_SHIFT)

    def string(base, partials):
        return sum(
            numpy.sin(numpy.pi * n * 0.18) / n * numpy.sin(2 * numpy.pi * base * n * times) * numpy.exp(-times * (1.4 + 0.9 * n))
            for n in range(1, partials + 1)
        )

    snap = numpy.exp(-times / 0.004) * numpy.sin(2 * numpy.pi * 330 * times)
    edge = numpy.minimum(1, times / 0.001) * closing(times, 0.15)
    return (2.2 * string(low, 5) + 0.9 * snap) * edge, (2.0 * string(hz, 14) + 0.1 * snap) * edge


def violin_note(pitch: float, length: float):
    """A bow: swells in, stays strong, trembles with vibrato, and grips the string roughly."""
    times, hz, low = seconds(length + 0.06), pitch_to_hz(pitch), pitch_to_hz(pitch + FELT_SHIFT)
    deep = numpy.clip((times - 0.12) / 0.2, 0, 1)
    vibrato = 1 + 0.012 * deep * numpy.sin(2 * numpy.pi * 5.6 * times)
    turn = 2 * numpy.pi * numpy.cumsum(vibrato) / SAMPLE_RATE
    swell = numpy.minimum(1, times / 0.09) * closing(times, 0.07) * (1 + 0.15 * deep * numpy.sin(2 * numpy.pi * 5.6 * times))
    heard = sum(numpy.sin(hz * n * turn) / n ** (1.0 if n < 6 else 1.6) for n in range(1, 13))
    rough = 0.75 + 0.25 * numpy.sin(2 * numpy.pi * 43 * times)  # the bow catching and letting go
    felt = sum(numpy.sin(low * n * turn) / n for n in range(1, 4)) * rough
    return felt * swell, heard * swell


def bass_note(pitch: float, length: float):
    """A plucked bass: a round thump with weight that stays until the note is let go."""
    times, hz, low = seconds(length + 0.05), pitch_to_hz(pitch), pitch_to_hz(pitch + FELT_SHIFT)
    edge = numpy.minimum(1, times / 0.003) * closing(times, 0.04) * (0.45 + 0.55 * numpy.exp(-times / 0.1))
    felt = numpy.sin(2 * numpy.pi * low * times) + 0.4 * numpy.sin(4 * numpy.pi * low * times)
    heard = sum(numpy.sin(2 * numpy.pi * hz * n * times) * numpy.exp(-times * 2 * (n - 1)) / n**1.2 for n in range(1, 7))
    return 1.2 * felt * edge, heard * edge


def brass_note(pitch: float, length: float):
    """A horn or lead: bites at the start, then holds steady and bright."""
    times, hz, low = seconds(length + 0.04), pitch_to_hz(pitch), pitch_to_hz(pitch + FELT_SHIFT)
    edge = numpy.minimum(1, times / 0.012) * closing(times, 0.035) * (0.65 + 0.35 * numpy.exp(-times / 0.06))
    bright = 0.5 + 0.5 * numpy.exp(-times / 0.15)
    heard = sum(numpy.sin(2 * numpy.pi * hz * n * times) * bright ** (n / 3) / n for n in range(1, 11))
    felt = sum(numpy.sin(2 * numpy.pi * low * n * times) * level for n, level in ((1, 1.0), (2, 0.6), (4, 0.3)))
    return felt * edge, 0.8 * heard * edge


def tune(note, beat: float, volume: float, bow: bool = False):
    """(haptics, sound) of the tune: bass in the left hand and melody in the right.

    A bowed instrument has no bass; instead each bow stroke crosses the hands.
    """
    total = sum(beats for _, beats in TUNE) * beat + TAIL_SECONDS
    felt, heard = (numpy.zeros((int(total * SAMPLE_RATE), 2)) for _ in range(2))
    now = 0.0
    for number, (pitch, beats) in enumerate(TUNE):
        touch, sound = note(pitch, beats * beat)
        where = RIGHT
        if bow:
            stroke = numpy.linspace(LEFT, RIGHT, len(touch))
            where = stroke if number % 2 == 0 else stroke[::-1]
        add(felt, now, touch, where)
        add(heard, now, sound, MIDDLE if bow else 0.6)
        now += beats * beat
    if not bow:
        for start, pitch in BASS:
            touch, sound = note(pitch, 2 * beat)
            # Already low: undo the octave shift for touch so it stays in range.
            touch, _ = note(pitch - FELT_SHIFT, 2 * beat)
            add(felt, start * beat, 0.8 * touch, LEFT)
            add(heard, start * beat, 0.6 * sound, 0.4)
    return together(felt, volume), heard


def kick(strength):
    times = seconds(0.35)
    drop = numpy.sin(2 * numpy.pi * numpy.cumsum(52 + 110 * numpy.exp(-times / 0.025)) / SAMPLE_RATE)
    sound = drop * numpy.exp(-times / 0.09) * closing(times) * strength
    touch = numpy.sin(2 * numpy.pi * numpy.cumsum(70 + 110 * numpy.exp(-times / 0.02)) / SAMPLE_RATE)
    return 1.5 * touch * numpy.exp(-times / 0.07) * closing(times) * strength, 1.4 * sound


def snare(strength, random):
    times = seconds(0.25)
    wires = rushing_air(1900 + 0 * times, 1100, random) * numpy.exp(-times / 0.06)
    skin = numpy.sin(2 * numpy.pi * 190 * times) * numpy.exp(-times / 0.04)
    touch = rushing_air(230 + 0 * times, 90, random) * numpy.exp(-times / 0.05) + 0.8 * skin
    return touch * closing(times) * strength, (0.35 * wires + 0.5 * skin) * closing(times) * strength


def hat(strength, random, ring=0.018):
    times = seconds(0.3)
    hiss = rushing_air(8000 + 0 * times, 2500, random) * numpy.exp(-times / ring) * closing(times)
    tick = numpy.sin(2 * numpy.pi * 340 * times) * numpy.exp(-times / min(ring / 3, 0.02))
    return 0.45 * tick * strength, 0.12 * hiss * strength


def drum_kit(volume: float, seed: int = 10):
    """(haptics, sound) of a simple beat: kick in both hands, snare right, hi-hat left."""
    random = numpy.random.default_rng(seed)
    step = 0.15  # sixteenth notes at 100 beats a minute
    bars = 4
    felt, heard = (numpy.zeros((int((bars * 16 * step + 1.0) * SAMPLE_RATE), 2)) for _ in range(2))

    for bar in range(bars):
        fill = bar == bars - 1
        hits = [(at, kick(1.0), MIDDLE) for at in (0, 7, 10)] + [(4, snare(1.0, random), RIGHT)]
        hits += [(at, snare(0.55 + 0.1 * k, random), RIGHT) for k, at in enumerate((11, 12, 13, 14, 15))] if fill else [(12, snare(1.0, random), RIGHT)]
        hits += [(at, hat(1.0 if at % 4 == 0 else 0.6, random), LEFT) for at in range(0, 16, 2)]
        for at, (touch, sound), where in hits:
            when = (bar * 16 + at) * step
            add(felt, when, touch, where)
            add(heard, when, sound, 0.5 + 0.4 * (where - 0.5))
    for touch, sound in (kick(1.0), hat(1.6, random, ring=0.12)):  # one last hit
        add(felt, bars * 16 * step, touch, MIDDLE)
        add(heard, bars * 16 * step, sound, MIDDLE)
    return together(felt, volume), heard


INSTRUMENTS = {
    "piano": lambda volume: tune(piano_note, 0.42, volume),
    "guitar": lambda volume: tune(guitar_note, 0.42, volume),
    "violin": lambda volume: tune(violin_note, 0.48, volume, bow=True),
    "drums": drum_kit,
}
