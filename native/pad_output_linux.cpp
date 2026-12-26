// Through PulseAudio's library, which PipeWire answers too. Both that and ALSA are looked up while running, so a game
// still starts on a computer that lacks them.
#include <alsa/asoundlib.h>
#include <dlfcn.h>
#include <pulse/pulseaudio.h>

#include <algorithm>
#include <chrono>
#include <condition_variable>
#include <cstring>
#include <string>
#include <thread>

#include "pad_output.h"

namespace haptics {

namespace {

constexpr int kChannels = 4, kLeftMotor = 2, kRightMotor = 3;
constexpr unsigned kQueuedBytes = kSampleRate / 100 * kChannels * sizeof(float);  // 10 ms, so effects start at once

// The functions we use from each library, by their own names.
#define PULSE_FUNCTIONS(F)                                                                                              \
    F(pa_mainloop_new) F(pa_mainloop_free) F(pa_mainloop_get_api) F(pa_mainloop_iterate) F(pa_mainloop_prepare)         \
    F(pa_mainloop_poll) F(pa_mainloop_dispatch) F(pa_context_new) F(pa_context_unref) F(pa_context_connect)             \
    F(pa_context_disconnect) F(pa_context_get_state) F(pa_context_get_sink_info_list)                                   \
    F(pa_context_get_sink_info_by_index) F(pa_operation_unref) F(pa_operation_get_state) F(pa_proplist_gets)            \
    F(pa_stream_new) F(pa_stream_unref) F(pa_stream_connect_playback) F(pa_stream_disconnect) F(pa_stream_get_state)    \
    F(pa_stream_write) F(pa_stream_writable_size) F(pa_sw_volume_to_linear)
#define ALSA_FUNCTIONS(F)                                                                                               \
    F(snd_ctl_open) F(snd_ctl_close) F(snd_ctl_elem_value_malloc) F(snd_ctl_elem_value_free)                            \
    F(snd_ctl_elem_value_set_interface) F(snd_ctl_elem_value_set_name) F(snd_ctl_elem_value_get_integer)                \
    F(snd_ctl_elem_value_set_integer) F(snd_ctl_elem_read) F(snd_ctl_elem_write)

#define MEMBER(name) decltype(&::name) name = nullptr;
#define LOOK_UP(name) all = (this->name = reinterpret_cast<decltype(&::name)>(dlsym(library, #name))) && all;

struct Pulse {
    PULSE_FUNCTIONS(MEMBER)
    bool Load() {
        void* library = dlopen("libpulse.so.0", RTLD_NOW | RTLD_LOCAL);
        bool all = library != nullptr;
        if (all) { PULSE_FUNCTIONS(LOOK_UP) }
        return all;
    }
};

struct Alsa {
    ALSA_FUNCTIONS(MEMBER)
    bool Load() {
        void* library = dlopen("libasound.so.2", RTLD_NOW | RTLD_LOCAL);
        bool all = library != nullptr;
        if (all) { ALSA_FUNCTIONS(LOOK_UP) }
        return all;
    }
};

// The controller's own volume, which the desktop may have left at nothing. Full while this lives, then put back.
class FullVolume {
public:
    FullVolume(const Alsa* alsa, const std::string& card) : alsa_(alsa) {
        if (!alsa || card.empty() || alsa->snd_ctl_open(&control_, ("hw:" + card).c_str(), 0) < 0) return;
        if (alsa->snd_ctl_elem_value_malloc(&value_) < 0) return;
        alsa->snd_ctl_elem_value_set_interface(value_, SND_CTL_ELEM_IFACE_MIXER);
        alsa->snd_ctl_elem_value_set_name(value_, "PCM Playback Volume");
        if (alsa->snd_ctl_elem_read(control_, value_) < 0) return;
        for (unsigned i = 0; i < kChannels; ++i) before_[i] = alsa->snd_ctl_elem_value_get_integer(value_, i);
        changed_ = Write([](unsigned) { return 100L; });
    }
    ~FullVolume() {
        if (changed_) Write([this](unsigned i) { return before_[i]; });
        if (value_) alsa_->snd_ctl_elem_value_free(value_);
        if (control_) alsa_->snd_ctl_close(control_);
    }
    FullVolume(const FullVolume&) = delete;
    FullVolume& operator=(const FullVolume&) = delete;

private:
    template <class F>
    bool Write(F level) {
        for (unsigned i = 0; i < kChannels; ++i) alsa_->snd_ctl_elem_value_set_integer(value_, i, level(i));
        return alsa_->snd_ctl_elem_write(control_, value_) >= 0;
    }
    const Alsa* alsa_;
    snd_ctl_t* control_ = nullptr;
    snd_ctl_elem_value_t* value_ = nullptr;
    long before_[kChannels] = {};
    bool changed_ = false;
};

struct Sink {
    bool found = false, usable = false, muted = false;
    std::string name, card;
    uint32_t index = PA_INVALID_INDEX;
    double volume[kChannels] = {1, 1, 1, 1};
};

}  // namespace

struct PadOutput::State {
    LogLine log;
    Engine* engine;
    Choice* choice;
    mutable std::mutex lock;
    std::condition_variable change;
    bool wanted = false, open = false;  // guarded by the lock
    // Used only by the player thread:
    Pulse pulse;
    Alsa alsa;
    bool haveAlsa = false;
    std::string lastProblem;

