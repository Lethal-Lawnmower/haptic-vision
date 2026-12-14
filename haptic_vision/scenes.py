"""Scenes that are heard on the headset and felt on the DualSense together."""

from pathlib import Path

import numpy

from . import bouncing, digging
from . import sound as recordings
from .controller import ControllerError
from .feel import SAMPLE_RATE
from .textures import Ground, grains, rushing_air, sides, smooth_step, struck, together

SCREAM = Path(__file__).resolve().parent.parent / "sounds" / "wilhelm scream.ogg"
RAIN_FELT = Ground((190.0, 420.0), (0.002, 0.005), 0, 0, 0, 0)
RAIN_HEARD = Ground((1800.0, 5200.0), (0.0006, 0.002), 0, 0, 0, 0)


def clock(seconds: float):
    return numpy.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE


def ends(times, opening: float, closing: float):
    return numpy.minimum(1, numpy.minimum(times / opening, times[::-1] / closing))[:, None]


def lumpy(times, rate: float, random):
    """Uneven strength, like rolling thunder: smooth noise, always positive."""
    return numpy.abs(rushing_air(0 * times, rate, random)) + 0.15


def thunderstorm(volume: float, seed: int = 21):
    """Rain on both hands; one far roll of thunder, then one close strike."""
    random = numpy.random.default_rng(seed)
    times = clock(24.0)
    heavy = 0.35 + 0.65 * smooth_step(times, 2.0, 14.0)  # the rain picks up
    felt = numpy.column_stack([grains(150 * heavy, random, RAIN_FELT) for _ in range(2)]) * 0.42
    heard = numpy.column_stack([grains(500 * heavy, random, RAIN_HEARD) for _ in range(2)]) * 0.10
    heard += numpy.column_stack([rushing_air(3200 + 0 * times, 1500, random) for _ in range(2)]) * (0.035 * heavy)[:, None]
    #  start, length, strength, from side, to side, crack
    for start, length, strength, first, last, crack in ((4.5, 5.5, 0.45, 0.1, 0.8, 0.0), (13.5, 8.0, 1.0, 0.85, 0.1, 1.0)):
        since = times - start
        roll = numpy.clip(since / (0.05 if crack else 0.9), 0, 1) * numpy.exp(-numpy.maximum(0, since - 0.6) / (length / 3.2)) * (since > 0)
        roll *= lumpy(times, 2.2, random) * strength
        balance = sides(first + (last - first) * smooth_step(times, start + 0.3, start + length * 0.8))
        felt += (rushing_air(68 + 0 * times, 22, random) * roll)[:, None] * balance
        heard += (rushing_air(85 + 0 * times, 60, random) * roll * 0.8)[:, None] * balance
        if crack:
            snap = (since > 0) * (numpy.exp(-numpy.maximum(0, since) / 0.05) + 0.6 * (since > 0.11) * numpy.exp(-numpy.maximum(0, since - 0.11) / 0.12))
            felt += (rushing_air(210 + 0 * times, 110, random) * snap)[:, None] * 1.1
            heard += (rushing_air(1400 + 0 * times, 1100, random) * snap)[:, None] * 0.45
    heard = numpy.tanh(2.5 * heard)  # keeps the crack from pushing the rain down to nothing
    shape = ends(times, 1.5, 2.0)
    return together(felt * shape, volume), heard * shape


def engine_speed(times):
    """Revolutions a minute and throttle (0 to 1) of a car pulling away through four gears."""
    marks = [(0, 900, 0.25), (1.6, 900, 0.25), (1.9, 2600, 0.8), (2.2, 1300, 0.3), (2.5, 1900, 1.0)]
    now = 2.5
    for low, pull in ((1900, 2.0), (3300, 2.2), (3900, 2.6), (4300, 2.8)):
        marks += [(now, low, 1.0), (now + pull, 6200, 1.0), (now + pull + 0.06, 6000, 0.1), (now + pull + 0.2, 4400, 0.15)]
        now += pull + 0.22
    marks += [(now + 0.1, 4300, 0.3), (now + 3.0, 950, 0.2), (now + 4.2, 900, 0.22)]
    at, speed, throttle = zip(*marks)
    return numpy.interp(times, at, speed), numpy.interp(times, at, throttle)


