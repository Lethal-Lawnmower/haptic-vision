"""Surface textures for the DualSense's motors, made from scratch.

Loose ground is not a tone. It is many tiny collisions at random moments, so each
grain here is a very short, quickly fading tap with its own pitch and strength.
How densely the grains fall over time is what makes a footstep or a drag.
"""

from dataclasses import dataclass

import numpy

from .feel import SAMPLE_RATE, limit

STEP_SECONDS = 0.34
STEP_INTERVAL = 0.55  # an easy walking pace
TAIL_SECONDS = 0.3


@dataclass(frozen=True)
class Ground:
    """What a surface does under a foot."""

    grain_hz: tuple[float, float]  # skin is most sensitive near 250 Hz
    grain_seconds: tuple[float, float]  # how long each grain takes to fade
    density: float  # grains per second at the busiest moment
    sink_seconds: float  # how long the surface keeps giving way
    landing_hz: float
    landing_strength: float


SAND = Ground((110.0, 420.0), (0.003, 0.010), 900, 0.07, 75.0, 0.5)
GRAVEL = Ground((80.0, 300.0), (0.008, 0.025), 130, 0.09, 65.0, 1.6)


def grains(density, random, ground: Ground = SAND):
    """Random taps; `density` is grains per second for every sample."""
    count = len(density)
    out = numpy.zeros(count)
    for start in numpy.flatnonzero(random.random(count) < density / SAMPLE_RATE):
        fade = random.uniform(*ground.grain_seconds)
        times = numpy.arange(min(int(fade * 5 * SAMPLE_RATE), count - start)) / SAMPLE_RATE
        hz = numpy.exp(random.uniform(*numpy.log(ground.grain_hz)))
        strength = random.exponential() * random.choice((-1, 1))  # mostly small grains, a few big ones
        out[start : start + len(times)] += strength * numpy.exp(-times / fade) * numpy.sin(2 * numpy.pi * hz * times)
    return out


def footstep(random, ground: Ground):
    """The foot sinks in, the ground gives way, then the toe pushes off."""
    times = numpy.arange(int(STEP_SECONDS * SAMPLE_RATE)) / SAMPLE_RATE
    sink = numpy.minimum(1, times / 0.025) * numpy.exp(-times / ground.sink_seconds)
    push = 0.45 * numpy.exp(-(((times - 0.21) / 0.04) ** 2))
    body = ground.landing_strength * numpy.sin(2 * numpy.pi * ground.landing_hz * times) * numpy.minimum(1, times / 0.015) * numpy.exp(-times / 0.045)
    return grains(ground.density * (sink + push), random, ground) + body


def struck(parts, seconds: float):
    """A hard surface being hit: each part is (Hz, strength, fade in seconds)."""
    times = numpy.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    sound = sum(level * numpy.exp(-times / fade) * numpy.sin(2 * numpy.pi * hz * times) for hz, level, fade in parts)
    return sound * numpy.minimum(1, times / 0.001) * numpy.minimum(1, times[::-1] / 0.01)


def wood_step(random, _ground=None):
    """Heel then toe on a board: two dull knocks that stop at once."""
    tune = random.uniform(0.95, 1.05)  # boards differ a little
    out = struck([(125 * tune, 1.0, 0.030), (230 * tune, 0.5, 0.010)], 0.3)
    toe = struck([(150 * tune, 0.5, 0.022), (270 * tune, 0.3, 0.008)], 0.15)
    start = int(0.10 * SAMPLE_RATE)
    out[start : start + len(toe)] += toe
    return out


def metal_step(random, _ground=None):
    """One sharp hit, then a long shimmering ring from two close pitches."""
    tune = random.uniform(0.98, 1.02)
    return struck([(310 * tune, 0.8, 0.22), (326 * tune, 0.6, 0.22), (475 * tune, 0.5, 0.05), (120, 0.5, 0.010)], 0.6)


