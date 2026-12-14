"""Play a MIDI file as a band: every part keeps the feel of its own instrument.

Melody goes to the right hand, everything else to the left, and the bass drum to
both. The same notes are made into sound for the headset.
"""

import functools

import mido
import numpy

from . import feel, instruments
from .cleanup import is_drums, read_channels
from .music import MIDI_DRUM_CHANNEL, pitch_to_hz

LEFT, MIDDLE, RIGHT = 0.0, 0.5, 1.0
BACKING = 0.6
KICKS, SNARES = {35, 36, 41, 43, 45, 47}, {37, 38, 39, 40, 48, 50}  # low toms count as kicks, high ones as snares
DRUM_TOUCH = {"kick": 1.1, "snare": 0.7, "hat": 0.45}
DRUM_SOUND = 0.8


def instrument_for(program: int):
    """Standard MIDI instrument numbers, grouped by how they should feel."""
    if program < 16:  # pianos, bells
        return instruments.piano_note
    if 24 <= program < 32:
        return instruments.guitar_note
    if 32 <= program < 40:
        return instruments.bass_note
    if 40 <= program < 56:  # strings, choirs
        return instruments.violin_note
    return instruments.brass_note  # organs, brass, reeds, leads


def load(path: str) -> dict:
    """Notes by (channel, program); a channel can change instrument during a song."""
    return read_channels(mido.MidiFile(path, clip=True), by_program=True)


def cut(parts: dict, change) -> dict:
    """Apply a function such as first_seconds to every part, dropping empty ones."""
    changed = {key: change(notes) for key, notes in parts.items()}
    return {key: notes for key, notes in changed.items() if notes}


def arrange(parts: dict, volume: float, transpose: float = 0.0, seed: int = 11):
    """(haptics, sound) of the whole band."""
    random = numpy.random.default_rng(seed)
    drums = {key for key, notes in parts.items() if key[0] == MIDI_DRUM_CHANNEL and is_drums(key[0], notes)}
    tuned = [note for key, notes in parts.items() if key not in drums for note in notes]
    if not tuned:
        raise ValueError("no pitched notes")
    shift = feel.octave_shift(sorted(tuned, key=lambda note: note.start)) + transpose
    melody = {(note.start, note.pitch) for note in feel.hands(tuned)[1]}
    length = feel.signal_length([note for notes in parts.values() for note in notes]) + feel.SAMPLE_RATE // 2
    felt, heard = numpy.zeros((length, 2)), numpy.zeros((length, 2))

    @functools.lru_cache(maxsize=4000)
    def make(kind, pitch, milliseconds):
        felt_pitch = pitch + shift
        while pitch_to_hz(felt_pitch) < feel.LOWEST_HZ:
            felt_pitch += 12
        touch = kind(felt_pitch - instruments.FELT_SHIFT, milliseconds / 1000)[0]
        return touch, kind(pitch, milliseconds / 1000)[1]

    for (channel, program), notes in parts.items():
        kind = instrument_for(program)
        for note in notes:
            strength = 0.35 + 0.65 * note.loudness
            if (channel, program) in drums:
                name = "kick" if note.pitch in KICKS else "snare" if note.pitch in SNARES else "hat"
                touch, sound = instruments.kick(1.0) if name == "kick" else getattr(instruments, name)(1.0, random)
                where = MIDDLE if name == "kick" else LEFT
                instruments.add(felt, note.start, touch * strength * DRUM_TOUCH[name], where)
                instruments.add(heard, note.start, sound * strength * DRUM_SOUND, MIDDLE)
                continue
            touch, sound = make(kind, note.pitch, max(40, round(note.duration * 1000)))
            leads = (note.start, note.pitch) in melody
            instruments.add(felt, note.start, touch * strength * (1 if leads else BACKING), RIGHT if leads else LEFT)
            instruments.add(heard, note.start, sound * note.loudness * 0.6, 0.6 if leads else 0.4)
    left = feel.limit(felt[:, 0], volume * 0.85)
    right = feel.limit(felt[:, 1], volume)
    return numpy.column_stack([left, right]), heard