def car(volume: float, seed: int = 22):
    """A car idles, blips its engine, pulls through four gears, then eases off."""
    random = numpy.random.default_rng(seed)
    times = clock(17.0)
    speed, throttle = engine_speed(times)
    firing = speed / 30 * (1 + 0.004 * rushing_air(0 * times, 12, random))  # four cylinders, never quite even
    turn = 2 * numpy.pi * numpy.cumsum(firing) / SAMPLE_RATE
    level = 0.30 + 0.70 * throttle
    felt = (numpy.sin(turn) + 0.8 * numpy.sin(2 * turn) + 0.45 * numpy.sin(3 * turn) + 0.25 * numpy.sin(turn / 2)) * level
    heard = sum(numpy.sin(n * turn / 2 + n * n) / (1 + abs(n - 4) * 0.45) for n in range(1, 17)) * level * 0.25
    heard += rushing_air(900 + speed / 5, 500, random) * throttle * 0.10
    felt, heard = (numpy.column_stack([one, one]) for one in (felt * 0.6, heard))
    for shift in numpy.flatnonzero((throttle[:-1] >= 0.12) & (throttle[1:] < 0.12)):  # the clunk of each gear
        clunk = struck([(85, 1.0, 0.04), (240, 0.6, 0.015)], 0.2)
        felt[shift : shift + len(clunk)] += clunk[:, None] * 1.2
        heard[shift : shift + len(clunk)] += clunk[:, None] * 0.4
    shape = ends(times, 0.3, 0.8)
    return together(felt * shape, volume), heard * shape


def helicopter(volume: float, seed: int = 23):
    """A helicopter comes in from the left, hangs overhead, and leaves to the right."""
    random = numpy.random.default_rng(seed)
    times = clock(17.0)
    near = numpy.where(times < 6, numpy.exp((times - 6) / 2.0), numpy.where(times > 10.5, numpy.exp((10.5 - times) / 2.0), 1.0))
    balance = sides(0.06 + 0.88 * smooth_step(times, 4.0, 12.5))
    beat = numpy.cumsum(numpy.full(len(times), 10.5)) / SAMPLE_RATE % 1.0  # blades a second
    chop = numpy.minimum(1, beat / 0.06) * numpy.exp(-beat / 0.22)
    felt = (numpy.sin(2 * numpy.pi * 78 * times) + 0.5 * numpy.sin(2 * numpy.pi * 165 * times)) * chop
    felt += 0.35 * rushing_air(200 + 0 * times, 60, random) * chop * near
    heard = rushing_air(130 + 0 * times, 70, random) * chop + 0.35 * rushing_air(650 + 0 * times, 350, random) * chop
    heard += 0.05 * numpy.sin(2 * numpy.pi * 940 * times) * near
    shape = ends(times, 0.5, 1.0)
    return together((felt * near)[:, None] * balance * shape, volume), (heard * near)[:, None] * balance * shape


