// Plays the story.
#pragma once
#include "menus.h"

struct Game {
    State st;
    double gt = 0;             // story clock: stands still while a menu is open
    // the picture that is coming in
    bool coming = false;
    string next_bg;
    float next_x = 0, next_y = 0;
    double next_t0 = 0;
    int next_ms = 0;
    SDL_Texture *mask = nullptr;
    vector<uint32_t> mask_pic;
    vector<u8c> mask_rule;
    bool masked = false;
    // camera and shaking
    bool cam_set = false;
    float cam_nx = 0, cam_ny = 0;
    struct Move { float dx, dy; int ms; };
    vector<Move> moves;
    float from_x = 0, from_y = 0, to_x = 0, to_y = 0;
    double cam_t0 = -1;
    int cam_ms = 0;
    struct Shake { char axis = 'x'; float amp = 0; int period = 1, count = 0; double t0 = -1e9; } shake, shake_next;
    // the message
    bool window = false, hidden = false, revealed = false, was_read = false;
    float window_a = 0, veil = 0;
    string who, words, voice, face;
    Laid laid;
    double words_t0 = 0, revealed_at = 0;
    int bar = -1;
    // reading modes
    bool skip = false, automatic = false, seek = false;
    // the choice on screen
    const Op *sel = nullptr;
    Nav sel_nav;
    double saved_at = 0;
    // automatic test runs: no drawing, no waiting
    bool walk = false;
    std::function<int(int, int)> choose;
    vector<u8c> visited;

    bool fast() const { return walk || seek || skip || (in.held & K_ZR && (sys.cfg.skip_unread || was_read)); }

    // ------------------------------------------------ drawing
    float shake_at(const Shake &s) const {
        double t = gt - s.t0;
        return t < 0 || t >= s.period * s.count ? 0 : s.amp * sinf(2 * (float)M_PI * t / s.period);
    }

    void draw_bg(const string &p, float x, float y, float a) {
        if (p.empty() || p[0] == '#') {
            Uint8 c = p == "#white" ? 255 : 0;
            rect(0, 0, W, H, {c, c, c, (Uint8)(a * 255)});
            return;
        }
        Tex *t = tex(p);
        pic(t, (W - t->w) / 2.f + x, (H - t->h) / 2.f + y, a);
    }

    void scene() {
        float sx = shake.axis == 'x' ? shake_at(shake) : 0, sy = shake.axis == 'y' ? shake_at(shake) : 0;
        float cx = st.camx, cy = st.camy;
        if (cam_t0 >= 0 && cam_ms > 0) {
            float k = clampf((gt - cam_t0) / cam_ms, 0, 1);
            cx = from_x + (to_x - from_x) * k, cy = from_y + (to_y - from_y) * k;
        }
        if (shake_at(shake) != 0) rect(0, 0, W, H, BLACK);
        draw_bg(st.bg, sx - cx, sy - cy, 1);
        vector<const Sprite *> v;
        for (auto &p : st.sp) v.push_back(&p);
        std::stable_sort(v.begin(), v.end(), [](const Sprite *a, const Sprite *b) { return a->z > b->z; });
        for (auto *p : v) {
            float k = p->ms > 0 ? clampf((gt - p->t0) / p->ms, 0, 1) : 1, dx = sx, dy = sy;
            Shake s;
            s.axis = p->axis, s.amp = p->amp, s.period = p->period, s.count = p->count, s.t0 = p->shake;
            (p->axis == 'x' ? dx : dy) += shake_at(s);
            auto draw = [&](const string &path, float x, float a) {
                Tex *t = tex(path);
                pic(t, 512 + x - t->w / 2.f + dx, H - t->h + dy, a);
            };
            if (!p->old.empty() && k < 1) draw(p->old, p->oldx, p->path.empty() ? 1 - k : 1);
            if (!p->path.empty()) draw(p->path, p->x, k);
        }
        if (coming) {
            float k = next_ms > 0 ? clampf((gt - next_t0) / next_ms, 0, 1) : 1;
            if (masked) draw_mask(k);
            else draw_bg(next_bg, -next_x, -next_y, k);
        }
    }

