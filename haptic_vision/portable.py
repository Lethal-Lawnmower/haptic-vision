"""Haptics, triggers and motion through the game library (native/), so the same code runs on Windows and Linux.

The Python program's own way to the controller (live.py, triggers.py, motion.py) uses PipeWire, ALSA and hidraw,
which only exist on Linux. The tester app goes through the game library instead: it already plays on both
systems, reads the motion sensors and sets the triggers. Sound for the headset goes through PortAudio
(the sounddevice package), which also works on both.
"""

import ctypes
import os
import sys
import threading
from pathlib import Path

import numpy

from . import headset
from .feel import SAMPLE_RATE

HERE = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))  # the app's folder when bundled
WINDOWS = sys.platform == "win32"
LIBRARY_NAME = "haptic_vision.dll" if WINDOWS else "libhaptic_vision.so"
BUILD = "windows-x64" if WINDOWS else "linux-x64"
LONGEST = 50 * SAMPLE_RATE  # hv_play takes at most a minute at a time
BLOCK = 240  # what the library asks for at a time: 5 ms

# Settings for hv_set, from haptic_vision.h.
STRENGTH, SIDE, SPEED, AMOUNT = 0, 1, 2, 5


class Pad(ctypes.Structure):
    """hv_pad from haptic_vision.h."""

    _fields_ = [
        ("size", ctypes.c_int),
        ("buttons", ctypes.c_uint),
        ("left_trigger", ctypes.c_float),
        ("right_trigger", ctypes.c_float),
        ("left_x", ctypes.c_float),
        ("left_y", ctypes.c_float),
        ("right_x", ctypes.c_float),
        ("right_y", ctypes.c_float),
        ("turn", ctypes.c_float * 3),
        ("pull", ctypes.c_float * 3),
        ("heading", ctypes.c_float),
        ("turn_speed", ctypes.c_float),
        ("nose_up", ctypes.c_float),
        ("lean_right", ctypes.c_float),
        ("settled", ctypes.c_int),
        ("touching", ctypes.c_int * 2),
        ("touch_x", ctypes.c_float * 2),
        ("touch_y", ctypes.c_float * 2),
    ]


# The library's button bits, by the names the ideas use.
BUTTONS = {
    "cross": 1 << 0, "circle": 1 << 1, "square": 1 << 2, "triangle": 1 << 3,
    "up": 1 << 4, "down": 1 << 5, "left": 1 << 6, "right": 1 << 7,
    "options": 1 << 13,
}  # fmt: skip

MAKE = (ctypes.WINFUNCTYPE if WINDOWS else ctypes.CFUNCTYPE)(None, ctypes.POINTER(ctypes.c_float), ctypes.c_int, ctypes.c_void_p)


def find_library() -> Path:
    """HAPTIC_VISION_LIBRARY if set, then next to the app, then the copy built in native/build."""
    if os.environ.get("HAPTIC_VISION_LIBRARY"):
        return Path(os.environ["HAPTIC_VISION_LIBRARY"])
    for place in (HERE / LIBRARY_NAME, HERE / "native" / "build" / BUILD / LIBRARY_NAME):
        if place.exists():
            return place
    raise OSError(f"The game library ({LIBRARY_NAME}) was not found next to the app.")