    bool Wanted() const {
        std::lock_guard<std::mutex> hold(lock);
        return wanted;
    }

    // The same trouble is told once, not at every retry.
    void Problem(const std::string& text) {
        if (text == lastProblem || choice->Holder() == HV_STEAM_CONTROLLER) return;
        lastProblem = text;
        log("haptics: %s", text.c_str());
    }

    struct Question {  // for the list of sound devices
        const Pulse* pulse;
        Sink sink;
    };

    static void Answer(pa_context*, const pa_sink_info* info, int end, void* user) {
        if (end || !info) return;
        auto* question = static_cast<Question*>(user);
        const Pulse& pulse = *question->pulse;
        const auto text = [&](const char* key) {
            const char* value = pulse.pa_proplist_gets(info->proplist, key);
            return std::string(value ? value : "");
        };
        const std::string maker = text("device.vendor.id"), product = text("device.product.id");
        const bool byId = maker.find("54c") != std::string::npos &&
                          (product.find("ce6") != std::string::npos || product.find("df2") != std::string::npos);
        if (!byId && !std::strstr(info->name, "DualSense")) return;
        Sink sink;
        sink.found = true;
        sink.name = info->name;
        sink.index = info->index;
        sink.card = text("alsa.card");
        sink.muted = info->mute;
        const pa_channel_map& map = info->channel_map;
        sink.usable = map.channels == kChannels && map.map[kLeftMotor] == PA_CHANNEL_POSITION_REAR_LEFT &&
                      map.map[kRightMotor] == PA_CHANNEL_POSITION_REAR_RIGHT;
        for (int i = 0; i < kChannels && i < info->volume.channels; ++i)
            sink.volume[i] = pulse.pa_sw_volume_to_linear(info->volume.values[i]);
        if (!question->sink.found || (sink.usable && !question->sink.usable)) question->sink = sink;
    }

    // Lets the connection work for a moment. False if it is gone or no longer wanted.
    bool Turn(pa_mainloop* loop, int milliseconds) {
        return pulse.pa_mainloop_prepare(loop, milliseconds * 1000) >= 0 && pulse.pa_mainloop_poll(loop) >= 0 &&
               pulse.pa_mainloop_dispatch(loop) >= 0 && Wanted();
    }