def walk(steps: int, volume: float, ground: Ground | None = SAND, seed: int = 1, step_on=footstep):
    """Footsteps alternating left and right; no two are the same."""
    random = numpy.random.default_rng(seed)
    out = numpy.zeros((int((steps * STEP_INTERVAL + TAIL_SECONDS) * SAMPLE_RATE), 2))
    for number in range(steps):
        step = step_on(random, ground) * random.uniform(0.85, 1.0)
        start = int((number * STEP_INTERVAL + random.uniform(0, 0.02)) * SAMPLE_RATE)
        out[start : start + len(step), number % 2] += step
    return together(out, volume)


def drag(seconds: float, volume: float, seed: int = 2):
    """A long stroke through sand, sweeping from the left hand to the right."""
    random = numpy.random.default_rng(seed)
    along = numpy.linspace(0, 1, int(seconds * SAMPLE_RATE))
    flow = numpy.sin(numpy.pi * along) ** 0.6 * (0.75 + 0.25 * numpy.sin(2 * numpy.pi * 3 * along * seconds))
    sides = [numpy.cos(along * numpy.pi / 2), numpy.sin(along * numpy.pi / 2)]
    out = numpy.column_stack([grains(700 * flow, random) * side for side in sides])
    return together(numpy.concatenate([out, numpy.zeros((int(TAIL_SECONDS * SAMPLE_RATE), 2))]), volume)


def rushing_air(hz, breadth: float, random):
    """Smooth noise about `breadth` Hz wide around a moving pitch: air, not grains or a tone."""
    count = len(hz)
    spectrum = numpy.fft.rfft(random.normal(size=(2, count)))
    spectrum *= numpy.exp(-((numpy.fft.rfftfreq(count, 1 / SAMPLE_RATE) / breadth) ** 2))
    wobble = numpy.fft.irfft(spectrum, count)
    wobble /= numpy.sqrt((wobble**2).mean())
    phase = 2 * numpy.pi * numpy.cumsum(hz) / SAMPLE_RATE
    return wobble[0] * numpy.sin(phase) + wobble[1] * numpy.cos(phase)


def swings(count: int, seconds: float, gap: float, volume: float, seed: int = 3):
    """Something sweeping through the air: left to right, then back, and so on.

    Pitch and strength both peak in the middle of the swing, where it is fastest.
    """
    random = numpy.random.default_rng(seed)
    along = numpy.linspace(0, 1, int(seconds * SAMPLE_RATE))
    speed = numpy.sin(numpy.pi * along**0.85) ** 2
    parts = []
    for number in range(count):
        air = rushing_air(90 + 230 * speed, 25, random) * speed
        where = along if number % 2 == 0 else 1 - along
        where = numpy.clip((where - 0.2) / 0.6, 0, 1) * numpy.pi / 2  # stays in a hand, then crosses quickly
        parts += [numpy.column_stack([air * numpy.cos(where), air * numpy.sin(where)]), numpy.zeros((int(gap * SAMPLE_RATE), 2))]
    parts.append(numpy.zeros((int(TAIL_SECONDS * SAMPLE_RATE), 2)))
    return together(numpy.concatenate(parts), volume)


def circle(turns: int, seconds_per_turn: float, clockwise: bool, random):
    """Something circling the player, starting far away in front.

    Two motors only give left and right, so near and far are shown by strength
    and pitch: near is strong and high, far is soft and low.
    """
    times = numpy.arange(int(turns * seconds_per_turn * SAMPLE_RATE)) / SAMPLE_RATE
    angle = 2 * numpy.pi * times / seconds_per_turn
    right = numpy.sin(angle) * (1 if clockwise else -1)  # -1 left, 1 right
    near = (1 - numpy.cos(angle)) / 2  # 0 far, 1 near
    where = (right + 1) * numpy.pi / 4
    ends = numpy.minimum(1, numpy.minimum(times, times[::-1]) / 0.1)
    air = rushing_air(110 + 190 * near, 12, random) * (0.3 + 0.7 * near) * ends
    return numpy.column_stack([air * numpy.cos(where), air * numpy.sin(where)])


