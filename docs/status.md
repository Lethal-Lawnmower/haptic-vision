# Current status

Last updated 2026-12-20. Alpha. This is the public summary; the full working log, with private notes, is kept off GitHub.

## Checked on real controllers

- **Switch 2 Pro Controller, USB:** tones, the built-in songs and MIDI files play and are audible. Pitch accuracy has not been measured.
- **DualSense, USB:** songs (`--split`, `--band`), textures, instruments, scenes, the trigger demo and the beacon finder were played or tried by a blind player. Which ones were judged good is marked in [haptics-guide.md](haptics-guide.md).
- **Finder:** two hidden beacons found on the first pass, 25 degrees right in 2.5 s and 50 degrees left in 3.7 s.
- **Gem scene (number 42 playing itself):** liked; its explosions and landings are used for Bejeweled 3.

## Checked only offline, with simulated players

- The other 43 numbered ideas, and playing number 42 by hand. Number 43 (vines and whip, 2026-12-13) was felt playing itself, rough and smooth: "both of those are great". Playing it by hand is not judged.
- The bounce scenes (`trampoline`, `pogo`, `jelly`, 2026-12-13): played on the controller, the user said "this one's great" (which of the three was not named) and asked for rolling after the bounce: `jelly-roll` and `barrel-roll`, "that's great". Then asked to juggle, bounce and roll a ball for 45 seconds with the gyro: number 44, run on the controller (best streak 23): "super good. I really like that." Then asked for it on gravel and other ground, like Astro's Playroom: number 45 and `scene terrains`, liked. Next: carrying a cup without spilling.
- The digging scenes (`dog-dig`, `drill`, asked for 2026-12-13): liked by the user.
- `examples/from_another_program.py` with a real controller.

## Written but never run on a real controller

- **Steam Controller (2026) output** (2026-12-14, asked for by the user, who hopes to get one): `steam_controller.py`,
  `--controller steam` and `steam-test`. Tested only with a pretend controller: report layout, pitch, sides, strength,
  timing, and that the motors are switched off at the end. Protocol and sources: [protocol.md](protocol.md).

## In progress

- **Ideas 46 to 50** ([ideas.md](ideas.md), 2026-12-14): simulated springs, things to press, loose parts, stick and slip,
  and a tugging experiment. The user tried them: "these are all feelings and textures that I wanted", for
  the vibration itself rather than the motion control. Whether the tug felt like a pull was not said. Their textures are
  now in the game library's source as 14 one-time and 10 lasting effects; the user felt all 24
  through the library: "they're great". Released as 0.3.0 (pre-release) the same day, approved by the user.
- **Idea 51, free aim by feel** ([ideas.md](ideas.md), 2026-12-20): asked for while advising the Resident Evil 2 screen-reader mod
  on aiming. Air wisp when near (from movement), grit on the body, ticks on the weak point; no
  heartbeat, no lock, the trigger always fires. The user's rule: information only, never auto-anything. 6 tests pass
  (`FreeAimTests`). First real try: 5 of 5 body hits, none on the weak point; being on the body was hard to tell, so
  clicks on reaching the body and point were added and the held-still feel raised. Second try: 5 of 5,
  one on the weak point, 1 miss (was 22), average 9.6 s (was 25.3 s).
  Then moving targets of different sizes, two at once: 6 of 6 hit, 10 misses, half of them high or low;
  pitch in the hands
  did not help (run B); a quiet height hum in the headset did (run C: 4 misses, average 8.0 s; user: "so much better").
  Placed in 3D with Steam Audio (run D): 1 miss, average 6.9 s. Both kept as options. Results are on the front page. Nothing in the game library changed.
