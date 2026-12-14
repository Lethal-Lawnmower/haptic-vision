"""Which way the DualSense is turned, from its gyroscope and accelerometer.

Turning is measured around true vertical, found from gravity, so it works however
the controller is tilted in the hands. Turning right is positive. There is no
compass: directions are relative to where the controller was when tracking began.
"""

import math
import struct

import numpy

TICKS_A_SECOND = 3_000_000
ACCEL_PER_G = 8192.0
STILL_DEGREES = 3.0  # slower than this, for a while, counts as held still
STILL_REPORTS = 60  # about a quarter of a second


class Heading:
    """Feed it every input report; read `degrees`."""

    def __init__(self, calibration: bytes):
        values = struct.unpack_from("<17h", calibration, 1)
        spans = [values[3 + 2 * axis] - values[4 + 2 * axis] for axis in range(3)]
        if not all(spans):
            raise ValueError("the controller's motion calibration is empty")
        self._scale = numpy.array([(values[9] + values[10]) / span for span in spans])  # degrees a second per step
        self._rest = numpy.zeros(3)
        self._up = None
        self._last_tick = None
        self._recent: list = []
        self.degrees = 0.0
        self._tilt = None  # like _up, but also follows the gyroscope, so fast tilts show at once
        self.turn_speed = 0.0  # degrees a second, right positive
        self.nose_speed = 0.0  # degrees a second, front rising positive
        self.settled = False  # true once it has been held still, so drift is known

    @property
    def nose_up(self) -> float:
        """Degrees the front edge is raised (negative: lowered). Corrected by gravity, so it never drifts."""
        return 0.0 if self._tilt is None else math.degrees(math.atan2(-self._tilt[2], math.hypot(self._tilt[0], self._tilt[1])))

    @property
    def lean_right(self) -> float:
        """Degrees the right grip is lowered (negative: the left one is)."""
        return 0.0 if self._tilt is None else math.degrees(math.atan2(-self._tilt[0], math.hypot(self._tilt[1], self._tilt[2])))

    def update(self, report: bytes) -> None:
        motion = struct.unpack_from("<6h", report, 16)
        tick = struct.unpack_from("<I", report, 28)[0]
        turning = numpy.array(motion[:3]) * self._scale
        gravity = numpy.array(motion[3:]) / ACCEL_PER_G
        seconds = 0.0 if self._last_tick is None else ((tick - self._last_tick) % 2**32) / TICKS_A_SECOND
        self._last_tick = tick
        if seconds > 0.1:  # a gap: do not guess what happened in it
            seconds = 0.0
        self._up = gravity if self._up is None else self._up + 0.02 * (gravity - self._up)
        self._learn_rest(turning)
        self._follow_tilt(turning - self._rest, gravity, seconds)
        size = numpy.linalg.norm(self._up)
        if size > 0.5:
            # Positive is anticlockwise seen from above, which is a turn to the left.
            speed = -float((turning - self._rest) @ self._up / size)
            self.degrees += speed * seconds
            self.turn_speed += 0.2 * (speed - self.turn_speed)  # smoothed over about 20 ms

    def _follow_tilt(self, turning, gravity, seconds: float) -> None:
        if self._tilt is None:
            self._tilt = gravity
        # "Up" stays put in the room, so seen from the controller it turns the other way.
        self._tilt = self._tilt - numpy.cross(numpy.radians(turning), self._tilt) * seconds
        self._tilt = self._tilt + 0.01 * (gravity - self._tilt)
        self.nose_speed += 0.2 * (float(turning[0]) - self.nose_speed)

    def _learn_rest(self, turning) -> None:
        self._recent.append(turning)
        if len(self._recent) < STILL_REPORTS:
            return
        recent = numpy.array(self._recent)
        self._recent = []
        if (numpy.ptp(recent, axis=0) < STILL_DEGREES).all() and (numpy.abs(recent.mean(axis=0)) < STILL_DEGREES).all():
            self._rest = recent.mean(axis=0) if not self.settled else 0.7 * self._rest + 0.3 * recent.mean(axis=0)
            self.settled = True
