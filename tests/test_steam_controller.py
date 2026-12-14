"""The Steam Controller output, checked against a pretend controller (a pipe). No real one has been used."""

import os
import threading
import time
import unittest
from unittest import mock

import numpy

from haptic_vision import dualsense, live, motors, steam_controller as steam
from haptic_vision.controller import ControllerError


def tone(hz, seconds=0.5):
    return numpy.sin(2 * numpy.pi * hz * numpy.arange(int(seconds * 48000)) / 48000)


class PretendController:
    """Collects the reports written to it."""

    def __enter__(self):
        self.folder = __import__("tempfile").TemporaryDirectory()
        self.path = self.folder.name + "/controller"
        os.mkfifo(self.path)
        self.data = b""
        self.reader = threading.Thread(target=self._read)
        self.reader.start()
        return self

    def _read(self):
        with open(self.path, "rb", buffering=0) as pipe:
            while part := pipe.read(65536):
                self.data += part

    def __exit__(self, *_):
        self.reader.join(timeout=5)
        self.folder.cleanup()

    def reports(self):
        found, rest = [], self.data
        while rest:
            size = 4 if rest[0] == steam.MODE_REPORT else 64
            found.append(rest[:size])
            rest = rest[size:]
        return found

    def sound(self):
        sound = [r for r in self.reports() if r[0] == steam.STEREO_REPORT]
        return [numpy.frombuffer(b"".join(r[at : at + 30] for r in sound), "<i2") for at in (2, 33)]


class SteamController(unittest.TestCase):
    def play(self, signal, *args):
        with PretendController() as pad, mock.patch.object(steam, "find_path", lambda: pad.path):
            steam.play_signal(signal, *args)
        return pad

    def test_report_layout(self):
        report = steam.stereo_report(numpy.column_stack([numpy.arange(15), -numpy.arange(15)]))
        self.assertEqual(len(report), 64)
        self.assertEqual(report[:6], bytes([0x88, 30, 0, 0, 1, 0]))
        self.assertEqual(report[33:37], b"\0\0\xff\xff")  # the right side always starts at byte 33

    def test_motors_are_switched_on_first_and_always_off_at_the_end(self):
        reports = self.play(tone(160, 0.05)).reports()
        off, on = [bytes([0x86, 1, m, 0]) for m in (2, 5)], [bytes([0x86, 2, m, 0]) for m in (2, 5)]
        self.assertEqual(reports[:4], off + on)
        self.assertEqual(reports[-2:], off)

    def test_motors_are_switched_off_after_an_error(self):
        with PretendController() as pad:
            with self.assertRaises(KeyboardInterrupt), steam.Stream(path=pad.path):
                raise KeyboardInterrupt
        self.assertEqual(pad.reports()[-1], bytes([0x86, 1, 5, 0]))

    def test_pitch_side_and_strength_survive(self):
        left, right = self.play(tone(200), "left", "grips").sound()
        self.assertFalse(right.any())
        loudest = numpy.argmax(numpy.abs(numpy.fft.rfft(left))) * steam.RATE / len(left)
        self.assertAlmostEqual(loudest, 200, delta=4)
        self.assertAlmostEqual(numpy.abs(left).max() / 32767, steam.LEVEL, delta=0.02)

    def test_sound_too_high_for_8_khz_does_not_come_back_as_a_low_tone(self):
        left, _ = self.play(tone(7900)).sound()  # would fold down to 100 Hz
        self.assertLess(numpy.abs(left[50:-50]).max() / 32767, 0.01)

    def test_pieces_join_without_a_seam(self):
        sound = numpy.column_stack([tone(150, 0.1)] * 2)
        whole, pieces = steam.Thinner(), steam.Thinner()
        joined = numpy.concatenate([pieces.feed(sound[at : at + 37]) for at in range(0, len(sound), 37)])
        numpy.testing.assert_allclose(joined, whole.feed(sound), atol=1e-12)

    def test_plays_in_real_time(self):
        began = time.monotonic()
        self.play(tone(160, 0.5))
        self.assertAlmostEqual(time.monotonic() - began, 0.55, delta=0.12)

    def test_live_effects(self):
        with PretendController() as pad, mock.patch.object(steam, "find_path", lambda: pad.path):
            with live.LiveSteam() as haptics:
                haptics.play(numpy.column_stack([tone(160, 0.1)] * 2))
                time.sleep(0.25)
                haptics.check()
        self.assertGreater(numpy.abs(pad.sound()[1]).max(), 10000)

    def test_choosing_a_controller(self):
        def connected(sink, path):
            return mock.patch.multiple(motors, dualsense=mock.Mock(find_sink=lambda: sink),
                                       steam_controller=mock.Mock(find_path=lambda: path))
        with connected(None, "/dev/x"):
            self.assertEqual(motors.find(), "steam")
        with connected({}, None), self.assertRaises(ControllerError):
            motors.require()
        with connected({"serial": 1}, "/dev/x"):
            with self.assertRaises(ControllerError):
                motors.find()
            with mock.patch.object(motors, "chosen", "steam"):
                self.assertEqual(motors.require(), "steam")


if __name__ == "__main__":
    unittest.main()
