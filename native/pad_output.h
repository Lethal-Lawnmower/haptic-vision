#pragma once

// Plays effects on the motors of a DualSense connected by USB (Windows; also under Wine).
// The pad is a four-channel sound device; channels 3 and 4 are the left and right motors.
// Facts and sources: docs/haptics.md. No other sound device is ever used, the controller is
// never written to, and nothing here needs a game.

#include <functional>

#include "effects.h"

namespace haptics {

class PadOutput {
public:
    // `log` takes one line and must be safe to call from any thread.
    using LogLine = void (*)(const char* format, ...);
    explicit PadOutput(LogLine log);

    // Opens the pad if needed and keeps looking for it until Stop. Returns at once.
    void Start();
    // Lets the pad go and puts its volume back. Also returns at once.
    void Stop();
    // Whether the pad is open and can be felt now.
    bool Ready() const;
    // Plays an effect now, on top of what is playing. `make` runs soon after, on a thread that
    // only makes effects. `small` ones are dropped when a lot is already waiting.
    using Make = std::function<Effect()>;
    void Play(Make make, bool small);

private:
    struct State;
    State* state_;  // lives until the program ends, as its threads do
};

}  // namespace haptics
