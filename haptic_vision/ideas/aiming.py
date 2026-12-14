"""Ideas 1 to 9: finding a target by turning the controller, and knowing you have it."""

import numpy

from .. import triggers
from ..trigger_demo import gunshot
from .base import GUN, LEFT, LOCKED, MIDDLE, RIGHT, Idea, chime, click, clunk, joined, rest, tap, unclick

COMMON = {
    "targets": (5, 1, 50, "how many targets"),
    "width_degrees": (8.0, 2, 40, "how wide each target is; smaller is harder"),
    "spread_degrees": (60.0, 25, 170, "how far to either side they can be"),
}


class Aim(Idea):
    """Shared rules: guide the player to a target, click into place, unlock the trigger, fire."""

    settings = COMMON
    vertical = False
    how = "Turn to the target, then pull the trigger through."

    def begin(self, player, out):
        self.shot = gunshot(self.random)
        self.left = self.config["targets"]
        self.ready = False
        out.lock(LOCKED)
        self.place_target(player)

    def place_target(self, player):
        spread = self.config["spread_degrees"]
        options = self.random.uniform(-spread, spread, 100)
        far = [x for x in options if abs(x - player.heading) >= max(20, 2 * self.config["width_degrees"])]
        self.target = float(far[0]) if far else (-spread if player.heading > 0 else spread)
        self.target_nose = float(self.random.uniform(-25, 25)) if self.vertical else 0.0
        self.on, self.next_pulse, self.began = False, player.now + 0.9, player.now
        self.placed(player)

    def placed(self, player):
        pass

    def gaps(self, player):
        """(turn needed, tilt needed, distance in degrees)."""
        across = self.target - player.heading
        up = self.target_nose - player.nose if self.vertical else 0.0
        return across, up, float(numpy.hypot(across, up))

    def closeness(self, distance: float) -> float:
        return 1 - min(1.0, max(0.0, distance - self.config["width_degrees"] / 2) / 60)

    def due(self, player, rate: float) -> bool:
        if player.now < self.next_pulse:
            return False
        self.next_pulse = player.now + 1 / rate
        return True

    def step(self, player, out):
        self.move(player)
        across, up, distance = self.gaps(player)
        was_on, half = self.on, self.config["width_degrees"] / 2
        self.on = distance <= half * (1.4 if was_on else 1.0)
        if self.on and not was_on:
            self.arrive(player, out)
        elif was_on and not self.on:
            self.leave(player, out)
        if player.pull < 0.15:
            self.ready = True
        elif self.ready and self.on and player.pull > 0.55:
            self.ready = False
            out.drone(150, 0)
            out.say(f"hit after {player.now - self.began:.1f} s")
            felt, heard = chime()
            out.play(joined(self.shot, felt), joined(0.6 * self.shot, heard))
            out.lock(LOCKED)
            self.left -= 1
            if self.left:
                self.place_target(player)
            return not self.left
        if self.on:
            self.hold(player, distance, out)
        else:
            self.guide(player, across, up, distance, out)
        return False

    def move(self, player):
        pass

    def arrive(self, player, out):
        out.play(*click())
        out.lock(GUN)

    def leave(self, player, out):
        out.play(*unclick())
        out.lock(LOCKED)

    def hold(self, player, distance, out):
        pass  # silence is the signal that you are there

    def guide(self, player, across, up, distance, out):
        near = self.closeness(distance)
        if self.due(player, 2 + 10 * near**1.5):
            where = RIGHT if across > 0 else LEFT
            out.play(tap(180, 0.018, 0.6 + 0.4 * near, where), tap(700, 0.01, 0.25, where))


class ClickIntoPlace(Aim):
    number, name = 1, "click"
    summary = "A crisp click on reaching the target and a softer one on leaving it."


class SafeDial(Aim):
    number, name = 2, "safe-dial"
    summary = "Light ticks as you turn, closer together near the target, and a heavy clunk at it."
    settings = {**COMMON, "tick_degrees": (6.0, 1, 30, "turn between ticks when far away")}

    def placed(self, player):
        self.last_tick = player.heading

    def guide(self, player, across, up, distance, out):
        spacing = self.config["tick_degrees"] * (1 - 0.7 * self.closeness(distance))
        if abs(player.heading - self.last_tick) >= spacing:
            right_way = abs(across) < abs(self.target - self.last_tick)
            self.last_tick = player.heading
            # Going the wrong way ticks dull and low.
            out.play(tap(260 if right_way else 95, 0.006, 0.5), tap(1300 if right_way else 350, 0.003, 0.3))

    def arrive(self, player, out):
        out.play(*clunk())
        out.lock(GUN)


class Magnet(Aim):
    number, name = 3, "magnet"
    summary = "A hum that rises and tightens as you close in, then goes silent when you are there."

    def guide(self, player, across, up, distance, out):
        near = self.closeness(distance)
        out.drone(85 + 175 * near, 0.25 + 0.55 * near, 0.9 if across > 0 else 0.1)

    def arrive(self, player, out):
        out.drone(260, 0)
        super().arrive(player, out)


class TuningFork(Aim):
    number, name = 4, "tuning-fork"
    summary = "A tone that wobbles faster the further off you are and holds steady on target."

    def guide(self, player, across, up, distance, out):
        out.drone(170, 0.55, 0.8 if across > 0 else 0.2, wobble=min(14.0, 1.5 + distance / 5))

    def hold(self, player, distance, out):
        out.drone(170, 0.5, MIDDLE, wobble=0)


