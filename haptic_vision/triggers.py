"""The DualSense's adaptive triggers: resistance, a breaking point, and kickback.

The controller runs these effects itself; we only tell it which one to use. Each
trigger's travel is split into ten zones, 0 (released) to 9 (fully pulled). Byte
layouts follow public reverse engineering, notably SDL's DualSense driver and
Nielk1's notes; none of it is documented by Sony.
"""

import glob
import os
import select

from .controller import ControllerError

REPORT_SIZE = 48
ALLOW_RIGHT, ALLOW_LEFT = 0x04, 0x08  # we never set the rumble bits (1 and 2): they would mute audio haptics
RIGHT_OFFSET, LEFT_OFFSET = 11, 22
EFFECT_SIZE = 11

OFF = bytes([0x05])


def _zones(strengths) -> tuple[bytes, bytes]:
    """Ten strengths, 0 (none) to 8, packed as a zone mask and three bits a zone."""
    if len(strengths) != 10 or any(not 0 <= s <= 8 for s in strengths):
        raise ValueError("need ten strengths from 0 to 8")
    mask = sum(1 << zone for zone, strength in enumerate(strengths) if strength)
    packed = sum((strength - 1) << (3 * zone) for zone, strength in enumerate(strengths) if strength)
    return mask.to_bytes(2, "little"), packed.to_bytes(4, "little")


def resistance(strengths) -> bytes:
    """Push back with a given strength in each zone."""
    mask, packed = _zones(strengths)
    return bytes([0x21]) + mask + packed


def breaking_point(start: int, end: int, strength: int) -> bytes:
    """A wall between two zones that gives way, like a gun's trigger."""
    if not (2 <= start <= 7 and start < end <= 8 and 1 <= strength <= 8):
        raise ValueError("start 2-7, end after start up to 8, strength 1-8")
    return bytes([0x25]) + ((1 << start) | (1 << end)).to_bytes(2, "little") + bytes([strength - 1])


def kickback(strengths, times_a_second: int) -> bytes:
    """Hammer against the finger while the trigger is in the given zones."""
    mask, packed = _zones(strengths)
    return bytes([0x26]) + mask + packed + bytes([0, 0, times_a_second])


def build_report(left: bytes, right: bytes) -> bytes:
    report = bytearray(REPORT_SIZE)
    report[0] = 0x02
    report[1] = ALLOW_LEFT | ALLOW_RIGHT
    for offset, effect in ((RIGHT_OFFSET, right), (LEFT_OFFSET, left)):
        report[offset : offset + EFFECT_SIZE] = effect.ljust(EFFECT_SIZE, b"\0")
    return bytes(report)


class Triggers:
    """Sets trigger effects and reads how far each is pulled. Always released on exit."""

    def __init__(self):
        for folder in glob.glob("/sys/class/hidraw/hidraw*"):
            with open(f"{folder}/device/uevent") as details:
                if "HID_ID=0003:0000054C:00000CE6" in details.read().upper():
                    try:
                        self._file = os.open(f"/dev/{os.path.basename(folder)}", os.O_RDWR | os.O_NONBLOCK)
                    except OSError as error:
                        raise ControllerError(f"Could not open the DualSense: {error}") from error
                    return
        raise ControllerError("No PS5 DualSense controller found on USB.")

    def __enter__(self):
        return self

    def __exit__(self, *_):
        try:
            self.set(OFF)
        except OSError:
            pass  # unplugged: nothing left to release
        os.close(self._file)

    def set(self, effect: bytes) -> None:
        os.write(self._file, build_report(effect, effect))

    def calibration(self) -> bytes:
        """The factory calibration of the motion sensor (feature report 0x05)."""
        report = bytearray(41)
        report[0] = 0x05
        read_feature = (3 << 30) | (len(report) << 16) | (ord("H") << 8) | 0x07
        import fcntl  # Linux only; imported here so the tester app's Windows build can load this module

        fcntl.ioctl(self._file, read_feature, report)
        return bytes(report)

    def reports(self, seconds: float) -> list[bytes]:
        """Every input report that has arrived, waiting up to `seconds` for the first."""
        found = []
        if select.select([self._file], [], [], seconds)[0]:
            try:
                while report := os.read(self._file, 64):
                    if report[0] == 0x01:
                        found.append(report)
            except BlockingIOError:
                pass
        return found

    def wait(self, seconds: float) -> tuple[float, float] | None:
        """Newest (left, right) pull from 0 to 1, or None if nothing arrived in time."""
        found = self.reports(seconds)
        return (found[-1][5] / 255, found[-1][6] / 255) if found else None
