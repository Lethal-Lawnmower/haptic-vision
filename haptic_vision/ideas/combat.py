"""Ideas 18 to 24: danger, timing and your own condition."""

import numpy

from ..textures import rushing_air, sides, smooth_step, spring_bounce, struck
from ..trigger_demo import gunshot
from .base import GUN, LEFT, MIDDLE, OFF, RIGHT, Idea, Scene, chime, click, clunk, failure, heartbeat, joined, place, rest, tap, turn_to

RATE = 48000


class TrainRule(Scene):
    number, name = 18, "passing"
    summary = "Enemies come near, pass and fade on their own side: a runner, a brute, and one that stops beside you."
    how = "Just feel. Nothing to press."
    settings = {"seconds": (5.0, 2, 15, "how long each one takes to go by")}

    def passer(self, hz, steps_a_second, start, end, stops=False):
        seconds = self.config["seconds"]
        times = numpy.arange(int(seconds * RATE)) / RATE
        level = seconds * 0.45
        near = numpy.exp(-numpy.abs(times - level) / (seconds * 0.13))
        if stops:
            near = numpy.where(times > level, 1.0, near)
        path = start + (end - start) * smooth_step(times, level * 0.5, seconds - level * 0.5)
        felt, heard = numpy.zeros((len(times), 2)), numpy.zeros((len(times), 2))
        for when in numpy.arange(0.05, seconds - 0.2, 1 / steps_a_second):
            at = int(when * RATE)
            balance = sides(path[at : at + 1])
            for target, scale in ((felt, 1), (heard, 4)):
                step = struck([(hz * scale, 1.0, 3.0 / hz), (hz * scale * 1.9, 0.4, 1.2 / hz)], 0.18)
                part = target[at : at + len(step)]
                part += (step[:, None] * balance * near[at])[: len(part)]
        breath = rushing_air(90 + 60 * near, 18, self.random) * 0.25 * near**2
        felt += breath[:, None] * sides(path)
        return felt / numpy.abs(felt).max(), 0.6 * heard / numpy.abs(heard).max()

    def script(self):
        yield "a light runner, left to right", *self.passer(190, 5.0, 0.03, 0.97)
        yield "a heavy brute, right to left", *self.passer(72, 1.8, 0.97, 0.03)
        yield "one that stops beside you, on the left", *self.passer(120, 2.6, 0.5, 0.05, stops=True)


class Timed(Idea):
    """Shared rules for reacting in time: a warning, then a short chance."""

    settings = {"rounds": (6, 1, 50, "how many attacks"), "window_seconds": (0.45, 0.1, 2, "how long you have to react")}

    def begin(self, player, out):
        self.left, self.score, self.phase = self.config["rounds"], 0, "wait"
        self.at = player.now + 1.5

    def finish_round(self, player, out, good):
        self.score += good
        out.play(*(chime() if good else failure()))
        self.left -= 1
        self.phase, self.at = "wait", player.now + float(self.random.uniform(1.4, 3.0))
        if not self.left:
            out.say(f"{self.score} of {self.config['rounds']} in time")
        return not self.left


class AttackWarning(Timed):
    number, name = 19, "dodge"
    summary = "A spring squeezes on the side the blow comes from. The snap is the moment to dodge."
    how = "When it snaps, flick the controller away from that side."
    settings = {**Timed.settings, "flick_speed": (130.0, 40, 500, "degrees a second that counts as a dodge")}

    def begin(self, player, out):
        super().begin(player, out)
        bounce = spring_bounce(0.8, 0.35)
        self.squeeze = int(0.8 * RATE)
        self.felt = {side: place(bounce, side, 0.95) for side in (LEFT, RIGHT)}

    def step(self, player, out):
        if self.phase == "wait" and player.now >= self.at:
            self.side = LEFT if self.random.random() < 0.5 else RIGHT
            out.play(self.felt[self.side], 0.35 * self.felt[self.side])
            self.phase, self.at = "warn", player.now + self.squeeze / RATE
        elif self.phase == "warn" and player.now >= self.at:
            self.phase, self.at = "react", player.now + self.config["window_seconds"]
        elif self.phase == "react":
            away = player.turn_speed if self.side == LEFT else -player.turn_speed
            if away > self.config["flick_speed"]:
                return self.finish_round(player, out, True)
            if player.now >= self.at:
                out.play(tap(70, 0.09, 1.0, self.side), tap(210, 0.06, 0.6, self.side))
                return self.finish_round(player, out, False)
        return False