def circles(volume: float, seed: int = 4):
    """Four turns clockwise (seen from above), a pause, then four the other way."""
    random = numpy.random.default_rng(seed)
    pause = numpy.zeros((SAMPLE_RATE, 2))
    tail = numpy.zeros((int(TAIL_SECONDS * SAMPLE_RATE), 2))
    return together(numpy.concatenate([circle(4, 1.4, True, random), pause, circle(4, 1.4, False, random), tail]), volume)


def spring_bounce(squeeze_seconds: float = 0.45, ring_seconds: float = 1.1):
    """A spring pressed down, let go, then wobbling to rest.

    Squeezing gets stronger and tighter (higher). Letting go snaps, then pitch and
    strength swing together, and the swings shrink and slow down.
    """
    press = numpy.linspace(0, 1, int(squeeze_seconds * SAMPLE_RATE))
    squeeze_hz = 80 + 100 * press**1.5
    squeeze_strength = 0.08 + 0.42 * press**2
    times = numpy.arange(int(ring_seconds * SAMPLE_RATE)) / SAMPLE_RATE
    left = numpy.exp(-times / 0.38)  # how much of the swing is left
    swing = numpy.cos(2 * numpy.pi * numpy.cumsum(6.5 + 3.5 * left) / SAMPLE_RATE)
    ring_hz = 170 + 110 * left * swing
    ring_strength = left * (0.6 + 0.4 * swing) * numpy.minimum(1, times[::-1] / 0.05)
    hz = numpy.concatenate([squeeze_hz, ring_hz])
    strength = numpy.concatenate([squeeze_strength, ring_strength])
    strength *= numpy.minimum(1, numpy.arange(len(strength)) / (0.02 * SAMPLE_RATE))
    phase = 2 * numpy.pi * numpy.cumsum(hz) / SAMPLE_RATE
    return strength * (numpy.sin(phase) + 0.35 * numpy.sin(2 * phase))


def springs(count: int, volume: float):
    bounce = numpy.concatenate([spring_bounce(), numpy.zeros(int(0.25 * SAMPLE_RATE))])
    signal = numpy.tile(bounce, count)
    return together(numpy.column_stack([signal, signal]), volume)


def bounce_times(first_gap: float = 0.8, keep: float = 0.8, shortest: float = 0.045):
    """(time, strength) of each hit. Every bounce keeps the same share of its speed,

    so gaps and strength shrink together until the ball settles.
    """
    hits, time, share = [(0.0, 1.0)], 0.0, 1.0
    while first_gap * share > shortest:
        time += first_gap * share
        share *= keep
        hits.append((time, share))
    return hits


def ball(travels: bool):
    """One dropped ball; if it travels, it rolls from the left hand to the right."""
    hits = bounce_times()
    end = hits[-1][0]
    out = numpy.zeros((int((end + 0.3) * SAMPLE_RATE), 2))
    times = numpy.arange(int(0.12 * SAMPLE_RATE)) / SAMPLE_RATE
    for when, strength in hits:
        # A rubbery thud: starts higher and drops, with harder hits sounding a little higher.
        hz = 95 + 40 * strength + 130 * numpy.exp(-times / 0.012)
        thud = numpy.sin(2 * numpy.pi * numpy.cumsum(hz) / SAMPLE_RATE)
        thud *= numpy.minimum(1, times / 0.002) * numpy.exp(-times / 0.028) * strength**0.8
        where = (when / end if travels else 0.5) * numpy.pi / 2
        start = int(when * SAMPLE_RATE)
        part = slice(start, min(start + len(thud), len(out)))
        out[part] += numpy.outer(thud, [numpy.cos(where), numpy.sin(where)])[: part.stop - part.start]
    return out


def balls(volume: float):
    """One ball on the spot, then one that crosses from left to right."""
    pause = numpy.zeros((int(0.8 * SAMPLE_RATE), 2))
    return together(numpy.concatenate([ball(False), pause, ball(True)]), volume)