class Library:
    """The game library, loaded once. Start it before playing; stop it at the end to put the volume back."""

    def __init__(self, path: Path | None = None):
        path = path or find_library()
        self._lib = lib = ctypes.CDLL(str(path))
        voice, text, number = ctypes.c_int, ctypes.c_char_p, ctypes.c_float
        for name, gives, takes in (
            ("hv_start", None, []),
            ("hv_stop", None, []),
            ("hv_ready", ctypes.c_int, []),
            ("hv_status", ctypes.c_int, [ctypes.c_char_p, ctypes.c_int]),
            ("hv_set", None, [voice, ctypes.c_int, number, number]),
            ("hv_end", None, [voice, number]),
            ("hv_playing", ctypes.c_int, [voice]),
            ("hv_delay", None, [voice, number]),
            ("hv_hold", None, [ctypes.c_int]),
            ("hv_end_all", None, [number]),
            ("hv_master", None, [number]),
            ("hv_effect", voice, [text, number, number]),
            ("hv_effect_name", text, [ctypes.c_int]),
            ("hv_effect_about", text, [ctypes.c_int]),
            ("hv_live", voice, [text, number, number]),
            ("hv_live_name", text, [ctypes.c_int]),
            ("hv_live_about", text, [ctypes.c_int]),
            ("hv_play", voice, [ctypes.POINTER(ctypes.c_float), ctypes.c_int]),
            ("hv_custom", voice, [MAKE, ctypes.c_void_p, number, number]),
            ("hv_trigger_off", ctypes.c_int, [ctypes.c_int]),
            ("hv_trigger_raw", ctypes.c_int, [ctypes.c_int, ctypes.c_char_p]),
            ("hv_read", ctypes.c_int, [ctypes.POINTER(Pad)]),
        ):
            function = getattr(lib, name)
            function.restype, function.argtypes = gives, takes
        self._makers: dict[int, object] = {}  # kept alive while the library may call them
        self.started = False

    # ---- Starting and stopping ----

    def start(self) -> None:
        if not self.started:
            self._lib.hv_start()
            self.started = True

    def stop(self) -> None:
        if self.started:
            self._lib.hv_end_all(0.0)
            self._lib.hv_trigger_off(2)
            self._lib.hv_stop()
            self.started = False
            self._makers.clear()

    def ready(self) -> bool:
        return bool(self._lib.hv_ready())

    def status(self) -> str:
        text = ctypes.create_string_buffer(400)
        self._lib.hv_status(text, len(text))
        return text.value.decode("utf-8", "replace")

    def master(self, strength: float) -> None:
        self._lib.hv_master(float(min(1.0, max(0.0, strength))))

    # ---- Ready-made effects ----

    def _listed(self, names, abouts) -> list[tuple[str, str]]:
        found, index = [], 0
        while (name := names(index)) is not None:
            found.append((name.decode(), (abouts(index) or b"").decode()))
            index += 1
        return found

    def effects(self) -> list[tuple[str, str]]:
        """One-time effects: (name, what it is)."""
        return self._listed(self._lib.hv_effect_name, self._lib.hv_effect_about)

    def lasting(self) -> list[tuple[str, str]]:
        """Lasting effects for hv_live: (name, what it is)."""
        return self._listed(self._lib.hv_live_name, self._lib.hv_live_about)

    def effect(self, name: str, strength: float = 1.0, side: float = 0.5) -> int:
        return self._lib.hv_effect(name.encode(), strength, side)

    def live(self, name: str, strength: float = 1.0, side: float = 0.5) -> int:
        return self._lib.hv_live(name.encode(), strength, side)

    def set(self, voice: int, setting: int, value: float, seconds: float = 0.0) -> None:
        self._lib.hv_set(voice, setting, value, seconds)

    def end(self, voice: int, seconds: float = 0.0) -> None:
        self._lib.hv_end(voice, seconds)
        if seconds <= 0:  # only then does the library promise never to call it again
            self._makers.pop(voice, None)

    def _forget_finished(self) -> None:
        """Let go of callbacks whose voices have faded out. Letting go earlier crashes: the library would call freed code."""
        for voice in [voice for voice in self._makers if not self._lib.hv_playing(voice)]:
            del self._makers[voice]

    def end_all(self, seconds: float = 0.0) -> None:
        self._lib.hv_end_all(seconds)

    def playing(self, voice: int) -> bool:
        return bool(self._lib.hv_playing(voice))

    # ---- Python-made haptics ----

    def play(self, signal, gain: float = 1.0) -> list[int]:
        """Play left/right columns once. Long ones are sent in pieces that follow each other exactly."""
        signal = numpy.clip(numpy.asarray(signal, dtype=numpy.float32).reshape(-1, 2) * gain, -1, 1)
        voices = []
        self._lib.hv_hold(1)
        try:
            for start in range(0, len(signal), LONGEST):
                piece = numpy.ascontiguousarray(signal[start : start + LONGEST])
                voice = self._lib.hv_play(piece.ctypes.data_as(ctypes.POINTER(ctypes.c_float)), len(piece))
                self._lib.hv_delay(voice, start / SAMPLE_RATE)
                voices.append(voice)
        finally:
            self._lib.hv_hold(0)
        return voices

    def steady(self, source, gain: float = 1.0) -> int:
        """Keep playing source.block(count), which gives left/right columns, until end() is called."""

        def make(stereo, frames, _user):
            try:
                block = numpy.clip(source.block(frames) * gain, -1, 1).astype(numpy.float32)
                ctypes.memmove(stereo, block.ctypes.data, block.nbytes)
            except Exception:  # never let an error escape into the library's thread
                ctypes.memset(stereo, 0, frames * 8)

        self._forget_finished()
        maker = MAKE(make)
        voice = self._lib.hv_custom(maker, None, 1.0, 0.5)
        self._makers[voice] = maker
        return voice

    # ---- Triggers and motion ----

    def trigger(self, effect: bytes, which: int = 2) -> None:
        """An effect made by triggers.py (OFF, resistance, breaking_point, kickback) on the left, right or both."""
        self._lib.hv_trigger_raw(which, bytes(effect).ljust(11, b"\0")[:11])

    def read(self) -> Pad | None:
        pad = Pad()
        pad.size = ctypes.sizeof(Pad)
        return pad if self._lib.hv_read(ctypes.byref(pad)) else None


