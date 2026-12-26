#include <initguid.h>
#include <windows.h>

#include <audioclient.h>
#include <endpointvolume.h>
#include <functiondiscoverykeys_devpkey.h>
#include <mmdeviceapi.h>
#include <setupapi.h>

#include "pad_output.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <cwchar>
#include <exception>
#include <vector>

namespace haptics {

namespace {

constexpr int kChannels = 4, kLeftMotor = 2, kRightMotor = 3;
constexpr DWORD kRetryMs = 3000;

// The pad's container: one id shared by everything inside one physical device.
DEFINE_PROPERTYKEY(kContainerId, 0x8c7ed206, 0x3f8a, 0x4827, 0xb3, 0xab, 0xae, 0x9e, 0x1f, 0xae, 0xfc, 0x6c, 2);
// On Wine this holds the USB ids; on Windows usually only the sound endpoint's own id.
DEFINE_PROPERTYKEY(kInstanceId, 0xb3f8fa53, 0x0004, 0x438e, 0x90, 0x03, 0x51, 0xa4, 0x6e, 0x13, 0x9b, 0xfc, 2);

template <class T>
class Com {  // releases the object when done
public:
    Com() = default;
    ~Com() { Reset(); }
    Com(const Com&) = delete;
    Com& operator=(const Com&) = delete;
    void Reset() {
        if (p_) p_->Release();
        p_ = nullptr;
    }
    T** Out() { Reset(); return &p_; }
    void** OutVoid() { return reinterpret_cast<void**>(Out()); }
    T* operator->() const { return p_; }
    T* Get() const { return p_; }
    explicit operator bool() const { return p_ != nullptr; }

private:
    T* p_ = nullptr;
};

class Lock {
public:
    explicit Lock(CRITICAL_SECTION* section) : section_(section) { EnterCriticalSection(section_); }
    ~Lock() { LeaveCriticalSection(section_); }
    Lock(const Lock&) = delete;
    Lock& operator=(const Lock&) = delete;

private:
    CRITICAL_SECTION* section_;
};

bool Contains(const std::wstring& text, const wchar_t* part) { return text.find(part) != std::wstring::npos; }

bool IsDualSense(std::wstring id) {
    for (wchar_t& c : id) c = static_cast<wchar_t>(towupper(c));
    return Contains(id, L"VID_054C&PID_0CE6") || Contains(id, L"VID_054C&PID_0DF2");  // DualSense, DualSense Edge
}

bool IsReal(const GUID& id) {
    static const GUID none = {};
    static const GUID computer = {0x00000000, 0x0000, 0x0000, {0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff, 0xff}};
    return !IsEqualGUID(id, none) && !IsEqualGUID(id, computer);
}

// Container ids of the DualSense controllers plugged in now.
std::vector<GUID> PadContainers() {
    std::vector<GUID> found;
    HDEVINFO set = SetupDiGetClassDevsW(nullptr, L"USB", nullptr, DIGCF_ALLCLASSES | DIGCF_PRESENT);
    if (set == INVALID_HANDLE_VALUE) return found;
    SP_DEVINFO_DATA device = {};
    device.cbSize = sizeof device;
    DEVPROPKEY key;
    std::memcpy(&key, &kContainerId, sizeof key);
    for (DWORD i = 0; SetupDiEnumDeviceInfo(set, i, &device); ++i) {
        wchar_t id[300] = {};
        GUID container = {};
        DEVPROPTYPE type = 0;
        if (SetupDiGetDeviceInstanceIdW(set, &device, id, 299, nullptr) && IsDualSense(id) &&
            SetupDiGetDevicePropertyW(set, &device, &key, &type, reinterpret_cast<BYTE*>(&container), sizeof container,
                                      nullptr, 0) &&
            IsReal(container))
            found.push_back(container);
    }
    SetupDiDestroyDeviceInfoList(set);
    return found;
}

// Whether a DualSense is connected by Bluetooth, which carries no haptics. Its ids then look like
// BTHENUM\{00001124-...}_VID&0002054C_PID&0CE6\..., unlike the USB form above.
bool PadOnBluetooth() {
    HDEVINFO set = SetupDiGetClassDevsW(nullptr, nullptr, nullptr, DIGCF_ALLCLASSES | DIGCF_PRESENT);
    if (set == INVALID_HANDLE_VALUE) return false;
    SP_DEVINFO_DATA device = {};
    device.cbSize = sizeof device;
    bool found = false;
    for (DWORD i = 0; !found && SetupDiEnumDeviceInfo(set, i, &device); ++i) {
        wchar_t id[300] = {};
        if (!SetupDiGetDeviceInstanceIdW(set, &device, id, 299, nullptr)) continue;
        std::wstring text = id;
        for (wchar_t& c : text) c = static_cast<wchar_t>(towupper(c));
        found = Contains(text, L"BTHENUM") && (Contains(text, L"054C_PID&0CE6") || Contains(text, L"054C_PID&0DF2"));
    }
    SetupDiDestroyDeviceInfoList(set);
    return found;
}

std::wstring Text(IPropertyStore* store, const PROPERTYKEY& key) {
    PROPVARIANT value;
    PropVariantInit(&value);
    std::wstring text;
    if (SUCCEEDED(store->GetValue(key, &value)) && value.vt == VT_LPWSTR && value.pwszVal) text = value.pwszVal;
    PropVariantClear(&value);
    return text;
}

// How surely this output belongs to a DualSense: 0 no, then by name, by USB id, by container.
int Match(IMMDevice* device, const std::vector<GUID>& pads, std::wstring* name) {
    Com<IPropertyStore> store;
    if (FAILED(device->OpenPropertyStore(STGM_READ, store.Out()))) return 0;
    *name = Text(store.Get(), PKEY_Device_FriendlyName);
    int match = Contains(*name, L"DualSense") ? 1 : 0;
    if (IsDualSense(Text(store.Get(), kInstanceId))) match = 2;
    PROPVARIANT value;
    PropVariantInit(&value);
    if (SUCCEEDED(store->GetValue(kContainerId, &value)) && value.vt == VT_CLSID && value.puuid)
        for (const GUID& pad : pads)
            if (IsEqualGUID(pad, *value.puuid)) match = 3;
    PropVariantClear(&value);
    return match;
}

bool IsFloat(const WAVEFORMATEX* format) {
    static const GUID kFloat = {0x00000003, 0x0000, 0x0010, {0x80, 0x00, 0x00, 0xaa, 0x00, 0x38, 0x9b, 0x71}};
    if (format->wBitsPerSample != 32) return false;
    if (format->wFormatTag == WAVE_FORMAT_IEEE_FLOAT) return true;
    return format->wFormatTag == WAVE_FORMAT_EXTENSIBLE &&
           IsEqualGUID(reinterpret_cast<const WAVEFORMATEXTENSIBLE*>(format)->SubFormat, kFloat);
}

}  // namespace

struct PadOutput::State {
    LogLine log;
    CRITICAL_SECTION lock;
    Engine* engine;
    Choice* choice;
    HANDLE change = nullptr;   // Start or Stop was called
    // Guarded by the lock:
    bool wanted = false, open = false, broken = false;
    // Used only by the player thread:
    std::string lastProblem;
    std::vector<float> hands;

