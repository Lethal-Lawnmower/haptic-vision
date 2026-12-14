"""The messages from Bejeweled 3 Access, turned into effects. No game or controller needed."""

import contextlib
import io
import socket
import unittest
from unittest import mock

import numpy

from haptic_vision import bejeweled, settings


def sides(effect):
    return numpy.abs(effect).max(axis=0)


class TranslatorTests(unittest.TestCase):
    def setUp(self):
        self.translator = bejeweled.Translator(settings.load()["bejeweled"], numpy.random.default_rng(2))

    def test_every_message_gives_a_usable_effect(self):
        messages = [f"cursor {c} 3 {colour} {flags}" for c in (0, 7) for colour in range(-1, 7) for flags in (0, 1, 2, 4, 5)]
        messages += [f"clear {n} {c} {chain}" for n in (1, 3, 5, 64) for c in (0, 3.5, 7) for chain in (1, 4, 30)]
        messages += [f"boom {c} 2 {flags}" for c in (0, 7) for flags in (1, 2, 4, 5)]
        messages += ["land 0 7 8.4", "land 7 0 24", "select 3 1", "select 3 0", "special 4 4 1", "badswap 3"]
        for message in messages:
            with self.subTest(message=message):
                effect = self.translator.effect(message)
                self.assertEqual(effect.shape[1], 2)
                self.assertTrue(numpy.isfinite(effect).all())
                self.assertTrue(0.1 < numpy.abs(effect).max() < 2.2)

    def test_sides_follow_the_columns(self):
        for message in ("land {} 5 10", "clear 3 {} 1", "cursor {} 3 0 0", "select {} 1"):
            left, right = (sides(self.translator.effect(message.format(column))) for column in (0, 7))
            self.assertGreater(left[0], left[1])
            self.assertGreater(right[1], right[0])

    def test_gems_feel_different(self):
        touches = [self.translator.effect(f"cursor 3 3 {colour} 0") for colour in range(7)]
        for number, one in enumerate(touches):
            for other in touches[number + 1 :]:
                length = max(len(one), len(other))
                a, b = (numpy.pad(x[:, 0], (0, length - len(x))) for x in (one, other))
                self.assertGreater(numpy.abs(a - b).max(), 0.2)

    def test_unknown_messages_are_ignored(self):
        self.assertIsNone(self.translator.effect("newthing 1 2"))

    def test_messages_arrive_over_the_socket(self):
        played = []
        haptics = mock.MagicMock()
        haptics.__enter__.return_value = haptics
        haptics.waiting.return_value = 0
        haptics.play.side_effect = played.append
        channel = bejeweled.listen(0)
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            for text in ("board 1", "land 2 7 9.0", "land oops", "clear 3 2.00 1"):
                sender.sendto(text.encode(), channel.getsockname())
        with (
            mock.patch.object(bejeweled, "listen", lambda: channel),
            mock.patch.object(bejeweled, "LiveHaptics", lambda: haptics),
            contextlib.redirect_stdout(io.StringIO()) as printed,
        ):
            bejeweled.run(seconds=0.2)
        self.assertEqual(len(played), 2)
        self.assertIn("Connected", printed.getvalue())
        self.assertIn("Not understood: land oops", printed.getvalue())


if __name__ == "__main__":
    unittest.main()
