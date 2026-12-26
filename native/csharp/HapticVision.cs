// Haptic Vision for C# games and mods (Unity with MelonLoader or BepInEx, Godot, MonoGame and others).
// On Windows put haptic_vision.dll where the game finds it, such as the game's own folder; on Linux libhaptic_vision.so.
// What everything means is explained in haptic_vision.h; this file only passes it on.

using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;
using System.Text;

namespace HapticVision
{
    /// <summary>What can be changed on a voice while it plays. The numbers are explained in haptic_vision.h.</summary>
    public enum Setting
    {
        Strength, Side, Speed, Wobble, WobbleDepth, Amount, Rise, Tone, ToneHz, ToneEdge,
        Grit, GritDensity, GritLowHz, GritHighHz, GritShort, GritLong, Air, AirHz, AirBreadth,
        Knock, KnockHz, KnockFade, KnockRate, KnockUneven, KnockRandom
    }

    public enum Trigger { Left, Right, Both }

    /// <summary>A trackpad of the Steam Controller.</summary>
    public enum Touch { Left, Right, Both }

    public enum Controller { None, DualSense, SteamController }

    [Flags]
    public enum Buttons : uint
    {
        Cross = 1 << 0, Circle = 1 << 1, Square = 1 << 2, Triangle = 1 << 3, Up = 1 << 4, Down = 1 << 5, Left = 1 << 6,
        Right = 1 << 7, L1 = 1 << 8, R1 = 1 << 9, L2 = 1 << 10, R2 = 1 << 11, Create = 1 << 12, Options = 1 << 13,
        L3 = 1 << 14, R3 = 1 << 15, PS = 1 << 16, Touchpad = 1 << 17, Mute = 1 << 18
    }

    /// <summary>One reading of the controller; hv_pad in haptic_vision.h.</summary>
    [StructLayout(LayoutKind.Sequential)]
    public struct Pad
    {
        internal int Size;
        public Buttons Buttons;
        public float LeftTrigger, RightTrigger, LeftX, LeftY, RightX, RightY;
        public float TurnX, TurnY, TurnZ, PullX, PullY, PullZ;
        public float Heading, TurnSpeed, NoseUp, LeanRight;
        private int settled, touching1, touching2;
        public float Touch1X, Touch2X, Touch1Y, Touch2Y;
        public bool Settled => settled != 0;
        public bool Touching1 => touching1 != 0;
        public bool Touching2 => touching2 != 0;
    }

    /// <summary>Something that is playing. Safe to use after it has ended; then it does nothing.</summary>
    public readonly struct Voice
    {
        public readonly int Id;
        internal Voice(int id) { Id = id; }
        /// <summary>False if nothing was started, such as when there is no controller.</summary>
        public bool Started => Id != 0;
        public bool Playing => Native.hv_playing(Id) != 0;
        /// <summary>Change a setting smoothly over some seconds.</summary>
        public Voice Set(Setting setting, float value, float seconds = 0f) { Native.hv_set(Id, (int)setting, value, seconds); return this; }
        public float Get(Setting setting) => Native.hv_get(Id, (int)setting);
        /// <summary>Stay silent for this long first. Only for a voice that has just been started.</summary>
        public Voice Delay(float seconds) { Native.hv_delay(Id, seconds); return this; }
        public void Pause(bool paused = true) { if (Id != 0) Native.hv_pause(Id, paused ? 1 : 0); }
        public void End(float seconds = 0f) => Native.hv_end(Id, seconds);
    }

    /// <summary>A sound of your own, loaded once. Call Free when it is no longer needed.</summary>
    public sealed class Sound
    {
        private readonly int id;
        private Sound(int id) { this.id = id; }
        /// <summary>channels is 1 or 2, rate in samples a second. Null if it is not usable.</summary>
        public static Sound FromSamples(float[] samples, int channels, int rate)
        {
            if (samples == null || channels < 1 || channels > 2) return null;
            var id = Native.hv_sound_new(samples, samples.Length / channels, channels, rate);
            return id == 0 ? null : new Sound(id);
        }
        /// <summary>A .wav file. Null if it cannot be used; Haptics.Status says why.</summary>
        public static Sound Load(string path)
        {
            var id = path == null ? 0 : Native.hv_sound_load(Native.Utf8(path));
            return id == 0 ? null : new Sound(id);
        }
        public Voice Play(float strength = 1f, float side = Haptics.Both, bool loop = false) => new Voice(Native.hv_sound_play(id, loop ? 1 : 0, strength, side));
        public void Free() => Native.hv_sound_free(id);
    }

    public static class Haptics
    {
        public const float Left = 0f, Both = 0.5f, Right = 1f;

