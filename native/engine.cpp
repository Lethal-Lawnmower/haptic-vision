#include "engine.h"

#include <algorithm>
#include <cmath>
#include <thread>

namespace haptics {

namespace {

constexpr double kTurn = 6.28318530717958647692;
constexpr int kPiece = 48;         // settings are brought up to date every millisecond
constexpr int kCustomFrames = 240;
constexpr size_t kMostVoices = 160, kMostOneTime = 112;  // so that lasting effects always find room
constexpr size_t kMostRings = 400;
constexpr double kQuickest = 0.004 * kSampleRate;  // faster changes of strength would click

const double kRange[HV_SETTING_COUNT][2] = {
    {0, 4}, {0, 1}, {0.05, 20}, {0, 100}, {0, 1},              // strength, side, speed, wobble, its depth
    {0, 1}, {-4, 4},                                           // amount, rise
    {0, 4}, {10, 1000}, {0, 1},                                // tone
    {0, 4}, {1, 2000}, {20, 1000}, {20, 1000}, {0.0005, 0.5}, {0.0005, 0.5},  // grit
    {0, 4}, {20, 1000}, {1, 400},                              // air
    {0, 4}, {20, 1000}, {0.001, 1}, {0.05, 200}, {0, 1}, {0, 1},  // knocks
};

}  // namespace

double Allowed(int setting, double value) {
    const double low = kRange[setting][0], high = kRange[setting][1];
    return value >= low ? std::min(value, high) : low;  // false for a value that is not a number
}

// ---- Live ----

void Live::AddRing(double hz, double fade, double strength) {
    if (rings_.size() >= kMostRings) return;
    const double turn = kTurn * hz / kSampleRate, keep = std::exp(-1.0 / (kSampleRate * fade));
    rings_.push_back({strength, 0, std::cos(turn) * keep, std::sin(turn) * keep, static_cast<int>(fade * 6 * kSampleRate) + 1});
}

// Smooth noise of average size 1. `keep` near 1 is slow. Two simple filters, one after the other.
double Live::Noise(int which, double keep) {
    double* held = held_[which];
    held[0] = (1 - keep) * bell_(random_) + keep * held[0];
    held[1] = (1 - keep) * held[0] + keep * held[1];
    const double b = keep * keep, d = 1 - b, g = (1 - keep) * (1 - keep);
    return held[1] / std::sqrt(g * g * (1 + b) / (d * d * d));
}

void Live::Make(double* out, int frames, const Settings& set) {
    const double amount = set[HV_AMOUNT];
    const double pitch = set[HV_SPEED] * std::exp2(-set[HV_RISE] * (1 - amount));
    const double level = std::min(1.0, 5 * amount) * (0.35 + 0.65 * amount);
    std::fill(out, out + frames, 0.0);

    if (const double tone = set[HV_TONE] * level; tone > 0) {
        const double step = set[HV_TONE_HZ] * pitch / kSampleRate, edge = set[HV_TONE_EDGE];
        const double size = tone / (1 + 0.6 * edge);
        for (int i = 0; i < frames; ++i) {
            tone_ += step;
            tone_ -= std::floor(tone_);
            const double turn = kTurn * tone_;
            out[i] += size * (std::sin(turn) + edge * (0.5 * std::sin(2 * turn) + 0.3 * std::sin(3 * turn)));
        }
    }
    if (const double air = set[HV_AIR] * level; air > 0) {
        const double step = set[HV_AIR_HZ] * pitch / kSampleRate;
        const double keep = std::exp(-kTurn * set[HV_AIR_BREADTH] / kSampleRate);
        for (int i = 0; i < frames; ++i) {
            air_ += step;
            air_ -= std::floor(air_);
            out[i] += 0.5 * air * (Noise(0, keep) * std::sin(kTurn * air_) + Noise(1, keep) * std::cos(kTurn * air_));
        }
    }
    const double grit = set[HV_GRIT] * level, density = set[HV_GRIT_DENSITY] * amount / kSampleRate;
    const double low = std::log(set[HV_GRIT_LOW_HZ]), high = std::log(std::max(set[HV_GRIT_LOW_HZ], set[HV_GRIT_HIGH_HZ]));
    const double brief = set[HV_GRIT_SHORT], lasting = std::max(brief, set[HV_GRIT_LONG]);
    const double knock = set[HV_KNOCK] * level, rate = set[HV_KNOCK_RATE] * amount / kSampleRate;
    const double byChance = set[HV_KNOCK_RANDOM];
    for (int i = 0; i < frames; ++i) {
        if (grit > 0 && unit_(random_) < density) {
            const double size = std::min(2.0, -std::log(1 - unit_(random_))) * (unit_(random_) < 0.5 ? -1 : 1);  // mostly small, a few big
            AddRing(std::exp(low + (high - low) * unit_(random_)) * pitch, brief + (lasting - brief) * unit_(random_), 0.5 * grit * size);
        }
        if (knock > 0) {
            knock_ += rate;
            if (knock_ >= 1) {
                // By chance, the next gap is anything from nothing to several times the normal one.
                knock_ = byChance * (1 + std::log(1 - unit_(random_)));
                const double size = knock * (1 - set[HV_KNOCK_UNEVEN] * unit_(random_));
                AddRing(set[HV_KNOCK_HZ] * pitch, set[HV_KNOCK_FADE], size);
                AddRing(set[HV_KNOCK_HZ] * pitch * 1.7, set[HV_KNOCK_FADE] / 2, 0.4 * size);
            }
        }
        double sum = 0;
        for (size_t n = 0; n < rings_.size();) {
            Ring& ring = rings_[n];
            sum += ring.s;
            const double next = ring.c * ring.turnC - ring.s * ring.turnS;
            ring.s = ring.s * ring.turnC + ring.c * ring.turnS;
            ring.c = next;
            if (--ring.left <= 0) ring = rings_.back(), rings_.pop_back();
            else ++n;
        }
        out[i] += sum;
    }
}

// ---- Engine ----

Engine::Engine() {
    master_.Set(1, 0);
    std::thread([this] {
        try {
            MakeEffects();
        } catch (...) {  // out of memory: this must cost the haptics, never the game
            std::lock_guard<std::recursive_mutex> hold(lock_);
            for (Voice& voice : voices_) voice.done = voice.done || voice.making;
        }
    }).detach();
}

void Engine::Open(bool direct) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    direct_ = direct;
    open_ = true;
}