def wind(seconds: float, volume: float, seed: int = 5):
    """(haptics, sound) of gusts drifting around; both follow the same gusts.

    The sound is a thin whistle in a breath of air. The haptics are the same air
    moved down to where it can be felt.
    """
    random = numpy.random.default_rng(seed)
    count = int(seconds * SAMPLE_RATE)
    times = numpy.arange(count) / SAMPLE_RATE

    def drift(step: float):
        """A smooth random line between 0 and 1 with a new target every `step` seconds."""
        targets = random.uniform(0, 1, int(seconds / step) + 3)
        place = times / step
        index = place.astype(int)
        blend = (1 - numpy.cos(numpy.pi * (place - index))) / 2
        return targets[index] * (1 - blend) + targets[index + 1] * blend

    ends = numpy.minimum(1, numpy.minimum(times, times[::-1]) / 1.0)
    gust = (0.15 + 0.85 * (0.8 * drift(1.3) + 0.2 * drift(0.35)) ** 1.5) * ends
    where = (0.1 + 0.8 * drift(1.9)) * numpy.pi / 2
    balance = numpy.column_stack([numpy.cos(where), numpy.sin(where)])
    return blow(gust, balance, volume, random)


def blow(gust, balance, volume: float, random):
    """(haptics, sound) for one gust curve (0 to 1) and one left/right balance."""
    felt = rushing_air(80 + 200 * gust, 18, random) * gust
    whistle = rushing_air(420 + 850 * gust, 22, random) * gust**1.3
    breath = rushing_air(600 + 500 * gust, 320, random) * gust
    return together(felt[:, None] * balance, volume), (0.55 * whistle + 0.6 * breath)[:, None] * balance


def big_gusts(volume: float, seed: int = 6):
    """Four gusts shaped like the one the user liked best at the end of `wind`.

    Each swells for about 1.3 s and falls away for about 2 s, crossing from one
    side to the other; the third is the strongest.
    """
    random = numpy.random.default_rng(seed)
    gusts, sides = [], []
    for number, strength in enumerate((0.75, 0.85, 1.0, 0.8)):
        rise = numpy.linspace(0, 1, int(random.uniform(1.15, 1.45) * SAMPLE_RATE))
        fall = numpy.linspace(1, 0, int(random.uniform(1.9, 2.3) * SAMPLE_RATE))
        shape = numpy.concatenate([rise, fall])
        gusts.append(strength * (0.06 * numpy.sin(numpy.pi * numpy.linspace(0, 1, len(shape))) + 0.94 * (shape**2 * (3 - 2 * shape)) ** 1.2))
        across = numpy.linspace(0.12, 0.88, len(shape))
        sides.append(across if number % 2 == 0 else across[::-1])
    where = numpy.concatenate(sides) * numpy.pi / 2
    return blow(numpy.concatenate(gusts), numpy.column_stack([numpy.cos(where), numpy.sin(where)]), volume, random)


# Where the four axles of a carriage meet a rail joint, as a share of the distance
# between joints, and which hand feels them: front pair left, rear pair right.
AXLES = ((0.0, 0.15), (0.12, 0.15), (0.5, 0.85), (0.62, 0.85))


def axle_hits(joints_passed):
    """(sample, side) of every wheel hit, given how many joints were passed by each sample."""
    hits = []
    for joint in range(int(joints_passed[-1]) + 1):
        for offset, side in AXLES:
            if joint + offset < joints_passed[-1]:
                hits.append((int(numpy.searchsorted(joints_passed, joint + offset)), side))
    return hits


def sides(where):
    """Equal-power left/right balance; `where` runs from 0 (left) to 1 (right)."""
    return numpy.column_stack([numpy.cos(where * numpy.pi / 2), numpy.sin(where * numpy.pi / 2)])


