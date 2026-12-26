# Haptic Vision for games

One library that lets a game or mod play on a PS5 DualSense or a 2026 Steam Controller connected by USB cable, on
**Windows and Linux**, with the same functions on both. Players install nothing else.

| System | File |
| --- | --- |
| Windows, 64-bit (most games) | `windows-x64/haptic_vision.dll` |
| Windows, 32-bit | `windows-x86/haptic_vision.dll` |
| Linux, 64-bit | `linux-x64/libhaptic_vision.so` |

For a Windows game running through Proton, use the Windows file.

**What you can do:** play 51 ready-made effects; start 31 lasting ones (gravel, engine, rain, rope and so on) and steer
them while they play; build your own from tone, grit, air and knocks; play your own samples or `.wav` files; make the
vibration yourself in a callback; set the triggers' resistance; read the buttons, touchpad and movement.

**Steam Controller, 2026-12-26 (0.5.0):** tested with a pretend controller (`tests/test_native_steam.py`) and played on a
real one by a blind player: the Linux file directly, and footsteps, rain, landings and trackpad tones were judged good.
The Windows file finds and opens it under Proton. **Not run on Windows itself, nor in a game, yet.**

**State, 2026-12-14 (0.3.0):**
- Linux: tested without a controller (`tests/test_native.py`) and played on a real DualSense, from C and C#.
- Windows: both files played on a real DualSense under Wine on Linux. **Not run on Windows itself yet.**
- The triggers accept their effects, and the bytes equal those of the Python version, which was felt. Nobody has
  felt them through this library yet. The 24 spring, press, rattle and slip textures were played on a
  controller through it and judged good; most other effects were only felt in the Python version.
- Not used in a finished game yet.

## Try it first
Connect the controller and run `try_it` (Windows: `try_it.exe`), next to the library. It says each step in text.
- `try_it list` names every effect.
- `try_it explosion` plays one. `try_it gravel 0` plays it in the left hand, slow to fast; 1 is the right hand.
- `try_it read` tells what the controller reports, such as how it is held.

If it finds no controller, it says why.

## Start here
In C or C++, include `haptic_vision.h` and link the library, or look the functions up while running:

```c
hv_start();                                         /* once, when the game starts */
hv_effect("explosion", 0.9f, 0.5f);                 /* name, strength, side: 0 left, 0.5 both, 1 right */

hv_voice ball = hv_live("gravel", 0.8f, 0.5f);      /* lasts until you end it */
hv_set(ball, HV_AMOUNT, speed, 0.05f);              /* every frame: how fast it rolls, 0 to 1 */
hv_set(ball, HV_SIDE, 1.0f, 0.5f);                  /* over to the right hand in half a second */
hv_end(ball, 0.2f);

hv_stop();                                          /* when the game closes */
```

In C# (Unity with MelonLoader or BepInEx, Godot, MonoGame), put the library in the game's folder, next to the game,
and add `csharp/HapticVision.cs` to your project:

```csharp
using HapticVision;

Haptics.Start();
Haptics.Effect("explosion", 0.9f);
var ball = Haptics.Live("gravel");
ball.Set(Setting.Amount, speed, 0.05f).Set(Setting.Side, Haptics.Right, 0.5f);
ball.End(0.2f);
Haptics.Stop();
```

Log `hv_status` (C#: `Haptics.Status`) a few seconds after starting: it says which controller is used, or why none is.

The [guide](guide.md) explains everything else. Any language that can call C functions can use the library.

## If nothing is felt
- It must be a USB cable, not Bluetooth.
- **Windows:** in the sound settings, the controller must be enabled and set up as **Quadraphonic**. Stereo leaves out
  the motors. If Windows made it the normal sound output, choose your headphones or speakers again: while it is the
  normal output the library leaves its volume alone, so effects may be weak.
- **Linux:** the controller's sound profile must be the one with four channels, usually called "Direct". The
  library raises the controller's volume by itself and puts it back.
- **Windows games under Proton:** the library cannot raise the controller's own volume from there, so effects can be
  very weak or missing until you turn it up in Linux.
- Turn off Steam Input for the game. Any program that sends ordinary rumble can silence the motors.

`status` names the first three problems when it sees them.

## Files and licence
`engine` mixes, `library` holds the ready-made effects, `pad_output_*` plays to a DualSense, `steam_pad` to a Steam
Controller, `choice.h` says which of the two, and `controls*` handles triggers, buttons and movement. Building is
explained at the end of the [guide](guide.md). `effects.*` came from Bejeweled 3 Access, as did the start of `pad_output_windows.cpp`; that mod keeps its own copies.

GPL 3 (version 3 only), like the rest of Haptic Vision: a game or mod that includes this must share its source under a
compatible licence. The Windows files contain GCC runtime code (GPL 3 with the GCC Runtime Library Exception) and
mingw-w64 runtime code, whose notice is in `licenses/`. The Linux file contains GCC runtime code only; it uses the
system's PulseAudio and ALSA libraries if they are there.
