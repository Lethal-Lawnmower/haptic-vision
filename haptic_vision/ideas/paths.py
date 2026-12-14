"""Ideas 10 to 17: feeling your way around a place."""

import math

import numpy

from .. import triggers
from ..textures import GRAVEL, SAND, footstep, metal_step, wood_step
from .base import LEFT, MIDDLE, OFF, RIGHT, Idea, air, chime, clunk, joined, place, rest, tap, turn_to

WALK = {"walking_speed": (1.4, 0.3, 5, "metres a second with the stick fully forward"), "step_metres": (0.75, 0.3, 2, "length of one step")}
SURFACES = {
    "sand": lambda random: footstep(random, SAND),
    "gravel": lambda random: footstep(random, GRAVEL),
    "wood": wood_step,
    "metal": metal_step,
}


class Walk(Idea):
    """Shared rules for walking: the left stick moves, turning the controller turns you."""

    settings = WALK
    how = "Push the left stick forward to walk and turn the controller to turn."
    start = (0.0, 0.0)

    def begin(self, player, out):
        self.x, self.y = self.start
        self.zero, self.walked, self.foot = player.heading, 0.0, 0

    def allowed(self, x, y) -> bool:
        return True

    def walk(self, player, out) -> bool:
        """Moves; returns True when a new step lands."""
        across, forward = player.stick
        if math.hypot(across, forward) < 0.15:
            return False
        facing = math.radians(player.heading - self.zero)
        distance = self.config["walking_speed"] * player.step
        x = self.x + distance * (forward * math.sin(facing) + across * math.cos(facing))
        y = self.y + distance * (forward * math.cos(facing) - across * math.sin(facing))
        if not self.allowed(x, y):
            return False
        self.walked += math.hypot(x - self.x, y - self.y)
        self.x, self.y = x, y
        if self.walked < self.config["step_metres"]:
            return False
        self.walked, self.foot = 0.0, 1 - self.foot
        return True

    def footfall(self, out, surface="wood", strength=0.5, where=None):
        mono = SURFACES[surface](self.random)
        side = (LEFT if self.foot == 0 else RIGHT) if where is None else where
        out.play(place(mono, side, strength), place(mono, 0.5 + 0.3 * (side - 0.5), 0.35 * strength))