void Engine::Close() {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    open_ = false;
    for (Voice& voice : voices_)
        if (!voice.Lasting()) voice.done = true;
    voices_.remove_if([](const Voice& voice) { return voice.done; });
}

Engine::Voice* Engine::Look(hv_voice id) {
    for (Voice& voice : voices_)
        if (voice.id == id && !voice.done) return &voice;
    return nullptr;
}

Engine::Voice* Engine::Add(double strength, double side, bool lasting) {
    if (voices_.size() >= (lasting ? kMostVoices : kMostOneTime) || (!lasting && !open_)) return nullptr;
    voices_.emplace_back();
    Voice& voice = voices_.back();
    lastVoice_ = lastVoice_ == 0x7fffffff ? 1 : lastVoice_ + 1;
    voice.id = lastVoice_;
    voice.held = hold_;
    voice.set[HV_STRENGTH].Set(Allowed(HV_STRENGTH, strength), 0);
    voice.set[HV_SIDE].Set(Allowed(HV_SIDE, side), 0);
    voice.set[HV_SPEED].Set(1, 0);
    voice.set[HV_WOBBLE_DEPTH].Set(1, 0);
    return &voice;
}

hv_voice Engine::PlayOnce(Make make, double strength, double side) {
    hv_voice id = 0;
    {
        std::lock_guard<std::recursive_mutex> hold(lock_);
        Voice* voice = Add(strength, side, false);
        if (!voice) return 0;
        voice->making = true;
        id = voice->id;
        if (direct_) {
            Finish(id, make());
            return id;
        }
    }
    {
        std::lock_guard<std::mutex> hold(ordersLock_);
        orders_.emplace_back(id, std::move(make));
    }
    ordered_.notify_one();
    return id;
}

void Engine::MakeEffects() {
    for (;;) {
        std::pair<hv_voice, Make> order;
        {
            std::unique_lock<std::mutex> hold(ordersLock_);
            ordered_.wait(hold, [this] { return !orders_.empty(); });
            order = std::move(orders_.front());
            orders_.pop_front();
        }
        Finish(order.first, order.second());
    }
}

void Engine::Finish(hv_voice id, const Effect& effect) {
    auto sound = std::make_shared<Sound>();
    sound->left.assign(effect.left.begin(), effect.left.end());
    sound->right.assign(effect.right.begin(), effect.right.end());
    std::lock_guard<std::recursive_mutex> hold(lock_);
    if (Voice* voice = Look(id)) {
        voice->sound = std::move(sound);
        voice->making = false;
    }
}