def follow_pitch(signal, low: float = 500.0, high: float = 2200.0):
    """(Hz, strength) for every sample: the strongest pitch of a voice and how loud it is."""
    window, hop = 2048, 240
    frames = numpy.lib.stride_tricks.sliding_window_view(numpy.pad(signal, window // 2), window)[::hop]
    power = numpy.abs(numpy.fft.rfft(frames * numpy.hanning(window), n=window * 4, axis=1)) ** 2
    hz = numpy.fft.rfftfreq(window * 4, 1 / SAMPLE_RATE)
    inside = (hz > low) & (hz < high)
    power, hz = power[:, inside], hz[inside]
    # Follow the path that is strong but does not leap about.
    score, back = numpy.log(power[0] + 1e-9), []
    reach = 12  # steps the pitch may move between frames, about 70 Hz
    for frame in power[1:]:
        around = numpy.lib.stride_tricks.sliding_window_view(numpy.pad(score, reach, constant_values=-1e9), 2 * reach + 1)
        around = around - 0.12 * numpy.abs(numpy.arange(-reach, reach + 1))
        best = around.argmax(axis=1)
        back.append(numpy.arange(len(hz)) + best - reach)
        score = around.max(axis=1) + numpy.log(frame + 1e-9)
    path = [int(score.argmax())]
    for step in reversed(back):
        path.append(int(step[path[-1]]))
    line = numpy.convolve(numpy.pad(hz[path[::-1]], 2, mode="edge"), numpy.ones(5) / 5, mode="valid")
    level = numpy.sqrt((frames**2).mean(axis=1))
    centres = numpy.arange(len(line)) * hop
    samples = numpy.arange(len(signal))
    return numpy.interp(samples, centres, line), numpy.interp(samples, centres, level / level.max())


def scream(volume: float):
    """The real recording in the ears; in the hands, one gliding tone that follows its pitch."""
    voice = recordings.load(SCREAM)
    hz, level = follow_pitch(voice)
    turn = 2 * numpy.pi * numpy.cumsum(hz / 5.5) / SAMPLE_RATE  # brings it down to about 100-350 Hz
    felt = (numpy.sin(turn) + 0.4 * numpy.sin(2 * turn)) * level**0.7
    gap = numpy.zeros(SAMPLE_RATE)
    felt, heard = (numpy.concatenate([one, gap, one, gap[: SAMPLE_RATE // 2]]) for one in (felt, voice))
    return together(numpy.column_stack([felt, felt]), volume), numpy.column_stack([heard, heard])


def healing(volume: float):
    """Six balls are set down from left to right, the jingle plays over a warm glow, then a calm heartbeat."""
    from . import feel, music
    from .ideas.base import air, click, heartbeat, place

    path = next((SCREAM.parent.parent / "midi").rglob("*Healing Jingle.mid"), None)
    if path is None:
        raise ControllerError("This scene needs 'Healing Jingle.mid' in the midi folder.")
    notes = music.load_midi(str(path))
    random = numpy.random.default_rng(24)
    jingle = feel.arrange_split(notes, 1.0)
    start, length = 2.1, max(note.end for note in notes)
    times = clock(start + length + 2.6)
    felt, heard = numpy.zeros((len(times), 2)), numpy.zeros((len(times), 2))

    def add(target, when, effect):
        first = int(when * SAMPLE_RATE)
        part = target[first : first + len(effect)]
        part += effect[: len(part)]

    for ball in range(6):
        balance = sides(numpy.array([ball / 5]))
        for target, effect, level in zip((felt, heard), click(), (0.75, 0.35)):
            add(target, 0.1 + 0.3 * ball, level * numpy.sqrt(2) * effect[:, :1] * balance)
    # The glow swells under the tune and ebbs away after it, softly beating between the hands.
    glow = smooth_step(times, start - 0.1, start + length * 0.8) * (1 - smooth_step(times, start + length, start + length + 1.0))
    hum = 0.22 * numpy.sin(2 * numpy.pi * 82 * times) * glow
    felt += hum[:, None] * sides(0.5 + 0.35 * numpy.sin(2 * numpy.pi * 1.1 * times))
    add(felt, start, jingle)
    for note in notes:
        ring = clock(note.duration + 0.5)
        hz = music.pitch_to_hz(note.pitch)
        bell = (numpy.sin(2 * numpy.pi * hz * ring) + 0.3 * numpy.sin(4 * numpy.pi * hz * ring)) * numpy.exp(-ring / 0.16)
        add(heard, start + note.start, 0.4 * note.loudness * place(bell * numpy.minimum(1, ring / 0.003) * numpy.minimum(1, ring[::-1] / 0.02), 0.5, 1.0))
    end = start + length + 0.1
    add(felt, end, air(random, 0.9, 240, 35, 0.5, 0.45))
    add(heard, end, air(random, 0.9, 1500, 300, 0.5, 0.15))
    for beat in (0.9, 1.6):
        add(felt, end + beat, heartbeat(78, 0.6))
    return numpy.tanh(felt) / numpy.tanh(numpy.abs(felt).max()) * volume, heard


def gems(volume: float, matches: int = 6, seed: int = 4):
    """The gem game playing itself: the board pours in, then matches explode and the stacks fall."""
    from .ideas.base import Out, Player, joined, rest
    from .ideas.gems import Gems

    config = {name: entry[0] for name, entry in Gems.settings.items()} | {"moves": matches, "kinds": 4}  # 4 kinds: more chains
    game, out, player = Gems(config, numpy.random.default_rng(seed)), Out(), Player()
    game.begin(player, out)
    for _ in range(matches):
        x, y, way = game.hint()
        game.swap(x, y, way)
        game.resolve(player, out)
    felt, heard = (joined(*(part for effect in effects for part in (effect, rest(0.5)))) for effects in (out.felt, out.heard))
    return felt / numpy.abs(felt).max() * volume, heard


def vines(volume: float):
    """Four swings on the first vine, then across two more and onto firm ground."""
    from .ideas import ropes

    return ropes.show(ropes.VINE, 3, volume)


def whip(volume: float):
    """The same crossing on a whip: a crack, a hard latch, a quicker and tighter swing."""
    from .ideas import ropes

    return ropes.show(ropes.WHIP, 3, volume)


def vines_smooth(volume: float):
    """The vine without the rough bark."""
    from .ideas import ropes

    return ropes.show(ropes.VINE, 3, volume, roughness=0.0)


def whip_smooth(volume: float):
    """The whip without the braid."""
    from .ideas import ropes

    return ropes.show(ropes.WHIP, 3, volume, roughness=0.0)


def terrains(volume: float):
    """A ball rolling from hand to hand over eight kinds of ground."""
    from .ideas import terrains as grounds

    return grounds.show(volume)


SCENES = {"healing": healing, "terrains": terrains, "gems": gems, "vines": vines, "whip": whip, "vines-smooth": vines_smooth, "whip-smooth": whip_smooth, "thunderstorm": thunderstorm, "car": car, "helicopter": helicopter, "scream": scream, **bouncing.SCENES, **digging.SCENES}