class ParryWindow(Timed):
    number, name = 20, "parry"
    summary = "The trigger's wall appears only while a parry would work. Push through it in time."
    how = "Rest a finger on the trigger. When a wall appears, push through it at once."

    def begin(self, player, out):
        super().begin(player, out)
        self.rested = False  # a trigger already held down does not count
        out.lock(OFF)

    def step(self, player, out):
        if player.pull < 0.35:
            self.rested = True
        if self.phase == "wait" and player.now >= self.at and self.rested:
            self.phase, self.at = "react", player.now + self.config["window_seconds"]
            out.lock(GUN)
            out.play(tap(290, 0.006, 0.6), tap(1400, 0.004, 0.35))
        elif self.phase == "react":
            good = self.rested and player.pull > 0.55
            if good or player.now >= self.at:
                self.rested = False
                out.lock(OFF)
                if good:
                    out.play(place(struck([(310, 0.8, 0.12), (326, 0.6, 0.12)], 0.4), MIDDLE, 0.9), tap(1250, 0.08, 0.6))
                return self.finish_round(player, out, good)
        return False


class BehindYou(Idea):
    number, name = 21, "behind"
    summary = "A low rumble when something is behind you, in the hand you should turn toward."
    how = "Turn toward the rumble until it clicks into silence."
    settings = {"rounds": (5, 1, 50, "how many times"), "facing_degrees": (20.0, 5, 90, "how close counts as facing it")}

    def begin(self, player, out):
        self.left = self.config["rounds"]
        self.hide(player)

    def hide(self, player):
        self.bearing = player.heading + 180 + float(self.random.uniform(-60, 60))
        self.at = player.now + 1.2
        # Keep to one way round, so the side does not flip at exactly half a turn.
        self.way = 1 if turn_to(self.bearing, player.heading) > 0 else -1

    def step(self, player, out):
        gap = turn_to(self.bearing, player.heading)
        if abs(gap) < 150:
            self.way = 1 if gap > 0 else -1
        if player.now < self.at:
            out.drone(64, 0)
        elif abs(gap) <= self.config["facing_degrees"]:
            out.drone(64, 0)
            out.play(*click())
            self.left -= 1
            if not self.left:
                return True
            self.hide(player)
        else:
            out.drone(64 + 30 * (1 - abs(gap) / 180), 0.3 + 0.6 * abs(gap) / 180, 0.95 if self.way > 0 else 0.05, wobble=3)
        return False


