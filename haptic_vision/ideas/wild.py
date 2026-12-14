"""Ideas 31 to 40: shapes, games, music, colours, moods and films."""

import math
import subprocess

import numpy

from .. import feel, music, triggers
from ..controller import ControllerError
from ..instruments import piano_note
from ..textures import GRAVEL, footstep, grains, rushing_air, sides, smooth_step, struck
from .base import LEFT, MIDDLE, OFF, RIGHT, Idea, Scene, air, chime, click, clunk, failure, heartbeat, joined, place, rest, tap

RATE = 48000


class Sculpture(Idea):
    number, name = 31, "sculpture"
    summary = "An invisible shape in front of you: its edges click and its inside hums."
    how = "Turn and tilt to trace it. Press the button with the same shape: triangle, circle or square."
    settings = {"rounds": (3, 1, 20, "how many shapes"), "size_degrees": (18.0, 8, 45, "from the middle to the edge")}

    def begin(self, player, out):
        self.left = self.config["rounds"]
        self.zero = (player.heading, player.nose)
        self.carve()

    def carve(self):
        self.shape, self.was_inside = str(self.random.choice(("triangle", "circle", "square"))), None

    def inside(self, x, y):
        size = self.config["size_degrees"]
        if self.shape == "circle":
            return math.hypot(x, y) <= size
        if self.shape == "square":
            return max(abs(x), abs(y)) <= size * 0.9
        return -0.8 * size <= y <= size and abs(x) <= (size - y) * 0.62  # point at the top

    def step(self, player, out):
        x, y = player.heading - self.zero[0], player.nose - self.zero[1]
        inside = self.inside(x, y)
        if self.was_inside is not None and inside != self.was_inside:
            side = min(1.0, max(0.0, 0.5 + x / (2 * self.config["size_degrees"])))
            out.play(tap(320, 0.005, 1.0, side), tap(1600, 0.004, 0.5, side))
        self.was_inside = inside
        out.drone(115 + 2 * y, 0.28 if inside else 0.0, 0.5, heard=0.3)
        for guess in ("triangle", "circle", "square"):
            if guess in player.pressed:
                out.say(f"it was a {self.shape}, you said {guess}")
                out.play(*(chime() if guess == self.shape else failure()))
                self.left -= 1
                if not self.left:
                    out.drone(115, 0)
                    return True
                self.carve()
        return False


class Fishing(Idea):
    number, name = 32, "fishing"
    summary = "Cast with a flick, feel the nibble, hook it, then fight a fish that pulls from side to side."
    how = "Flick the front up to cast. At a strong tug, pull the right trigger. Hold it to reel, and turn against the pull."
    settings = {"cast_speed": (120.0, 40, 400, "degrees a second that counts as a cast"), "fish_strength": (0.5, 0.1, 1, "how hard it fights")}

    def begin(self, player, out):
        self.phase, self.strain, self.line = "ready", 0.0, 1.0
        self.stiff = None

    def step(self, player, out):
        getattr(self, self.phase)(player, out)
        return self.phase == "done"

    def ready(self, player, out):
        if player.nose_speed > self.config["cast_speed"]:
            splash = joined(rest(0.9), place(footstep(self.random, GRAVEL), MIDDLE, 0.6))
            out.play(air(self.random, 0.8, 260, 40, strength=0.9), air(self.random, 0.8, 800, 250, strength=0.5))
            out.play(splash, 0.4 * splash)
            self.phase, self.bite_at = "waiting", player.now + float(self.random.uniform(4, 8))
            self.next_nibble = player.now + 2.2

    def waiting(self, player, out):
        if player.now >= self.bite_at:
            out.play(joined(tap(75, 0.06, 1.0), tap(75, 0.06, 1.0)), tap(220, 0.06, 0.6))
            self.phase, self.hook_by = "biting", player.now + 1.0
        elif player.now >= self.next_nibble:
            self.next_nibble = player.now + float(self.random.uniform(0.7, 1.6))
            out.play(tap(260, 0.006, 0.4, float(self.random.random())), None)

    def biting(self, player, out):
        if player.right > 0.4:
            self.phase, self.pull_side, self.change_at = "fighting", 1, player.now + 1.5
            self.centre, self.next_tick = player.heading, 0.0
            out.play(*click())
            out.say("hooked")
        elif player.now > self.hook_by:
            out.play(*failure())
            out.say("it got away; cast again")
            self.phase = "ready"

    def fighting(self, player, out):
        if player.now >= self.change_at:
            self.pull_side *= -1
            self.change_at = player.now + float(self.random.uniform(1.5, 3.0))
        against = -self.pull_side * (player.heading - self.centre) / 25  # 1 when leaning fully against it
        against = max(-1.0, min(1.0, against))
        reeling = player.right > 0.4
        self.line -= (0.07 + 0.09 * max(0.0, against)) * reeling * player.step
        self.line += 0.04 * self.config["fish_strength"] * (not reeling) * player.step
        self.strain += (0.6 * self.config["fish_strength"] * (1 - against) * reeling - 0.22) * player.step
        self.strain = max(0.0, self.strain)
        stiff = min(8, 1 + int(8 * self.strain))
        if stiff != self.stiff:
            self.stiff = stiff
            out.lock(triggers.resistance([stiff] * 10))
        out.drone(80 + 120 * self.strain, 0.35 + 0.5 * min(1.0, self.strain), 0.95 if self.pull_side > 0 else 0.05, wobble=5)
        if reeling and player.now >= self.next_tick:
            self.next_tick = player.now + 0.12
            out.play(tap(310, 0.003, 0.35), tap(1800, 0.002, 0.25))
        if self.strain >= 1:
            out.play(joined(tap(330, 0.004, 1.0), rest(0.1), failure()[0]), failure()[1])
            out.say("the line snapped")
            self.finish(out)
        elif self.line <= 0:
            out.play(*chime())
            out.say("landed it")
            self.finish(out)

    def finish(self, out):
        out.drone(80, 0)
        out.lock(OFF)
        self.phase = "done"


