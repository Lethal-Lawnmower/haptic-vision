#include <fcntl.h>
#include <glob.h>
#include <linux/hidraw.h>
#include <poll.h>
#include <sys/ioctl.h>
#include <unistd.h>

#include <fstream>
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

PadFile* OpenPad() {
    glob_t found = {};
    int file = -1;
    if (glob("/sys/class/hidraw/hidraw*/device/uevent", 0, nullptr, &found) == 0)
        for (size_t i = 0; i < found.gl_pathc && file < 0; ++i) {
            const std::string path = found.gl_pathv[i];
            std::stringstream text;
            text << std::ifstream(path).rdbuf();
            // 0003 is USB. The DualSense, then the DualSense Edge.
            if (text.str().find("HID_ID=0003:0000054C:00000CE6") == std::string::npos &&
                text.str().find("HID_ID=0003:0000054C:00000DF2") == std::string::npos)
                continue;
            const size_t from = path.find("hidraw/") + 7;
            file = open(("/dev/" + path.substr(from, path.find('/', from) - from)).c_str(), O_RDWR | O_CLOEXEC);
        }
    globfree(&found);
    return file < 0 ? nullptr : new LinuxPad(file);
}

}  // namespace haptics
