#pragma once

// Building blocks for vibration effects, ported from Haptic Vision (haptic_vision/ideas/base.py,
// textures.py, feel.py). Nothing here knows about Windows, sound devices or a particular game.
// An effect is 48,000 samples a second for each hand, from -1 to 1.

#include <random>
#include <vector>

namespace haptics {

constexpr int kSampleRate = 48000;
constexpr double kLeftHand = 0.0, kBothHands = 0.5, kRightHand = 1.0;

using Mono = std::vector<double>;
using Random = std::mt19937;

struct Effect {
    Mono left, right;  // always the same length
    size_t size() const { return left.size(); }
};

// Gentle limiting, nothing below 20 Hz, then scaled so the loudest moment is `strength`.
void Limit(Mono* sound, double strength);

// One hit. A low hz is a thud, a high one a tick; a long fade (seconds) rings.
Mono Hit(double hz, double fade);
Effect Tap(double hz, double fade, double strength, double side = kBothHands);

// Many tiny random taps, `density[i]` of them a second at sample i.
Mono Grains(const Mono& density, double lowHz, double highHz, double shortest, double longest, Random* random);

Effect Place(Mono sound, double side, double strength);  // a one-hand sound, put at a side
Effect Cut(Effect effect, size_t samples);               // no longer than this
Effect Rest(double seconds);
Effect Joined(const std::vector<Effect>& parts);   // one after another
Effect Layered(const std::vector<Effect>& parts);  // at the same time
void Scale(Effect* effect, double gain);

}  // namespace haptics