class HealthHeartbeat(Idea):
    number, name = 22, "health"
    summary = "Silent while healthy; a heartbeat that gets faster and weaker as health drops."
    how = "Left trigger hurts you, right trigger heals you. Circle leaves."
    settings = {"silent_above": (70, 10, 100, "percent of health above which there is no heartbeat"), "percent_a_second": (25.0, 5, 100, "how fast the triggers change it")}

    def begin(self, player, out):
        self.health, self.next_beat, self.told = 100.0, 0.0, 10
        self.beats = [heartbeat(85 + 45 * (1 - level / 10), 0.35 + 0.65 * level / 10, space=0.1 + 0.08 * level / 10) for level in range(11)]

    def step(self, player, out):
        self.health += (player.right - player.left) * self.config["percent_a_second"] * player.step
        self.health = min(100.0, max(0.0, self.health))
        if self.health <= 0:
            out.play(joined(tap(85, 0.05, 0.4), rest(0.5), tap(75, 0.12, 0.25)), None)
            out.say("no health left")
            return True
        limit_ = self.config["silent_above"]
        if self.health < limit_ and player.now >= self.next_beat:
            share = self.health / limit_
            beat = self.beats[round(10 * share)]
            out.play(beat, 0.3 * beat)
            self.next_beat = player.now + 0.36 + 0.75 * share
        if int(self.health // 10) != self.told:
            self.told = int(self.health // 10)
            out.say(f"health {self.health:.0f} percent")
        return False


class Ammunition(Idea):
    number, name = 23, "ammo"
    summary = "Each shot kicks a little less, then a dry click and a loose trigger when empty."
    how = "Right trigger fires. Pull the left trigger to reload. Two magazines end it."
    settings = {"rounds": (10, 2, 40, "shots in a magazine"), "last_kick": (0.3, 0.05, 1, "strength of the last shot")}

    def begin(self, player, out):
        self.shot = gunshot(self.random)
        self.count, self.ready, self.empties = self.config["rounds"], False, 0
        out.lock(GUN)

    def step(self, player, out):
        if player.right < 0.15:
            self.ready = True
        elif self.ready and player.right > 0.55:
            self.ready = False
            if self.count:
                share = (self.count - 1) / (self.config["rounds"] - 1)
                kick = self.config["last_kick"] + (1 - self.config["last_kick"]) * share
                self.count -= 1
                out.play(kick * self.shot, 0.5 * kick * self.shot)
                if not self.count:
                    self.empties += 1
                    out.lock(OFF)
                    if self.empties == 2:
                        return True
            else:
                out.play(tap(320, 0.003, 0.45), tap(1700, 0.003, 0.35))
        if player.left > 0.8 and not self.count:
            self.count = self.config["rounds"]
            out.lock(GUN)
            out.play(joined(clunk(0.7, LEFT)[0], clunk(0.9, RIGHT)[0]), joined(clunk(0.7, LEFT)[1], clunk(0.9, RIGHT)[1]))
        return False


class CrowdCount(Idea):
    number, name = 24, "crowd"
    summary = "One tap for each enemy in view, from left to right; heavier taps are nearer."
    how = "Cross feels the crowd. Press right on the d-pad once per enemy, then triangle to check."
    settings = {"most": (6, 2, 12, "largest crowd"), "rounds": (4, 1, 20, "how many crowds"), "tap_gap": (0.24, 0.12, 0.8, "seconds between taps")}

    def begin(self, player, out):
        self.left = self.config["rounds"]
        self.gather(out)

    def gather(self, out):
        count = int(self.random.integers(1, self.config["most"] + 1))
        self.crowd = sorted((float(where), float(near)) for where, near in self.random.uniform(0, 1, (count, 2)))
        self.answer = 0
        self.show(out)

    def show(self, out):
        parts = [rest(0.5)]
        for where, near in self.crowd:
            parts += [tap(200 - 90 * near, 0.02, 0.45 + 0.55 * near, where)[: int(0.1 * RATE)], rest(self.config["tap_gap"] - 0.1)]
        out.play(joined(*parts), 0.3 * joined(*parts))

    def step(self, player, out):
        if "cross" in player.pressed:
            self.show(out)
        if "right" in player.pressed:
            self.answer += 1
            out.play(tap(280, 0.005, 0.35), None)
        if "triangle" in player.pressed:
            good = self.answer == len(self.crowd)
            out.say(f"{len(self.crowd)} enemies, you said {self.answer}")
            out.play(*(chime() if good else failure()))
            self.left -= 1
            if not self.left:
                return True
            self.gather(out)
        return False


IDEAS = [TrainRule, AttackWarning, ParryWindow, BehindYou, HealthHeartbeat, Ammunition, CrowdCount]
