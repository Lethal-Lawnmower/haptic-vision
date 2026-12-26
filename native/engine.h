#pragma once

// Everything that is playing, mixed into left and right. Knows nothing of devices or operating systems.

#include <condition_variable>
#include <deque>
#include <functional>
#include <list>
#include <map>
#include <memory>
#include <mutex>
#include <random>
#include <string>
#include <vector>

#include "effects.h"
#include "haptic_vision.h"

namespace haptics {

struct Sound {
    std::vector<float> left, right;  // the same length
    double rate = kSampleRate;
};

// A setting on its way to a new value.
struct Slide {
    double now = 0, to = 0, left = 0;  // left: frames still to go
    void Set(double value, double frames) {
        to = value;
        left = frames;
        if (left <= 0) now = to;
    }
    void Advance(double frames) {
        if (left <= frames) now = to, left = 0;
        else now += (to - now) * frames / left, left -= frames;
    }
};

using Settings = double[HV_SETTING_COUNT];

// A lasting effect: a tone, grit, air and knocks, each as strong as its setting says.
class Live {
public:
    explicit Live(unsigned seed) : random_(seed) {}
    void Make(double* out, int frames, const Settings& set);

private:
    struct Ring {  // one tiny tap, fading away
        double c, s, turnC, turnS;
        int left;
    };
    void AddRing(double hz, double fade, double strength);
    double Noise(int which, double keep);

    std::mt19937 random_;
    std::uniform_real_distribution<double> unit_{0.0, 1.0};
    std::normal_distribution<double> bell_;
    std::vector<Ring> rings_;
    double tone_ = 0, air_ = 0, knock_ = 1;  // places in their turns; a knock comes at 1
    double held_[2][2] = {};
};

class Engine {
public:
    using Make = std::function<Effect()>;

    Engine();

    // While closed, one-time effects are refused and lasting ones wait.
    // `direct`: effects are made by the caller at once, for rendering without a controller.
    void Open(bool direct = false);
    void Close();
    void Render(float* stereo, int frames);

    hv_voice PlayOnce(Make make, double strength, double side);  // made soon, on another thread
    hv_voice Play(std::shared_ptr<const Sound> sound, bool loop, double strength, double side);
    hv_voice PlayLive(const Settings& set);
    hv_voice PlayCustom(hv_make make, void* user, double strength, double side);

    void Set(hv_voice voice, int setting, double value, double seconds);
    double Get(hv_voice voice, int setting);
    void End(hv_voice voice, double seconds);
    bool Playing(hv_voice voice);
    void Pause(hv_voice voice, bool paused);
    void Delay(hv_voice voice, double seconds);
    void Hold(bool on);
    void EndAll(double seconds);
    void Master(double strength);
    double Loudness();  // the last strength given to Master
    bool Paused();

    hv_sound Keep(Sound sound);
    std::shared_ptr<const Sound> Find(hv_sound sound);
    void Forget(hv_sound sound);

private:
    struct Voice {
        hv_voice id = 0;
        bool making = false, held = false, paused = false, loop = false, done = false;
        std::shared_ptr<const Sound> sound;
        std::unique_ptr<Live> live;
        hv_make make = nullptr;
        void* user = nullptr;
        std::vector<float> made;  // from `make`, not yet played
        size_t madeAt = 0;
        double at = 0;        // place in the sound
        double wait = 0;      // frames of silence still to come
        double wobble = 0;    // place in its turn
        double fade = 1, fadeStep = 0;
        double gainLeft = -1, gainRight = -1;  // at the end of the last piece; -1: not started
        Slide set[HV_SETTING_COUNT];
        bool Lasting() const { return live || make || loop; }
    };

    Voice* Look(hv_voice voice);
    Voice* Add(double strength, double side, bool lasting);
    void Piece(Voice& voice, double* left, double* right, int frames);
    void MakeEffects();
    void Finish(hv_voice voice, const Effect& effect);

    // Recursive, so that an hv_make callback may call the library again.
    std::recursive_mutex lock_;
    std::list<Voice> voices_;
    std::map<hv_sound, std::shared_ptr<const Sound>> sounds_;
    int lastVoice_ = 0, lastSound_ = 0;
    bool open_ = false, direct_ = false, hold_ = false, paused_ = false, rendering_ = false;
    Slide master_;

    std::mutex ordersLock_;
    std::condition_variable ordered_;
    std::deque<std::pair<hv_voice, Make>> orders_;
};

// The allowed range of each setting. A game's mistake (such as 0/0) becomes the lowest value, never a jolt.
double Allowed(int setting, double value);

}  // namespace haptics
