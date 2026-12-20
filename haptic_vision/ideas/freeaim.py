"""Idea 51: free aim by feel. No lock, no help with the shot: only information.

Turn and tilt the controller (gyro) to aim. The feel follows the aim smoothly:
- nearing the target: a wisp of rushing air that narrows and rises as you close in,
  and that comes from your movement, so it flares as you sweep past and is quiet when you hold still;
- on the body: the air turns into fine grit, like sand;
- on the weak point (the top of the body, as a head would be): crisp ticks join it.
Off the body, the side you feel it on is the way to turn. The trigger always fires, hit or miss.
"""

import math

import numpy

from ..feel import SAMPLE_RATE as RATE
from ..textures import sides
from ..trigger_demo import gunshot
from .base import GUN, Idea, chime, click, clunk, failure, joined, rest, tap, unclick

GLIDE = 0.06  # seconds for a change in the feel to mostly happen, so edges never stutter


class Texture:
    """Air, grit and ticks as one continuous effect whose settings glide to new values."""

    def __init__(self, random):
        self.random = random
        names = ("air", "air_hz", "breadth", "grit", "ticks", "side")
        self.target = dict(zip(names, (0.0, 120.0, 100.0, 0.0, 0.0, 0.5)))
        self.now = dict(self.target)
        self.knots = list(random.normal(size=(2, 2)))  # slow random wander that shapes the air
        self.place = 0.0  # where between the knots
        self.phase = 0.0
        self.tick_phase = 0.0
        self.tail = numpy.zeros(0)  # grit and ticks that ring on into the next block

    def set(self, **values):
        self.target.update({name: float(value) for name, value in values.items()})

    def block(self, count: int):
        start = dict(self.now)
        mix = 1 - math.exp(-count / (GLIDE * RATE))
        for name, goal in self.target.items():
            self.now[name] += mix * (goal - self.now[name])
        ramp = {name: numpy.linspace(start[name], self.now[name], count) for name in self.now}
        signal = numpy.tanh(self.air(count, ramp) + self.taps(count, ramp))  # rounded off, never past full
        return signal[:, None] * sides(ramp["side"])

    def air(self, count, ramp):
        # Two random wanders, about `breadth` Hz fast, steer a tone at `air_hz`: rushing air.
        places = self.place + numpy.cumsum(2 * ramp["breadth"] / RATE)
        needed = int(places[-1]) + 2
        while len(self.knots) < needed:
            self.knots.append(self.random.normal(size=2))
        whole = places.astype(int)
        part = (places - whole)[:, None]
        knots = numpy.array(self.knots)
        wander = knots[whole] * (1 - part) + knots[whole + 1] * part
        dropped = int(places[-1])
        self.knots, self.place = self.knots[dropped:], places[-1] - dropped
        phase = self.phase + 2 * numpy.pi * numpy.cumsum(ramp["air_hz"]) / RATE
        self.phase = phase[-1] % (2 * numpy.pi)
        return 0.75 * ramp["air"] * (wander[:, 0] * numpy.sin(phase) + wander[:, 1] * numpy.cos(phase))

    def taps(self, count, ramp):
        out = numpy.zeros(count + int(0.05 * RATE))
        out[: len(self.tail)] += self.tail
        grit = ramp["grit"]
        for at in numpy.flatnonzero((self.random.random(count) < 450 / RATE) & (grit > 0.01)):
            hz, fade = math.exp(self.random.uniform(math.log(150), math.log(300))), self.random.uniform(0.002, 0.006)
            times = numpy.arange(int(fade * 5 * RATE)) / RATE
            size = min(2.0, self.random.exponential()) * self.random.choice((-1, 1))
            out[at : at + len(times)] += 0.5 * grit[at] * size * numpy.exp(-times / fade) * numpy.sin(2 * numpy.pi * hz * times)
        places = self.tick_phase + numpy.cumsum(numpy.full(count, 18 / RATE))
        for at in numpy.flatnonzero(numpy.diff(numpy.floor(places), prepend=math.floor(self.tick_phase)) > 0):
            if ramp["ticks"][at] > 0.01:
                times = numpy.arange(int(0.03 * RATE)) / RATE
                out[at : at + len(times)] += ramp["ticks"][at] * numpy.exp(-times / 0.005) * numpy.sin(2 * numpy.pi * 320 * times)
        self.tick_phase = places[-1] % 1
        self.tail = out[count:]
        return out[:count]