    void PlayUntilDone() {
        pa_mainloop* loop = pulse.pa_mainloop_new();
        pa_context* context = loop ? pulse.pa_context_new(pulse.pa_mainloop_get_api(loop), "Haptic Vision") : nullptr;
        if (context) {
            if (pulse.pa_context_connect(context, nullptr, PA_CONTEXT_NOAUTOSPAWN, nullptr) < 0) Problem("the sound system did not answer");
            else Connected(loop, context);
            pulse.pa_context_disconnect(context);
            pulse.pa_context_unref(context);
        }
        if (loop) pulse.pa_mainloop_free(loop);
    }

    void Connected(pa_mainloop* loop, pa_context* context) {
        for (pa_context_state_t state; (state = pulse.pa_context_get_state(context)) != PA_CONTEXT_READY;) {
            if (!PA_CONTEXT_IS_GOOD(state)) return Problem("the sound system did not answer");
            if (!Turn(loop, 100)) return;
        }
        Question question{&pulse, {}};
        pa_operation* asking = pulse.pa_context_get_sink_info_list(context, Answer, &question);
        if (!asking) return Problem("the sound system did not list its devices");
        while (pulse.pa_operation_get_state(asking) == PA_OPERATION_RUNNING && Turn(loop, 100)) {}
        const bool answered = pulse.pa_operation_get_state(asking) == PA_OPERATION_DONE;
        pulse.pa_operation_unref(asking);
        if (!answered) return;
        const Sink& sink = question.sink;
        if (!sink.found) return Problem("no DualSense found as a sound device. It must be connected by USB cable");
        if (!sink.usable)
            return Problem("the DualSense's sound profile leaves out the motors. In the desktop's sound settings, choose "
                           "the profile with four channels, such as 'Direct'");

        pa_sample_spec format = {PA_SAMPLE_FLOAT32LE, kSampleRate, kChannels};
        pa_channel_map map = {kChannels, {PA_CHANNEL_POSITION_FRONT_LEFT, PA_CHANNEL_POSITION_FRONT_RIGHT,
                                          PA_CHANNEL_POSITION_REAR_LEFT, PA_CHANNEL_POSITION_REAR_RIGHT}};
        pa_stream* stream = pulse.pa_stream_new(context, "Haptics", &format, &map);
        if (!stream) return Problem("could not start the DualSense's sound");
        const uint32_t any = static_cast<uint32_t>(-1);
        const pa_buffer_attr buffer = {any, kQueuedBytes, 0, any, any};
        const auto flags = static_cast<pa_stream_flags_t>(PA_STREAM_ADJUST_LATENCY | PA_STREAM_DONT_MOVE | PA_STREAM_NO_REMIX_CHANNELS);
        if (pulse.pa_stream_connect_playback(stream, sink.name.c_str(), &buffer, flags, nullptr, nullptr) < 0)
            Problem("could not start the DualSense's sound");
        else Play(loop, context, stream, &question);
        pulse.pa_stream_disconnect(stream);
        pulse.pa_stream_unref(stream);
    }

