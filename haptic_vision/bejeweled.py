"""Bejeweled 3 in your hands: plays the board events that Bejeweled 3 Access sends.

The mod sends short text messages to this computer only; docs/bejeweled.md lists them.
The explosions and landings are the ones from idea 42.
"""

import socket
import time

import numpy

from . import settings
from .controller import ControllerError
from .ideas.base import click, failure, joined, layered, place, tap, unclick
from .ideas.gems import Gems, gem_touch
from .live import LiveHaptics

PORT = 47803
COLUMNS = ROWS = 8
FLAME, HYPERCUBE, STAR = 0x1, 0x2, 0x4
MOST_WAITING = 1.5  # seconds of vibration allowed to pile up before small effects are dropped


def side(column: float) -> float:
    return min(1.0, max(0.0, column / (COLUMNS - 1)))


class Translator:
    """Turns one message into one effect (or None). Knows nothing about sockets or controllers."""

    def __init__(self, config: dict, random):
        self.config, self.random = config, random
        normal = {name: entry[0] for name, entry in Gems.settings.items()}
        self.gems = Gems(normal | {"columns": COLUMNS, "rows": ROWS, "explosion": 1.0}, random)
        self.gems.width, self.gems.height = COLUMNS, ROWS

    def effect(self, message: str):
        name, *values = message.split()
        make = getattr(self, f"_{name}", None)
        if make is None:
            return None
        return make(*map(float, values))

    def _board(self, opened):
        return None

    def _cursor(self, column, row, colour, flags):
        """The gem under the cursor; a special one has a shimmer after it."""
        where, flags = side(column), int(flags)
        if colour < 0:
            touch = joined(*(tap(hz, 0.006, 0.8, where)[:1400] for hz in (150, 200, 250, 300)))  # hypercube: a quick run up
        elif colour == 6:
            touch = joined(tap(250, 0.02, 0.8, where), tap(90, 0.02, 0.8, where))  # a seventh gem: high then low
        else:
            touch = gem_touch(int(colour), where)
        if flags & (FLAME | STAR):
            touch = joined(touch, *(tap(330, 0.004, strength, where)[:1300] for strength in (0.6, 0.45, 0.3)))
        return touch * self.config["cursor"]

    def _select(self, column, on):
        felt = click(0.8)[0] if on else unclick(0.8)[0]
        return place(felt[:, 0], side(column), 0.8 if on else 0.4) * self.config["cursor"]

    def _clear(self, count, column, chain):
        cells = {(column, number) for number in range(int(min(count, 10)))}
        return self.gems.explosion(cells, int(chain) - 1)[0] * self.config["explosion"]

    def _boom(self, column, row, flags):
        """A special gem going off: deeper and longer than a plain match."""
        where, flags = side(column), int(flags)
        blast = layered(tap(58, 0.16, 1.0), tap(95, 0.09, 0.8, where))
        if flags & HYPERCUBE:
            zaps = [tap(float(self.random.uniform(200, 330)), 0.005, 0.8, float(self.random.random()))[:1900] for _ in range(12)]
            blast = layered(blast, joined(*zaps))
        elif flags & STAR:  # lightning running out to both sides
            run = [layered(tap(280, 0.005, 0.8, max(0.0, where - n / 6)), tap(280, 0.005, 0.8, min(1.0, where + n / 6)))[:2000] for n in range(6)]
            blast = layered(blast, joined(*run))
        return numpy.tanh(1.2 * blast) * self.config["explosion"]

    def _special(self, column, row, flags):
        rise = joined(*(tap(hz, 0.02, 0.8, side(column))[:3000] for hz in (150, 200, 270)))
        return rise * self.config["explosion"]

    def _land(self, column, row, speed):
        """Higher in the stack is a higher note; a longer fall lands harder."""
        height = (ROWS - 1 - row) / (ROWS - 1)
        strength = min(1.0, 0.4 + speed / 30)
        return tap(80 + 190 * height, 0.014, strength, side(column)) * self.config["stacking"]

    def _badswap(self, column):
        return failure(0.6)[0] * self.config["cursor"]


def listen(port: int = PORT) -> socket.socket:
    """Only messages from this computer can arrive here."""
    channel = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        channel.bind(("127.0.0.1", port))
    except OSError as error:
        channel.close()
        raise ControllerError("Haptic Vision is already listening for Bejeweled in another window.") from error
    return channel


def run(path=settings.CONFIG, seconds: float | None = None) -> None:
    translator = Translator(settings.load(path)["bejeweled"], numpy.random.default_rng())
    channel = listen()
    channel.settimeout(0.5)
    with channel, LiveHaptics() as haptics:
        haptics.soften = True  # a whole board can land at once
        print("Ready. Waiting for Bejeweled 3. Press Control+C to stop.", flush=True)
        began, heard = time.monotonic(), False
        while seconds is None or time.monotonic() - began < seconds:
            haptics.check()
            try:
                message = channel.recv(200).decode("ascii", "replace")
            except TimeoutError:
                continue
            if not heard or message.startswith("board"):
                heard = True
                print("Board closed." if message == "board 0" else "Connected to the board.", flush=True)
            try:
                effect = translator.effect(message)
            except (ValueError, TypeError):
                print(f"Not understood: {message[:60]}", flush=True)
                continue
            if effect is not None and (haptics.waiting() < MOST_WAITING or message.startswith(("clear", "boom"))):
                haptics.play(effect)