class Lockpicking(Idea):
    number, name = 33, "lockpick"
    summary = "Turn slowly until a pin binds, then press it home with the trigger. A wrong press drops a pin."
    how = "Turn slowly. Where the ticks turn heavy and the trigger hardens, pull. Then find the next pin."
    settings = {"pins": (4, 1, 10, "pins in the lock"), "pin_degrees": (6.0, 2, 20, "how wide each pin is")}

    def begin(self, player, out):
        self.zero, self.last, self.pressed = player.heading, player.heading, True
        self.pins = [0.0]
        while len(self.pins) <= self.config["pins"]:  # each a clear turn away from the one before
            angle = float(self.random.uniform(-45, 45))
            if abs(angle - self.pins[-1]) > 1.5 * self.config["pin_degrees"]:
                self.pins.append(angle)
        del self.pins[0]
        self.done, self.binding = 0, None

    def step(self, player, out):
        bearing = player.heading - self.zero
        binding = abs(bearing - self.pins[self.done]) <= self.config["pin_degrees"] / 2
        if binding != self.binding:
            self.binding = binding
            out.lock(triggers.breaking_point(3, 6, 4 + min(4, self.done)) if binding else triggers.resistance([1] * 10))
            if binding:
                out.play(tap(105, 0.03, 0.9), tap(420, 0.02, 0.4))
        if abs(player.heading - self.last) >= 2.5:
            self.last = player.heading
            out.play(tap(130 if binding else 330, 0.008 if binding else 0.002, 0.7 if binding else 0.25), tap(1500, 0.002, 0.15))
        if player.pull < 0.2:
            self.pressed = False
        elif player.pull > 0.72 and not self.pressed:
            self.pressed = True
            if binding:
                self.done += 1
                self.binding = None
                out.play(*click())
                out.say(f"pin {self.done} set")
                if self.done == len(self.pins):
                    out.play(*(joined(rest(0.2), part, after) for part, after in zip(clunk(), chime())))
                    return True
            else:
                self.done = max(0, self.done - 1)
                self.binding = None
                out.play(*failure(0.7))
        return False


class Water(Idea):
    number, name = 34, "water"
    summary = "Water that sloshes between your hands as you tilt, and laps against the sides."
    how = "Tilt left and right and feel it follow. Circle leaves."
    settings = {"swing_hz": (0.8, 0.3, 2, "how quickly it swings back"), "damping": (0.12, 0.02, 0.8, "how soon it settles")}

    def begin(self, player, out):
        self.at, self.speed, self.level, self.lapped = 0.0, 0.0, player.lean, 0.0

    def step(self, player, out):
        pace = 2 * math.pi * self.config["swing_hz"]
        low_side = math.sin(math.radians(player.lean - self.level)) * 2.2
        self.speed += (pace**2 * (low_side - self.at) - 2 * self.config["damping"] * pace * self.speed) * player.step
        self.at += self.speed * player.step
        if abs(self.at) >= 1:
            side = RIGHT if self.at > 0 else LEFT
            hit = min(1.0, abs(self.speed) / 5)
            if hit > 0.08 and player.now - self.lapped > 0.25:
                self.lapped = player.now
                lap = place(footstep(self.random, GRAVEL), side, 0.3 + 0.7 * hit)
                out.play(lap, joined(air(self.random, 0.35, 900, 400, side, 0.5 * hit)))
            self.at, self.speed = math.copysign(1, self.at), -0.35 * self.speed
        out.drone(75 + 18 * abs(self.speed), min(0.75, 0.06 + 0.14 * abs(self.speed)), 0.5 + 0.48 * self.at, wobble=6, heard=0.2)
        if "circle" in player.pressed:
            out.drone(75, 0)
            return True
        return False


