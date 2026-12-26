#include <windows.h>

#include <setupapi.h>
extern "C" {
#include <hidsdi.h>
}

#include <algorithm>
#include <cstring>
#include <memory>

#include "controls.h"

namespace haptics {

namespace {

class WindowsPad : public PadFile {
public:
    WindowsPad(HANDLE file, USHORT in, USHORT out, USHORT feature) : file_(file), out_(out), feature_(feature), buffer_(in) {
        reading_.hEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        writing_.hEvent = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    }
    ~WindowsPad() override {
        DWORD done = 0;
        if (waiting_ && CancelIoEx(file_, &reading_)) GetOverlappedResult(file_, &reading_, &done, TRUE);
        CloseHandle(file_);
        CloseHandle(reading_.hEvent);
        CloseHandle(writing_.hEvent);
    }
    bool Feature(uint8_t* report, size_t size) override {
        std::vector<uint8_t> whole(std::max<size_t>(feature_, size), 0);  // Windows wants room for the longest one
        whole[0] = report[0];
        if (!HidD_GetFeature(file_, whole.data(), static_cast<ULONG>(whole.size()))) return false;
        std::copy(whole.begin(), whole.begin() + size, report);
        return true;
    }
    bool Write(const std::vector<uint8_t>& report) override {
        std::vector<uint8_t> whole = report;
        whole.resize(std::max<size_t>(out_, report.size()), 0);
        DWORD done = 0;
        if (!WriteFile(file_, whole.data(), static_cast<DWORD>(whole.size()), nullptr, &writing_) && GetLastError() != ERROR_IO_PENDING)
            return false;
        if (WaitForSingleObject(writing_.hEvent, 500) != WAIT_OBJECT_0) CancelIoEx(file_, &writing_);
        return GetOverlappedResult(file_, &writing_, &done, TRUE) != 0;
    }
    int Read(uint8_t* report, int milliseconds) override {
        DWORD done = 0;
        if (!waiting_) {
            if (!ReadFile(file_, buffer_.data(), static_cast<DWORD>(buffer_.size()), nullptr, &reading_) && GetLastError() != ERROR_IO_PENDING)
                return -1;
            waiting_ = true;
        }
        if (WaitForSingleObject(reading_.hEvent, static_cast<DWORD>(milliseconds)) != WAIT_OBJECT_0) return 0;
        waiting_ = false;
        if (!GetOverlappedResult(file_, &reading_, &done, FALSE) || done < 64) return -1;
        std::memcpy(report, buffer_.data(), 64);
        return 1;
    }

private:
    HANDLE file_;
    USHORT out_, feature_;
    std::vector<uint8_t> buffer_;
    OVERLAPPED reading_ = {}, writing_ = {};
    bool waiting_ = false;
};

// What makes a device the one we want.
using Fits = bool (*)(const HIDD_ATTRIBUTES& id, const HIDP_CAPS& sizes);

// 64 bytes means USB; over Bluetooth the reports are longer and laid out differently.
bool IsDualSense(const HIDD_ATTRIBUTES& id, const HIDP_CAPS& sizes) {
    return id.VendorID == 0x054C && (id.ProductID == 0x0CE6 || id.ProductID == 0x0DF2) && sizes.InputReportByteLength == 64 &&
           sizes.UsagePage == 1 && sizes.Usage == 5;
}

// It is also a mouse and a keyboard. Its haptics are in the part of Valve's own.
bool IsSteamController(const HIDD_ATTRIBUTES& id, const HIDP_CAPS& sizes) {
    return id.VendorID == 0x28DE && id.ProductID == 0x1302 && sizes.UsagePage == 0xFF00 && sizes.OutputReportByteLength == 64;
}

PadFile* TryPath(const wchar_t* path, Fits fits) {
    HANDLE file = CreateFileW(path, GENERIC_READ | GENERIC_WRITE, FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING,
                              FILE_FLAG_OVERLAPPED, nullptr);
    if (file == INVALID_HANDLE_VALUE) return nullptr;
    HIDD_ATTRIBUTES id = {};
    id.Size = sizeof id;
    PHIDP_PREPARSED_DATA layout = nullptr;
    HIDP_CAPS sizes = {};
    if (HidD_GetAttributes(file, &id) && HidD_GetPreparsedData(file, &layout)) {
        HidP_GetCaps(layout, &sizes);
        HidD_FreePreparsedData(layout);
        if (fits(id, sizes))
            return new WindowsPad(file, sizes.InputReportByteLength, sizes.OutputReportByteLength, sizes.FeatureReportByteLength);
    }
    CloseHandle(file);
    return nullptr;
}

PadFile* Open(Fits fits) {
    GUID hid;
    HidD_GetHidGuid(&hid);
    HDEVINFO set = SetupDiGetClassDevsW(&hid, nullptr, nullptr, DIGCF_PRESENT | DIGCF_DEVICEINTERFACE);
    if (set == INVALID_HANDLE_VALUE) return nullptr;
    PadFile* pad = nullptr;
    SP_DEVICE_INTERFACE_DATA device = {};
    device.cbSize = sizeof device;
    for (DWORD i = 0; !pad && SetupDiEnumDeviceInterfaces(set, nullptr, &hid, i, &device); ++i) {
        DWORD size = 0;
        SetupDiGetDeviceInterfaceDetailW(set, &device, nullptr, 0, &size, nullptr);
        if (!size) continue;
        std::vector<BYTE> room(size);
        auto* detail = reinterpret_cast<SP_DEVICE_INTERFACE_DETAIL_DATA_W*>(room.data());
        detail->cbSize = sizeof *detail;
        if (SetupDiGetDeviceInterfaceDetailW(set, &device, detail, size, nullptr, nullptr)) pad = TryPath(detail->DevicePath, fits);
    }
    SetupDiDestroyDeviceInfoList(set);
    return pad;
}

}  // namespace

PadFile* OpenPad() { return Open(IsDualSense); }

PadFile* OpenSteamPad() { return Open(IsSteamController); }

bool SteamPadThere() { return std::unique_ptr<PadFile>(OpenSteamPad()) != nullptr; }  // shared, so nobody notices

}  // namespace haptics
