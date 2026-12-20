"""What the tester app plays, each as a function run(devices, stop) on a worker thread.

These follow the command-line versions (textures, scenes, triggers, finder, ideas, songs) but go through the game
library (portable.py), so they also work on Windows. `stop` is a threading.Event set by the Stop button.
"""

import math
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy

from .. import band, feel, finder, music, settings, sound, trigger_demo, triggers
from ..feel import SAMPLE_RATE
from ..ideas import runner
from ..ideas.base import Out, Player, tap
from ..portable import AMOUNT, BUTTONS, Headset, Library

SONGS = Path(__file__).resolve().parent.parent.parent / "songs"
MIDI_ENDINGS = (".mid", ".midi")


@dataclass
class Devices:
    """Everything a run may use. `say` speaks through Prism if it is there; `show` writes in the results box."""

    library: Library
    headset: Headset
    say: object = print
    show: object = print
    ideas_config: Path = runner.CONFIG
    haptics_config: Path = settings.CONFIG
    options: dict = field(default_factory=dict)


def wait(stop, seconds: float) -> bool:
    """Sleep, but wake at once for Stop. True if it was stopped."""
    return stop.wait(seconds)


def play_and_wait(devices: Devices, stop, haptics, heard=None) -> None:
    """Play a finished signal (and its headset part) to the end, or until Stop."""
    devices.library.play(haptics)
    if heard is not None:
        devices.headset.play(heard, already_level=False)
    longest = max(len(haptics), 0 if heard is None else len(heard)) / SAMPLE_RATE
    wait(stop, longest + 0.3)


# ---- Finished pieces: textures, scenes, instruments ----


def piece(make):
    """A texture or scene function make(volume) that gives haptics, or (haptics, heard)."""

    def run(devices: Devices, stop) -> None:
        made = make(1.0)
        haptics, heard = made if isinstance(made, tuple) else (made, None)
        play_and_wait(devices, stop, haptics, heard)

    return run


# ---- The game library's own effects ----


def library_effect(name: str):
    def run(devices: Devices, stop) -> None:
        devices.library.effect(name)
        wait(stop, 2.5)

    return run


def library_lasting(name: str):
    """A lasting effect for 9 seconds: it grows from nothing to full and settles back, so the change is felt."""

    def run(devices: Devices, stop) -> None:
        library = devices.library
        voice = library.live(name)
        library.set(voice, AMOUNT, 0.0, 0.0)
        library.set(voice, AMOUNT, 1.0, 4.0)
        if not wait(stop, 5.0):
            library.set(voice, AMOUNT, 0.3, 3.0)
            wait(stop, 4.0)
        library.end(voice, 0.3)

    return run


# ---- Songs and music files ----


def song(path: Path):
    """A built-in song or a MIDI file as a band, felt and heard; a recording played as it is."""

    def run(devices: Devices, stop) -> None:
        if path.suffix.lower() in MIDI_ENDINGS:
            parts = band.load(str(path))
            haptics, heard = band.arrange(parts, 1.0, 0)
            devices.show(f"{path.name}: {len(parts)} parts, {len(haptics) / SAMPLE_RATE:.0f} seconds.")
            play_and_wait(devices, stop, haptics, heard)
        elif path.suffix.lower() in sound.EXTENSIONS:
            signal = sound.load(path)
            devices.show(f"{path.name}: {len(signal) / SAMPLE_RATE:.0f} seconds, the real sound.")
            play_and_wait(devices, stop, numpy.column_stack([signal, signal]))
        else:
            notes = music.parse_song(path.read_text())
            haptics = feel.arrange_split(notes, 1.0, 0)
            play_and_wait(devices, stop, haptics)

    return run


# ---- Reading the controller ----


