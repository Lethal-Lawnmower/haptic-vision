"""Idea 51: free aim by feel. No lock, no help with the shot: only information.

Turn and tilt the controller (gyro) to aim. The feel follows the aim smoothly:
- nearing the target: a wisp of rushing air that narrows and rises as you close in,
  and that comes from your movement, so it flares as you sweep past and is quiet when you hold still;
- on the body: the air turns into fine grit, like sand;
- on the weak point (the top of the body, as a head would be): crisp ticks join it.
Off the body, the side you feel it on is the way to turn. The trigger always fires, hit or miss.
"""

import math
from dataclasses import dataclass

import numpy

from .. import spatial
from ..feel import SAMPLE_RATE as RATE
from ..textures import sides
from ..trigger_demo import gunshot
from .base import GUN, MIDDLE, Idea, air, chime, click, clunk, failure, joined, rest, tap, unclick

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


class HeightTone:
    """A soft, reedy hum with a breath of air in it. A plain sine has nothing above its own pitch for 3D sound to
    shape, so up and down could not be heard; these overtones and the air give Steam Audio something to work on."""

    OVERTONES = numpy.arange(1, 13)
    WEIGHTS = 1 / OVERTONES**1.3 / numpy.sum(1 / OVERTONES**1.3)

    def __init__(self, random):
        self.random = random
        self.target = self.now = (220.0, 0.0)
        self.phase = 0.0

    def set(self, hz: float, strength: float, where: float = MIDDLE) -> None:
        self.target = (float(hz), float(strength))

    def block(self, count: int):
        mix = 1 - math.exp(-count / (GLIDE * RATE))
        start = self.now
        self.now = tuple(a + mix * (b - a) for a, b in zip(self.now, self.target))
        hz, strength = (numpy.linspace(a, b, count) for a, b in zip(start, self.now))
        phase = self.phase + 2 * numpy.pi * numpy.cumsum(hz) / RATE
        self.phase = phase[-1] % (2 * numpy.pi)
        tone = numpy.sin(numpy.outer(phase, self.OVERTONES)) @ self.WEIGHTS
        breath = 0.12 * self.random.normal(size=count)
        mono = strength * (tone + breath)
        return numpy.column_stack([mono, mono]) / math.sqrt(2)


@dataclass
class Enemy:
    number: int
    x: float  # degrees right of straight ahead
    y: float  # degrees up
    half: float  # half the body's width
    point: float  # half the weak point's width
    born: float
    vx: float = 0.0
    vy: float = 0.0
    turn_at: float = 0.0
    in_reach: bool = False
    clicked_at: float = -1.0

    @property
    def point_y(self) -> float:
        return self.y + 0.55 * self.half  # the weak point sits near the top of the body