class FreeAim(Idea):
    number, name = 51, "wisp"
    summary = "Free aim by feel: a wisp of air when near, grit on the body, ticks on the weak point. Nothing aims for you."
    how = "Turn and tilt the controller to aim, and pull the trigger to shoot. It always fires, hit or miss."
    settings = {
        "targets": (5, 1, 50, "how many targets"),
        "body_degrees": (10.0, 3, 40, "how wide the body is; smaller is harder"),
        "point_degrees": (3.0, 1, 15, "how wide the weak point is"),
        "spread_degrees": (60.0, 25, 170, "how far to either side targets can be"),
        "reach_degrees": (35.0, 10, 90, "how far from the body the wisp can be felt"),
        "still": (0.5, 0, 1, "how strong grit and ticks are while you hold still; 0 is silent"),
    }

    def begin(self, player, out):
        self.shot = gunshot(self.random)
        self.texture = Texture(self.random)
        out.hum.extra = self.texture
        out.lock(GUN)
        self.left, self.ready = self.config["targets"], False
        self.place_target(player)

    def place_target(self, player):
        spread = self.config["spread_degrees"]
        options = self.random.uniform(-spread, spread, 100)
        far = [x for x in options if abs(x - player.heading) >= max(20, 2 * self.config["body_degrees"])]
        self.target = float(far[0]) if far else (-spread if player.heading > 0 else spread)
        self.target_nose = float(self.random.uniform(-12, 12))
        self.on_body = self.on_point = False
        self.began = player.now

    def step(self, player, out):
        body, point = self.config["body_degrees"] / 2, self.config["point_degrees"] / 2
        across, up = self.target - player.heading, self.target_nose - player.nose
        distance = math.hypot(across, up)
        to_point = math.hypot(across, up + 0.55 * body)  # the point sits near the top of the body
        # Slightly harder to leave than to enter, so the edge does not flicker.
        was_body, was_point = self.on_body, self.on_point
        self.on_body = distance <= body * (1.2 if self.on_body else 1.0)
        self.on_point = self.on_body and to_point <= point * (1.3 if self.on_point else 1.0)
        self.edges(out, was_body, was_point)
        self.off = (across, up)
        moving = min(1.0, math.hypot(player.turn_speed, player.nose_speed) / 120) ** 0.6
        near = 1 - min(1.0, max(0.0, distance - body) / self.config["reach_degrees"])
        still = self.config["still"]
        if self.on_body:
            feel = still + (1 - still) * moving
            self.texture.set(air=0, grit=0.8 * feel, ticks=0.7 * feel if self.on_point else 0, side=0.5)
        else:
            self.texture.set(
                air=near**1.3 * moving, air_hz=80 + 170 * near, breadth=12 + 110 * (1 - near), grit=0, ticks=0,
                side=0.5 + 0.5 * max(-1.0, min(1.0, across / 15)),
            )  # fmt: skip
        return self.trigger(player, out)

    def edges(self, out, was_body, was_point):
        """A clear moment on crossing in or out, as you would see the sights land on something."""
        if self.on_point and not was_point:
            out.play(joined(tap(330, 0.004, 0.8), rest(0.05), tap(330, 0.004, 0.8)), joined(tap(1900, 0.003, 0.5), rest(0.05), tap(1900, 0.003, 0.5)))
        elif self.on_body and not was_body:
            out.play(*click())
        elif was_body and not self.on_body:
            out.play(*unclick())

    def trigger(self, player, out):
        if player.pull < 0.15:
            self.ready = True
            return False
        if not (self.ready and player.pull > 0.55):
            return False
        self.ready = False
        if not self.on_body:
            felt, heard = failure(0.5)
            out.play(joined(self.shot, rest(0.1), felt), joined(0.6 * self.shot, rest(0.1), heard))
            out.say("miss")
            across, up = self.off
            print(f"  (miss: {abs(across):.1f} degrees {'left' if across > 0 else 'right'} of the middle, {abs(up):.1f} {'low' if up > 0 else 'high'})", flush=True)
            return False
        took = player.now - self.began
        felt, heard = chime() if self.on_point else clunk()
        out.play(joined(self.shot, felt), joined(0.6 * self.shot, heard))
        out.say(f"{'weak point' if self.on_point else 'body'}, {took:.1f} seconds")
        self.left -= 1
        if self.left:
            self.place_target(player)
            return False
        self.texture.set(air=0, grit=0, ticks=0)
        return True


IDEAS = [FreeAim]
