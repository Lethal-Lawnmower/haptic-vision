#include "steam_pad.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <memory>
#include <mutex>
#include <string>
#include <thread>

#include "controls.h"

#ifdef _WIN32
#include <windows.h>
#endif

namespace haptics {

namespace {

using Clock = std::chrono::steady_clock;

constexpr double kPi = 3.14159265358979323846;
constexpr int kSamples = 31, kFrames = kSamples * Thinner::kStep;  // in one report, for each side
constexpr auto kPeriod = std::chrono::microseconds(3875);          // which play for this long
// The controller waits for about 35 ms of sound before it starts. Handing that over at once makes effects start sooner.
constexpr auto kAhead = std::chrono::milliseconds(40);
constexpr int kTail = 26;               // silent reports after the last sound: 100 ms
constexpr int kSwitchOff = 516;         // silent rounds before sound mode is switched off: 2 s
constexpr int kDrift = 25000;           // its clock is slightly slower than ours: leave one report out this often
constexpr double kLevel = 0.56;         // its grips are stronger than a DualSense's; this makes them feel alike
constexpr float kSilence = 0.0001f;
constexpr double kCleanDecibels = -6;   // the trackpads distort when driven harder
// Output reports. The same numbers as FEATURE reports mean other things (0x86 would be a factory reset), so nothing
// here ever sends a feature report.
constexpr uint8_t kClick = 0x82, kTone = 0x83, kSlide = 0x84, kMode = 0x86, kGrips = 0x88;
constexpr uint8_t kOff = 1, kOn = 2, kBothGrips = 2, kMuLaw8k = 8;

void Put(std::vector<uint8_t>* report, double value) {
    const int whole = static_cast<int>(std::lround(std::clamp(value, 0.0, 65535.0)));
    report->push_back(static_cast<uint8_t>(whole & 0xff));
    report->push_back(static_cast<uint8_t>(whole >> 8));
}

uint8_t Decibels(double strength) {
    const double gain = kCleanDecibels + 20 * std::log10(std::max(strength, 0.001));
    return static_cast<uint8_t>(static_cast<int8_t>(std::lround(std::clamp(gain, -23.0, 24.0))));
}

}  // namespace

Thinner::Thinner() : held_(2 * (kTaps - 1), 0.0f) {
    const double cutoff = 0.42 / kStep;  // a little under half the new rate
    double sum = 0;
    for (int i = 0; i < kTaps; ++i) {
        const double x = 2 * kPi * cutoff * (i - (kTaps - 1) / 2.0);  // never 0: the middle lies between two taps
        filter_[i] = std::sin(x) / x * (0.54 - 0.46 * std::cos(2 * kPi * i / (kTaps - 1)));
        sum += filter_[i];
    }
    for (double& tap : filter_) tap /= sum;
}

void Thinner::Feed(const float* stereo, int frames, std::vector<float>* out) {
    held_.insert(held_.end(), stereo, stereo + 2 * static_cast<size_t>(frames));
    out->clear();
    for (int at = 0; at < frames; at += kStep)
        for (int side = 0; side < 2; ++side) {
            double sum = 0;
            for (int i = 0; i < kTaps; ++i) sum += filter_[i] * held_[2 * static_cast<size_t>(at + i) + side];
            out->push_back(static_cast<float>(sum));
        }
    held_.erase(held_.begin(), held_.begin() + 2 * static_cast<size_t>(frames));
}

uint8_t MuLaw(double sample) {
    const int value = static_cast<int>(std::lround(std::clamp(sample, -1.0, 1.0) * 32635));
    const int size = std::abs(value) + 132;
    int step = 7;
    while (step > 0 && !(size & 0x80 << step)) --step;
    return static_cast<uint8_t>(~((value < 0 ? 0x80 : 0) | step << 4 | (size >> (step + 3) & 15)));
}

std::vector<uint8_t> GripReport(const float* stereo) {
    std::vector<uint8_t> report = {kGrips, kSamples};
    for (int side = 0; side < 2; ++side)
        for (int i = 0; i < kSamples; ++i) report.push_back(MuLaw(stereo[2 * i + side]));
    return report;
}

std::vector<uint8_t> TouchTone(int side, double hz, double seconds, double strength) {
    std::vector<uint8_t> report = {kTone, static_cast<uint8_t>(side), Decibels(strength)};
    Put(&report, hz);
    Put(&report, std::max(1.0, seconds * 1000));
    report.insert(report.end(), 3, 0);  // it could also wobble
    return report;
}

std::vector<uint8_t> TouchSlide(int side, double fromHz, double toHz, double seconds, double strength) {
    std::vector<uint8_t> report = {kSlide, static_cast<uint8_t>(side), Decibels(strength)};
    Put(&report, std::max(1.0, seconds * 1000));
    Put(&report, fromHz);
    Put(&report, toHz);
    return report;
}

std::vector<uint8_t> TouchClick(int side, bool strong, double strength) {
    return {kClick, static_cast<uint8_t>(side), static_cast<uint8_t>(strong ? 2 : 1), Decibels(strength)};
}

struct SteamPad::State {
    struct Coming {
        Clock::time_point at;
        std::vector<uint8_t> report;
    };
    LogLine log;
    Engine* engine;
    Choice* choice;
    mutable std::mutex lock;
    std::condition_variable change;
    // Guarded by the lock:
    bool wanted = false, open = false, silenceTouch = false;
    std::vector<Coming> coming;
    // Used only by the player thread:
    std::string lastProblem;

