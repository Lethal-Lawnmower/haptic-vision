#pragma once

// The DualSense's own reports over USB: trigger effects out, buttons and motion in.
// Nothing here opens the controller until it is first asked for something.

#include <cstdint>
#include <vector>

#include "haptic_vision.h"

namespace haptics {

constexpr int kTriggerBytes = 11;

// ---- What the bytes mean (the same on every system) ----

// Each fills `out` (kTriggerBytes) and returns false if a number makes no sense.
bool TriggerZones(const unsigned char* ten, unsigned char* out);
bool TriggerWall(int start, int end, int strength, unsigned char* out);
bool TriggerHammer(const unsigned char* ten, int rate, unsigned char* out);

// Follows the controller's movement. Port of haptic_vision/motion.py.
class Motion {
public:
    bool Calibrate(const uint8_t* report, size_t size);  // feature report 0x05
    void Update(const uint8_t* report);                  // input report 0x01
    void Tell(hv_pad* pad) const;

private:
    double scale_[3] = {1.0 / 16, 1.0 / 16, 1.0 / 16}, rest_[3] = {};
    double up_[3] = {}, tilt_[3] = {}, turning_[3] = {}, pull_[3] = {};
    double low_[3] = {}, high_[3] = {}, sum_[3] = {};
    int recent_ = 0;
    bool started_ = false, settled_ = false;
    uint32_t lastTick_ = 0;
    double degrees_ = 0, turnSpeed_ = 0;
};

// Everything but the motion, from input report 0x01 of at least 41 bytes.
void ReadButtons(const uint8_t* report, hv_pad* pad);

// ---- Talking to it ----

// One open controller. Made by OpenPad, for each system in its own file.
class PadFile {
public:
    virtual ~PadFile() = default;
    virtual bool Feature(uint8_t* report, size_t size) = 0;  // report[0] is its id
    virtual bool Write(const std::vector<uint8_t>& report) = 0;
    // 1: a report was read into `report` (64 bytes). 0: nothing yet. -1: the controller is gone.
    virtual int Read(uint8_t* report, int milliseconds) = 0;
};
PadFile* OpenPad();  // null if there is none
// The same for the haptics of a 2026 Steam Controller, on a cable. Looking does not open it: on Linux without Steam, the
// system takes its ordinary game controller away for as long as somebody has it open.
bool SteamPadThere();
PadFile* OpenSteamPad();

class Controls {
public:
    Controls();
    bool Read(hv_pad* pad);  // `size` is already checked
    void SetTrigger(int which, const unsigned char* effect);
    void Release();  // both triggers off; waits briefly for it

private:
    struct State;
    State* state_;  // lives until the program ends, as its thread does
};

}  // namespace haptics
