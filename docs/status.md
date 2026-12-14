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

- **Bejeweled 3** ([bejeweled.md](bejeweled.md)): the mod runs in the game under Proton and its first board message arrived here. Not confirmed: that the motors work while Steam is open, the timing, and how it feels. The mod version that sends these messages is not released.

## Known problems

- `--clean` can mistake a bass part for drums in some MIDI files.
- Linux only: the DualSense sound, trigger and motion code uses PipeWire, ALSA and hidraw. A Windows version is wanted but not started.
- DualSense over Bluetooth is not supported.

## Decisions

- 2026-12-13, user: license GPL 3, the same as their other mods (version 3 only). Put the project on GitHub, leaving out all MIDI files and copyrighted material. It starts as a private repository; making it public is a separate decision.

## Next

1. Confirm the Bejeweled haptics by feel, then adjust `[bejeweled]` in `haptics.toml`.
2. Decide when to make the repository public; that must come before a mod release that mentions it.
3. Windows support.
