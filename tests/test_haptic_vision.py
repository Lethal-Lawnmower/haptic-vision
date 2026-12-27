"""Offline tests: packet encoding, song parsing and rendering. No controller needed."""

import errno
import struct
import tempfile
import unittest
from pathlib import Path

import numpy
import usb.core

from haptic_vision import band, cleanup, controller, dualsense, feel, music, player, protocol, settings, sound, textures, instruments, scenes, trigger_demo, triggers, finder, motion


class ProtocolTests(unittest.TestCase):
    def test_sample_matches_console_capture(self):
        # Bytes taken from a console-to-Pro-Controller USB capture (see docs/protocol.md).
        captured = bytes.fromhex("9f19e09d00")
        self.assertEqual(protocol.decode_sample(captured), (415, 6, 478, 2))
        self.assertEqual(protocol.encode_sample(415, 6, 478, 2), captured)

    def test_report_matches_console_capture(self):
        sample = bytes.fromhex("9651301f06")
        report = protocol.build_rumble_report(3, sample, sample)
        self.assertEqual(len(report), 64)
        self.assertEqual(report[:0x18].hex(), "02539651301f0600000000000000000000539651301f0600")
        self.assertEqual(report[0x18:], bytes(64 - 0x18))

    def test_sequence_wraps_to_four_bits(self):
        report = protocol.build_rumble_report(0x1F, protocol.SILENT_SAMPLE, protocol.SILENT_SAMPLE)
        self.assertEqual(report[1], 0x5F)

    def test_amplitude_above_safety_limit_is_refused(self):
        with self.assertRaises(ValueError):
            protocol.encode_sample(385, protocol.AMPLITUDE_HARD_LIMIT + 1, 481, 0)

    def test_pitch_formula_anchor_points(self):
        self.assertEqual(protocol.hz_to_code(160), 385)
        self.assertEqual(protocol.hz_to_code(320), 481)
        self.assertAlmostEqual(protocol.code_to_hz(protocol.hz_to_code(440)), 440, delta=440 * 0.004)

    def test_command_header(self):
        self.assertEqual(protocol.build_command(0x0C, 0x04, protocol.FEATURE_MASK).hex(), "0c9100040004000027000000")


class ControllerTests(unittest.TestCase):
    def test_unplugging_gives_a_readable_error(self):
        class UnpluggedDevice:
            def write(self, *args):
                raise usb.core.USBError("No such device", errno=errno.ENODEV)

        connection = controller.Controller()
        connection.device = UnpluggedDevice()
        with self.assertRaisesRegex(controller.ControllerError, "disconnected"):
            connection.silence()


