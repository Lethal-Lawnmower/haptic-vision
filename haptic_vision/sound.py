"""Sound files (MP3, OGG, WAV and so on) as motor input.

The DualSense motors take the sound itself. The Switch 2 motors only take tones,
so for them the sound is imitated by following its four strongest frequencies.
"""

import shutil
import subprocess

import numpy

from . import player, protocol
from .controller import ControllerError

SAMPLE_RATE = 48000
EXTENSIONS = (".mp3", ".ogg", ".oga", ".opus", ".wav", ".flac", ".m4a")
WINDOW = 2048  # about 43 ms of sound is examined for each 4 ms motor sample
FFT_SIZE = 8192
QUIETEST = 0.05  # tones weaker than this, relative to the loudest, are left out


def load(path, seconds: float | None = None, transpose: float = 0.0, keep_speed: bool = False, boost: float = 1.0):
    """Decode a sound file to a mono signal with a peak of 1.

    Transposing works like changing tape speed (lower also means slower) unless
    keep_speed is set. Boost above 1 raises quiet moments by up to that many times.
    """
    if shutil.which("ffmpeg") is None and not (transpose and keep_speed):
        signal = load_without_ffmpeg(path, seconds)
    else:
        signal = load_with_ffmpeg(path, seconds, transpose, keep_speed)
    peak = numpy.abs(signal).max() if len(signal) else 0
    if peak == 0:
        raise ControllerError(f"{path.name} contains no sound.")
    if transpose and not keep_speed:
        ratio = 2 ** (transpose / 12)
        positions = numpy.arange(0, len(signal) - 1, ratio)
        signal = numpy.interp(positions, numpy.arange(len(signal)), signal)
    signal = signal / peak
    if boost > 1:
        signal = even_out(signal, boost)
    return signal


def load_without_ffmpeg(path, seconds: float | None):
    """For computers without ffmpeg, such as Windows: libsndfile reads WAV, FLAC, OGG, Opus and MP3, not M4A."""
    try:
        import soundfile
    except ImportError as error:
        raise ControllerError("Playing sound files needs ffmpeg or the soundfile package; neither is installed.") from error
    try:
        with soundfile.SoundFile(str(path)) as file:
            frames = -1 if seconds is None else int(seconds * file.samplerate)
            data, rate = file.read(frames, dtype="float32", always_2d=True), file.samplerate
    except (RuntimeError, OSError) as error:  # soundfile reports unreadable files as RuntimeError
        raise ControllerError(f"Could not read {path.name}: {error}") from error
    mono = data.mean(axis=1).astype(float)
    if rate != SAMPLE_RATE and len(mono):
        mono = numpy.interp(numpy.arange(0, len(mono), rate / SAMPLE_RATE), numpy.arange(len(mono)), mono)
    return mono


def load_with_ffmpeg(path, seconds: float | None, transpose: float, keep_speed: bool):
    command = ["ffmpeg", "-v", "error", "-nostdin"]
    if seconds is not None:
        command += ["-t", str(seconds)]
    command += ["-i", str(path)]
    ratio = 2 ** (transpose / 12)
    if transpose and keep_speed:
        command += ["-af", f"aresample={SAMPLE_RATE},rubberband=pitch={ratio:.6f}:formant=shifted"]
    command += ["-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "f32le", "-"]
    try:
        result = subprocess.run(command, capture_output=True)
    except FileNotFoundError as error:
        raise ControllerError("Playing sound files needs ffmpeg, which is not installed.") from error
    if result.returncode:
        raise ControllerError(f"Could not read {path.name}: {result.stderr.decode(errors='replace').strip()}")
    return numpy.frombuffer(result.stdout, dtype="<f4").astype(float)


def even_out(signal, most: float):
    """Raise quiet moments towards full level, up to `most` times, without clipping.

    The gain follows the loudness over a few hundredths of a second rather than
    reshaping each wave, so a voice keeps its character instead of buzzing.
    """
    block = SAMPLE_RATE // 200  # 5 ms
    count = -(-len(signal) // block)
    peaks = numpy.abs(numpy.pad(signal, (0, count * block - len(signal)))).reshape(count, block).max(axis=1)
    # Loudest peak in the surrounding 35 ms, then smoothed, so gain never lags a sudden shout.
    nearby = numpy.lib.stride_tricks.sliding_window_view(numpy.pad(peaks, 3, mode="edge"), 7).max(axis=1)
    smooth = numpy.convolve(numpy.pad(nearby, 2, mode="edge"), numpy.ones(5) / 5, mode="valid")
    gain = numpy.minimum(most, 1 / numpy.maximum(smooth, 1e-6))
    centres = (numpy.arange(count) + 0.5) * block
    louder = signal * numpy.interp(numpy.arange(len(signal)), centres, gain)
    return louder / numpy.abs(louder).max()


def strongest_tones(signal, settings: player.Settings) -> list[list[tuple[float, float]]]:
    """For every 4 ms: up to four (frequency, strength 0-1) pairs, lowest frequency first."""
    hop = int(protocol.SAMPLE_PERIOD_SECONDS * SAMPLE_RATE)
    padded = numpy.pad(signal, WINDOW // 2)
    window = numpy.hanning(WINDOW)
    hz = numpy.fft.rfftfreq(FFT_SIZE, 1 / SAMPLE_RATE)
    usable = (hz >= settings.min_hz) & (hz <= settings.max_hz)
    tones = []
    for start in range(0, len(signal), hop):
        spectrum = numpy.abs(numpy.fft.rfft(padded[start : start + WINDOW] * window, FFT_SIZE))
        peaks = numpy.zeros(len(spectrum), dtype=bool)
        peaks[1:-1] = (spectrum[1:-1] > spectrum[:-2]) & (spectrum[1:-1] >= spectrum[2:])
        candidates = numpy.flatnonzero(peaks & usable)
        best = candidates[numpy.argsort(spectrum[candidates])[-len(player.SPLIT_VOICES) :]]
        tones.append([(float(hz[i]), float(spectrum[i])) for i in sorted(best)])
    loudest = max((strength for moment in tones for _, strength in moment), default=0) or 1
    return [[(f, s / loudest) for f, s in moment if s / loudest >= QUIETEST] for moment in tones]


def to_tone_frames(signal, settings: player.Settings) -> list[player.Frame]:
    """Switch 2 version of a sound: one rumble frame per 4 ms."""
    frames = []
    for moment in strongest_tones(signal, settings):
        bands = [[(code, 0) for code in player.REST_CODES] for _ in (player.LEFT, player.RIGHT)]
        for (hz, strength), (sides, band) in zip(moment, player.SPLIT_VOICES):
            amplitude = round(strength * settings.volume * protocol.AMPLITUDE_HARD_LIMIT)
            for side in sides:
                bands[side][band] = (protocol.hz_to_code(hz), amplitude)
        frames.append(player.frames_from_bands(bands))
    return frames