class PadReader:
    """Turns the library's readings into the Player that ideas expect."""

    def __init__(self, zero_heading: float):
        self.zero = zero_heading
        self.held: frozenset = frozenset()
        self.last = None
        self.nose = None
        self.nose_speed = 0.0

    def look(self, pad, now: float) -> Player:
        held = frozenset(name for name, bit in BUTTONS.items() if pad.buttons & bit)
        pressed, self.held = held - self.held, held
        step = 0.0 if self.last is None else min(0.05, now - self.last)
        if step > 0 and self.nose is not None:
            # The library gives the tilt, not its speed, so it is worked out here and smoothed like motion.py does.
            self.nose_speed += 0.2 * ((pad.nose_up - self.nose) / step - self.nose_speed)
        self.last, self.nose = now, pad.nose_up
        across, forward = pad.left_x, pad.left_y
        if math.hypot(across, forward) < 0.15:
            across = forward = 0.0
        return Player(
            now=now, step=step, heading=pad.heading - self.zero, nose=pad.nose_up, lean=pad.lean_right,
            turn_speed=pad.turn_speed, nose_speed=self.nose_speed, left=pad.left_trigger, right=pad.right_trigger,
            stick=(across, forward), buttons=held, pressed=frozenset(pressed),
        )  # fmt: skip


def held_still(devices: Devices, stop, seconds: float = 60):
    """Wait until the controller has been held still, so drift is known. Gives the newest reading, or None."""
    began = time.monotonic()
    while not stop.is_set() and time.monotonic() - began < seconds:
        pad = devices.library.read()
        if pad is not None and pad.settled:
            return pad
        wait(stop, 0.02)
    return None


def readings(devices: Devices, stop, longest: float):
    """Yield (pad, now) about 200 times a second until Stop or `longest` seconds."""
    began = time.monotonic()
    while not stop.is_set():
        now = time.monotonic()
        if now - began > longest:
            devices.show("Time is up.")
            return
        pad = devices.library.read()
        if pad is not None:
            yield pad, now
        wait(stop, 0.005)


# ---- Ideas ----


def idea(kind):
    def run(devices: Devices, stop) -> None:
        library, heard = devices.library, devices.headset
        config = runner.load_config(devices.ideas_config)
        general = config["general"]
        options = {"songs": SONGS, **devices.options}
        made = kind(config.get(kind.name, {}), numpy.random.default_rng(), options)
        library.trigger(triggers.OFF)
        devices.say("Hold the controller still for a moment.")
        first = held_still(devices, stop)
        if first is None:
            if not stop.is_set():
                devices.say("It was never held still, so nothing started.")
            return
        library.play(numpy.concatenate([tap(), tap()]))
        devices.say("Go.")
        if wait(stop, 0.5):
            return
        out = Out()
        hum = library.steady(out.hum)
        heard.voice = out.hum_heard
        reader, started = PadReader(first.heading), False
        try:
            for pad, now in readings(devices, stop, general["wait_seconds"]):
                player = reader.look(pad, now)
                if not started:
                    made.begin(player, out)
                    started, finished = True, False
                else:
                    finished = made.step(player, out)
                deliver(out, devices)
                if finished or "options" in player.pressed:
                    break
            out.drone(100, 0)
            wait(stop, 1.2)  # let the last effect ring out
        finally:
            library.end(hum, 0.1)
            heard.voice = None
            library.trigger(triggers.OFF)
        devices.say("Done.")

    return run


def deliver(out: Out, devices: Devices) -> None:
    for effect in out.felt:
        devices.library.play(effect)
    for effect in out.heard:
        devices.headset.play(effect)
    if out.effect is not None:
        devices.library.trigger(out.effect)
    if out.notes:
        devices.say(". ".join(out.notes))
        for line in out.notes:
            devices.show(line)
    out.felt, out.heard, out.notes, out.effect = [], [], [], None


# ---- Triggers: bow, gun, machine gun ----


def trigger_stage(section: str):
    """One stage of the trigger demo, on both triggers, until the set number of shots or Stop."""

    def run(devices: Devices, stop) -> None:
        library = devices.library
        config = settings.load(devices.haptics_config)
        general = config["general"]
        stage = trigger_demo.STAGES[section](numpy.random.default_rng(31), config[section])
        library.trigger(stage.effect)
        devices.say(f"{stage.name}. Pull either trigger, {general['shots']} times.")
        shots, deepest = 0, 0.0
        try:
            for pad, now in readings(devices, stop, general["wait_seconds"]):
                pull = max(pad.left_trigger, pad.right_trigger)
                deepest = max(deepest, pull)
                effect, done = stage.step(pull, now)
                if effect is not None:
                    library.play(effect)
                shots += done
                if shots >= general["shots"]:
                    break
        finally:
            library.trigger(triggers.OFF)
        devices.show(f"{stage.name}: {shots} shots, deepest pull {deepest:.0%}.")
        devices.say("Done.")

    return run


