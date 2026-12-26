# Switch 2 Pro Controller rumble over USB

Written 2026-12-12. Evidence levels used below:

- **Observed here**: read from a real controller on our own computer.
- **Capture**: decoded by us from a public USB capture of a real console driving a Pro Controller.
- **Source**: read in another project's source code or notes.
- **Hypothesis**: our inference, not yet tested.

The start-up commands and rumble reports work on a real controller (2026-12-12). Pitch is still unmeasured.

## Sources

| Source | Used for | License |
|---|---|---|
| ndeadly/switch2_controller_research (GitHub, master, fetched 2026-12-12): `hid_reports.md`, `commands.md`, `captures/usb/rumble-procon-gccon.pcapng.gz` | Report layout, command list, the console capture | See that repository |
| SDL `src/joystick/hidapi/SDL_hidapi_switch2.c` (main, fetched 2026-12-12) | Start-up command sequence, sample bit layout | zlib |
| Linux `drivers/hid/hid-nintendo.c` (master, fetched 2026-12-12; the Switch 2 driver arriving in 7.4) | Bit layout cross-check, 4 ms period, amplitude safety limit | GPL-2.0 (read for facts only; no code copied) |

Only protocol facts (byte values, layouts, timings) were taken. The code in this project was written independently.

## The device (observed here)

USB ID `057e:2069`. Interfaces:

- 0: HID, interrupt endpoints `0x81` in and `0x01` out, 64 bytes. Rumble reports go to `0x01`.
- 1: vendor specific, bulk endpoints `0x02` out and `0x82` in. Setup commands go here.
- 2 to 4: USB audio (the headphone jack). Not used; left with the kernel sound driver.

Kernel 7.3 has no driver for the controller. While Steam runs it holds interfaces 0 and 1, and a second program gets "device busy".

## Setup commands (source: SDL; capture agrees on format)

Command packet on endpoint `0x02`: `command, 0x91, 0x00, subcommand, 0x00, payload length, 0x00, 0x00`, then the payload. The reply on `0x82` starts `command, 0x01, 0x00, subcommand, 0x00, 0xf8`.

The sequence we send is `INIT_COMMANDS` in `haptic_vision/protocol.py`: SDL's sequence without the flash reads and grip-button command, plus player light 1. The purpose of several commands is unknown to everyone; they are kept because SDL (and so Steam) sends them and rumble works there.

## Rumble report (source: ndeadly, SDL, Linux; capture agrees)

Output report, 64 bytes, to endpoint `0x01`:

| Offset | Content |
|---|---|
| 0x00 | Report ID `0x02` (Pro Controller) |
| 0x01 | `0x50` plus a 4-bit sequence counter |
| 0x02 to 0x06 | Left actuator sample, 5 bytes |
| 0x11 | Same sequence byte again |
| 0x12 to 0x16 | Right actuator sample, 5 bytes |
| rest | Zero. Each side has room for three samples; the console only ever filled the first (capture). |

A sample is 40 bits, least significant first: band 1 frequency (10 bits), band 1 amplitude (10), band 2 frequency (10), band 2 amplitude (10). So each actuator plays two sine tones at once.

Naming: SDL and Linux call band 1 "high" and band 2 "low", but in the console capture band 1 idles at the lower code. We just say band 1 and band 2.

Timing (capture): one report every 4 ms (sometimes 8), sequence counter rising by one each time, sent continuously during an effect. Linux also uses 4 ms.

Amplitude: Linux caps at 450 of 1023, saying full strength may damage the controller. The console capture peaked at 275 (band 1) and 104 (band 2). We refuse values above 450.

## Pitch (hypothesis)

Linux and SDL both say the frequency units are unknown. From the capture:

- Band 1 codes ran from 355 to 415, band 2 from 451 to 508, always in steps of 3, always of the form 3n + 1.
- The idle values were 385 (n = 128) and 481 (n = 160).

The original Switch used a frequency index n with Hz = 10 x 2^(n / 32). There, n = 128 is 160 Hz and n = 160 is 320 Hz, the original Switch's two well-known default rumble pitches. So the hypothesis is:

    Hz = 10 x 2^((code - 1) / 96)

That is 96 codes per octave, or 8 codes per semitone. Whether the offset of 1 is real does not matter musically (it is an eighth of a semitone).

Unknown until tested: whether the formula is right, whether both bands accept any pitch, and the range over which the actuators are actually audible. The `tone` and `sweep` commands exist to find out.

# Steam Controller (2026)

