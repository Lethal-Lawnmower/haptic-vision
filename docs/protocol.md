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

Added 2026-12-14. Everything here is **Source** level: read in public code, never run on a real controller by us.

| Source | Used for | License |
|---|---|---|
| [SDL](https://github.com/libsdl-org/SDL) `SDL_hidapi_steam_triton.c`, `steam/controller_structs.h`, `usb_ids.h` (main, fetched 2026-12-14) | USB IDs, the ready-made effects | zlib |
| [TritonLib](https://github.com/Pixel1011/TritonLib) `bed0587` and [SteamHapticsPlayer](https://github.com/Pixel1011/SteamHapticsPlayer) `6aa412b`, by Pixel1011, which credits iczero | Streaming recorded sound, motor numbers | Apache 2.0 |

Facts only; the code in `haptic_vision/steam_controller.py` was written independently. SteamHapticsPlayer's repository
also holds a copy of Valve's firmware, which we did not open and must never copy.

USB ID `28de:1302` on a cable (`1304` is the wireless puck, `1305` the Steam Machine). Haptics go to the HID interface
with vendor usage page `0xFF00`, as output reports.

| Report | Content after the ID |
|---|---|
| `0x86` streaming mode | operation (1 off, 2 on), motors, format (0 is 16-bit, 8 kHz) |
| `0x88` stereo sound | bytes used for each side (30), then 31 bytes left and 31 bytes right, 16-bit little endian |

Motors: 2 is both trackpads, 5 is both grips (one comment in the source calls 5 "everything"). A player turns both off,
waits 10 ms, turns both on, then sends 15 samples for each side every 1.875 ms. The puck lacks the bandwidth for this
format and needs 8-bit mu-law (format 8); we do not support it.

SDL also lists ready-made clicks, tones with a wobble, sweeps and scripts (`0x81` to `0x85`), which name one side or
motor each. We do not use them yet. A mono sound report (`0x87`, with a motor number) also exists and might allow four
different sounds at once. Unknown: that, the real strength and range of each motor, and whether long use is safe.

# PS5 DualSense

Added 2026-12-12. Over USB the controller is a four-channel, 48 kHz, 16-bit sound device (observed here). Channels 1 and 2 (FL, FR) are the speaker and headphones; channels 3 and 4 (RL, RR) are the left and right motors (general knowledge of the device, awaiting the user's confirmation). No setup command is sent: SDL's source notes that audio haptics are active unless rumble emulation has been switched on, so a game's ordinary rumble might disable them until the controller is reconnected (not tested).

The app reads the desktop volume of that output and compensates for it in the samples, so no desktop setting is changed. It refuses to fall back to another sound output.
