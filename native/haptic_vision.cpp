#define HAPTIC_VISION_BUILD
#include "haptic_vision.h"

#include <windows.h>

#include <algorithm>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <string>
#include <vector>

#include "effects.h"
#include "pad_output.h"

namespace {

using haptics::Effect;
using haptics::Mono;

std::mutex g_statusLock;
std::string g_status = "not started";

void Log(const char* format, ...) {
    char line[400];
    va_list args;
    va_start(args, format);
    std::vsnprintf(line, sizeof line, format, args);
    va_end(args);
    std::lock_guard<std::mutex> hold(g_statusLock);
    g_status = line;
}

haptics::PadOutput& Pad() {
    static haptics::PadOutput* pad = new haptics::PadOutput(Log);  // its threads live as long as the game
    return *pad;
}

// A game's mistake (such as 0/0) must not become a jolt, so bad numbers turn into the lowest value.
double Within(float value, double low, double high) { return value >= low ? std::min<double>(value, high) : low; }

}  // namespace

void hv_start(void) { Pad().Start(); }
void hv_stop(void) {
    Pad().Stop();
    for (int i = 0; i < 50 && Pad().Ready(); ++i) Sleep(10);
    Sleep(30);  // the volume goes back just after the sound stops
}
int hv_ready(void) { return Pad().Ready() ? 1 : 0; }

int hv_status(char* text, int size) {
    std::lock_guard<std::mutex> hold(g_statusLock);
    if (text && size > 0) {
        const size_t count = std::min<size_t>(g_status.size(), static_cast<size_t>(size) - 1);
        std::memcpy(text, g_status.data(), count);
        text[count] = 0;
    }
    return static_cast<int>(g_status.size()) + 1;
}

void hv_tap(float hz, float fade, float strength, float side) {
    const double h = Within(hz, 20, 1000), f = Within(fade, 0.001, 1), s = Within(strength, 0, 1), where = Within(side, 0, 1);
    if (s > 0) Pad().Play([=] { return haptics::Tap(h, f, s, where); }, true);
}

void hv_grains(float seconds, float per_second, float low_hz, float high_hz, float strength, float side) {
    const double length = Within(seconds, 0.02, 10), many = Within(per_second, 1, 2000), low = Within(low_hz, 20, 1000),
                 high = std::max(low, Within(high_hz, 20, 1000)), s = Within(strength, 0, 1), where = Within(side, 0, 1);
    if (s <= 0) return;
    Pad().Play([=] {
        static haptics::Random random(GetTickCount());  // only the thread that makes effects comes here
        Mono density(static_cast<size_t>(length * haptics::kSampleRate));
        const double edge = std::min(0.02, length / 4) * haptics::kSampleRate;  // ease in and out
        for (size_t i = 0; i < density.size(); ++i)
            density[i] = many * std::min({1.0, i / edge, (density.size() - i) / edge});
        return haptics::Place(haptics::Grains(density, low, high, 0.003, 0.012, &random), where, s);
    }, true);
}

void hv_play(const float* samples, int frames) {
    if (!samples || frames <= 0 || frames > 60 * haptics::kSampleRate) return;
    Effect effect{Mono(frames), Mono(frames)};
    for (int i = 0; i < frames; ++i) {
        effect.left[i] = std::isfinite(samples[2 * i]) ? std::max(-1.0f, std::min(1.0f, samples[2 * i])) : 0;
        effect.right[i] = std::isfinite(samples[2 * i + 1]) ? std::max(-1.0f, std::min(1.0f, samples[2 * i + 1])) : 0;
    }
    Pad().Play([effect] { return effect; }, false);
}