class MarbleMaze(Idea):
    number, name = 35, "marble"
    summary = "A ball rolls as you tilt. Walls knock on the side they are; ahead is high, behind is low."
    how = "Tilt to roll the ball to the far right corner, where a beat waits. Lower the front to roll away from you."
    settings = {"size": (4, 2, 8, "rows and columns"), "slope": (1.0, 0.3, 3, "how strongly tilting pulls the ball")}
    BALL = 0.18  # radius, in cells

    def begin(self, player, out):
        self.size = self.config["size"]
        self.open = self.dig()
        self.x, self.y, self.vx, self.vy = 0.5, 0.5, 0.0, 0.0
        self.level = (player.lean, player.nose)
        self.next_beat = 0.0

    def dig(self):
        """Openings between cells; every cell can be reached by exactly one way."""
        openings, seen, path = set(), {(0, 0)}, [(0, 0)]
        while path:
            x, y = path[-1]
            near = [(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))]
            fresh = [cell for cell in near if cell not in seen and all(0 <= part < self.size for part in cell)]
            if not fresh:
                path.pop()
                continue
            cell = fresh[int(self.random.integers(len(fresh)))]
            openings.add(frozenset(((x, y), cell)))
            seen.add(cell)
            path.append(cell)
        return openings

    def roll(self, axis, move):
        """Move along one axis; returns True if a wall stopped it."""
        place_now = [self.x, self.y]
        cell = [math.floor(self.x), math.floor(self.y)]
        other = 1 - axis
        place_now[axis] += move
        way = 1 if move > 0 else -1
        edge = cell[axis] + (1 if way > 0 else 0)
        hit = False
        if (edge - place_now[axis]) * way < self.BALL:
            beyond = list(cell)
            beyond[axis] += way
            across = place_now[other] - cell[other]
            fits = self.BALL <= across <= 1 - self.BALL  # otherwise it catches the corner post
            if frozenset((tuple(cell), tuple(beyond))) not in self.open or not fits:
                if (edge - (self.x, self.y)[axis]) * way >= self.BALL - 1e-9:
                    place_now[axis], hit = edge - way * self.BALL, True
        self.x, self.y = place_now
        return hit

    def step(self, player, out):
        pull = 7.0 * self.config["slope"]
        self.vx += (pull * math.sin(math.radians(player.lean - self.level[0])) - 1.1 * self.vx) * player.step
        self.vy += (pull * math.sin(math.radians(self.level[1] - player.nose)) - 1.1 * self.vy) * player.step
        self.vx, self.vy = (max(-3.0, min(3.0, speed)) for speed in (self.vx, self.vy))
        if self.roll(0, self.vx * player.step):
            if abs(self.vx) > 0.25:
                out.play(tap(140, 0.02, min(1.0, 0.3 + abs(self.vx) / 2.5), RIGHT if self.vx > 0 else LEFT), tap(800, 0.008, 0.4, RIGHT if self.vx > 0 else LEFT))
            self.vx *= -0.3
        if self.roll(1, self.vy * player.step):
            if abs(self.vy) > 0.25:
                ahead = self.vy > 0
                out.play(tap(290 if ahead else 80, 0.008 if ahead else 0.04, min(1.0, 0.3 + abs(self.vy) / 2.5)), tap(1300 if ahead else 400, 0.008, 0.4))
            self.vy *= -0.3
        speed = math.hypot(self.vx, self.vy)
        out.drone(60 + 45 * speed, min(0.6, 0.25 * speed), (self.x % 1) * 0.5 + 0.25, wobble=3 + 9 * speed, heard=0.2)
        goal = self.size - 0.5
        away = math.hypot(self.x - goal, self.y - goal)
        if away < 0.45:
            out.drone(60, 0)
            out.play(*chime())
            return True
        if away < 2 and player.now >= self.next_beat:
            self.next_beat = player.now + 0.8
            beat = heartbeat(85, 0.7 * (1 - away / 2.6))
            out.play(beat, 0.3 * beat)
        return False


