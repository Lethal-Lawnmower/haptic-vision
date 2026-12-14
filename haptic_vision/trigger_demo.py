"""Try the adaptive triggers: a bow, a gun and a machine gun.

Taps count the stages (one tap for the first). Each stage ends after a number of
shots, or after a wait. All the adjustable values come from haptics.toml.
"""

import time

import numpy

from . import settings, triggers
from .feel import SAMPLE_RATE, limit
from .live import LiveHaptics
from .textures import rushing_air, struck, swings


def both(signal):
    return numpy.column_stack([signal, signal])


def tap():
    return both(limit(struck([(150, 1.0, 0.03), (260, 0.5, 0.012)], 0.2), 0.8))


def gunshot(random, seconds: float = 0.35, fade: float = 0.055):
    times = numpy.arange(int(seconds * SAMPLE_RATE)) / SAMPLE_RATE
    blast = rushing_air(170 + 0 * times, 90, random) * numpy.exp(-times / fade)
    kick = numpy.sin(2 * numpy.pi * numpy.cumsum(65 + 160 * numpy.exp(-times / 0.015)) / SAMPLE_RATE) * numpy.exp(-times / fade)
    return both(limit((0.6 * blast + 1.4 * kick) * numpy.minimum(1, times[::-1] / 0.02), 1.0))


def bow_release(snap: float = 1.0, swish: float = 1.0):
    """The string snaps and hums, and the arrow swishes away."""
    twang = struck([(210, 1.0, 0.10), (222, 0.7, 0.10), (95, 0.8, 0.03)], 0.5)
    arrow = swings(1, 0.45, 0.0, 0.6)
    out = numpy.zeros((max(len(twang), len(arrow)), 2))
    out[: len(twang)] += both(limit(twang, 0.9)) * snap
    out[: len(arrow)] += arrow * swish
    return out


class Bow:
    name = "bow"

    def __init__(self, random, config):
        first, top = config["start_zone"], config["stiffness"]
        ramp = [round(1 + (top - 1) * (zone - first) / (8 - first)) for zone in range(first, 9)]
        self.effect = triggers.resistance([0] * first + ramp + [top])
        self.full_draw = config["draw_percent"] / 100
        self.drawn, self.sound = False, bow_release(config["snap"], config["swish"])

    def step(self, pull, now):
        """Returns (effect to play or None, whether a shot was completed)."""
        if pull > self.full_draw:
            self.drawn = True
        elif self.drawn and pull < 0.35:
            self.drawn = False
            return self.sound, True
        return None, False


class Gun:
    name = "gun"

    def __init__(self, random, config):
        self.effect = triggers.breaking_point(config["wall_start"], config["wall_end"], config["stiffness"])
        self.fires_at = config["wall_end"] / 10 + 0.12  # just past the wall
        self.rearms_at = config["wall_start"] / 10 - 0.05  # just before it
        self.ready, self.sound = True, gunshot(random) * config["kick"]

    def step(self, pull, now):
        if self.ready and pull > self.fires_at:
            self.ready = False
            return self.sound, True
        if pull < self.rearms_at:
            self.ready = True
        return None, False


class MachineGun:
    name = "machine gun"

    def __init__(self, random, config):
        first, self.rate = config["start_zone"], config["shots_a_second"]
        self.effect = triggers.kickback([0] * first + [config["hammer"]] * (10 - first), self.rate)
        self.fires_at = first / 10 + 0.05
        self.next_shot, self.firing, self.rounds = 0.0, False, 0
        self.sound = gunshot(random, 0.12, 0.022) * config["kick"]

    def step(self, pull, now):
        if pull > self.fires_at:
            if not self.firing:
                self.firing, self.rounds, self.next_shot = True, 0, now
            if now >= self.next_shot:
                self.next_shot += 1 / self.rate
                self.rounds += 1
                return self.sound, False
        elif self.firing and pull < max(0.05, self.fires_at - 0.15):
            self.firing = False
            return None, self.rounds >= 4  # a burst counts once it is let go
        return None, False


STAGES = {"bow": Bow, "gun": Gun, "machine_gun": MachineGun}


def run(path=settings.CONFIG, only=None) -> None:
    config = settings.load(path)  # before touching the controller, so mistakes are reported first
    general = config["general"]
    random = numpy.random.default_rng(31)
    with LiveHaptics() as haptics, triggers.Triggers() as controls:
        time.sleep(0.5)
        for number, section in enumerate(only or STAGES, 1):
            stage = STAGES[section](random, config[section])
            controls.set(triggers.OFF)
            for _ in range(number):
                haptics.play(tap())
                time.sleep(0.3)
            controls.set(stage.effect)
            print(f"{number}: {stage.name}", flush=True)
            shots, deepest, started = 0, 0.0, time.monotonic()
            while shots < general["shots"] and time.monotonic() - started < general["wait_seconds"]:
                haptics.check()
                pulls = controls.wait(0.05)
                if pulls is None:
                    continue
                pull = max(pulls)
                deepest = max(deepest, pull)
                effect, done = stage.step(pull, time.monotonic())
                if effect is not None:
                    haptics.play(effect)
                shots += done
            print(f"   {shots} shots, deepest pull {deepest:.0%}, {time.monotonic() - started:.0f} seconds", flush=True)
            time.sleep(1.0)
