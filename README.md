# Haptic Vision

Haptic Vision is an open-source project that turns game information into touch. It uses the detailed haptics of the
PS5 DualSense controller to tell a player what is happening, where it is, and how close it is. It is made with
blind players in mind first.

It is not a game. It is a collection of effects, and ideas for using them, so that games can use vibration naturally.
**These effects are starting points.** They are not the only ones to use, and you do not have to use them as they are.
They show what vibration can do, so that you can make your own.

[Browse the effects](docs/effects.md): what each one feels like, how to try it, and where a game could use it.

**Status: alpha.** It works on real controllers, but much of it is still experimental. [Current status](docs/status.md)
lists exactly what has been tested and what has not.

## Why touch?

Accessible games already have sound for audio beacons, and they have speech for text. Put both on top of a busy game
world and it gets overwhelming fast. So the question behind this project is:

> What is another simple, easy to understand way to convey information to the player?

For this project, the answer is touch. Haptics do not replace speech or sound. They take some of the load off.

## How it started

This began as a silly little project to play music through the vibration of a Nintendo Switch 2 Pro Controller. Then
came the question of how to make it better, so I plugged in a PS5 controller. It was super weak.

Then I started to realize how detailed the DualSense's haptics really are. We went from making them stronger, to making
beats and sounds with them, to actual music, and then to motion. The rest is history.

## What you can feel

