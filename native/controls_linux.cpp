#include <fcntl.h>
#include <glob.h>
#include <linux/hidraw.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <unistd.h>

#include <algorithm>
#include <fstream>
#include <initializer_list>
#include <sstream>
#include <string>

#include "controls.h"

namespace haptics {

namespace {

class LinuxPad : public PadFile {
public:
    explicit LinuxPad(int file) : file_(file) {}
    ~LinuxPad() override { close(file_); }
    bool Feature(uint8_t* report, size_t size) override { return ioctl(file_, HIDIOCGFEATURE(size), report) >= 0; }
    bool Write(const std::vector<uint8_t>& report) override {
        return write(file_, report.data(), report.size()) == static_cast<ssize_t>(report.size());
    }
    int Read(uint8_t* report, int milliseconds) override {
        pollfd wait = {file_, POLLIN, 0};
        const int ready = poll(&wait, 1, milliseconds);
        if (ready == 0) return 0;
        if (ready < 0 || !(wait.revents & POLLIN)) return -1;
        return read(file_, report, 64) == 64 ? 1 : -1;
    }

private:
    int file_;
};

}  // namespace

namespace {

// The first controller with one of these ids, such as /dev/hidraw3, or nothing.
std::string Find(std::initializer_list<const char*> ids) {
    glob_t found = {};
    std::string device;
    if (glob("/sys/class/hidraw/hidraw*/device/uevent", 0, nullptr, &found) == 0)
        for (size_t i = 0; i < found.gl_pathc && device.empty(); ++i) {
            const std::string path = found.gl_pathv[i];
            std::stringstream text;
            text << std::ifstream(path).rdbuf();
            const std::string all = text.str();
            if (std::none_of(ids.begin(), ids.end(), [&](const char* id) { return all.find(id) != std::string::npos; })) continue;
            const size_t from = path.find("hidraw/") + 7;
            device = "/dev/" + path.substr(from, path.find('/', from) - from);
        }
    globfree(&found);
    return device;
}

PadFile* Open(const std::string& device) {
    const int file = device.empty() ? -1 : open(device.c_str(), O_RDWR | O_CLOEXEC);
    return file < 0 ? nullptr : new LinuxPad(file);
}

// 0003 is USB.
std::string FindSteamPad() { return Find({"HID_ID=0003:000028DE:00001302"}); }

}  // namespace

PadFile* OpenPad() {
    return Open(Find({"HID_ID=0003:0000054C:00000CE6", "HID_ID=0003:0000054C:00000DF2"}));  // DualSense, DualSense Edge
}

bool SteamPadThere() { return !FindSteamPad().empty(); }

PadFile* OpenSteamPad() { return Open(FindSteamPad()); }

}  // namespace haptics
