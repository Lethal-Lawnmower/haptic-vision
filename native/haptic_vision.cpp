// The public functions: checks what the game passes in and hands it to the engine, the output and the controls.
#define HAPTIC_VISION_BUILD
#include "haptic_vision.h"

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string>
#include <thread>
#include <vector>

#include "controls.h"
#include "library.h"
#include "pad_output.h"
#include "steam_pad.h"

#ifdef _WIN32
#include <windows.h>
#endif

namespace {

using namespace haptics;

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

// These live until the program ends, as their threads do. The library must stay loaded as long.
void StayLoaded() {
#ifdef _WIN32
    HMODULE self = nullptr;
    GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_PIN | GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS, reinterpret_cast<LPCWSTR>(&hv_start), &self);
#endif  // on Linux the linker option -z nodelete does this
}

Engine& Mixer() {
    static Engine* engine = (StayLoaded(), new Engine);
    return *engine;
}

Choice& Which() {
    static Choice* choice = new Choice;
    return *choice;
}

PadOutput& Pad() {
    static PadOutput* pad = new PadOutput(Log, &Mixer(), &Which());
    return *pad;
}

SteamPad& Steam() {
    static SteamPad* pad = new SteamPad(Log, &Mixer(), &Which());
    return *pad;
}

Controls& Buttons() {
    static Controls* controls = (StayLoaded(), new Controls);
    return *controls;
}

std::atomic<bool> g_rendering{false};

// No fault may travel into the game, which might not even be C++.
template <class T, class F>
T Safely(T otherwise, F work) {
    try {
        return work();
    } catch (const std::exception& error) {
        Log("haptics: %s", error.what());
    } catch (...) {
        Log("haptics: something went wrong");
    }
    return otherwise;
}

template <class F>
void Safely(F work) {
    Safely(0, [&] { return work(), 0; });
}

// A game's mistake (such as 0/0) must not become a jolt, so bad numbers turn into the lowest value.
double Within(float value, double low, double high) { return value >= low ? std::min<double>(value, high) : low; }

float Sample(float value) { return std::isfinite(value) ? std::clamp(value, -1.0f, 1.0f) : 0; }

Sound FromSamples(const float* samples, int frames, int channels, int rate) {
    Sound sound;
    sound.rate = rate;
    sound.left.resize(frames);
    sound.right.resize(frames);
    for (int i = 0; i < frames; ++i) {
        sound.left[i] = Sample(samples[static_cast<size_t>(i) * channels]);
        sound.right[i] = Sample(samples[static_cast<size_t>(i) * channels + channels - 1]);
    }
    return sound;
}

Random& Chance() {
    static thread_local Random random(std::random_device{}());
    return random;
}

uint32_t Number(const uint8_t* at, int bytes) {
    uint32_t value = 0;
    for (int i = 0; i < bytes; ++i) value |= static_cast<uint32_t>(at[i]) << (8 * i);
    return value;
}

// Reads a .wav into plain samples. Returns what is wrong, or nothing.
std::string ReadWav(const char* path, std::vector<float>* samples, int* channels, int* rate) {
    std::ifstream file(std::filesystem::u8path(path), std::ios::binary | std::ios::ate);
    if (!file) return "it cannot be opened";
    const std::streamoff size = file.tellg();
    if (size > 300000000) return "it is too big";
    std::vector<uint8_t> all(static_cast<size_t>(size));
    file.seekg(0);
    if (!file.read(reinterpret_cast<char*>(all.data()), size)) return "it cannot be read";
    if (all.size() < 12 || std::memcmp(all.data(), "RIFF", 4) || std::memcmp(all.data() + 8, "WAVE", 4)) return "it is not a .wav file";
    int kind = 0, bits = 0;
    for (size_t at = 12; at + 8 <= all.size();) {
        const uint8_t* part = all.data() + at;
        const size_t length = std::min<size_t>(Number(part + 4, 4), all.size() - at - 8);
        const uint8_t* body = part + 8;
        if (!std::memcmp(part, "fmt ", 4) && length >= 16) {
            kind = static_cast<int>(Number(body, 2));
            *channels = static_cast<int>(Number(body + 2, 2));
            *rate = static_cast<int>(Number(body + 4, 4));
            bits = static_cast<int>(Number(body + 14, 2));
            if (kind == 0xFFFE && length >= 26) kind = static_cast<int>(Number(body + 24, 2));
        } else if (!std::memcmp(part, "data", 4)) {
            if (!((kind == 1 && (bits == 16 || bits == 24 || bits == 32)) || (kind == 3 && bits == 32))) return "its format is not supported";
            const int bytes = bits / 8;
            samples->resize(length / bytes);
            for (size_t i = 0; i < samples->size(); ++i) {
                const uint32_t raw = Number(body + i * bytes, bytes) << (32 - bits);
                if (kind == 3) std::memcpy(&(*samples)[i], &raw, 4);
                else (*samples)[i] = static_cast<float>(static_cast<int32_t>(raw) / 2147483648.0);
            }
            return "";
        }
        at += 8 + length + (length & 1);
    }
    return "it has no sound in it";
}

