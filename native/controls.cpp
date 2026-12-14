#include "controls.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstring>
#include <memory>
#include <mutex>
#include <thread>

namespace haptics {

namespace {

constexpr double kDegrees = 57.29577951308232;
constexpr double kTicksASecond = 3000000, kPerG = 8192;
constexpr double kStill = 3;       // degrees a second; slower than this, for a while, counts as held still
constexpr int kStillReports = 60;  // about a quarter of a second
constexpr int kReportBytes = 48, kRightAt = 11, kLeftAt = 22;
// We never set the rumble bits (1 and 2): they would silence the detailed haptics.
constexpr uint8_t kAllowRight = 0x04, kAllowLeft = 0x08;

int Short(const uint8_t* at) { return static_cast<int16_t>(at[0] | at[1] << 8); }
double Stick(uint8_t value) { return std::clamp((value - 128) / 127.0, -1.0, 1.0); }

}  // namespace

bool TriggerZones(const unsigned char* ten, unsigned char* out) {
    uint32_t mask = 0, packed = 0;
    for (int zone = 0; zone < 10; ++zone) {
        if (ten[zone] > 8) return false;
        if (ten[zone]) mask |= 1u << zone, packed |= static_cast<uint32_t>(ten[zone] - 1) << (3 * zone);
    }
    std::memset(out, 0, kTriggerBytes);
    out[0] = mask ? 0x21 : 0x05;
    out[1] = mask & 0xff, out[2] = mask >> 8;
    for (int i = 0; i < 4; ++i) out[3 + i] = packed >> (8 * i) & 0xff;
    return true;
}

bool TriggerWall(int start, int end, int strength, unsigned char* out) {
    if (start < 2 || start > 7 || end <= start || end > 8 || strength < 1 || strength > 8) return false;
    const int mask = 1 << start | 1 << end;
    std::memset(out, 0, kTriggerBytes);
    out[0] = 0x25, out[1] = mask & 0xff, out[2] = static_cast<unsigned char>(mask >> 8), out[3] = static_cast<unsigned char>(strength - 1);
    return true;
}

bool TriggerHammer(const unsigned char* ten, int rate, unsigned char* out) {
    if (rate < 1 || rate > 255 || !TriggerZones(ten, out)) return false;
    if (out[0] == 0x21) out[0] = 0x26, out[9] = static_cast<unsigned char>(rate);
    return true;
}

void ReadButtons(const uint8_t* r, hv_pad* pad) {
    pad->left_x = static_cast<float>(Stick(r[1])), pad->left_y = static_cast<float>(-Stick(r[2]));
    pad->right_x = static_cast<float>(Stick(r[3])), pad->right_y = static_cast<float>(-Stick(r[4]));
    pad->left_trigger = r[5] / 255.0f, pad->right_trigger = r[6] / 255.0f;
    const int hat = r[8] & 0x0f;  // 0 is up, then clockwise; 8 is released
    unsigned now = 0;
    if (r[8] & 0x20) now |= HV_CROSS;
    if (r[8] & 0x40) now |= HV_CIRCLE;
    if (r[8] & 0x10) now |= HV_SQUARE;
    if (r[8] & 0x80) now |= HV_TRIANGLE;
    if (hat == 7 || hat == 0 || hat == 1) now |= HV_UP;
    if (hat >= 3 && hat <= 5) now |= HV_DOWN;
    if (hat >= 5 && hat <= 7) now |= HV_DPAD_LEFT;
    if (hat >= 1 && hat <= 3) now |= HV_DPAD_RIGHT;
    const unsigned second[8] = {HV_L1, HV_R1, HV_L2, HV_R2, HV_CREATE, HV_OPTIONS, HV_L3, HV_R3};
    for (int bit = 0; bit < 8; ++bit)
        if (r[9] & 1 << bit) now |= second[bit];
    if (r[10] & 1) now |= HV_PS;
    if (r[10] & 2) now |= HV_TOUCHPAD;
    if (r[10] & 4) now |= HV_MUTE;
    pad->buttons = now;
    for (int finger = 0; finger < 2; ++finger) {
        const uint8_t* at = r + 33 + 4 * finger;
        pad->touching[finger] = at[0] & 0x80 ? 0 : 1;
        pad->touch_x[finger] = std::min(1.0f, (at[1] | (at[2] & 0x0f) << 8) / 1919.0f);
        pad->touch_y[finger] = std::min(1.0f, (at[2] >> 4 | at[3] << 4) / 1079.0f);
    }
}

bool Motion::Calibrate(const uint8_t* report, size_t size) {
    if (size < 35) return false;
    double scale[3];
    for (int axis = 0; axis < 3; ++axis) {
        const int span = Short(report + 1 + 2 * (3 + 2 * axis)) - Short(report + 1 + 2 * (4 + 2 * axis));
        if (!span) return false;
        scale[axis] = static_cast<double>(Short(report + 19) + Short(report + 21)) / span;
    }
    std::copy(scale, scale + 3, scale_);
    return true;
}

void Motion::Update(const uint8_t* report) {
    uint32_t tick = 0;
    for (int i = 0; i < 4; ++i) tick |= static_cast<uint32_t>(report[28 + i]) << (8 * i);
    double seconds = started_ ? static_cast<uint32_t>(tick - lastTick_) / kTicksASecond : 0;
    if (seconds > 0.1) seconds = 0;  // a gap: do not guess what happened in it
    lastTick_ = tick;

    double speed[3];
    for (int i = 0; i < 3; ++i) {
        speed[i] = Short(report + 16 + 2 * i) * scale_[i];
        pull_[i] = Short(report + 22 + 2 * i) / kPerG;
        if (!started_) up_[i] = tilt_[i] = pull_[i];
        else up_[i] += 0.02 * (pull_[i] - up_[i]);
    }
    started_ = true;

    // Learn what the gyroscope says when nothing moves.
    for (int i = 0; i < 3; ++i) {
        low_[i] = recent_ ? std::min(low_[i], speed[i]) : speed[i];
        high_[i] = recent_ ? std::max(high_[i], speed[i]) : speed[i];
        sum_[i] = (recent_ ? sum_[i] : 0) + speed[i];
    }
    if (++recent_ == kStillReports) {
        bool still = true;
        for (int i = 0; i < 3; ++i) still = still && high_[i] - low_[i] < kStill && std::fabs(sum_[i] / recent_) < kStill;
        if (still) {
            for (int i = 0; i < 3; ++i) rest_[i] = settled_ ? 0.7 * rest_[i] + 0.3 * sum_[i] / recent_ : sum_[i] / recent_;
            settled_ = true;
        }
        recent_ = 0;
    }
    for (int i = 0; i < 3; ++i) turning_[i] = speed[i] - rest_[i];

    // "Up" stays put in the room, so seen from the controller it turns the other way.
    const double* w = turning_;
    const double cross[3] = {w[1] * tilt_[2] - w[2] * tilt_[1], w[2] * tilt_[0] - w[0] * tilt_[2], w[0] * tilt_[1] - w[1] * tilt_[0]};
    for (int i = 0; i < 3; ++i) {
        tilt_[i] -= cross[i] / kDegrees * seconds;
        tilt_[i] += 0.01 * (pull_[i] - tilt_[i]);
    }
    // Turning is measured around true vertical, so it works however the controller is held.
    const double size = std::sqrt(up_[0] * up_[0] + up_[1] * up_[1] + up_[2] * up_[2]);
    if (size > 0.5) {
        const double turn = -(w[0] * up_[0] + w[1] * up_[1] + w[2] * up_[2]) / size;
        degrees_ += turn * seconds;
        turnSpeed_ += 0.2 * (turn - turnSpeed_);
    }
}

void Motion::Tell(hv_pad* pad) const {
    for (int i = 0; i < 3; ++i) pad->turn[i] = static_cast<float>(turning_[i]), pad->pull[i] = static_cast<float>(pull_[i]);
    pad->heading = static_cast<float>(degrees_);
    pad->turn_speed = static_cast<float>(turnSpeed_);
    pad->nose_up = static_cast<float>(kDegrees * std::atan2(-tilt_[2], std::hypot(tilt_[0], tilt_[1])));
    pad->lean_right = static_cast<float>(kDegrees * std::atan2(-tilt_[0], std::hypot(tilt_[1], tilt_[2])));
    pad->settled = settled_;
}

struct Controls::State {
    std::mutex lock;
    std::condition_variable change;
    bool asked = false, open = false, fresh = false;
    hv_pad now = {};
    unsigned char effect[2][kTriggerBytes] = {{0x05}, {0x05}};  // left, right
    bool used = false;     // a trigger effect was ever set
    bool unsent = false;

