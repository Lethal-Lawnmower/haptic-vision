"""Detailed haptics on the 2026 Steam Controller, over a USB cable.

NOT YET RUN ON A REAL CONTROLLER. The byte layouts come from public sources listed in
docs/protocol.md.

It is not a sound device. Recorded sound goes to it as small HID reports: 16-bit, 8 kHz,
left and right. Our effects are made at 48 kHz, so they are filtered and thinned out here.
"""

import glob
import os
import time

import numpy

from .controller import ControllerError

SOURCE_RATE = 48000
RATE = 8000
STEP = SOURCE_RATE // RATE
WIRED_ID = "HID_ID=0003:000028DE:00001302"
VENDOR_PAGE = b"\x06\x00\xff"  # in the report descriptor of the interface that takes haptics

MODE_REPORT, STEREO_REPORT = 0x86, 0x88
OFF, ON = 1, 2
SIXTEEN_BIT_8_KHZ = 0
MOTORS = {"pads": (2,), "grips": (5,), "all": (2, 5)}  # 2: both trackpads, 5: both grips

SAMPLES = 15  # in each report, for each side
SIDE_BYTES = 31  # room for each side in a report; 30 are used
AHEAD_SECONDS = 0.010  # how far ahead of real time reports may be sent
LEVEL = 0.5  # until it has been felt on a real controller, nothing is sent stronger than this


def find_path() -> str | None:
    """The /dev/hidraw file of a Steam Controller on a cable, or None."""
    for folder in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        try:
            with open(f"{folder}/device/uevent") as details, open(f"{folder}/device/report_descriptor", "rb") as layout:
                if WIRED_ID in details.read().upper() and VENDOR_PAGE in layout.read():
                    return f"/dev/{os.path.basename(folder)}"
        except OSError:
            continue  # unplugged while looking
    return None


def mode_report(operation: int, motors: int) -> bytes:
    return bytes([MODE_REPORT, operation, motors, SIXTEEN_BIT_8_KHZ])


def stereo_report(samples) -> bytes:
    """One report from up to SAMPLES rows of left/right 16-bit samples."""
    sides = [samples[:, side].astype("<i2").tobytes().ljust(SIDE_BYTES, b"\0") for side in (0, 1)]
    return bytes([STEREO_REPORT, SAMPLES * 2]) + b"".join(sides)


class Thinner:
    """Turns 48 kHz left/right sound into 8 kHz, piece by piece, without false tones."""

    TAPS = 96

    def __init__(self):
        middle = numpy.arange(self.TAPS) - (self.TAPS - 1) / 2
        cutoff = 0.42 / STEP  # a little under half the new rate
        self._filter = 2 * cutoff * numpy.sinc(2 * cutoff * middle) * numpy.hamming(self.TAPS)
        self._filter /= self._filter.sum()
        self._held = numpy.zeros((self.TAPS - 1, 2))

    def feed(self, sound):
        held = numpy.concatenate([self._held, sound])
        ready = max(0, (len(held) - self.TAPS) // STEP + 1)
        if not ready:
            self._held = held
            return numpy.zeros((0, 2))
        windows = numpy.lib.stride_tricks.sliding_window_view(held, self.TAPS, axis=0)[::STEP]
        self._held = held[ready * STEP :]
        return windows @ self._filter


class Stream:
    """An open Steam Controller. write() takes 48 kHz left/right sound and waits as needed to stay on time."""

    def __init__(self, motors: str = "all", path: str | None = None):
        self._motors = MOTORS[motors]
        self._path = path or find_path()
        if self._path is None:
            raise ControllerError("No Steam Controller (2026) found. Plug it in with a USB-C cable and try again.")

    def __enter__(self):
        try:
            self._file = os.open(self._path, os.O_WRONLY)
        except OSError as error:
            raise ControllerError(f"Could not open the Steam Controller: {error}") from error
        self._thinner = Thinner()
        self._waiting = numpy.zeros((0, 2))
        try:
            self._switch(OFF)
            time.sleep(0.01)
            self._switch(ON)
        except BaseException:
            self._close()
            raise
        self._due = time.monotonic()
        return self

    def __exit__(self, *_):
        self._close()

    def _close(self) -> None:
        try:
            self._switch(OFF)
        except ControllerError:
            pass  # unplugged: nothing left to silence
        finally:
            os.close(self._file)

    def _switch(self, operation: int) -> None:
        for motors in self._motors:
            self._send(mode_report(operation, motors))

    def _send(self, report: bytes) -> None:
        try:
            os.write(self._file, report)
        except OSError as error:
            raise ControllerError(f"The Steam Controller stopped answering. Was it unplugged? ({error})") from error

    def write(self, sound) -> None:
        self._waiting = numpy.concatenate([self._waiting, self._thinner.feed(sound)])
        while len(self._waiting) >= SAMPLES:
            part, self._waiting = self._waiting[:SAMPLES], self._waiting[SAMPLES:]
            now = time.monotonic()
            if self._due > now + AHEAD_SECONDS:
                time.sleep(self._due - now - AHEAD_SECONDS)
            self._due = max(self._due, now) + SAMPLES / RATE  # after a stall, do not rush to catch up
            self._send(stereo_report(numpy.clip(part, -1, 1) * LEVEL * 32767))

    def finish(self) -> None:
        """Push out what is still held back, and let it play."""
        self.write(numpy.zeros((Thinner.TAPS + SAMPLES * STEP, 2)))
        time.sleep(max(0.0, self._due - time.monotonic()) + 0.02)


def play_signal(signal, side: str = "both", motors: str = "all") -> None:
    """Play a 48 kHz signal, mono or left/right (full strength = 1)."""
    if signal.ndim == 1:
        signal = numpy.outer(signal, {"left": (1, 0), "right": (0, 1), "both": (1, 1)}[side])
    with Stream(motors) as stream:
        for start in range(0, len(signal), SOURCE_RATE // 20):
            stream.write(signal[start : start + SOURCE_RATE // 20])
        stream.finish()
