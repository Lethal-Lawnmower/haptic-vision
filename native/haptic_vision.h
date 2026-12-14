/* Haptic Vision for Windows games: feel things on a PS5 DualSense connected by USB cable.
 *
 * Every function except hv_stop returns at once, and all may be called from any thread. Nothing is sent to any
 * other sound device, and the controller is never written to.
 *
 * side: 0 left hand, 0.5 both, 1 right hand. strength: 0 to 1.
 * Pitch: what hands feel best is about 60 (a thud) to 330 Hz (a tick).
 */
#ifndef HAPTIC_VISION_H
#define HAPTIC_VISION_H

#ifdef HAPTIC_VISION_BUILD
#define HV_API __declspec(dllexport)
#else
#define HV_API __declspec(dllimport)
#endif

#ifdef __cplusplus
extern "C" {
#endif

/* Call once when the game starts. The controller may be plugged in later. */
HV_API void __cdecl hv_start(void);
/* Call when the game closes, so the controller's volume is put back. Waits for that, half a second at most. */
HV_API void __cdecl hv_stop(void);
/* 1 when effects can be felt now, otherwise 0. */
HV_API int __cdecl hv_ready(void);
/* Copies the latest news (such as why the controller was not found) as UTF-8 text.
 * Returns how many bytes it needs, with the closing zero. */
HV_API int __cdecl hv_status(char* text, int size);

/* One hit. fade is in seconds: 0.005 is a dry tick, 0.05 a soft thud, 0.15 rings. */
HV_API void __cdecl hv_tap(float hz, float fade, float strength, float side);
/* Loose stuff moving: sand, pouring, stirring, shards. per_second is how many tiny taps, 100 to 900. */
HV_API void __cdecl hv_grains(float seconds, float per_second, float low_hz, float high_hz, float strength, float side);
/* Your own effect: 48,000 samples a second, left and right taking turns, from -1 to 1. */
HV_API void __cdecl hv_play(const float* samples, int frames);

#ifdef __cplusplus
}
#endif
#endif
