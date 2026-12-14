"""Switch 2 Pro Controller wire format: rumble samples, output reports and USB commands.

Everything here is pure data handling (no USB access), so it can be unit tested
without a controller. Where each fact comes from, and how well it is verified,
is recorded in docs/protocol.md.
"""

import math

VENDOR_ID = 0x057E
PRODUCT_ID_PRO2 = 0x2069

HID_INTERFACE = 0  # interrupt endpoints: rumble output reports go here
COMMAND_INTERFACE = 1  # bulk endpoints: setup commands go here
HID_OUT_ENDPOINT = 0x01
COMMAND_OUT_ENDPOINT = 0x02
COMMAND_IN_ENDPOINT = 0x82

REPORT_SIZE = 64
REPORT_ID_PRO_RUMBLE = 0x02
LEFT_OFFSET = 0x01  # sequence byte, then up to three 5-byte samples
RIGHT_OFFSET = 0x11

# The console sends one rumble sample per report, one report every 4 ms.
SAMPLE_PERIOD_SECONDS = 0.004

# Amplitude is a 10-bit field (0-1023). The Linux driver caps it at 450 because
# full strength "is strong enough to potentially damage the controller". We
# refuse anything above that cap; the console capture never exceeded 275.
AMPLITUDE_HARD_LIMIT = 450
FREQUENCY_CODE_MAX = 1023

# Pitch formula (HYPOTHESIS, not yet measured on hardware): the console capture
# idles at codes 385 and 481. If code = 3 * n + 1 and n is the original Switch
# frequency index (Hz = 10 * 2^(n / 32)), those are exactly the original
# Switch's well-known 160 Hz and 320 Hz defaults. That gives 96 codes per octave.
CODES_PER_OCTAVE = 96
CODE_OFFSET = 1
BASE_HZ = 10.0


def hz_to_code(hz: float) -> int:
    """Convert a frequency in Hz to the nearest 10-bit frequency code."""
    if hz <= 0:
        raise ValueError("frequency must be positive")
    code = round(CODES_PER_OCTAVE * math.log2(hz / BASE_HZ)) + CODE_OFFSET
    return max(0, min(FREQUENCY_CODE_MAX, code))


def code_to_hz(code: int) -> float:
    """Convert a frequency code back to Hz (same unverified formula)."""
    return BASE_HZ * 2 ** ((code - CODE_OFFSET) / CODES_PER_OCTAVE)


def encode_sample(code_1: int, amp_1: int, code_2: int, amp_2: int) -> bytes:
    """Pack one rumble sample for one actuator into 5 bytes.

    A sample holds two independent sine bands. Layout, least significant bit
    first: band 1 frequency (10 bits), band 1 amplitude (10), band 2 frequency
    (10), band 2 amplitude (10).
    """
    for code in (code_1, code_2):
        if not 0 <= code <= FREQUENCY_CODE_MAX:
            raise ValueError(f"frequency code {code} is outside 0-{FREQUENCY_CODE_MAX}")
    for amp in (amp_1, amp_2):
        if not 0 <= amp <= AMPLITUDE_HARD_LIMIT:
            raise ValueError(f"amplitude {amp} is outside 0-{AMPLITUDE_HARD_LIMIT}")
    packed = code_1 | (amp_1 << 10) | (code_2 << 20) | (amp_2 << 30)
    return packed.to_bytes(5, "little")


def decode_sample(data: bytes) -> tuple[int, int, int, int]:
    """Inverse of encode_sample (used by tests and for reading captures)."""
    packed = int.from_bytes(data[:5], "little")
    return (packed & 1023, (packed >> 10) & 1023, (packed >> 20) & 1023, (packed >> 30) & 1023)


# Idle sample the console sends when silent: both bands at their rest pitch, amplitude zero.
SILENT_SAMPLE = encode_sample(385, 0, 481, 0)


def build_rumble_report(sequence: int, left_sample: bytes, right_sample: bytes) -> bytes:
    """Build the 64-byte output report that carries one sample per actuator."""
    report = bytearray(REPORT_SIZE)
    report[0] = REPORT_ID_PRO_RUMBLE
    sequence_byte = 0x50 | (sequence & 0x0F)
    report[LEFT_OFFSET] = sequence_byte
    report[LEFT_OFFSET + 1 : LEFT_OFFSET + 6] = left_sample
    report[RIGHT_OFFSET] = sequence_byte
    report[RIGHT_OFFSET + 1 : RIGHT_OFFSET + 6] = right_sample
    return bytes(report)


def build_command(command: int, subcommand: int, payload: bytes = b"") -> bytes:
    """Build a USB setup command: 8-byte header followed by the payload."""
    header = bytes([command, 0x91, 0x00, subcommand, 0x00, len(payload), 0x00, 0x00])
    return header + payload


FEATURE_MASK = bytes([0x27, 0x00, 0x00, 0x00])  # buttons, sticks, motion, rumble (bit 5)

# The start-up commands SDL sends (which is what Steam uses), minus the ones
# that only matter for reading buttons and motion. Each entry: (command,
# subcommand, payload, purpose).
INIT_COMMANDS = [
    (0x07, 0x01, b"", "unknown purpose, sent first by SDL and the console"),
    (0x0C, 0x02, FEATURE_MASK, "set feature mask"),
    (0x11, 0x01, b"", "unknown query, needed for reliable rumble per the Linux driver"),
    (
        0x0A,
        0x08,
        bytes.fromhex("01ffffffffffffffff3500460000000000000000"),
        "vibration setup data (meaning unknown, copied from the console)",
    ),
    (0x0C, 0x04, FEATURE_MASK, "enable features, including rumble"),
    (0x01, 0x0C, b"", "unknown purpose"),
    (0x01, 0x01, b"", "enable rumble (SDL's label)"),
    (0x09, 0x07, bytes([0x01, 0, 0, 0, 0, 0, 0, 0]), "player light 1 on"),
    (0x03, 0x0A, bytes([0x09, 0x00, 0x00, 0x00]), "select the Pro Controller input report"),
    (0x03, 0x0D, bytes.fromhex("0100ffffffffffff"), "start USB reports"),
]
