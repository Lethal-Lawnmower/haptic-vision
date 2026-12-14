"""Play sound on the normal output (the headset) alongside haptics on the controller."""

import contextlib
import subprocess
import tempfile

import numpy

from .feel import SAMPLE_RATE

PEAK = 0.25  # kept low so a screen reader stays easy to hear
LOUDNESS = 0.05


def comfortable(sound):
    """Scale to a modest level, whatever the input level was."""
    average = numpy.sqrt((sound**2).mean())
    peak = numpy.abs(sound).max()
    return sound * min(LOUDNESS / average, PEAK / peak) if peak > 0 else sound


@contextlib.contextmanager
def playing(sound):
    """Play a stereo signal in the background; it stops if the haptics stop early."""
    audio = comfortable(sound).astype("<f4").tobytes()
    command = ["pw-cat", "--playback", "--raw", "--format", "f32", "--rate", str(SAMPLE_RATE), "--channels", "2", "-"]
    with tempfile.TemporaryFile() as file:
        file.write(audio)
        file.seek(0)
        process = subprocess.Popen(command, stdin=file, stderr=subprocess.DEVNULL)
        try:
            yield
            process.wait(timeout=5)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