    bool Wanted() const {
        std::lock_guard<std::mutex> hold(lock);
        return wanted;
    }

    void Problem(const std::string& text) {
        if (text == lastProblem || choice->Holder() == HV_DUALSENSE) return;
        lastProblem = text;
        log("haptics: %s", text.c_str());
    }

    static bool Mode(PadFile* pad, uint8_t operation) { return pad->Write({kMode, operation, kBothGrips, kMuLaw8k}); }

    bool SendTouch(PadFile* pad) {
        std::vector<std::vector<uint8_t>> now;
        {
            std::lock_guard<std::mutex> hold(lock);
            if (silenceTouch) now.push_back({kClick, HV_BOTH, 0, 0});  // command 0 ends whatever a trackpad plays
            silenceTouch = false;
            for (auto next = coming.begin(); next != coming.end();) {
                if (next->at > Clock::now()) ++next;
                else now.push_back(std::move(next->report)), next = coming.erase(next);
            }
        }
        for (const auto& report : now)
            if (!pad->Write(report)) return false;
        return true;
    }

    // One connection to the controller, until it goes away or is no longer wanted.
    void PlayUntilDone() {
        if (!SteamPadThere() || !choice->Take(HV_STEAM_CONTROLLER)) return;
        std::unique_ptr<PadFile> pad{OpenSteamPad()};
        if (!pad) return Problem("a Steam Controller is connected, but it could not be opened");
        Mode(pad.get(), kOff);  // whatever another program left behind
        std::this_thread::sleep_for(std::chrono::milliseconds(20));
        if (!Mode(pad.get(), kOn)) return Problem("the Steam Controller did not take the haptics");
        log("haptics: playing on a Steam Controller");
        lastProblem.clear();
        {
            std::lock_guard<std::mutex> hold(lock);
            open = true;
            coming.clear();
        }
        engine->Open();
        const bool good = Play(pad.get());
        {
            std::lock_guard<std::mutex> hold(lock);
            open = false;
            silenceTouch = true;
            coming.clear();
        }
        engine->Close();
        SendTouch(pad.get());
        Mode(pad.get(), kOff);  // left on, the grips once stayed silent for good on someone's controller
        if (!good) Problem("the Steam Controller went away");
        else if (Wanted()) log("haptics: let the Steam Controller go, for the DualSense");
        else log("haptics: let the Steam Controller go");
    }