class Conducting(Idea):
    number, name = 36, "conduct"
    summary = "Beat time with the controller; the song follows your hand, faster or slower."
    how = "Beat up and down in time. The music starts with your second beat and rests when you stop."
    settings = {"beats_a_minute": (100.0, 40, 220, "the beat that plays the song at its normal speed")}

    def begin(self, player, out):
        notes = self.options.get("notes")
        if not notes:
            notes = music.parse_song((self.options["songs"] / "ode.txt").read_text())
        backing, melody = feel.hands(notes)
        self.shift = feel.octave_shift(notes) + self.options.get("transpose", 0)
        top = {id(note) for note in melody}
        both = not backing
        self.notes = [(note, MIDDLE if both else RIGHT if id(note) in top else LEFT) for note in sorted(notes, key=lambda n: n.start)]
        self.place, self.next, self.speed = self.notes[0][0].start, 0, 0.0
        self.falling, self.last_beat, self.beats = False, None, 0

    def beat(self, player, out):
        """A beat is the moment a downward stroke stops."""
        if player.nose_speed < -45:
            self.falling = True
        elif self.falling and player.nose_speed > -10:
            self.falling = False
            if self.last_beat is not None and 0.2 < player.now - self.last_beat < 2:
                wanted = 60 / (player.now - self.last_beat) / self.config["beats_a_minute"]
                wanted = max(0.35, min(3.0, wanted))
                self.speed = wanted if self.speed == 0 else 0.5 * (self.speed + wanted)
            self.last_beat = player.now
            self.beats += 1

    def step(self, player, out):
        self.beat(player, out)
        if self.last_beat is not None and player.now - self.last_beat > 2:
            self.speed = 0.0
        self.place += self.speed * player.step
        while self.next < len(self.notes) and self.notes[self.next][0].start <= self.place and self.speed:
            note, side = self.notes[self.next]
            self.next += 1
            length = min(4.0, max(0.05, note.duration / self.speed))
            alone = music.Note(0.0, length, note.pitch, note.loudness)
            mono = feel.mix_notes([alone], [0.33 if side != LEFT else 0.25], self.shift, int((length + 0.02) * RATE))
            felt = mono[:, None] * sides(numpy.array([side])) * (math.sqrt(2) if side == MIDDLE else 1)
            heard = piano_note(note.pitch, length)
            if isinstance(heard, tuple):
                heard = heard[1]
            out.play(felt, 0.22 * numpy.asarray(heard)[:, None] * sides(numpy.array([0.35 + 0.3 * side])))
        return self.next == len(self.notes)


class Theremin(Idea):
    number, name = 37, "theremin"
    summary = "Turn for pitch, pull the trigger for strength, lean to move it between your hands."
    how = "Pull the trigger and turn. Circle leaves."
    settings = {"degrees_an_octave": (40.0, 10, 120, "turn needed to go up one octave"), "in_tune": (1, 0, 1, "1 slides to the nearest note of a scale, 0 is free")}
    SCALE = (0, 2, 4, 7, 9)  # five notes that always sound well together

    def begin(self, player, out):
        self.zero, self.level = player.heading, player.lean
        out.lock(triggers.resistance([1, 1, 2, 2, 3, 3, 4, 4, 5, 5]))

    def step(self, player, out):
        steps = 12 * (player.heading - self.zero) / self.config["degrees_an_octave"]
        steps = max(-12.0, min(14.0, steps))
        if self.config["in_tune"]:
            steps = min((12 * octave + note for octave in (-1, 0, 1) for note in self.SCALE), key=lambda n: abs(n - steps))
        where = min(1.0, max(0.0, 0.5 + (player.lean - self.level) / 60))
        out.drone(165 * 2 ** (steps / 12), 0.9 * player.pull**1.3, where, heard=0.4)
        if "circle" in player.pressed:
            out.drone(165, 0)
            return True
        return False


def moving(seconds: float):
    return numpy.arange(int(seconds * RATE)) / RATE


def shaped(times, mono, edge: float = 0.3):
    return mono * numpy.minimum(1, numpy.minimum(times, times[::-1]) / edge)


