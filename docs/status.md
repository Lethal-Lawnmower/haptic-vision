# Current status

Last updated 2026-12-13. Alpha. This is the public summary; the full working log, with private notes, is kept off GitHub.

## Checked on real controllers

- **Switch 2 Pro Controller, USB:** tones, the built-in songs and MIDI files play and are audible. Pitch accuracy has not been measured.
- **DualSense, USB:** songs (`--split`, `--band`), textures, instruments, scenes, the trigger demo and the beacon finder were played or tried by a blind player. Which ones were judged good is marked in [haptics-guide.md](haptics-guide.md).
- **Finder:** two hidden beacons found on the first pass, 25 degrees right in 2.5 s and 50 degrees left in 3.7 s.
- **Gem scene (number 42 playing itself):** liked; its explosions and landings are used for Bejeweled 3.

## Checked only offline, with simulated players

- The other 41 numbered ideas, and playing number 42 by hand.
- `examples/from_another_program.py` with a real controller.

## In progress

- **Windows library** ([native/](../native/README.md), 2026-12-13): plays on a real DualSense under Wine; not run on Windows. A friend of the user is connecting Schedule 1.
- **Bejeweled 3 without this program:** the next version of the mod plays the same effects itself. The user tried it: "absolute peak".
- **Bejeweled 3** ([bejeweled.md](bejeweled.md)): the mod runs in the game under Proton and its first board message arrived here. The user played it with Steam open and said the haptics were "great" (2026-12-13), so the motors do work while Steam runs this game. Special gems and long chains were not reported on separately. The mod version that sends these messages is not released.

## Known problems

- `--clean` can mistake a bass part for drums in some MIDI files.
- Linux only: the DualSense sound, trigger and motion code uses PipeWire, ALSA and hidraw. For Windows games, see [native/](../native/README.md).
- DualSense over Bluetooth is not supported.

## Decisions

- 2026-12-13, user: license GPL 3, the same as their other mods (version 3 only). Put the project on GitHub, leaving out all MIDI files and copyrighted material. It starts as a private repository; making it public is a separate decision.

- 2026-12-13, user: Bejeweled 3 Access releases controller support first (0.2.2 beta 1); haptics wait for its next release. So this repository stays private for now.

## Next

1. Decide when to make the repository public; that must come before a mod release that mentions it.
2. Have someone run `native/` on real Windows.