    // The same trouble is logged once, not at every retry.
    void Problem(const std::string& text) {
        if (text == lastProblem || choice->Holder() == HV_STEAM_CONTROLLER) return;
        lastProblem = text;
        log("haptics: %s", text.c_str());
    }

    void Fill(float* out, UINT32 frames) {
        std::memset(out, 0, frames * kChannels * sizeof(float));
        hands.resize(frames * 2);
        engine->Render(hands.data(), static_cast<int>(frames));
        for (UINT32 i = 0; i < frames; ++i)
            out[i * kChannels + kLeftMotor] = hands[2 * i], out[i * kChannels + kRightMotor] = hands[2 * i + 1];
    }

    bool Wanted() {
        Lock hold(&lock);
        return wanted;
    }

    bool FindPad(IMMDeviceEnumerator* all, IMMDevice** pad, std::wstring* name) {
        Com<IMMDeviceCollection> list;
        UINT count = 0;
        if (FAILED(all->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, list.Out())) || FAILED(list->GetCount(&count)))
            return false;
        const std::vector<GUID> pads = PadContainers();
        int best = 0;
        for (UINT i = 0; i < count; ++i) {
            Com<IMMDevice> device;
            std::wstring itsName;
            if (FAILED(list->Item(i, device.Out()))) continue;
            const int match = Match(device.Get(), pads, &itsName);
            if (match <= best) continue;
            best = match;
            *name = itsName;
            if (*pad) (*pad)->Release();
            *pad = device.Get();
            (*pad)->AddRef();
        }
        if (!best) Problem(WhyNotFound(all, pads));
        return best != 0;
    }

