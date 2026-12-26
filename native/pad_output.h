#pragma once

// Plays the engine on the motors of a DualSense connected by USB. The pad is a four-channel sound device; channels 3
// and 4 are the left and right motors. No other sound device is ever used, and the controller is never written to.
// pad_output_windows.cpp began as the one in Bejeweled 3 Access; facts and sources: that project's docs/haptics.md.

#include "choice.h"
#include "engine.h"

namespace haptics {

class PadOutput {
public:
    // `log` takes one line and must be safe to call from any thread.
    using LogLine = void (*)(const char* format, ...);
    PadOutput(LogLine log, Engine* engine, Choice* choice);

    // Opens the pad if needed and keeps looking for it until Stop. Returns at once.
    void Start();
    // Lets the pad go and puts its volume back. Also returns at once.
    void Stop();
    bool Wanted() const;
    // Whether the pad is open and can be felt now.
    bool Ready() const;

private:
    struct State;
    State* state_;  // lives until the program ends, as its thread does
};

}  // namespace haptics
