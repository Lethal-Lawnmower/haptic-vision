# Haptic Vision for Windows games

One file, `haptic_vision.dll`, lets a game mod play on a PS5 DualSense connected by USB cable. Players install
nothing else. Use the `x64` folder for a 64-bit game (most Unity games) and `x86` for a 32-bit one.

**State, 2026-12-13:** both versions played the demonstration on a real DualSense under Wine on Linux, and the
recording shows the right hands at the right times. **Not run on Windows yet.** The C# file compiles; it has not
been used in a game.

## Try it first
Connect the controller by USB cable and run `try_it.exe` next to the DLL. It says each step in text: a thud in the
left hand, a tick in the right, pouring in both, a buzz in the left. If it finds no controller, it says why.

## In a C# mod (MelonLoader, BepInEx)
1. Put `haptic_vision.dll` in the game's folder, next to the game's exe.
2. Add `csharp/HapticVision.cs` to the mod.
3. Call `Haptics.Start()` when the mod loads and `Haptics.Stop()` when the game closes. Log `Haptics.Status`.

```csharp
using HapticVision;

Haptics.Tap(80, 0.05f, 0.9f);                  // something heavy put down
Haptics.Tap(300, 0.005f, 0.6f, Haptics.Right); // a small tick on the right
Haptics.Grains(1.5f, 500);                     // pouring for a second and a half
```

Any other language can call the functions in `haptic_vision.h`.

Hints: make things differ by pitch, length and number of taps, not only strength; leave gaps; two or three things
at once is the limit. More in [../docs/making-your-own.md](../docs/making-your-own.md).

## If nothing is felt
- It must be a USB cable, not Bluetooth.
- In Windows' sound settings the controller must be set up as **Quadraphonic**. Stereo leaves out the motors, and
  `Status` says so.
- Turn off Steam Input for the game. Any program that sends ordinary rumble can silence the motors.
- If Windows makes the controller the normal sound output, choose your headphones or speakers again. While it is
  the normal output, this library leaves its volume alone, so effects may be weak.

On Linux under Proton the effects can be very weak, because the desktop's volume for the controller applies.

## Building and source
`./build.sh` needs mingw-w64. `effects.*` and `pad_output.*` are the same files as in Bejeweled 3 Access
(`src/haptics`); change both together. Facts about the controller and their sources are in that project's
`docs/haptics.md`.

GPL 3 (version 3 only), like the rest of Haptic Vision: a mod that includes this must share its source under a
compatible license. The DLL contains GCC runtime code (GPL 3 with the GCC Runtime Library Exception) and mingw-w64
runtime code; their notice is in `licenses/`.
