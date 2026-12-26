"""The library's Steam Controller output, against a pretend controller that writes down what it is sent."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy

HOME = Path(__file__).resolve().parent.parent
SOURCES = ["engine", "effects", "library", "controls", "steam_pad", "haptic_vision", "pad_output_linux"]
PERIOD = 31 / 8000


def linear(data):
    """G.711 mu-law back to -1..1."""
    code = ~numpy.frombuffer(data, "u1").astype(int) & 255
    size = ((code & 15) * 8 + 132 << (code >> 4 & 7)) - 132
    return numpy.where(code & 128, -size, size) / 32635


@unittest.skipUnless(shutil.which("g++"), "needs g++")
class SteamController(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.program = f"{cls.folder.name}/pretend"
        files = [str(HOME / f"native/{name}.cpp") for name in SOURCES]
        command = ["g++", "-std=c++17", "-O1", "-Wall", "-Wextra", "-pthread", str(HOME / "tests/pretend_steam.cpp")]
        subprocess.run([*command, *files, "-o", cls.program, "-ldl"], check=True)

    @classmethod
    def tearDownClass(cls):
        cls.folder.cleanup()

    def run_it(self, what):
        out = subprocess.run([self.program, what], capture_output=True, text=True, timeout=30, check=True).stdout
        lines = [line.split(" ", 1) for line in out.splitlines()]
        self.words = {text.split()[0]: (float(at), text) for at, text in lines if not text[0].isdigit() or " " in text}
        self.assertNotIn("FEATURE", self.words)
        self.assertEqual(sum(text == "OPENED" for _, text in lines), 1)
        sent = [(float(at), bytes.fromhex(text)) for at, text in lines if text[0] in "0123456789" and " " not in text]
        return [report for report in sent if report[1][0] == 0x88], [report for report in sent if report[1][0] != 0x88]

    def test_grips(self):
        sound, other = self.run_it("tone")
        self.assertEqual(self.words["controller"][1], "controller 2")
        start, end, again = (self.words[word][0] for word in ("START", "END", "AGAIN"))
        self.assertTrue(all(len(report) == 64 and report[1] == 31 for _, report in sound))
        first = [report for report in sound if report[0] < again]
        self.assertLess(first[0][0] - start, 0.02)
        self.assertLess(first[9][0] - first[0][0], 0.012, "the first 40 ms are handed over at once")
        self.assertAlmostEqual(len(first) * PERIOD, 0.6 + 0.1 + 0.02, delta=0.05)  # it stops after 100 ms of silence
        self.assertLess(first[-1][0] - end, 0.15)
        left = numpy.concatenate([linear(report[2:33]) for _, report in first])
        right = numpy.concatenate([linear(report[33:]) for _, report in first])
        middle = left[800:4400]
        strongest = numpy.argmax(numpy.abs(numpy.fft.rfft(middle * numpy.hanning(len(middle))))) * 8000 / len(middle)
        self.assertAlmostEqual(strongest, 100, delta=3)
        self.assertAlmostEqual(numpy.abs(middle).max(), 0.56 * numpy.tanh(0.5), delta=0.03)
        self.assertLess(numpy.abs(right).max(), 0.002)
        later = [report for report in sound if report[0] > again]
        self.assertGreater(max(numpy.abs(linear(report[33:])).max() for _, report in later), 0.1)
        modes = [(at, report[1]) for at, report in other if report[0] == 0x86]
        self.assertTrue(all(report[2:] == bytes([2, 8]) for _, report in other if report[0] == 0x86))
        self.assertEqual([mode for _, mode in modes], [1, 2, 1, 2, 1])  # cleared, on, off when idle, on, off at the end
        self.assertTrue(end < modes[2][0] < again < modes[3][0] < later[0][0])

    def test_trackpads(self):
        _, other = self.run_it("touch")
        self.assertEqual(self.words["said"][1], "said 1110")
        start, pause = self.words["START"][0], self.words["PAUSE"][0]
        touches = [(at, report) for at, report in other if report[0] != 0x86]
        minus = lambda decibels: 256 - decibels  # noqa: E731
        self.assertEqual(
            [report for _, report in touches],
            [
                bytes([0x83, 0, minus(6), 170, 0, 150, 0, 0, 0, 0]),
                bytes([0x84, 2, minus(12), 244, 1, 120, 0, 44, 1]),
                bytes([0x82, 1, 2, minus(6)]),
                bytes([0x83, 1, minus(12), 170, 0, 100, 0, 0, 0, 0]),
                bytes([0x82, 2, 0, 0]),  # paused
                bytes([0x82, 2, 0, 0]),  # stopped
            ],
        )
        for (at, _), wanted in zip(touches, (0, 0.1, 0.2)):
            self.assertAlmostEqual(at - start, wanted, delta=0.012)
        self.assertLess(touches[4][0] - pause, 0.012)

    def test_unplugged(self):
        self.run_it("gone")
        self.assertEqual(self.words["ready"][1], "ready 0 touch 0")
        self.assertIn("went away", self.words["status"][1])


if __name__ == "__main__":
    unittest.main()
