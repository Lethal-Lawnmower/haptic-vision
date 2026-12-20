"""Simulated players try every numbered idea. Nothing here touches a controller.

Players marked "by feel" only use what reaches the hands. The others look at the
idea's own state, so they prove that it can be finished, not that it can be felt.
"""

import contextlib
import io
import math
import runpy
import struct
import unittest
from pathlib import Path
from unittest import mock

import numpy

from haptic_vision import ideas, motion, music, triggers
from haptic_vision.ideas import runner, terrains
from haptic_vision.ideas.base import GUN, LOCKED, Out, Player, turn_to
from haptic_vision.ideas.menus import braille_cells

STEP = 0.01
OPTIONS = {"songs": Path(__file__).resolve().parent.parent / "songs"}


def side_of(effect):
    left, right = (numpy.abs(effect[:, column]).max() for column in (0, 1))
    return 0 if abs(left - right) < 0.05 else (1 if right > left else -1)


class Session:
    def __init__(self, name, seed=1, options=None, **changes):
        kind = ideas.find(name)
        config = {key: entry[0] for key, entry in kind.settings.items()} | changes
        self.idea = kind(config, numpy.random.default_rng(seed), OPTIONS | (options or {}))
        self.player, self.out = Player(), Out()
        self.notes, self.felt, self.lock, self.finished = [], [], None, False
        self.idea.begin(self.player, self.out)
        self.collect()

    def collect(self):
        self.new = self.out.felt
        for effect in [*self.out.felt, *self.out.heard]:
            assert effect.ndim == 2 and effect.shape[1] == 2, effect.shape
            assert numpy.isfinite(effect).all() and numpy.abs(effect).max() < 2.5, numpy.abs(effect).max()
        self.felt += self.out.felt
        self.notes += self.out.notes
        if self.out.effect is not None:
            self.lock = self.out.effect
            triggers.build_report(self.lock, self.lock)
        hz, strength, where, wobble = self.out.hum.target
        assert hz > 0 and 0 <= strength <= 1 and 0 <= where <= 1 and wobble >= 0, self.out.hum.target
        self.out.felt, self.out.heard, self.out.notes, self.out.effect = [], [], [], None

    def tick(self, pressed=(), **state):
        before = self.player
        self.player = Player(now=before.now + STEP, step=STEP, pressed=frozenset(pressed), **state)
        self.player.turn_speed = (self.player.heading - before.heading) / STEP
        self.player.nose_speed = (self.player.nose - before.nose) / STEP
        self.finished = self.idea.step(self.player, self.out)
        self.collect()
        return self.finished


class EveryIdeaTests(unittest.TestCase):
    def test_every_number_is_there_once(self):
        self.assertEqual([idea.number for idea in ideas.IDEAS], list(range(1, 52)))
        self.assertEqual(len({idea.name for idea in ideas.IDEAS}), 51)

    def test_shipped_settings_match_the_normal_values(self):
        self.assertEqual(runner.load_config(), runner.load_config(Path("missing.toml")))
        self.assertEqual(runner.CONFIG.read_text(), runner.normal_file())

    def test_random_handling_never_breaks_anything(self):
        buttons = ["up", "down", "left", "right", "cross", "triangle", "square"]
        for kind in ideas.IDEAS:
            for extreme in (None, 1, 2):  # normal, lowest and highest settings
                changes = {key: entry[extreme] for key, entry in kind.settings.items()} if extreme else {}
                changes = {key: type(kind.settings[key][0])(value) for key, value in changes.items() if "seconds" not in key}
                with self.subTest(idea=kind.name, settings=extreme):
                    random = numpy.random.default_rng(5)
                    session = Session(kind.name, **changes)
                    heading = nose = lean = pull = 0.0
                    for _ in range(1500):
                        heading += random.normal(0, 3)
                        nose = max(-80, min(80, nose + random.normal(0, 3)))
                        lean = max(-80, min(80, lean + random.normal(0, 3)))
                        pull = max(0, min(1, pull + random.normal(0, 0.15)))
                        press = [str(random.choice(buttons))] if random.random() < 0.05 else []
                        if session.tick(press, heading=heading, nose=nose, lean=lean, left=pull, right=1 - pull, stick=(0.2, 0.9)):
                            break

    def test_the_tone_has_no_clicks(self):
        out = Out()
        blocks = []
        for number in range(200):
            out.drone(80 + number, 0.8 if number % 20 < 10 else 0, 0.1 if number % 14 < 7 else 0.9, wobble=number % 5)
            blocks.append(out.hum.block(240))
        self.assertLess(numpy.abs(numpy.diff(numpy.concatenate(blocks), axis=0)).max(), 0.06)