    void draw_mask(float k) {   // the new picture appears where the rule picture is dark first
        const int SOFT = 64;
        int t = (int)(k * (255 + SOFT)), last = -1;
        static uint32_t al[256];
        if (t != last)
            for (int i = 0; i < 256; i++) al[i] = (uint32_t)clampf((t - i) * 255 / SOFT, 0, 255) << 24;
        void *px;
        int pitch;
        if (SDL_LockTexture(mask, nullptr, &px, &pitch) == 0) {
            for (int y = 0; y < H; y++) {
                uint32_t *d = (uint32_t *)((u8c *)px + y * pitch);
                const uint32_t *s = &mask_pic[y * W];
                const u8c *r = &mask_rule[y * W];
                for (int x = 0; x < W; x++) d[x] = (s[x] & 0xFFFFFF) | al[r[x]];
            }
            SDL_UnlockTexture(mask);
        }
        SDL_FRect d = place(0, 0, W, H);
        SDL_RenderCopyF(R, mask, nullptr, &d);
    }

    // Puts a picture file into W x H pixels: centred, or stretched to fill them.
    static void spread(const string &path, bool fill, const std::function<void(int, uint32_t)> &set) {
        SDL_Surface *s = path.empty() || path[0] == '#' ? nullptr : loader.pic(path);
        int ox = s ? (s->w - W) / 2 : 0, oy = s ? (s->h - H) / 2 : 0;
        for (int y = 0; y < H; y++)
            for (int x = 0; x < W; x++) {
                int a = fill && s ? x * s->w / W : x + ox, b = fill && s ? y * s->h / H : y + oy;
                bool in_it = s && a >= 0 && b >= 0 && a < s->w && b < s->h;
                set(y * W + x, in_it ? ((uint32_t *)((u8c *)s->pixels + b * s->pitch))[a] : path == "#white" ? 0xFFFFFF : 0);
            }
        if (s) SDL_FreeSurface(s);
    }

    struct BarButton { const char *name; int frames; float x, y; };
    static const vector<BarButton> &bars() {
        static const vector<BarButton> b = {{"qsave_bt3n", 4, 236, 547}, {"qload_bt3n", 4, 325, 545}, {"save_bt3n", 4, 422, 547},
                                            {"load_bt3n", 4, 510, 545}, {"backlog_bt3", 3, 592, 545}, {"skip_bt4", 4, 693, 545},
                                            {"auto_bt4", 4, 783, 547}, {"config_bt3", 3, 870, 545}, {"erase_bt3", 3, 953, 545}};
        return b;
    }
    bool bar_ok(int i) const { return !(st.replay && i < 4) && !(i == 1 && !exists(slot_file("quick") + ".txt")); }

    void draw_window() {
        if (window_a <= 0) return;
        float a = window_a;
        const string T = "main/button/type2/";
        uipic(T + "tip_meswindow_back", 0, 340, a);
        uipic("main/tip_frame", 0, 544, a);
        for (int i = 0; i < (int)bars().size(); i++) {
            const BarButton &b = bars()[i];
            bool lit = (i == 5 && (skip || in.held & K_ZR)) || (i == 6 && automatic);
            strip(T + "btn_" + b.name, b.x, b.y, b.frames, !bar_live[i] ? 3 : lit ? 2 : bar == i ? 1 : 0, a);
        }
        if (!face.empty()) pic(tex(face), 0, 390, a);
        SDL_Color c = was_read && sys.cfg.read_colour ? SDL_Color{170, 238, 255, 255} : WHITE;
        if (!who.empty()) say(who, 205, 377, 26, WHITE, 0, 2, a);
        double per = letter_ms();
        put(laid, 201, 424, c, 2, a, [&](int i) { return revealed ? 1.f : clampf((gt - words_t0 - i * per) / (per * 3 + 1), 0, 1); });
        if (revealed && !fast()) uipic(fmt("main/texticon/icon_%02d", 1 + (int)(NOW / 150) % 20), 985, 500, a);
    }
    bool bar_live[9] = {true, true, true, true, true, true, true, true, true};

