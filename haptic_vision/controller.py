"""USB connection to a Switch 2 Pro Controller.

Linux has no driver for this controller before kernel 7.4, so we talk to it
directly through libusb (pyusb). Only one program can hold the controller's
interfaces at a time; Steam takes them whenever it is running.
"""

import errno
import os
from pathlib import Path

import usb.core
import usb.util

from . import protocol


class ControllerError(Exception):
    """A problem the user can act on; the message is meant to be read aloud as is."""


def find_device():
    return usb.core.find(idVendor=protocol.VENDOR_ID, idProduct=protocol.PRODUCT_ID_PRO2)


def processes_holding(device) -> list[str]:
    """Names of other processes (owned by this user) that have the controller open."""
    node = f"/dev/bus/usb/{device.bus:03d}/{device.address:03d}"
    holders = []
    for process_dir in Path("/proc").iterdir():
        if not process_dir.name.isdigit() or int(process_dir.name) == os.getpid():
            continue
        try:
            for descriptor in (process_dir / "fd").iterdir():
                if os.readlink(descriptor) == node:
                    name = (process_dir / "comm").read_text().strip()
                    holders.append(f"{name} (process {process_dir.name})")
                    break
        except OSError:
            continue  # process ended, or belongs to another user
    return holders


class Controller:
    """An opened, initialised controller that accepts rumble reports."""

    def __init__(self, verbose: bool = False):
        self.verbose = verbose
        self.device = None
        self._claimed: list[int] = []
        self._detached: list[int] = []
        self._sequence = 0

    def __enter__(self):
        self.open()
        return self

    def __exit__(self, *exc_info):
        self.close()

    def open(self) -> None:
        self.device = find_device()
        if self.device is None:
            raise ControllerError(
                "No Switch 2 Pro Controller found. Plug it in with a USB-C cable and try again."
            )
        try:
            for interface in (protocol.HID_INTERFACE, protocol.COMMAND_INTERFACE):
                self._claim(interface)
            self._initialise()
        except BaseException:
            self.close()
            raise

    def _claim(self, interface: int) -> None:
        try:
            # A kernel driver (generic HID today, the real driver from Linux 7.4)
            # must step aside while we use the interface. It is given back in close().
            if self.device.is_kernel_driver_active(interface):
                self.device.detach_kernel_driver(interface)
                self._detached.append(interface)
            usb.util.claim_interface(self.device, interface)
            self._claimed.append(interface)
        except usb.core.USBError as error:
            if error.errno == errno.EBUSY:
                holders = processes_holding(self.device)
                who = ", ".join(holders) if holders else "another program"
                raise ControllerError(
                    f"The controller is in use by {who}. Close that program "
                    "(for Steam: exit Steam completely), then try again."
                ) from error
            if error.errno == errno.EACCES:
                raise ControllerError(
                    "No permission to open the controller's USB device."
                ) from error
            raise

    def _initialise(self) -> None:
        for command, subcommand, payload, purpose in protocol.INIT_COMMANDS:
            reply = self.send_command(command, subcommand, payload)
            if self.verbose:
                print(f"init {command:#04x}/{subcommand:#04x} ({purpose}): reply {reply.hex()}")
            if len(reply) < 4 or reply[0] != command or reply[3] != subcommand:
                print(f"warning: unexpected reply to command {command:#04x}/{subcommand:#04x}: {reply.hex()}")

    def send_command(self, command: int, subcommand: int, payload: bytes = b"") -> bytes:
        self.device.write(
            protocol.COMMAND_OUT_ENDPOINT, protocol.build_command(command, subcommand, payload), 1000
        )
        try:
            return bytes(self.device.read(protocol.COMMAND_IN_ENDPOINT, 64, 500))
        except usb.core.USBTimeoutError:
            return b""

    def send_samples(self, left_sample: bytes, right_sample: bytes) -> None:
        """Send one 4 ms rumble sample to each actuator."""
        report = protocol.build_rumble_report(self._sequence, left_sample, right_sample)
        self._sequence = (self._sequence + 1) & 0x0F
        try:
            self.device.write(protocol.HID_OUT_ENDPOINT, report, 100)
        except usb.core.USBError as error:
            if error.errno == errno.ENODEV:
                raise ControllerError(
                    "The controller was disconnected from USB while playing. Check the cable, plug it back in and try again."
                ) from error
            raise

    def silence(self) -> None:
        for _ in range(4):
            self.send_samples(protocol.SILENT_SAMPLE, protocol.SILENT_SAMPLE)

    def close(self) -> None:
        if self.device is None:
            return
        if protocol.HID_INTERFACE in self._claimed:
            try:
                self.silence()  # never leave the motors running
            except (usb.core.USBError, ControllerError):
                pass
        for interface in self._claimed:
            try:
                usb.util.release_interface(self.device, interface)
            except usb.core.USBError:
                pass
        for interface in self._detached:
            try:
                self.device.attach_kernel_driver(interface)
            except usb.core.USBError:
                pass
        usb.util.dispose_resources(self.device)
        self._claimed, self._detached, self.device = [], [], None