def ride(speed, random, first_joint: float = 0.0):
    """(felt, heard) inside a train moving at `speed` (rail joints a second, per sample)."""
    times = numpy.arange(len(speed)) / SAMPLE_RATE
    quick = (speed - 0.6) / 1.05
    level = numpy.maximum(0, 0.10 + 0.12 * quick) * numpy.minimum(1, speed / 0.3)
    rock = sides(0.5 + 0.12 * numpy.sin(2 * numpy.pi * 0.45 * times))  # the carriage sways a little
    felt = (rushing_air(62 + 45 * quick, 12, random) * level)[:, None] * rock
    heard = (rushing_air(150 + 60 * quick, 80, random) * level)[:, None] * rock
    for start, side in axle_hits(numpy.cumsum(speed) / SAMPLE_RATE - first_joint):
        add_hit(felt, heard, start, sides(numpy.array([side]))[0], random)
    return felt, heard


def add_hit(felt, heard, start: int, balance, random, strength: float = 1.0):
    """One wheel crossing a rail joint."""
    strength = strength * random.uniform(0.85, 1.0)
    tune = random.uniform(0.97, 1.03)
    thump = struck([(95 * tune, 1.2, 0.028), (220 * tune, 0.6, 0.012)], 0.2)
    clack = struck([(190 * tune, 0.7, 0.035), (560 * tune, 0.6, 0.025), (1240 * tune, 0.3, 0.015)], 0.2)
    for target, hit in ((felt, thump), (heard, clack)):
        part = target[start : start + len(hit)]
        part += strength * numpy.outer(hit, balance)[: len(part)]


def train(volume: float, seconds: float = 18.0, seed: int = 7):
    """(haptics, sound) of riding a train that pulls away and gathers speed."""
    times = numpy.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    speed = 0.6 + 1.05 * (1 - numpy.cos(numpy.pi * numpy.minimum(1, times / (seconds * 0.75)))) / 2
    ends = numpy.minimum(1, numpy.minimum(times / 0.8, times[::-1] / 2.0))
    felt, heard = ride(speed, numpy.random.default_rng(seed))
    return together(felt * ends[:, None], volume), heard * ends[:, None]


def blast(times, start: float, end: float):
    """Strength of one pull on the whistle: opens quickly, closes softly."""
    return numpy.clip((times - start) / 0.12, 0, 1) * numpy.clip((end - times) / 0.25, 0, 1)


def whistle(strength, pitch=1.0):
    """(felt, heard) chord of a train whistle; `pitch` may change over time."""
    turn = 2 * numpy.pi * numpy.cumsum(numpy.ones(len(strength)) * pitch) / SAMPLE_RATE
    heard = sum(numpy.sin(hz * turn) + 0.25 * numpy.sin(2 * hz * turn) for hz in (311.0, 370.0, 466.0, 554.0))
    felt = numpy.sin(155.5 * turn) + 0.7 * numpy.sin(185.0 * turn) + 0.5 * numpy.sin(233.0 * turn)
    return felt * strength, heard * strength


def smooth_step(times, start: float, end: float):
    """0 before `start`, 1 after `end`, easing in between."""
    return (1 - numpy.cos(numpy.pi * numpy.clip((times - start) / (end - start), 0, 1))) / 2


