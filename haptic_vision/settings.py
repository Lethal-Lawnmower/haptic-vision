"""Reads haptics.toml: the settings a user can change without touching code."""

import tomllib
from pathlib import Path

from .controller import ControllerError

CONFIG = Path(__file__).resolve().parent.parent / "haptics.toml"

# name: (normal value, lowest, highest). Whole-number settings have whole normal values.
ALLOWED = {
    "general": {"shots": (5, 1, 50), "wait_seconds": (90, 5, 600)},
    "bow": {
        "stiffness": (8, 1, 8), "start_zone": (1, 0, 7), "draw_percent": (75, 40, 95),
        "snap": (1.0, 0, 1), "swish": (1.0, 0, 1),
    },
    "gun": {"wall_start": (3, 2, 7), "wall_end": (6, 3, 8), "stiffness": (8, 1, 8), "kick": (1.0, 0, 1)},
    "machine_gun": {"start_zone": (3, 1, 8), "hammer": (8, 1, 8), "shots_a_second": (11, 2, 30), "kick": (1.0, 0, 1)},
    "finder": {
        "beacons": (5, 1, 50), "width_degrees": (8, 2, 40), "spread_degrees": (60, 25, 170),
        "slowest_pulses": (2.0, 0.5, 10), "fastest_pulses": (12.0, 2, 20), "strength": (1.0, 0.1, 1),
        "wait_seconds": (90, 5, 600),
    },
    "bejeweled": {"cursor": (0.6, 0, 1), "explosion": (1.0, 0, 1), "stacking": (0.8, 0, 1)},
}  # fmt: skip


def load(path: Path = CONFIG) -> dict[str, dict]:
    """The settings in haptics.toml."""
    settings = read(path, ALLOWED)
    if settings["gun"]["wall_end"] <= settings["gun"]["wall_start"]:
        raise ControllerError(f"{path.name}: [gun] wall_end must be higher than wall_start.")
    return settings


def read(path: Path, allowed: dict[str, dict]) -> dict[str, dict]:
    """Every allowed setting, with normal values where the file says nothing. Errors name the line to fix."""
    given = {}
    if path.exists():
        try:
            given = tomllib.loads(path.read_text())
        except tomllib.TOMLDecodeError as error:
            raise ControllerError(f"{path.name} has a typing mistake: {error}") from error
    for section in given:
        if section not in allowed or not isinstance(given[section], dict):
            raise ControllerError(f"{path.name}: unknown section '{section}'. Use: {', '.join(allowed)}.")
    settings = {}
    for section, options in allowed.items():
        chosen = given.get(section, {})
        for name in chosen:
            if name not in options:
                raise ControllerError(f"{path.name}: [{section}] has no setting '{name}'. Use: {', '.join(options)}.")
        settings[section] = {
            name: _checked(path, section, name, chosen.get(name, normal), normal, low, high)
            for name, (normal, low, high) in options.items()
        }
    return settings


def _checked(path, section, name, value, normal, low, high):
    whole = isinstance(normal, int)
    right_kind = isinstance(value, int if whole else (int, float)) and not isinstance(value, bool)
    if not right_kind or not low <= value <= high:
        kind = "a whole number" if whole else "a number"
        raise ControllerError(f"{path.name}: [{section}] {name} must be {kind} from {low} to {high}, not {value!r}.")
    return value