class Colours(Scene):
    number, name = 38, "colours"
    summary = "Six colours as textures, from hot and fast red to slow, smooth blue."
    how = "Just feel. The order is red, orange, yellow, green, blue, purple."
    settings = {"seconds": (2.5, 1, 10, "how long each colour lasts")}

    def script(self):
        t, random = moving(self.config["seconds"]), self.random
        wave = lambda hz: numpy.sin(2 * numpy.pi * hz * t)  # noqa: E731
        swell = lambda rate, depth: 1 - depth * (0.5 + 0.5 * numpy.cos(2 * numpy.pi * rate * t))  # noqa: E731
        colours = (
            ("red: hot, fast and rough", grains(260 + 0 * t, random, GRAVEL) * 0.5 + wave(95) * swell(13, 0.9)),
            ("orange: warm and crackling", wave(120) * swell(3, 0.5) + 0.5 * grains(60 + 0 * t, random, GRAVEL)),
            ("yellow: bright and bouncing", wave(290) * swell(6, 1.0) ** 3),
            ("green: leaves in a breeze", rushing_air(190 + 40 * numpy.sin(2 * numpy.pi * 0.6 * t), 35, random) * swell(0.8, 0.6)),
            ("blue: slow and smooth", wave(72) * swell(0.5, 0.8)),
            ("purple: deep with a shimmer", 0.8 * wave(70) + 0.4 * wave(280) * swell(4, 1.0)),
        )
        for title, mono in colours:
            felt = place(shaped(t, mono), MIDDLE, 0.9)
            yield title, felt, 0.25 * felt


class EmotionalWeather(Scene):
    number, name = 39, "mood"
    summary = "Moods as weather: calm, joy, sadness, fear, then anger."
    how = "Just feel. They come in that order."
    settings = {"seconds": (5.0, 2, 20, "how long each mood lasts")}

    def script(self):
        seconds, random = self.config["seconds"], self.random
        t = moving(seconds)
        drift = sides(0.5 + 0.35 * numpy.sin(2 * numpy.pi * 0.25 * t))

        breath = shaped(t, rushing_air(110 + 30 * numpy.sin(2 * numpy.pi * 0.22 * t), 14, random) * numpy.sin(numpy.pi * 0.22 * t) ** 2, 0.6)
        yield self.ready("calm: a slow warm breeze", breath[:, None] * drift, 0.45)

        joy = numpy.zeros((len(t), 2))
        for number, start in enumerate(numpy.arange(0.1, seconds - 0.4, 0.19)):
            spark = tap((165, 208, 247, 330)[int(random.integers(4))], 0.03, float(random.uniform(0.5, 1)), number % 2)
            joy[int(start * RATE) :][: len(spark)] += spark[: len(joy) - int(start * RATE)]
        yield self.ready("joy: light rain in sunshine", joy, 0.8)

        sad = numpy.zeros((len(t), 2))
        for start in numpy.arange(0.2, seconds - 1, 1.15):
            drop = tap(90, 0.12, float(random.uniform(0.6, 1)), float(random.uniform(0.2, 0.8)))
            sad[int(start * RATE) :][: len(drop)] += drop[: len(sad) - int(start * RATE)]
        sad += shaped(t, 0.25 * numpy.sin(2 * numpy.pi * (78 * t - 1.2 * t**2)), 0.8)[:, None]
        yield self.ready("sadness: slow heavy drops, sinking", sad, 0.75)

        shiver = shaped(t, rushing_air(270 + 0 * t, 30, random) * numpy.abs(rushing_air(0 * t, 5, random)), 0.8) * 0.5
        fear, start, gap = shiver[:, None] * sides(0.5 + 0.5 * numpy.sin(2 * numpy.pi * 0.7 * t)), 0.4, 0.95
        while start < seconds - 0.5:
            beat = heartbeat(75, 0.9, space=0.14)
            fear[int(start * RATE) :][: len(beat)] += beat[: len(fear) - int(start * RATE)]
            start, gap = start + gap, max(0.42, gap * 0.88)
        yield self.ready("fear: a cold shiver and a quickening heart", fear, 0.85)

        rage = rushing_air(70 + 0 * t, 25, random) * (0.35 + 0.65 * smooth_step(t, 0, seconds * 0.8))
        rage = numpy.column_stack([shaped(t, rage, 0.2)] * 2)
        for start in numpy.arange(seconds * 0.3, seconds - 0.5, 0.8):
            crack = tap(float(random.uniform(60, 110)), 0.08, 1.8, float(random.random()))
            rage[int(start * RATE) :][: len(crack)] += crack[: len(rage) - int(start * RATE)]
        yield self.ready("anger: thunder building", rage, 1.0)

    @staticmethod
    def ready(title, felt, strength):
        felt = strength * felt / numpy.abs(felt).max()
        return title, felt, 0.35 * felt


