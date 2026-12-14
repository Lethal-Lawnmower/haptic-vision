"""Play MIDI files as ordinary music on the default sound output (not the controller).

Usage: .venv/bin/python tools/listen.py SECONDS FILE [FILE ...]

Before each track come quiet beeps that count it: one for the first, two for the
second. Needs fluidsynth, ffmpeg and nix, which fetches the free FluidR3 sound set
(MIT licence). Levels are kept low so a screen reader stays audible.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import numpy

RATE = 48000
PEAK = 0.25  # about -12 dB
LOUDNESS = 0.05  # average level, about -26 dB


def sound_set() -> Path:
    command = ["nix", "--extra-experimental-features", "nix-command flakes"]
    command += ["build", "--no-link", "--print-out-paths", "nixpkgs#soundfont-fluid"]
    folder = Path(subprocess.run(command, capture_output=True, text=True, check=True).stdout.strip())
    return next(folder.rglob("*.sf2"))


def render(midi: str, seconds: float, font: Path):
    """Stereo samples, starting at the first audible note."""
    with tempfile.TemporaryDirectory() as folder:
        wave = Path(folder) / "song.wav"
        subprocess.run(["fluidsynth", "-ni", "-q", "-r", str(RATE), "-F", wave, font, midi], check=True, capture_output=True)
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", wave, "-t", str(seconds + 10), "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"],
            check=True, capture_output=True,
        ).stdout
    audio = numpy.frombuffer(raw, "<f4").reshape(-1, 2)
    loud = numpy.nonzero(numpy.abs(audio).max(axis=1) > 0.003)[0]
    if not len(loud):
        raise SystemExit(f"{midi}: silent")
    audio = audio[loud[0] : loud[0] + int(seconds * RATE)].copy()
    audio *= min(LOUDNESS / numpy.sqrt((audio**2).mean()), PEAK / numpy.abs(audio).max())
    fade = min(len(audio), RATE // 2)
    audio[-fade:] *= numpy.linspace(1, 0, fade)[:, None]
    return audio


def beeps(count: int):
    times = numpy.arange(int(0.12 * RATE)) / RATE
    beep = 0.06 * numpy.sin(2 * numpy.pi * 880 * times) * numpy.sin(numpy.pi * times / times[-1])
    once = numpy.concatenate([beep, numpy.zeros(int(0.15 * RATE))])
    track = numpy.concatenate([numpy.tile(once, count), numpy.zeros(int(0.6 * RATE))])
    return numpy.column_stack([track, track])


def main() -> None:
    seconds, files = float(sys.argv[1]), sys.argv[2:]
    font = sound_set()
    parts = []
    for number, name in enumerate(files, 1):
        parts += [beeps(number), render(name, seconds, font), numpy.zeros((int(1.5 * RATE), 2))]
        print(number, name, flush=True)
    audio = numpy.concatenate(parts).astype("<f4")
    command = ["pw-cat", "--playback", "--raw", "--format", "f32", "--rate", str(RATE), "--channels", "2", "-"]
    subprocess.run(command, input=audio.tobytes(), check=True)


main()