hv_voice Engine::Play(std::shared_ptr<const Sound> sound, bool loop, double strength, double side) {
    if (!sound || sound->left.empty()) return 0;
    std::lock_guard<std::recursive_mutex> hold(lock_);
    Voice* voice = Add(strength, side, loop);
    if (!voice) return 0;
    voice->sound = std::move(sound);
    voice->loop = loop;
    return voice->id;
}

hv_voice Engine::PlayLive(const Settings& set) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    Voice* voice = Add(set[HV_STRENGTH], set[HV_SIDE], true);
    if (!voice) return 0;
    for (int i = 0; i < HV_SETTING_COUNT; ++i) voice->set[i].Set(Allowed(i, set[i]), 0);
    voice->live = std::make_unique<Live>(std::random_device{}());
    return voice->id;
}

hv_voice Engine::PlayCustom(hv_make make, void* user, double strength, double side) {
    if (!make) return 0;
    std::lock_guard<std::recursive_mutex> hold(lock_);
    Voice* voice = Add(strength, side, true);
    if (!voice) return 0;
    voice->make = make;
    voice->user = user;
    return voice->id;
}

void Engine::Set(hv_voice id, int setting, double value, double seconds) {
    if (setting < 0 || setting >= HV_SETTING_COUNT) return;
    std::lock_guard<std::recursive_mutex> hold(lock_);
    if (Voice* voice = Look(id))
        voice->set[setting].Set(Allowed(setting, value), seconds > 0 ? std::min(seconds, 3600.0) * kSampleRate : 0);
}

double Engine::Get(hv_voice id, int setting) {
    if (setting < 0 || setting >= HV_SETTING_COUNT) return 0;
    std::lock_guard<std::recursive_mutex> hold(lock_);
    const Voice* voice = Look(id);
    return voice ? voice->set[setting].now : 0;
}

void Engine::End(hv_voice id, double seconds) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    Voice* voice = Look(id);
    if (!voice) return;
    // What has not been felt yet, or cannot be now, needs no fading. Neither may a callback be called again.
    const bool silent = !open_ || voice->gainLeft < 0 || voice->paused || paused_;
    if (silent || (voice->make && !(seconds > 0))) {
        voice->done = true;
        return;
    }
    const double frames = std::max(kQuickest, seconds > 0 ? std::min(seconds, 3600.0) * kSampleRate : 0);
    voice->fadeStep = std::max(voice->fadeStep, voice->fade / frames);
}

void Engine::EndAll(double seconds) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    for (Voice& voice : voices_) End(voice.id, seconds);
}

bool Engine::Playing(hv_voice id) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    return Look(id) != nullptr;
}

void Engine::Pause(hv_voice id, bool paused) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    if (id == 0) paused_ = paused;
    else if (Voice* voice = Look(id)) voice->paused = paused;
}

void Engine::Delay(hv_voice id, double seconds) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    Voice* voice = Look(id);
    if (voice && voice->gainLeft < 0) voice->wait = seconds > 0 ? std::min(seconds, 3600.0) * kSampleRate : 0;
}

void Engine::Hold(bool on) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    hold_ = on;
    if (!on)
        for (Voice& voice : voices_) voice.held = false;
}

void Engine::Master(double strength) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    master_.Set(strength >= 0 ? std::min(strength, 1.0) : 0, 0.05 * kSampleRate);
}

double Engine::Loudness() {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    return master_.to;
}

bool Engine::Paused() {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    return paused_;
}

hv_sound Engine::Keep(Sound sound) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    sounds_[++lastSound_] = std::make_shared<const Sound>(std::move(sound));
    return lastSound_;
}

std::shared_ptr<const Sound> Engine::Find(hv_sound sound) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    const auto found = sounds_.find(sound);
    return found == sounds_.end() ? nullptr : found->second;
}

void Engine::Forget(hv_sound sound) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    sounds_.erase(sound);
}