    double letter_ms() const {
        static const int cps[11] = {15, 15, 22, 30, 38, 48, 60, 76, 100, 150, 100000};
        return 1000. / cps[sys.cfg.text_speed];
    }

    void draw_choices() {
        int n = (int)sel->a.size() / 2;
        for (int i = 0; i < n; i++) {
            const Box &b = sel_nav.b[i];
            uipic(string("select/btn_select_") + (sel_nav.look(i) ? "on" : "off"), 0, b.y);
            string s = expand(sel->a[i * 2 + 1]);
            bool done = sys.has(choice_key(i));
            float size = 23;
            float w = lay(s, size).w;
            if (w > 760) size = std::max(17.f, size * 760 / w);
            Laid l = lay(s, size, 780, size * 1.3f);
            put(l, 512 - l.w / 2, b.y + 47 - l.h / 2 + size * 0.1f, done ? SDL_Color{136, 204, 238, 255} : WHITE, 2);
        }
    }
    string choice_key(int i) const { return fmt("sel:%u:%d", script.key[sel - &script.ops[0]], i); }

    void draw() {
        scene();
        if (layers.size() == 1) {
            draw_window();
            if (sel && !hidden) draw_choices();
        }
        if (veil > 0) rect(0, 0, W, H, {0, 0, 0, (Uint8)(veil * 255)});
    }

    SDL_Surface *thumbnail() {
        SDL_Surface *s = picture_of(288, 162, [this] { scene(); });
        SDL_Surface *c = SDL_ConvertSurfaceFormat(s, SDL_PIXELFORMAT_RGB24, 0);
        SDL_FreeSurface(s);
        return c;
    }

    // ------------------------------------------------ one frame
    void tick() {
        if (walk) { gt += 1e6; return; }
        gt += DT;
        float to = window && !hidden ? 1 : 0, d = DT / 130;
        window_a = to > window_a ? std::min(to, window_a + d) : std::max(to, window_a - d);
        veil = std::max(0.f, veil - (float)DT / 400);
        frame();
    }

    // ------------------------------------------------ buttons while the story waits
    // True when the player wants to go on.
    bool keys(bool choosing = false) {
        if (walk) return true;
        if (hidden) {
            if (in.down || in.tap) hidden = false;
            return false;
        }
        int hit = -1;
        bool shown = window && window_a > 0.5f;
        if (shown) {
            Nav n;
            for (int i = 0; i < (int)bars().size(); i++) {
                const BarButton &b = bars()[i];
                float next = i + 1 < (int)bars().size() ? bars()[i + 1].x : W;
                n.b.push_back({b.x - 6, 534, next - b.x, 42, bar_live[i]});
            }
            if (in.tap || in.press) hit = n.under(in.px, in.py);
            if (in.press && hit >= 0) hit = -1;
            int d = in.rep & K_LEFT ? -1 : in.rep & K_RIGHT ? 1 : 0;
            if (d) {
                int count = (int)bars().size();
                bar = bar < 0 ? (d > 0 ? 0 : count - 1) : (bar + d + count) % count;
                for (int i = 0; i < count && !bar_live[bar]; i++) bar = (bar + d + count) % count;
            }
            if (bar >= 0 && in.down & K_A) hit = bar;
            if (bar >= 0 && in.down & (K_B | K_UP | K_DOWN)) { bar = -1; return false; }
        } else bar = -1;
        if (hit >= 0) {
            if (hit == 0) quick_save();
            if (hit == 1) quick_load();
            if (hit == 2) save_menu();
            if (hit == 3) load_menu();
            if (hit == 4) history_screen(st.log);
            if (hit == 5) toggle_skip();
            if (hit == 6) toggle_auto();
            if (hit == 7) settings_screen();
            if (hit == 8) hidden = true;
            if (hit != 5 && hit != 6) bar = -1;
            in.down = 0, in.tap = false;
            return false;
        }
        if (in.down & (K_X | K_PLUS)) { menu(); return false; }
        if (in.down & K_L || (!choosing && in.down & K_UP)) { history_screen(st.log); return false; }
        if (in.down & K_B) { hidden = true; return false; }
        if (in.down & K_MINUS) { if (!st.replay) quick_save(); return false; }
        if (!choosing && in.down & K_Y) { toggle_auto(); return false; }
        if (!choosing && in.down & K_R) { toggle_skip(); return false; }
        if (!choosing && (in.down & K_A || in.tap)) {
            if (skip) { skip = false; return false; }
            return true;
        }
        return false;
    }
    void toggle_skip() {
        skip = !skip, automatic = false;
        if (skip && !was_read && !sys.cfg.skip_unread) {
            skip = false;
            toast("Đoạn này chưa đọc nên không skip được (đổi trong Cài đặt)");
        }
    }
    void toggle_auto() { automatic = !automatic, skip = false; }

