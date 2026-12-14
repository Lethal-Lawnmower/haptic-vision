"""Temporarily raise the DualSense's own playback volume.

The controller has a hardware volume that can be left at zero. The desktop does
not manage it in the profile we need, so we set it while playing and put the old
value back afterwards.
"""

import contextlib
import ctypes

CARD = b"hw:Controller"  # ALSA's name for the DualSense
CONTROL = b"PCM Playback Volume"
INTERFACE_MIXER = 2
FULL = 100


@contextlib.contextmanager
def raised():
    """Play with the controller's volume at full. Does nothing if it cannot be set."""
    try:
        alsa = ctypes.CDLL("libasound.so.2")
    except OSError:
        yield False
        return
    alsa.snd_ctl_elem_value_get_integer.restype = ctypes.c_long
    alsa.snd_ctl_elem_value_set_integer.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_long]
    card, value = ctypes.c_void_p(), ctypes.c_void_p()
    if alsa.snd_ctl_open(ctypes.byref(card), CARD, 0) < 0:
        yield False
        return
    try:
        alsa.snd_ctl_elem_value_malloc(ctypes.byref(value))
        alsa.snd_ctl_elem_value_set_interface(value, INTERFACE_MIXER)
        alsa.snd_ctl_elem_value_set_name(value, CONTROL)
        if alsa.snd_ctl_elem_read(card, value) < 0:
            yield False
            return
        previous = alsa.snd_ctl_elem_value_get_integer(value, 0)
        alsa.snd_ctl_elem_value_set_integer(value, 0, FULL)
        changed = alsa.snd_ctl_elem_write(card, value) >= 0
        try:
            yield changed
        finally:
            alsa.snd_ctl_elem_value_set_integer(value, 0, previous)
            alsa.snd_ctl_elem_write(card, value)
    finally:
        if value:
            alsa.snd_ctl_elem_value_free(value)
        alsa.snd_ctl_close(card)
