"""The library in native/, through its public functions, without a controller. Build it first: native/build.sh linux"""

import ctypes
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path

import numpy

from haptic_vision import motion, triggers

LIBRARY = Path(__file__).resolve().parent.parent / "native/build/linux-x64/libhaptic_vision.so"
RATE = 48000
STRENGTH, SIDE, SPEED, WOBBLE, WOBBLE_DEPTH, AMOUNT = range(6)
TONE_HZ, KNOCK_RATE = 8, 22
MAKE = ctypes.CFUNCTYPE(None, ctypes.POINTER(ctypes.c_float), ctypes.c_int, ctypes.c_void_p)


def load():
    library = ctypes.CDLL(str(LIBRARY))
    number, real, text = ctypes.c_int, ctypes.c_float, ctypes.c_char_p
    for name, gives, takes in (
        ("tap", number, [real] * 4), ("grains", number, [real] * 6), ("effect", number, [text, real, real]),
        ("live", number, [text, real, real]), ("set", None, [number, number, real, real]), ("get", real, [number, number]),
        ("end", None, [number, real]), ("playing", number, [number]), ("pause", None, [number, number]),
        ("delay", None, [number, real]), ("hold", None, [number]), ("end_all", None, [real]), ("master", None, [real]),
        ("effect_name", text, [number]), ("effect_about", text, [number]), ("live_name", text, [number]),
        ("live_about", text, [number]), ("play", number, [ctypes.POINTER(real), number]),
        ("sound_new", number, [ctypes.POINTER(real), number, number, number]), ("sound_load", number, [text]),
        ("sound_play", number, [number, number, real, real]), ("sound_free", None, [number]),
        ("custom", number, [MAKE, ctypes.c_void_p, real, real]), ("render", number, [ctypes.POINTER(real), number]),
        ("status", number, [text, number]), ("version", number, []),
        ("trigger_wall", number, [number] * 4), ("trigger_resist", number, [number] * 3),
    ):  # fmt: skip
        function = getattr(library, "hv_" + name)
        function.restype, function.argtypes = gives, takes
    return library


def names(at):
    found = []
    while name := at(len(found)):
        found.append(name)
    return found


def pitch(signal):
    return numpy.argmax(numpy.abs(numpy.fft.rfft(signal * numpy.hanning(len(signal))))) * RATE / len(signal)