int SetTrigger(int which, bool good, const unsigned char* effect) {
    if (!good || which < HV_LEFT || which > HV_BOTH) return 0;
    Buttons().SetTrigger(which, effect);
    return 1;
}

// Trackpad commands are not mixed by the engine, so the player's strength and the pause are applied here.
template <class F>
int Touch(int which, float strength, float delay, F make) {
    if (which < HV_LEFT || which > HV_BOTH) return 0;
    return Safely(0, [&] {
        if (!Steam().Ready()) return 0;
        const double loud = Within(strength, 0, 4) * Mixer().Loudness();
        return loud <= 0 || Mixer().Paused() || Steam().Touch(make(loud), Within(delay, 0, 60)) ? 1 : 0;
    });
}

template <class List>
const typename List::value_type* Named(const List& list, const char* name) {
    if (name)
        for (const auto& entry : list)
            if (!std::strcmp(entry.name, name)) return &entry;
    Log("haptics: there is no effect called '%s'", name ? name : "");
    return nullptr;
}

}  // namespace

int hv_version(void) { return 500; }

void hv_start(void) {
    Safely([] {
        if (g_rendering.exchange(false)) Mixer().Close();
        Pad().Start();
        Steam().Start();
    });
}

void hv_stop(void) {
    Safely([] {
        Mixer().EndAll(0);
        Buttons().Release();
        std::this_thread::sleep_for(std::chrono::milliseconds(20));  // the last few samples fade out
        Pad().Stop();
        Steam().Stop();
        for (int i = 0; i < 45 && (Pad().Ready() || Steam().Ready()); ++i) std::this_thread::sleep_for(std::chrono::milliseconds(10));
        std::this_thread::sleep_for(std::chrono::milliseconds(30));  // the volume goes back just after the sound stops
    });
}

int hv_ready(void) {
    return Safely(0, [] { return Pad().Ready() || Steam().Ready() ? 1 : 0; });
}

void hv_prefer(int controller) {
    if (controller == HV_DUALSENSE || controller == HV_STEAM_CONTROLLER) Safely([=] { Which().Prefer(controller); });
}

int hv_controller(void) {
    return Safely(0, [] { return Steam().Ready() ? HV_STEAM_CONTROLLER : Pad().Ready() ? HV_DUALSENSE : 0; });
}

int hv_status(char* text, int size) {
    std::lock_guard<std::mutex> hold(g_statusLock);
    if (text && size > 0) {
        const size_t count = std::min<size_t>(g_status.size(), static_cast<size_t>(size) - 1);
        std::memcpy(text, g_status.data(), count);
        text[count] = 0;
    }
    return static_cast<int>(g_status.size()) + 1;
}