    // ------------------------------------------------ saving
    void save_as(const string &id) {
        SDL_Surface *t = thumbnail();
        string w = words;
        for (size_t p; (p = w.find("\\n")) != string::npos;) w.replace(p, 2, " ");
        if (sel) w = "(Lựa chọn) " + expand(sel->s(1)) + " / " + expand(sel->s(3));
        write_slot(id, st, sel ? "" : who, w, t);
        SDL_FreeSurface(t);
        if (sys.dirty) sys.save();
        saved_at = NOW;
    }
    void quick_save() {
        save_as("quick");
        toast("Đã lưu nhanh");
        refresh_bar();
    }
    void quick_load() {
        if (exists(slot_file("quick") + ".txt") && ask("qload")) throw Go{Go::LOAD, "quick"};
    }
    void save_menu() {
        slots_screen([&](const string &id) { save_as(id); toast("Đã lưu"); }, false);
    }
    void load_menu() {
        string id = slots_screen(nullptr, true);
        if (!id.empty()) throw Go{Go::LOAD, id};
    }
    void refresh_bar() {
        for (int i = 0; i < 9; i++) bar_live[i] = bar_ok(i);
    }
    void autosave() {
        if (walk || st.replay) return;
        save_as("auto");
    }

    void menu() {
        struct B { const char *name, *off; float x, y; };
        static const B b[8] = {{"save_bt3", "save_na", 53, 199}, {"load_bt3", "load_na", 285, 199},
                               {"backlog_bt3", nullptr, 517, 199}, {"config_bt3", nullptr, 749, 199},
                               {"tips_bt3", nullptr, 53, 277}, {"nextsel_bt3", "nextsel_na", 285, 277},
                               {"prevsel_bt3", "prevsel_na", 517, 277}, {"title_bt3", nullptr, 749, 277}};
        Nav n;
        for (int i = 0; i < 8; i++) n.b.push_back({b[i].x, b[i].y, 220, 62});
        n.b[0].on = n.b[1].on = !st.replay;
        n.b[5].on = !sel, n.b[6].on = previous_choice() >= 0;
        if (st.replay) n.cur = 2;
        Layer l([&] {
            rect(0, 0, W, H, {0, 0, 0, 90});
            uipic("menu/back", 0, 0);
            for (int i = 0; i < 8; i++) {
                if (n.b[i].on) strip(string("menu/btn_") + b[i].name, b[i].x, b[i].y, 3, n.look(i));
                else uipic(string("menu/btn_") + b[i].off, b[i].x, b[i].y);
            }
            rect(0, 470, W, 74, {0, 0, 0, 150});
            say("A: Đọc tiếp    B: Ẩn khung thoại    X hoặc +: Menu    Y: Auto    L: Lịch sử", 512, 480, 16, {220, 220, 226, 255}, 1);
            say("R: Skip    Giữ ZR: Tua nhanh    Nút trừ: Lưu nhanh    Trái / Phải: Chọn nút dưới khung thoại", 512, 508, 16, {220, 220, 226, 255}, 1);
        }, true);
        for (;;) {
            frame();
            int k = n.step();
            if (in.down & (K_B | K_X | K_PLUS)) return;
            if (k == 0) save_menu();
            if (k == 1) load_menu();
            if (k == 2) history_screen(st.log);
            if (k == 3) settings_screen();
            if (k == 4) glossary_screen();
            if (k == 5 && ask("nextsel")) { seek = true; return; }
            if (k == 6 && ask("prevsel")) {
                string s = st.choices[previous_choice()];
                st.choices.resize(previous_choice());
                throw Go{Go::LOAD, "=" + s};
            }
            if (k == 7 && ask("title")) throw Go{Go::TITLE, st.replay ? "scenes" : ""};
        }
    }
    int previous_choice() const { return (int)st.choices.size() - (sel ? 2 : 1); }