    // False if the controller is gone.
    bool Play(PadFile* pad) {
        Thinner thinner;
        std::vector<float> hands(2 * kFrames), thin;
        int quiet = kTail, sent = 0;
        bool on = true;
        Clock::time_point due = Clock::now(), confirmed = due;
        while (Wanted() && choice->Keep(HV_STEAM_CONTROLLER)) {
            engine->Render(hands.data(), kFrames);
            thinner.Feed(hands.data(), kFrames, &thin);
            bool loud = false;
            for (float& sample : thin) loud = loud || std::fabs(sample) > kSilence, sample = static_cast<float>(sample * kLevel);
            const bool idle = quiet >= kTail;
            if (idle && loud) {
                due -= kAhead;
                sent = 0;
            }
            quiet = loud ? 0 : std::min(quiet + 1, kSwitchOff);
            if (quiet < kTail || (!idle && quiet == kTail)) {
                // Said again now and then: Steam, or the controller being switched off and on, may have ended it.
                if (!on || Clock::now() - confirmed > std::chrono::seconds(3)) {
                    if (!Mode(pad, kOn)) return false;
                    on = true;
                    confirmed = Clock::now();
                }
                if (!pad->Write(GripReport(thin.data()))) return false;
                if (++sent == kDrift) sent = 0, due += kPeriod;
                if (quiet == kTail) due += kAhead;  // from here the rounds only listen
            } else if (on && quiet == kSwitchOff) {
                if (!Mode(pad, kOff)) return false;
                on = false;
            }
            if (!SendTouch(pad)) return false;
            due += kPeriod;
            const auto now = Clock::now();
            if (now - due > std::chrono::milliseconds(200)) due = now;  // the computer slept: do not rush to catch up
            std::this_thread::sleep_until(due);
        }
        return true;
    }

    void Run() {
#ifdef _WIN32
        SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_TIME_CRITICAL);
#endif
        for (;;) {
            if (Wanted()) {
                PlayUntilDone();
                choice->Done(HV_STEAM_CONTROLLER);
            }
            std::unique_lock<std::mutex> hold(lock);
            if (wanted) change.wait_for(hold, std::chrono::seconds(3), [this] { return !wanted; });
            else change.wait(hold, [this] { return wanted; });
        }
    }
};

SteamPad::SteamPad(LogLine log, Engine* engine, Choice* choice) : state_(new State) {
    state_->log = log;
    state_->engine = engine;
    state_->choice = choice;
    std::thread([state = state_] {
        try {
            state->Run();
        } catch (...) {  // a fault here must cost only the haptics, never the game
            state->log("haptics: off on the Steam Controller for this session");
            {
                std::lock_guard<std::mutex> hold(state->lock);
                state->wanted = state->open = false;
            }
            state->choice->Done(HV_STEAM_CONTROLLER);
            state->engine->Close();
        }
    }).detach();
}

void SteamPad::Start() {
    std::lock_guard<std::mutex> hold(state_->lock);
    state_->wanted = true;
    state_->change.notify_all();
}

void SteamPad::Stop() {
    std::lock_guard<std::mutex> hold(state_->lock);
    state_->wanted = false;
    state_->change.notify_all();
}

bool SteamPad::Wanted() const { return state_->Wanted(); }

bool SteamPad::Ready() const {
    std::lock_guard<std::mutex> hold(state_->lock);
    return state_->open;
}

bool SteamPad::Touch(std::vector<uint8_t> report, double delay) {
    std::lock_guard<std::mutex> hold(state_->lock);
    if (!state_->open || state_->coming.size() >= 200) return false;
    state_->coming.push_back({Clock::now() + std::chrono::microseconds(static_cast<int64_t>(delay * 1000000)), std::move(report)});
    return true;
}

void SteamPad::EndTouch() {
    std::lock_guard<std::mutex> hold(state_->lock);
    state_->coming.clear();
    state_->silenceTouch = state_->open;
}

}  // namespace haptics
