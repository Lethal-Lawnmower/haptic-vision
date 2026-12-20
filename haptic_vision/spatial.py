"""3D sound for the headset through Steam Audio (Valve, Apache 2.0), when a copy of it is found.

Steam Audio is not included in the source. Put its library at ~/.local/share/haptic-vision/libphonon.so
(phonon.dll on Windows), or name it with the environment variable HAPTIC_VISION_PHONON. The tester app carries its
own copy. Written for Steam Audio 4.8.
Only its binaural effect is used: one mono sound placed at a direction around the listener's head.
"""

import ctypes
import math
import os
import sys
from pathlib import Path

import numpy

from .feel import SAMPLE_RATE

VERSION = (4 << 16) | (8 << 8) | 1
AVX2 = 3
BILINEAR = 1


class Vector(ctypes.Structure):
    _fields_ = [("x", ctypes.c_float), ("y", ctypes.c_float), ("z", ctypes.c_float)]


class ContextSettings(ctypes.Structure):
    _fields_ = [
        ("version", ctypes.c_uint32), ("log", ctypes.c_void_p), ("allocate", ctypes.c_void_p),
        ("free", ctypes.c_void_p), ("simd", ctypes.c_int), ("flags", ctypes.c_int),
    ]  # fmt: skip


class AudioSettings(ctypes.Structure):
    _fields_ = [("rate", ctypes.c_int32), ("frame", ctypes.c_int32)]


class HRTFSettings(ctypes.Structure):
    _fields_ = [
        ("type", ctypes.c_int), ("sofa_name", ctypes.c_char_p), ("sofa_data", ctypes.c_void_p),
        ("sofa_size", ctypes.c_int), ("volume", ctypes.c_float), ("norm", ctypes.c_int),
    ]  # fmt: skip


class BinauralSettings(ctypes.Structure):
    _fields_ = [("hrtf", ctypes.c_void_p)]


class BinauralParams(ctypes.Structure):
    _fields_ = [
        ("direction", Vector), ("interpolation", ctypes.c_int), ("blend", ctypes.c_float),
        ("hrtf", ctypes.c_void_p), ("delays", ctypes.c_void_p),
    ]  # fmt: skip


class Buffer(ctypes.Structure):
    _fields_ = [("channels", ctypes.c_int32), ("samples", ctypes.c_int32), ("data", ctypes.POINTER(ctypes.POINTER(ctypes.c_float)))]


def library_path() -> Path:
    """HAPTIC_VISION_PHONON if set, then a copy inside the tester app, then the user's own copy."""
    name = "phonon.dll" if sys.platform == "win32" else "libphonon.so"
    if os.environ.get("HAPTIC_VISION_PHONON"):
        return Path(os.environ["HAPTIC_VISION_PHONON"])
    bundled = Path(getattr(sys, "_MEIPASS", "")) / name
    return bundled if hasattr(sys, "_MEIPASS") and bundled.exists() else Path.home() / ".local/share/haptic-vision" / name


def available() -> bool:
    return library_path().is_file()


def direction(right_degrees: float, up_degrees: float) -> tuple[float, float, float]:
    """Steam Audio's directions: x to the right, y up, and ahead is -z."""
    right, up = math.radians(right_degrees), math.radians(up_degrees)
    return math.sin(right) * math.cos(up), math.sin(up), -math.cos(right) * math.cos(up)


class Binaural:
    """Places a mono source around the head. source.block(count) gives (count, 2); its left column is used."""

    def __init__(self, source, frame: int):
        self.source, self.frame = source, frame
        self.where = direction(0, 0)
        self.lib = lib = ctypes.CDLL(str(library_path()))
        for name in ("iplContextCreate", "iplHRTFCreate", "iplBinauralEffectCreate"):
            getattr(lib, name).restype = ctypes.c_int
        self.context, self.hrtf, self.effect = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
        check(lib.iplContextCreate(ctypes.byref(ContextSettings(VERSION, None, None, None, AVX2, 0)), ctypes.byref(self.context)))
        audio = AudioSettings(SAMPLE_RATE, frame)
        hrtf = HRTFSettings(0, None, None, 0, 1.0, 0)
        check(lib.iplHRTFCreate(self.context, ctypes.byref(audio), ctypes.byref(hrtf), ctypes.byref(self.hrtf)))
        check(lib.iplBinauralEffectCreate(self.context, ctypes.byref(audio), ctypes.byref(BinauralSettings(self.hrtf)), ctypes.byref(self.effect)))
        self.mono = numpy.zeros(frame, numpy.float32)
        self.stereo = numpy.zeros((2, frame), numpy.float32)
        pointer = ctypes.POINTER(ctypes.c_float)
        self.ins = (pointer * 1)(self.mono.ctypes.data_as(pointer))
        self.outs = (pointer * 2)(*(row.ctypes.data_as(pointer) for row in self.stereo))
        self.waiting = numpy.zeros((0, 2))

    def place(self, right_degrees: float, up_degrees: float) -> None:
        self.where = direction(right_degrees, up_degrees)

    def block(self, count: int):
        while len(self.waiting) < count:
            self.mono[:] = self.source.block(self.frame)[:, 0] * math.sqrt(2)  # undo the middle position's split
            params = BinauralParams(Vector(*self.where), BILINEAR, 1.0, self.hrtf, None)
            self.lib.iplBinauralEffectApply(
                self.effect, ctypes.byref(params), ctypes.byref(Buffer(1, self.frame, self.ins)), ctypes.byref(Buffer(2, self.frame, self.outs))
            )
            self.waiting = numpy.concatenate([self.waiting, self.stereo.T.astype(float)])
        out, self.waiting = self.waiting[:count], self.waiting[count:]
        return out


def check(status: int) -> None:
    if status != 0:
        raise RuntimeError(f"Steam Audio could not start (error {status}).")