    // ------------------------------------------------ the story's commands
    string expand(string s) const {
        for (int i = 0; i < 3; i++) {
            string k = "{10" + std::to_string(i + 1) + "}";
            for (size_t p; (p = s.find(k)) != string::npos;) s.replace(p, k.size(), st.S[i]);
        }
        return s;
    }

    void ahead() {   // tells the loader what comes next
        if (walk || seek) return;
        int voices = 0, sounds = 0, pics = 0;
        auto want = [&](const string &p) { if (!p.empty() && p[0] != '#' && !texs.count(p)) loader.want(p), pics++; };
        for (int i = st.pc + 1, n = 0; n < 60 && pics < 9 && i < (int)script.ops.size(); i++, n++) {
            const Op &o = script.ops[i];
            if (o.code == OP_BG || o.code == OP_EV) want(o.s(0)), want(o.s(2));
            if (o.code == OP_ST) want(o.s(1));
            if (o.code == OP_FACE) want(o.s(0));
            if (o.code == OP_V && voices++ < 3) loader.want(o.s(0));
            if ((o.code == OP_SE || o.code == OP_ESE) && sounds++ < 2) loader.want(o.s(0));
            if (o.code == OP_GO) i = script.find(o.s(0)) - 1;
            if (o.code == OP_SEL || o.code == OP_TITLE || i < 0) break;
        }
    }

    void picture(const string &p, int ms, const string &rule) {
        window = false, face.clear();
        float cx = cam_set ? cam_nx : 0, cy = cam_set ? cam_ny : 0;
        cam_set = false;
        if (!fast()) {
            next_bg = p, next_x = cx, next_y = cy, next_ms = ms, next_t0 = gt;
            masked = !rule.empty();
            if (masked) {
                if (!mask) {
                    mask = SDL_CreateTexture(R, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, W, H);
                    SDL_SetTextureBlendMode(mask, SDL_BLENDMODE_BLEND);
                }
                mask_pic.resize(W * H), mask_rule.resize(W * H);
                spread(p, false, [&](int i, uint32_t c) { mask_pic[i] = c; });
                spread(rule, true, [&](int i, uint32_t c) { mask_rule[i] = c >> 8; });
                next_t0 = gt;
            } else if (!p.empty() && p[0] != '#') tex(p);   // loading must not eat the fade
            coming = true;
            while (gt < next_t0 + ms) {
                tick();
                if (in.down & K_A || in.tap || fast()) break;
            }
            coming = false;
        }
        st.bg = p, st.camx = cx, st.camy = cy, st.sp.clear();
        cam_t0 = -1, moves.clear(), shake.count = 0;
        if (!walk && !st.replay && !seek && NOW - saved_at > 90000) save_soon = true;
    }
    bool save_soon = false;

    void standing(const Op &o) {
        const string &id = o.s(0), &p = o.s(1);
        int ms = fast() ? 0 : o.n(2, 250);
        auto s = std::find_if(st.sp.begin(), st.sp.end(), [&](const Sprite &x) { return x.who == id; });
        if (s == st.sp.end()) {
            if (p.empty()) return;
            Sprite n;
            n.who = id;
            st.sp.push_back(n);
            s = st.sp.end() - 1;
        }
        float x = o.n(3, (int)s->x);
        s->z = o.n(4, s->z);
        if (s->path == p && s->x == x) return;
        s->old = s->path, s->oldx = s->x;
        s->path = p, s->x = x, s->t0 = gt, s->ms = ms;
        if (p.empty() && !ms) st.sp.erase(s);
    }