@unittest.skipUnless(LIBRARY.exists(), "native/build.sh linux has not been run")
class Library(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hv = load()

    def setUp(self):
        self.hv.hv_hold(0)
        self.hv.hv_pause(0, 0)
        self.hv.hv_master(1)
        self.render(0.06)
        self.hv.hv_end_all(0)
        self.assertEqual(numpy.abs(self.render(0.02)[-100:]).max(), 0)

    def render(self, seconds, block=480):
        frames = round(seconds * RATE)
        room = (ctypes.c_float * (2 * frames))()
        for at in range(0, frames, block):
            part = ctypes.cast(ctypes.byref(room, 8 * at), ctypes.POINTER(ctypes.c_float))
            self.assertEqual(self.hv.hv_render(part, min(block, frames - at)), 1)
        return numpy.frombuffer(room, "f4").reshape(-1, 2).astype(float)

    def samples(self, values):
        values = numpy.asarray(values, "f4").reshape(-1)
        return values.ctypes.data_as(ctypes.POINTER(ctypes.c_float))

    def test_every_one_time_effect(self):
        all_names = names(self.hv.hv_effect_name)
        self.assertEqual(len(all_names), len(set(all_names)))
        for index, name in enumerate(all_names):
            with self.subTest(name):
                self.assertTrue(self.hv.hv_effect_about(index))
                voice = self.hv.hv_effect(name, 0.8, 0.5)
                out = self.render(6)
                self.assertTrue(numpy.isfinite(out).all())
                self.assertGreater(numpy.abs(out).max(), 0.25)  # some are soft on purpose
                self.assertLess(numpy.abs(out[-1]).max(), 1e-3)
                self.assertFalse(self.hv.hv_playing(voice), "it must end by itself")

    def test_every_lasting_effect(self):
        for index, name in enumerate(names(self.hv.hv_live_name)):
            with self.subTest(name):
                self.assertTrue(self.hv.hv_live_about(index))
                voice = self.hv.hv_live(name, 0.8, 0.5)
                fast = self.render(3)[RATE:]
                self.assertTrue(numpy.isfinite(fast).all())
                self.assertGreater(numpy.abs(fast).max(), 0.05)
                self.hv.hv_set(voice, AMOUNT, 0, 0.1)
                self.assertLess(numpy.abs(self.render(1.5)[-RATE // 4 :]).max(), 0.02, "amount 0 must be silence")
                self.hv.hv_end(voice, 0)
                self.render(0.02)
                self.assertFalse(self.hv.hv_playing(voice))

    def test_sides(self):
        for side, left, right in ((0, 1, 0), (0.5, 1, 1), (1, 0, 1)):
            self.hv.hv_tap(160, 0.02, 0.8, side)
            peaks = numpy.abs(self.render(0.3)).max(axis=0)
            numpy.testing.assert_allclose(peaks, [left * math.tanh(0.8), right * math.tanh(0.8)], atol=0.02)

    def test_steering_a_tone(self):
        voice = self.hv.hv_live(b"tone", 0.5, 0)
        self.hv.hv_set(voice, TONE_HZ, 200, 0)
        self.assertAlmostEqual(pitch(self.render(1)[RATE // 2 :, 0]), 200, delta=3)
        self.hv.hv_set(voice, SPEED, 1.5, 0)
        self.hv.hv_set(voice, SIDE, 1, 0.2)
        out = self.render(1)[RATE // 2 :]
        self.assertAlmostEqual(pitch(out[:, 1]), 300, delta=3)
        self.assertLess(numpy.abs(out[:, 0]).max(), 1e-6)
        self.assertAlmostEqual(self.hv.hv_get(voice, SIDE), 1)
        self.hv.hv_set(voice, STRENGTH, 0, 1)
        self.render(0.5)
        self.assertAlmostEqual(self.hv.hv_get(voice, STRENGTH), 0.25, delta=0.01)

    def test_nothing_clicks(self):
        """Sudden changes may not jump further than a 300 Hz tone moves by itself."""
        voice = self.hv.hv_live(b"tone", 0.9, 0.5)
        self.hv.hv_set(voice, TONE_HZ, 60, 0)
        parts = [self.render(0.101)]
        for change in (
            lambda: self.hv.hv_set(voice, STRENGTH, 0, 0), lambda: self.hv.hv_set(voice, STRENGTH, 0.9, 0),
            lambda: self.hv.hv_pause(voice, 1), lambda: self.hv.hv_pause(voice, 0),
            lambda: self.hv.hv_pause(0, 1), lambda: self.hv.hv_pause(0, 0), lambda: self.hv.hv_end(voice, 0),
        ):  # fmt: skip
            change()
            parts.append(self.render(0.103))
        self.assertLess(numpy.abs(numpy.diff(numpy.concatenate(parts), axis=0)).max(), 0.04)

    def test_pause_and_silence(self):
        voice = self.hv.hv_live(b"tone", 0.8, 0.5)
        self.render(0.1)
        self.hv.hv_pause(0, 1)
        self.assertEqual(numpy.abs(self.render(0.1)[-480:]).max(), 0)
        self.assertTrue(self.hv.hv_playing(voice))
        self.hv.hv_pause(0, 0)
        self.assertGreater(numpy.abs(self.render(0.1)).max(), 0.5)

    def test_exact_rhythm(self):
        self.hv.hv_hold(1)
        for beat in range(4):
            self.hv.hv_delay(self.hv.hv_tap(300, 0.005, 0.9, 0), 0.1 * beat)
        self.assertEqual(numpy.abs(self.render(0.2)).max(), 0, "held voices wait")
        self.hv.hv_hold(0)
        out = numpy.abs(self.render(0.6, block=377)[:, 0])
        starts = [numpy.flatnonzero(out[round(0.1 * beat * RATE) :] > 0.01)[0] for beat in range(4)]
        self.assertLess(max(starts), 60)
        self.assertLessEqual(max(starts) - min(starts), 2)

    def test_own_sounds(self):
        wave_100 = numpy.sin(2 * numpy.pi * 100 * numpy.arange(2400) / 24000)
        sound = self.hv.hv_sound_new(self.samples(wave_100), 2400, 1, 24000)
        once = self.hv.hv_sound_play(sound, 0, 0.5, 0.5)
        self.assertAlmostEqual(pitch(self.render(0.1)[:, 0]), 100, delta=6)
        self.render(0.01)
        self.assertFalse(self.hv.hv_playing(once))
        looped = self.hv.hv_sound_play(sound, 1, 0.5, 0)
        self.hv.hv_sound_free(sound)
        out = self.render(1.05)[2400:, 0]
        self.assertAlmostEqual(pitch(out), 100, delta=2)
        self.assertLess(numpy.abs(numpy.diff(out)).max(), 0.01, "the loop has no seam")
        self.assertTrue(self.hv.hv_playing(looped))
        self.assertEqual(self.hv.hv_sound_play(sound, 0, 1, 0.5), 0)

    def test_wav_files(self):
        with tempfile.TemporaryDirectory() as folder:
            path = folder + "/hände.wav"
            for width in (2, 3, 4):
                with wave.open(path, "wb") as file:
                    file.setparams((2, width, RATE, 0, "NONE", ""))
                    quarter, half = 2 ** (8 * width - 3), 2 ** (8 * width - 2)
                    file.writeframes((quarter.to_bytes(width, "little") + (-half).to_bytes(width, "little", signed=True)) * 4800)
                sound = self.hv.hv_sound_load(path.encode())
                self.assertTrue(sound, width)
                self.hv.hv_sound_play(sound, 0, 1, 0.5)
                numpy.testing.assert_allclose(self.render(0.1)[2000], [math.tanh(0.25), math.tanh(-0.5)], atol=1e-4)
            Path(path).write_bytes(b"RIFF\xff\xff\xff\xffWAVEdata\xff\xff\xff\xff")
            self.assertEqual(self.hv.hv_sound_load(path.encode()), 0)
        self.assertEqual(self.hv.hv_sound_load(b"/nowhere.wav"), 0)
        text = ctypes.create_string_buffer(300)
        self.hv.hv_status(text, 300)
        self.assertIn(b"cannot be opened", text.value)

    def test_own_code(self):
        calls = []

        @MAKE
        def make(stereo, frames, user):
            calls.append(frames)
            for i in range(frames):
                stereo[2 * i] = 0.5
            if len(calls) == 3:
                self.hv.hv_tap(100, 0.01, 0.1, 1)  # calling the library from here is allowed

        voice = self.hv.hv_custom(make, None, 1, 0.5)
        self.addCleanup(self.hv.hv_end, voice, 0)  # before Python lets go of `make`
        out = self.render(0.1)
        numpy.testing.assert_allclose(out[400], [math.tanh(0.5), 0], atol=1e-3)
        self.assertGreater(numpy.abs(out[:, 1]).max(), 0.03, "the tap started from inside")
        self.assertEqual(set(calls), {240})
        count = len(calls)
        self.hv.hv_end(voice, 0)
        self.render(0.1)
        self.assertEqual(len(calls), count)

    def test_bad_numbers_do_no_harm(self):
        bad = float("nan")
        for voice in (self.hv.hv_tap(bad, bad, bad, bad), self.hv.hv_tap(1e30, -5, 1e30, -3), self.hv.hv_live(b"engine", 1e9, bad)):
            for setting in range(-2, 30):
                for value in (bad, float("inf"), -1e30, 1e30):
                    self.hv.hv_set(voice, setting, value, bad)
            out = self.render(0.1)
            self.assertTrue(numpy.isfinite(out).all())
            self.assertLessEqual(numpy.abs(out).max(), 1)
        self.assertEqual(self.hv.hv_effect(b"no such thing", 1, 0.5), 0)
        self.assertEqual(self.hv.hv_effect(None, 1, 0.5), 0)
        self.hv.hv_set(0, 0, 1, 0), self.hv.hv_end(12345678, 0)

    def test_many_voices_leave_room_for_lasting_ones(self):
        started = [self.hv.hv_tap(100, 0.1, 0.1, 0.5) for _ in range(300)]
        self.assertIn(0, started)
        self.assertTrue(self.hv.hv_live(b"wind", 0.5, 0.5))
        self.assertLessEqual(numpy.abs(self.render(0.2)).max(), 1)

    def test_knocks_keep_time(self):
        voice = self.hv.hv_live(b"pulse", 0.9, 0)
        self.hv.hv_set(voice, KNOCK_RATE, 5, 0)
        loud = numpy.abs(self.render(2)[:, 0]) > 0.3
        starts = [at for at in numpy.flatnonzero(loud) if not loud[max(0, at - 2400) : at].any()]
        self.assertEqual(len(starts), 10)
        numpy.testing.assert_allclose(numpy.diff(starts), RATE / 5, atol=5)

    def test_triggers_refuse_nonsense(self):
        for wrong in ((0, 1, 5, 4), (0, 4, 4, 4), (0, 2, 9, 4), (0, 2, 5, 0), (3, 2, 5, 4)):
            self.assertEqual(self.hv.hv_trigger_wall(*wrong), 0)
        self.assertEqual(self.hv.hv_trigger_resist(0, 10, 4), 0)


SOURCE = r"""
#include <cstdio>
#include "controls.h"
using namespace haptics;
static void Show(const unsigned char* bytes) { for (int i = 0; i < kTriggerBytes; ++i) std::printf("%02x", bytes[i]); std::puts(""); }
int main() {
    unsigned char effect[kTriggerBytes], ten[10] = {0, 0, 3, 3, 4, 5, 6, 7, 8, 8};
    TriggerZones(ten, effect); Show(effect);
    TriggerWall(2, 4, 4, effect); Show(effect);
    TriggerHammer(ten, 11, effect); Show(effect);
    Motion motion;
    unsigned char bytes[64];
    if (std::fread(bytes, 1, 41, stdin) != 41 || !motion.Calibrate(bytes, 41)) return 1;
    hv_pad pad = {};
    while (std::fread(bytes, 1, 64, stdin) == 64) motion.Update(bytes), ReadButtons(bytes, &pad);
    motion.Tell(&pad);
    std::printf("%f %f %f %f %d\n", pad.heading, pad.nose_up, pad.lean_right, pad.turn_speed, pad.settled);
    std::printf("%x %.2f %.2f %.2f %.2f %d %.2f %.2f\n", pad.buttons, pad.left_x, pad.left_y, pad.left_trigger, pad.right_trigger,
                pad.touching[0], pad.touch_x[0], pad.touch_y[0]);
}
"""


class SameAsPython(unittest.TestCase):
    """The parts that were ported must agree with the Python that was tried on a real controller."""

    def test_triggers_and_motion(self):
        import shutil
        import subprocess

        if not shutil.which("g++"):
            self.skipTest("no g++")
        random = numpy.random.default_rng(5)
        calibration = bytearray(41)
        struct.pack_into("<17h", calibration, 1, 3, -2, 5, 8800, -8850, 8900, -8790, 8700, -8700, 540, 540, *[0] * 6)
        reports = []
        for number in range(700):
            turn = random.normal(0, 3, 3) if number < 150 else random.normal((300, 900, -200), 400)
            pull = numpy.array([900, 7800, 1700]) + random.normal(0, 60, 3)
            report = bytearray(64)
            report[0:11] = bytes([1, 255, 0, 128, 128, 51, 255, 0, 0x28 - 0x08 + 1, 0x02, 0x02])
            struct.pack_into("<6hI", report, 16, *map(int, turn), *map(int, pull), (2**32 - 4_000_000 + number * 12_000) % 2**32)
            report[33:37] = bytes([0x05, 0xC0, 0x03 | (0x2 << 4), 0x1C])
            reports.append(bytes(report))
        heading = motion.Heading(bytes(calibration))
        for report in reports:
            heading.update(report)
        native = LIBRARY.parents[2]
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "t.cpp").write_text(SOURCE)
            command = ["g++", "-std=c++17", f"-I{native}", f"{folder}/t.cpp", str(native / "controls.cpp"), str(native / "controls_linux.cpp")]
            subprocess.run([*command, "-o", f"{folder}/t", "-pthread"], check=True)
            said = subprocess.run([f"{folder}/t"], input=bytes(calibration) + b"".join(reports), capture_output=True, check=True).stdout
        lines = said.decode().splitlines()
        ten = [0, 0, 3, 3, 4, 5, 6, 7, 8, 8]
        expected = (triggers.resistance(ten), triggers.breaking_point(2, 4, 4), triggers.kickback(ten, 11))
        self.assertEqual(lines[:3], [effect.ljust(11, b"\0").hex() for effect in expected])
        ours = [float(word) for word in lines[3].split()]
        numpy.testing.assert_allclose(ours[:4], [heading.degrees, heading.nose_up, heading.lean_right, heading.turn_speed], atol=1e-3)
        self.assertEqual(ours[4], heading.settled)
        self.assertEqual(lines[4], f"{1 | 1 << 4 | 1 << 7 | 1 << 9 | 1 << 17:x} 1.00 1.00 0.20 1.00 1 0.50 0.42")


if __name__ == "__main__":
    unittest.main()
