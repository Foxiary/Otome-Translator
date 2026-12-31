// The screen loop: layers, clock, buttons and touch. On PC a test script can press the buttons.
#pragma once
#include "movie.h"
#include "story.h"

inline double NOW = 0, DT = 16.7;   // milliseconds
struct Drawn { std::function<void()> f; bool page; };
inline vector<Drawn> layers;

struct Layer {   // drawn for as long as it lives, on top of the earlier ones; a page hides all but the first of them
    explicit Layer(std::function<void()> f, bool page = false) { layers.push_back({std::move(f), page}); }
    ~Layer() {
        layers.pop_back();
        in.down = in.rep = 0, in.tap = in.press = false;   // the button that closed a screen does nothing below it
    }
    Layer(const Layer &) = delete;
};

inline string toast_text;
inline double toast_end = -1;
inline void toast(const string &s) { toast_text = s, toast_end = NOW + 2200; }

struct Test {   // commands from a file, one per line; see poll()
    vector<string> lines;
    size_t at = 0;
    int wait = 0;
    unsigned hold = 0;
    int hold_for = 0;
    string shot;
    bool on = false, real = false;
};
inline Test test;

#ifdef __SWITCH__
inline PadState pad;
#endif

inline unsigned key_named(const string &s) {
    static const std::map<string, unsigned> k = {
        {"A", K_A}, {"B", K_B}, {"X", K_X}, {"Y", K_Y}, {"L", K_L}, {"R", K_R}, {"ZL", K_ZL}, {"ZR", K_ZR}, {"PLUS", K_PLUS},
        {"MINUS", K_MINUS}, {"UP", K_UP}, {"DOWN", K_DOWN}, {"LEFT", K_LEFT}, {"RIGHT", K_RIGHT}};
    auto i = k.find(s);
    return i == k.end() ? 0 : i->second;
}

