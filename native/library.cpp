// Most of these are ports of the Python effects in haptic_vision/ (textures, bouncing, digging, ideas),
// where they were first felt and adjusted.
#include "library.h"

#include <algorithm>
#include <cmath>

namespace haptics {

namespace {

constexpr double kTurn = 6.28318530717958647692;

struct Part { double hz, strength, fade; };
struct Ground { double lowHz, highHz, shortest, longest, density, sink, landingHz, landing; };

constexpr Ground kSand{110, 420, 0.003, 0.010, 900, 0.07, 75, 0.5};
constexpr Ground kGravel{80, 300, 0.008, 0.025, 130, 0.09, 65, 1.6};
constexpr Ground kSnow{120, 300, 0.004, 0.014, 420, 0.11, 70, 0.3};

size_t Frames(double seconds) { return static_cast<size_t>(seconds * kSampleRate); }
double Pick(Random* random, double low, double high) { return std::uniform_real_distribution<double>(low, high)(*random); }
double Bump(double t, double middle, double width) { return std::exp(-std::pow((t - middle) / width, 2)); }
double Rise(double t, double seconds) { return std::clamp(t / seconds, 0.0, 1.0); }

Mono Curve(double seconds, const std::function<double(double)>& at) {
    Mono out(Frames(seconds));
    for (size_t i = 0; i < out.size(); ++i) out[i] = at(static_cast<double>(i) / kSampleRate);
    return out;
}

// A hard thing being hit: every part rings and fades by itself.
Mono Struck(const std::vector<Part>& parts, double seconds) {
    return Curve(seconds, [&](double t) {
        double sum = 0;
        for (const Part& part : parts) sum += part.strength * std::exp(-t / part.fade) * std::sin(kTurn * part.hz * t);
        return sum * Rise(t, 0.001) * Rise(seconds - t, 0.01);
    });
}

// A tone whose pitch and strength follow curves.
Mono Glide(double seconds, const std::function<double(double)>& hz, const std::function<double(double)>& strength, double rich = 0.2) {
    double turn = 0;
    return Curve(seconds, [&](double t) {
        turn += kTurn * hz(t) / kSampleRate;
        return strength(t) * (std::sin(turn) + rich * std::sin(2 * turn));
    });
}

Mono Air(double seconds, double breadth, const std::function<double(double)>& hz, const std::function<double(double)>& strength, Random* random) {
    Live live((*random)());
    Settings set = {};
    set[HV_AMOUNT] = set[HV_SPEED] = 1;
    set[HV_AIR] = 1;
    set[HV_AIR_BREADTH] = breadth;
    Mono out(Frames(seconds));
    double warm[480];
    set[HV_AIR_HZ] = hz(0);
    for (int i = 0; i < 20; ++i) live.Make(warm, 480, set);  // slow noise needs a moment to reach its size
    for (size_t at = 0; at < out.size(); at += 48) {
        const int count = static_cast<int>(std::min<size_t>(48, out.size() - at));
        set[HV_AIR_HZ] = hz(static_cast<double>(at) / kSampleRate);
        live.Make(out.data() + at, count, set);
        for (int i = 0; i < count; ++i) out[at + i] *= strength(static_cast<double>(at + i) / kSampleRate);
    }
    return out;
}

Mono Loose(const Ground& ground, double seconds, const std::function<double(double)>& flow, Random* random) {
    return Grains(Curve(seconds, [&](double t) { return ground.density * flow(t); }), ground.lowHz, ground.highHz,
                  ground.shortest, ground.longest, random);
}

void Add(Mono* to, const Mono& from, double when = 0, double gain = 1) {
    const size_t start = Frames(when);
    if (to->size() < start + from.size()) to->resize(start + from.size());
    for (size_t i = 0; i < from.size(); ++i) (*to)[start + i] += gain * from[i];
}

Effect Both(Mono sound, double strength = 1) { return Place(std::move(sound), kBothHands, strength); }

Effect After(double seconds, const Effect& effect) { return Joined({Rest(seconds), effect}); }

// A sound that crosses from one hand to the other, given where it is (0 to 1) at each moment.
Effect Across(Mono sound, const std::function<double(double)>& where) {
    Limit(&sound, 1);
    Effect out{sound, std::move(sound)};
    for (size_t i = 0; i < out.size(); ++i) {
        const double side = std::clamp(where(static_cast<double>(i) / kSampleRate), 0.0, 1.0) * kTurn / 4;
        out.left[i] *= std::cos(side);
        out.right[i] *= std::sin(side);
    }
    return out;
}

Effect Step(const Ground& ground, Random* random) {
    Mono out = Loose(ground, 0.34, [&](double t) { return Rise(t, 0.025) * std::exp(-t / ground.sink) + 0.45 * Bump(t, 0.21, 0.04); }, random);
    Add(&out, Curve(0.34, [&](double t) {
        return ground.landing * std::sin(kTurn * ground.landingHz * t) * Rise(t, 0.015) * std::exp(-t / 0.045);
    }));
    return Both(std::move(out));
}

Effect StepWood(Random* random) {
    const double tune = Pick(random, 0.95, 1.05);  // boards differ a little
    Mono out = Struck({{125 * tune, 1.0, 0.030}, {230 * tune, 0.5, 0.010}}, 0.3);
    Add(&out, Struck({{150 * tune, 0.5, 0.022}, {270 * tune, 0.3, 0.008}}, 0.15), 0.10);
    return Both(std::move(out));
}

Effect StepMetal(Random* random) {
    const double tune = Pick(random, 0.98, 1.02);
    return Both(Struck({{310 * tune, 0.8, 0.22}, {326 * tune, 0.6, 0.22}, {475 * tune, 0.5, 0.05}, {120, 0.5, 0.010}}, 0.6));
}

Effect StepWater(Random* random) {
    Mono out = Air(0.4, 70, [](double t) { return 130 + 260 * t; }, [](double t) { return Rise(t, 0.02) * std::exp(-t / 0.09); }, random);
    Add(&out, Struck({{78, 0.9, 0.03}}, 0.2));
    for (int drop = 0; drop < 5; ++drop) Add(&out, Struck({{Pick(random, 190, 420), 0.35, 0.02}}, 0.1), Pick(random, 0.12, 0.35));
    return Both(std::move(out));
}

struct Spring { double contact, slackHz, tightHz; std::vector<Part> thump; double wobbles, wobbleSeconds, wobbleDepth; int coils; };

// Land, sink in while the spring tightens, then be thrown off with a wobble.
Effect Bounce(const Spring& spring) {
    Mono out = Glide(spring.contact, [&](double t) { return spring.slackHz + (spring.tightHz - spring.slackHz) * std::sin(kTurn / 2 * t / spring.contact); },
                     [&](double t) { return 0.9 * std::sin(kTurn / 2 * t / spring.contact); }, 0.3);
    Mono hit = Struck(spring.thump, spring.contact);
    Add(&out, hit);
    for (int coil = 0; coil < spring.coils; ++coil)  // evenly spaced in depth
        Add(&out, Struck({{330, 0.55, 0.003}}, 0.02), std::asin((coil + 0.5) / spring.coils) / (kTurn / 2) * spring.contact);
    const double middle = (spring.slackHz + spring.tightHz) / 2, seconds = 5 * spring.wobbleSeconds;
    const auto left = [&](double t) { return std::exp(-t / spring.wobbleSeconds); };
    const auto swing = [&](double t) { return std::cos(kTurn * spring.wobbles * t); };
    Add(&out, Glide(seconds, [&](double t) { return middle + spring.wobbleDepth * left(t) * swing(t); },
                    [&](double t) { return 0.9 * left(t) * (0.55 + 0.45 * swing(t)) * Rise(t, 0.004) * Rise(seconds - t, 0.02); }, 0), spring.contact);
    return Both(std::move(out));
}

// A rubber ball dropped once: gaps and strength shrink together until it settles.
Effect Ball(Random*) {
    Mono out;
    double when = 0, share = 1;
    for (; 0.8 * share > 0.045; when += 0.8 * share, share *= 0.8)
        Add(&out, Glide(0.12, [share](double t) { return 95 + 40 * share + 130 * std::exp(-t / 0.012); },
                        [share](double t) { return std::pow(share, 0.8) * Rise(t, 0.002) * std::exp(-t / 0.028); }, 0), when);
    return Both(std::move(out));
}

Effect Swoosh(bool toRight, double seconds, Random* random) {
    const auto speed = [seconds](double t) { return std::pow(std::sin(kTurn / 2 * std::pow(t / seconds, 0.85)), 2); };
    return Across(Air(seconds, 25, [&](double t) { return 90 + 230 * speed(t); }, speed, random), [=](double t) {
        const double along = std::clamp((t / seconds - 0.2) / 0.6, 0.0, 1.0);  // stays in a hand, then crosses quickly
        return toRight ? along : 1 - along;
    });
}

Effect Creak(Random* random) {  // a rope under load sticks and slips, slower and slower
    Mono out;
    double when = 0;
    for (double gap = 0.016; gap < 0.075; when += gap, gap *= 1.22) Add(&out, Hit(Pick(random, 150, 215), 0.006), when, Pick(random, 0.6, 1.0));
    return Both(std::move(out));
}

Effect Scoop(Random* random) {  // a paw or a shovel: in, through, and away
    Mono out = Loose(kSand, 0.27, [](double t) {
        return std::pow(std::sin(kTurn / 2 * std::min(1.0, t / 0.15)), 0.8) + 0.25 * Bump(t, 0.19, 0.03);
    }, random);
    for (double& value : out) value *= 0.55;
    Add(&out, Curve(0.15, [](double t) { return 0.55 * std::sin(kTurn * 92 * t) * std::sin(kTurn / 2 * t / 0.15); }));
    for (int claw = 0; claw < 3; ++claw) Add(&out, Struck({{Pick(random, 210, 300), 0.5, 0.004}}, 0.03), 0.007 * claw + Pick(random, 0, 0.004));
    return Both(std::move(out));
}

Effect Explosion(Random* random) {
    Mono out = Struck({{62, 1.2, 0.16}, {88, 1.0, 0.09}, {260, 0.6, 0.02}}, 0.9);
    Add(&out, Loose(kGravel, 0.9, [](double t) { return 4 * std::exp(-t / 0.16); }, random), 0, 0.5);
    Add(&out, Air(0.9, 60, [](double t) { return 150 - 80 * t; }, [](double t) { return Rise(t, 0.005) * std::exp(-t / 0.2); }, random), 0, 0.5);
    return Both(std::move(out));
}

Effect Shatter(Random* random) {  // one crack, then pieces
    Mono out = Grains(Curve(0.7, [](double t) { return 600 * std::exp(-t / 0.15); }), 180, 420, 0.002, 0.02, random);
    for (double& value : out) value *= 0.6;
    Add(&out, Struck({{330, 1.4, 0.01}, {140, 1.2, 0.02}}, 0.1));
    return Both(std::move(out));
}

Effect Thunder(Random* random) {
    const double a = Pick(random, 0, 1), b = Pick(random, 0, 1);
    return Both(Air(4.0, 22, [](double) { return 68.0; }, [=](double t) {
        const double lumps = 0.6 + 0.25 * std::sin(kTurn * (0.9 * t + a)) + 0.25 * std::sin(kTurn * (2.3 * t + b));
        return Rise(t, 0.25) * std::exp(-std::max(0.0, t - 0.6) / 1.1) * lumps * Rise(4.0 - t, 0.3);
    }, random));
}

Effect Lightning(Random* random) {
    Effect far = Thunder(random);
    Mono crack = Air(0.5, 110, [](double) { return 210.0; }, [](double t) {
        return std::exp(-t / 0.05) + (t > 0.11 ? 0.6 * std::exp(-(t - 0.11) / 0.12) : 0);
    }, random);
    Scale(&far, 0.7);
    return Layered({Both(std::move(crack)), far});
}

Effect Splash(Random* random) {
    Mono out = Air(0.9, 90, [](double t) { return 120 + 160 * t; }, [](double t) { return Rise(t, 0.01) * std::exp(-t / 0.2); }, random);
    Add(&out, Struck({{70, 1.0, 0.04}}, 0.3), 0, 0.9);
    for (int drop = 0; drop < 14; ++drop) Add(&out, Struck({{Pick(random, 190, 420), 0.4, 0.02}}, 0.1), 0.15 + 0.7 * Pick(random, 0, 1));
    return Both(std::move(out));
}

Effect Puff(Random* random) {
    return Both(Air(0.5, 60, [](double) { return 220.0; }, [](double t) { return std::pow(std::sin(kTurn / 2 * t / 0.5), 2); }, random));
}

Effect Falling(Random*) {
    return Both(Glide(0.7, [](double t) { return 230 - 220 * t; }, [](double t) { return Rise(t, 0.08) * (1 - 0.7 * t) * Rise(0.7 - t, 0.02); }, 0));
}

Effect Notes(const std::vector<double>& pitches, double fade, double gap) {
    std::vector<Effect> parts;
    for (size_t n = 0; n < pitches.size(); ++n) parts.push_back(After(n * gap, Tap(pitches[n], fade, 0.9)));
    return Layered(parts);
}

// The springs of haptic_vision/ideas/materials.py, let go after a squeeze or swung from hand to hand.
struct Wobbly { double swings, damping, hz, stretch; };
constexpr Wobbly kSteelRod{16, 0.10, 270, 0.05}, kHardRubber{8, 0.30, 105, 0.5}, kCoilSpring{5.5, 0.05, 140, 0.9},
    kJelly{3.2, 0.08, 78, -0.35}, kRuler{10, 0.035, 95, -0.5};

Effect LetGo(const Wobbly& thing, bool across) {
    const double quick = kTurn * thing.swings, fade = 1 / (thing.damping * quick), seconds = std::min(2.5, 4 * fade);
    const auto bend = [=](double t) {  // released from a squeeze, or set swinging from the middle
        return std::exp(-t / fade) * (across ? std::sin(quick * t) : std::cos(quick * t));
    };
    const auto strength = [=](double t) {
        const double energy = std::exp(-t / fade);
        return std::min(1.0, 1.3 * std::pow(energy, 0.8)) * (0.45 + 0.55 * std::fabs(bend(t)) / energy) * Rise(t, 0.004) * Rise(seconds - t, 0.05);
    };
    const auto hz = [=](double t) { return thing.hz * std::exp2(thing.stretch * (across ? 0.5 * std::fabs(bend(t)) : 0.8 * bend(t))); };
    Mono out = Glide(seconds, hz, strength);
    return across ? Across(std::move(out), [=](double t) { return 0.5 + 0.48 * bend(t); }) : Both(std::move(out));
}

// A stroke one way and a slow return. Skin notices the quick part, so it can feel like a pull.
Effect Tugging(double way) {
    return Both(Curve(0.6, [way](double t) {
        double sum = 0;
        for (int n = 1; n <= 8; ++n) sum += std::sin(n * kTurn * 45 * t) / n;
        return way * sum * Rise(t, 0.03) * Rise(0.6 - t, 0.03);
    }), 0.8);
}

Effect SnapStick(Random* random) {
    Mono out;
    double when = 0;
    for (int creak = 0; creak < 7; ++creak, when += Pick(random, 0.03, 0.09))
        Add(&out, Struck({{Pick(random, 260, 400), 0.15 + 0.04 * creak, 0.004}}, 0.03), when);
    Add(&out, Struck({{330, 1.0, 0.012}, {120, 1.0, 0.03}}, 0.2), when + 0.05);
    for (int splinter = 0; splinter < 3; ++splinter) Add(&out, Struck({{380, 0.4 * std::pow(0.7, splinter), 0.004}}, 0.03), when + 0.08 + 0.04 * splinter);
    return Both(std::move(out));
}

Effect OpenJar(Random* random) {  // three stuck turns, then it comes free
    Mono out;
    double when = 0;
    for (int turn = 0; turn < 3; ++turn) {
        const double seconds = Pick(random, 0.35, 0.5);
        Add(&out, Glide(seconds, [=](double t) { return 62 + 70 * t / seconds; }, [=](double t) { return 0.35 * std::pow(t / seconds, 1.5) * Rise(seconds - t, 0.01); }), when);
        when += seconds;
        Add(&out, Struck({{Pick(random, 95, 115), 0.9, 0.03}}, 0.2), when);
    }
    Add(&out, Struck({{80, 1.0, 0.06}, {150, 0.5, 0.03}}, 0.4), when + 0.03);
    return Both(std::move(out));
}

Effect RubberBand(Random*) {  // stretched, then it slips off
    Mono out = Glide(0.6, [](double t) { return 62 + 115 * t; }, [](double t) { return 0.6 * std::pow(t / 0.6, 1.5) * Rise(0.6 - t, 0.005); });
    Add(&out, Struck({{88, 1.0, 0.06}, {300, 0.6, 0.008}}, 0.4), 0.6);
    return Both(std::move(out));
}

Effect Beat(double space, double hz) { return Layered({Tap(hz, 0.035, 1), After(space, Tap(hz, 0.035, 0.7))}); }

}  // namespace

const std::vector<OneTime>& OneTimes() {
    static const std::vector<OneTime> all = {
        {"tick", "a tiny dry tick, as for a menu", [](Random*) { return Tap(330, 0.004, 0.9); }},
        {"click", "something snaps into place", [](Random*) { return Layered({Tap(330, 0.004, 0.9), After(0.012, Tap(110, 0.022, 1))}); }},
        {"unclick", "and out of place again, softer", [](Random*) { return Joined({Tap(110, 0.012, 0.45), Tap(300, 0.004, 0.35)}); }},
        {"thud", "something heavy is put down", [](Random*) { return Tap(80, 0.05, 1); }},
        {"knock", "knuckles on wood", [](Random*) { return Both(Struck({{140, 1.0, 0.03}, {322, 0.6, 0.015}}, 0.25)); }},
        {"lock-on", "a low double beat that cannot be mistaken for a search pulse", [](Random*) { return Beat(0.11, 95); }},
        {"heartbeat", "one beat of a heart", [](Random*) { return Beat(0.16, 80); }},
        {"success", "three rising notes", [](Random*) { return Notes({165, 208, 247}, 0.05, 0.12); }},
        {"failure", "two falling, dull notes", [](Random*) { return Notes({130, 85}, 0.06, 0.3); }},
        {"pickup", "two quick rising ticks", [](Random*) { return Notes({220, 320}, 0.012, 0.06); }},
        {"warning", "three firm, even pulses", [](Random*) { return Notes({180, 180, 180}, 0.04, 0.14); }},
        {"step-sand", "one footstep on sand", [](Random* r) { return Step(kSand, r); }},
        {"step-gravel", "one footstep on gravel", [](Random* r) { return Step(kGravel, r); }},
        {"step-snow", "one footstep in deep snow", [](Random* r) { return Step(kSnow, r); }},
        {"step-wood", "one footstep on boards, heel then toe", StepWood},
        {"step-metal", "one footstep on ringing metal", StepMetal},
        {"step-water", "one footstep in shallow water", StepWater},
        {"trampoline", "land, sink in, and be thrown off", [](Random*) { return Bounce({0.36, 70, 175, {{62, 1.0, 0.05}}, 11, 0.16, 60, 0}); }},
        {"pogo", "a tight spring with clicking coils", [](Random*) { return Bounce({0.17, 120, 290, {{95, 0.8, 0.02}, {318, 0.6, 0.03}}, 19, 0.09, 90, 5}); }},
        {"jelly", "a soft landing that wobbles on", [](Random*) { return Bounce({0.30, 60, 120, {{75, 0.5, 0.06}}, 6.5, 0.3, 35, 0}); }},
        {"ball", "a rubber ball dropped, bouncing until it settles", Ball},
        {"swoosh-right", "something sweeps past from left to right", [](Random* r) { return Swoosh(true, 0.9, r); }},
        {"swoosh-left", "and from right to left", [](Random* r) { return Swoosh(false, 0.9, r); }},
        {"swish-right", "a quick swing, as of a sword, to the right", [](Random* r) { return Swoosh(true, 0.4, r); }},
        {"swish-left", "and to the left", [](Random* r) { return Swoosh(false, 0.4, r); }},
        {"spring-steel", "a steel rod let go: a short, high ring", [](Random*) { return LetGo(kSteelRod, false); }},
        {"spring-rubber", "hard rubber let go: one dull push back", [](Random*) { return LetGo(kHardRubber, false); }},
        {"spring-coil", "a coil spring let go: a long, climbing ring", [](Random*) { return LetGo(kCoilSpring, false); }},
        {"spring-jelly", "jelly let go: slow and sagging", [](Random*) { return LetGo(kJelly, false); }},
        {"spring-ruler", "a floppy ruler let go: a fast flutter", [](Random*) { return LetGo(kRuler, false); }},
        {"wobble-coil", "a coil spring swinging from hand to hand", [](Random*) { return LetGo(kCoilSpring, true); }},
        {"wobble-jelly", "jelly wobbling from hand to hand", [](Random*) { return LetGo(kJelly, true); }},
        {"wobble-ruler", "a floppy ruler fluttering from hand to hand", [](Random*) { return LetGo(kRuler, true); }},
        {"bubble-pop", "one bubble of bubble wrap", [](Random* r) { return Both(Struck({{Pick(r, 240, 300), 0.95, 0.006}, {105, 0.8, 0.02}}, 0.12)); }},
        {"stick-snap", "a dry stick bends, creaks and snaps", SnapStick},
        {"jar-open", "a tight jar lid sticks three times, then opens", OpenJar},
        {"rubber-band", "a rubber band stretches and slips off", RubberBand},
        {"tug-a", "an experiment: vibration that may feel like a pull one way", [](Random*) { return Tugging(1); }},
        {"tug-b", "and the other way", [](Random*) { return Tugging(-1); }},
        {"creak", "a rope or a door under load", Creak},
        {"scoop", "one dig through sand", Scoop},
        {"explosion", "a blast with debris", Explosion},
        {"shatter", "a crack, then falling pieces", Shatter},
        {"gunshot", "one sharp, heavy shot", [](Random*) { return Both(Struck({{70, 1.2, 0.05}, {190, 1.0, 0.015}, {330, 0.7, 0.006}}, 0.35)); }},
        {"bowstring", "the string snaps and hums", [](Random*) { return Both(Struck({{210, 1.0, 0.07}, {222, 0.8, 0.07}, {330, 0.5, 0.005}}, 0.4)); }},
        {"rail-joint", "a train wheel crossing a joint", [](Random*) { return Both(Struck({{95, 1.2, 0.028}, {220, 0.6, 0.012}}, 0.2)); }},
        {"thunder", "a far roll, four seconds", Thunder},
        {"lightning", "a close strike, then the roll", Lightning},
        {"splash", "something falls in water", Splash},
        {"puff", "a soft puff of air", Puff},
        {"falling", "a drop in the stomach: the tone falls away", Falling},
    };
    return all;
}

const std::vector<Lasting>& Lastings() {
    static const std::vector<Lasting> all = {
        {"tone", "a steady tone", {{HV_TONE, 1}}},
        {"grit", "many tiny random taps", {{HV_GRIT, 1}}},
        {"air", "rushing air", {{HV_AIR, 1}}},
        {"knocks", "separate, regular knocks", {{HV_KNOCK, 1}}},
        // Moving over a ground: amount is the speed.
        {"sand", "rolling or sliding over sand", {{HV_TONE, 0.12}, {HV_TONE_HZ, 95}, {HV_GRIT, 0.6}, {HV_GRIT_DENSITY, 900}, {HV_GRIT_LOW_HZ, 110}, {HV_GRIT_HIGH_HZ, 420}, {HV_GRIT_SHORT, 0.003}, {HV_GRIT_LONG, 0.010}}},
        {"gravel", "over gravel", {{HV_TONE, 0.2}, {HV_TONE_HZ, 100}, {HV_GRIT, 0.9}, {HV_GRIT_DENSITY, 130}, {HV_GRIT_LOW_HZ, 80}, {HV_GRIT_HIGH_HZ, 300}, {HV_GRIT_SHORT, 0.008}, {HV_GRIT_LONG, 0.025}, {HV_KNOCK, 0.45}, {HV_KNOCK_HZ, 88}, {HV_KNOCK_FADE, 0.018}, {HV_KNOCK_RATE, 9}, {HV_KNOCK_UNEVEN, 0.9}, {HV_KNOCK_RANDOM, 0.5}}},
        {"grass", "through grass", {{HV_TONE, 0.15}, {HV_TONE_HZ, 90}, {HV_GRIT, 0.5}, {HV_GRIT_DENSITY, 260}, {HV_GRIT_LOW_HZ, 150}, {HV_GRIT_HIGH_HZ, 330}, {HV_GRIT_SHORT, 0.002}, {HV_GRIT_LONG, 0.005}, {HV_KNOCK, 0.25}, {HV_KNOCK_HZ, 80}, {HV_KNOCK_FADE, 0.03}, {HV_KNOCK_RATE, 3}, {HV_KNOCK_UNEVEN, 0.8}, {HV_KNOCK_RANDOM, 0.6}}},
        {"boards", "over wooden boards", {{HV_TONE, 0.35}, {HV_TONE_HZ, 110}, {HV_KNOCK, 0.9}, {HV_KNOCK_HZ, 125}, {HV_KNOCK_FADE, 0.026}, {HV_KNOCK_RATE, 4}, {HV_KNOCK_UNEVEN, 0.15}}},
        {"grating", "over a metal grating", {{HV_TONE, 0.2}, {HV_TONE_HZ, 120}, {HV_KNOCK, 0.6}, {HV_KNOCK_HZ, 315}, {HV_KNOCK_FADE, 0.014}, {HV_KNOCK_RATE, 24}, {HV_KNOCK_UNEVEN, 0.1}}},
        {"ice", "gliding over ice: almost nothing", {{HV_TONE, 0.08}, {HV_TONE_HZ, 130}, {HV_GRIT, 0.4}, {HV_GRIT_DENSITY, 45}, {HV_GRIT_LOW_HZ, 300}, {HV_GRIT_HIGH_HZ, 420}, {HV_GRIT_SHORT, 0.001}, {HV_GRIT_LONG, 0.003}}},
        {"mud", "through thick mud", {{HV_TONE, 0.3}, {HV_TONE_HZ, 70}, {HV_KNOCK, 0.7}, {HV_KNOCK_HZ, 90}, {HV_KNOCK_FADE, 0.035}, {HV_KNOCK_RATE, 9}, {HV_KNOCK_UNEVEN, 0.6}, {HV_KNOCK_RANDOM, 1}}},
        {"water", "through shallow water", {{HV_AIR, 0.5}, {HV_AIR_HZ, 190}, {HV_AIR_BREADTH, 60}, {HV_GRIT, 0.6}, {HV_GRIT_DENSITY, 55}, {HV_GRIT_LOW_HZ, 190}, {HV_GRIT_HIGH_HZ, 420}, {HV_GRIT_SHORT, 0.012}, {HV_GRIT_LONG, 0.030}}},
        {"rope", "rough rope sliding through the hands", {{HV_GRIT, 0.8}, {HV_GRIT_DENSITY, 230}, {HV_GRIT_LOW_HZ, 85}, {HV_GRIT_HIGH_HZ, 320}, {HV_GRIT_SHORT, 0.004}, {HV_GRIT_LONG, 0.013}}},
        // Things pressed, bent, turned or shaken: amount is how fast.
        {"ratchet", "a ratchet turning: even, crisp ticks", {{HV_KNOCK, 0.85}, {HV_KNOCK_HZ, 325}, {HV_KNOCK_FADE, 0.005}, {HV_KNOCK_RATE, 28}}},
        {"foam", "squeezing foam: many tiny soft grains", {{HV_GRIT, 0.45}, {HV_GRIT_DENSITY, 170}, {HV_GRIT_LOW_HZ, 100}, {HV_GRIT_HIGH_HZ, 210}, {HV_GRIT_SHORT, 0.005}, {HV_GRIT_LONG, 0.007}}},
        {"leather", "bending stiff leather: uneven creaks", {{HV_KNOCK, 0.7}, {HV_KNOCK_HZ, 160}, {HV_KNOCK_FADE, 0.007}, {HV_KNOCK_RATE, 60}, {HV_KNOCK_UNEVEN, 0.7}, {HV_KNOCK_RANDOM, 1}}},
        {"stick", "bending a dry stick, before it snaps", {{HV_KNOCK, 0.6}, {HV_KNOCK_HZ, 310}, {HV_KNOCK_FADE, 0.004}, {HV_KNOCK_RATE, 24}, {HV_KNOCK_UNEVEN, 0.6}, {HV_KNOCK_RANDOM, 0.8}}},
        {"rusty-hinge", "a rusty hinge: it sticks and slips", {{HV_TONE, 0.12}, {HV_TONE_HZ, 85}, {HV_KNOCK, 0.8}, {HV_KNOCK_HZ, 190}, {HV_KNOCK_FADE, 0.010}, {HV_KNOCK_RATE, 32}, {HV_KNOCK_UNEVEN, 0.3}, {HV_KNOCK_RANDOM, 0.4}}},
        {"wet-glass", "a finger squeaking over wet glass", {{HV_KNOCK, 0.5}, {HV_KNOCK_HZ, 290}, {HV_KNOCK_FADE, 0.005}, {HV_KNOCK_RATE, 95}, {HV_KNOCK_UNEVEN, 0.25}, {HV_KNOCK_RANDOM, 0.3}}},
        {"bolt", "a heavy bolt thrown about in a box", {{HV_KNOCK, 0.9}, {HV_KNOCK_HZ, 120}, {HV_KNOCK_FADE, 0.030}, {HV_KNOCK_RATE, 8}, {HV_KNOCK_UNEVEN, 0.6}, {HV_KNOCK_RANDOM, 0.5}}},
        {"marbles", "marbles shaken in a box", {{HV_KNOCK, 0.7}, {HV_KNOCK_HZ, 235}, {HV_KNOCK_FADE, 0.012}, {HV_KNOCK_RATE, 28}, {HV_KNOCK_UNEVEN, 0.8}, {HV_KNOCK_RANDOM, 1}}},
        {"matches", "a box of matches shaken", {{HV_GRIT, 0.7}, {HV_GRIT_DENSITY, 130}, {HV_GRIT_LOW_HZ, 295}, {HV_GRIT_HIGH_HZ, 345}, {HV_GRIT_SHORT, 0.003}, {HV_GRIT_LONG, 0.005}}},
        {"loose-hinge", "something with too much play, rattling", {{HV_KNOCK, 0.85}, {HV_KNOCK_HZ, 185}, {HV_KNOCK_FADE, 0.010}, {HV_KNOCK_RATE, 14}, {HV_KNOCK_UNEVEN, 0.5}, {HV_KNOCK_RANDOM, 0.4}}},
        // Weather: amount is how hard.
        {"rain", "rain on the hands", {{HV_GRIT, 0.6}, {HV_GRIT_DENSITY, 220}, {HV_GRIT_LOW_HZ, 190}, {HV_GRIT_HIGH_HZ, 420}, {HV_GRIT_SHORT, 0.002}, {HV_GRIT_LONG, 0.005}}},
        {"wind", "wind: amount is the gust", {{HV_AIR, 1}, {HV_AIR_HZ, 280}, {HV_AIR_BREADTH, 18}, {HV_RISE, 1.6}}},
        // Machines: amount is the speed or the throttle.
        {"engine", "a car engine: amount goes from idling to full speed", {{HV_TONE, 0.8}, {HV_TONE_HZ, 190}, {HV_TONE_EDGE, 0.6}, {HV_RISE, 2.2}, {HV_AIR, 0.15}, {HV_AIR_HZ, 120}, {HV_AIR_BREADTH, 40}}},
        {"helicopter", "rotor blades", {{HV_KNOCK, 1}, {HV_KNOCK_HZ, 72}, {HV_KNOCK_FADE, 0.03}, {HV_KNOCK_RATE, 12}, {HV_AIR, 0.3}, {HV_AIR_HZ, 110}, {HV_AIR_BREADTH, 30}}},
        {"train", "inside a train", {{HV_AIR, 0.3}, {HV_AIR_HZ, 100}, {HV_AIR_BREADTH, 12}, {HV_RISE, 0.7}, {HV_KNOCK, 0.9}, {HV_KNOCK_HZ, 95}, {HV_KNOCK_FADE, 0.028}, {HV_KNOCK_RATE, 6}, {HV_KNOCK_UNEVEN, 0.2}}},
        {"drill", "a drill biting", {{HV_TONE, 0.7}, {HV_TONE_HZ, 235}, {HV_TONE_EDGE, 0.4}, {HV_RISE, 1}, {HV_WOBBLE, 30}, {HV_WOBBLE_DEPTH, 0.5}, {HV_GRIT, 0.45}, {HV_GRIT_DENSITY, 1000}, {HV_GRIT_LOW_HZ, 110}, {HV_GRIT_HIGH_HZ, 420}, {HV_GRIT_SHORT, 0.003}, {HV_GRIT_LONG, 0.010}}},
        // Finding things.
        {"pulse", "a search pulse: HV_KNOCK_RATE says how near", {{HV_KNOCK, 1}, {HV_KNOCK_HZ, 200}, {HV_KNOCK_FADE, 0.02}, {HV_KNOCK_RATE, 2}}},
        {"hum", "a soft presence, such as a magic item or a machine nearby", {{HV_TONE, 0.5}, {HV_TONE_HZ, 82}, {HV_WOBBLE, 1.1}, {HV_WOBBLE_DEPTH, 0.5}}},
    };
    return all;
}

void StartFrom(const Lasting& lasting, Settings* set) {
    Settings& s = *set;
    std::fill(s, s + HV_SETTING_COUNT, 0.0);
    s[HV_SPEED] = s[HV_AMOUNT] = s[HV_WOBBLE_DEPTH] = 1;
    s[HV_TONE_HZ] = 150, s[HV_TONE_EDGE] = 0.2;
    s[HV_GRIT_DENSITY] = 400, s[HV_GRIT_LOW_HZ] = 110, s[HV_GRIT_HIGH_HZ] = 420, s[HV_GRIT_SHORT] = 0.003, s[HV_GRIT_LONG] = 0.012;
    s[HV_AIR_HZ] = 200, s[HV_AIR_BREADTH] = 40;
    s[HV_KNOCK_HZ] = 120, s[HV_KNOCK_FADE] = 0.02, s[HV_KNOCK_RATE] = 4;
    for (const auto& [setting, value] : lasting.set) s[setting] = value;
}

}  // namespace haptics