    void SendTriggers(PadFile* pad) {
        std::vector<uint8_t> report(kReportBytes, 0);
        {
            std::lock_guard<std::mutex> hold(lock);
            if (!unsent) return;
            report[0] = 0x02;
            report[1] = kAllowLeft | kAllowRight;
            std::copy(effect[0], effect[0] + kTriggerBytes, report.begin() + kLeftAt);
            std::copy(effect[1], effect[1] + kTriggerBytes, report.begin() + kRightAt);
            unsent = false;
        }
        pad->Write(report);  // if it fails the controller is going, and Read will say so
        change.notify_all();
    }

    void Follow(PadFile* pad) {
        Motion motion;
        uint8_t report[64] = {0x05};
        if (pad->Feature(report, 41)) motion.Calibrate(report, 41);
        {
            std::lock_guard<std::mutex> hold(lock);
            open = true;
            unsent = used;  // a controller plugged in again has forgotten its effect
        }
        for (int result = 0; result >= 0;) {
            SendTriggers(pad);
            result = pad->Read(report, 20);
            if (result != 1 || report[0] != 0x01) continue;
            hv_pad next = {};
            ReadButtons(report, &next);
            motion.Update(report);
            motion.Tell(&next);
            std::lock_guard<std::mutex> hold(lock);
            now = next;
            fresh = true;
        }
        std::lock_guard<std::mutex> hold(lock);
        open = fresh = false;
        change.notify_all();
    }

