"""The bounce effects, checked as signals. Nothing here touches a controller."""

import unittest

import numpy

from haptic_vision import bouncing


def loudness(signal, first: float, last: float) -> float:
    part = signal[int(first * 48000) : int(last * 48000)]
    return float(numpy.sqrt((part**2).mean()))


class BounceTests(unittest.TestCase):
    def test_squeezing_raises_the_pitch(self):
        for spring in (bouncing.TRAMPOLINE, bouncing.POGO, bouncing.JELLY):
            down = bouncing.squeeze(bouncing.Spring(**{**vars(spring), "thump": (), "coils": 0}), 1.0, 1.0)
            crossings = numpy.flatnonzero(numpy.diff(numpy.sign(down)))
            gaps = numpy.diff(crossings)
            self.assertLess(gaps[len(gaps) // 2], 0.8 * gaps[0])

    def test_the_air_is_silent_between_bounces(self):
        spring = bouncing.TRAMPOLINE
        felt = bouncing.bounces(spring, [1.0, 1.0], [0.5, 0.5])
        wobble_over = spring.contact_seconds + 5 * spring.wobble_seconds
        self.assertLess(wobble_over, spring.contact_seconds + spring.air_seconds)
        aloft = spring.contact_seconds + spring.air_seconds - 0.31
        self.assertLess(loudness(felt, aloft - 0.05, aloft), 0.02)
        self.assertGreater(loudness(felt, 0, spring.contact_seconds), 0.3)

    def test_pogo_travels_and_jelly_rocks_between_the_hands(self):
        hops = bouncing.bounces(bouncing.POGO, [1.0, 1.0], [0.05, 0.95])
        self.assertGreater(abs(hops[:8000, 0]).max(), 5 * abs(hops[:8000, 1]).max())
        self.assertGreater(abs(hops[-20000:, 1]).max(), 5 * abs(hops[-20000:, 0]).max())
        wobble = bouncing.bounces(bouncing.JELLY, [1.0], [0.5])[int(0.31 * 48000) :]
        blocks = [(part**2).mean(axis=0) for part in numpy.array_split(wobble[:24000], 20)]
        self.assertTrue(any(left > 1.5 * right for left, right in blocks) and any(right > 1.5 * left for left, right in blocks))

    def test_rolling_crosses_over_and_slows_to_a_stop(self):
        for roller in (bouncing.JELLY_ROLL, bouncing.BARREL_ROLL):
            away = bouncing.roll(roller, 0.1, 0.9)
            first, late = away[:24000], away[int((roller.roll_seconds - 0.7) * 48000) : int(roller.roll_seconds * 48000)]
            self.assertGreater((first[:, 0] ** 2).sum(), 2 * (first[:, 1] ** 2).sum())
            self.assertGreater((late[:, 1] ** 2).sum(), 2 * (late[:, 0] ** 2).sum())
            self.assertGreater(loudness(away, 0, 1), 3 * loudness(away, len(away) / 48000 - 0.5, len(away) / 48000))


if __name__ == "__main__":
    unittest.main()