inline void poll() {
    static float startx, starty, lasty;
    static double rep_at = 0;
    static unsigned rep_dir = 0;
    unsigned raw = 0;
    bool touch = false;
    float x = in.px, y = in.py;
    in.scroll = 0;
    SDL_Event e;
    while (SDL_PollEvent(&e)) {
        if (e.type == SDL_QUIT) throw Go{Go::QUIT, ""};
#ifndef __SWITCH__
        if (e.type == SDL_MOUSEWHEEL) in.scroll += e.wheel.y * 60;
#endif
    }
#ifdef CAN_TEST
    if (test.on) {
        // wait N | key A | hold ZR N | tap X Y | touch X Y (one frame, for a drag) | shot FILE | goto LABEL [DISTANCE] | say TEXT | real 0/1 (clock) | quit
        if (test.hold_for > 0) raw |= test.hold, test.hold_for--;
        else if (test.wait > 0) test.wait--;
        else if (test.at >= test.lines.size()) throw Go{Go::QUIT, ""};
        else {
            vector<string> f = split(test.lines[test.at++], ' ');
            f.resize(3);
            if (f[0] == "wait") test.wait = atoi(f[1].c_str());
            else if (f[0] == "key") raw = key_named(f[1]), test.wait = 1;
            else if (f[0] == "hold") test.hold = raw = key_named(f[1]), test.hold_for = atoi(f[2].c_str());
            else if (f[0] == "tap") touch = true, x = atof(f[1].c_str()), y = atof(f[2].c_str()), test.wait = 1;
            else if (f[0] == "touch") touch = true, x = atof(f[1].c_str()), y = atof(f[2].c_str());
            else if (f[0] == "shot") test.shot = f[1];
            else if (f[0] == "goto") throw Go{f[2].empty() ? Go::START : Go::LOAD, f[2].empty() ? f[1] : "=pc\t" + f[1] + "\t" + f[2] + "\n"};
            else if (f[0] == "say") printf("%s %s\n", f[1].c_str(), f[2].c_str());
            else if (f[0] == "real") test.real = atoi(f[1].c_str());
            else if (f[0] == "quit") throw Go{Go::QUIT, ""};
        }
    } else
#endif
    {
#ifdef __SWITCH__
    padUpdate(&pad);
    u64 k = padGetButtons(&pad);
    static const std::pair<u64, unsigned> map[] = {
        {HidNpadButton_A, K_A}, {HidNpadButton_B, K_B}, {HidNpadButton_X, K_X}, {HidNpadButton_Y, K_Y},
        {HidNpadButton_L, K_L}, {HidNpadButton_R, K_R}, {HidNpadButton_ZL, K_ZL}, {HidNpadButton_ZR, K_ZR},
        {HidNpadButton_Plus, K_PLUS}, {HidNpadButton_Minus, K_MINUS},
        {HidNpadButton_Up | HidNpadButton_StickLUp, K_UP}, {HidNpadButton_Down | HidNpadButton_StickLDown, K_DOWN},
        {HidNpadButton_Left | HidNpadButton_StickLLeft, K_LEFT}, {HidNpadButton_Right | HidNpadButton_StickLRight, K_RIGHT}};
    for (auto &m : map)
        if (k & m.first) raw |= m.second;
    HidAnalogStickState st = padGetStickPos(&pad, 1);
    if (abs(st.y) > 6000) in.scroll = st.y / 32767.f * DT;
    HidTouchScreenState t = {};
    if (hidGetTouchScreenStates(&t, 1) && t.count > 0) {
        touch = true;
        x = t.touches[0].x * (W / 1280.f), y = t.touches[0].y * (H / 720.f);
    }
#else
        const Uint8 *k = SDL_GetKeyboardState(nullptr);
        static const std::pair<int, unsigned> map[] = {
            {SDL_SCANCODE_RETURN, K_A}, {SDL_SCANCODE_SPACE, K_A}, {SDL_SCANCODE_ESCAPE, K_B}, {SDL_SCANCODE_M, K_X},
            {SDL_SCANCODE_A, K_Y}, {SDL_SCANCODE_PAGEUP, K_L}, {SDL_SCANCODE_S, K_R}, {SDL_SCANCODE_LCTRL, K_ZR},
            {SDL_SCANCODE_F5, K_MINUS}, {SDL_SCANCODE_UP, K_UP}, {SDL_SCANCODE_DOWN, K_DOWN},
            {SDL_SCANCODE_LEFT, K_LEFT}, {SDL_SCANCODE_RIGHT, K_RIGHT}};
        for (auto &m : map)
            if (k[m.first]) raw |= m.second;
        int mx, my, ww, wh;
        Uint32 b = SDL_GetMouseState(&mx, &my);
        SDL_GetWindowSize(WIN, &ww, &wh);
        x = mx * (float)W / ww, y = my * (float)H / wh;
        touch = b & SDL_BUTTON_LMASK;
        if (b & SDL_BUTTON_RMASK) raw |= K_B;
#endif
    }
    in.down = raw & ~in.held;
    in.held = raw;
    in.rep = in.down;
    unsigned dir = raw & K_DIR;
    if (dir != rep_dir) rep_dir = dir, rep_at = NOW + 350;
    else if (dir && NOW >= rep_at) in.rep |= dir, rep_at = NOW + 90;

    in.press = touch && !in.touching;
    if (in.press) startx = x, starty = lasty = y, in.moved = false;
    if (touch && (fabsf(x - startx) > 12 || fabsf(y - starty) > 12)) in.moved = true;
    in.dragy = touch ? y - lasty : 0;
    if (touch) lasty = y;
    in.tap = !touch && in.touching && !in.moved;
    in.touching = touch;
    in.px = x, in.py = y;
}

inline void draw_layers() {
    size_t from = 1;
    for (size_t i = 1; i < layers.size(); i++)
        if (layers[i].page) from = i;
    for (size_t i = 0; i < layers.size(); i++)
        if (i == 0 || i >= from) layers[i].f();
    if (NOW < toast_end) {
        float a = clampf((toast_end - NOW) / 300, 0, 1);
        Laid l = lay(toast_text, 18);
        rect(W - l.w - 44, 16, l.w + 44, 36, {10, 10, 16, (Uint8)(200 * a)});
        rect(W - l.w - 44, 16, 3, 36, {190, 30, 50, (Uint8)(255 * a)});
        put(l, W - l.w - 22, 24, WHITE, 1.2f, a);
    }
}

