"""Playback through the vibration motors of a PS5 DualSense controller over USB.

Over USB the DualSense is a four-channel sound device. Channels 1 and 2 feed its
speaker and headphone jack; channels 3 and 4 drive the left and right motors. We
synthesise the notes as ordinary audio on channels 3 and 4 and keep 1 and 2 silent.
"""

import json
import subprocess

import numpy

from . import alsa_volume
from .controller import ControllerError
from .music import Note, pitch_to_hz
from .player import NOTE_GAP_SECONDS, Settings, fit_to_range

SAMPLE_RATE = 48000
CHANNEL_POSITIONS = ["FL", "FR", "RL", "RR"]
MOTOR_CHANNELS = {"left": (2,), "right": (3,), "both": (2, 3)}
FADE_SECONDS = 0.005  # avoids clicks at the start and end of each note
TAIL_SECONDS = 0.3  # silence, so the end of the piece is not cut off


def find_sink() -> dict | None:
    """The DualSense's PipeWire output: serial, channel positions and software volumes."""
    try:
        dump = subprocess.run(["pw-dump"], capture_output=True, text=True, check=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    for item in json.loads(dump):
        info = item.get("info") or {}
        props = info.get("props") or {}
        if props.get("media.class") == "Audio/Sink" and "DualSense" in props.get("node.name", ""):
            levels = (info.get("params", {}).get("Props") or [{}])[0]
            return {
                "serial": props["object.serial"],
                "positions": levels.get("channelMap", []),
                "volumes": levels.get("softVolumes", []),
            }
    return None


def synthesise(notes: list[Note], settings: Settings):
    """Mix every note into one mono signal whose loudest peak equals the volume setting."""
    length = int((max(note.end for note in notes) + TAIL_SECONDS) * SAMPLE_RATE) + 1
    mix = numpy.zeros(length)
    for note in notes:
        seconds = note.duration - min(NOTE_GAP_SECONDS, note.duration / 4)
        count = max(1, int(seconds * SAMPLE_RATE))
        hz = fit_to_range(pitch_to_hz(note.pitch + settings.transpose), settings)
        times = numpy.arange(count) / SAMPLE_RATE
        fade = numpy.minimum(1, numpy.minimum(times, times[::-1]) / FADE_SECONDS)
        start = int(note.start * SAMPLE_RATE)
        mix[start : start + count] += (0.5 + 0.5 * note.loudness) * fade * numpy.sin(2 * numpy.pi * hz * times)
    peak = numpy.abs(mix).max()
    return mix * (settings.volume / peak) if peak > 0 else mix


def to_motor_audio(signal, side: str, channel_volumes):
    """Put a signal on the motor channels, undoing the desktop volume for this device.

    A signal with two columns goes to the left and right motors; `side` then has no effect.

    The desktop volume is left unchanged; compensating here makes --volume mean
    the same thing whatever the desktop volume is.
    """
    audio = numpy.zeros((len(signal), len(CHANNEL_POSITIONS)), dtype="<f4")
    if signal.ndim == 2:
        for column, channel in enumerate(MOTOR_CHANNELS["both"]):
            audio[:, channel] = signal[:, column] / channel_volumes[channel]
        return audio
    for channel in MOTOR_CHANNELS[side]:
        audio[:, channel] = signal / channel_volumes[channel]
    return audio


def play(notes: list[Note], settings: Settings, side: str = "both") -> None:
    play_signal(synthesise(notes, settings), side)


def ready_sink() -> dict:
    """The DualSense's output, or a clear error if it cannot be used."""
    sink = find_sink()
    if sink is None:
        raise ControllerError("No PS5 DualSense controller found. Plug it in with a USB-C cable and try again.")
    if sink["positions"] != CHANNEL_POSITIONS:
        raise ControllerError(
            "The DualSense's sound profile does not expose the motors. "
            "Choose the profile named 'Direct' for it in the desktop sound settings."
        )
    if min(sink["volumes"], default=0) <= 0:
        raise ControllerError("The DualSense's volume is zero in the desktop sound settings. Raise it and try again.")
    return sink


def stream_command(sink: dict, latency: str | None = None) -> list[str]:
    properties = {
        "node.dont-fallback": True,  # never divert to the headset if the controller goes away
        "node.dont-reconnect": True,
        "state.restore-props": False,
        "media.name": "Haptic Vision",
    }
    command = ["pw-cat", "--playback", "--raw", "--format", "f32", "--rate", str(SAMPLE_RATE)]
    command += ["--channels", "4", "--channel-map", ",".join(CHANNEL_POSITIONS)]
    command += ["--target", str(sink["serial"]), "--properties", json.dumps(properties), "-"]
    if latency:
        command[1:1] = ["--latency", latency]
    return command


def play_signal(signal, side: str = "both") -> None:
    """Play a 48 kHz signal, mono or left/right (full strength = 1), on the motors."""
    sink = ready_sink()
    audio = to_motor_audio(signal, side, sink["volumes"])
    command = stream_command(sink)
    # Audio goes through a pipe so that playback also stops if this program is killed.
    with alsa_volume.raised():
        process = subprocess.Popen(command, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            _, errors = process.communicate(audio.tobytes())
        except BaseException:
            process.kill()
            process.wait()
            raise
    if process.returncode:
        if find_sink() is None:
            raise ControllerError(
                "The controller was disconnected from USB while playing. Check the cable, plug it back in and try again."
            )
        raise ControllerError(f"Playback stopped early: {errors.decode(errors='replace').strip()}")
