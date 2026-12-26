#pragma once

// A DualSense and a Steam Controller may both be connected, but what plays is felt on one of them. This says which.

#include <chrono>
#include <condition_variable>
#include <mutex>

#include "haptic_vision.h"

namespace haptics {

class Choice {
public:
    void Prefer(int which) {
        std::lock_guard<std::mutex> hold(lock_);
        preferred_ = which;
        change_.notify_all();
    }
    // A controller is there and could play. Waits a moment for the other one to let go. If this is false, try again later.
    bool Take(int who) {
        std::unique_lock<std::mutex> hold(lock_);
        tried_[who] = asking_[who] = true;
        change_.notify_all();
        if (!change_.wait_for(hold, std::chrono::seconds(1), [&] {
                return !holder_ && (who == preferred_ || (looked_[preferred_] && !asking_[preferred_]));
            }))
            return false;
        holder_ = who;
        asking_[who] = false;
        return true;
    }
    // Whether the one that plays may go on. Not when the preferred controller has turned up.
    bool Keep(int who) {
        std::lock_guard<std::mutex> hold(lock_);
        return who == preferred_ || !asking_[preferred_];
    }
    // After every attempt, whatever came of it.
    void Done(int who) {
        std::lock_guard<std::mutex> hold(lock_);
        if (holder_ == who) holder_ = 0;
        if (!tried_[who]) asking_[who] = false;  // it is not there
        tried_[who] = false;
        looked_[who] = true;
        change_.notify_all();
    }
    int Holder() {
        std::lock_guard<std::mutex> hold(lock_);
        return holder_;
    }

private:
    std::mutex lock_;
    std::condition_variable change_;
    int holder_ = 0, preferred_ = HV_DUALSENSE;
    bool tried_[3] = {}, asking_[3] = {}, looked_[3] = {};
};

}  // namespace haptics
