# Guide for game developers

`haptic_vision.h` is the exact reference. This explains how to use it well. C# names are the same without `hv_`, in
`Haptics`, `Voice` and `Sound`.

## Voices
Everything that plays is a **voice** with a number. Keep the number to change it later:
- `hv_set(voice, setting, value, seconds)` moves a setting there smoothly. With 0 seconds it is as quick as is possible
  without a click. Calling it every frame is fine.
- `hv_end(voice, seconds)` fades it out. `hv_pause` stops it for a while; voice 0 means all of them.
- A number whose voice has ended does nothing, so you need no checks.

Four settings work on every voice: `HV_STRENGTH`, `HV_SIDE`, `HV_SPEED` and the sway, `HV_WOBBLE` with
`HV_WOBBLE_DEPTH`.

Without a controller, one-time effects are skipped and lasting ones wait, so your game needs no special case.

## Steering a lasting effect
`hv_live` starts something that lasts. `HV_AMOUNT`, from 0 to 1, is the one to drive from your game: the speed of a
ball, the throttle, how hard it rains. At 0 it is silent.

Each one is a mix of four layers, and every part can be changed:

| Layer | Feels like | Settings |
| --- | --- | --- |
| tone | a hum or a motor | strength, pitch, smooth or buzzy |
| grit | sand, rain, rough rope | strength, taps a second, lowest and highest pitch, shortest and longest tap |
| air | wind, water, breath | strength, pitch, how wide the rush is |
| knock | boards, joints, rotor blades | strength, pitch, length, times a second, how uneven, how random |

To build your own, start from `tone`, `grit`, `air` or `knocks` and add the others. A wet engine:

```c
hv_hold(1);
hv_voice v = hv_live("engine", 0.8f, 0.5f);
hv_set(v, HV_GRIT, 0.4f, 0);
hv_set(v, HV_GRIT_DENSITY, 150, 0);
hv_hold(0);
```

## Exact timing
Voices started between `hv_hold(1)` and `hv_hold(0)` begin together. `hv_delay` then places each one exactly, however
uneven the game's frames are:

```c
hv_hold(1);
for (int i = 0; i < 4; ++i) hv_delay(hv_effect("step-wood", 0.8f, i % 2), 0.4f * i);
hv_hold(0);
```

## Your own sounds
- `hv_sound_load` reads a `.wav` once; `hv_sound_play` plays it as often as you like, once or looped. Sound above
  about 400 Hz is hardly felt, so low, simple recordings work best.
- `hv_sound_new` takes samples from memory, and `hv_play` plays some once.
- `hv_custom` calls your function for more samples while it plays. It must be quick and must not wait for the game.

## The Steam Controller (2026)
It works without changes: every voice is felt in its grips, a little softened so that it feels like on a DualSense. If both
are connected the DualSense plays, unless you call `hv_prefer(HV_STEAM_CONTROLLER)`. It has no trigger effects, and
`hv_read` does not read it yet.

It has two more motors, under the trackpads. They play short tones, apart from the mix, and are good for what the player
should not confuse with the world:

```c
if (!hv_touch_tone(HV_LEFT, 170, 0.03f, 1, 0))      /* turn left: a short pulse under the left thumb */
    hv_tap(180, 0.018f, 0.6f, 0);                   /* no Steam Controller, so in the left hand */
```

- Players often have their thumbs on the sticks. A trackpad is then felt through the shell: that it plays, its rhythm and
  its pitch come through, but not which side. If the side matters, play something in that grip as well.
- It must be connected by cable. The wireless puck and Bluetooth do not work yet.
- **Under Proton** the game cannot reach it unless these are set for the game, for example in its launch options:
  `PROTON_ENABLE_HIDRAW=0x28DE/0x1302`, `SDL_JOYSTICK_HIDAPI_STEAM=0` (otherwise the game sees two controllers), and
  `SDL_GAMECONTROLLER_IGNORE_DEVICES` without `0x28de/0x1302`. Steam fills that last one when it starts a game, so a
  small script has to take it out.
- **On Linux without Steam**, the system stops offering it as an ordinary game controller while the library has it open.

## Triggers
A trigger keeps its effect until you change it, and `hv_stop` releases both.
- `hv_trigger_resist`: pushes back from a point on. A brake.
- `hv_trigger_wall`: a wall that gives way. A gun.
- `hv_trigger_zones`: ten strengths along the pull. A bow.
- `hv_trigger_hammer`: beats against the finger. A machine gun.
- `hv_trigger_raw`: the controller's own eleven bytes, unchecked.

If the game or Steam also sets the triggers, whoever writes last wins.

## Reading the controller
`hv_read` gives the sticks, buttons, touchpad and movement. Useful for feeling your way around:
- `heading`: degrees turned to the right. It drifts slowly, so compare it with a moment ago, not an hour ago.
- `nose_up` and `lean_right`: how it is held. They never drift.

Reading does not take the controller away from the game. Neither triggers nor reading need `hv_start`.

## Testing without a controller
Call `hv_render` instead of `hv_start`. It returns what would be felt, so you can check it in a test or record it.

