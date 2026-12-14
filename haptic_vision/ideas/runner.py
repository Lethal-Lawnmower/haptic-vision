"""Plays an idea on a real DualSense: reads the controller, sends what the idea asks for."""

import contextlib
import math
import time
from pathlib import Path

import numpy

from .. import settings, triggers
from ..live import LiveHaptics, LiveSound
from ..motion import Heading
from . import IDEAS
from .base import Out, Player, tap

CONFIG = settings.CONFIG.with_name("ideas.toml")
GENERAL = {
    "haptics": (1.0, 0.1, 1, "strength of everything in your hands"),
    "sound": (0.5, 0, 1, "loudness in the headset; 0 is off"),
    "wait_seconds": (180, 10, 3600, "each idea stops by itself after this long"),
}
BUTTONS = ((8, 0x10, "square"), (8, 0x20, "cross"), (8, 0x40, "circle"), (8, 0x80, "triangle"), (9, 0x20, "options"))
DPAD = (("up",), ("up", "right"), ("right",), ("right", "down"), ("down",), ("down", "left"), ("left",), ("left", "up"))


def described() -> dict[str, dict]:
    """Every section of ideas.toml with its settings, including what each one does."""
    return {"general": GENERAL, **{idea.name: idea.settings for idea in IDEAS if idea.settings}}


def load_config(path: Path = CONFIG) -> dict[str, dict]:
    allowed = {section: {name: entry[:3] for name, entry in options.items()} for section, options in described().items()}
    return settings.read(path, allowed)


def normal_file() -> str:
    """The text of ideas.toml with every setting at its normal value."""
    lines = [
        "# Settings for the numbered ideas. Change a number, save, then run for example: ./haptic-vision idea 1",
        "# Lines starting with # are notes. Delete a line to go back to its normal value.",
    ]
    names = {idea.name: idea for idea in IDEAS}
    for section, options in described().items():
        lines += ["", f"[{section}]"]
        if section in names:
            lines.append(f"# Idea {names[section].number}. {names[section].summary}")
        lines += [f"{name} = {normal}  # {words}, {low} to {high}" for name, (normal, low, high, words) in options.items()]
    return "\n".join(lines) + "\n"


def buttons_in(report: bytes) -> frozenset:
    held = {name for place, bit, name in BUTTONS if report[place] & bit}
    direction = report[8] & 0x0F
    return frozenset(held.union(DPAD[direction] if direction < 8 else ()))


class Watcher:
    """Turns raw input reports into a Player, once per pass of the main loop."""

    def __init__(self, heading: Heading):
        self.heading = heading
        self.held: frozenset = frozenset()
        self.last = None

    def look(self, reports, now: float) -> Player:
        pressed: set = set()
        for report in reports:
            self.heading.update(report)
            held = buttons_in(report)
            pressed |= held - self.held  # caught even if it was let go again within this pass
            self.held = held
        newest = reports[-1]
        step = 0.0 if self.last is None else min(0.05, now - self.last)
        self.last = now
        across, forward = (newest[1] - 128) / 127, (128 - newest[2]) / 127
        if math.hypot(across, forward) < 0.15:
            across = forward = 0.0
        return Player(
            now=now, step=step, heading=self.heading.degrees, nose=self.heading.nose_up, lean=self.heading.lean_right,
            turn_speed=self.heading.turn_speed, nose_speed=self.heading.nose_speed,
            left=newest[5] / 255, right=newest[6] / 255, stick=(across, forward), buttons=self.held, pressed=frozenset(pressed),
        )  # fmt: skip


class Louder:
    """Applies the strength setting to the continuous tone."""

    def __init__(self, voice, gain: float):
        self.voice, self.gain = voice, gain

    def block(self, count: int):
        return self.voice.block(count) * self.gain


def settle(heading: Heading, controls, haptics, seconds: float) -> bool:
    """Wait until the controller has been held still once, so drift can be removed."""
    began = time.monotonic()
    while not heading.settled:
        haptics.check()
        for report in controls.reports(0.05):
            heading.update(report)
        if time.monotonic() - began > seconds:
            return False
    return True


def run(kind, path: Path = CONFIG, options: dict | None = None, speech=None) -> None:
    config = load_config(path)  # before touching the controller, so mistakes are reported first
    general = config["general"]
    idea = kind(config.get(kind.name, {}), numpy.random.default_rng(), options)
    print(f"{kind.number}, {kind.name}: {kind.summary}\n{kind.how}", flush=True)
    if speech:
        speech.say(f"{kind.name}. {kind.how} Hold still for a moment to start.", wait=True)
    sound = LiveSound(general["sound"]) if general["sound"] else contextlib.nullcontext()
    with LiveHaptics() as haptics, sound as heard, triggers.Triggers() as controls:
        controls.set(triggers.OFF)
        heading = Heading(controls.calibration())
        out = Out()
        print("Hold the controller still for a moment.", flush=True)
        if not settle(heading, controls, haptics, 60):
            print("It was never held still, so nothing started.")
            return
        heading.degrees = 0.0
        haptics.play(numpy.concatenate([tap(), tap()]) * general["haptics"])
        print("Go. The options button stops it.", flush=True)
        time.sleep(0.5)
        haptics.voice = Louder(out.hum, general["haptics"])
        if heard is not None:
            heard.voice = out.hum_heard
        watcher, started, began = Watcher(heading), False, time.monotonic()
        while True:
            haptics.check()
            reports = controls.reports(0.05)
            now = time.monotonic()
            if now - began > general["wait_seconds"]:
                print("Time is up.")
                break
            if not reports:
                continue
            player = watcher.look(reports, now)
            if not started:
                idea.begin(player, out)
                started, finished = True, False
            else:
                finished = idea.step(player, out)
            if speech and out.notes:
                speech.say(". ".join(out.notes))
            deliver(out, haptics, heard, controls, general["haptics"])
            if finished or "options" in player.pressed:
                break
        out.drone(100, 0)
        time.sleep(1.2)  # let the last effect ring out
    print("Done.")


def deliver(out: Out, haptics, heard, controls, strength: float) -> None:
    for effect in out.felt:
        haptics.play(effect, strength)
    if heard is not None:
        for effect in out.heard:
            heard.play(effect)
    if out.effect is not None:
        controls.set(out.effect)
    for line in out.notes:
        print(line, flush=True)
    out.felt, out.heard, out.notes, out.effect = [], [], [], None
