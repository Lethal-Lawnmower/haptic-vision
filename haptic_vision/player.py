"""Turn notes into a stream of 4 ms rumble samples and send it in real time.

The controller has two actuators (left and right grip). Each plays two sine
bands at once, so there are four voices in total:

    layout "split":  voice 1 = left band 1, voice 2 = right band 1,
                     voice 3 = left band 2, voice 4 = right band 2
    layout "double": voice 1 = band 1 on both sides, voice 2 = band 2 on both
                     sides (louder, for pieces with at most two notes at once)
"""

import time
from dataclasses import dataclass, replace

from . import protocol
from .music import Note, pitch_to_hz

LEFT, RIGHT = 0, 1
SPLIT_VOICES = [((LEFT,), 0), ((RIGHT,), 0), ((LEFT,), 1), ((RIGHT,), 1)]
DOUBLE_VOICES = [((LEFT, RIGHT), 0), ((LEFT, RIGHT), 1)]
REST_CODES = (385, 481)  # what the console sends on a silent band

# A short silence before each note ends, so repeated notes sound separate.
NOTE_GAP_SECONDS = 0.02

Frame = tuple[bytes, bytes]  # (left sample, right sample)


@dataclass
class Settings:
    volume: float = 0.4  # 0-1, fraction of the safe amplitude limit
    layout: str = "auto"  # "auto", "split" or "double"
    transpose: float = 0.0  # semitones
    # Notes outside this range are moved by whole octaves until they fit. The
    # real usable range of the actuators has not been measured yet.
    min_hz: float = 60.0
    max_hz: float = 1300.0


def max_polyphony(notes: list[Note]) -> int:
    changes = sorted([(note.start, 1) for note in notes] + [(note.end, -1) for note in notes])
    count = most = 0
    for _, change in changes:  # at equal times, -1 sorts first: ends before starts
        count += change
        most = max(most, count)
    return most


def choose_voices(notes: list[Note], layout: str):
    if layout == "auto":
        layout = "double" if max_polyphony(notes) <= len(DOUBLE_VOICES) else "split"
    if layout == "double":
        return DOUBLE_VOICES
    if layout == "split":
        return SPLIT_VOICES
    raise ValueError(f"unknown layout '{layout}'")


def assign_voices(notes: list[Note], voice_count: int) -> tuple[list[list[Note]], int]:
    """Give every note a voice. Returns (notes per voice, number of notes cut short).

    When all voices are busy, the highest and lowest notes are kept, because
    they are usually the melody and the bass. The oldest note in between gives way.
    """
    per_voice: list[list[Note]] = [[] for _ in range(voice_count)]
    cut_short = 0
    for note in sorted(notes, key=lambda note: (note.start, -note.pitch)):
        free = [voice for voice in per_voice if not voice or voice[-1].end <= note.start]
        if free:
            free[0].append(note)
            continue
        cut_short += 1
        # None stands for the new note itself, which may also be the one to give way.
        contenders = [(note, None)] + [(voice[-1], voice) for voice in per_voice]
        contenders.sort(key=lambda contender: contender[0].pitch)
        victim, voice = min(contenders[1:-1], key=lambda contender: contender[0].start)
        if voice is None:
            continue
        if victim.start < note.start:
            voice[-1] = replace(victim, duration=note.start - victim.start)
        else:
            voice.pop()  # both start together, so the older one never sounds
        voice.append(note)
    return per_voice, cut_short


def fit_to_range(hz: float, settings: Settings) -> float:
    while hz < settings.min_hz:
        hz *= 2
    while hz > settings.max_hz:
        hz /= 2
    return hz


def amplitude_for(loudness: float, settings: Settings) -> int:
    volume = max(0.0, min(1.0, settings.volume))
    return round(volume * (0.5 + 0.5 * loudness) * protocol.AMPLITUDE_HARD_LIMIT)


def frames_from_bands(bands) -> Frame:
    """bands[side][band] = (code, amplitude) -> one sample per side."""
    return tuple(
        protocol.encode_sample(side[0][0], side[0][1], side[1][0], side[1][1]) for side in bands
    )


def render(notes: list[Note], settings: Settings) -> tuple[list[Frame], int]:
    """Render notes to rumble frames. Returns (frames, number of notes cut short)."""
    if not notes:
        return [], 0
    voices = choose_voices(notes, settings.layout)
    per_voice, cut_short = assign_voices(notes, len(voices))
    total_frames = int(max(note.end for note in notes) / protocol.SAMPLE_PERIOD_SECONDS) + 1
    positions = [0] * len(voices)
    frames = []
    for index in range(total_frames):
        now = index * protocol.SAMPLE_PERIOD_SECONDS
        bands = [[(REST_CODES[0], 0), (REST_CODES[1], 0)] for _ in (LEFT, RIGHT)]
        for voice_index, (sides, band) in enumerate(voices):
            voice_notes = per_voice[voice_index]
            while positions[voice_index] < len(voice_notes) and voice_notes[positions[voice_index]].end <= now:
                positions[voice_index] += 1
            if positions[voice_index] == len(voice_notes):
                continue
            note = voice_notes[positions[voice_index]]
            gap = min(NOTE_GAP_SECONDS, note.duration / 4)
            if not note.start <= now < note.end - gap:
                continue
            hz = fit_to_range(pitch_to_hz(note.pitch + settings.transpose), settings)
            for side in sides:
                bands[side][band] = (protocol.hz_to_code(hz), amplitude_for(note.loudness, settings))
        frames.append(frames_from_bands(bands))
    return frames, cut_short


def steady_frames(code: int, amplitude: int, seconds: float, sides=(LEFT, RIGHT), band_indexes=(0,)) -> list[Frame]:
    """Frames for one constant tone, used by the tone and sweep commands."""
    bands = [[(REST_CODES[0], 0), (REST_CODES[1], 0)] for _ in (LEFT, RIGHT)]
    for side in sides:
        for band in band_indexes:
            bands[side][band] = (code, amplitude)
    return [frames_from_bands(bands)] * max(1, round(seconds / protocol.SAMPLE_PERIOD_SECONDS))


def play(frames: list[Frame], controller) -> None:
    """Send frames at one per 4 ms. If we fall far behind, skip ahead instead of rushing."""
    period = protocol.SAMPLE_PERIOD_SECONDS
    started = time.perf_counter()
    index = 0
    while index < len(frames):
        controller.send_samples(*frames[index])
        index += 1
        late_by = time.perf_counter() - (started + index * period)
        if late_by < 0:
            time.sleep(-late_by)
        elif late_by > 0.05:
            index = int((time.perf_counter() - started) / period)