    // The usual reasons Windows offers no DualSense sound device, most specific first, in words for the player.
    static std::string WhyNotFound(IMMDeviceEnumerator* all, const std::vector<GUID>& pads) {
        Com<IMMDeviceCollection> list;
        UINT count = 0;
        if (SUCCEEDED(all->EnumAudioEndpoints(eRender, DEVICE_STATE_DISABLED, list.Out())) && SUCCEEDED(list->GetCount(&count)))
            for (UINT i = 0; i < count; ++i) {
                Com<IMMDevice> device;
                std::wstring name;
                if (SUCCEEDED(list->Item(i, device.Out())) && Match(device.Get(), pads, &name))
                    return "the DualSense's sound device is turned off in Windows. Open Sound settings, More sound settings, "
                           "the Playback tab, show disabled devices, and enable the Wireless Controller";
            }
        if (!pads.empty())
            return "the DualSense is plugged in, but Windows shows no sound device for it. Wait a moment, or unplug it and "
                   "plug it in again";
        if (PadOnBluetooth()) return "the DualSense is connected by Bluetooth, which carries no haptics. Connect it with a USB cable";
        return "no DualSense found as a sound device. It must be connected by USB cable";
    }

    static bool IsDefault(IMMDeviceEnumerator* all, IMMDevice* pad) {
        LPWSTR id = nullptr;
        if (FAILED(pad->GetId(&id))) return false;
        bool is = false;
        for (ERole role : {eConsole, eMultimedia, eCommunications}) {
            Com<IMMDevice> standard;
            LPWSTR other = nullptr;
            if (FAILED(all->GetDefaultAudioEndpoint(eRender, role, standard.Out()))) continue;
            if (SUCCEEDED(standard->GetId(&other)) && !std::wcscmp(id, other)) is = true;
            CoTaskMemFree(other);
        }
        CoTaskMemFree(id);
        return is;
    }

