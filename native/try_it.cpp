// A short demonstration to check the library without a game: run it next to haptic_vision.dll.
#include <windows.h>

#include <cstdio>

template <class F>
static F Get(HMODULE dll, const char* name) {
    return reinterpret_cast<F>(reinterpret_cast<void*>(GetProcAddress(dll, name)));
}

int main() {
    HMODULE dll = LoadLibraryW(L"haptic_vision.dll");
    if (!dll) return std::printf("haptic_vision.dll did not load (error %lu)\n", GetLastError()), 1;
    auto start = Get<void(__cdecl*)()>(dll, "hv_start");
    auto stop = Get<void(__cdecl*)()>(dll, "hv_stop");
    auto ready = Get<int(__cdecl*)()>(dll, "hv_ready");
    auto status = Get<int(__cdecl*)(char*, int)>(dll, "hv_status");
    auto tap = Get<void(__cdecl*)(float, float, float, float)>(dll, "hv_tap");
    auto grains = Get<void(__cdecl*)(float, float, float, float, float, float)>(dll, "hv_grains");
    auto play = Get<void(__cdecl*)(const float*, int)>(dll, "hv_play");
    if (!start || !stop || !ready || !status || !tap || !grains || !play) return std::puts("a function is missing"), 1;

    char text[400];
    start();
    for (int i = 0; i < 50 && !ready(); ++i) Sleep(100);
    status(text, sizeof text);
    std::puts(text);
    if (!ready()) return std::puts("No controller to play on. Connect a DualSense by USB cable."), 1;
    std::puts("A thud in the left hand.");
    tap(80, 0.05f, 0.8f, 0);
    Sleep(800);
    std::puts("A tick in the right hand.");
    tap(300, 0.006f, 0.8f, 1);
    Sleep(800);
    std::puts("Pouring, in both hands.");
    grains(1.5f, 500, 110, 420, 0.6f, 0.5f);
    Sleep(2000);
    static float own[2 * 9600];
    for (int i = 0; i < 9600; ++i) own[2 * i] = (i / 120 % 2 ? 0.4f : -0.4f);  // a 200 Hz buzz, left only
    std::puts("A buzz in the left hand.");
    play(own, 9600);
    Sleep(700);
    stop();
    Sleep(300);
    std::puts("Done.");
}
