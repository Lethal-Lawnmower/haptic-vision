"""Which controller plays the detailed haptics: a DualSense, or a 2026 Steam Controller."""

from . import dualsense, steam_controller
from .controller import ControllerError

chosen = "auto"  # or "dualsense" or "steam"; set by the command line


def find() -> str | None:
    """The controller to use, or None if there is none. Asks for a choice if both are connected."""
    found = [name for name, there in (("dualsense", dualsense.find_sink), ("steam", steam_controller.find_path)) if there()]
    if chosen != "auto":
        return chosen if chosen in found else None
    if len(found) > 1:
        raise ControllerError("Two controllers are connected. Add --controller dualsense or --controller steam.")
    return found[0] if found else None


def require() -> str:
    name = find()
    if name is None:
        wanted = {"dualsense": "PS5 DualSense controller", "steam": "Steam Controller (2026)"}
        wanted = wanted.get(chosen, "PS5 DualSense or Steam Controller (2026)")
        raise ControllerError(f"No {wanted} found. Plug it in with a USB-C cable and try again.")
    return name


def play_signal(signal, side: str = "both") -> None:
    player = steam_controller if require() == "steam" else dualsense
    player.play_signal(signal, side)


def play(notes, settings, side: str = "both") -> None:
    play_signal(dualsense.synthesise(notes, settings), side)
