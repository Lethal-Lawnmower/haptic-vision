"""Idea 44: one ball to roll, toss and juggle by moving the controller.

The controller is a shallow tray. The ball is always where the hands feel it: it rolls
downhill, leaves the hands when tossed, and lands on the side it has drifted to.
"""

import math

import numpy

from .. import bouncing
from ..feel import SAMPLE_RATE as RATE
from ..textures import rushing_air, sides
from .base import LEFT, RIGHT, Idea, chime, clunk, place, tap

RUBBER = bouncing.Spring(0.11, 1.0, 85, 190, ((72, 1.0, 0.035),), 14, 0.055, 45)
WARNING_SECONDS = 0.28  # air rushing up before a landing
TURNS = 1.6  # how often the ball turns over between one side and the other
EARLY, LATE = 0.16, 0.22  # a toss this close to a landing keeps the juggle going
LOWEST = 0.035  # a bounce lower than this is just rolling


def landing(height: float, where: float, octave: float = 1.0):
    """The ball squashes into the hands and springs back."""
    down = bouncing.squeeze(RUBBER, height, octave)
    up, _ = bouncing.boing(RUBBER, height, octave)
    return place(numpy.concatenate([down, up]), where, 0.3 + 0.7 * height)


def toss(height: float, where: float, streak: int):
    """Leaving the hands: a quick upward stroke, higher with each catch in a row."""
    times = numpy.arange(int(0.1 * RATE)) / RATE
    hz = (130 + 14 * min(streak, 8)) * (1 + 9 * times)
    stroke = numpy.sin(2 * numpy.pi * numpy.cumsum(hz) / RATE) * numpy.sin(numpy.pi * times / 0.1) ** 0.7
    return place(stroke, where, 0.45 + 0.4 * height)


def coming_down(random, height: float, where: float):
    along = numpy.linspace(0, 1, int(WARNING_SECONDS * RATE))
    rush = rushing_air(130 + 130 * along, 45, random) * along**2 * numpy.minimum(1, (1 - along) / 0.05)
    return (0.15 + 0.25 * height) * (rush / numpy.abs(rush).max())[:, None] * sides(numpy.array([where]))


