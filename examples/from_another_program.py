"""Lets any program play haptics: it writes one line per event, this plays it at once.

Run from the project folder:  .venv/bin/python examples/from_another_program.py
Then send lines such as:      land 0.2 0.8
Each line is an event name, a side (0 left to 1 right) and a strength (0 to 1).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from haptic_vision.ideas.base import click, clunk, place, tap  # noqa: E402
from haptic_vision.live import LiveHaptics  # noqa: E402
from haptic_vision.textures import struck  # noqa: E402

# Your events. Each takes (side, strength) and returns an effect with left and right columns.
EVENTS = {
    "land": lambda side, strength: tap(160, 0.014, strength, side),
    "explode": lambda side, strength: place(struck([(88, 1.0, 0.06), (260, 0.6, 0.02)], 0.4), side, strength),
    "lock": lambda side, strength: click(strength)[0],
    "wall": lambda side, strength: clunk(strength, side)[0],
}


def effect_for(line: str):
    name, side, strength = line.split()
    side, strength = (min(1.0, max(0.0, float(value))) for value in (side, strength))
    return EVENTS[name](side, strength)


def main() -> None:
    with LiveHaptics() as haptics:
        print("ready", flush=True)
        for line in sys.stdin:
            haptics.check()
            try:
                haptics.play(effect_for(line))
            except (KeyError, ValueError):
                print(f"not understood: {line.strip()}", file=sys.stderr, flush=True)


if __name__ == "__main__":
    main()
