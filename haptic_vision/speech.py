"""Speaks a line through Prism, which uses the screen reader or Speech Dispatcher. Optional: without Prism nothing is said.

Prism (https://github.com/ethindp/prism, MPL 2.0) is not included in the source. Point HAPTIC_VISION_PRISM at its
libprism.so (prism.dll on Windows), put it at ~/.local/share/haptic-vision/, or next to the tester app.
"""

import ctypes
import os
import sys
import time
from pathlib import Path

from .controller import ControllerError

NAME = "prism.dll" if sys.platform == "win32" else "libprism.so"
NORMAL = Path.home() / ".local/share/haptic-vision" / NAME
BUNDLED = Path(getattr(sys, "_MEIPASS", "")) / NAME  # inside the tester app


def find() -> Path:
    if os.environ.get("HAPTIC_VISION_PRISM"):
        return Path(os.environ["HAPTIC_VISION_PRISM"])
    return BUNDLED if hasattr(sys, "_MEIPASS") and BUNDLED.exists() else NORMAL


class Speech:
    def __init__(self):
        path = find()
        try:
            self._prism = prism = ctypes.CDLL(str(path))
        except OSError as error:
            raise ControllerError(f"Speech needs Prism, which could not be loaded: {error}") from error
        for name, gives, takes in (
            ("init", ctypes.c_void_p, [ctypes.c_void_p]),
            ("shutdown", None, [ctypes.c_void_p]),
            ("registry_acquire_best", ctypes.c_void_p, [ctypes.c_void_p]),
            ("backend_free", None, [ctypes.c_void_p]),
            ("backend_name", ctypes.c_char_p, [ctypes.c_void_p]),
            ("backend_speak", ctypes.c_int, [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_bool]),
        ):
            function = getattr(prism, "prism_" + name)
            function.restype, function.argtypes = gives, takes
        self._context = prism.prism_init(None)
        self._backend = prism.prism_registry_acquire_best(self._context) if self._context else None
        if not self._backend:
            raise ControllerError("Prism found no screen reader or speech service to speak through.")
        self.name = prism.prism_backend_name(self._backend).decode()

    def say(self, text: str, wait: bool = False) -> bool:
        """Interrupts what was being said. `wait` allows roughly the time it takes to say it."""
        spoken = self._prism.prism_backend_speak(self._backend, text.encode(), True) == 0
        if wait and spoken:
            time.sleep(0.8 + len(text) / 15)
        return spoken