    void start_moves() {
        if (!moves.empty()) {
            finish_camera();
            from_x = st.camx, from_y = st.camy, to_x = from_x, to_y = from_y, cam_ms = 0;
            for (auto &m : moves) to_x += m.dx, to_y += m.dy, cam_ms += m.ms;
            cam_t0 = gt;
            moves.clear();
        }
        if (shake_next.count) shake = shake_next, shake.t0 = gt, shake_next.count = 0;
    }
    void finish_camera() {
        if (cam_t0 < 0) return;
        st.camx = to_x, st.camy = to_y, cam_t0 = -1;
    }

    void wait_moves() {
        bool lng = cam_t0 >= 0 && cam_ms > 5000;   // the credits: only B or + leaves them
        while (!fast() && ((cam_t0 >= 0 && gt < cam_t0 + cam_ms) || gt < shake.t0 + shake.period * shake.count)) {
            tick();
            if (in.down & (lng ? K_B | K_PLUS : K_A | K_B) || (!lng && in.tap)) break;
        }
        finish_camera();
        shake.count = 0;
    }

    void pause(int ms) {
        for (double end = gt + ms; gt < end && !fast();) {
            tick();
            if (ms > 50 && (in.down & K_A || in.tap)) break;
        }
    }

    void wait_click() {
        for (double t0 = gt; !fast();) {
            tick();
            if (keys()) break;
            if (automatic && gt > t0 + 2500) break;
        }
    }

    void set_words(const string &name, const string &s) {
        who = expand(name), words = expand(s);
        if (walk || seek) return;
        for (auto &k : vector<std::array<float, 3>>{{24, 33, 3}, {21.5f, 28.5f, 4}, {18.5f, 24, 5}}) {
            laid = lay(words, k[0], 759, k[1]);   // the patch for Windows ends its rows there too (linewrap.py, prop_px)
            if (laid.lines <= k[2]) break;
        }
    }

    void talk(const Op &o) {
        uint32_t key = script.key[st.pc];
        was_read = sys.read.count(key) > 0;
        if (seek && !was_read && !sys.cfg.skip_unread) end_seek();
        if (skip && !was_read && !sys.cfg.skip_unread) skip = false;
        set_words(o.s(0), o.s(1));
        if (voice.empty() && sys.cfg.cut_voice && !seek && !walk) sound.stop(Sound::VOICE, 80);
        if (!seek && !walk) {
            window = true, revealed = false, words_t0 = gt;
            refresh_bar();
            ahead();
            if (save_soon) save_soon = false, tick(), autosave();
            double full = (laid.g.size() + 3) * letter_ms();
            for (;;) {
                if (fast() && gt - words_t0 > 45) break;
                tick();
                if (fast()) revealed = true;
                if (!revealed && gt - words_t0 >= full) revealed = true, revealed_at = gt;
                if (keys()) {
                    if (revealed) break;
                    revealed = true, revealed_at = gt;
                }
                if (seek) break;
                int slow = 11 - sys.cfg.auto_speed;
                if (automatic && revealed && !(sys.cfg.auto_voice && sound.playing(Sound::VOICE)) &&
                    gt > revealed_at + 170 * slow + laid.g.size() * slow * 4)
                    break;
            }
        }
        if (!was_read && !walk) sys.read.insert(key), sys.dirty = true;
        st.log.push_back({who, words, voice});
        if (st.log.size() > 150) st.log.pop_front();
        voice.clear(), face.clear();
    }

