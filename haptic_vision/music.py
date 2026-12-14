"""Notes, the text song format, and MIDI import."""

import math
import re
from dataclasses import dataclass

NOTE_OFFSETS = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
NOTE_PATTERN = re.compile(r"^([A-Ga-g])([#b]?)(-?\d)$")
MIDI_DRUM_CHANNEL = 9


@dataclass
class Note:
    start: float  # seconds from the beginning of the piece
    duration: float  # seconds
    pitch: float  # MIDI note number (69 = A4 = 440 Hz); fractions allowed
    loudness: float = 1.0  # 0-1, scales the playback volume

    @property
    def end(self) -> float:
        return self.start + self.duration


def pitch_to_hz(pitch: float) -> float:
    return 440.0 * 2 ** ((pitch - 69) / 12)


def hz_to_pitch(hz: float) -> float:
    return 69 + 12 * math.log2(hz / 440.0)


def parse_note_name(name: str) -> int:
    """'C4' -> 60, 'F#3' -> 54, 'Bb4' -> 70."""
    match = NOTE_PATTERN.match(name)
    if not match:
        raise ValueError(f"'{name}' is not a note name like C4, F#3 or Bb4")
    letter, accidental, octave = match.groups()
    semitone = NOTE_OFFSETS[letter.upper()] + {"#": 1, "b": -1, "": 0}[accidental]
    return 12 * (int(octave) + 1) + semitone


def parse_song(text: str) -> list[Note]:
    """Parse the text song format described in README.md.

    Tokens are separated by spaces or new lines. 'tempo=120' sets beats per
    minute, 'C4:1' is a note lasting one beat, 'C4+E4+G4:2' a chord, 'R:1' a
    rest. Without ':beats' a token lasts one beat. '#' starts a comment.
    """
    seconds_per_beat = 60 / 120
    position = 0.0
    notes = []
    for line_number, line in enumerate(text.splitlines(), 1):
        for token in line.split("#", 1)[0].split():
            try:
                if token.lower().startswith("tempo="):
                    seconds_per_beat = 60 / float(token.split("=", 1)[1])
                    continue
                names, _, beats = token.partition(":")
                duration = float(beats or 1) * seconds_per_beat
                if names.upper() != "R":
                    for name in names.split("+"):
                        notes.append(Note(position, duration, parse_note_name(name)))
                position += duration
            except ValueError as error:
                raise ValueError(f"line {line_number}, '{token}': {error}") from error
    return notes


def load_midi(path: str) -> list[Note]:
    """Read every pitched note from a MIDI file (the drum channel is skipped)."""
    import mido  # imported here so text songs work even without mido installed

    notes = []
    sounding: dict[tuple[int, int], tuple[float, int]] = {}
    now = 0.0
    for message in mido.MidiFile(path, clip=True):  # iteration yields delta times in seconds
        now += message.time
        if message.type not in ("note_on", "note_off") or message.channel == MIDI_DRUM_CHANNEL:
            continue
        key = (message.channel, message.note)
        if key in sounding:
            start, velocity = sounding.pop(key)
            if now > start:
                notes.append(Note(start, now - start, message.note, velocity / 127))
        if message.type == "note_on" and message.velocity > 0:
            sounding[key] = (now, message.velocity)
    return merge_unisons(notes)


def from_second(notes: list[Note], start: float) -> list[Note]:
    """The piece from `start` onwards; notes already sounding there are shortened."""
    return [
        Note(max(note.start - start, 0), note.end - max(note.start, start), note.pitch, note.loudness)
        for note in notes
        if note.end > start + 0.01
    ]


def first_seconds(notes: list[Note], seconds: float) -> list[Note]:
    """Only the opening of a piece; notes still sounding at the cut-off are shortened."""
    return [
        Note(note.start, min(note.duration, seconds - note.start), note.pitch, note.loudness)
        for note in notes
        if note.start < seconds
    ]


def add_octave_below(notes: list[Note]) -> list[Note]:
    """Double every note an octave lower, where vibration motors are felt more strongly."""
    return notes + [Note(note.start, note.duration, note.pitch - 12, note.loudness) for note in notes]


def merge_unisons(notes: list[Note]) -> list[Note]:
    """Merge notes of the same pitch that start together on different instruments.

    They would otherwise use up several of the controller's few voices.
    """
    merged: dict[tuple[float, float], Note] = {}
    for note in notes:
        key = (round(note.start, 3), note.pitch)
        other = merged.get(key)
        if other:
            note = Note(
                other.start, max(other.duration, note.duration), note.pitch, max(other.loudness, note.loudness)
            )
        merged[key] = note
    return sorted(merged.values(), key=lambda note: note.start)