// Adds at most kPiece frames of one voice.
void Engine::Piece(Voice& voice, double* left, double* right, int frames) {
    int first = 0;
    if (voice.wait > 0) {  // counts on while the effect is still being made, so a rhythm stays exact
        const int skip = static_cast<int>(std::min<double>(frames, std::ceil(voice.wait)));
        voice.wait = std::max(0.0, voice.wait - skip);
        first = skip;
        if (first == frames) return;
    }
    if (voice.making) return;
    const int count = frames - first;
    Settings set;
    for (int i = 0; i < HV_SETTING_COUNT; ++i) voice.set[i].Advance(count), set[i] = voice.set[i].now;

    double l[kPiece] = {}, r[kPiece] = {};
    bool ended = false;
    if (voice.live) {
        voice.live->Make(l, count, set);
        std::copy(l, l + count, r);
    } else if (voice.make) {
        for (int i = 0; i < count && !voice.done; ++i) {
            if (voice.madeAt * 2 >= voice.made.size()) {
                voice.made.assign(kCustomFrames * 2, 0.0f);
                voice.madeAt = 0;
                voice.make(voice.made.data(), kCustomFrames, voice.user);
            }
            const float a = voice.made[voice.madeAt * 2], b = voice.made[voice.madeAt * 2 + 1];
            ++voice.madeAt;
            l[i] = std::isfinite(a) ? std::clamp(a, -4.0f, 4.0f) : 0;
            r[i] = std::isfinite(b) ? std::clamp(b, -4.0f, 4.0f) : 0;
        }
    } else {
        const Sound& sound = *voice.sound;
        const size_t size = sound.left.size();
        const double step = set[HV_SPEED] * sound.rate / kSampleRate;
        for (int i = 0; i < count; ++i) {
            if (voice.at >= size) {
                if (!voice.loop) {
                    ended = true;
                    break;
                }
                voice.at = std::fmod(voice.at, static_cast<double>(size));
            }
            const size_t here = static_cast<size_t>(voice.at);
            const size_t next = here + 1 < size ? here + 1 : voice.loop ? 0 : here;
            const double part = voice.at - here;
            l[i] = sound.left[here] + part * (sound.left[next] - sound.left[here]);
            r[i] = sound.right[here] + part * (sound.right[next] - sound.right[here]);
            voice.at += step;
        }
    }

    // A pause is a quick fade too; Render leaves the voice out once it is silent.
    double gain = voice.paused || paused_ ? 0 : set[HV_STRENGTH] * voice.fade;
    if (set[HV_WOBBLE] > 0) {
        voice.wobble += set[HV_WOBBLE] * count / kSampleRate;
        voice.wobble -= std::floor(voice.wobble);
        gain *= 1 - set[HV_WOBBLE_DEPTH] * (0.5 - 0.5 * std::cos(kTurn * voice.wobble));
    }
    // Both hands at full strength in the middle; towards one side only the other hand gets weaker.
    const double root = std::sqrt(2.0), where = set[HV_SIDE] * kTurn / 4;
    const double toLeft = gain * std::min(1.0, root * std::cos(where)), toRight = gain * std::min(1.0, root * std::sin(where));
    if (voice.gainLeft < 0) voice.gainLeft = toLeft, voice.gainRight = toRight;
    // Sudden changes are spread over a few milliseconds.
    const double most = std::min(1.0, count / kQuickest);
    const double endLeft = voice.gainLeft + std::clamp(toLeft - voice.gainLeft, -most, most);
    const double endRight = voice.gainRight + std::clamp(toRight - voice.gainRight, -most, most);
    for (int i = 0; i < count; ++i) {
        const double along = (i + 1.0) / count;
        left[first + i] += l[i] * (voice.gainLeft + along * (endLeft - voice.gainLeft));
        right[first + i] += r[i] * (voice.gainRight + along * (endRight - voice.gainRight));
    }
    voice.gainLeft = endLeft;
    voice.gainRight = endRight;
    if (voice.fadeStep > 0) {
        if (voice.fade <= 0) ended = true;  // the piece that reached zero has been played
        voice.fade = std::max(0.0, voice.fade - voice.fadeStep * count);
    }
    voice.done = voice.done || ended;
}

void Engine::Render(float* stereo, int frames) {
    std::lock_guard<std::recursive_mutex> hold(lock_);
    if (rendering_) return;  // asked for by an hv_make callback, which is itself part of a rendering
    rendering_ = true;
    for (int done = 0; done < frames;) {
        const int count = std::min(kPiece, frames - done);
        double left[kPiece] = {}, right[kPiece] = {};
        for (Voice& voice : voices_) {
            const bool silent = (paused_ || voice.paused) && voice.gainLeft <= 0 && voice.gainRight <= 0;
            if (!voice.done && !voice.held && !silent) Piece(voice, left, right, count);
        }
        master_.Advance(count);
        for (int i = 0; i < count; ++i, ++done) {  // tanh rounds off overlapping effects
            stereo[2 * done] = static_cast<float>(std::tanh(left[i]) * master_.now);
            stereo[2 * done + 1] = static_cast<float>(std::tanh(right[i]) * master_.now);
        }
    }
    voices_.remove_if([](const Voice& voice) { return voice.done; });
    rendering_ = false;
}

}  // namespace haptics