class Juggle(Idea):
    number, name = 44, "juggle"
    summary = "A rubber ball on the controller: tilt to roll it, flick up to toss it, and catch it again and again."
    how = (
        "Lean left or right and it rolls that way. Flick the front up to toss it; a harder flick goes higher. "
        "Air rushes up just before it lands: flick again then to keep juggling, or let it bounce and roll."
    )
    settings = {
        "play_seconds": (45.0, 10, 170, "how long it lasts"),
        "slope": (1.0, 0.3, 3, "how strongly tilting pulls the ball"),
        "bounce": (0.55, 0.1, 0.85, "how much height each bounce keeps"),
        "toss_speed": (70.0, 25, 300, "degrees a second that counts as a toss"),
        "air_seconds": (1.1, 0.5, 3, "how long the highest toss stays up"),
        "rolling": (0.7, 0, 1, "strength of the ball rolling"),
    }

    def begin(self, player, out):
        self.level, self.ends = player.lean, player.now + self.config["play_seconds"]
        self.at, self.speed, self.turned = -0.6, 0.0, 0.0  # from -1, the left hand, to 1, the right
        self.height, self.lands = 0.0, None
        self.armed, self.flicked, self.landed = True, None, None
        self.streak = self.best = 0
        self.last_turned = 0.0
        self.drop(player, 0.5)  # it arrives from above

    @property
    def side(self) -> float:
        return 0.5 + 0.48 * self.at

    # How the ground behaves; idea 45 changes these.
    drag, body = 0.45, 1.0

    @property
    def bounce(self) -> float:
        return self.config["bounce"]

    def landed_on(self, out, height: float):
        pass

    def drop(self, player, height: float):
        self.height = height
        self.lands = player.now + self.config["air_seconds"] * math.sqrt(height)
        self.warned = False

    def step(self, player, out):
        if player.now >= self.ends and self.lands is None:
            out.drone(80, 0, self.side)
            out.say(f"best juggle: {self.best} in a row")
            out.play(*chime())
            return True
        self.watch_for_flick(player)
        self.drift(player, out)
        if self.lands is None:
            self.roll(player, out)
        else:
            self.fly(player, out)
        return False

    def watch_for_flick(self, player):
        """One toss per flick, at its strongest moment rather than its start."""
        if player.nose_speed < 0.4 * self.config["toss_speed"]:
            if self.flicked is not None:
                self.flicked = (self.flicked[0], player.now, True)
            self.armed = True
        elif player.nose_speed > self.config["toss_speed"] and self.armed:
            self.armed = False
            self.flicked = (player.nose_speed, player.now, False)
        elif self.flicked is not None and not self.flicked[2] and player.nose_speed > self.flicked[0]:
            self.flicked = (player.nose_speed, player.now, False)

    def take_flick(self, player) -> float | None:
        """The height of a toss made just now, or None."""
        if self.flicked is None:
            return None
        strongest, when, over = self.flicked
        if player.now - when > EARLY:
            self.flicked = None
            return None
        if not over and player.now - when < 0.03:  # still speeding up
            return None
        self.flicked = None
        return min(1.0, 0.25 + 0.75 * (strongest / self.config["toss_speed"] - 1) / 3)

    def drift(self, player, out):
        pull = 3.0 * self.config["slope"] * math.sin(math.radians(player.lean - self.level))
        aloft = self.lands is not None
        self.speed += (pull * (0.5 if aloft else 1.0) - (0.2 if aloft else self.drag) * self.speed) * player.step
        self.speed = max(-4.0, min(4.0, self.speed))
        self.at += self.speed * player.step
        if not aloft:
            self.turned += TURNS * self.speed * player.step / 2
        if abs(self.at) > 1:
            hit = min(1.0, abs(self.speed) / 2)
            if hit > 0.06:
                out.play(*clunk(0.25 + 0.65 * hit, RIGHT if self.at > 0 else LEFT))
            self.at, self.speed = math.copysign(1, self.at), -0.45 * self.speed

    def roll(self, player, out):
        before = self.last_turned
        self.last_turned = self.turned
        fast = min(1.0, abs(self.speed) / 2)
        heavy = 0.5 + 0.5 * math.cos(2 * math.pi * self.turned)
        strength = self.body * self.config["rolling"] * min(1.0, 4 * fast) * (0.25 + 0.6 * fast) * (0.35 + 0.65 * heavy)
        out.drone(66 + 60 * fast, strength, self.side, heard=0.12)
        if math.floor(before) != math.floor(self.turned) and self.config["rolling"]:  # the valve comes round
            bump = tap(150, 0.012, self.config["rolling"] * (0.3 + 0.6 * fast), self.side)
            out.play(bump, 0.2 * bump)
        height = self.take_flick(player)
        if height is not None:
            in_time = self.landed is not None and player.now - self.landed <= LATE
            self.throw(player, out, height, in_time)

    def throw(self, player, out, height: float, in_time: bool):
        self.streak = self.streak + 1 if in_time else 1
        if self.streak > self.best:
            self.best = self.streak
        up = toss(height, self.side, self.streak)
        out.play(up, 0.35 * up)
        out.drone(80, 0, self.side)
        self.drop(player, height)

    def fly(self, player, out):
        out.drone(80, 0, self.side)
        remaining = self.lands - player.now
        if not self.warned and remaining <= WARNING_SECONDS:
            self.warned = True
            if self.height > 0.15:
                rush = coming_down(self.random, self.height, self.side)
                out.play(rush, 0.4 * rush)
        if remaining > 0:
            if player.now < self.ends and self.landed is not None and player.now - self.landed <= LATE:  # a late flick still catches it
                height = self.take_flick(player)
                if height is not None:
                    self.throw(player, out, height, True)
            return
        out.play(landing(self.height, self.side), 0.4 * landing(self.height, self.side, octave=3.0))
        self.landed_on(out, self.height)
        self.landed = player.now
        flick = self.take_flick(player) if player.now < self.ends else None
        if flick is not None:
            self.throw(player, out, flick, True)
            return
        after = self.bounce * self.height
        if after > LOWEST:
            self.drop(player, after)
        else:
            self.lands, self.last_turned = None, self.turned


IDEAS = [Juggle]
