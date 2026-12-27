"""Find hidden beacons by turning the controller: gyroscope, motors and triggers together.

The motors say which way to turn (the side that pulses) and how far (faster is
closer). The trigger says whether you are on target: it is locked stiff until you
are, then becomes a gun trigger that can be pulled through.
"""

import time

import numpy

from . import settings, triggers
from .feel import SAMPLE_RATE, limit
from .live import LiveHaptics
from .motion import Heading
from .textures import sides, struck
from .trigger_demo import both, gunshot, tap

LOCKED = triggers.resistance([8] * 10)
OPEN = triggers.breaking_point(2, 4, 4)
FIRES_AT, REARMS_AT = 0.55, 0.15


def pulse(strength: float):
    return limit(struck([(180, 1.0, 0.018), (300, 0.5, 0.008)], 0.12), strength)


def on_target_beat(strength: float):
    """A low double beat in both hands: clearly not one of the searching pulses."""
    beat = struck([(85, 1.0, 0.035), (170, 0.4, 0.015)], 0.16)
    return both(limit(numpy.concatenate([beat[: int(0.11 * SAMPLE_RATE)], 0.8 * beat]), strength))


def found_chime():
    """The shot's reward: three quick rising notes."""
    notes = [struck([(hz, 1.0, 0.05), (2 * hz, 0.4, 0.03)], 0.14) for hz in (165, 208, 247)]
    return both(limit(numpy.concatenate([numpy.zeros(int(0.22 * SAMPLE_RATE)), *notes]), 0.9))


class Finder:
    """The rules of the search, separate from the controller so they can be tested."""

    def __init__(self, config, random):
        self.config, self.random = config, random
        self.target, self.on_target, self.ready = 0.0, False, True
        self.found, self.next_pulse = 0, 0.0
        self.placed = 0.0
        self.log = []
        self._shot = gunshot(random)
        self._beat = on_target_beat(config["strength"])
        self._chime = found_chime()

    def place(self, heading: float, now: float) -> None:
        """Hide a beacon to one side, always within comfortable reach of the starting direction."""
        reach = self.config["spread_degrees"]
        nearest = max(20.0, 2.0 * self.config["width_degrees"])
        choices = [angle for angle in self.random.uniform(-reach, reach, 200) if abs(angle - heading) >= nearest]
        self.target = float(choices[0]) if choices else (-reach if heading > 0 else reach)
        self.on_target, self.ready = False, False  # the trigger must be let go before the next shot
        self.placed, self.start_gap, self.crossings = now, self.target - heading, 0

    def step_reports(self, heading: float, reports: list[bytes], now: float):
        """Treat the CLI batch as sampled at poll completion."""
        if not reports:
            return None, None
        # A partial pull can hide an earlier release or squeeze in the same batch.
        # During active play keep using only the newest reading, as before.
        if now < self.placed:
            for report in reports:
                self._waiting_pull(max(report[5], report[6]) / 255)
            return None, None
        last = reports[-1]
        return self.step(heading, max(last[5], last[6]) / 255, now)

    def _waiting_pull(self, pull: float) -> None:
        if pull < REARMS_AT:
            self.ready = True
        elif pull > FIRES_AT:
            self.ready = False

    def step(self, heading: float, pull: float, now: float):
        """Returns (haptics to play or None, trigger effect to set or None)."""
        if now < self.placed:
            self._waiting_pull(pull)
            return None, None
        gap = self.target - heading
        half = self.config["width_degrees"] / 2
        was_on = self.on_target
        # A little slack on the way out, so a hand tremor does not flicker the lock.
        self.on_target = abs(gap) <= (half * 1.4 if was_on else half)
        lock = None
        if self.on_target != was_on:
            self.crossings += self.on_target
            self.next_pulse = now
            lock = OPEN if self.on_target else LOCKED
        if pull < REARMS_AT:
            self.ready = True
        elif self.ready and self.on_target and pull > FIRES_AT:
            self.found += 1
            self.log.append((self.start_gap, now - self.placed, self.crossings))
            self.ready = False
            return numpy.concatenate([self._shot, self._chime]), LOCKED
        if now < self.next_pulse:
            return None, lock
        if self.on_target:
            self.next_pulse = now + 0.45
            return self._beat, lock
        near = 1 - min(1.0, (abs(gap) - half) / 60.0)  # 0 far, 1 at the edge
        slow, fast = self.config["slowest_pulses"], self.config["fastest_pulses"]
        self.next_pulse = now + 1 / (slow + (fast - slow) * near**1.5)
        where = 1.0 if gap > 0 else 0.0
        return pulse(self.config["strength"] * (0.6 + 0.4 * near))[:, None] * sides(numpy.array([where])), lock


def run(path=settings.CONFIG) -> None:
    config = settings.load(path)["finder"]
    finder = Finder(config, numpy.random.default_rng())
    with LiveHaptics() as haptics, triggers.Triggers() as controls:
        heading = Heading(controls.calibration())
        controls.set(triggers.OFF)
        time.sleep(0.5)
        haptics.play(tap())
        print("Hold the controller still, pointing forward.", flush=True)
        started = time.monotonic()
        while not heading.settled:
            haptics.check()
            for report in controls.reports(0.05):
                heading.update(report)
            if time.monotonic() - started > config["wait_seconds"]:
                print("It was never held still, so the search did not start.")
                return
        heading.degrees = 0.0
        controls.set(LOCKED)
        haptics.play(numpy.concatenate([tap(), tap()]))
        print("Go.", flush=True)
        finder.place(0.0, time.monotonic() + 0.8)
        finder.next_pulse = time.monotonic() + 0.8
        while finder.found < config["beacons"]:
            haptics.check()
            reports = controls.reports(0.05)
            for report in reports:
                heading.update(report)
            now = time.monotonic()
            if now - finder.placed > config["wait_seconds"]:
                print(f"Stopped waiting. {finder.found} found.")
                return
            before = finder.found
            effect, lock = finder.step_reports(heading.degrees, reports, now)
            if lock is not None:
                controls.set(lock)
            if effect is not None:
                haptics.play(effect)
            if finder.found > before:
                gap, took, crossings = finder.log[-1]
                side = "right" if gap > 0 else "left"
                print(f"{finder.found}: {abs(gap):.0f} degrees {side}, {took:.1f} s, reached it {crossings} time(s)", flush=True)
                if finder.found < config["beacons"]:
                    finder.place(heading.degrees, now + 1.1)
                    finder.next_pulse = now + 1.1
        time.sleep(1.0)
        print("All found.")
