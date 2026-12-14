#pragma once

// The ready-made effects: starting points with names.

#include "engine.h"

namespace haptics {

struct OneTime {
    const char* name;
    const char* about;
    Effect (*make)(Random* random);  // centred, loudest moment 1 or less
};

struct Lasting {
    const char* name;
    const char* about;
    std::vector<std::pair<int, double>> set;  // what differs from silence
};

const std::vector<OneTime>& OneTimes();
const std::vector<Lasting>& Lastings();
void StartFrom(const Lasting& lasting, Settings* set);

}  // namespace haptics