class DualSenseTests(unittest.TestCase):
    def test_peak_matches_volume_and_pitch_is_right(self):
        signal = dualsense.synthesise([music.Note(0, 1, 69)], player.Settings(volume=0.3))
        self.assertAlmostEqual(abs(signal).max(), 0.3, places=3)
        spectrum = abs(numpy.fft.rfft(signal[: dualsense.SAMPLE_RATE // 2]))
        self.assertAlmostEqual(spectrum.argmax() * 2, 440, delta=2)

    def test_speaker_stays_silent_and_desktop_volume_is_undone(self):
        audio = dualsense.to_motor_audio(numpy.full(10, 0.3), "left", [0.5] * 4)
        self.assertTrue((audio[:, [0, 1, 3]] == 0).all())
        self.assertAlmostEqual(float(audio[0, 2]) * 0.5, 0.3, places=5)


class SoundTests(unittest.TestCase):
    def test_imitation_follows_a_pitch(self):
        times = numpy.arange(sound.SAMPLE_RATE // 2) / sound.SAMPLE_RATE
        signal = numpy.sin(2 * numpy.pi * 440 * times)
        frames = sound.to_tone_frames(signal, player.Settings(volume=0.2))
        self.assertEqual(len(frames), 125)
        code, amplitude, _, _ = protocol.decode_sample(frames[60][0])
        self.assertAlmostEqual(protocol.code_to_hz(code), 440, delta=5)
        self.assertAlmostEqual(amplitude, 90, delta=2)


class FeelTests(unittest.TestCase):
    def test_high_melody_moves_to_the_felt_range(self):
        signal = feel.arrange([music.Note(0, 1, 83), music.Note(0, 1, 68)], 0.5)
        spectrum = abs(numpy.fft.rfft(signal))
        strongest = numpy.fft.rfftfreq(len(signal), 1 / feel.SAMPLE_RATE)[spectrum.argmax()]
        self.assertAlmostEqual(strongest, 247, delta=3)
        self.assertAlmostEqual(abs(signal).max(), 0.5)
        self.assertLess(abs(signal.mean()), 1e-6)


class SoundLayerTests(unittest.TestCase):
    def test_late_copy_is_detected(self):
        burst = numpy.zeros(48000)
        burst[10000:15000] = 1
        self.assertEqual(feel.delay(numpy.roll(burst, 2400), burst), 2400)


class CleanupTests(unittest.TestCase):
    TUNE = [music.Note(i * 0.25, 0.2, 60 + (i * 5) % 12, 0.8) for i in range(30)]

    def test_quiet_delayed_copy_is_dropped_and_original_kept(self):
        copy = [music.Note(n.start + 0.18, n.duration, n.pitch, 0.3) for n in self.TUNE]
        kept = cleanup.without_echoes({0: copy, 1: self.TUNE})
        self.assertGreaterEqual(len(kept), len(self.TUNE))
        self.assertLessEqual(len([n for n in kept if n.loudness < 0.5]), 3)  # a few at passage edges

    def test_drums_are_found_on_any_channel(self):
        hits = [music.Note(i * 0.1, 0.05, (36, 36, 36, 42)[i % 4], 0.8) for i in range(40)]
        self.assertTrue(cleanup.is_drums(3, hits))
        self.assertFalse(cleanup.is_drums(9, self.TUNE))


class TextureTests(unittest.TestCase):
    def test_steps_alternate_hands(self):
        signal = textures.walk(2, 0.5)
        first = slice(0, int(0.3 * 48000))
        second = slice(int(0.6 * 48000), int(0.85 * 48000))
        self.assertGreater(abs(signal[first, 0]).mean(), 20 * abs(signal[first, 1]).mean())
        self.assertGreater(abs(signal[second, 1]).mean(), 20 * abs(signal[second, 0]).mean())
        self.assertAlmostEqual(abs(signal).max(), 0.5)


class SwingTests(unittest.TestCase):
    def test_swing_crosses_from_left_to_right(self):
        signal = abs(textures.swings(1, 1.0, 0.0, 0.5))
        early, late = signal[9600:19200].mean(axis=0), signal[28800:38400].mean(axis=0)
        self.assertGreater(early[0], 2 * early[1])
        self.assertGreater(late[1], 2 * late[0])


class CircleTests(unittest.TestCase):
    def test_clockwise_goes_right_then_near_then_left(self):
        signal = abs(textures.circle(1, 2.0, True, numpy.random.default_rng(1)))
        far, right, near, left = (signal[int(t * 48000) - 4800 : int(t * 48000) + 4800].mean(axis=0) for t in (0.2, 0.5, 1.0, 1.5))
        self.assertGreater(right[1], 3 * right[0])
        self.assertGreater(left[0], 3 * left[1])
        self.assertGreater(near.sum(), 1.5 * far.sum())


class SectionLevelTests(unittest.TestCase):
    def test_quiet_stretch_is_raised_and_nothing_exceeds_volume(self):
        tone = numpy.sin(2 * numpy.pi * 200 * numpy.arange(20 * 48000) / 48000)
        tone[: 10 * 48000] *= 0.1
        out = abs(feel.level_sections(numpy.column_stack([tone, tone]), 1.0))
        self.assertGreater(out[2 * 48000 : 4 * 48000].max(), 0.5)
        self.assertLessEqual(out.max(), 1.0)


class SpringTests(unittest.TestCase):
    def test_squeeze_builds_then_ring_dies_away(self):
        level = [abs(part).max() for part in numpy.array_split(textures.spring_bounce(), 8)]
        self.assertGreater(level[2], 2 * level[0])
        self.assertGreater(max(level), 5 * level[-1])


class BallTests(unittest.TestCase):
    def test_bounces_get_quicker_and_softer(self):
        hits = textures.bounce_times()
        gaps = [b[0] - a[0] for a, b in zip(hits, hits[1:])]
        self.assertEqual(gaps, sorted(gaps, reverse=True))
        self.assertEqual([h[1] for h in hits], sorted((h[1] for h in hits), reverse=True))

    def test_travelling_ball_ends_on_the_right(self):
        signal = abs(textures.ball(True))
        self.assertGreater(signal[:4800, 0].max(), 10 * signal[:4800, 1].max())
        self.assertGreater(signal[-19200:, 1].max(), 5 * signal[-19200:, 0].max())


class HardGroundTests(unittest.TestCase):
    def test_metal_rings_on_after_wood_has_stopped(self):
        random = numpy.random.default_rng(1)
        late = slice(int(0.22 * 48000), int(0.28 * 48000))
        wood, metal = abs(textures.wood_step(random)), abs(textures.metal_step(random))
        self.assertGreater(metal[late].max() / metal.max(), 5 * wood[late].max() / wood.max())


class WindTests(unittest.TestCase):
    def test_feel_is_low_sound_is_high_and_gusts_match(self):
        felt, heard = textures.wind(6.0, 0.5)
        self.assertEqual(felt.shape, heard.shape)

        def middle_hz(signal):
            power = abs(numpy.fft.rfft(signal.sum(axis=1))) ** 2
            return (power * numpy.fft.rfftfreq(len(signal), 1 / 48000)).sum() / power.sum()

        self.assertLess(middle_hz(felt), 350)
        self.assertGreater(middle_hz(heard), 450)
        loud = [(x.reshape(60, -1) ** 2).mean(axis=1) ** 0.5 for x in (felt, heard)]
        self.assertGreater(numpy.corrcoef(*loud)[0, 1], 0.7)


class TrainTests(unittest.TestCase):
    def test_four_hits_per_joint_front_pair_left(self):
        hits = textures.axle_hits(numpy.linspace(0, 2, 96000))
        self.assertEqual([side < 0.5 for _, side in hits], [True, True, False, False] * 2)
        self.assertEqual([start for start, _ in hits], sorted(start for start, _ in hits))


class TrainSceneTests(unittest.TestCase):
    def test_passing_train_moves_left_to_right_and_peaks_in_the_middle(self):
        for signal in textures.passing(0.5):
            level = [(part**2).mean(axis=0) ** 0.5 for part in numpy.array_split(signal, 8)]
            self.assertGreater(level[1][0], 3 * level[1][1])
            self.assertGreater(level[6][1], 3 * level[6][0])
            self.assertGreater(level[3].sum(), 3 * level[0].sum())

    def test_journey_comes_to_rest(self):
        felt, _ = textures.journey(0.5)
        self.assertLess(abs(felt[-4800:]).max(), 0.05)


class InstrumentTests(unittest.TestCase):
    def test_all_render_in_step_and_within_volume(self):
        for name, make in instruments.INSTRUMENTS.items():
            felt, heard = make(0.5)
            self.assertEqual(felt.shape, heard.shape, name)
            self.assertAlmostEqual(abs(felt).max(), 0.5, msg=name)

    def test_starts_and_endings_differ(self):
        def share(note, start, end):
            felt = abs(note(64, 0.5)[0])
            return felt[int(start * 48000) : int(end * 48000)].max() / felt.max()

        self.assertLess(share(instruments.violin_note, 0, 0.01), 0.3)
        self.assertGreater(share(instruments.piano_note, 0, 0.01), 0.7)
        self.assertGreater(share(instruments.violin_note, 0.35, 0.45), 2 * share(instruments.guitar_note, 0.35, 0.45))


class BandTests(unittest.TestCase):
    def test_melody_right_backing_left_kick_both(self):
        parts = {
            (0, 56): [music.Note(i * 0.5, 0.4, 72 + i % 3, 0.8) for i in range(4)],
            (1, 33): [music.Note(i * 0.5, 0.4, 40, 0.8) for i in range(6)],
            (9, 0): [music.Note(3.5, 0.1, 36, 0.8)],
        }
        felt, heard = band.arrange(parts, 0.5)
        self.assertEqual(felt.shape, heard.shape)
        bass_only = abs(felt[int(2.6 * 48000) : int(2.8 * 48000)])
        self.assertGreater(bass_only[:, 0].max(), 10 * bass_only[:, 1].max())
        kick = abs(felt[int(3.5 * 48000) : int(3.6 * 48000)])
        self.assertGreater(kick.max(axis=0).min(), 0.1)


class SceneTests(unittest.TestCase):
    def test_all_render_in_step_and_within_volume(self):
        for name, make in scenes.SCENES.items():
            if name == "healing" and not list((scenes.SCREAM.parent.parent / "midi").rglob("*Healing Jingle.mid")):
                continue  # needs a private song file
            felt, heard = make(0.5)
            self.assertEqual(felt.shape, heard.shape, name)
            self.assertAlmostEqual(abs(felt).max(), 0.5, msg=name)

    def test_pitch_follower_tracks_a_glide(self):
        wanted = numpy.linspace(800, 1600, 48000)
        hz, _ = scenes.follow_pitch(numpy.sin(2 * numpy.pi * numpy.cumsum(wanted) / 48000))
        self.assertLess(abs(hz - wanted)[4800:-4800].max(), 60)


class TriggerTests(unittest.TestCase):
    def test_effect_bytes(self):
        self.assertEqual(triggers.breaking_point(3, 6, 8), bytes([0x25, 0x48, 0x00, 7]))
        self.assertEqual(triggers.resistance([0] * 9 + [8]), bytes([0x21, 0x00, 0x02, 0, 0, 0, 0x38]))
        self.assertEqual(triggers.kickback([1] * 10, 11)[9], 11)

    def test_report_never_takes_the_motors_from_audio(self):
        report = triggers.build_report(triggers.OFF, triggers.breaking_point(3, 6, 8))
        self.assertEqual((len(report), report[1] & 0x03, report[11], report[22]), (48, 0, 0x25, 0x05))

    def count(self, kind, pulls):
        config = settings.load(Path("missing.toml"))[kind.name.replace(" ", "_")]
        stage = kind(numpy.random.default_rng(1), config)
        return sum(stage.step(pull, step * 0.01)[1] for step, pull in enumerate(pulls))

    def test_stages_count_one_shot_per_pull(self):
        squeeze = [0, 0.3, 0.6, 0.8, 1, 1, 0.6, 0.3, 0.1, 0]
        self.assertEqual(self.count(trigger_demo.Gun, squeeze * 2), 2)
        self.assertEqual(self.count(trigger_demo.Bow, squeeze * 2), 2)
        self.assertEqual(self.count(trigger_demo.MachineGun, [1] * 100 + [0]), 1)


class SettingsTests(unittest.TestCase):
    def load(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "haptics.toml"
            path.write_text(text)
            return settings.load(path)

    def test_shipped_file_matches_the_normal_values(self):
        self.assertEqual(settings.load(), settings.load(Path("missing.toml")))

    def test_normal_values_give_the_effects_the_user_approved(self):
        config, random = settings.load(Path("missing.toml")), numpy.random.default_rng(1)
        self.assertEqual(trigger_demo.Bow(random, config["bow"]).effect, triggers.resistance([0, 1, 2, 3, 4, 5, 6, 7, 8, 8]))
        self.assertEqual(trigger_demo.Gun(random, config["gun"]).effect, triggers.breaking_point(3, 6, 8))
        self.assertEqual(trigger_demo.MachineGun(random, config["machine_gun"]).effect, triggers.kickback([0] * 3 + [8] * 7, 11))

    def test_every_bow_setting_is_accepted(self):
        for first in range(8):
            for top in range(1, 9):
                bow = {"start_zone": first, "stiffness": top, "draw_percent": 75, "snap": 1.0, "swish": 1.0}
                trigger_demo.Bow(None, bow)

    def test_change_applies_and_mistakes_are_explained(self):
        self.assertEqual(self.load("[gun]\nstiffness = 3")["gun"]["stiffness"], 3)
        for text, words in (
            ("[gun]\nstiffness = 9", "from 1 to 8"),
            ("[gun]\nstifness = 3", "no setting 'stifness'"),
            ("[gun]\nwall_start = 7", "higher than wall_start"),
            ("[gun\n", "typing mistake"),
        ):
            with self.assertRaisesRegex(controller.ControllerError, words):
                self.load(text)


class MotionTests(unittest.TestCase):
    CALIBRATION = bytes([5]) + struct.pack("<17h", 0, 0, 0, 9000, -9000, 9000, -9000, 9000, -9000, 540, 540, *[0] * 6) + bytes(6)

    def turn(self, gyro, accel, reports=250):
        heading = motion.Heading(self.CALIBRATION)
        for number in range(reports + 1):
            report = bytearray(64)
            struct.pack_into("<6hI", report, 16, *gyro, *accel, (number * 12000) % 2**32)
            heading.update(bytes(report))
        return heading.degrees

    def test_right_turn_is_positive_and_measured_in_degrees(self):
        self.assertAlmostEqual(self.turn((0, -1000, 0), (0, 8192, 0)), 60, delta=0.5)

    def test_turning_works_when_the_controller_is_tipped_up(self):
        self.assertAlmostEqual(self.turn((0, 0, -1000), (0, 0, 8192)), 60, delta=0.5)

    def test_tilting_is_not_turning(self):
        self.assertAlmostEqual(self.turn((1000, 0, 0), (0, 8192, 0)), 0, delta=0.5)


class FinderTests(unittest.TestCase):
    def setUp(self):
        self.finder = finder.Finder(settings.load(Path("missing.toml"))["finder"], numpy.random.default_rng(3))

    def test_pulses_point_the_way(self):
        for target, column in ((40, 1), (-40, 0)):
            self.finder.place(0, 0)
            self.finder.target, self.finder.next_pulse = target, 0
            effect, _ = self.finder.step(0, 0, 0)
            self.assertGreater(abs(effect[:, column]).max(), 100 * abs(effect[:, 1 - column]).max())

    def test_following_the_pulses_finds_every_beacon(self):
        heading, now, pull, side = 0.0, 0.0, 0.0, 0
        self.finder.place(heading, now)
        locked = True
        while self.finder.found < 5 and now < 120:
            before = self.finder.found
            effect, lock = self.finder.step(heading, pull, now)
            if lock is not None:
                locked = lock == finder.LOCKED
            if self.finder.found > before:
                self.finder.place(heading, now)
                pull, side = 0.0, 0
            elif not locked:
                side, pull = 0, min(1, pull + 0.05)
            elif effect is not None:
                pull, side = 0.0, 1 if abs(effect[:, 1]).max() > abs(effect[:, 0]).max() else -1
            heading += side * 0.3
            now += 0.01
        self.assertEqual(self.finder.found, 5)

    def test_beacon_waits_for_its_scheduled_start(self):
        for delay in (0.8, 1.1):
            with self.subTest(delay=delay):
                self.finder.place(0, delay)
                self.finder.next_pulse = delay
                target = self.finder.target
                effect, lock = self.finder.step(0, 0, 0.1)
                self.assertIsNone(effect)
                self.assertIsNone(lock)
                effect, lock = self.finder.step(target, 1, 0.5)
                self.assertIsNone(effect)
                self.assertIsNone(lock)
                self.assertEqual(self.finder.crossings, 0)
                self.assertFalse(self.finder.on_target)
                self.assertFalse(self.finder.ready)
                effect, lock = self.finder.step(target, 1, delay)
                self.assertIsNotNone(effect)
                self.assertEqual(lock, finder.OPEN)
                self.assertFalse(self.finder.ready)
                self.finder.step(target, 0, delay + 0.1)
                self.finder.step(target, 1, delay + 0.2)
                self.assertAlmostEqual(self.finder.log[-1][1], 0.2)
                self.assertEqual(self.finder.log[-1][2], 1)
        self.assertEqual(self.finder.found, 2)
        self.assertEqual(len(self.finder.log), 2)

    def test_gradual_pull_can_finish_at_the_start(self):
        for delay in (0.8, 1.1):
            with self.subTest(delay=delay):
                self.finder.place(0, delay)
                self.finder.next_pulse = delay
                for i, pull in enumerate((38, 39, 76, 140)):
                    now = delay - 0.04 + i * 0.01
                    effect, lock = self.finder.step(0, pull / 255, now)
                    self.assertIsNone(effect)
                    self.assertIsNone(lock)
                self.assertTrue(self.finder.ready)
                _, lock = self.finder.step(self.finder.target, 141 / 255, delay)
                self.assertEqual(lock, finder.LOCKED)
                self.assertEqual(self.finder.log[-1][1:], (0, 1))
        self.assertEqual(self.finder.found, 2)

    def test_pre_start_pull_away_from_target_requires_a_fresh_release(self):
        self.finder.place(0, 0.8)
        self.finder.next_pulse = 0.8
        self.finder.step(0, 0, 0.5)
        self.finder.step(0, 141 / 255, 0.6)
        self.finder.step(0, 39 / 255, 0.7)
        target = self.finder.target
        _, lock = self.finder.step(target, 1, 0.8)
        self.assertEqual(lock, finder.OPEN)
        self.assertFalse(self.finder.log)
        self.finder.step(target, 38 / 255, 0.9)
        self.finder.step(target, 141 / 255, 1.0)
        self.assertEqual(self.finder.found, 1)

    def test_replacing_a_beacon_resets_a_pending_release(self):
        self.finder.place(0, 0.8)
        self.finder.step(0, 0, 0.5)
        self.assertTrue(self.finder.ready)
        self.finder.place(0, 1.7)
        self.finder.next_pulse = 1.7
        target = self.finder.target
        # No reports until after the replacement starts.
        _, lock = self.finder.step(target, 1, 1.9)
        self.assertEqual(lock, finder.OPEN)
        self.assertFalse(self.finder.log)
        self.finder.step(target, 0, 2.0)
        self.finder.step(target, 1, 2.1)
        self.assertEqual(self.finder.found, 1)
        self.assertAlmostEqual(self.finder.log[0][1], 0.4)
        self.assertEqual(self.finder.log[0][2], 1)

    def test_batch_before_start_remembers_last_decisive_trigger_reading(self):
        released = bytes(7)
        middle = bytes([0, 0, 0, 0, 0, 76, 0])
        squeezed = bytes([0, 0, 0, 0, 0, 0, 141])
        for batch, hits in (([released, middle], 1), ([released, squeezed, middle], 0)):
            with self.subTest(batch=batch):
                self.finder.place(0, 0.8)
                target = self.finder.target
                before = self.finder.found
                effect, lock = self.finder.step_reports(target, batch, 0.7)
                self.assertIsNone(effect)
                self.assertIsNone(lock)
                self.assertEqual(self.finder.crossings, 0)
                effect, lock = self.finder.step_reports(target, [], 0.8)
                self.assertIsNone(effect)
                self.assertIsNone(lock)
                self.finder.step_reports(target, [squeezed], 0.81)
                self.assertEqual(self.finder.found - before, hits)

    def test_pulling_off_target_does_nothing(self):
        self.finder.place(0, 0)
        self.finder.step(0, 0, 0)
        self.finder.step(0, 1, 0.1)
        self.assertEqual(self.finder.found, 0)


class SplitTests(unittest.TestCase):
    NOTES = [music.Note(0, 1, 50), music.Note(0, 1, 66), music.Note(1, 1, 52), music.Note(2, 1, 50), music.Note(2, 1, 64)]

    def test_backing_stays_in_its_hand_when_the_melody_rests(self):
        backing, melody = feel.hands(self.NOTES)
        self.assertEqual([n.pitch for n in backing], [50, 52, 50])
        self.assertEqual([n.pitch for n in melody], [66, 64])

    def test_each_part_reaches_only_its_motor(self):
        audio = dualsense.to_motor_audio(feel.arrange_split(self.NOTES, 0.5), "both", [0.5] * 4)
        rest = slice(int(1.2 * feel.SAMPLE_RATE), int(1.8 * feel.SAMPLE_RATE))
        self.assertEqual(abs(audio[:, :2]).max(), 0)
        self.assertGreater(abs(audio[rest, 2]).max(), 0.1)
        self.assertLess(abs(audio[rest, 3]).max(), 0.01)


class LevelTests(unittest.TestCase):
    def test_quiet_part_is_raised_without_changing_the_wave(self):
        times = numpy.arange(sound.SAMPLE_RATE) / sound.SAMPLE_RATE
        signal = numpy.sin(2 * numpy.pi * 500 * times) * numpy.where(times < 0.5, 0.2, 1.0)
        louder = sound.even_out(signal, 10)
        self.assertLessEqual(abs(louder).max(), 1.0)
        self.assertGreater(abs(louder[: sound.SAMPLE_RATE // 4]).max(), 0.9)
        spectrum = abs(numpy.fft.rfft(louder[4800:19200]))
        self.assertLess(spectrum[450:].max(), spectrum[150] * 0.01)  # no buzz (third harmonic)


class MusicTests(unittest.TestCase):
    def test_note_names(self):
        self.assertEqual(music.parse_note_name("C4"), 60)
        self.assertEqual(music.parse_note_name("A4"), 69)
        self.assertEqual(music.parse_note_name("F#3"), 54)
        self.assertEqual(music.parse_note_name("Bb4"), 70)
        with self.assertRaises(ValueError):
            music.parse_note_name("H2")

    def test_song_timing_chords_and_rests(self):
        notes = music.parse_song("tempo=60\nC4 R:2 E4+G4:0.5  # comment")
        self.assertEqual([(n.start, n.duration, n.pitch) for n in notes], [(0, 1, 60), (3, 0.5, 64), (3, 0.5, 67)])

    def test_first_seconds_shortens_and_drops_notes(self):
        notes = [music.Note(0, 1, 60), music.Note(4, 3, 62), music.Note(5, 1, 64)]
        self.assertEqual(music.first_seconds(notes, 5), [music.Note(0, 1, 60), music.Note(4, 1, 62)])

    def test_starting_later_shortens_held_notes(self):
        later = music.from_second([music.Note(0, 1, 60), music.Note(1, 3, 62), music.Note(5, 1, 64)], 2)
        self.assertEqual([(n.start, n.duration, n.pitch) for n in later], [(0, 2, 62), (3, 1, 64)])

    def test_octave_below_keeps_originals(self):
        self.assertEqual([n.pitch for n in music.add_octave_below([music.Note(0, 1, 60)])], [60, 48])

    def test_bad_token_reports_line(self):
        with self.assertRaisesRegex(ValueError, "line 2"):
            music.parse_song("C4\nX9")


class PlayerTests(unittest.TestCase):
    def test_polyphony_and_layout_choice(self):
        two = music.parse_song("C4+E4 D4")
        four = music.parse_song("C4+E4+G4+C5")
        self.assertEqual(player.max_polyphony(two), 2)
        self.assertIs(player.choose_voices(two, "auto"), player.DOUBLE_VOICES)
        self.assertIs(player.choose_voices(four, "auto"), player.SPLIT_VOICES)

    def test_melody_and_bass_survive_when_voices_run_out(self):
        notes = [music.Note(0, 4, 48), music.Note(0, 4, 60), music.Note(1, 1, 72)]
        per_voice, cut_short = player.assign_voices(notes, 2)
        self.assertEqual(cut_short, 1)
        kept = sorted((n.pitch, n.duration) for voice in per_voice for n in voice)
        self.assertEqual(kept, [(48, 4), (60, 1), (72, 1)])

    def test_big_chord_keeps_top_and_bottom(self):
        per_voice, cut_short = player.assign_voices([music.Note(0, 1, p) for p in (40, 50, 60, 70, 80, 90)], 4)
        self.assertEqual(cut_short, 2)
        kept = {n.pitch for voice in per_voice for n in voice}
        self.assertEqual(len(kept), 4)
        self.assertTrue({40, 90} <= kept)

    def test_unisons_are_merged(self):
        merged = music.merge_unisons([music.Note(0, 1, 60, 0.5), music.Note(0, 2, 60, 0.3), music.Note(0, 1, 64)])
        self.assertEqual([(n.pitch, n.duration, n.loudness) for n in merged], [(60, 2, 0.5), (64, 1, 1.0)])

    def test_render_single_note(self):
        settings = player.Settings(volume=0.4)
        frames, cut_short = player.render([music.Note(0, 0.1, 69)], settings)
        self.assertEqual(cut_short, 0)
        self.assertEqual(len(frames), 26)
        left, right = frames[0]
        self.assertEqual(left, right)  # "double" layout: same on both sides
        code, amplitude, _, other_amplitude = protocol.decode_sample(left)
        self.assertEqual(code, protocol.hz_to_code(440))
        self.assertEqual(amplitude, 180)
        self.assertEqual(other_amplitude, 0)
        self.assertEqual(protocol.decode_sample(frames[-1][0])[1], 0)  # gap before the note ends

    def test_split_layout_uses_all_four_voices(self):
        frames, _ = player.render(music.parse_song("C4+E4+G4+C5"), player.Settings())
        left = protocol.decode_sample(frames[0][0])
        right = protocol.decode_sample(frames[0][1])
        self.assertTrue(all(amplitude > 0 for amplitude in (left[1], left[3], right[1], right[3])))
        self.assertEqual(len({left[0], left[2], right[0], right[2]}), 4)

    def test_out_of_range_notes_move_by_octaves(self):
        settings = player.Settings(min_hz=100, max_hz=1000)
        self.assertAlmostEqual(player.fit_to_range(55, settings), 110)
        self.assertAlmostEqual(player.fit_to_range(1760, settings), 880)

    def test_playback_sends_every_frame_in_order(self):
        class FakeController:
            def __init__(self):
                self.sent = []

            def send_samples(self, left, right):
                self.sent.append((left, right))

        frames = player.steady_frames(385, 100, 0.02)
        fake = FakeController()
        player.play(frames, fake)
        self.assertEqual(fake.sent, frames)


if __name__ == "__main__":
    unittest.main()