    int choice(const Op &o) {   // the place where the story goes on
        if (seek) end_seek();
        skip = false, window = false, hidden = false, bar = -1;
        sel = &o;
        string me = st.pack(false);
        if (st.choices.empty() || st.choices.back() != me) st.choices.push_back(me);
        int n = (int)o.a.size() / 2, k = 0;
        if (walk) k = choose(st.pc, n);
        else {
            sel_nav = Nav();
            for (int i = 0; i < n; i++) sel_nav.b.push_back({0, 226 + (i - (n - 1) / 2.f) * 100, W, 94});
            tick();
            autosave();
            for (;;) {
                tick();
                if (hidden) { keys(true); continue; }
                k = sel_nav.step();
                if (k >= 0) break;
                keys(true);
            }
            sys.mark(choice_key(k));
        }
        sel = nullptr;
        in.down = 0, in.tap = false;
        return script.find(o.s(k * 2));
    }

    void end_seek() {
        if (!seek) return;
        seek = false;
        veil = 1;
        sound.bgm(st.bgm, 500);
        if (st.ese.empty()) sound.stop(Sound::ESE, 200);
        else sound.play(Sound::ESE, st.ese, 300, st.ese_vol / 256.f, 0);
        sound.stop(Sound::SE, 100);
    }

    void movie() {
        if (walk || seek) return;
        sound.silence(200);
        Movie m;
        m.exact = test.on && !test.real;
        if (!m.open("op.mpg")) return;
        Layer l([&] { m.draw(); });
        bool first = true;   // the time of the first frame holds the opening of the file
        for (double t = 0; m.advance(t / 1000); first = false) {
            frame();
            if (!first) t += DT;
            if (in.down & (K_A | K_B | K_PLUS) || in.tap) break;
        }
    }

    // Runs one command; returns the number of the next one.
    int exec(const Op &o) {
        int next = st.pc + 1;
        bool quiet = walk || seek;
        switch (o.code) {
        case OP_T: talk(o); break;
        case OP_F: throw Go{Go::TITLE, ""};   // the end of a script file: nothing jumps here
        case OP_V:
            voice = o.s(0);
            if (!quiet && !fast()) sound.play(Sound::VOICE, voice);
            break;
        case OP_FACE: face = o.s(0); break;
        case OP_BG: picture(o.s(0), o.n(1), o.s(2)); break;
        case OP_EV:
            picture(o.s(0), o.n(1), o.s(2));
            if (!walk) sys.mark("cg:" + o.s(3));
            break;
        case OP_ST: standing(o); break;
        case OP_SHAKE:
            if (o.s(0) == "*") {
                shake_next.axis = o.s(1)[0], shake_next.amp = o.n(2), shake_next.period = std::max(1, o.n(3)), shake_next.count = o.n(4);
            } else
                for (auto &p : st.sp)
                    if (p.who == o.s(0) && !fast())
                        p.axis = o.s(1)[0], p.amp = o.n(2), p.period = std::max(1, o.n(3)), p.count = o.n(4), p.shake = gt;
            break;
        case OP_CAM: cam_set = true, cam_nx = o.n(0), cam_ny = o.n(1); break;
        case OP_CAMMOVE: moves.push_back({(float)o.n(0), (float)o.n(1), o.n(2)}); break;
        case OP_CAMGO: start_moves(); break;
        case OP_CAMWAIT: wait_moves(); break;
        case OP_SE:
            if (!quiet && (o.s(0).empty() || o.n(3, 1) == 0 || !fast())) sound.play(Sound::SE, o.s(0), o.n(1), o.n(2, 256) / 256.f, o.n(3, 1));
            break;
        case OP_ESE:
            st.ese = o.n(3) == 0 ? o.s(0) : "", st.ese_vol = o.n(2, 256);
            if (!quiet) sound.play(Sound::ESE, o.s(0), o.n(1), o.n(2, 256) / 256.f, o.n(3));
            break;
        case OP_BGM:
            st.bgm = o.s(0);
            if (!quiet) sound.bgm(o.s(0), o.n(1, 1000));
            break;
        case OP_W: pause(o.n(0)); break;
        case OP_C: wait_click(); break;
        case OP_SET:
        case OP_ADD: {
            int id = o.n(1), v = o.n(2);
            auto &m = o.s(0) == "G" ? sys.G : st.L;
            if (o.code == OP_ADD) v += m[id];
            if (o.s(0) == "G" && m[id] != v) sys.dirty = true;
            m[id] = v;
            if (o.s(0) == "L" && id == 777 && v) window = false;
            break;
        }
        case OP_GO: next = script.find(o.s(0)); break;
        case OP_IF: {
            bool yes;
            if (o.s(0) == "S") yes = (st.S[std::max(0, std::min(2, o.n(1) - 101))] == o.s(3)) == (o.s(2) == "==");
            else {
                auto &m = o.s(0) == "G" ? sys.G : st.L;
                int a = m.count(o.n(1)) ? m[o.n(1)] : 0, b = o.n(3);
                const string &c = o.s(2);
                yes = c == "==" ? a == b : c == "<" ? a < b : c == ">" ? a > b : c == "<=" ? a <= b : c == ">=" ? a >= b : a != b;
            }
            const string &to = o.s(yes ? 4 : 5);
            if (!to.empty()) next = script.find(to);
            break;
        }
        case OP_SEL: next = choice(o); break;
        case OP_SCENE:
            if (!walk) sys.mark("scene:" + o.s(0));
            break;
        case OP_SCENEEND: throw Go{Go::TITLE, "scenes"};
        case OP_ENDING:
            if (!walk) sys.mark("end:" + o.s(0)), sys.save();
            break;
        case OP_TIP:
            if (!walk && !sys.has("tip:" + o.s(0))) {
                sys.mark("tip:" + o.s(0));
                if (!seek) toast("Thuật ngữ mới: " + script.tips[o.n(0)].first);
            }
            break;
        case OP_INPUT:   // three in a row, for each part of her name; one screen asks for all of them
            if (walk || o.n(0) != 101) break;
            names_screen(st.S);
            for (int i = 0; i < 3; i++) sys.names[i] = st.S[i];
            sys.dirty = true;
            break;
        case OP_MOVIE: movie(); break;
        case OP_TITLE: throw Go{Go::TITLE, ""};
        case OP_SKIPOFF: skip = false, end_seek(); break;
        default: break;
        }
        if (next < 0) { printf("jump to nowhere at %d\n", st.pc); throw Go{Go::TITLE, ""}; }
        return next;
    }