inline void frame() {
    SDL_SetRenderDrawColor(R, 0, 0, 0, 255);
    SDL_RenderClear(R);
    draw_layers();
#ifdef CAN_TEST
    if (!test.shot.empty()) {
        int w, h;
        SDL_GetRendererOutputSize(R, &w, &h);
        SDL_Surface *s = picture_of(w, h, draw_layers);
        vector<uint32_t> a((size_t)w * h);   // the left quarter of the screen itself must look the same
        SDL_RenderReadPixels(R, nullptr, SDL_PIXELFORMAT_ARGB8888, a.data(), w * 4);
        double c[2][3] = {};
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w / 4; x++)
                for (int k = 0; k < 3; k++) {
                    c[0][k] += (a[(size_t)y * w + x] >> (16 - 8 * k)) & 255;
                    c[1][k] += (((uint32_t *)((char *)s->pixels + y * s->pitch))[x] >> (16 - 8 * k)) & 255;
                }
        for (auto &v : c)
            for (double &x : v) x /= w / 4 * h;
        printf("red green blue: screen %.0f %.0f %.0f, picture %.0f %.0f %.0f\n", c[0][0], c[0][1], c[0][2], c[1][0], c[1][1], c[1][2]);
        IMG_SavePNG(s, test.shot.c_str());
        SDL_FreeSurface(s);
        test.shot.clear();
    }
#endif
    SDL_RenderPresent(R);
    FRAME++;
    static Uint32 last = SDL_GetTicks();
#ifndef __SWITCH__
    if (test.on && test.real) SDL_Delay(15);
#endif
    Uint32 t = SDL_GetTicks();
    DT = test.on && !test.real ? 1000 / 60. : std::min<Uint32>(t - last, 100);
#ifdef CAN_TEST
    if (test.on && t - last > 45) printf("slow frame: %u ms at %.0f\n", t - last, NOW);
#endif
    last = t;
    NOW += DT;
    sound.update();
    poll();
}

struct Box { float x, y, w, h; bool on = true, keys = true; };   // keys: the arrow keys come here, not only a finger

struct Nav {   // moves between the buttons of a screen
    vector<Box> b;
    int cur = 0;

    int under(float x, float y) const {
        for (int i = (int)b.size() - 1; i >= 0; i--)
            if (b[i].on && x >= b[i].x && x < b[i].x + b[i].w && y >= b[i].y && y < b[i].y + b[i].h) return i;
        return -1;
    }
    bool ok(int i) const { return i >= 0 && i < (int)b.size() && b[i].on; }

    void move(unsigned d) {
        if (!ok(cur)) {
            for (cur = 0; cur < (int)b.size() && !b[cur].on;) cur++;
            return;
        }
        float cx = b[cur].x + b[cur].w / 2, cy = b[cur].y + b[cur].h / 2, best = 1e9;
        int to = -1;
        for (int i = 0; i < (int)b.size(); i++) {
            if (i == cur || !b[i].on || !b[i].keys) continue;
            float dx = b[i].x + b[i].w / 2 - cx, dy = b[i].y + b[i].h / 2 - cy;
            float along = d & K_UP ? -dy : d & K_DOWN ? dy : d & K_LEFT ? -dx : dx;
            float side = d & (K_UP | K_DOWN) ? fabsf(dx) : fabsf(dy);
            if (along < 4) continue;
            if (d & (K_LEFT | K_RIGHT) && side > b[cur].h / 2 + b[i].h / 2) side *= 3;
            if (along + side * 2 < best) best = along + side * 2, to = i;
        }
        if (to >= 0) cur = to;
    }

    // The button that was pressed in this frame, or -1.
    int step() {
        static float mx, my;
        bool hover = in.px != mx || in.py != my;
        mx = in.px, my = in.py;
        if (in.press || (hover && !in.touching)) {
            int i = under(in.px, in.py);
            if (i >= 0) cur = i;
        }
        if (in.tap) {
            int i = under(in.px, in.py);
            if (i >= 0) return cur = i;
        }
        if (in.rep & K_DIR) move(in.rep & K_DIR);
        return in.down & K_A && ok(cur) ? cur : -1;
    }
    int look(int i) const { return i != cur ? 0 : in.touching && under(in.px, in.py) == i ? 2 : 1; }   // 0 off, 1 over, 2 on
};

inline const char *STATE3[3] = {"off", "over", "on"};

struct Clip {   // drawing stays inside a box
    Clip(float x, float y, float w, float h) {
        SDL_Rect r = {(int)(x * S), (int)(y * S), (int)(w * S), (int)(h * S)};
        SDL_RenderSetClipRect(R, &r);
    }
    ~Clip() { SDL_RenderSetClipRect(R, nullptr); }
};