# ---- Finder ----


def find_beacons(devices: Devices, stop) -> None:
    library = devices.library
    config = settings.load(devices.haptics_config)["finder"]
    search = finder.Finder(config, numpy.random.default_rng())
    library.trigger(triggers.OFF)
    devices.say("Hold the controller still, pointing forward.")
    first = held_still(devices, stop, config["wait_seconds"])
    if first is None:
        return
    zero = first.heading
    library.trigger(finder.LOCKED)
    library.play(numpy.concatenate([tap(), tap()]))
    devices.say("Go.")
    start = time.monotonic()
    search.place(0.0, start + 0.8)
    search.next_pulse = start + 0.8
    try:
        for pad, now in readings(devices, stop, 3600):
            if now - search.placed > config["wait_seconds"]:
                devices.say(f"Stopped waiting. {search.found} found.")
                return
            before = search.found
            heading = pad.heading - zero
            effect, lock = search.step(heading, max(pad.left_trigger, pad.right_trigger), now)
            if lock is not None:
                library.trigger(lock)
            if effect is not None:
                library.play(effect)
            if search.found > before:
                gap, took, crossings = search.log[-1]
                side = "right" if gap > 0 else "left"
                devices.show(f"{search.found}: {abs(gap):.0f} degrees {side}, {took:.1f} seconds.")
                if search.found >= config["beacons"]:
                    devices.say("All found.")
                    wait(stop, 1.0)
                    return
                devices.say(f"Found {search.found}.")
                search.place(heading, now + 1.1)
                search.next_pulse = now + 1.1
    finally:
        library.trigger(triggers.OFF)


# ---- Start here: is the controller ready? ----

DEFAULT_OUTPUT = "normal sound output"  # in the library's status when Windows sends all sound to the controller


def findings(devices: Devices) -> tuple[bool, list[str]]:
    """(ready, lines in plain words) for the haptics, buttons and motion, and headset sound."""
    library = devices.library
    status = library.status().removeprefix("haptics: ").strip()
    lines = []
    ready = library.ready()
    if ready:
        lines.append("Haptics: ready.")
        if DEFAULT_OUTPUT in status:
            lines.append(
                "Warning: Windows also sends its normal sound to the controller, so speech and game sound may come out of "
                "the controller. Choose your headphones or speakers as the default output device in Sound settings."
            )
    else:
        lines.append(f"Haptics: not ready. {status[:1].upper() + status[1:]}." if status else "Haptics: not ready.")
    if library.read() is not None:
        lines.append("Buttons and motion: working.")
    else:
        lines.append("Buttons and motion: not read. Connect the controller with a USB cable; Bluetooth is not supported.")
    if devices.headset.problem:
        lines.append(f"Headset sound: off. {devices.headset.problem}")
    return ready, lines


def check(devices: Devices, stop) -> None:
    for _ in range(20):  # the first reading takes a moment after starting
        if devices.library.ready() and devices.library.read() is not None:
            break
        if wait(stop, 0.1):
            return
    ready, lines = findings(devices)
    for line in lines:
        devices.show(line)
    devices.say(" ".join(lines))
    if ready:
        devices.library.play(numpy.concatenate([tap(), tap()]))


def left_then_right(devices: Devices, stop) -> None:
    devices.say("Left hand.")
    if wait(stop, 0.8):
        return
    devices.library.play(numpy.concatenate([tap(where=0.0), tap(where=0.0)]))
    if wait(stop, 1.2):
        return
    devices.say("Right hand.")
    if wait(stop, 0.8):
        return
    devices.library.play(numpy.concatenate([tap(where=1.0), tap(where=1.0)]))
    wait(stop, 1.0)


def trigger_wall(devices: Devices, stop) -> None:
    """A firm wall on both triggers for ten seconds: the quickest way to tell whether the triggers work."""
    devices.library.trigger(triggers.breaking_point(2, 6, 8))
    devices.say("Pull either trigger. It should stop at a firm wall, then give way.")
    try:
        wait(stop, 10)
    finally:
        devices.library.trigger(triggers.OFF)
    devices.say("Done.")