class FreeAim(Idea):
    number, name = 51, "wisp"
    summary = "Free aim by feel: a wisp of air when near, grit on the body, ticks on the weak point. Nothing aims for you."
    how = "Turn and tilt the controller to aim, and pull the trigger to shoot. It always fires, hit or miss."
    settings = {
        "targets": (5, 1, 50, "how many targets in all"),
        "at_once": (1, 1, 4, "how many are there at the same time"),
        "body_degrees": (10.0, 3, 40, "how wide a body is; smaller is harder"),
        "point_degrees": (3.0, 1, 15, "how wide the weak point is"),
        "sizes": (0.0, 0, 0.7, "how much bodies differ in size: 0.5 is from half to one and a half times"),
        "spread_degrees": (30.0, 10, 90, "how far to either side of straight ahead they can be"),
        "target_speed": (0.0, 0, 60, "degrees a second they move; 0 stands still"),
        "reach_degrees": (35.0, 10, 90, "how far from a body the wisp can be felt"),
        "still": (0.5, 0, 1, "how strong grit and ticks are while you hold still; 0 is silent"),
        "near_still": (0.0, 0, 0.4, "a faint wisp kept within a few degrees of a body even when still; 0 is none"),
        "high_low": (0, 0, 1, "1: the wisp is higher in pitch when the target is above the sights, lower when below"),
        "height_hum": (0.0, 0, 1, "a soft hum in the headset near a target: higher when it is above the sights, lower below"),
        "spatial": (1, 0, 1, "1: the height hum is placed in 3D with Steam Audio, if a copy of it is found"),
        "seed": (0, 0, 1000000, "the same number gives the same targets, to compare runs; 0 is new each time"),
    }

    def begin(self, player, out):
        self.shot = gunshot(self.random)
        self.texture = Texture(self.random)
        out.hum.extra = self.texture
        out.lock(GUN)
        seed = int(self.config["seed"])
        self.places = numpy.random.default_rng(seed) if seed else self.random
        self.left, self.ready, self.count = self.config["targets"], False, 0
        self.enemies: list[Enemy] = []
        self.focus, self.on_body, self.on_point = None, False, False
        self.off = (0.0, 0.0)
        self.binaural = None
        if self.config["height_hum"] and self.config["spatial"]:
            if spatial.available():
                self.height_tone = HeightTone(self.random)
                self.binaural = spatial.Binaural(self.height_tone, 240)
                out.hum_heard.extra = self.binaural
                print("  (height hum placed in 3D with Steam Audio)", flush=True)
            else:
                print("  (Steam Audio not found, so the height hum only leans left or right)", flush=True)
        self.fill(player)

    # Kept for tests and simple use: the first target's place.
    @property
    def target(self) -> float:
        return self.enemies[0].x

    @property
    def target_nose(self) -> float:
        return self.enemies[0].y

    def fill(self, player):
        while len(self.enemies) < min(self.config["at_once"], self.left):
            self.enemies.append(self.spawn(player))

    def spawn(self, player) -> Enemy:
        spread, size = self.config["spread_degrees"], self.config["sizes"]
        options = self.places.uniform(-spread, spread, 100)
        far = [x for x in options if abs(x - player.heading) >= max(15, self.config["body_degrees"])]
        x = float(far[0]) if far else (-spread if player.heading > 0 else spread)
        scale = float(self.places.uniform(1 - size, 1 + size))
        self.count += 1
        enemy = Enemy(
            self.count, x, float(self.places.uniform(-8, 8)), scale * self.config["body_degrees"] / 2,
            scale * self.config["point_degrees"] / 2, player.now, turn_at=player.now,
        )  # fmt: skip
        return enemy

    def move(self, player):
        speed, spread = self.config["target_speed"], self.config["spread_degrees"]
        for enemy in self.enemies:
            if speed and player.now >= enemy.turn_at:  # a sudden change of direction now and then
                angle = self.places.uniform(0, 2 * math.pi)
                pace = speed * self.places.uniform(0.5, 1.5)
                enemy.vx, enemy.vy = pace * math.cos(angle), 0.4 * pace * math.sin(angle)
                enemy.turn_at = player.now + self.places.uniform(0.4, 1.8)
            enemy.x += enemy.vx * player.step
            enemy.y += enemy.vy * player.step
            if abs(enemy.x) > spread:  # stays in front of you
                enemy.x, enemy.vx = math.copysign(spread, enemy.x), -enemy.vx
            if abs(enemy.y) > 10:
                enemy.y, enemy.vy = math.copysign(10, enemy.y), -enemy.vy

    def step(self, player, out):
        self.move(player)
        def gap(enemy):
            return math.hypot(enemy.x - player.heading, enemy.y - player.nose) - enemy.half
        nearest = min(self.enemies, key=gap)
        if self.focus is not None and self.focus in self.enemies and self.on_body and gap(self.focus) <= 0.2 * self.focus.half:
            nearest = self.focus  # stay on the one you are on until you are clearly off it
        switched = self.focus is not None and nearest is not self.focus and self.focus in self.enemies
        self.focus = nearest
        enemy = nearest
        across, up = enemy.x - player.heading, enemy.y - player.nose
        distance = math.hypot(across, up)
        to_point = math.hypot(across, enemy.point_y - player.nose)
        was_body, was_point = self.on_body and not switched, self.on_point and not switched
        # Slightly harder to leave than to enter, so the edge does not flicker.
        self.on_body = distance <= enemy.half * (1.2 if was_body else 1.0)
        self.on_point = self.on_body and to_point <= enemy.point * (1.3 if was_point else 1.0)
        self.edges(player, out, enemy, was_body, was_point, switched and self.on_body)
        self.reach(player, out)
        self.off = (across, up)
        relative = math.hypot(player.turn_speed - enemy.vx, player.nose_speed - enemy.vy)
        moving = min(1.0, relative / 120) ** 0.6
        near = 1 - min(1.0, max(0.0, distance - enemy.half) / self.config["reach_degrees"])
        still = self.config["still"]
        if self.on_body:
            feel = still + (1 - still) * moving
            self.texture.set(air=0, grit=0.8 * feel, ticks=0.7 * feel if self.on_point else 0, side=0.5)
        else:
            air = near**1.3 * moving
            close = 1 - min(1.0, max(0.0, distance - enemy.half) / 4)
            air = max(air, self.config["near_still"] * close)
            hz = 80 + 170 * near
            if self.config["high_low"]:
                hz *= 2 ** (0.5 * max(-1.0, min(1.0, up / 8)))
            self.texture.set(
                air=air, air_hz=hz, breadth=12 + 110 * (1 - near), grit=0, ticks=0,
                side=0.5 + 0.5 * max(-1.0, min(1.0, across / 15)),
            )  # fmt: skip
        self.height_hum(out, distance - enemy.half, up, across)
        return self.trigger(player, out)

    def height_hum(self, out, gap, up, across):
        """Heard, not felt: a quiet, plain tone whose pitch says how high the target is, up to a fifth either way."""
        level = self.config["height_hum"]
        if not level or self.on_body:
            out.hum_heard.set(220, 0)
            if self.binaural:
                self.height_tone.set(220, 0)
            return
        near = 1 - min(1.0, max(0.0, gap) / self.config["reach_degrees"])
        hz = 220 * 2 ** (7 / 12 * max(-1.0, min(1.0, up / 8)))
        side = 0.5 + 0.3 * max(-1.0, min(1.0, across / 15))  # leans a little, never hard to one ear
        if self.binaural:  # at the target's real place around your head
            self.height_tone.set(hz, 0.5 * level * near**2, MIDDLE)
            self.binaural.place(across, up)
            return
        out.hum_heard.set(hz / 3, 0.35 * level * near**2, side)  # the heard hum plays three times the pitch it is given

    def edges(self, player, out, enemy, was_body, was_point, switched):
        """A clear moment on crossing in or out, as you would see the sights land on something."""
        if player.now - enemy.clicked_at < 0.15:
            return  # a twitching target must not spray clicks
        if switched:
            out.play(joined(tap(140, 0.02, 0.9), rest(0.03), tap(110, 0.02, 0.8)), None)  # onto a different one
        elif self.on_point and not was_point:
            out.play(joined(tap(330, 0.004, 0.8), rest(0.05), tap(330, 0.004, 0.8)), joined(tap(1900, 0.003, 0.5), rest(0.05), tap(1900, 0.003, 0.5)))
        elif self.on_body and not was_body:
            out.play(*click())
        elif was_body and not self.on_body:
            out.play(*unclick())
        else:
            return
        enemy.clicked_at = player.now

    def reach(self, player, out):
        """A short brush on its side when another one comes close to the sights."""
        for enemy in self.enemies:
            across = enemy.x - player.heading
            close = math.hypot(across, enemy.y - player.nose) - enemy.half < 0.6 * self.config["reach_degrees"]
            if close and not enemy.in_reach and enemy is not self.focus and len(self.enemies) > 1:
                where = 0.5 + 0.5 * max(-1.0, min(1.0, across / 15))
                out.play(air(self.random, 0.25, 140, 40, where, 0.45))
            enemy.in_reach = close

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
            print(f"  (miss: {abs(across):.1f} degrees {'left' if across > 0 else 'right'} of the nearest, {abs(up):.1f} {'low' if up > 0 else 'high'}, felt at side {self.texture.now['side']:.2f}, heading {player.heading:.1f})", flush=True)
            return False
        enemy = self.focus
        took = player.now - enemy.born
        felt, heard = chime() if self.on_point else clunk()
        out.play(joined(self.shot, felt), joined(0.6 * self.shot, heard))
        out.say(f"{'weak point' if self.on_point else 'body'}, {took:.1f} seconds")
        print(f"  (target {enemy.number}: {2 * enemy.half:.1f} degrees wide)", flush=True)
        self.enemies.remove(enemy)
        self.left -= 1
        self.focus, self.on_body, self.on_point = None, False, False
        if self.left:
            self.fill(player)
            return False
        self.texture.set(air=0, grit=0, ticks=0)
        print(f"  (finished facing {player.heading:.1f} degrees right, {player.nose:.1f} up of where it started)", flush=True)
        return True


IDEAS = [FreeAim]