        /// <summary>Call once when the game or mod loads.</summary>
        public static void Start() => Native.hv_start();
        /// <summary>Call when the game closes.</summary>
        public static void Stop() => Native.hv_stop();
        /// <summary>True when effects can be felt now.</summary>
        public static bool Ready => Native.hv_ready() != 0;
        /// <summary>The controller that plays now.</summary>
        public static Controller Playing => (Controller)Native.hv_controller();
        /// <summary>Which one plays when both are connected.</summary>
        public static void Prefer(Controller controller) => Native.hv_prefer((int)controller);
        public static int Version => Native.hv_version();

        /// <summary>The latest news, for the log: which controller, or why there is none.</summary>
        public static string Status
        {
            get
            {
                var text = new byte[400];
                Native.hv_status(text, text.Length);
                var end = Array.IndexOf(text, (byte)0);
                return Encoding.UTF8.GetString(text, 0, end < 0 ? text.Length : end);
            }
        }

        /// <summary>The player's own strength setting for everything, 0 to 1.</summary>
        public static void Master(float strength) => Native.hv_master(strength);
        public static void PauseAll(bool paused) => Native.hv_pause(0, paused ? 1 : 0);
        public static void EndAll(float seconds = 0f) => Native.hv_end_all(seconds);

        /// <summary>Everything started inside `start` begins at exactly the same moment.</summary>
        public static void Together(Action start)
        {
            Native.hv_hold(1);
            try { start(); } finally { Native.hv_hold(0); }
        }

        /// <summary>One hit: a thud at 80 Hz, a tick at 300.</summary>
        public static Voice Tap(float hz, float fade = 0.018f, float strength = 0.8f, float side = Both) => new Voice(Native.hv_tap(hz, fade, strength, side));
        /// <summary>Loose stuff moving: pouring, stirring, sand, shards.</summary>
        public static Voice Grains(float seconds, float perSecond = 400, float lowHz = 110, float highHz = 420, float strength = 0.6f, float side = Both)
            => new Voice(Native.hv_grains(seconds, perSecond, lowHz, highHz, strength, side));
        /// <summary>A ready-made one-time effect, such as "explosion".</summary>
        public static Voice Effect(string name, float strength = 0.8f, float side = Both) => new Voice(Native.hv_effect(Native.Utf8(name), strength, side));
        /// <summary>A lasting effect to steer while it plays, such as "gravel" or "engine". Ends with Voice.End.</summary>
        public static Voice Live(string name, float strength = 0.8f, float side = Both) => new Voice(Native.hv_live(Native.Utf8(name), strength, side));
        /// <summary>Your own effect, once: 48,000 samples a second, left and right taking turns.</summary>
        public static Voice Play(float[] samples) => new Voice(samples == null ? 0 : Native.hv_play(samples, samples.Length / 2));

        /// <summary>Make the vibration yourself while it plays. `fill` gets 480 numbers to set: 240 left/right pairs at
        /// 48,000 a second. It runs on the library's own thread, so be quick, use no game objects and throw nothing.</summary>
        public static Voice Custom(Action<float[]> fill, float strength = 1f, float side = Both)
        {
            if (fill == null) return default;
            float[] block = null;
            Native.Make make = (stereo, frames, user) =>
            {
                if (block == null || block.Length != frames * 2) block = new float[frames * 2];
                Array.Clear(block, 0, block.Length);
                try { fill(block); } catch (Exception) { Array.Clear(block, 0, block.Length); }
                Marshal.Copy(block, 0, stereo, block.Length);
            };
            lock (makers)
            {
                makers.RemoveAll(old => Native.hv_playing(old.Key) == 0);
                var id = Native.hv_custom(make, IntPtr.Zero, strength, side);
                if (id != 0) makers.Add(new KeyValuePair<int, Native.Make>(id, make));  // .NET must not clean it up while it plays
                return new Voice(id);
            }
        }
        private static readonly List<KeyValuePair<int, Native.Make>> makers = new List<KeyValuePair<int, Native.Make>>();

        public static string[] EffectNames => Names(Native.hv_effect_name);
        public static string[] LiveNames => Names(Native.hv_live_name);