| Kind | Examples |
|---|---|
| Ground and terrain | Walking on sand, gravel, wood and metal; dragging a hand through sand |
| Finding your way | Turn the controller to find hidden beacons: the hand that pulses is the way to turn, and faster means closer |
| The world around you | A train passing from one side to the other, thunder, wind, a helicopter, a car changing gear |
| Movement | Swinging on a vine or a whip: your weight builds at the bottom, disappears at the top, and the rope is rough in your hands |
| Triggers | A bow that gets harder to draw, a gun with a trigger wall, a machine gun that kicks |
| Music | MIDI files, with a different feel for each instrument |
| Games | [Bejeweled 3](https://github.com/Lethal-Lawnmower/Bejeweled3-Access): gems explode, then land one by one, on the side and at the height where they fall |
| Aiming | Free aim in a shooter by feel and sound, with no auto-aim: see [below](#aiming-by-feel-and-sound) |
| More ideas | [51 numbered ideas](docs/ideas.md), from lock-on clicks and wall sensing to a marble maze |

The numbered ideas are small demonstrations for games to borrow from. Most have only been tested by simulated players
so far.

## What may come next: the Steam Controller

If I can get my hands on Valve's new Steam Controller (2026), there is potentially a lot of great stuff to come. It has
four detailed motors instead of the DualSense's two: one under each trackpad and a stronger one in each grip. That
could mean:

- feeling a game board under your thumb as you slide it across a trackpad, with its own feel for each piece;
- explosions in your palms while fine detail, like gravel, runs under your thumbs;
- more places to point you, for finding your way.

The first code for it is already here, so the effects above can be tried the day a controller arrives. **It has never
run on a real Steam Controller**, so treat all of this as hopes, not features. If you have one and would like to help,
see [the Steam Controller notes](docs/commands.md#steam-controller-2026-untested).

## Is this just a tech demo? What is the use case?

The effects here are demonstrations, but the use is real: playing a game by touch when you cannot see the screen.

For example, I am building a pathfinder that guides the player through a game with haptics. It is an early beta and not
part of any public project yet, but it already works really well as a proof of concept. The
[beacon finder](docs/effects.md#finding-things) here shows the basic idea: the hand that pulses is the way to turn, and
faster means closer.

You can already feel a released example in [Bejeweled 3 Access](https://github.com/Lethal-Lawnmower/Bejeweled3-Access),
where gems explode and land in your hands.

### Aiming by feel and sound

The accessibility mods I am building aim to do the opposite of "auto everything": no auto-aim, auto-walk or
auto-shoot. The player does the skill, and the mod only gives information, to show that blind players can do what
sighted players do.

[Idea 51](docs/ideas.md#free-aim-by-feel-2026-12-20) tests free aiming in a first- or third-person shooter. It was
made with the Claude session working on my Resident Evil 2 screen-reader mod, for aiming in that game. You aim by
turning and tilting the controller (gyro), and the trigger always fires, hit or miss:

- near a target, a wisp of air that flares as you sweep past it, on the side to turn to;
- a click when the sights land on a body, fine grit while on it, and crisp ticks on the weak point;
- a quiet hum in the headset whose pitch says whether the target is above or below the sights. It can be placed
  in 3D with [Steam Audio](https://valvesoftware.github.io/steam-audio/), or just lean left or right for anyone
  who would rather not use 3D sound. Both worked well.

Results on a real DualSense, from one player (me), with the same six moving targets of different sizes, two at a time:

| Round | Misses | Average time to hit |
|---|---|---|
| Feel only | 10 | 16.8 s |
| Height as pitch in the hands | 6 | 30.9 s |
| Height hum in the headset | 4 | 8.0 s |
| Height hum in 3D (Steam Audio) | 1 | 6.9 s |

This is one person on the same targets each time, so some of the gain is practice. Feeling the height in the hands
did not help; hearing it did.

## Getting started

### Try it with no command line: the tester app

**Haptic Vision Tester** is a window with every haptic in this project: game effects, textures and scenes,
instruments, the triggers, the beacon finder, all 51 ideas, songs, and your own music files (MIDI, MP3, WAV, FLAC,
OGG, Opus). Choose a group, choose an item, press Enter. It uses standard controls, so screen readers read it, and
spoken prompts go through [Prism](https://github.com/ethindp/prism). A "Start here" group checks that the
controller is ready and, if not, says what to change: a USB cable instead of Bluetooth, a sound device turned off, the
wrong setting in Windows, or another program in the way.

Download it for Windows or Linux from [Releases](https://github.com/Lethal-Lawnmower/haptic-vision/releases), unzip
it, and open `Haptic Vision Tester`. **The Windows version is untested on Windows:** it was built and run through Wine
on Linux, where it found and played the controller, but nobody has used it on Windows with a screen reader yet. The
Linux version needs a very recent Linux (glibc 2.44). To build it yourself: install `requirements-tester.txt` as well, then run `tools/build_tester.sh` (or `tools/build_tester.sh windows`).

### Try it on Linux from the command line

You need a DualSense on a USB cable, Python 3, libusb and PipeWire. Close Steam completely first, because it takes over
the controller.

    python3 -m venv .venv
    .venv/bin/pip install -r requirements.txt
    ./haptic-vision info
    ./haptic-vision texture sand-walk
    ./haptic-vision scene gems
    ./haptic-vision scene vines
    ./haptic-vision finder

`info` only checks the controller. Control+C stops anything. Everything else is in the [command list](docs/commands.md).

### Add it to a game, on Windows or Linux

One library in [native/](native/README.md), `haptic_vision.dll` or `libhaptic_vision.so`, lets a game or mod in C, C++,
C# or any language that can call C play haptics, with nothing else for the player to install. It has ready-made
effects, lasting ones you steer while they play, your own sounds or code, the triggers, and the controller's movement.
Start with its [guide](native/guide.md), and download it from
[Releases](https://github.com/Lethal-Lawnmower/haptic-vision/releases). It has been tested on a real controller on
Linux and through Wine, but **not on Windows yet**.

### Make your own

[Making your own](docs/making-your-own.md) explains how to build an effect and connect a game. The
[haptics guide](docs/haptics-guide.md) has the recipes that felt good, and why.

## How it works

- **Motors:** over USB, the DualSense is also a four-channel, 48 kHz sound device. Channels 3 and 4 are the left and
  right motors. Every effect is ordinary audio sent there, which is why it can be so detailed.
- **What hands feel:** most effects sit between about 60 and 330 Hz. Low is a thud, high is a tick. They differ in
  pitch, length, rhythm and side, not only in strength.
- **Timing:** a stream stays open and is fed in small pieces, so an effect starts soon after the event.
- **Triggers and motion:** adaptive triggers and the gyroscope are used through the controller's USB (HID) reports.
- **Adjustable:** strengths, distances and timing are in plain text files with notes, [`haptics.toml`](haptics.toml) and
  [`ideas.toml`](ideas.toml).
- **Steam Controller (2026), untested:** the same effects, sent as 16-bit, 8 kHz sound in HID reports.
- **Switch 2 Pro Controller:** music only, as up to four tones at once. See the [protocol notes](docs/protocol.md).

| Folder | Contents |
|---|---|
| `haptic_vision/` | The Linux program (Python) |
| `native/` | The library for games on Windows and Linux (C++, with a C# file) |
| `docs/` | Guides, research and status; start at the [index](docs/README.md) |
| `examples/` | Sending events from another program |
| `tests/` | Tests that need no controller: `.venv/bin/python -m unittest discover -s tests` |

## Limits

- USB cable only; Bluetooth is not supported.
- The command-line program is for Linux only; the tester app and the library also run on Windows.
- Programs that send ordinary rumble, including Steam Input, can silence the detailed haptics.
- Full-strength rumble can reportedly damage the Switch 2 controller, so the program limits it.

More are listed with the [commands](docs/commands.md#known-limitations) and in the [status](docs/status.md).

## License

Copyright (C) 2026 Lethal-Lawnmower. Haptic Vision is free software: you can redistribute it
and/or modify it under the terms of the GNU General Public License as published by the Free
Software Foundation, version 3. It comes without any warranty. See [LICENSE](LICENSE).

`sounds/wilhelm scream.ogg` is not covered by that license; it is marked CC0 (see [Sound files](docs/commands.md#sound-files)).
No game music or other game files are included: put your own MIDI files in a `midi` folder.

Dependencies, installed separately: pyusb (BSD 3-Clause), mido (MIT), numpy (BSD 3-Clause). The tester app also uses
PySide6 and Qt (LGPL 3), sounddevice and PortAudio (MIT), soundfile (BSD 3-Clause) with libsndfile (LGPL 2.1), and
carries Prism 0.18.3 (MPL 2.0) and Steam Audio 4.8.1 (Apache 2.0); the download includes all their licences.
Protocol facts were learned from public sources listed in
[docs/protocol.md](docs/protocol.md); no code was copied from them.

Not affiliated with Nintendo, Sony, Valve or PopCap.