class Headset:
    """Sound in the normal output, kept quiet so a screen reader stays easy to hear. Optional: without PortAudio
    it stays silent."""

    def __init__(self, level: float = 0.5):
        self.level = level
        self.voice = None  # optional: an object whose block(count) gives continuous sound
        self._waiting = numpy.zeros((0, 2), dtype=numpy.float32)
        self._lock = threading.Lock()
        self._stream = None
        self.problem = ""
        try:
            import sounddevice

            self._stream = sounddevice.OutputStream(
                samplerate=SAMPLE_RATE, channels=2, dtype="float32", blocksize=BLOCK, callback=self._fill
            )
            self._stream.start()
        except Exception as error:  # no PortAudio, or no output device
            self.problem = str(error)

    def close(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream.close()
            self._stream = None

    def play(self, signal, already_level: bool = True) -> None:
        """Add a stereo effect. Recorded scenes come at any loudness: pass already_level=False to even them out."""
        signal = numpy.asarray(signal, dtype=numpy.float32).reshape(-1, 2)
        if not already_level:
            signal = headset.comfortable(signal) / headset.PEAK
        with self._lock:
            length = max(len(signal), len(self._waiting))
            mixed = numpy.zeros((length, 2), dtype=numpy.float32)
            mixed[: len(self._waiting)] = self._waiting
            mixed[: len(signal)] += signal
            self._waiting = mixed

    def clear(self) -> None:
        with self._lock:
            self._waiting = numpy.zeros((0, 2), dtype=numpy.float32)
        self.voice = None

    def _fill(self, outdata, frames, _time, _status) -> None:
        with self._lock:
            block, self._waiting = self._waiting[:frames], self._waiting[frames:]
        full = numpy.zeros((frames, 2), dtype=numpy.float32)
        full[: len(block)] = block
        voice = self.voice
        if voice is not None:
            try:
                full += voice.block(frames)
            except Exception:
                self.voice = None
        outdata[:] = numpy.clip(full * min(1.0, max(0.0, self.level)) * headset.PEAK, -1, 1)
