// Monochrome Wizard for Switch: shared bits - paths, clock, input.
#pragma once
#include <SDL.h>
#include <SDL_image.h>
#include <SDL_mixer.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <deque>
#include <functional>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <unordered_map>
#include <unordered_set>
#include <vector>
#include <sys/stat.h>
#ifdef __SWITCH__
#include <switch.h>
#endif
#if !defined(__SWITCH__) || defined(SELFTEST)
#define CAN_TEST   // a script file may press the buttons and take pictures
#endif

using std::string;
using std::vector;
typedef unsigned char u8c;

// The game's own coordinates; everything is drawn in them and scaled by S.
static const int W = 1024, H = 576;

inline string ROM = "romfs:/", SAVE = "sdmc:/switch/monochrome-wizard/";

inline float clampf(float v, float a, float b) { return v < a ? a : v > b ? b : v; }

inline vector<string> split(const string &s, char c) {
    vector<string> r;
    size_t a = 0;
    for (;;) {
        size_t b = s.find(c, a);
        r.push_back(s.substr(a, b == string::npos ? b : b - a));
        if (b == string::npos) return r;
        a = b + 1;
    }
}

inline string read_file(const string &p) {
    string s;
    if (FILE *f = fopen(p.c_str(), "rb")) {
        fseek(f, 0, SEEK_END);
        long n = ftell(f);
        fseek(f, 0, SEEK_SET);
        s.resize(n > 0 ? n : 0);
        if (n > 0) s.resize(fread(&s[0], 1, n, f));
        fclose(f);
    }
    return s;
}

// Written beside the old file and then put in its place, so a power cut never leaves half a file.
inline bool write_file(const string &p, const string &s) {
    string t = p + ".new";
    FILE *f = fopen(t.c_str(), "wb");
    if (!f) return false;
    bool ok = fwrite(s.data(), 1, s.size(), f) == s.size();
    ok = fclose(f) == 0 && ok;
    if (!ok) return false;
    remove(p.c_str());
    return rename(t.c_str(), p.c_str()) == 0;
}

inline bool exists(const string &p) {
    struct stat st;
    return stat(p.c_str(), &st) == 0;
}

inline string fmt(const char *f, ...) {
    char b[1024];
    va_list a;
    va_start(a, f);
    vsnprintf(b, sizeof b, f, a);
    va_end(a);
    return b;
}

inline uint32_t fnv(const string &s, uint32_t h = 2166136261u) {
    for (u8c c : s) h = (h ^ c) * 16777619u;
    return h;
}

// A worker thread; on Switch it goes to its own core so that the picture on screen never waits for it.
inline void start_thread(std::function<void()> f) {
#ifdef __SWITCH__
    static Thread t[4];
    static int n = 0;
    auto *arg = new std::function<void()>(std::move(f));
    auto run = [](void *a) { (*(std::function<void()> *)a)(); };
    if (n < 4 && R_SUCCEEDED(threadCreate(&t[n], run, arg, nullptr, 0x80000, 0x2D, 1)))
        threadStart(&t[n++]);
#else
    std::thread(std::move(f)).detach();
#endif
}

// A worker that is waited for when its work is over; on Switch on the third core.
struct Job {
#ifdef __SWITCH__
    Thread t;
#else
    std::thread t;
#endif
    std::function<void()> f;
    bool on = false;

    bool start(std::function<void()> work) {
        f = std::move(work);
#ifdef __SWITCH__
        on = R_SUCCEEDED(threadCreate(&t, [](void *a) { ((Job *)a)->f(); }, this, nullptr, 0x80000, 0x2C, 2));
        if (on) threadStart(&t);
#else
        t = std::thread(f);
        on = true;
#endif
        return on;
    }
    void join() {
        if (!on) return;
        on = false;
#ifdef __SWITCH__
        threadWaitForExit(&t);
        threadClose(&t);
#else
        t.join();
#endif
    }
};

// ---------------------------------------------------------------- input
enum {
    K_A = 1, K_B = 2, K_X = 4, K_Y = 8, K_L = 16, K_R = 32, K_ZL = 64, K_ZR = 128, K_PLUS = 256, K_MINUS = 512,
    K_UP = 1024, K_DOWN = 2048, K_LEFT = 4096, K_RIGHT = 8192
};
static const unsigned K_DIR = K_UP | K_DOWN | K_LEFT | K_RIGHT;

struct Input {
    unsigned down = 0, held = 0, rep = 0;   // pressed in this frame / kept down / down or auto-repeat (directions)
    float px = -1, py = -1;                 // finger or mouse
    bool press = false, touching = false, tap = false, moved = false;
    float dragy = 0, scroll = 0;            // finger movement in this frame / wheel and right stick, in game pixels
};
inline Input in;

struct Go {   // thrown to leave whatever screen is open
    enum Kind { TITLE, START, LOAD, SCENE, QUIT } k;
    string arg;
};