    // One connection to the pad, until it goes away or is no longer wanted.
    void PlayUntilDone() {
        Com<IMMDeviceEnumerator> all;
        Com<IMMDevice> pad;
        Com<IAudioClient> client;
        Com<IAudioRenderClient> writer;
        Com<IAudioEndpointVolume> volume;
        std::wstring name;
        HRESULT result = CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator),
                                          all.OutVoid());
        if (FAILED(result)) return Problem("Windows' sound system did not answer");
        if (!FindPad(all.Get(), pad.Out(), &name)) return;

        WAVEFORMATEX* format = nullptr;
        result = pad->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, client.OutVoid());
        if (SUCCEEDED(result)) result = client->GetMixFormat(&format);
        if (FAILED(result)) return Problem("the DualSense's sound device could not be opened");
        const int channels = format->nChannels, rate = static_cast<int>(format->nSamplesPerSec);
        const bool usable = channels == kChannels && rate == kSampleRate && IsFloat(format);
        HANDLE ready = CreateEventW(nullptr, FALSE, FALSE, nullptr);
        UINT32 size = 0;
        REFERENCE_TIME period = 100000;
        if (usable) {
            result = client->Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_EVENTCALLBACK, 0, 0, format, nullptr);
            client->GetDevicePeriod(&period, nullptr);
            if (SUCCEEDED(result)) result = client->SetEventHandle(ready);
            if (SUCCEEDED(result)) result = client->GetBufferSize(&size);
            if (SUCCEEDED(result)) result = client->GetService(__uuidof(IAudioRenderClient), writer.OutVoid());
        }
        CoTaskMemFree(format);
        if (!usable || FAILED(result)) {
            CloseHandle(ready);
            if (channels != kChannels)
                return Problem("the DualSense is set to " + std::to_string(channels) +
                               " channels, which leaves out the motors. In Windows' sound settings, configure it as Quadraphonic");
            if (rate != kSampleRate)
                return Problem("the DualSense is set to " + std::to_string(rate) +
                               " Hz. In its sound properties, on the Advanced tab, choose 48000 Hz");
            if (!usable) return Problem("the DualSense's sound format is not the expected 48000 Hz float");
            if (result == AUDCLNT_E_DEVICE_IN_USE)
                return Problem("another program is using the DualSense's sound on its own, such as DSX or DS4Windows. "
                               "Close it, or in the controller's sound properties, on the Advanced tab, turn off "
                               "Allow applications to take exclusive control");
            return Problem("could not start the DualSense's sound (error " + std::to_string(static_cast<long>(result)) + ")");
        }

        if (!choice->Take(HV_DUALSENSE)) {
            CloseHandle(ready);
            return;
        }

        // The motors follow the device's volume. Raise it while playing, unless Windows also
        // sends ordinary sound (perhaps a screen reader) to the pad: that would get louder too.
        const bool isDefault = IsDefault(all.Get(), pad.Get());
        float level = -1;
        BOOL muted = FALSE;
        bool raised = false;
        if (SUCCEEDED(pad->Activate(__uuidof(IAudioEndpointVolume), CLSCTX_ALL, nullptr, volume.OutVoid()))) {
            volume->GetMasterVolumeLevelScalar(&level);
            volume->GetMute(&muted);
            if (!isDefault && level >= 0 && (level < 0.995f || muted))
                raised = SUCCEEDED(volume->SetMasterVolumeLevelScalar(1.0f, nullptr)) &&
                         SUCCEEDED(volume->SetMute(FALSE, nullptr));
        }
        log("haptics: playing on '%ls', buffer %u, period %.1f ms, volume was %d%%%s%s%s", name.c_str(), size,
            period / 10000.0, static_cast<int>(level * 100 + 0.5f), muted ? ", muted" : "", raised ? ", raised for now" : "",
            isDefault ? ". Windows also uses the controller as its normal sound output" : "");
        lastProblem.clear();

        // Keep little queued, so effects start soon after the event.
        const UINT32 queued = std::min(size, std::max<UINT32>(480, static_cast<UINT32>(period * kSampleRate / 10000000)) * 2);
        {
            Lock hold(&lock);
            open = true;
        }
        engine->Open();
        result = client->Start();
        while (SUCCEEDED(result) && Wanted() && choice->Keep(HV_DUALSENSE)) {
            UINT32 padding = 0;
            result = client->GetCurrentPadding(&padding);
            if (FAILED(result)) break;
            if (padding < queued) {
                BYTE* data = nullptr;
                result = writer->GetBuffer(queued - padding, &data);
                if (FAILED(result)) break;
                Fill(reinterpret_cast<float*>(data), queued - padding);
                result = writer->ReleaseBuffer(queued - padding, 0);
                if (FAILED(result)) break;
            }
            if (WaitForSingleObject(ready, 2000) != WAIT_OBJECT_0) {
                Problem("the DualSense's sound stopped moving");
                break;
            }
        }
        {
            Lock hold(&lock);
            open = false;
        }
        engine->Close();
        client->Stop();
        if (raised) {
            volume->SetMasterVolumeLevelScalar(level, nullptr);
            volume->SetMute(muted, nullptr);
        }
        CloseHandle(ready);
        if (FAILED(result)) Problem("the DualSense went away (error " + std::to_string(static_cast<long>(result)) + ")");
        else if (!Wanted()) log("haptics: let the DualSense go");
        else if (!choice->Keep(HV_DUALSENSE)) log("haptics: let the DualSense go, for the Steam Controller");
    }

    void PlayForever() {
        CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        for (;;) {
            if (Wanted()) {
                PlayUntilDone();
                choice->Done(HV_DUALSENSE);
            }
            WaitForSingleObject(change, Wanted() ? kRetryMs : INFINITE);
        }
    }

    // A fault here must cost only the haptics, never the game.
    template <void (State::*Work)()>
    static DWORD WINAPI Thread(void* state) {
        State* self = static_cast<State*>(state);
        try {
            (self->*Work)();
        } catch (const std::exception& error) {
            self->log("haptics: off for this session (%s)", error.what());
        } catch (...) {
            self->log("haptics: off for this session");
        }
        Lock hold(&self->lock);
        self->wanted = self->open = false;
        self->choice->Done(HV_DUALSENSE);
        self->broken = true;
        self->engine->Close();
        return 0;
    }
};

PadOutput::PadOutput(LogLine log, Engine* engine, Choice* choice) : state_(new State) {
    state_->log = log;
    state_->engine = engine;
    state_->choice = choice;
    InitializeCriticalSection(&state_->lock);
    state_->change = CreateEventW(nullptr, FALSE, FALSE, nullptr);
    HANDLE player = CreateThread(nullptr, 0, State::Thread<&State::PlayForever>, state_, 0, nullptr);
    if (player) SetThreadPriority(player, THREAD_PRIORITY_TIME_CRITICAL);
    if (player) CloseHandle(player);
}

void PadOutput::Start() {
    {
        Lock hold(&state_->lock);
        state_->wanted = !state_->broken;
    }
    SetEvent(state_->change);
}

void PadOutput::Stop() {
    {
        Lock hold(&state_->lock);
        state_->wanted = false;
    }
    SetEvent(state_->change);
}

bool PadOutput::Ready() const {
    Lock hold(&state_->lock);
    return state_->open;
}

bool PadOutput::Wanted() const {
    Lock hold(&state_->lock);
    return state_->wanted;
}

}  // namespace haptics
