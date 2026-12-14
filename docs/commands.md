# Commands (Linux program)

Setup is in the [front page](../README.md#getting-started). The app uses whichever controller is plugged in. With
both connected, put `--controller switch2` or `--controller dualsense` before the command. The four-voice limit,
`--layout` and `tone --band` apply only to the Switch 2 controller, and `play --band` only to the DualSense.

## Basics

Only one program can use the controller at a time. **Exit Steam completely
first**; Steam grabs the controller whenever it runs.

    ./haptic-vision info                      check the controller is connected and free (sends nothing)
    ./haptic-vision tone                      2-second tone at 320 Hz
    ./haptic-vision tone --note A4 --side left --band 2 --volume 0.3
    ./haptic-vision sweep                     a series of pitches, each announced in text
    ./haptic-vision songs                     list built-in songs
    ./haptic-vision play ode                  play a built-in song
    ./haptic-vision play my-song.txt          play a text song file
    ./haptic-vision find route                search built-in songs and the midi folder by name
    ./haptic-vision play "route 209"          play a song by name
    ./haptic-vision play tune.mid             play a MIDI file (drum channel is skipped)
    ./haptic-vision play ode --dry-run        read a song and report on it, without the controller

Control+C stops playback and silences the motors. Useful `play` options:
`--volume 0..1`, `--seconds N` (only the opening), `--transpose SEMITONES`, `--layout split|double`,
`--min-hz` / `--max-hz` (notes outside the range are moved by octaves).

## Steam Controller (2026), untested

Written from public information before we had the controller. Nothing here has run on a real one. Start with this:

    ./haptic-vision steam-test                one quiet pulse on each trackpad, each grip, then all four
    ./haptic-vision --controller steam scene gems

`steam-test` says which motor should be pulsing. Please report what you actually feel. `play`, `tone`, `texture`,
`scene`, `instrument` and `bejeweled` also accept this controller; `finder`, `triggers` and the numbered ideas still
need a DualSense.

- USB cable only, not the wireless puck. Close Steam first.
- Everything is held to half strength (`LEVEL` in `steam_controller.py`) until it has been felt on a real one.
- The way sound is streamed was worked out by others and is not documented by Valve. Keep first tries short.
- Left and right go to the trackpads and grips alike. Whether all four can play different sounds at once is not known.

## Voices

Each actuator plays two tones at once, so four notes can sound together.
Layout `split` uses four separate voices (two per side). Layout `double` plays
two voices on both sides at once, which is louder. The default, `auto`, picks
`double` when the piece never has more than two notes at once.

## Sound files

`./haptic-vision play song.mp3` also works (MP3, OGG, WAV, FLAC and others; needs
ffmpeg). The DualSense plays the real sound. The Switch 2 controller can only
imitate it with four tones. `--transpose -12` plays it an octave lower and half
as fast; add `--keep-speed` to keep the original speed. `--boost 4` (up to about
10) raises the quiet moments of a sound. On the
DualSense, `--feel` layers deeper copies under a sound so it can be felt. Files in `sounds/` can be played by name.

`sounds/wilhelm scream.ogg` is from Wikimedia Commons ("File:Wilhelm
Scream.ogg", from the Internet Archive item SSE_Library_VOICES), marked there as CC0.

## Stronger songs on the DualSense

Its motors are softer than the Switch 2 controller's. Three options, all best at
`--volume 1`:

- `--feel` arranges the song for touch: the melody moves down to where skin is
  most sensitive, with quieter copies above and a firm start to each note.
- `--split` is the same, with the backing in the left hand and the melody in the
  right.
- `--level` (with `--split`) raises the quiet stretches of a long song that has one
  huge loud passage.
- `--start 40` skips the first 40 seconds of a song.
- `--band` plays a MIDI file with a different feel for each instrument, including the
  drums, and plays the same band on the headset. Use it instead of `--split`.
- `--clean` can be added for noisy MIDI files: it drops echo copies, drums hidden
  among the notes, and very quiet notes.
- `--boost 10 --deep` keeps the original pitch, evens out the loudness and adds a
  layer an octave lower.

## Surface textures (DualSense)

`./haptic-vision texture sand-walk` plays footsteps in sand, alternating hands, and
`gravel-walk`, `wood-walk` and `metal-walk` the same on other ground;
`./haptic-vision texture sand-drag` is a long stroke from the left hand to the right.
`./haptic-vision texture swoosh` and `swish` sweep back and forth between the hands, slowly
and quickly. `./haptic-vision texture circle` goes round clockwise, then back the other way,
and `spring` is pressed down, let go, and wobbles to rest, four times.
`ball` drops a bouncing ball on the spot, then one that crosses from left to right.
`wind` is felt on the controller and heard quietly on the headset at the same time;
`gusts` is four big swells of it. `train` is a ride over jointed track, gathering speed;
`train-journey` adds a whistle and a station stop; `train-passing` goes by beside you.

## Instruments (DualSense and headset)

`./haptic-vision instrument piano` (or `guitar`, `violin`, `drums`) is heard and felt at the
same time.

## Scenes (DualSense and headset)

`./haptic-vision scene thunderstorm` (or `car`, `helicopter`, `scream`, `gems`, `vines`, `whip`, `vines-smooth`, `whip-smooth`, `trampoline`, `pogo`, `jelly`, `jelly-roll`, `barrel-roll`, `terrains`, `dog-dig`, `drill`). `healing` needs your own
`Healing Jingle.mid` in the `midi` folder.

## Triggers (DualSense)

`./haptic-vision triggers` waits while you try a bow, a gun and a machine gun on either
trigger, five shots each. Taps tell you which stage it is. Change how they feel in
`haptics.toml`, a plain text file with a note beside every setting. `--config presets/heavy.toml
--only gun machine_gun` tries a heavy revolver and a minigun.

## Finding beacons by turning (DualSense)

`./haptic-vision finder`: hold the controller still for a moment, then turn toward the hand
that pulses. Faster pulses mean closer. When both hands beat together the trigger
unlocks; pull it. Adjust it under `[finder]` in `haptics.toml`.

## The numbered ideas (DualSense)

`./haptic-vision ideas` lists 45 small things to try, from lock-on clicks to a marble maze.
`./haptic-vision idea 35` starts one; hold the controller still for a moment first. The options
button stops it. Adjust them in `ideas.toml`. Details: [the ideas](ideas.md).
To make your own or connect a game: [making your own](making-your-own.md).

## Bejeweled 3 (DualSense, in progress)

`./haptic-vision bejeweled` listens for the Bejeweled 3 Access mod and plays matches and falling gems.
See [Bejeweled 3](bejeweled.md).

## Listening on the headset

`.venv/bin/python tools/listen.py 15 FILE [FILE ...]` plays 15 seconds of each MIDI
file on the normal sound output, to find out what an unnamed file is.

## Text song format

Tokens separated by spaces or new lines:

- `tempo=120` sets beats per minute.
- `C4:1` is a note and its length in beats. `F#3`, `Bb4` work. No length means one beat.
- `C4+E4+G4:2` is a chord.
- `R:1` is a rest.
- `#` starts a comment.

See the files in `songs/`.

## Safety

Full-strength rumble can reportedly damage the controller. The app refuses
amplitudes above the limit the Linux kernel driver uses (450 of 1023), and the
default volume is 40 percent of that.

## Known limitations

- The pitch formula is inferred, not measured, so tuning may be slightly off.
- USB only. Bluetooth is not supported.
- Steam (or any other program holding the controller) must be closed first.
- When more than four notes sound at once, the highest and lowest are kept (usually melody and bass) and the oldest in between is cut short.
