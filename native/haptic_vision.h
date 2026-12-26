/* Haptic Vision for games, on Windows and Linux: make a PS5 DualSense or a 2026 Steam Controller, connected by USB cable,
 * feel things.
 * The same functions work on both. docs: native/README.md and native/guide.md.
 *
 * Every function returns at once except hv_stop, and all may be called from any thread.
 *
 * side:     0 left hand, 0.5 both, 1 right hand, and anything between.
 * strength: 0 to 1. Up to 4 is accepted and pushes harder, at the cost of detail.
 * Pitch:    hands feel best from about 60 Hz (a thud) to 330 Hz (a tick).
 *
 * The normal sound device is never used. Nothing is written to a DualSense itself unless you use the triggers. A Steam
 * Controller has no sound device, so there everything is written to it.
 */
#ifndef HAPTIC_VISION_H
#define HAPTIC_VISION_H

#if defined(_WIN32)
#define HV_CALL __cdecl
#if defined(HAPTIC_VISION_BUILD)
#define HV_API __declspec(dllexport)
#else
#define HV_API __declspec(dllimport)
#endif
#else
#define HV_CALL
#define HV_API __attribute__((visibility("default")))
#endif

#ifdef __cplusplus
extern "C" {
#endif

/* ---- Starting and stopping ------------------------------------------------------------------------------- */

/* 500 for this version, 0.5.0. A library without this function is 0.1. */
HV_API int HV_CALL hv_version(void);
/* Call once when the game starts. The controller may be plugged in later, or again. */
HV_API void HV_CALL hv_start(void);
/* Call when the game closes: ends everything, releases the triggers and puts the controller's volume back.
 * Waits for that, half a second at most. */
HV_API void HV_CALL hv_stop(void);
/* 1 when effects can be felt now, otherwise 0. */
HV_API int HV_CALL hv_ready(void);
/* Which controller plays when both are connected. The DualSense, unless you say otherwise; may change at any time. */
enum { HV_DUALSENSE = 1, HV_STEAM_CONTROLLER = 2 };
HV_API void HV_CALL hv_prefer(int controller);
/* The one that plays now, or 0. */
HV_API int HV_CALL hv_controller(void);
/* Copies the latest news (such as why the controller was not found) as UTF-8 text.
 * Returns how many bytes it needs, with the closing zero. */
HV_API int HV_CALL hv_status(char* text, int size);

/* ---- Voices ---------------------------------------------------------------------------------------------- */

/* Anything that plays is a voice. Its number lets you change it while it plays; 0 means nothing was started.
 * An old number is safe to use: it does nothing. One-time effects are skipped (0) while there is no controller.
 * Lasting ones (hv_live, hv_custom, looped sounds) are kept, and are felt once it is connected. */
typedef int hv_voice;

/* Everything that can be set. The first four work on every voice, the rest only on hv_live. */
enum {
    HV_STRENGTH = 0,
    HV_SIDE = 1,
    HV_SPEED = 2,          /* 1 is normal. A sound plays faster and higher; hv_live gets higher. 0.05 to 20 */
    HV_WOBBLE = 3,         /* times a second its strength sways */
    HV_WOBBLE_DEPTH = 4,   /* how much, 0 to 1 */

    HV_AMOUNT = 5,         /* 0 to 1: how fast it moves, how hard it rains... Scales everything below */
    HV_RISE = 6,           /* octaves the pitch climbs from amount 0 to 1 */

    HV_TONE = 7,           /* strength of a steady tone */
    HV_TONE_HZ = 8,
    HV_TONE_EDGE = 9,      /* 0 is smooth, 1 is rich and buzzy */

    HV_GRIT = 10,          /* strength of many tiny random taps: sand, rain, rough rope */
    HV_GRIT_DENSITY = 11,  /* taps a second, 1 to 2000 */
    HV_GRIT_LOW_HZ = 12,   /* each gets a random pitch between these two */
    HV_GRIT_HIGH_HZ = 13,
    HV_GRIT_SHORT = 14,    /* and fades within a random time between these two, in seconds */
    HV_GRIT_LONG = 15,

    HV_AIR = 16,           /* strength of rushing air: wind, water, breath */
    HV_AIR_HZ = 17,
    HV_AIR_BREADTH = 18,   /* Hz. 5 is nearly a whistle, 100 is a wide rush */

    HV_KNOCK = 19,         /* strength of separate knocks: boards, rail joints, engine strokes */
    HV_KNOCK_HZ = 20,
    HV_KNOCK_FADE = 21,    /* seconds */
    HV_KNOCK_RATE = 22,    /* a second, at amount 1 */
    HV_KNOCK_UNEVEN = 23,  /* 0 to 1: how much their strength varies */
    HV_KNOCK_RANDOM = 24,  /* 0 is like a clock, 1 comes at random moments */

    HV_SETTING_COUNT = 25
};

/* Change a voice. It gets there smoothly over `seconds`; 0 is as quick as is possible without a click. */
HV_API void HV_CALL hv_set(hv_voice voice, int setting, float value, float seconds);
/* What it is set to now, on the way if it is still changing. 0 if the voice has ended. */
HV_API float HV_CALL hv_get(hv_voice voice, int setting);
/* Fade out over `seconds` and end. */
HV_API void HV_CALL hv_end(hv_voice voice, float seconds);
/* 1 while it plays, waits or is paused. */
HV_API int HV_CALL hv_playing(hv_voice voice);
/* Pause or continue one voice, or with voice 0 all of them, such as in the game's pause menu. */
HV_API void HV_CALL hv_pause(hv_voice voice, int paused);
/* Keep a voice you have just started silent for this long. Exact, so you can lay out a rhythm ahead of time. */
HV_API void HV_CALL hv_delay(hv_voice voice, float seconds);
/* Voices started between hv_hold(1) and hv_hold(0) begin at the same moment, with their settings and delays. */
HV_API void HV_CALL hv_hold(int on);
HV_API void HV_CALL hv_end_all(float seconds);
/* The player's own strength setting for everything, 0 to 1. */
HV_API void HV_CALL hv_master(float strength);

/* ---- One-time effects ------------------------------------------------------------------------------------ */

/* One hit. fade is in seconds: 0.005 is a dry tick, 0.05 a soft thud, 0.15 rings. */
HV_API hv_voice HV_CALL hv_tap(float hz, float fade, float strength, float side);
/* Loose stuff moving: sand, pouring, stirring, shards. per_second is how many tiny taps, 100 to 900. */
HV_API hv_voice HV_CALL hv_grains(float seconds, float per_second, float low_hz, float high_hz, float strength, float side);
/* A ready-made effect by name, such as "explosion" or "step-gravel". */
HV_API hv_voice HV_CALL hv_effect(const char* name, float strength, float side);
/* List them: from 0, until hv_effect_name returns NULL. The texts stay valid. */
HV_API const char* HV_CALL hv_effect_name(int index);
HV_API const char* HV_CALL hv_effect_about(int index);

/* ---- Lasting effects you steer while they play ----------------------------------------------------------- */

/* "tone", "grit", "air", "knocks", or a ready-made mix such as "gravel", "engine" or "rope". It starts with
 * HV_AMOUNT at 1 and lasts until hv_end. Change any setting, so a ready-made one is only a starting point. */
HV_API hv_voice HV_CALL hv_live(const char* name, float strength, float side);
HV_API const char* HV_CALL hv_live_name(int index);
HV_API const char* HV_CALL hv_live_about(int index);

/* ---- Your own sounds ------------------------------------------------------------------------------------- */

/* Play once: 48,000 samples a second, left and right taking turns, from -1 to 1. At most a minute. */
HV_API hv_voice HV_CALL hv_play(const float* samples, int frames);

/* Or load it once and play it often. channels is 1 or 2; rate is in samples a second. At most ten minutes.
 * Returns its number, or 0 if it is not usable. The samples are copied. */
typedef int hv_sound;
HV_API hv_sound HV_CALL hv_sound_new(const float* samples, int frames, int channels, int rate);
/* A .wav file (16, 24 or 32 bit, or float; UTF-8 path). 0 if it cannot be read; hv_status says why. */
HV_API hv_sound HV_CALL hv_sound_load(const char* path);
HV_API hv_voice HV_CALL hv_sound_play(hv_sound sound, int loop, float strength, float side);
/* What is still playing plays on. */
HV_API void HV_CALL hv_sound_free(hv_sound sound);

/* Make it yourself while it plays: fill `stereo` with `frames` left/right pairs at 48,000 a second.
 * Called on the library's own thread, 240 frames at a time, and it must be quick. It may start and change voices, but
 * must not wait for another thread of the game, nor call hv_start, hv_stop or hv_render. After hv_end(voice, 0)
 * returns, it is never called again. */
typedef void(HV_CALL* hv_make)(float* stereo, int frames, void* user);
HV_API hv_voice HV_CALL hv_custom(hv_make make, void* user, float strength, float side);

/* ---- Triggers (DualSense) -------------------------------------------------------------------------------- */

/* Which trigger: 0 left, 1 right, 2 both. The pull is divided into zones 0 (released) to 9 (all the way).
 * A trigger keeps its effect until you change it. All return 1, or 0 if a number makes no sense. An effect set
 * before the controller is connected is sent when it is. */
enum { HV_LEFT = 0, HV_RIGHT = 1, HV_BOTH = 2 };
HV_API int HV_CALL hv_trigger_off(int which);
/* Push back from zone `start` on, with strength 1 to 8. */
HV_API int HV_CALL hv_trigger_resist(int which, int start, int strength);
/* A different strength, 0 to 8, in each of the ten zones: a bow that gets harder to draw. */
HV_API int HV_CALL hv_trigger_zones(int which, const unsigned char* ten_strengths);
/* A wall that gives way, like a gun: start 2 to 7, end after it up to 8, strength 1 to 8. */
HV_API int HV_CALL hv_trigger_wall(int which, int start, int end, int strength);
/* Hammer against the finger in the given zones (strengths 0 to 8), `rate` times a second, 1 to 255. */
HV_API int HV_CALL hv_trigger_hammer(int which, const unsigned char* ten_strengths, int rate);
/* The controller's own eleven bytes, for effects this library has no name for. Not checked. */
HV_API int HV_CALL hv_trigger_raw(int which, const unsigned char* eleven_bytes);

/* ---- Trackpads (Steam Controller) ------------------------------------------------------------------------ */

/* Short tones under the thumbs, apart from everything above: voices are felt in the grips. HV_LEFT, HV_RIGHT or
 * HV_BOTH. strength 1 is clean; about 2 begins to sound rough, and up to 4 is accepted. `delay` seconds later than now,
 * so you can lay out a rhythm. A new one ends what that trackpad was playing. They start about 20 ms after the call,
 * voices about 40 ms, so give a tone that belongs to a voice a delay of 0.02.
 * hv_master holds for them too, and hv_pause(0, 1) ends them; while everything is paused, new ones are left out.
 * All return 0 while no Steam Controller plays: use the grips then. */
HV_API int HV_CALL hv_touch_tone(int which, float hz, float seconds, float strength, float delay);
/* From one pitch to another. It starts and ends softly. */
HV_API int HV_CALL hv_touch_slide(int which, float from_hz, float to_hz, float seconds, float strength, float delay);
/* The controller's own click, such as Steam uses for menus. */
HV_API int HV_CALL hv_touch_click(int which, int strong, float strength, float delay);
/* End them, and forget those still to come. */
HV_API void HV_CALL hv_touch_end(void);

/* ---- Reading the controller (DualSense) ------------------------------------------------------------------ */

enum {
    HV_CROSS = 1 << 0, HV_CIRCLE = 1 << 1, HV_SQUARE = 1 << 2, HV_TRIANGLE = 1 << 3,
    HV_UP = 1 << 4, HV_DOWN = 1 << 5, HV_DPAD_LEFT = 1 << 6, HV_DPAD_RIGHT = 1 << 7,
    HV_L1 = 1 << 8, HV_R1 = 1 << 9, HV_L2 = 1 << 10, HV_R2 = 1 << 11,
    HV_CREATE = 1 << 12, HV_OPTIONS = 1 << 13, HV_L3 = 1 << 14, HV_R3 = 1 << 15,
    HV_PS = 1 << 16, HV_TOUCHPAD = 1 << 17, HV_MUTE = 1 << 18
};

typedef struct {
    int size;                         /* set this to sizeof(hv_pad) before the call */
    unsigned buttons;                 /* HV_CROSS and the others, added together */
    float left_trigger, right_trigger; /* 0 to 1 */
    float left_x, left_y, right_x, right_y; /* sticks, -1 to 1; right and up are positive */
    float turn[3];                    /* gyroscope, degrees a second, the controller's own axes */
    float pull[3];                    /* accelerometer, in g, the same axes */
    float heading;                    /* degrees turned right since tracking began; drifts slowly */
    float turn_speed;                 /* degrees a second, right positive */
    float nose_up;                    /* degrees the front edge is raised; never drifts */
    float lean_right;                 /* degrees the right grip is lowered; never drifts */
    int settled;                      /* 1 once it has been held still, so heading is at its best */
    int touching[2];                  /* 1 while a finger is on the touchpad */
    float touch_x[2], touch_y[2];     /* 0 to 1 from its left and top */
} hv_pad;

/* The newest reading: 1, or 0 if there is none (it needs a moment after the first call). It only listens, so
 * the game's own controller input goes on as before. */
HV_API int HV_CALL hv_read(hv_pad* pad);

/* ---- Without a controller -------------------------------------------------------------------------------- */

/* Instead of hv_start: take what would be felt, as left/right pairs at 48,000 a second, to test, record or play it
 * in your own way. Call it once before starting effects, and from then on whenever you need more. Returns 0 and
 * silence if hv_start is in use. */
HV_API int HV_CALL hv_render(float* stereo, int frames);

#ifdef __cplusplus
}
#endif
#endif