    void play() {
        std::unique_ptr<Layer> base;
        if (!walk) base.reset(new Layer([this] { draw(); }));
        while (st.pc < (int)script.ops.size()) {
            if (!visited.empty()) visited[st.pc] = 1;
            st.pc = exec(script.ops[st.pc]);
        }
        throw Go{Go::TITLE, ""};
    }

    void clear() {
        coming = cam_set = window = hidden = revealed = skip = automatic = seek = save_soon = false;
        window_a = 0, sel = nullptr, voice.clear(), face.clear(), who.clear(), words.clear(), laid = Laid();
        moves.clear(), cam_t0 = -1, shake.count = shake_next.count = 0, bar = -1, veil = 1;
        saved_at = NOW;
    }

    void begin(const string &label, bool replay) {
        clear();
        st = State();
        st.replay = replay;
        for (int i = 0; i < 3; i++)
            if (!sys.names[i].empty() && (replay || label != "op_senntaku")) st.S[i] = sys.names[i];
        st.pc = script.find(label);
        if (st.pc < 0) throw Go{Go::TITLE, ""};
        if (!walk) sound.silence(300);
    }

    void resume(const string &id) {   // a slot, or "=" and the state itself
        clear();
        State s;
        vector<string> choices = st.choices;
        std::deque<LogLine> log = st.log;
        bool replay = st.replay;
        if (!s.unpack(id[0] == '=' ? id.substr(1) : read_file(slot_file(id) + ".txt"))) {
            toast("Không đọc được dữ liệu này");
            throw Go{Go::TITLE, ""};
        }
        if (id[0] == '=') s.choices = choices, s.log = log, s.replay = replay;
        st = s;
        while (st.pc > 0 && (script.ops[st.pc - 1].code == OP_V || script.ops[st.pc - 1].code == OP_FACE)) st.pc--;
        seek = true;
        end_seek();
    }
};
inline Game game;
