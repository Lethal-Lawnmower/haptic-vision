#pragma once

// Plays the engine on the grips of a 2026 Steam Controller connected by USB, and short tones on its trackpads. It is not
// a sound device: everything goes to it as small HID reports. What they mean, and how we know: docs/protocol.md.

#include <cstdint>
#include <vector>

#include "choice.h"
#include "engine.h"

namespace haptics {

// ---- What the bytes mean (the same on every system) ----

// 48 kHz left/right pairs to 8 kHz, without false tones.
class Thinner {
public:
    static constexpr int kStep = 6;
    Thinner();
    void Feed(const float* stereo, int frames, std::vector<float>* out);  // frames: a multiple of kStep

private:
    static constexpr int kTaps = 96;
    double filter_[kTaps];
    std::vector<float> held_;
};

uint8_t MuLaw(double sample);
std::vector<uint8_t> GripReport(const float* stereo);  // 31 left/right pairs at 8 kHz
// These fill in one trackpad command. `side`: HV_LEFT, HV_RIGHT or HV_BOTH. `strength`: 1 is clean, 2 begins to be rough.
std::vector<uint8_t> TouchTone(int side, double hz, double seconds, double strength);
std::vector<uint8_t> TouchSlide(int side, double fromHz, double toHz, double seconds, double strength);
std::vector<uint8_t> TouchClick(int side, bool strong, double strength);

// ---- Playing ----

class SteamPad {
public:
    using LogLine = void (*)(const char* format, ...);
    SteamPad(LogLine log, Engine* engine, Choice* choice);

    void Start();  // like PadOutput's: both return at once
    void Stop();
    bool Wanted() const;
    bool Ready() const;
    // Sends a trackpad command after `delay` seconds. False if no Steam Controller is playing.
    bool Touch(std::vector<uint8_t> report, double delay);
    void EndTouch();  // what plays on the trackpads, and what is still to come

private:
    struct State;
    State* state_;  // lives until the program ends, as its thread does
};

}  // namespace haptics
