// A demonstration to check the library without a game. Build it against the library, or run the ready-made one.
//   try_it              a short tour, saying each step in text
//   try_it list         every ready-made effect
//   try_it NAME [side]  one of them; lasting ones play for four seconds, slow to fast
//   try_it read         what the controller reports, for ten seconds
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <thread>

#include "haptic_vision.h"

static void Wait(double seconds) { std::this_thread::sleep_for(std::chrono::duration<double>(seconds)); }

static void Say(const char* text) {
    std::puts(text);
    std::fflush(stdout);
}

static void List() {
    Say("One-time effects:");
    for (int i = 0; hv_effect_name(i); ++i) std::printf("%s: %s\n", hv_effect_name(i), hv_effect_about(i));
    Say("\nLasting effects:");
    for (int i = 0; hv_live_name(i); ++i) std::printf("%s: %s\n", hv_live_name(i), hv_live_about(i));
}

static int PlayOne(const char* name, float side) {
    hv_voice voice = 0;
    for (int i = 0; hv_live_name(i); ++i)
        if (!std::strcmp(name, hv_live_name(i))) {
            hv_hold(1);
            voice = hv_live(name, 0.8f, side);
            hv_set(voice, HV_AMOUNT, 0.1f, 0);
            hv_set(voice, HV_AMOUNT, 1, 3);
            hv_hold(0);
            Wait(4);
            hv_end(voice, 0.3f);
            Wait(0.5);
            return 0;
        }
    voice = hv_effect(name, 0.8f, side);
    if (!voice) return Say("No effect has that name. 'try_it list' shows them."), 1;
    while (hv_playing(voice)) Wait(0.05);
    return 0;
}

static void Read() {
    for (int i = 0; i < 20; ++i) {
        hv_pad pad = {};
        pad.size = sizeof pad;
        if (!hv_read(&pad)) Say("Nothing yet.");
        else
            std::printf("Turned right %.0f, front up %.0f, leaning right %.0f degrees. Triggers %.0f and %.0f percent. Buttons %x.\n",
                        pad.heading, pad.nose_up, pad.lean_right, pad.left_trigger * 100, pad.right_trigger * 100, pad.buttons);
        std::fflush(stdout);
        Wait(0.5);
    }
}

static void Tour() {
    Say("A thud in the left hand.");
    hv_tap(80, 0.05f, 0.8f, 0);
    Wait(0.8);
    Say("A tick in the right hand.");
    hv_tap(300, 0.006f, 0.8f, 1);
    Wait(0.8);
    Say("Pouring, in both hands.");
    hv_grains(1.5f, 500, 110, 420, 0.6f, 0.5f);
    Wait(2);
    Say("Rolling over gravel, from left to right and faster.");
    hv_hold(1);
    hv_voice ball = hv_live("gravel", 0.8f, 0);
    hv_set(ball, HV_AMOUNT, 0.1f, 0);
    hv_set(ball, HV_AMOUNT, 1, 2.5f);
    hv_set(ball, HV_SIDE, 1, 2.5f);
    hv_hold(0);
    Wait(2.7);
    hv_end(ball, 0.1f);
    Wait(0.5);
    Say("Four exact knocks, alternating.");
    hv_hold(1);
    for (int i = 0; i < 4; ++i) hv_delay(hv_effect("knock", 0.8f, static_cast<float>(i % 2)), 0.25f * i);
    hv_hold(0);
    Wait(1.5);
    Say("An explosion.");
    hv_effect("explosion", 0.9f, 0.5f);
    Wait(1.5);
}

int main(int count, char** words) {
    const char* what = count > 1 ? words[1] : "";
    if (!std::strcmp(what, "list")) return List(), 0;
    char text[400];
    hv_start();
    for (int i = 0; i < 50 && !hv_ready(); ++i) Wait(0.1);
    hv_status(text, sizeof text);
    Say(text);
    int result = 1;
    if (!hv_ready()) Say("No controller to play on. Connect a DualSense or a 2026 Steam Controller by USB cable.");
    else if (!std::strcmp(what, "read")) Read(), result = 0;
    else if (*what) result = PlayOne(what, count > 2 ? static_cast<float>(std::atof(words[2])) : 0.5f);
    else Tour(), result = 0;
    hv_stop();
    Say("Done.");
    return result;
}