class LockStrength(Aim):
    number, name = 5, "lock-strength"
    summary = "The trigger's wall gets crisper the more central your aim is."

    def arrive(self, player, out):
        out.play(*click())
        self.crisp = 0

    def hold(self, player, distance, out):
        crisp = int(numpy.clip(round(8 - 7 * distance / (self.config["width_degrees"] * 0.7)), 1, 8))
        if crisp != self.crisp:
            self.crisp = crisp
            out.lock(triggers.breaking_point(2, 4, crisp))


class UpAndDown(Aim):
    number, name, vertical = 6, "up-down", True
    summary = "Sides as before, plus high taps when the target is above and low thuds when below."
    how = "Turn and tilt toward the target, then pull the trigger through."

    def guide(self, player, across, up, distance, out):
        if not self.due(player, 2 + 5 * self.closeness(distance) ** 1.5):
            return
        half = self.config["width_degrees"] / 2
        parts = []
        if abs(across) > half * 0.7:
            parts.append(tap(180, 0.018, 0.9, RIGHT if across > 0 else LEFT))
        if abs(up) > half * 0.7:
            parts.append(tap(330, 0.006, 0.8) if up > 0 else tap(75, 0.04, 1.0))
        out.play(joined(*parts) if parts else tap(180, 0.018, 0.6))


class MovingTarget(Aim):
    number, name = 7, "moving"
    summary = "The target walks about. After each pulse, a small echo shows which way it is going."
    settings = {**COMMON, "target_speed": (9.0, 1, 60, "degrees a second the target moves"), "width_degrees": (12.0, 2, 40, COMMON["width_degrees"][3])}

    def placed(self, player):
        self.way = -1.0 if self.target > 0 else 1.0

    def move(self, player):
        self.target += self.way * self.config["target_speed"] * player.step
        if abs(self.target) > self.config["spread_degrees"]:
            self.way = -1.0 if self.target > 0 else 1.0

    def echo(self):
        return joined(rest(0.05), tap(290, 0.006, 0.4, RIGHT if self.way > 0 else LEFT))

    def guide(self, player, across, up, distance, out):
        near = self.closeness(distance)
        if self.due(player, 2 + 6 * near**1.5):
            out.play(joined(tap(180, 0.018, 0.6 + 0.4 * near, RIGHT if across > 0 else LEFT), self.echo()))

    def hold(self, player, distance, out):
        if self.due(player, 2.5):
            out.play(self.echo())


class TargetIdentity(Aim):
    number, name = 8, "identity"
    summary = "Three kinds of target, each with its own heartbeat: scout, guard and brute."
    KINDS = {"scout": (250, 0.07, 3.6), "guard": (140, 0.14, 1.7), "brute": (70, 0.24, 0.9)}  # Hz, beat gap, beats a second

    def placed(self, player):
        self.kind = str(self.random.choice(list(self.KINDS)))

    def beat(self, strength, where):
        hz, space, _ = self.KINDS[self.kind]
        one = tap(hz, 4.0 / hz, strength, where)[: int(space * 48000)]
        return joined(one, rest(max(0.0, space - len(one) / 48000)), 0.7 * one)

    def guide(self, player, across, up, distance, out):
        if self.due(player, self.KINDS[self.kind][2]):
            out.play(self.beat(0.5 + 0.5 * self.closeness(distance), RIGHT if across > 0 else LEFT))

    def hold(self, player, distance, out):
        if self.due(player, self.KINDS[self.kind][2]):
            out.play(self.beat(0.8, MIDDLE))

    def arrive(self, player, out):
        out.say(f"reached a {self.kind}")
        super().arrive(player, out)


class TargetSwitching(Aim):
    number, name = 9, "switching"
    summary = "Several targets at once. Flick the controller to choose the next one on that side."
    how = "Flick left or right to change target, turn to it, then pull the trigger through."
    settings = {**COMMON, "flick_speed": (220.0, 80, 600, "degrees a second that counts as a flick")}

    def begin(self, player, out):
        spread = self.config["spread_degrees"]
        self.others = sorted(numpy.linspace(-spread, spread, self.config["targets"]) if self.config["targets"] > 1 else [spread])
        self.calm_at = 0.0
        super().begin(player, out)

    def place_target(self, player):
        self.target = min(self.others, key=lambda angle: abs(angle - player.heading))
        self.others.remove(self.target)
        self.target_nose, self.on, self.began, self.next_pulse = 0.0, False, player.now, player.now + 0.5

    def step(self, player, out):
        if abs(player.turn_speed) > self.config["flick_speed"] and player.now > self.calm_at:
            self.calm_at = player.now + 0.6
            way = 1 if player.turn_speed > 0 else -1
            beyond = [angle for angle in self.others if (angle - self.target) * way > 0]
            if beyond:
                chosen = min(beyond, key=lambda angle: abs(angle - self.target))
                self.others.remove(chosen)
                self.others.append(self.target)
                self.target, self.on = chosen, False
                self.next_pulse = player.now + 0.35
                where = RIGHT if way > 0 else LEFT
                out.lock(LOCKED)
                out.play(joined(tap(120, 0.02, 1.0, where), rest(0.04), tap(120, 0.02, 1.0, where)))
            else:
                out.play(*clunk(0.7, RIGHT if way > 0 else LEFT))  # nothing further that way
        return super().step(player, out)


class LockOn(MovingTarget):
    number, name = 41, "lock-on"
    summary = "Ideas 1, 3 and 7 together: a moving target, a tightening hum, a click into silence."

    def guide(self, player, across, up, distance, out):
        Magnet.guide(self, player, across, up, distance, out)
        if self.due(player, 2.5):
            out.play(self.echo())

    def arrive(self, player, out):
        out.drone(260, 0)
        super().arrive(player, out)


IDEAS = [ClickIntoPlace, SafeDial, Magnet, TuningFork, LockStrength, UpAndDown, MovingTarget, TargetIdentity, TargetSwitching, LockOn]