## Making it feel good
- Let things differ by pitch, length and rhythm, not only by strength.
- About 60 Hz is a thud and 330 Hz a tick.
- Leave gaps. Two or three things at once is the limit.
- Use the sides for direction: left hand, right hand, or both for straight ahead.
- Give the player a strength setting, and pass it to `hv_master`.

More in [making your own](../docs/making-your-own.md).

## Ready-made one-time effects
They are starting points. `hv_effect(name, strength, side)`:
- `tick`: a tiny dry tick, as for a menu
- `click`: something snaps into place
- `unclick`: and out of place again, softer
- `thud`: something heavy is put down
- `knock`: knuckles on wood
- `lock-on`: a low double beat that cannot be mistaken for a search pulse
- `heartbeat`: one beat of a heart
- `success`: three rising notes
- `failure`: two falling, dull notes
- `pickup`: two quick rising ticks
- `warning`: three firm, even pulses
- `step-sand`: one footstep on sand
- `step-gravel`: one footstep on gravel
- `step-snow`: one footstep in deep snow
- `step-wood`: one footstep on boards, heel then toe
- `step-metal`: one footstep on ringing metal
- `step-water`: one footstep in shallow water
- `trampoline`: land, sink in, and be thrown off
- `pogo`: a tight spring with clicking coils
- `jelly`: a soft landing that wobbles on
- `ball`: a rubber ball dropped, bouncing until it settles
- `swoosh-right`: something sweeps past from left to right
- `swoosh-left`: and from right to left
- `swish-right`: a quick swing, as of a sword, to the right
- `swish-left`: and to the left
- `spring-steel`: a steel rod let go: a short, high ring
- `spring-rubber`: hard rubber let go: one dull push back
- `spring-coil`: a coil spring let go: a long, climbing ring
- `spring-jelly`: jelly let go: slow and sagging
- `spring-ruler`: a floppy ruler let go: a fast flutter
- `wobble-coil`: a coil spring swinging from hand to hand
- `wobble-jelly`: jelly wobbling from hand to hand
- `wobble-ruler`: a floppy ruler fluttering from hand to hand
- `bubble-pop`: one bubble of bubble wrap
- `stick-snap`: a dry stick bends, creaks and snaps
- `jar-open`: a tight jar lid sticks three times, then opens
- `rubber-band`: a rubber band stretches and slips off
- `tug-a`: an experiment: vibration that may feel like a pull one way
- `tug-b`: and the other way
- `creak`: a rope or a door under load
- `scoop`: one dig through sand
- `explosion`: a blast with debris
- `shatter`: a crack, then falling pieces
- `gunshot`: one sharp, heavy shot
- `bowstring`: the string snaps and hums
- `rail-joint`: a train wheel crossing a joint
- `thunder`: a far roll, four seconds
- `lightning`: a close strike, then the roll
- `splash`: something falls in water
- `puff`: a soft puff of air
- `falling`: a drop in the stomach: the tone falls away

## Ready-made lasting effects
`hv_live(name, strength, side)`, then `hv_set`:
- `tone`: a steady tone
- `grit`: many tiny random taps
- `air`: rushing air
- `knocks`: separate, regular knocks
- `sand`: rolling or sliding over sand
- `gravel`: over gravel
- `grass`: through grass
- `boards`: over wooden boards
- `grating`: over a metal grating
- `ice`: gliding over ice: almost nothing
- `mud`: through thick mud
- `water`: through shallow water
- `rope`: rough rope sliding through the hands
- `ratchet`: a ratchet turning: even, crisp ticks
- `foam`: squeezing foam: many tiny soft grains
- `leather`: bending stiff leather: uneven creaks
- `stick`: bending a dry stick, before it snaps
- `rusty-hinge`: a rusty hinge: it sticks and slips
- `wet-glass`: a finger squeaking over wet glass
- `bolt`: a heavy bolt thrown about in a box
- `marbles`: marbles shaken in a box
- `matches`: a box of matches shaken
- `loose-hinge`: something with too much play, rattling
- `rain`: rain on the hands
- `wind`: wind: amount is the gust
- `engine`: a car engine: amount goes from idling to full speed
- `helicopter`: rotor blades
- `train`: inside a train
- `drill`: a drill biting
- `pulse`: a search pulse: HV_KNOCK_RATE says how near
- `hum`: a soft presence, such as a magic item or a machine nearby

## Building
`./build.sh` makes everything in `native/build/`. `./build.sh windows` needs mingw-w64; `./build.sh linux` needs g++ and
the development files of PulseAudio and ALSA.

A Linux library runs only on systems as new as the one it was built on. To reach older ones, build against an older
Debian: unpack these Debian 11 packages into one folder, make the absolute links in its
`usr/lib/x86_64-linux-gnu` relative, and run `SYSROOT=that-folder ./build.sh linux` (needs clang and lld). The result
needs glibc 2.30 or newer (2019).

`libc6 libc6-dev linux-libc-dev libgcc-10-dev libgcc-s1 libstdc++-10-dev libstdc++6 libpulse-dev libpulse0
libasound2-dev libcrypt1 libglib2.0-dev`

Then test: `python -m unittest tests.test_native`, from the project's folder.
