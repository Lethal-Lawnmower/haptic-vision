"""Arrange a song so it is felt as well as heard on the DualSense's motors.

Skin is most sensitive at roughly 250 Hz, far below most melodies. The whole song
is moved down by whole octaves so the tune sits there, with quieter copies above
to keep it recognisable. See docs/dualsense-haptics-research.md.
"""

import math
import statistics

import numpy

from .music import Note, pitch_to_hz

SAMPLE_RATE = 48000
TARGET_HZ = 250.0  # where the middle of the melody should land
LOWEST_HZ = 60.0
LAYERS = ((0, 1.0), (12, 0.6), (24, 0.35))  # semitones above the felt layer, strength
ACCOMPANIMENT = 0.45  # strength of notes below the melody
SPLIT_BACKING = 0.7  # with a hand to itself the backing can be stronger
ATTACK_SECONDS = 0.003
RELEASE_SECONDS = 0.012
DECAY_SECONDS = 0.12  # each note starts hard and eases off, so repeats feel separate
SUSTAIN = 0.45
GAP_SECONDS = 0.02
TAIL_SECONDS = 0.3
DRIVE = 2.0  # gentle limiting: raises the body of each note above its peaks


def melody_flags(notes: list[Note]) -> list[bool]:
    """True for each note that has no higher note sounding when it starts."""
    return [
        not any(other.pitch > note.pitch and other.start <= note.start + 0.001 < other.end for other in notes)
        for note in notes
    ]


def hands(notes: list[Note]) -> tuple[list[Note], list[Note]]:
    """Split into (backing, melody) by pitch, halfway between the two parts.

    "Highest note sounding" alone is not enough: when the tune rests, the backing
    would jump to the melody's hand.
    """
    flags = melody_flags(notes)
    line = -math.inf
    for _ in range(4):  # settles after a pass or two
        melody = [note for note, top in zip(notes, flags) if top and note.pitch >= line]
        backing = [note for note, top in zip(notes, flags) if not top or note.pitch < line]
        if not backing or not melody:
            break
        line = (statistics.median(n.pitch for n in melody) + statistics.median(n.pitch for n in backing)) / 2
    return backing, melody


def octave_shift(notes: list[Note]) -> int:
    """Semitones (whole octaves) that bring the melody's middle pitch nearest the target."""
    melody = [note.pitch for note, top in zip(notes, melody_flags(notes)) if top]
    return 12 * round(math.log2(TARGET_HZ / pitch_to_hz(statistics.median(melody))))


def envelope(count: int):
    times = numpy.arange(count) / SAMPLE_RATE
    shape = SUSTAIN + (1 - SUSTAIN) * numpy.exp(-times / DECAY_SECONDS)
    return shape * numpy.minimum(1, times / ATTACK_SECONDS) * numpy.minimum(1, times[::-1] / RELEASE_SECONDS)


def arrange(notes: list[Note], volume: float, transpose: float = 0.0):
    """One mono signal whose loudest peak equals the volume."""
    length = signal_length(notes)
    shift = octave_shift(notes) + transpose
    strengths = [1 if top else ACCOMPANIMENT for top in melody_flags(notes)]
    return limit(mix_notes(notes, strengths, shift, length), volume)


def arrange_split(notes: list[Note], volume: float, transpose: float = 0.0):
    """Two columns: backing for the left motor, melody for the right."""
    length = signal_length(notes)
    shift = octave_shift(notes) + transpose
    backing, melody = hands(notes)
    left = limit(mix_notes(backing, [1] * len(backing), shift, length), volume * SPLIT_BACKING)
    right = limit(mix_notes(melody, [1] * len(melody), shift, length), volume)
    return numpy.column_stack([left, right])


def arrange_sound(versions, volume: float):
    """Layer copies of one recording, lowest pitch first, at the same strengths as song layers.

    Pitch shifting can delay a copy by some hundredths of a second, so each is
    lined up with the last (original) one by its loudness.
    """
    original = versions[-1]
    mix = numpy.zeros(len(original))
    for version, (_, level) in zip(versions, LAYERS):
        version = numpy.pad(version, (0, max(0, len(original) - len(version))))[: len(original)]
        late = delay(version, original)
        mix += level * numpy.pad(version, (0, late))[late:]
    return limit(mix, volume)


def delay(version, original) -> int:
    """How many samples `version` lags `original`, 0 to 80 ms."""
    step = SAMPLE_RATE // 200
    blocks = len(original) // step
    first, second = (
        numpy.abs(x[: blocks * step]).reshape(blocks, step).mean(axis=1) for x in (original, version)
    )
    scores = [numpy.dot(first[: blocks - lag], second[lag:]) for lag in range(min(17, blocks))]
    return int(numpy.argmax(scores)) * step if scores else 0


def signal_length(notes: list[Note]) -> int:
    return int((max(note.end for note in notes) + TAIL_SECONDS) * SAMPLE_RATE) + 1


def mix_notes(notes: list[Note], strengths, shift: float, length: int):
    mix = numpy.zeros(length)
    for note, strength in zip(notes, strengths):
        count = max(1, int((note.duration - min(GAP_SECONDS, note.duration / 4)) * SAMPLE_RATE))
        start = int(note.start * SAMPLE_RATE)
        hz = pitch_to_hz(note.pitch + shift)
        while hz < LOWEST_HZ:
            hz *= 2
        phase = 2 * numpy.pi * hz * numpy.arange(count) / SAMPLE_RATE
        wave = sum(level * numpy.sin(phase * 2 ** (semitones / 12)) for semitones, level in LAYERS)
        mix[start : start + count] += strength * (0.6 + 0.4 * note.loudness) * envelope(count) * wave
    return mix


def level_sections(signal, volume: float, most: float = 8.0):
    """Bring quiet stretches of a long piece close to full strength.

    Needed when one huge passage would otherwise leave the rest too faint to feel.
    Works on each column by itself and changes slowly, so single notes keep their
    shape and the piece still builds a little.
    """
    block = SAMPLE_RATE // 2
    count = -(-len(signal) // block)
    out = numpy.empty_like(signal)
    for column in range(signal.shape[1]):
        side = signal[:, column]
        peaks = numpy.abs(numpy.pad(side, (0, count * block - len(side)))).reshape(count, block).max(axis=1)
        nearby = numpy.lib.stride_tricks.sliding_window_view(numpy.pad(peaks, 4, mode="edge"), 9).max(axis=1)
        smooth = numpy.convolve(numpy.pad(nearby, 2, mode="edge"), numpy.ones(5) / 5, mode="valid")
        gain = numpy.minimum(most, (volume / numpy.maximum(smooth, 1e-6)) ** 0.85)
        centres = (numpy.arange(count) + 0.5) * block
        out[:, column] = side * numpy.interp(numpy.arange(len(side)), centres, gain)
    return numpy.clip(out, -volume, volume)


def limit(mix, volume: float):
    """Gentle limiting, then scale so the loudest peak equals the volume."""
    peak = numpy.abs(mix).max()
    if peak == 0:
        return mix
    mix = numpy.tanh(DRIVE * mix / peak)
    spectrum = numpy.fft.rfft(mix)
    spectrum[numpy.fft.rfftfreq(len(mix), 1 / SAMPLE_RATE) < 20] = 0  # nothing that just pushes the motor aside
    mix = numpy.fft.irfft(spectrum, len(mix))
    return mix * (volume / numpy.abs(mix).max())
