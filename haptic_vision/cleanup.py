"""Thin out noisy MIDI files so the tune is not buried when felt.

Some files fake an echo by repeating a part on other channels a moment later, put
drums on channels other than the usual one, and rely on channel volume to keep all
that in the background. Played as plain notes it becomes mush.
"""

import math
from collections import Counter, defaultdict

from .music import MIDI_DRUM_CHANNEL, Note, merge_unisons

PASSAGE_SECONDS = 5.0
ECHO_WINDOW_SECONDS = 0.6
ECHO_STEP_SECONDS = 0.02
ECHO_SHARE = 0.6  # of a channel's notes that repeat another channel at one fixed delay
KICKS = {35, 36}  # standard MIDI drum numbers
SNARES_AND_HATS = {38, 40, 42}
QUIETEST = 0.12  # notes below this share of full loudness are dropped


def load_midi_clean(path: str) -> list[Note]:
    import mido

    channels = read_channels(mido.MidiFile(path, clip=True))
    drums = {channel for channel, notes in channels.items() if is_drums(channel, notes)}
    kept = {channel: notes for channel, notes in channels.items() if channel not in drums}
    return merge_unisons([note for note in without_echoes(kept) if note.loudness >= QUIETEST])


def read_channels(messages, by_program: bool = False) -> dict:
    """Notes of each channel, with channel volume and expression counted in their loudness.

    With by_program the keys are (channel, instrument number) instead.
    """
    volume, expression = defaultdict(lambda: 100), defaultdict(lambda: 127)
    program = defaultdict(int)
    sounding, channels, now = {}, defaultdict(list), 0.0
    for message in messages:
        now += message.time
        if message.type == "control_change" and message.control in (7, 11):
            (volume if message.control == 7 else expression)[message.channel] = message.value
        if message.type == "program_change":
            program[message.channel] = message.program
        if message.type not in ("note_on", "note_off"):
            continue
        key = (message.channel, message.note)
        if key in sounding:
            start, loudness, part = sounding.pop(key)
            if now > start:
                channels[part].append(Note(start, now - start, message.note, loudness))
        if message.type == "note_on" and message.velocity > 0:
            level = message.velocity * volume[message.channel] * expression[message.channel] / 127**3
            part = (message.channel, program[message.channel]) if by_program else message.channel
            sounding[key] = (now, level, part)
    return {channel: sorted(notes, key=lambda note: note.start) for channel, notes in channels.items()}


def is_drums(channel: int, notes: list[Note]) -> bool:
    """Drums hit the same few "pitches" again and again, or leap about without a tune."""
    if len(notes) < 20:
        return channel == MIDI_DRUM_CHANNEL
    common = Counter(note.pitch for note in notes).most_common(4)
    pitches = {pitch for pitch, _ in common}
    if sum(count for _, count in common) >= 0.75 * len(notes) and pitches & KICKS and pitches & SNARES_AND_HATS:
        return True
    steps = [abs(b.pitch - a.pitch) for a, b in zip(notes, notes[1:])]
    repeats = steps.count(0) / len(steps)
    leaps = sum(step > 9 for step in steps) / len(steps)
    distinct = len({note.pitch for note in notes})
    if channel == MIDI_DRUM_CHANNEL:
        return distinct <= 8 or repeats > 0.3 or leaps > 0.3
    return (distinct <= 12 and repeats > 0.35) or (leaps > 0.35 and repeats > 0.15)


def without_echoes(channels: dict[int, list[Note]]) -> list[Note]:
    """Every note except those in a passage that repeats a louder channel.

    Checked passage by passage, because files reuse a channel for different jobs.
    """
    kept = []
    end = max((note.end for notes in channels.values() for note in notes), default=0)
    for number in range(int(end // PASSAGE_SECONDS) + 1):
        passage = {
            channel: [note for note in notes if int(note.start // PASSAGE_SECONDS) == number]
            for channel, notes in channels.items()
        }
        originals: list[list[Note]] = []
        for notes in sorted(filter(None, passage.values()), key=prominence):
            if len(notes) < 4 or not any(repeats(notes, original) for original in originals):
                originals.append(notes)
                kept += notes
    return kept


def prominence(notes: list[Note]):
    """Sorts louder parts first, then earlier ones."""
    return -round(sum(note.loudness for note in notes) / len(notes), 1), notes[0].start


def repeats(notes: list[Note], original: list[Note]) -> bool:
    starts = defaultdict(list)
    for note in original:
        starts[note.pitch].append(note.start)
    delays = Counter()
    for note in notes:
        close = {
            math.floor((note.start - start) / ECHO_STEP_SECONDS + 0.5)
            for start in starts[note.pitch]
            if abs(note.start - start) < ECHO_WINDOW_SECONDS
        }
        delays.update(close)
    return bool(delays) and delays.most_common(1)[0][1] >= ECHO_SHARE * len(notes)
