"""The digging effects, checked as signals. Nothing here touches a controller."""

import unittest

import numpy

from haptic_vision import digging


def power(signal, first: float, last: float):
    return (signal[int(first * 48000) : int(last * 48000)] ** 2).mean(axis=0)


class DiggingTests(unittest.TestCase):
    def test_paws_take_turns(self):
        felt, _ = digging.dog(1.0)
        hands = [left > right for left, right in (power(felt, 0.2 + n * 0.15, 0.3 + n * 0.15) for n in range(8))]
        self.assertGreaterEqual(sum(a != b for a, b in zip(hands, hands[1:])), 5)

    def test_the_drill_bites_then_breaks_through(self):
        felt, _ = digging.drill(1.0)
        idle, cutting, through, stopped = (power(felt, *span).sum() for span in ((1.1, 1.5), (3, 5), (9.9, 10.5), (12.3, 12.5)))
        self.assertGreater(cutting, 2 * idle)
        self.assertGreater(cutting, 2 * through)
        self.assertLess(stopped, 0.001)


if __name__ == "__main__":
    unittest.main()