def journey(volume: float, seed: int = 8):
    """Whistle, pull away, a stretch at speed, then brake into a station and stop."""
    random = numpy.random.default_rng(seed)
    times = numpy.arange(int(33 * SAMPLE_RATE)) / SAMPLE_RATE
    stop = 29.5
    speed = 1.65 * smooth_step(times, 2.6, 13.0) * (1 - smooth_step(times, 19.0, stop))
    felt, heard = ride(speed, random, first_joint=0.05)
    blow_felt, blow_heard = whistle(blast(times, 0.2, 1.1) + blast(times, 1.4, 2.5) + 0.7 * blast(times, 15.0, 16.2))
    # Brakes: a thin squeal in the ears, a rough shudder in the hands, strongest just before the stop.
    grip = smooth_step(times, 20.0, 28.0) * (1 - smooth_step(times, stop - 0.5, stop))
    squeal = rushing_air(1750 - 350 * grip, 10, random) * grip**2
    shudder = numpy.sin(2 * numpy.pi * 210 * times) * (0.5 + 0.5 * numpy.sin(2 * numpy.pi * 27 * times)) * grip**1.5
    hiss = numpy.clip((times - stop - 0.4) / 0.04, 0, 1) * numpy.exp(-numpy.maximum(0, times - stop - 0.4) / 0.7)
    felt += (0.28 * blow_felt + 0.35 * shudder + 0.30 * rushing_air(240 + 0 * times, 60, random) * hiss)[:, None]
    heard += (0.13 * blow_heard + 0.12 * squeal + 0.22 * rushing_air(1500 + 0 * times, 700, random) * hiss)[:, None]
    # The final lurch as the carriage settles.
    for delay, strength in ((0.0, 1.0), (0.22, 0.4)):
        add_hit(felt, heard, int((stop + delay) * SAMPLE_RATE), (0.7, 0.7), random, strength)
    ends = numpy.minimum(1, times[::-1] / 0.4)[:, None]
    return together(felt * ends, volume), heard * ends


def passing(volume: float, seed: int = 9):
    """Standing beside the track: a train comes from the left, roars past and fades to the right."""
    random = numpy.random.default_rng(seed)
    times = numpy.arange(int(16 * SAMPLE_RATE)) / SAMPLE_RATE
    here, gone = 6.0, 10.0  # the first and last carriage draw level
    near = numpy.where(times < here, numpy.exp((times - here) / 1.5), numpy.where(times > gone, numpy.exp((gone - times) / 1.5), 1.0))
    where = 0.04 + 0.92 * smooth_step(times, here - 1.0, gone + 1.0)
    balance = sides(where)
    felt = (rushing_air(60 + 50 * near, 16, random) * 0.35 * near)[:, None] * balance
    roar = rushing_air(170 + 60 * near, 90, random) * 0.30 * near + rushing_air(700 + 300 * near, 300, random) * 0.10 * near**2
    heard = roar[:, None] * balance
    for start, _ in axle_hits(numpy.cumsum(numpy.full(len(times), 1.9)) / SAMPLE_RATE):
        add_hit(felt, heard, start, balance[start], random, near[start])
    # The whistle drops in pitch as the engine goes by.
    pitch = 1.07 - 0.14 * smooth_step(times, here - 0.5, here + 0.7)
    blow_felt, blow_heard = whistle((blast(times, 1.5, 2.6) + blast(times, 4.2, 7.6)) * (0.15 + 0.85 * near), pitch)
    felt += 0.22 * blow_felt[:, None] * balance
    heard += 0.11 * blow_heard[:, None] * balance
    ends = numpy.minimum(1, numpy.minimum(times / 0.5, times[::-1] / 1.0))[:, None]
    return together(felt * ends, volume), heard * ends


def together(signal, volume: float):
    """Limit both sides by the same amount so the left/right balance survives."""
    return limit(signal.T.reshape(-1), volume).reshape(2, -1).T


# These come with sound for the headset: each makes (haptics, sound).
WITH_SOUND = {"wind": lambda volume: wind(14.0, volume), "gusts": big_gusts, "train": train, "train-journey": journey, "train-passing": passing}

TEXTURES = {
    "sand-walk": lambda volume: walk(8, volume),
    "gravel-walk": lambda volume: walk(8, volume, GRAVEL),
    "wood-walk": lambda volume: walk(8, volume, None, step_on=wood_step),
    "metal-walk": lambda volume: walk(8, volume, None, step_on=metal_step),
    "spring": lambda volume: springs(4, volume),
    "ball": balls,
    "sand-drag": lambda volume: drag(4.0, volume),
    "swoosh": lambda volume: swings(4, 0.9, 0.35, volume),
    "circle": circles,
    "swish": lambda volume: swings(8, 0.4, 0.05, volume),
}
