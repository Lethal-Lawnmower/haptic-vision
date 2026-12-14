#include "effects.h"

#include <algorithm>
#include <cmath>

namespace haptics {

namespace {

constexpr double kPi = 3.14159265358979323846;
constexpr double kDrive = 2.0;       // how firmly Limit squeezes
constexpr double kLowestHz = 20.0;   // slower movement only pushes the motor aside

double Peak(const Mono& sound) {
    double peak = 0;
    for (double value : sound) peak = std::max(peak, std::fabs(value));
    return peak;
}

// Steps through a turning, fading point without calling sin or exp for every sample.
struct Spinner {
    double c, s, turnC, turnS;
    Spinner(double turn, double keep, double size = 1.0)
        : c(size), s(0), turnC(std::cos(turn) * keep), turnS(std::sin(turn) * keep) {}
    void Step() {
        const double next = c * turnC - s * turnS;
        s = s * turnC + c * turnS;
        c = next;
    }
};

// Adds strength * exp(-t / fade) * sin(2 pi hz t).
void AddRing(Mono* out, size_t start, size_t count, double hz, double fade, double strength) {
    Spinner ring(2 * kPi * hz / kSampleRate, std::exp(-1.0 / (kSampleRate * fade)), strength);
    for (size_t i = 0; i < count; ++i, ring.Step()) (*out)[start + i] += ring.s;
}

}  // namespace

void Limit(Mono* sound, double strength) {
    Mono& x = *sound;
    const size_t count = x.size();
    double peak = Peak(x);
    if (peak == 0) return;
    for (double& value : x) value = std::tanh(kDrive * value / peak);
    // Take out the few frequencies below the limit one by one.
    for (size_t k = 0; static_cast<double>(k) * kSampleRate / count < kLowestHz; ++k) {
        double c = 0, s = 0;
        Spinner find(2 * kPi * k / count, 1);
        for (size_t i = 0; i < count; ++i, find.Step()) c += x[i] * find.c, s += x[i] * find.s;
        const double scale = (k ? 2.0 : 1.0) / count;
        Spinner remove(2 * kPi * k / count, 1);
        for (size_t i = 0; i < count; ++i, remove.Step()) x[i] -= scale * (c * remove.c + s * remove.s);
    }
    peak = Peak(x);
    if (peak == 0) return;
    for (double& value : x) value *= strength / peak;
}

Mono Hit(double hz, double fade) {
    const size_t count = static_cast<size_t>(std::max(0.06, fade * 6) * kSampleRate);
    Mono out(count, 0.0);
    AddRing(&out, 0, count, hz, fade, 1.0);
    AddRing(&out, 0, count, hz * 1.7, fade / 2, 0.4);
    for (size_t i = 0; i < count; ++i)  // a 1 ms start and a 10 ms end, so it never clicks
        out[i] *= std::min(1.0, i / (0.001 * kSampleRate)) * std::min(1.0, (count - 1 - i) / (0.01 * kSampleRate));
    return out;
}

Effect Place(Mono sound, double side, double strength) {
    Limit(&sound, strength);
    const double both = side == kBothHands ? std::sqrt(2.0) : 1.0;
    const double toLeft = std::cos(side * kPi / 2) * both, toRight = std::sin(side * kPi / 2) * both;
    Effect out;
    out.right.reserve(sound.size());
    for (double value : sound) out.right.push_back(value * toRight);
    out.left = std::move(sound);
    for (double& value : out.left) value *= toLeft;
    return out;
}

Effect Tap(double hz, double fade, double strength, double side) { return Place(Hit(hz, fade), side, strength); }

Mono Grains(const Mono& density, double lowHz, double highHz, double shortest, double longest, Random* random) {
    std::uniform_real_distribution<double> unit(0.0, 1.0);
    std::exponential_distribution<double> size(1.0);
    const size_t count = density.size();
    Mono out(count, 0.0);
    for (size_t start = 0; start < count; ++start) {
        if (unit(*random) >= density[start] / kSampleRate) continue;
        const double fade = shortest + (longest - shortest) * unit(*random);
        const double hz = lowHz * std::pow(highHz / lowHz, unit(*random));
        const double strength = size(*random) * (unit(*random) < 0.5 ? -1 : 1);  // mostly small, a few big
        AddRing(&out, start, std::min(static_cast<size_t>(fade * 5 * kSampleRate), count - start), hz, fade, strength);
    }
    return out;
}

Effect Cut(Effect effect, size_t samples) {
    if (effect.size() > samples) effect.left.resize(samples), effect.right.resize(samples);
    return effect;
}

Effect Rest(double seconds) {
    const size_t count = static_cast<size_t>(seconds * kSampleRate);
    return {Mono(count, 0.0), Mono(count, 0.0)};
}

Effect Joined(const std::vector<Effect>& parts) {
    Effect out;
    for (const Effect& part : parts) {
        out.left.insert(out.left.end(), part.left.begin(), part.left.end());
        out.right.insert(out.right.end(), part.right.begin(), part.right.end());
    }
    return out;
}

Effect Layered(const std::vector<Effect>& parts) {
    size_t count = 0;
    for (const Effect& part : parts) count = std::max(count, part.size());
    Effect out{Mono(count, 0.0), Mono(count, 0.0)};
    for (const Effect& part : parts)
        for (size_t i = 0; i < part.size(); ++i) out.left[i] += part.left[i], out.right[i] += part.right[i];
    return out;
}

void Scale(Effect* effect, double gain) {
    for (double& value : effect->left) value *= gain;
    for (double& value : effect->right) value *= gain;
}

}  // namespace haptics