- **Tester app** (2026-12-20, asked for by the user: a Windows and Linux app with no command line, to try every
  haptic with sound, haptics and motion). `haptic_vision/tester/` (PySide6 window, standard controls), played through
  the game library (`portable.py`) so it is not tied to Linux; headset sound through PortAudio; Prism for prompts.
  Groups: 51 library effects, 31 lasting effects, 30 textures and scenes, 4 instruments, the 3 trigger stages, the
  finder, all 51 ideas and the built-in songs; plus "Play a music file" (MIDI as a band; MP3, WAV, FLAC, OGG, Opus,
  and M4A only where ffmpeg is installed: `sound.py` now falls back to libsndfile without ffmpeg). The scream scene
  is left out (it felt "horrible").
  - Checked: 7 tests with a pretend controller (`tests/test_tester.py`: every entry starts, plays and stops); the
    window opened with the DualSense connected and was read through AT-SPI; one click played through the library.
    The Linux build (`tools/build_tester.sh`, PyInstaller, one folder, about 160 MB zipped) opens and closes cleanly,
    with Prism 0.18.3, Steam Audio 4.8.1 and every licence beside it.
  - The user tried the Linux version: "it looks fine, mostly". It crashed when an idea ended: the callback feeding
    a lasting voice was let go while the voice was still fading out. Fixed in `portable.py` (callbacks are kept until
    the voice has stopped); 40 starts and stops on the real controller then ran cleanly. Whether the motion ideas
    feel the same through the library's motion tracking has not been reported yet.
  - Windows build: refused at first by the agent's safety check, then approved by the user ("if you want to
    compile the Windows release, go ahead"). Made under Wine with Windows Python 3.13.11 in its own Wine folder
    (`tools/build_tester.sh windows`; about 73 MB zipped). Fixed on the way: `live.py` and `triggers.py` now load
    the Linux-only `fcntl` only where it is used. Under Wine with the real DualSense: the window opened and said
    "DualSense ready"; through the Windows library, Check the controller found haptics ready and buttons and motion
    working, and the left and right taps played. Steam Audio 4.8.1's own Windows `phonon.dll` (from Valve's release
    zip, sha256 4a0aa5ec...5449) placed a tone 30 degrees right louder on the right. Prism loaded but found no screen
    reader under Wine, which is expected; Windows' screen readers cannot see a Wine window, so reading it aloud
    needs a real Windows computer.
  - Linux build limits: made on this computer (glibc 2.44), so it needs an equally new Linux. Not published.
  - Windows readiness (asked for by the user the same day, because Windows setups often go wrong unnoticed): the
    library's status now names, in words for the player, a DualSense on Bluetooth, its sound device turned off, plugged
    in with no sound device yet, set to the wrong rate, or taken in exclusive mode by another program (such as DSX or
    DS4Windows); it already named stereo instead of four channels and Windows using the controller as its normal
    output. The app shows the reason at the top, says it when it changes, and has a "Start here" group: Check the
    controller, left hand then right hand, and a trigger test. Compiled with mingw-w64 and covered by 2 new tests
    with a pretend library; not run on Windows or under Wine.
- **Spoken names** (2026-12-14, asked for by the user): `idea NAME --speak` uses Prism (`speech.py`). Prism is not
  included; a local copy of its Linux library is needed. Checked: it reached the user's screen reader and reported success.

- **Library for games, 0.2.0** ([native/](../native/README.md), 2026-12-14; the user asked for Windows and Linux, with as much
  control for developers as possible). Released as a pre-release the same day, approved by the user, who will try it.
  - Linux and, under Wine, both Windows files played softly on a real DualSense. Recordings show sound only in the
    motor channels, on the right sides; movement was read; trigger effects were accepted; the volume was put back.
  - C# ran on Linux, including a callback. 15 tests run without a controller (`tests/test_native.py`).
  - Not done: run on Windows; feel the triggers and the new effects; use it in a finished game.
- **Windows library 0.1** (2026-12-13): plays on a real DualSense under Wine; not run on Windows. A friend of the user is connecting Schedule 1.
- **Bejeweled 3 without this program:** from version 0.3 the mod plays the same effects itself. The user tried it: "absolute peak".
- **Bejeweled 3** ([bejeweled.md](bejeweled.md)): the mod runs in the game under Proton and its first board message arrived here. The user played it with Steam open and said the haptics were "great" (2026-12-13), so the motors do work while Steam runs this game. Special gems and long chains were not reported on separately. From 0.3 it sends these messages with `haptics=program`.

## Known problems

- `--clean` can mistake a bass part for drums in some MIDI files.
- Linux only: the DualSense sound, trigger and motion code of the Python program uses PipeWire, ALSA and hidraw. For games on either system, see [native/](../native/README.md).
- DualSense over Bluetooth is not supported.

## Decisions

- **Tester app release (user, 2026-12-20):** release it on GitHub "as long as it has everything", saying that Windows
  is untested on Windows because the user is on Linux. Released as v0.4.0-alpha (pre-release) with the Windows and
  Linux zips. The game library download stays at 0.3.0; its improved Windows messages are in the source and in the
  tester app.

- **Starting points (user, 2026-12-13):** the effects are examples of ways vibration could be used, for people to make their own; never present them as the only ones to use.
- **Pathfinder (reported by the user, 2026-12-13):** a haptic pathfinder exists as an early beta, a proof of concept in a project that is not public. It is mentioned to answer "this is a tech demo, what is the use case?"; they say it works really well. Not tested here.

- **Purpose (user, 2026-12-13):** this is a collection of effects and ideas for using vibration naturally in games, not a game for people to test. [effects.md](effects.md) is the way in.

- 2026-12-13, user: license GPL 3, the same as their other mods (version 3 only). Put the project on GitHub, leaving out all MIDI files and copyrighted material. It started as a private repository; the user made it public the same day.

- 2026-12-13, user: Bejeweled 3 Access releases controller support first (0.2.2 beta 1); haptics wait for its next release.

## Next

1. Have someone run `native/` on real Windows, and feel its triggers and effects.
   Open: whether the library gets a looser licence than GPL 3, which most commercial games cannot use. The user decides.
2. When a Steam Controller arrives: `steam-test`, then songs and scenes, then try four separate sounds. Set `LEVEL` by feel.
