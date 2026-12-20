"""The tester app's runs, with a pretend library and headset, so no controller is needed."""

import threading
import unittest

import numpy

from haptic_vision.portable import Pad
from haptic_vision.tester import catalogue, runs


class PretendLibrary:
    def __init__(self):
        self.played, self.triggers, self.voices, self.ended = [], [], 0, []
        self.pad = Pad()
        self.pad.settled = 1

    def effects(self):
        return [("tick", "a tiny dry tick")]

    def lasting(self):
        return [("rain", "rain on the hands")]

    def play(self, signal, gain=1.0):
        signal = numpy.asarray(signal)
        assert signal.ndim == 2 and signal.shape[1] == 2, signal.shape
        assert numpy.isfinite(signal).all()
        self.played.append(signal)
        return [1]

    def steady(self, source, gain=1.0):
        assert source.block(240).shape == (240, 2)
        self.voices += 1
        return self.voices

    def effect(self, name, strength=1.0, side=0.5):
        self.played.append(name)
        return 1

    def live(self, name, strength=1.0, side=0.5):
        return 1

    def set(self, *_):
        pass

    def end(self, voice, seconds=0.0):
        self.ended.append(voice)

    def end_all(self, seconds=0.0):
        pass

    def trigger(self, effect, which=2):
        self.triggers.append(bytes(effect))

    def read(self):
        return self.pad

    def ready(self):
        return True

    def status(self):
        return "haptics: playing on 'Wireless Controller'"


class PretendHeadset:
    def __init__(self):
        self.played, self.voice, self.level, self.problem = [], None, 0.5, ""

    def play(self, signal, already_level=True):
        self.played.append(signal)

    def clear(self):
        self.voice = None


def devices():
    return runs.Devices(PretendLibrary(), PretendHeadset(), say=lambda _text: None, show=lambda _text: None)


def run_briefly(entry, seconds: float = 0.3):
    """Start it, let it go for a moment, then press Stop. It must end by itself shortly after."""
    used, stop, errors = devices(), threading.Event(), []

    def work():
        try:
            entry.run(used, stop)
        except Exception as error:  # reported to the test below
            errors.append(error)

    worker = threading.Thread(target=work, daemon=True)
    worker.start()
    worker.join(seconds)
    stop.set()
    worker.join(5)
    return used, worker.is_alive(), errors


class CatalogueTests(unittest.TestCase):
    def test_every_group_has_entries_with_descriptions(self):
        for group in catalogue.build(PretendLibrary()):
            self.assertTrue(group.entries, group.title)
            for entry in group.entries:
                self.assertTrue(entry.title and entry.about, entry)

    def test_all_51_ideas_are_offered(self):
        titles = [entry.title for group in catalogue.build(PretendLibrary()) for entry in group.entries]
        for number in range(1, 52):
            self.assertTrue(any(title.startswith(f"{number}. ") for title in titles), number)

    def test_no_command_line_options_in_descriptions(self):
        for group in catalogue.build(PretendLibrary()):
            for entry in group.entries:
                self.assertNotIn("--", entry.about, entry.title)


class RunTests(unittest.TestCase):
    def test_every_entry_starts_plays_and_stops(self):
        for group in catalogue.build(PretendLibrary()):
            for entry in group.entries:
                with self.subTest(entry.title):
                    used, still_running, errors = run_briefly(entry)
                    self.assertFalse(errors, errors)
                    self.assertFalse(still_running, "did not stop")
                    if entry.needs_motion:
                        self.assertEqual(used.library.ended, list(range(1, used.library.voices + 1)))

    def test_ideas_switch_the_triggers_off_at_the_end(self):
        entry = next(e for g in catalogue.build(PretendLibrary()) for e in g.entries if e.title.startswith("51. "))
        used, _, errors = run_briefly(entry, 1.0)
        self.assertFalse(errors)
        self.assertEqual(used.library.triggers[-1], bytes([0x05]))

    def test_check_explains_what_is_wrong(self):
        used = devices()
        used.library.ready = lambda: False
        used.library.status = lambda: "haptics: the DualSense is connected by Bluetooth, which carries no haptics"
        used.library.read = lambda: None
        ready, lines = runs.findings(used)
        self.assertFalse(ready)
        self.assertEqual(lines[0], "Haptics: not ready. The DualSense is connected by Bluetooth, which carries no haptics.")
        self.assertIn("not read", lines[1])

    def test_check_warns_when_windows_sends_all_sound_to_the_controller(self):
        used = devices()
        used.library.status = lambda: "haptics: playing on 'X'. Windows also uses the controller as its normal sound output"
        ready, lines = runs.findings(used)
        self.assertTrue(ready)
        self.assertTrue(lines[1].startswith("Warning"))

    def test_buttons_are_pressed_only_once(self):
        pad = Pad()
        reader = runs.PadReader(0.0)
        pad.buttons = 1  # cross
        self.assertEqual(reader.look(pad, 1.0).pressed, {"cross"})
        self.assertEqual(reader.look(pad, 1.01).pressed, set())
        self.assertEqual(reader.look(pad, 1.02).buttons, {"cross"})

    def test_heading_starts_from_where_it_was_held(self):
        pad = Pad()
        pad.heading = 30.0
        reader = runs.PadReader(25.0)
        self.assertAlmostEqual(reader.look(pad, 1.0).heading, 5.0)


if __name__ == "__main__":
    unittest.main()