    void Play(pa_mainloop* loop, pa_context* context, pa_stream* stream, Question* question) {
        for (pa_stream_state_t state; (state = pulse.pa_stream_get_state(stream)) != PA_STREAM_READY;) {
            if (!PA_STREAM_IS_GOOD(state)) return Problem("could not start the DualSense's sound");
            if (!Turn(loop, 100)) return;
        }
        if (!choice->Take(HV_DUALSENSE)) return;
        FullVolume full(haveAlsa ? &alsa : nullptr, question->sink.card);
        log("haptics: playing on '%s'%s", question->sink.name.c_str(),
            question->sink.muted ? ". It is MUTED in the desktop's sound settings, so nothing can be felt" : "");
        lastProblem.clear();
        {
            std::lock_guard<std::mutex> hold(lock);
            open = true;
        }
        engine->Open();
        std::vector<float> hands, out;
        auto nextLook = std::chrono::steady_clock::now();
        pa_operation* asking = nullptr;
        while (PA_STREAM_IS_GOOD(pulse.pa_stream_get_state(stream))) {
            const size_t room = pulse.pa_stream_writable_size(stream);
            const int frames = room == static_cast<size_t>(-1) ? 0 : static_cast<int>(room / (kChannels * sizeof(float)));
            if (frames > 0) {
                hands.resize(frames * 2);
                out.assign(frames * kChannels, 0.0f);
                engine->Render(hands.data(), frames);
                // The desktop's volume for the pad is undone here, so strength means the same whatever it is set to.
                const double* volume = question->sink.volume;
                for (int i = 0; i < frames; ++i) {
                    out[i * kChannels + kLeftMotor] = static_cast<float>(hands[2 * i] / std::max(0.01, volume[kLeftMotor]));
                    out[i * kChannels + kRightMotor] = static_cast<float>(hands[2 * i + 1] / std::max(0.01, volume[kRightMotor]));
                }
                if (pulse.pa_stream_write(stream, out.data(), out.size() * sizeof(float), nullptr, 0, PA_SEEK_RELATIVE) < 0) break;
            }
            // Someone may change that volume while we play.
            if (asking && pulse.pa_operation_get_state(asking) != PA_OPERATION_RUNNING) pulse.pa_operation_unref(asking), asking = nullptr;
            if (!asking && std::chrono::steady_clock::now() >= nextLook) {
                asking = pulse.pa_context_get_sink_info_by_index(context, question->sink.index, Refresh, question);
                nextLook = std::chrono::steady_clock::now() + std::chrono::milliseconds(500);
            }
            if (!Turn(loop, 50) || !choice->Keep(HV_DUALSENSE)) break;
        }
        if (asking) pulse.pa_operation_unref(asking);
        {
            std::lock_guard<std::mutex> hold(lock);
            open = false;
        }
        engine->Close();
        if (!choice->Keep(HV_DUALSENSE)) log("haptics: let the DualSense go, for the Steam Controller");
        else if (Wanted()) Problem("the DualSense went away");
        else log("haptics: let the DualSense go");
    }

    static void Refresh(pa_context*, const pa_sink_info* info, int end, void* user) {
        if (end || !info) return;
        auto* question = static_cast<Question*>(user);
        for (int i = 0; i < kChannels && i < info->volume.channels; ++i)
            question->sink.volume[i] = question->pulse->pa_sw_volume_to_linear(info->volume.values[i]);
    }

    void Run() {
        if (!pulse.Load()) {
            choice->Done(HV_DUALSENSE);
            return log("haptics: off on the DualSense, because libpulse.so.0 is not on this system");
        }
        haveAlsa = alsa.Load();
        for (;;) {
            if (Wanted()) {
                PlayUntilDone();
                choice->Done(HV_DUALSENSE);
            }
            std::unique_lock<std::mutex> hold(lock);
            if (wanted) change.wait_for(hold, std::chrono::seconds(3), [this] { return !wanted; });
            else change.wait(hold, [this] { return wanted; });
        }
    }
};

PadOutput::PadOutput(LogLine log, Engine* engine, Choice* choice) : state_(new State) {
    state_->log = log;
    state_->engine = engine;
    state_->choice = choice;
    std::thread([state = state_] {
        try {
            state->Run();
        } catch (const std::exception& error) {  // a fault here must cost only the haptics, never the game
            state->log("haptics: off for this session (%s)", error.what());
            state->choice->Done(HV_DUALSENSE);
            state->engine->Close();
        }
    }).detach();
}

void PadOutput::Start() {
    std::lock_guard<std::mutex> hold(state_->lock);
    state_->wanted = true;
    state_->change.notify_all();
}

void PadOutput::Stop() {
    std::lock_guard<std::mutex> hold(state_->lock);
    state_->wanted = false;
    state_->change.notify_all();
}

bool PadOutput::Wanted() const { return state_->Wanted(); }

bool PadOutput::Ready() const {
    std::lock_guard<std::mutex> hold(state_->lock);
    return state_->open;
}

}  // namespace haptics