class FreeAimTests(unittest.TestCase):
    """Idea 51: the feel follows the aim smoothly, and nothing aims or fires for the player."""

    def aim(self, session, heading, nose=0.0, ticks=40):
        for _ in range(ticks):
            session.tick(heading=heading, nose=nose)
        return session.idea.texture

    def sweep(self, session, start, end, ticks=40):
        for number in range(ticks):
            session.tick(heading=start + (end - start) * number / ticks)
        return session.idea.texture

    def test_quiet_when_still_off_target_and_trigger_always_free(self):
        session = Session("wisp")
        self.assertEqual(session.lock, GUN)
        texture = self.aim(session, session.idea.target - 25)
        self.assertEqual(texture.target["air"], 0)
        self.assertEqual(texture.target["grit"], 0)

    def test_sweeping_near_flares_and_points_the_way(self):
        session = Session("wisp")
        target = session.idea.target
        far = self.sweep(session, target - 45, target - 40).target["air"]
        near = self.sweep(session, target - 15, target - 10).target
        self.assertGreater(near["air"], far)
        self.assertGreater(near["side"], 0.8, "target to the right is felt on the right")
        self.assertLess(self.sweep(session, target + 15, target + 10).target["side"], 0.2)

    def test_body_turns_to_grit_and_point_adds_ticks(self):
        session = Session("wisp")
        idea = session.idea
        body = self.aim(session, idea.target, idea.target_nose - 3).target
        self.assertEqual(body["air"], 0)
        self.assertGreater(body["grit"], 0)
        self.assertEqual(body["ticks"], 0)
        point = self.aim(session, idea.target, idea.target_nose + 0.55 * idea.config["body_degrees"] / 2).target
        self.assertGreater(point["ticks"], 0)

    def test_no_flicker_at_the_edge(self):
        session = Session("wisp")
        idea, edge = session.idea, session.idea.config["body_degrees"] / 2
        self.aim(session, idea.target - edge * 0.9, idea.target_nose)
        changes, was = 0, idea.on_body
        for number in range(60):  # trembling across the edge
            session.tick(heading=idea.target - edge * (1.0 + 0.08 * (-1) ** number), nose=idea.target_nose)
            changes += idea.on_body != was
            was = idea.on_body
        self.assertEqual(changes, 0)

    def test_shots_count_and_misses_are_misses(self):
        session = Session("wisp", targets=1)
        idea = session.idea
        self.aim(session, idea.target - 30)
        session.tick(heading=idea.target - 30, right=1.0)
        self.assertIn("miss", session.notes)
        session.tick(heading=idea.target - 30)
        self.aim(session, idea.target, idea.target_nose)
        session.tick(heading=idea.target, nose=idea.target_nose, right=1.0)
        self.assertTrue(session.finished)

    def test_the_texture_is_smooth_and_safe(self):
        session = Session("wisp")
        texture = session.idea.texture
        texture.set(air=1, air_hz=200, breadth=20, grit=1, ticks=1, side=1)
        sound = numpy.concatenate([texture.block(240) for _ in range(400)])
        self.assertTrue(numpy.isfinite(sound).all())
        self.assertLess(numpy.abs(sound).max(), 2.5)
        settled = sound[len(sound) // 2 :]  # once the glide to the right is done
        self.assertLess(numpy.abs(settled[:, 0]).max(), 0.05 * numpy.abs(settled[:, 1]).max())
        texture.set(air=0, grit=0, ticks=0)
        quiet = numpy.concatenate([texture.block(240) for _ in range(200)])
        self.assertLess(numpy.abs(quiet[-2400:]).max(), 0.01)


class MovingAimTests(unittest.TestCase):
    """Idea 51 with targets that move, differ in size and come several at once, all in front of the player."""

    def test_targets_move_but_stay_in_front(self):
        session = Session("wisp", at_once=3, target_speed=40, sizes=0.5, seed=7)
        for _ in range(3000):
            session.tick()
            for enemy in session.idea.enemies:
                self.assertLessEqual(abs(enemy.x), 30.0 + 1e-6)
                self.assertLessEqual(abs(enemy.y), 10.0 + 1e-6)
        self.assertEqual(len(session.idea.enemies), 3)

    def test_same_seed_same_targets(self):
        first, second = (Session("wisp", at_once=2, sizes=0.5, seed=42) for _ in range(2))
        self.assertEqual([(e.x, e.y, e.half) for e in first.idea.enemies], [(e.x, e.y, e.half) for e in second.idea.enemies])

    def test_tracking_a_moving_target_is_quiet_and_sweeping_is_not(self):
        session = Session("wisp", target_speed=30, seed=3)
        enemy = session.idea.enemies[0]
        enemy.turn_at = 1e9  # keep one direction for this test
        enemy.vx, enemy.vy = 30.0, 0.0
        for _ in range(30):  # follow it at the same pace, 15 degrees beside it
            session.tick(heading=enemy.x - 15, nose=enemy.y)
        self.assertLess(session.idea.texture.target["air"], 0.1)
        for _ in range(10):  # sweeping away from it instead
            session.tick(heading=session.player.heading - 1.0, nose=enemy.y)
        self.assertGreater(session.idea.texture.target["air"], 0.1)

    def test_high_low_moves_the_pitch(self):
        def pitch(up):
            session = Session("wisp", high_low=1, seed=5)
            enemy = session.idea.enemies[0]
            for number in range(20):
                session.tick(heading=enemy.x - 20 + number * 0.5, nose=enemy.y - up)
            return session.idea.texture.target["air_hz"]
        self.assertGreater(pitch(6), pitch(0))
        self.assertLess(pitch(-6), pitch(0))

    def test_height_hum_is_heard_higher_above_and_lower_below(self):
        def hum(up):
            session = Session("wisp", height_hum=1, spatial=0, seed=5)
            enemy = session.idea.enemies[0]
            for _ in range(5):
                session.tick(heading=enemy.x - 12, nose=enemy.y - up)
            return session.out.hum_heard.target
        self.assertGreater(hum(6)[0], hum(0)[0])
        self.assertLess(hum(-6)[0], hum(0)[0])
        self.assertGreater(hum(0)[1], 0)
        self.assertEqual(Session("wisp", seed=5).out.hum_heard.target[1], 0, "off unless asked for")

    @unittest.skipUnless(__import__("haptic_vision.spatial").spatial.available(), "Steam Audio is not installed here")
    def test_height_hum_in_3d_is_louder_on_the_targets_side(self):
        from haptic_vision import spatial
        from haptic_vision.ideas.freeaim import HeightTone
        tone = HeightTone(numpy.random.default_rng(1))
        tone.set(220, 0.5)
        placed = spatial.Binaural(tone, 240)
        def levels(right):
            placed.place(right, 0)
            sound = numpy.concatenate([placed.block(240) for _ in range(60)])[-4800:]
            return numpy.sqrt((sound**2).mean(0))
        left_side, right_side = levels(-30), levels(30)
        self.assertGreater(left_side[0], left_side[1])
        self.assertGreater(right_side[1], right_side[0])

    def test_moving_onto_another_target_feels_different(self):
        session = Session("wisp", at_once=2, seed=9)
        first, second = session.idea.enemies
        second.x, second.y, first.y = first.x + first.half + second.half - 0.5, first.y, first.y  # touching
        session.tick(heading=first.x, nose=first.y)
        self.assertIs(session.idea.focus, first)
        session.felt.clear()
        for number in range(1, 30):
            session.tick(heading=first.x + number * 0.5, nose=first.y)
        self.assertIs(session.idea.focus, second)
        self.assertTrue(session.felt, "crossing onto the other one is felt")


class MaterialTests(unittest.TestCase):
    """Things that answer to the hands: silent when left alone, and different from each other when moved."""

    def settle(self, which, name="spring"):
        session = Session(name, kind_seconds=60)
        for _ in range(which):
            session.tick(["right"])
        for _ in range(50):
            session.tick()
        session.felt.clear()
        return session

    def swings(self, which):
        """Strength over time after a squeeze is suddenly let go."""
        session, levels = self.settle(which), []
        for number in range(30):
            session.tick(right=min(0.8, number / 30))
        for _ in range(400):  # until the squeeze itself has stopped ringing
            session.tick(right=0.8)
        self.assertEqual(session.out.hum.target[1], 0, "holding a squeeze is silent")
        for _ in range(300):
            session.tick()
            levels.append(session.out.hum.target[1])
        return numpy.array(levels)

    def test_springs_ring_as_long_as_they_should(self):
        lasts = [numpy.flatnonzero(self.swings(which))[-1] for which in range(5)]
        rod, rubber, coil, jelly, ruler = lasts
        self.assertLess(rubber, 40)
        self.assertGreater(min(coil, jelly, ruler), 2 * rubber)
        self.assertLess(rod, coil)

    def test_a_flick_swings_to_both_hands(self):
        session, heading, sides = self.settle(3), 0.0, []
        for number in range(200):
            heading += 3.0 if number < 12 else 0
            session.tick(heading=heading)
            sides.append(session.out.hum.target[2])
        self.assertLess(min(sides), 0.3)
        self.assertGreater(max(sides), 0.7)

    def test_pressing(self):
        counts = []
        for which in range(5):
            session = self.settle(which, "press")
            for number in range(150):
                session.tick(right=number / 150)
            counts.append(len(session.felt))
        ratchet, foam, leather, wrap, stick = counts
        self.assertEqual((ratchet, wrap), (11, 12))  # a bubble is a tick and a thump
        self.assertGreater(foam, leather)
        self.assertEqual(session.lock, triggers.OFF, "the broken stick gives way")

    def test_loose_parts_knock_where_they_land(self):
        for lean in (40, -40):
            session = self.settle(0, "rattle")
            for number in range(150):
                session.tick(lean=lean * min(1, number / 50))
            self.assertEqual(side_of(session.felt[-1]), 1 if lean > 0 else -1)

    def test_a_lid_sticks_then_opens(self):
        session, heading = self.settle(0, "slip"), 0.0
        for number in range(400):
            heading += 0.3
            session.tick(heading=heading)
            if heading < 9:
                self.assertFalse(session.felt)
        self.assertIn("It is open", session.notes)
        self.assertLess(len(session.felt), 15)

    def test_a_tug_is_lopsided_but_pushes_nowhere_on_average(self):
        session = self.settle(0, "tug")
        while not session.felt:
            session.tick()
        wave = session.felt[0]
        self.assertAlmostEqual(float(wave.mean()), 0, places=3)
        steps = numpy.diff(wave[:, 0])
        self.assertGreater(steps.max(), 3 * -steps.min())


class VineTests(unittest.TestCase):
    def cross(self, react=0.2, **changes):
        """By feel: hold until two ticks in the right hand, let go a moment later, grab at the next touch there."""
        session = Session("vines", **changes)
        pull, then, felt = 0.0, None, None
        while not session.finished and session.player.now < 120:
            session.tick(right=pull)
            now = session.player.now
            right = [effect for effect in session.new if side_of(effect) == 1 and 0.1 * 48000 < len(effect) < 0.16 * 48000]
            if right and then is None and now > (felt or 0):
                then = now + react
            if then is not None and now >= then:
                pull, then, felt = 1.0 - pull, None, now + 0.3
        return session

    def test_can_be_crossed_by_feel(self):
        for changes in ({}, {"style": 2}, {"swing_seconds": 4.0}, {"reach_degrees": 30.0}):
            with self.subTest(**changes):
                session = self.cross(**changes)
                self.assertTrue(session.finished)
                self.assertEqual(session.notes[-1], "across")

    def test_letting_go_on_the_way_back_drops_you(self):
        session = Session("vines")
        session.tick(right=1.0)
        while not (session.idea.swings == 1 and session.idea.angle < 0.1):
            session.tick(right=1.0)
        session.tick(right=0.0)
        self.assertIn("swinging back", session.notes[-1])
        self.assertEqual(session.idea.phase, "ready")

    def test_weight_is_greatest_at_the_bottom_and_gone_at_the_top(self):
        session, bottom, top = Session("vines"), [], []
        for _ in range(1500):
            session.tick(right=1.0)
            strength = session.out.hum.target[1]
            if abs(session.idea.angle) < 0.05:
                bottom.append(strength)
            elif abs(session.idea.speed) < 0.05:
                top.append(strength)
        self.assertGreater(min(bottom), 5 * max(top))

    def test_rougher_is_grainier_and_zero_is_smooth(self):
        amounts = []
        for roughness in (0.0, 0.3, 1.0):
            session = Session("vines", roughness=roughness)
            for _ in range(500):
                session.tick(right=1.0)
            amounts.append(sum((effect**2).sum() for effect in session.felt if len(effect) < 0.08 * 48000))
        self.assertEqual(amounts[0], 0)
        self.assertGreater(amounts[2], 3 * amounts[1])

    def test_the_side_follows_the_swing(self):
        session = Session("vines")
        for _ in range(1500):
            session.tick(right=1.0)
            if abs(session.idea.angle) > 0.3:
                self.assertEqual(session.out.hum.target[2] > 0.5, session.idea.angle > 0)


class JuggleTests(unittest.TestCase):
    def play(self, flick_when, lean=lambda now: 0.0):
        """flick_when(session) says when to start a quick lift of the front."""
        session, nose, lift = Session("juggle"), 0.0, 0
        while not session.finished and session.player.now < 60:
            if lift == 0 and nose <= 0 and flick_when(session):
                lift = 8
            nose = nose + 1.8 if lift else max(0.0, nose - 0.3)
            lift = max(0, lift - 1)
            session.tick(nose=nose, lean=lean(session.player.now))
        return session

    def test_lasts_45_seconds(self):
        session = self.play(lambda session: False)
        self.assertTrue(session.finished)
        self.assertAlmostEqual(session.player.now, 45, delta=1.5)

    def test_flicking_at_the_rush_of_air_keeps_it_up(self):
        def at_the_rush(session):
            idea = session.idea
            return idea.lands is not None and idea.warned and 0 < idea.lands - session.player.now < 0.12

        session = self.play(at_the_rush)
        self.assertGreater(session.idea.best, 10)

    def test_it_bounces_lower_then_rolls_to_the_side_it_is_leaned(self):
        for lean, place in ((25.0, 1), (-25.0, -1)):
            session, heights = Session("juggle"), []
            for _ in range(900):
                session.tick(lean=0.0 if session.player.now < 0.05 else lean)
                if session.idea.lands is not None and (not heights or heights[-1] != session.idea.height):
                    heights.append(session.idea.height)
            self.assertEqual(heights, sorted(heights, reverse=True))
            self.assertGreater(len(heights), 3)
            self.assertIsNone(session.idea.lands)
            self.assertGreater(place * session.idea.at, 0.8)

    def test_a_ball_at_rest_can_be_tossed(self):
        session = self.play(lambda session: session.idea.lands is None and 10 < session.player.now < 10.1)
        self.assertEqual(session.idea.best, 1)


class TerrainTests(unittest.TestCase):
    def rolled(self, which, seconds=3.0):
        """What is felt while the ball is kept moving on one ground, without the tone."""
        session = Session("terrain", ground_seconds=60.0)
        session.idea.which = which
        session.idea.lands = None
        for number in range(int(seconds / STEP)):
            session.idea.at, session.idea.speed = 0.0, 1.2
            session.tick()
        return session

    def test_every_ground_feels_different(self):
        prints = {}
        for which, ground in enumerate(terrains.TERRAINS):
            felt = numpy.concatenate(self.rolled(which).felt)[:, 0]
            power = numpy.abs(numpy.fft.rfft(felt)) ** 2
            hz = numpy.fft.rfftfreq(len(felt), 1 / 48000)
            prints[ground.name] = ((power * hz).sum() / power.sum(), (felt**2).sum())
        for one, (pitch, amount) in prints.items():
            for other, (pitch2, amount2) in prints.items():
                if one != other:
                    apart = abs(math.log2(pitch / pitch2)) > 0.12 or abs(math.log2(amount / amount2)) > 0.6
                    self.assertTrue(apart, f"{one} and {other}: {prints}")

    def test_the_ball_slides_on_ice_and_sticks_in_mud(self):
        left = {}
        for which, ground in enumerate(terrains.TERRAINS):
            session = Session("terrain", ground_seconds=60.0)
            session.idea.which, session.idea.lands, session.idea.at, session.idea.speed = which, None, -0.9, 1.0
            for _ in range(100):
                session.tick()
            left[ground.name] = session.idea.speed
        self.assertEqual(max(left, key=left.get), "ice")
        self.assertEqual(min(left, key=left.get), "mud")

    def test_ground_changes_by_itself_until_one_is_chosen(self):
        session = Session("terrain", ground_seconds=3.0)
        for _ in range(350):
            session.tick()
        self.assertEqual(session.notes, ["gravel", "wooden boards"])
        session.tick(["left"])
        for _ in range(700):
            session.tick()
        self.assertEqual(session.notes[-1], "gravel")
        self.assertEqual(len(session.notes), 3)


class AimingTests(unittest.TestCase):
    def aim(self, name, seed):
        """By feel: turn toward the side that was felt, stop and fire when the trigger unlocks."""
        session = Session(name, seed)
        heading = nose = pull = 0.0
        way = up = 0
        while not session.finished and session.player.now < 200:
            if session.lock != LOCKED:
                pull = min(1, pull + 0.05)
            else:
                pull = 0.0
                heading, nose = heading + way * 0.25, nose + up * 0.15
            session.tick(heading=heading, nose=nose, right=pull)
            hum = session.out.hum.target
            if hum[1] > 0 and hum[2] != 0.5:
                way = 1 if hum[2] > 0.5 else -1
            elif session.new and session.lock == LOCKED:
                if name == "up-down":
                    way, up = self.sort(session.new[-1])
                else:
                    way = side_of(session.new[-1]) or way
        return session

    def sort(self, effect):
        """Which way and how high, told apart by side and by pitch."""
        way = up = 0
        for start in range(0, len(effect) - 1000, int(0.06 * 48000)):
            part = effect[start : start + 2880]
            if numpy.abs(part).max() < 0.3:
                continue
            if side_of(part):
                way = side_of(part)
            else:
                power = numpy.abs(numpy.fft.rfft(part[:, 0], 48000))
                up = 1 if power[250:450].max() > power[40:130].max() else -1
        return way, up

    def test_targets_can_be_found_by_feel(self):
        for name in ("click", "magnet", "tuning-fork", "lock-strength", "moving", "identity", "switching", "lock-on"):
            for seed in range(4):
                with self.subTest(idea=name, seed=seed):
                    session = self.aim(name, seed)
                    self.assertTrue(session.finished)
                    self.assertEqual(sum(note.startswith("hit") for note in session.notes), 5)

    def test_safe_dial_by_turning_back_when_the_ticks_go_dull(self):
        session, heading, way, pull = Session("safe-dial", 3), 0.0, 1, 0.0
        while not session.finished and session.player.now < 200:
            if session.lock == GUN:
                pull = min(1, pull + 0.05)
            else:
                pull, heading = 0.0, heading + way * 0.25
            session.tick(heading=heading, right=pull)
            if session.new and session.lock == LOCKED and pull == 0:
                power = numpy.abs(numpy.fft.rfft(session.new[-1][:, 0], 48000))
                if power[60:130].max() > power[220:320].max():
                    way = -way
        self.assertTrue(session.finished)

    def test_up_and_down(self):
        session = Session("up-down", 2)
        heading = nose = pull = 0.0
        while not session.finished and session.player.now < 200:
            if session.lock == GUN:
                pull = min(1, pull + 0.05)
            else:
                pull = 0.0
                across, up, _ = session.idea.gaps(session.player)
                heading += 0.2 * numpy.sign(across) * (abs(across) > 0.3)
                nose += 0.2 * numpy.sign(up) * (abs(up) > 0.3)
            session.tick(heading=heading, nose=nose, right=pull)
        self.assertTrue(session.finished)

    def test_up_and_down_taps_differ(self):
        for target, expected in (((30, 0), (1, 0)), ((-30, 0), (-1, 0)), ((0, 20), (0, 1)), ((0, -20), (0, -1)), ((-30, 20), (-1, 1))):
            session = Session("up-down")
            session.idea.target, session.idea.target_nose, session.idea.next_pulse = *target, 0
            session.tick()
            self.assertEqual(self.sort(session.new[-1]), expected)

    def test_a_flick_changes_target(self):
        session = Session("switching")
        first, heading = session.idea.target, 0.0
        for _ in range(8):
            heading += 3
            session.tick(heading=heading)
        self.assertGreater(session.idea.target, first)

    def test_hum_is_silent_on_target(self):
        session = Session("magnet")
        session.tick(heading=session.idea.target)
        self.assertEqual(session.out.hum.target[1], 0)


class PathTests(unittest.TestCase):
    def walk(self, session, aim, done=lambda session: False, seconds=240):
        """Turn toward aim(idea), a point, and walk; pull the trigger when done."""
        heading = 0.0
        while not session.finished and session.player.now < seconds:
            idea = session.idea
            x, y = aim(idea)
            wanted = math.degrees(math.atan2(x - idea.x, y - idea.y))
            heading += max(-3, min(3, turn_to(wanted, heading)))
            session.tick(heading=heading, stick=(0.0, 1.0), right=1.0 if done(session) else 0.0)
        return session

    def test_cane_finds_the_opening(self):
        for seed in range(5):
            session, heading = Session("cane", seed), 0.0
            while not session.finished and session.player.now < 60:
                free = session.lock == triggers.OFF  # by feel: only a loose trigger means an opening
                heading += 0 if free else 0.6
                session.tick(heading=heading, right=1.0 if free else 0.0)
            self.assertTrue(session.finished)

    def test_rail_is_silent_on_the_path_and_gravel_on_the_drifting_side(self):
        session = self.walk(Session("rail"), lambda idea: (idea.centre(idea.y + 0.8), idea.y + 0.8))
        self.assertTrue(session.finished)
        self.assertEqual(len(session.felt), 1)  # only the chime
        for x, side in ((3, 1), (-3, -1)):
            session = Session("rail")
            session.idea.x = x
            for _ in range(100):
                session.tick(stick=(0, 1.0))
            self.assertEqual(side_of(session.felt[0]), side)

    def test_doorway(self):
        for seed in range(4):
            def aim(idea):
                return (3 * idea.side, idea.door + 0.8) if idea.y > idea.door + 0.6 else (0, idea.door + 0.8)

            self.assertTrue(self.walk(Session("doorway", seed), aim).finished)

    def test_wall_cannot_be_walked_through(self):
        session = Session("doorway")
        side = session.idea.side
        for _ in range(300):
            session.tick(heading=0.0, stick=(side * 1.0, 0.0))
        self.assertLessEqual(session.idea.x * side, 0.8)

    def test_compass_clunks_at_the_goal(self):
        for seed in range(5):
            session = Session("compass", seed)
            heading = 0.0
            while not session.finished and heading < 400:
                heading += 1
                session.tick(heading=heading, right=1.0 if abs(turn_to(session.idea.goal, heading)) < 5 else 0.0)
            self.assertTrue(session.finished)

    def test_sonar_echoes_come_back_nearest_first(self):
        session = Session("sonar", things=3)
        session.tick(["cross"])
        times = [when for when, _, _ in session.idea.waiting]
        self.assertEqual(times, sorted(times))
        for _ in range(200):
            session.tick()
        self.assertEqual(len(session.felt), 4)
        session.tick(heading=session.idea.things[0][0], right=1.0)
        self.assertTrue(session.finished)

    def test_breadcrumbs_there_and_back(self):
        session = Session("breadcrumbs")
        out = {"there": True}

        def aim(idea):
            out["there"] = out["there"] and idea.y < 5
            return (0, 9) if out["there"] else (0, -0.01)

        self.walk(session, aim, lambda s: not out["there"] and s.idea.y < 1)
        self.assertTrue(session.finished)

    def test_cliff_can_be_passed_and_can_be_fallen_off(self):
        session = self.walk(Session("cliff"), lambda idea: (-0.5 * idea.side, idea.y + 2))
        self.assertTrue(session.finished and not session.notes)
        session = self.walk(Session("cliff"), lambda idea: (9 * idea.side, idea.y + 1))
        self.assertIn("fell", session.notes[0])

    def test_slopes_low_side_and_top(self):
        session = Session("slopes")
        session.idea.top = (8.0, 0.0)  # uphill is to the right, so the left hand is low
        for _ in range(60):
            session.tick(stick=(0, 1.0))
        self.assertEqual(side_of(session.felt[0]), -1)
        session = self.walk(Session("slopes"), lambda idea: idea.top, lambda s: math.dist((s.idea.x, s.idea.y), s.idea.top) < 1)
        self.assertTrue(session.finished)


class CombatTests(unittest.TestCase):
    def test_dodging(self):
        for react, words in ((True, "6 of 6"), (False, "0 of 6")):
            session, heading = Session("dodge"), 0.0
            while not session.finished and session.player.now < 120:
                if react and session.idea.phase == "react":
                    heading += 3 if session.idea.side < 0.5 else -3
                session.tick(heading=heading)
            self.assertIn(words, session.notes[-1])

    def test_parrying_by_feel(self):
        session, pull = Session("parry"), 0.0
        while not session.finished and session.player.now < 120:
            pull = min(1, pull + 0.1) if session.lock == GUN else 0.0
            session.tick(right=pull)
        self.assertIn("6 of 6", session.notes[-1])

    def test_holding_the_trigger_is_not_a_parry(self):
        session = Session("parry")
        for _ in range(1000):
            session.tick(right=1.0)
        self.assertEqual(session.idea.score, 0)

    def test_behind_you_by_feel(self):
        for seed in range(5):
            session, heading = Session("behind", seed), 0.0
            while not session.finished and session.player.now < 120:
                _, strength, where, _ = session.out.hum.target
                heading += 0 if strength == 0 else (1 if where > 0.5 else -1)
                session.tick(heading=heading)
            self.assertTrue(session.finished)

    def test_heartbeat_speeds_up_and_weakens(self):
        session = Session("health")
        for _ in range(100):
            session.tick()
        self.assertEqual(session.felt, [])
        while not session.finished:
            session.tick(left=0.4)
        strengths = [numpy.abs(beat).max() for beat in session.felt[:-1]]
        self.assertGreater(strengths[0], 2 * strengths[-1])

    def test_kicks_fade_and_empty_is_only_a_click(self):
        session = Session("ammo")
        for number in range(22):
            session.tick(right=0.0)
            session.tick(right=1.0)
        kicks = [numpy.abs(effect).max() for effect in session.felt[:11]]
        self.assertEqual(kicks[:10], sorted(kicks[:10], reverse=True))
        self.assertLess(len(session.felt[10]), 4000)
        session.tick(left=1.0)
        while not session.finished:
            session.tick(right=0.0)
            session.tick(right=1.0)

    def test_crowd_can_be_counted(self):
        session = Session("crowd")
        while not session.finished:
            for _ in session.idea.crowd:
                session.tick(["right"])
            session.tick(["triangle"])
        for note in session.notes:
            self.assertEqual(note.split()[0], note.split()[-1])


class MenuTests(unittest.TestCase):
    def test_list_stops_at_both_ends(self):
        session = Session("list")
        session.tick(["up"])
        for _ in range(20):
            session.tick(["down"])
        self.assertEqual(session.idea.at, 7)
        self.assertTrue(session.tick(["cross"]))

    def test_slider_notches(self):
        session = Session("trigger-slider")
        for number in range(101):
            session.tick(right=number / 100)
        self.assertEqual(len(session.felt), 10)
        session.tick(["cross"], right=1.0)
        self.assertEqual(session.notes, ["set to 100 percent"])

    def test_controls_feel_different(self):
        session = Session("item-types")
        session.tick(["right"])
        empty = session.new[-1]
        session.tick(["cross"])
        self.assertGreater(numpy.abs(session.new[-1]).sum(), 1.5 * numpy.abs(empty).sum())

    def test_braille(self):
        self.assertEqual(braille_cells("hi 10b"), ["125", "24", None, "3456", "1", "245", "56", "12"])
        for style in (1, 2):
            session = Session("message", style=style, options={"text": "SOS 42"})
            while not session.finished:
                session.tick()

    def test_map_goal_can_be_reached(self):
        for seed in range(4):
            session = Session("map", seed)
            rooms = self.route((0, 0), session.idea.goal, lambda a, b: not session.idea.blocked(a, b), 3)
            for room in rooms:
                for _ in range(2000):
                    dx, dy = room[0] + 0.5 - session.idea.x, room[1] + 0.5 - session.idea.y
                    if math.hypot(dx, dy) < 0.1:
                        break
                    session.tick(lean=max(-25, min(25, 80 * dx)), nose=-max(-25, min(25, 80 * dy)))
            session.tick(right=1.0)
            self.assertTrue(session.finished)

    @staticmethod
    def route(start, goal, joined, size):
        paths, seen = [[start]], {start}
        while paths:
            path = paths.pop(0)
            if path[-1] == goal:
                return path
            x, y = path[-1]
            for cell in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if all(0 <= part < size for part in cell) and cell not in seen and joined((x, y), cell):
                    seen.add(cell)
                    paths.append([*path, cell])
        raise AssertionError("no way through")


class WildTests(unittest.TestCase):
    def test_scenes_play_through(self):
        for name in ("passing", "message", "voices", "colours", "mood", "film"):
            with self.subTest(idea=name):
                session = Session(name)
                while not session.finished:
                    session.tick()
                    self.assertLess(session.player.now, 90)
                self.assertTrue(all(numpy.abs(effect).max() > 0.3 for effect in session.felt))

    def test_marble_reaches_the_corner_and_never_leaves_the_maze(self):
        for seed in range(6):
            session = Session("marble", seed)
            idea = session.idea
            corner = (idea.size - 1,) * 2
            cells = MenuTests.route((0, 0), corner, lambda a, b: frozenset((a, b)) in idea.open, idea.size)
            while not session.finished and session.player.now < 200:
                here = (math.floor(idea.x), math.floor(idea.y))
                self.assertTrue(all(0 <= part < idea.size for part in here))
                if here not in cells:
                    cells = MenuTests.route(here, corner, lambda a, b: frozenset((a, b)) in idea.open, idea.size)
                at = cells.index(here)
                target = cells[min(at + 1, len(cells) - 1)]
                centred = [value - part - 0.5 for value, part in zip((idea.x, idea.y), here)]
                goal = [part + 0.5 for part in target]
                for axis in (0, 1):  # line up with the opening before going through it
                    if target[axis] == here[axis] and abs(centred[axis]) > 0.2:
                        goal[1 - axis] = here[1 - axis] + 0.5
                push = [4 * (g - v) - 2 * speed for g, v, speed in zip(goal, (idea.x, idea.y), (idea.vx, idea.vy))]
                session.tick(lean=max(-25, min(25, 10 * push[0])), nose=max(-25, min(25, -10 * push[1])))
            self.assertTrue(session.finished)

    def test_fish_can_be_landed_and_lost(self):
        for careful, words in ((True, "landed it"), (False, "the line snapped")):
            session, heading, nose = Session("fishing", fish_strength=0.5 if careful else 1.0), 0.0, 0.0
            while not session.finished and session.player.now < 200:
                idea, pull = session.idea, 0.0
                if idea.phase == "ready":
                    nose += 3
                elif idea.phase == "biting":
                    pull = 1.0
                elif idea.phase == "fighting":
                    lean = -25 if idea.pull_side > 0 else 25
                    heading += 1 * numpy.sign((lean if careful else -lean) + idea.centre - heading)
                    pull = 1.0 if not careful or idea.strain < 0.7 else 0.0
                session.tick(heading=heading, nose=nose, right=pull)
            self.assertEqual(session.notes[-1], words)

    def test_lock_opens_by_feel(self):
        for seed in range(4):
            session, heading, way, pull = Session("lockpick", seed), 0.0, 0.3, 0.0
            while not session.finished and session.player.now < 300:
                if session.lock and session.lock[0] == GUN[0]:  # the trigger has hardened
                    pull = min(1, pull + 0.05)
                else:
                    pull = 0.0
                    way = -way if abs(heading) > 50 and heading * way > 0 else way
                    heading += way
                session.tick(heading=heading, right=pull)
            self.assertTrue(session.finished)

    def test_water_follows_the_tilt(self):
        session = Session("water")
        for _ in range(1500):
            session.tick(lean=20.0)
        self.assertGreater(session.out.hum.target[2], 0.7)
        self.assertTrue(session.tick(["circle"], lean=20.0))

    def test_sculpture_shapes_and_guess(self):
        session = Session("sculpture", rounds=1)
        session.idea.shape = "circle"
        for number in range(60):
            session.tick(heading=float(number))
        self.assertEqual(len(session.felt), 1)  # one edge
        self.assertTrue(session.tick(["circle"], heading=0.0))

    def test_song_follows_the_hand(self):
        lengths = []
        for beats_a_minute in (100, 200):
            session = Session("conduct")
            while not session.finished and session.player.now < 200:
                nose = 20 * math.cos(2 * math.pi * session.player.now * beats_a_minute / 60)
                session.tick(nose=nose)
            self.assertTrue(session.finished)
            lengths.append(session.player.now)
        self.assertAlmostEqual(lengths[0] / lengths[1], 2, delta=0.25)

    def test_conducting_rests_when_the_hand_stops(self):
        session = Session("conduct")
        while session.player.now < 4:
            session.tick(nose=20 * math.cos(2 * math.pi * session.player.now * 1.7))
        for _ in range(250):
            session.tick()
        at = session.idea.place
        for _ in range(100):
            session.tick()
        self.assertEqual(session.idea.place, at)

    def test_theremin_rises_to_the_right(self):
        session = Session("theremin", in_tune=0)
        session.tick(heading=40.0, right=1.0)
        self.assertAlmostEqual(session.out.hum.target[0], 330, delta=1)


class RunnerTests(unittest.TestCase):
    """The real main loop with stand-ins for the hardware."""

    class FakeStream:
        def __init__(self, *_):
            self.voice, self.played = None, []

        def __enter__(self):
            return self

        def __exit__(self, *_):
            self.closed = True

        def play(self, effect, gain=1.0):
            self.played.append(effect)

        def check(self):
            pass

    class FakeTriggers(FakeStream):
        tick = 0

        def set(self, effect):
            self.played.append(effect)

        def calibration(self):
            return TiltTests.CALIBRATION

        def reports(self, _):
            self.tick += 1
            report = bytearray(64)
            report[1:5] = bytes([128] * 4)
            report[8] = 0x28 if self.tick > 300 and self.tick % 2 else 0x08  # cross, over and over
            struct.pack_into("<6hI", report, 16, 0, 0, 0, 0, 8192, 0, self.tick * 12000)
            return [bytes(report)]

    def test_an_idea_runs_from_start_to_finish(self):
        motors, speaker = self.FakeStream(), self.FakeStream()

        with (
            mock.patch.object(runner, "LiveHaptics", lambda: motors),
            mock.patch.object(runner, "LiveSound", lambda level: speaker),
            mock.patch.object(runner.triggers, "Triggers", self.FakeTriggers),
            mock.patch.object(runner.time, "sleep"),
            contextlib.redirect_stdout(io.StringIO()) as printed,
        ):
            runner.run(ideas.find("25"))
        self.assertIn("chose item 1 of 8", printed.getvalue())
        self.assertEqual(len(motors.played), 2)  # the start taps, then the click
        self.assertTrue(motors.closed and speaker.closed)


class GemTests(unittest.TestCase):
    def test_a_game_can_be_played_with_hints(self):
        for seed in range(4):
            for kinds in (4, 6):
                session = Session("gems", seed, kinds=kinds)
                while not session.finished and session.player.now < 600:
                    idea = session.idea
                    if session.player.now < idea.busy or not idea.left:
                        session.tick()
                        continue
                    self.assertFalse(idea.matched())
                    session.tick(["triangle"])
                    way = session.notes[-1].split()[-1]
                    before = idea.score
                    session.tick([way], buttons=frozenset({"cross", way}))
                    self.assertGreater(idea.score, before)
                self.assertTrue(session.finished)

    def test_sound_keeps_step_with_the_hands(self):
        session = Session("gems")
        x, y, way = session.idea.hint()
        session.idea.swap(x, y, way)
        session.idea.resolve(session.player, session.out)
        self.assertEqual(session.out.felt[0].shape, session.out.heard[0].shape)

    def test_gems_fall_straight_down(self):
        idea = Session("gems").idea
        before = list(idea.board[2])
        moved = idea.clear({(2, 0), (2, 1), (2, 2)})
        self.assertEqual(idea.board[2][:3], before[3:])
        self.assertEqual({(x, rows) for x, _, rows in moved}, {(2, 3)})

    def test_a_useless_swap_changes_nothing(self):
        session = Session("gems")
        idea = session.idea
        while session.player.now < idea.busy:
            session.tick()
        x, y = next((x, y) for x in range(5) for y in range(6) if not idea.works(x, y, "right"))
        idea.x, idea.y, board = x, y, [list(column) for column in idea.board]
        session.tick(["right"], buttons=frozenset({"cross", "right"}))
        self.assertEqual(idea.board, board)

    def test_explosions_and_landings_are_felt_on_their_own_side(self):
        idea = Session("gems").idea
        for x, side in ((0, -1), (5, 1)):
            self.assertEqual(side_of(idea.explosion({(x, y) for y in range(3)}, 0)[0]), side)
            self.assertEqual(side_of(idea.landings([(x, 0, 2)])[0]), side)


class OwnIdeaGuideTests(unittest.TestCase):
    """The examples in docs/making-your-own.md must keep working."""

    ROOT = Path(__file__).resolve().parent.parent

    def test_the_example_idea(self):
        guide = (self.ROOT / "docs" / "making-your-own.md").read_text()
        code = guide.split("```python\n")[1].split("```")[0]
        names = {"__name__": "haptic_vision.ideas.mine", "__package__": "haptic_vision.ideas"}
        exec(code, names)
        with mock.patch.object(ideas, "IDEAS", [*ideas.IDEAS, *names["IDEAS"]]):
            session = Session("knock")
            session.tick(left=1.0)
            self.assertEqual(side_of(session.new[0]), -1)
            self.assertTrue(session.tick(["circle"]))

    def test_the_example_for_other_programs(self):
        example = runpy.run_path(str(self.ROOT / "examples" / "from_another_program.py"))
        for name in example["EVENTS"]:
            effect = example["effect_for"](f"{name} 1 0.8\n")
            self.assertEqual(effect.shape[1], 2)
        self.assertEqual(side_of(example["effect_for"]("land 0 0.8")), -1)


class TiltTests(unittest.TestCase):
    CALIBRATION = bytes([5]) + struct.pack("<17h", 0, 0, 0, 9000, -9000, 9000, -9000, 9000, -9000, 540, 540, *[0] * 6) + bytes(6)

    def move(self, axis, speed, up_after):
        """Turn at `speed` degrees a second for half a second, with gravity moving to match."""
        heading = motion.Heading(self.CALIBRATION)
        for number in range(126):
            angle = math.radians(speed * number * 0.004)
            gyro = [0, 0, 0]
            gyro[axis] = round(speed / 0.06)
            report = bytearray(64)
            struct.pack_into("<6hI", report, 16, *gyro, *(round(8192 * part) for part in up_after(angle)), number * 12000)
            heading.update(bytes(report))
        return heading

    def test_raising_the_front(self):
        tilted = self.move(0, 60, lambda a: (0, math.cos(a), -math.sin(a)))
        self.assertAlmostEqual(tilted.nose_up, 30, delta=1)
        self.assertAlmostEqual(tilted.nose_speed, 60, delta=2)

    def test_leaning_right(self):
        tilted = self.move(2, -60, lambda a: (math.sin(a), math.cos(a), 0))
        self.assertAlmostEqual(tilted.lean_right, 30, delta=1)

    def test_buttons(self):
        report = bytearray(64)
        report[8] = 0x21  # cross, with the d-pad up and right
        self.assertEqual(runner.buttons_in(bytes(report)), {"cross", "up", "right"})
        report[8] = 0x08
        self.assertEqual(runner.buttons_in(bytes(report)), frozenset())


if __name__ == "__main__":
    unittest.main()
