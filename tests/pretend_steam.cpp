// A Steam Controller that only writes down what it is sent, for test_native_steam.py: seconds since the start, then the
// report in hexadecimal. The first word says what to play. Built with everything in native/ but controls_linux.cpp.
#include <chrono>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <thread>

#include "../native/controls.h"
#include "../native/haptic_vision.h"

static const auto g_start = std::chrono::steady_clock::now();
static bool g_connected = true;

static double Now() { return std::chrono::duration<double>(std::chrono::steady_clock::now() - g_start).count(); }
static void Wait(double seconds) { std::this_thread::sleep_for(std::chrono::duration<double>(seconds)); }
static void Mark(const char* what) { std::printf("%.6f %s\n", Now(), what); }

namespace haptics {

class Pretend : public PadFile {
public:
    bool Feature(uint8_t*, size_t) override { return Mark("FEATURE"), false; }
    bool Write(const std::vector<uint8_t>& report) override {
        if (!g_connected) return false;
        std::string text;
        char part[3];
        for (uint8_t byte : report) std::snprintf(part, sizeof part, "%02x", byte), text += part;
        std::printf("%.6f %s\n", Now(), text.c_str());
        return true;
    }
    int Read(uint8_t*, int) override { return 0; }
};

PadFile* OpenPad() { return nullptr; }
bool SteamPadThere() { return g_connected; }
PadFile* OpenSteamPad() { return Mark("OPENED"), new Pretend; }

}  // namespace haptics

int main(int, char** words) {
    const std::string what = words[1];
    hv_prefer(HV_STEAM_CONTROLLER);
    hv_start();
    for (int i = 0; i < 300 && !hv_ready(); ++i) Wait(0.01);
    std::printf("%.6f controller %d\n", Now(), hv_controller());
    if (what == "tone") {
        const hv_voice voice = hv_live("tone", 0.5f, 0);
        hv_set(voice, HV_TONE_EDGE, 0, 0);
        hv_set(voice, HV_TONE_HZ, 100, 0);
        Mark("START");
        Wait(0.6);
        hv_end(voice, 0);
        Mark("END");
        Wait(2.6);
        hv_tap(100, 0.02f, 0.5f, 1);
        Mark("AGAIN");
        Wait(0.4);
    } else if (what == "touch") {
        Mark("START");
        std::printf("%.6f said %d%d%d%d\n", Now(), hv_touch_tone(HV_LEFT, 170, 0.15f, 1, 0), hv_touch_slide(HV_BOTH, 120, 300, 0.5f, 0.5f, 0.1f),
                    hv_touch_click(HV_RIGHT, 1, 1, 0.2f), hv_touch_tone(3, 170, 0.1f, 1, 0));
        Wait(0.4);
        hv_master(0.5f);
        hv_touch_tone(HV_RIGHT, 170, 0.1f, 1, 0);
        Wait(0.1);
        hv_touch_tone(HV_RIGHT, 180, 0.1f, 1, 0.3f);
        hv_pause(0, 1);  // forgets that one
        Mark("PAUSE");
        hv_touch_tone(HV_RIGHT, 190, 0.1f, 1, 0);
        Wait(0.5);
    } else if (what == "gone") {
        g_connected = false;
        hv_live("tone", 0.5f, 0.5f);
        Wait(0.3);
        std::printf("%.6f ready %d touch %d\n", Now(), hv_ready(), hv_touch_click(HV_LEFT, 0, 1, 0));
    }
    Mark("STOP");
    hv_stop();
    char text[300];
    hv_status(text, sizeof text);
    std::printf("%.6f status %s\n", Now(), text);
}