void hv_set(hv_voice voice, int setting, float value, float seconds) { Safely([=] { Mixer().Set(voice, setting, value, seconds); }); }
float hv_get(hv_voice voice, int setting) {
    return Safely(0.0f, [=] { return static_cast<float>(Mixer().Get(voice, setting)); });
}
void hv_end(hv_voice voice, float seconds) { Safely([=] { Mixer().End(voice, seconds); }); }
int hv_playing(hv_voice voice) {
    return Safely(0, [=] { return Mixer().Playing(voice) ? 1 : 0; });
}
void hv_pause(hv_voice voice, int paused) {
    Safely([=] {
        Mixer().Pause(voice, paused != 0);
        if (!voice && paused) Steam().EndTouch();
    });
}
void hv_delay(hv_voice voice, float seconds) { Safely([=] { Mixer().Delay(voice, seconds); }); }
void hv_hold(int on) { Safely([=] { Mixer().Hold(on != 0); }); }
void hv_end_all(float seconds) {
    Safely([=] {
        Mixer().EndAll(seconds);
        Steam().EndTouch();
    });
}
void hv_master(float strength) { Safely([=] { Mixer().Master(strength); }); }

hv_voice hv_tap(float hz, float fade, float strength, float side) {
    const double h = Within(hz, 20, 1000), f = Within(fade, 0.001, 1);
    return Safely(0, [=] { return Mixer().PlayOnce([=] { return Tap(h, f, 1); }, strength, side); });
}

hv_voice hv_grains(float seconds, float per_second, float low_hz, float high_hz, float strength, float side) {
    const double length = Within(seconds, 0.02, 10), many = Within(per_second, 1, 2000), low = Within(low_hz, 20, 1000),
                 high = std::max(low, Within(high_hz, 20, 1000));
    return Safely(0, [=] {
        return Mixer().PlayOnce([=] {
            Mono density(static_cast<size_t>(length * kSampleRate));
            const double edge = std::min(0.02, length / 4) * kSampleRate;  // ease in and out
            for (size_t i = 0; i < density.size(); ++i) density[i] = many * std::min({1.0, i / edge, (density.size() - i) / edge});
            return Place(Grains(density, low, high, 0.003, 0.012, &Chance()), kBothHands, 1);
        }, strength, side);
    });
}

hv_voice hv_effect(const char* name, float strength, float side) {
    return Safely(0, [=] {
        const OneTime* effect = Named(OneTimes(), name);
        return effect ? Mixer().PlayOnce([effect] { return effect->make(&Chance()); }, strength, side) : 0;
    });
}

const char* hv_effect_name(int index) { return index >= 0 && index < static_cast<int>(OneTimes().size()) ? OneTimes()[index].name : nullptr; }
const char* hv_effect_about(int index) { return index >= 0 && index < static_cast<int>(OneTimes().size()) ? OneTimes()[index].about : nullptr; }

hv_voice hv_live(const char* name, float strength, float side) {
    return Safely(0, [=] {
        const Lasting* lasting = Named(Lastings(), name);
        if (!lasting) return 0;
        Settings set;
        StartFrom(*lasting, &set);
        set[HV_STRENGTH] = strength;
        set[HV_SIDE] = side;
        return Mixer().PlayLive(set);
    });
}

const char* hv_live_name(int index) { return index >= 0 && index < static_cast<int>(Lastings().size()) ? Lastings()[index].name : nullptr; }
const char* hv_live_about(int index) { return index >= 0 && index < static_cast<int>(Lastings().size()) ? Lastings()[index].about : nullptr; }

hv_voice hv_play(const float* samples, int frames) {
    if (!samples || frames <= 0 || frames > 60 * kSampleRate) return 0;
    return Safely(0, [=] { return Mixer().Play(std::make_shared<Sound>(FromSamples(samples, frames, 2, kSampleRate)), false, 1, 0.5); });
}

hv_sound hv_sound_new(const float* samples, int frames, int channels, int rate) {
    if (!samples || frames <= 0 || channels < 1 || channels > 2 || rate < 1000 || rate > 384000 || frames > 600LL * rate) return 0;
    return Safely(0, [=] { return Mixer().Keep(FromSamples(samples, frames, channels, rate)); });
}

