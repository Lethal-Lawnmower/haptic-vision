// Haptic Vision for C# game mods (Unity with MelonLoader or BepInEx, and others).
// Put haptic_vision.dll where the game finds it, such as the game's own folder.
// What the numbers mean is explained in haptic_vision.h.

using System.Runtime.InteropServices;
using System.Text;

namespace HapticVision
{
    public static class Haptics
    {
        private const string Dll = "haptic_vision";

        [DllImport(Dll, CallingConvention = CallingConvention.Cdecl)] private static extern void hv_start();
        [DllImport(Dll, CallingConvention = CallingConvention.Cdecl)] private static extern void hv_stop();
        [DllImport(Dll, CallingConvention = CallingConvention.Cdecl)] private static extern int hv_ready();
        [DllImport(Dll, CallingConvention = CallingConvention.Cdecl)] private static extern int hv_status(byte[] text, int size);
        [DllImport(Dll, CallingConvention = CallingConvention.Cdecl)] private static extern void hv_tap(float hz, float fade, float strength, float side);
        [DllImport(Dll, CallingConvention = CallingConvention.Cdecl)] private static extern void hv_grains(float seconds, float perSecond, float lowHz, float highHz, float strength, float side);
        [DllImport(Dll, CallingConvention = CallingConvention.Cdecl)] private static extern void hv_play(float[] samples, int frames);

        public const float Left = 0f, Both = 0.5f, Right = 1f;

        /// <summary>Call once when the mod loads.</summary>
        public static void Start() => hv_start();
        /// <summary>Call when the game closes.</summary>
        public static void Stop() => hv_stop();
        /// <summary>True when effects can be felt now.</summary>
        public static bool Ready => hv_ready() != 0;

        /// <summary>The latest news, for the mod's log: which controller, or why there is none.</summary>
        public static string Status
        {
            get
            {
                var text = new byte[400];
                hv_status(text, text.Length);
                var end = System.Array.IndexOf(text, (byte)0);
                return Encoding.UTF8.GetString(text, 0, end < 0 ? text.Length : end);
            }
        }

        /// <summary>One hit: a thud at 80 Hz, a tick at 300.</summary>
        public static void Tap(float hz, float fade = 0.018f, float strength = 0.8f, float side = Both) => hv_tap(hz, fade, strength, side);

        /// <summary>Loose stuff moving: pouring, stirring, sand, shards.</summary>
        public static void Grains(float seconds, float perSecond = 400, float lowHz = 110, float highHz = 420, float strength = 0.6f, float side = Both)
            => hv_grains(seconds, perSecond, lowHz, highHz, strength, side);

        /// <summary>Your own effect: 48,000 samples a second, left and right taking turns.</summary>
        public static void Play(float[] samples) { if (samples != null) hv_play(samples, samples.Length / 2); }
    }
}