    void Run() {
        for (;;) {
            {
                std::unique_lock<std::mutex> hold(lock);
                change.wait(hold, [this] { return asked; });
            }
            if (std::unique_ptr<PadFile> pad{OpenPad()}) Follow(pad.get());
            std::this_thread::sleep_for(std::chrono::seconds(2));
        }
    }
};

Controls::Controls() : state_(new State) {
    std::thread([state = state_] {
        try {
            state->Run();
        } catch (...) {  // a fault here must never cost the game
        }
    }).detach();
}

bool Controls::Read(hv_pad* pad) {
    std::lock_guard<std::mutex> hold(state_->lock);
    if (!state_->asked) state_->asked = true, state_->change.notify_all();
    if (!state_->fresh) return false;
    *pad = state_->now;
    return true;
}

void Controls::SetTrigger(int which, const unsigned char* effect) {
    std::lock_guard<std::mutex> hold(state_->lock);
    for (int side = 0; side < 2; ++side)
        if (which == side || which == HV_BOTH) std::copy(effect, effect + kTriggerBytes, state_->effect[side]);
    state_->used = state_->unsent = state_->asked = true;
    state_->change.notify_all();
}

void Controls::Release() {
    std::unique_lock<std::mutex> hold(state_->lock);
    if (!state_->used) return;
    for (auto& effect : state_->effect) std::memset(effect, 0, kTriggerBytes), effect[0] = 0x05;
    state_->used = false;
    if (!state_->open) return;
    state_->unsent = true;
    state_->change.wait_for(hold, std::chrono::milliseconds(200), [this] { return !state_->unsent || !state_->open; });
}

}  // namespace haptics