hv_sound hv_sound_load(const char* path) {
    if (!path) return 0;
    return Safely(0, [=] {
        std::vector<float> samples;
        int channels = 0, rate = 0;
        std::string problem = ReadWav(path, &samples, &channels, &rate);
        hv_sound sound = 0;
        if (problem.empty() && channels > 0) sound = hv_sound_new(samples.data(), static_cast<int>(samples.size() / channels), channels, rate);
        if (!sound) Log("haptics: '%s' was not loaded: %s", path, problem.empty() ? "use one or two channels, and at most ten minutes" : problem.c_str());
        return sound;
    });
}

hv_voice hv_sound_play(hv_sound sound, int loop, float strength, float side) {
    return Safely(0, [=] { return Mixer().Play(Mixer().Find(sound), loop != 0, strength, side); });
}
void hv_sound_free(hv_sound sound) { Safely([=] { Mixer().Forget(sound); }); }

hv_voice hv_custom(hv_make make, void* user, float strength, float side) {
    return Safely(0, [=] { return Mixer().PlayCustom(make, user, strength, side); });
}

int hv_touch_tone(int which, float hz, float seconds, float strength, float delay) {
    const double pitch = Within(hz, 20, 1000), length = Within(seconds, 0.001, 60);
    return Touch(which, strength, delay, [=](double loud) { return TouchTone(which, pitch, length, loud); });
}
int hv_touch_slide(int which, float from_hz, float to_hz, float seconds, float strength, float delay) {
    const double from = Within(from_hz, 20, 1000), to = Within(to_hz, 20, 1000), length = Within(seconds, 0.001, 60);
    return Touch(which, strength, delay, [=](double loud) { return TouchSlide(which, from, to, length, loud); });
}
int hv_touch_click(int which, int strong, float strength, float delay) {
    return Touch(which, strength, delay, [=](double loud) { return TouchClick(which, strong != 0, loud); });
}
void hv_touch_end(void) { Safely([] { Steam().EndTouch(); }); }

int hv_trigger_off(int which) {
    const unsigned char off[kTriggerBytes] = {0x05};
    return Safely(0, [&] { return SetTrigger(which, true, off); });
}
int hv_trigger_resist(int which, int start, int strength) {
    if (start < 0 || start > 9 || strength < 1 || strength > 8) return 0;
    unsigned char ten[10] = {};
    for (int zone = start; zone < 10; ++zone) ten[zone] = static_cast<unsigned char>(strength);
    return hv_trigger_zones(which, ten);
}
int hv_trigger_zones(int which, const unsigned char* ten_strengths) {
    unsigned char effect[kTriggerBytes];
    return Safely(0, [&] { return SetTrigger(which, ten_strengths && TriggerZones(ten_strengths, effect), effect); });
}
int hv_trigger_wall(int which, int start, int end, int strength) {
    unsigned char effect[kTriggerBytes];
    return Safely(0, [&] { return SetTrigger(which, TriggerWall(start, end, strength, effect), effect); });
}
int hv_trigger_hammer(int which, const unsigned char* ten_strengths, int rate) {
    unsigned char effect[kTriggerBytes];
    return Safely(0, [&] { return SetTrigger(which, ten_strengths && TriggerHammer(ten_strengths, rate, effect), effect); });
}
int hv_trigger_raw(int which, const unsigned char* eleven_bytes) {
    return Safely(0, [&] { return SetTrigger(which, eleven_bytes != nullptr, eleven_bytes); });
}

int hv_read(hv_pad* pad) {
    if (!pad || pad->size < static_cast<int>(sizeof(int))) return 0;
    return Safely(0, [=] {
        hv_pad now = {};
        if (!Buttons().Read(&now)) return 0;
        now.size = pad->size;  // a game built for another version gets only what it has room for
        std::memcpy(pad, &now, std::min<size_t>(static_cast<size_t>(pad->size), sizeof now));
        return 1;
    });
}

int hv_render(float* stereo, int frames) {
    if (!stereo || frames <= 0) return 0;
    std::fill(stereo, stereo + 2 * static_cast<size_t>(frames), 0.0f);
    return Safely(0, [=] {
        if (Pad().Wanted() || Pad().Ready() || Steam().Wanted() || Steam().Ready()) return 0;
        if (!g_rendering.exchange(true)) Mixer().Open(true);
        Mixer().Render(stereo, frames);
        return 1;
    });
}
