"""Haptics that start the moment something happens, for use in games.

A stream to the controller stays open and is fed 5 ms at a time, so a new effect
joins in almost at once instead of waiting for a player program to start.
"""

import contextlib
import subprocess
import threading

import numpy

from . import alsa_volume, dualsense, headset, motors, steam_controller
from .controller import ControllerError
from .feel import SAMPLE_RATE

BLOCK = SAMPLE_RATE // 200


class LiveHaptics:
    def __init__(self):
        self.soften = False  # round off overlapping effects instead of cutting them flat
        self.voice = None  # optional: an object whose block(count) gives continuous sound
        self._sink = dualsense.ready_sink()
        self._waiting = numpy.zeros((0, 2))
        self._lock = threading.Lock()
        self._running = True

    def __enter__(self):
        self._volume = alsa_volume.raised()
        return self._open()

    def _open(self):
        self._volume.__enter__()
        command = self._command()
        self._process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
        import fcntl  # Linux only; imported here so the tester app's Windows build can load this module

        fcntl.fcntl(self._process.stdin, fcntl.F_SETPIPE_SZ, 4096)  # a small pipe, so little is queued ahead
        self._feeder = threading.Thread(target=self._feed, daemon=True)
        self._feeder.start()
        return self

    def __exit__(self, *_):
        self._running = False
        self._feeder.join(timeout=2)
        self._process.kill()
        self._process.wait()
        self._volume.__exit__(None, None, None)

    def _command(self) -> list[str]:
        return dualsense.stream_command(self._sink, latency="10ms")

    def _encode(self, block) -> bytes:
        return dualsense.to_motor_audio(block, "both", self._sink["volumes"]).tobytes()

    def play(self, signal, gain: float = 1.0) -> None:
        """Add an effect (left/right columns) to whatever is already playing."""
        with self._lock:
            length = max(len(signal), len(self._waiting))
            mixed = numpy.zeros((length, 2))
            mixed[: len(self._waiting)] = self._waiting
            mixed[: len(signal)] += signal * gain
            self._waiting = mixed

    def waiting(self) -> float:
        """Seconds of effects still to be played."""
        with self._lock:
            return len(self._waiting) / SAMPLE_RATE

    def check(self) -> None:
        if not self._feeder.is_alive() or self._process.poll() is not None:
            raise ControllerError("The stream to the controller stopped. Was it unplugged?")

    def _next_block(self):
        with self._lock:
            block, self._waiting = self._waiting[:BLOCK], self._waiting[BLOCK:]
        full = numpy.zeros((BLOCK, 2))
        full[: len(block)] = block
        if self.voice is not None:
            full += self.voice.block(BLOCK)
        return numpy.tanh(full) if self.soften else numpy.clip(full, -1, 1)

    def _feed(self) -> None:
        while self._running:
            try:
                self._process.stdin.write(self._encode(self._next_block()))
            except OSError:
                return


class LiveSteam(LiveHaptics):
    """The same, on a 2026 Steam Controller. Not yet run on a real one."""

    def __init__(self):
        self.soften = False
        self.voice = None
        self._stream = steam_controller.Stream()
        self._waiting = numpy.zeros((0, 2))
        self._lock = threading.Lock()
        self._running = True

    def __enter__(self):
        self._stream.__enter__()
        self._feeder = threading.Thread(target=self._feed, daemon=True)
        self._feeder.start()
        return self

    def __exit__(self, *_):
        self._running = False
        self._feeder.join(timeout=2)
        self._stream.__exit__(None, None, None)

    def check(self) -> None:
        if not self._feeder.is_alive():
            raise ControllerError("The stream to the controller stopped. Was it unplugged?")

    def _feed(self) -> None:
        try:
            while self._running:
                self._stream.write(self._next_block())
        except ControllerError:
            return  # check() reports it


def open_live() -> LiveHaptics:
    """Live haptics on whichever controller is connected."""
    return LiveSteam() if motors.require() == "steam" else LiveHaptics()


class LiveSound(LiveHaptics):
    """The same, for the normal sound output (the headset), kept quiet for screen readers."""

    def __init__(self, level: float):
        self.soften = False  # round off overlapping effects instead of cutting them flat
        self.voice = None
        self._level = min(1.0, max(0.0, level)) * headset.PEAK
        self._waiting = numpy.zeros((0, 2))
        self._lock = threading.Lock()
        self._running = True

    def __enter__(self):
        self._volume = contextlib.nullcontext()
        return self._open()

    def _command(self) -> list[str]:
        command = ["pw-cat", "--latency", "20ms", "--playback", "--raw", "--format", "f32"]
        return [*command, "--rate", str(SAMPLE_RATE), "--channels", "2", "-"]

    def _encode(self, block) -> bytes:
        return (block * self._level).astype("<f4").tobytes()