First written 2026-12-14 from public code; measured on a real controller 2026-12-26 (cable, firmware of 2026-12-09), with
its own accelerometer and its own answers. **Measured** below means that; **Source** means read elsewhere.

| Source | Used for | License |
|---|---|---|
| [SDL](https://github.com/libsdl-org/SDL) `SDL_hidapi_steam_triton.c`, `steam/controller_structs.h`, `usb_ids.h` | USB IDs, the ready-made effects | zlib |
| [TritonLib](https://github.com/Pixel1011/TritonLib) `bed0587`, by Pixel1011, which credits iczero | Streaming recorded sound | Apache 2.0 |
| [steam-controller-stuff](https://github.com/iczero/steam-controller-stuff) `83c46d7`, by iczero | Motor numbers, sound formats, the controller's answers | MIT |
| [RenHDrum issue 5](https://github.com/trzz1214/RenHDrum/issues/5), measurements by iafx | Strength against a DualSense, clock drift, switching sound mode off | - |

Facts only; our code was written independently. Some of these repositories also hold Valve's firmware, which we did not
open and must never copy.

USB ID `28de:1302` on a cable (`1304` is the wireless puck, `1305` the Steam Machine, `1303` Bluetooth). Haptics go to the
HID interface with vendor usage page `0xFF00`, as **output** reports. The same numbers as **feature** reports mean other
things, and `0x86` is a factory reset there. We never send a feature report.

| Report | Content after the ID |
|---|---|
| `0x82` click | trackpad, 0 end / 1 light / 2 strong, decibels |
| `0x83` tone | motor, decibels, Hz, milliseconds, wobble Hz, wobble depth (numbers of two bytes, except the last) |
| `0x84` slide | motor, decibels, milliseconds, from Hz, to Hz |
| `0x86` sound mode | 1 off / 2 on, motor, format |
| `0x88` sound for both grips | bytes used for each side, then 31 bytes left and 31 bytes right |
| `0x89` sound for one motor | bytes used, motor, up to 61 bytes |

**The motor numbers differ between reports (measured):**
- `0x82` to `0x84`: 0 left trackpad, 1 right trackpad, 2 both; `0x83` and `0x84` also 3 left grip, 4 right grip.
- `0x86`: 0 left grip, 1 right grip, 2 both; 3 left trackpad, 4 right trackpad, 5 both.
- `0x89`: 0 left grip, 2 both grips, 3 left trackpad, 5 both trackpads, but **4 is the right grip**. Nothing reaches the
  right trackpad alone.

**Formats:** 0 to 3 are 16-bit at 8, 4, 2 and 1 kHz, 4 to 7 are 8-bit, 8 to 11 are 8-bit mu-law. The trackpads refuse the
8 kHz ones (measured). The library sends the grips mu-law at 8 kHz: one report of 31 samples every 3.875 ms.

**Measured:** the grips are strongest near 60 Hz (0.57 g at level 0.3, against 0.16 g at 110 Hz and 0.04 g at 200 Hz). The
cable takes 1000 reports a second. From sending to moving: sound 43 ms, or 29 ms when the first 40 ms are sent at once;
tone about 20 ms. A trackpad tone at 170 Hz was felt as clean at -6 and -3 dB, a little rough at 0 dB and bad at +3 dB.
All of it also works while Steam is running, and from a Windows program under Proton.

**Source (iafx):** about 5 dB less than a DualSense feels the same, from 40 to 500 Hz. Its clock is about 30 millionths
slow, so an unbroken stream lags 19 ms more every 10 minutes; leaving out one report in 25,000 prevents that. Sound mode
left on once left somebody's grips silent, even after switching the controller off, until it was switched off by report.

**The right trackpad alone with sound:** send to both and switch motor 3 off after every report. This works (measured and
felt), but relies on timing nobody promised, so the library does not do it.

Unknown: Bluetooth and the puck, the response above 200 Hz, and whether hours of use are safe.

# PS5 DualSense

Added 2026-12-12. Over USB the controller is a four-channel, 48 kHz, 16-bit sound device (observed here). Channels 1 and 2 (FL, FR) are the speaker and headphones; channels 3 and 4 (RL, RR) are the left and right motors (general knowledge of the device, awaiting the user's confirmation). No setup command is sent: SDL's source notes that audio haptics are active unless rumble emulation has been switched on, so a game's ordinary rumble might disable them until the controller is reconnected (not tested).

The app reads the desktop volume of that output and compensates for it in the samples, so no desktop setting is changed. It refuses to fall back to another sound output.