        public static bool TriggerOff(Trigger which) => Native.hv_trigger_off((int)which) != 0;
        /// <summary>Push back from zone start (0 to 9) on, with strength 1 to 8.</summary>
        public static bool TriggerResist(Trigger which, int start, int strength) => Native.hv_trigger_resist((int)which, start, strength) != 0;
        /// <summary>A strength from 0 to 8 for each of the ten zones.</summary>
        public static bool TriggerZones(Trigger which, byte[] ten) => ten != null && ten.Length == 10 && Native.hv_trigger_zones((int)which, ten) != 0;
        /// <summary>A wall that gives way, like a gun: start 2 to 7, end after it up to 8, strength 1 to 8.</summary>
        public static bool TriggerWall(Trigger which, int start, int end, int strength) => Native.hv_trigger_wall((int)which, start, end, strength) != 0;
        /// <summary>Hammer against the finger in the given zones, rate times a second.</summary>
        public static bool TriggerHammer(Trigger which, byte[] ten, int rate) => ten != null && ten.Length == 10 && Native.hv_trigger_hammer((int)which, ten, rate) != 0;
        /// <summary>A tone under a thumb, on a Steam Controller. False if none is playing: use the grips then.</summary>
        public static bool TouchTone(Touch which, float hz, float seconds, float strength, float delay = 0f) => Native.hv_touch_tone((int)which, hz, seconds, strength, delay) != 0;
        /// <summary>From one pitch to another, starting and ending softly.</summary>
        public static bool TouchSlide(Touch which, float fromHz, float toHz, float seconds, float strength, float delay = 0f) => Native.hv_touch_slide((int)which, fromHz, toHz, seconds, strength, delay) != 0;
        public static bool TouchClick(Touch which, bool strong, float strength, float delay = 0f) => Native.hv_touch_click((int)which, strong ? 1 : 0, strength, delay) != 0;
        /// <summary>Ends what plays on the trackpads and forgets what is still to come.</summary>
        public static void TouchEnd() => Native.hv_touch_end();
        public static bool TriggerRaw(Trigger which, byte[] eleven) => eleven != null && eleven.Length == 11 && Native.hv_trigger_raw((int)which, eleven) != 0;

        /// <summary>The newest reading of the controller's buttons, sticks and movement. False if there is none yet.</summary>
        public static bool Read(out Pad pad)
        {
            pad = default;
            pad.Size = Marshal.SizeOf(typeof(Pad));
            return Native.hv_read(ref pad) != 0;
        }

        private static string[] Names(Func<int, IntPtr> at)
        {
            var count = 0;
            while (at(count) != IntPtr.Zero) ++count;
            var names = new string[count];
            for (var i = 0; i < count; ++i) names[i] = Marshal.PtrToStringAnsi(at(i));  // plain letters only
            return names;
        }
    }

    internal static class Native
    {
        private const string Dll = "haptic_vision";
        private const CallingConvention C = CallingConvention.Cdecl;

        [UnmanagedFunctionPointer(C)] internal delegate void Make(IntPtr stereo, int frames, IntPtr user);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_custom(Make make, IntPtr user, float strength, float side);

        internal static byte[] Utf8(string text) => Encoding.UTF8.GetBytes((text ?? "") + "\0");

        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_version();
        [DllImport(Dll, CallingConvention = C)] internal static extern void hv_start();
        [DllImport(Dll, CallingConvention = C)] internal static extern void hv_stop();
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_ready();
        [DllImport(Dll, CallingConvention = C)] internal static extern void hv_prefer(int controller);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_controller();
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_touch_tone(int which, float hz, float seconds, float strength, float delay);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_touch_slide(int which, float fromHz, float toHz, float seconds, float strength, float delay);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_touch_click(int which, int strong, float strength, float delay);
        [DllImport(Dll, CallingConvention = C)] internal static extern void hv_touch_end();
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_status(byte[] text, int size);
        [DllImport(Dll, CallingConvention = C)] internal static extern void hv_set(int voice, int setting, float value, float seconds);
        [DllImport(Dll, CallingConvention = C)] internal static extern float hv_get(int voice, int setting);
        [DllImport(Dll, CallingConvention = C)] internal static extern void hv_end(int voice, float seconds);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_playing(int voice);
        [DllImport(Dll, CallingConvention = C)] internal static extern void hv_pause(int voice, int paused);
        [DllImport(Dll, CallingConvention = C)] internal static extern void hv_delay(int voice, float seconds);
        [DllImport(Dll, CallingConvention = C)] internal static extern void hv_hold(int on);
        [DllImport(Dll, CallingConvention = C)] internal static extern void hv_end_all(float seconds);
        [DllImport(Dll, CallingConvention = C)] internal static extern void hv_master(float strength);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_tap(float hz, float fade, float strength, float side);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_grains(float seconds, float perSecond, float lowHz, float highHz, float strength, float side);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_effect(byte[] name, float strength, float side);
        [DllImport(Dll, CallingConvention = C)] internal static extern IntPtr hv_effect_name(int index);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_live(byte[] name, float strength, float side);
        [DllImport(Dll, CallingConvention = C)] internal static extern IntPtr hv_live_name(int index);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_play(float[] samples, int frames);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_sound_new(float[] samples, int frames, int channels, int rate);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_sound_load(byte[] path);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_sound_play(int sound, int loop, float strength, float side);
        [DllImport(Dll, CallingConvention = C)] internal static extern void hv_sound_free(int sound);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_trigger_off(int which);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_trigger_resist(int which, int start, int strength);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_trigger_zones(int which, byte[] ten);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_trigger_wall(int which, int start, int end, int strength);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_trigger_hammer(int which, byte[] ten, int rate);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_trigger_raw(int which, byte[] eleven);
        [DllImport(Dll, CallingConvention = C)] internal static extern int hv_read(ref Pad pad);
    }
}