def load_stereo(path, seconds: float):
    command = ["ffmpeg", "-v", "error", "-nostdin", "-t", str(seconds), "-i", str(path), "-vn", "-ac", "2"]
    result = subprocess.run([*command, "-ar", str(RATE), "-f", "f32le", "-"], capture_output=True)
    if result.returncode:
        raise ControllerError(f"Could not read {path}: {result.stderr.decode(errors='replace').strip()}")
    audio = numpy.frombuffer(result.stdout, dtype="<f4").reshape(-1, 2).astype(float)
    if not len(audio) or not audio.any():
        raise ControllerError(f"{path} contains no sound.")
    return audio / numpy.abs(audio).max()


def soundtrack_to_touch(audio):
    """Stereo sound to haptics: steady low sound becomes rumble, sudden sound becomes hits, on their own side.

    It tells sudden from steady and low from high. It does not know what made a sound.
    """
    count, hop = len(audio), RATE // 200  # 5 ms
    spectrum = numpy.fft.rfft(audio, axis=0)
    hz = numpy.fft.rfftfreq(count, 1 / RATE)
    low_band = ((hz > 40) & (hz < 160))[:, None]
    step_band = ((hz > 160) & (hz < 2500))[:, None]
    low, middle = (numpy.fft.irfft(spectrum * band, count, axis=0) for band in (low_band, step_band))
    out = 1.2 * low
    blocks = count // hop
    for side in range(2):
        for band, tone, fade in ((low, 85, 0.045), (middle, 210, 0.012)):
            level = numpy.sqrt((band[: blocks * hop, side].reshape(blocks, hop) ** 2).mean(axis=1))
            before = numpy.array([level[max(0, n - 12) : n].mean() if n else 0.0 for n in range(blocks)])
            rise = level - 1.8 * before  # clearly above the last 60 ms
            last = -100
            for n in numpy.flatnonzero(rise > 0.04):
                if n - last < 16:  # at most one hit every 80 ms
                    continue
                last = n
                hit = struck([(tone, 1.0, fade), (tone * 1.8, 0.4, fade / 2)], 0.2) * min(1.0, 3.5 * level[n : n + 4].max())
                start = n * hop
                out[start : start + len(hit), side] += hit[: count - start]
    return numpy.tanh(1.6 * out / max(1e-9, numpy.abs(out).max())) / numpy.tanh(1.6)


class FeelAFilm(Scene):
    number, name = 40, "film"
    summary = "Turns a soundtrack into touch: sudden sounds hit, steady low sounds rumble, each on its side."
    how = "Just feel. --file uses a film or sound file of yours; without it, a made-up scene plays."
    settings = {"seconds": (60.0, 5, 600, "how much of the file to use")}

    def script(self):
        path = self.options.get("file")
        audio = load_stereo(path, self.config["seconds"]) if path else self.made_up()
        yield ("your file" if path else "footsteps from the left, a door, then a car leaves to the right"), soundtrack_to_touch(audio), 0.8 * audio

    def made_up(self):
        t = moving(9.0)
        audio = numpy.zeros((len(t), 2))

        def add(start, mono, where):
            first = int(start * RATE)
            audio[first : first + len(mono)] += (mono[:, None] * sides(numpy.array([where])))[: len(audio) - first]

        for number in range(6):
            add(0.3 + 0.5 * number, 0.5 * struck([(420, 1.0, 0.012), (900, 0.5, 0.006)], 0.15), 0.05 + 0.08 * number)
        add(3.6, struck([(70, 1.0, 0.09), (300, 0.8, 0.03)], 0.5), 0.5)
        engine = numpy.sin(2 * numpy.pi * numpy.cumsum(60 + 50 * smooth_step(t, 5, 8)) / RATE)
        engine *= smooth_step(t, 4.4, 5.0) * (1 - smooth_step(t, 6.5, 8.8))
        audio += 0.5 * engine[:, None] * sides(0.5 + 0.48 * smooth_step(t, 5.5, 8))
        return audio / numpy.abs(audio).max()


IDEAS = [Sculpture, Fishing, Lockpicking, Water, MarbleMaze, Conducting, Theremin, Colours, EmotionalWeather, FeelAFilm]