class Cane(Idea):
    number, name = 10, "cane"
    summary = "Sweep the controller like a cane. The trigger stops at walls, sooner for nearer ones."
    how = "Turn to sweep; squeeze the trigger to feel how far away the wall is. Find the opening."
    settings = {"opening_degrees": (25.0, 10, 90, "how wide the opening is"), "tap_degrees": (7.0, 2, 30, "sweep between taps")}
    TAPS = {"wood": (130, 0.025), "metal": (310, 0.07), "brick": (190, 0.008)}

    def begin(self, player, out):
        middle = float(self.random.uniform(30, 80) * self.random.choice((-1, 1)))
        half = self.config["opening_degrees"] / 2
        self.opening = (middle - half, middle + half)
        self.zero, self.last, self.before, self.inside_since = player.heading, player.heading, None, None

    def wall(self, bearing):
        """(surface, zone where the trigger stops; nearer walls stop it sooner) or None at the opening."""
        if self.opening[0] <= bearing <= self.opening[1]:
            return None
        section = int((bearing + 360) // 40)
        return list(self.TAPS)[section % 3], 2 + section % 5

    def step(self, player, out):
        bearing = turn_to(player.heading, self.zero)
        wall = self.wall(bearing)
        if wall != self.before:
            if wall is None:
                out.lock(OFF)
                out.play(air(self.random, 0.6, 200, 50), air(self.random, 0.6, 700, 200, strength=0.4))
                self.inside_since = player.now
            else:
                out.lock(triggers.resistance([0] * wall[1] + [8] * (10 - wall[1])))
            self.before = wall
        if wall and abs(player.heading - self.last) >= self.config["tap_degrees"]:
            hz, fade = self.TAPS[wall[0]]
            side = RIGHT if player.heading > self.last else LEFT
            self.last = player.heading
            out.play(tap(hz, fade, 0.9 - 0.08 * wall[1], side), tap(hz * 4, fade, 0.3, side))
        if wall is None and player.pull > 0.8 and player.now - self.inside_since > 0.2:
            out.play(*chime())
            return True
        return False


class Rail(Walk):
    number, name = 11, "rail"
    summary = "Nothing while you are on the path; gravel in the hand on the side you drift off."
    settings = {**WALK, "path_width": (1.2, 0.4, 5, "metres"), "path_length": (25.0, 5, 200, "metres")}

    def centre(self, y):
        return 1.6 * math.sin(y / 4.0)

    def step(self, player, out):
        if self.walk(player, out):
            off = self.x - self.centre(self.y)
            if abs(off) > self.config["path_width"] / 2:
                self.footfall(out, "gravel", min(1.0, 0.5 + 0.4 * abs(off)), RIGHT if off > 0 else LEFT)
        if self.y >= self.config["path_length"]:
            out.play(*chime())
            return True
        return False


class Doorway(Walk):
    number, name = 12, "doorway"
    summary = "A wall you feel on one side that falls away at an opening, with a breath of air."
    how = "Walk forward beside the wall. When it falls away and you feel air, turn into the opening."
    settings = {**WALK, "opening_metres": (1.6, 0.8, 6, "width of the opening"), "wall_strength": (0.45, 0.1, 1, "how strongly the wall is felt")}

    def begin(self, player, out):
        super().begin(player, out)
        self.side = int(self.random.choice((-1, 1)))
        self.door = float(self.random.uniform(5, 12))
        self.next_touch, self.next_air = 0.0, 0.0

    def at_opening(self, y):
        return self.door <= y <= self.door + self.config["opening_metres"]

    def allowed(self, x, y):
        return -0.8 <= x * self.side and (x * self.side < 0.8 or self.at_opening(y))

    def step(self, player, out):
        if self.walk(player, out):
            self.footfall(out, strength=0.3)
        hand = RIGHT if self.side > 0 else LEFT
        if self.at_opening(self.y):
            if player.now >= self.next_air:
                self.next_air = player.now + 0.9
                out.play(air(self.random, 0.8, 190, 45, hand, 0.5), air(self.random, 0.8, 650, 200, hand, 0.35))
        elif player.now >= self.next_touch:
            self.next_touch = player.now + 0.11
            out.play(tap(125, 0.02, self.config["wall_strength"], hand))
        if self.x * self.side > 1.6:
            out.play(*chime())
            return True
        return False


class Compass(Idea):
    number, name = 13, "compass"
    summary = "A light tick each time you face north, and a strong one when you face the goal."
    how = "Turn around to feel north and the goal. Face the goal and pull the trigger."
    settings = {"goal_width": (14.0, 4, 60, "degrees either side that count as facing the goal, in total")}

    def begin(self, player, out):
        self.north = player.heading + float(self.random.uniform(-180, 180))
        self.goal = player.heading + float(self.random.choice((-1, 1)) * self.random.uniform(40, 150))
        self.last = player.heading

    def crossed(self, mark, player):
        before, after = turn_to(mark, self.last), turn_to(mark, player.heading)
        return before * after <= 0 and before != after and abs(before - after) < 90

    def step(self, player, out):
        if self.crossed(self.north, player):
            out.play(tap(300, 0.006, 0.5), tap(1500, 0.004, 0.3))
        if self.crossed(self.goal, player):
            out.play(*clunk())
        self.last = player.heading
        if player.pull > 0.6 and abs(turn_to(self.goal, player.heading)) <= self.config["goal_width"] / 2:
            out.play(*chime())
            return True
        return False


class Sonar(Idea):
    number, name = 14, "sonar"
    summary = "Send out a swoosh; echoes come back sooner from nearer things, on their own side."
    how = "Press cross to listen. Face the nearest thing and pull the trigger."
    settings = {"things": (3, 1, 8, "how many things are around you"), "seconds_per_metre": (0.12, 0.03, 0.5, "how slowly echoes return")}

    def begin(self, player, out):
        self.things = [(player.heading + float(self.random.uniform(-100, 100)), float(d)) for d in self.random.uniform(2, 10, self.config["things"])]
        self.things.sort(key=lambda thing: thing[1])
        self.waiting = []

    def step(self, player, out):
        if "cross" in player.pressed:
            out.play(air(self.random, 0.3, 240, 50, strength=0.7), air(self.random, 0.3, 900, 250, strength=0.4))
            self.waiting = [(player.now + 0.3 + distance * self.config["seconds_per_metre"], bearing, distance) for bearing, distance in self.things]
        while self.waiting and player.now >= self.waiting[0][0]:
            _, bearing, distance = self.waiting.pop(0)
            side = float(numpy.clip(0.5 + turn_to(bearing, player.heading) / 80, 0, 1))
            strength = max(0.25, 1 - distance / 12)
            out.play(tap(150, 0.03, strength, side), tap(800, 0.03, 0.4 * strength, side))
        if player.pull > 0.6 and abs(turn_to(self.things[0][0], player.heading)) < 10:
            out.say(f"nearest was {self.things[0][1]:.1f} metres away")
            out.play(*chime())
            return True
        return False


class Breadcrumbs(Walk):
    number, name = 15, "breadcrumbs"
    summary = "Ground you have already walked gives a faint second footprint under each step."
    how = Walk.how + " Walk a loop back to where you began, then pull the trigger."
    settings = {**WALK, "cell_metres": (1.0, 0.5, 4, "how close counts as the same place")}

    def begin(self, player, out):
        super().begin(player, out)
        self.been, self.cell, self.furthest = {(0, 0)}, (0, 0), 0.0

    def step(self, player, out):
        size = self.config["cell_metres"]
        if self.walk(player, out):
            self.furthest = max(self.furthest, math.hypot(self.x, self.y))
            cell = (round(self.x / size), round(self.y / size))
            self.footfall(out, "sand", 0.6)
            if cell in self.been and cell != self.cell:
                out.play(joined(rest(0.16), tap(230, 0.01, 0.45), rest(0.06), tap(230, 0.01, 0.35)), joined(rest(0.16), tap(900, 0.008, 0.25)))
            self.been.add(cell)
            self.cell = cell
        if player.pull > 0.6 and self.furthest > 3 and math.hypot(self.x, self.y) < 1.5 * size:
            out.play(*chime())
            return True
        return False


class CliffEdge(Walk):
    number, name = 16, "cliff"
    summary = "Near a drop, the ground goes silent in that hand and the trigger goes loose."
    how = Walk.how + " A drop runs along one side. Walk twenty metres without falling."
    settings = {**WALK, "warning_metres": (1.2, 0.3, 4, "how far from the edge the warning begins")}

    def begin(self, player, out):
        super().begin(player, out)
        self.side, self.loose = int(self.random.choice((-1, 1))), None

    def edge(self, y):
        """Distance from the middle of the path to the drop, which wanders in and out."""
        return 1.9 + 0.8 * math.sin(y / 3.0)

    def step(self, player, out):
        stepped = self.walk(player, out)
        room = self.edge(self.y) - self.x * self.side
        loose = room < self.config["warning_metres"]
        if loose != self.loose:
            self.loose = loose
            out.lock(OFF if loose else triggers.resistance([3] * 10))
        if room <= 0:
            times = numpy.arange(48000) / 48000
            fall = numpy.sin(2 * numpy.pi * numpy.cumsum(260 - 190 * times) / 48000) * (1 - times)
            out.play(joined(place(fall, MIDDLE, 0.8), tap(70, 0.08, 1.0)), joined(place(fall, MIDDLE, 0.3), tap(200, 0.05, 0.6)))
            out.say(f"fell after {self.y:.0f} metres")
            return True
        if stepped:
            if loose:
                self.footfall(out, "gravel", 0.9, LEFT if self.side > 0 else RIGHT)  # only the safe side has ground
            else:
                self.footfall(out, "gravel", 0.6)
        if self.y > 20:
            out.play(*chime())
            return True
        return False


class Slopes(Walk):
    number, name = 17, "slopes"
    summary = "Steps land harder in the hand on the low side, and the triggers stiffen uphill."
    how = Walk.how + " Walk to the top of the hill and pull the trigger."
    settings = {**WALK, "hill_metres": (8.0, 2, 30, "distance to the top")}

    def begin(self, player, out):
        super().begin(player, out)
        bearing = float(self.random.uniform(-1.2, 1.2))
        reach = self.config["hill_metres"]
        self.top, self.stiff = (reach * math.sin(bearing), reach * math.cos(bearing)), None

    def step(self, player, out):
        stepped = self.walk(player, out)
        dx, dy = self.top[0] - self.x, self.top[1] - self.y
        away = math.hypot(dx, dy)
        uphill = turn_to(math.degrees(math.atan2(dx, dy)), player.heading - self.zero)
        steep = min(1.0, away / 2.0)  # flattens out at the top
        stiff = round(6 * steep * max(0.0, math.cos(math.radians(uphill))))
        if stiff != self.stiff:
            self.stiff = stiff
            out.lock(triggers.resistance([stiff] * 10) if stiff else OFF)
        if stepped:
            # The hill rises toward `uphill`, so the opposite hand is on the low side.
            tilt = math.sin(math.radians(uphill)) * steep
            low = 0.5 - 0.45 * tilt
            self.footfall(out, "sand", 0.5 + 0.4 * abs(tilt), low)
        if player.pull > 0.6 and away < 1.2:
            out.play(*chime())
            return True
        return False


IDEAS = [Cane, Rail, Doorway, Compass, Sonar, Breadcrumbs, CliffEdge, Slopes]
