// Screens that open on top of the title or the story: questions, settings, save/load, history, glossary.
#pragma once
#include "screen.h"

// ---------------------------------------------------------------- questions
inline bool ask(const string &dialog, const string &words = "") {
    Nav n;
    n.b = {{315, 266, 173, 48}, {535, 266, 173, 48}};
    Layer l([&] {
        if (dialog.size()) uipic("confirm/dialog_" + dialog, 0, 0);
        else uipic("menu/back", 0, 0), say(words, 512, 199, 31, WHITE, 1);
        uipic(string("confirm/btn_yes_") + STATE3[n.look(0)], 315, 266);
        uipic(string("confirm/btn_no_") + STATE3[n.look(1)], 535, 266);
        if (n.ok(n.cur)) glow("confirm/btn_yes_off", n.b[n.cur].x, n.b[n.cur].y);
    });
    for (;;) {
        frame();
        int k = n.step();
        if (k >= 0) return k == 0;
        if (in.down & K_B) return false;
    }
}

// The picture of a menu page with its empty panel, under the heading of another page.
inline void page_back(const string &heading) {
    Tex *h = ui(heading), *p = ui("extra/cgmode/back");
    SDL_Rect top = {0, 0, W, 116}, rest = {0, 116, W, H - 116};
    pic(h, 0, 0, 1, &top);
    pic(p, 0, 116, 1, &rest);
}

// ---------------------------------------------------------------- settings
inline void settings_screen() {
    Settings &c = sys.cfg;
    struct Row { const char *label; int *v; int lo, hi; float x, y; };   // hi 1 = on/off
    const float L = 82, RX = 548, Y0 = 176, P = 41;
    const vector<Row> rows = {
        {"Tốc độ chữ", &c.text_speed, 1, 10, L, Y0},
        {"Tốc độ Auto", &c.auto_speed, 1, 10, L, Y0 + P},
        {"Skip cả đoạn chưa đọc", &c.skip_unread, 0, 1, L, Y0 + P * 2},
        {"Auto chờ giọng nói đọc xong", &c.auto_voice, 0, 1, L, Y0 + P * 3},
        {"Sang câu mới thì dừng giọng nói", &c.cut_voice, 0, 1, L, Y0 + P * 4},
        {"Đổi màu văn bản đã đọc", &c.read_colour, 0, 1, L, Y0 + P * 5},
        {"Âm lượng tổng", &c.master, 0, 10, RX, Y0},
        {"Âm lượng BGM", &c.music, 0, 10, RX, Y0 + P},
        {"Âm lượng hiệu ứng", &c.effect, 0, 10, RX, Y0 + P * 2},
        {"Âm thanh môi trường", &c.ambient, 0, 10, RX, Y0 + P * 3},
        {"Âm lượng giọng nói", &c.voice, 0, 10, RX, Y0 + P * 4},
    };
    const float CX = 226, GW = 178, KW = 41;   // control's place in a row, gauge and knob width
    Nav n;
    for (auto &r : rows) n.b.push_back({r.x - 8, r.y - 6, 420, P - 4});
    n.b.push_back({RX, Y0 + P * 5 + 12, 230, 36});   // defaults
    n.b.push_back({808, 53, 173, 48});               // back
    const int RESET = (int)rows.size(), BACK = RESET + 1;
    Layer l([&] {
        page_back("config/back_sound");
        say("Văn bản", L, 142, 21, GOLD);
        say("Âm thanh", RX, 142, 21, GOLD);
        for (int i = 0; i < (int)rows.size(); i++) {
            const Row &r = rows[i];
            if (n.cur == i) rect(r.x - 8, r.y - 6, 420, P - 4, {200, 40, 60, 60});
            say(r.label, r.x, r.y + 1, 17);
            if (r.hi == 1) {
                strip("config/sound/btn_on_bt3", r.x + 270, r.y - 1, 3, *r.v ? 2 : 0);
                strip("config/sound/btn_off_bt3", r.x + 335, r.y - 1, 3, *r.v ? 0 : 2);
            } else {
                rect(r.x + CX, r.y + 10, GW, 6, {8, 8, 10, 255});
                rect(r.x + CX + 1, r.y + 11, (GW - KW / 2) * (*r.v - r.lo) / (r.hi - r.lo), 4, {150, 30, 45, 255});
                say(std::to_string(*r.v), r.x + CX - 10, r.y + 1, 17, GOLD, 2);
                strip("config/sound/btn_slider_bt3", r.x + CX + (GW - KW) * (*r.v - r.lo) / (r.hi - r.lo), r.y + 5, 3,
                      n.cur == i ? 1 : 0);
            }
        }
        const Box &b = n.b[RESET];
        rect(b.x, b.y, b.w, b.h, n.cur == RESET ? SDL_Color{150, 25, 45, 200} : SDL_Color{40, 40, 50, 200});
        say("Khôi phục mặc định", b.x + b.w / 2, b.y + 7, 17, WHITE, 1);
        strip("config/btn_back_bt3", 808, 53, 3, n.look(BACK));
        if (n.cur == BACK) glow("config/btn_back_bt3", 808, 53, 3);
    }, true);
    for (;;) {
        frame();
        if (n.cur < RESET) {
            const Row &r = rows[n.cur];
            int v = *r.v;
            if (in.rep & K_LEFT) v--;
            if (in.rep & K_RIGHT) v++;
            if (r.hi == 1) {
                if (v != *r.v) v = v > *r.v ? 0 : 1;   // the switch reads "on, off" from left to right
            } else if (in.touching && n.under(in.px, in.py) == n.cur && in.px > r.x + CX - 10)
                v = r.lo + (int)roundf(clampf((in.px - r.x - CX - KW / 2) / (GW - KW), 0, 1) * (r.hi - r.lo));
            if (in.rep & (K_LEFT | K_RIGHT)) in.rep &= ~(K_LEFT | K_RIGHT);
            *r.v = std::max(r.lo, std::min(r.hi, v));
        }
        int k = n.step();
        if (k >= 0 && k < RESET && rows[k].hi == 1) *rows[k].v ^= 1;
        if (k == RESET && ask("cfginit")) c = Settings();
        sound.master = c.master / 10.f, sound.music = c.music / 10.f, sound.effect = c.effect / 10.f;
        sound.ambient = c.ambient / 10.f, sound.voice = c.voice / 10.f;
        sound.volumes();
        if (k == BACK || in.down & K_B) break;
    }
    sys.save();
}

// ---------------------------------------------------------------- save files
struct Slot { bool used = false; string time, who, text; };

inline string slot_file(const string &id) { return SAVE + "save_" + id; }

inline Slot read_slot(const string &id) {
    Slot s;
    if (FILE *f = fopen((slot_file(id) + ".txt").c_str(), "rb")) {
        char b[4096];
        for (int i = 0; i < 2 && fgets(b, sizeof b, f); i++) {
            vector<string> a = split(b, '\t');
            for (auto &x : a)
                while (x.size() && (x.back() == '\n' || x.back() == '\r')) x.pop_back();
            if (a[0] == "time" && a.size() > 1) s.used = true, s.time = a[1];
            if (a[0] == "text" && a.size() > 2) s.who = a[1], s.text = a[2];
        }
        fclose(f);
    }
    return s;
}

inline void write_slot(const string &id, const State &st, const string &who, const string &words, SDL_Surface *thumb) {
    time_t t = time(nullptr);
    char d[64];
    strftime(d, sizeof d, "%d/%m/%Y  %H:%M", localtime(&t));
    write_file(slot_file(id) + ".txt", string("time\t") + d + "\ntext\t" + who + "\t" + words + "\n" + st.pack(true));
    if (thumb) SDL_SaveBMP(thumb, (slot_file(id) + ".bmp").c_str());
    drop_tex(slot_file(id) + ".bmp");
}

// Returns the slot that was picked, or "" when the player went back. `save` calls the function for each slot written.
inline string slots_screen(const std::function<void(const string &)> &save, bool ask_first) {
    const int AUTO = 10;   // page of the automatic and the quick save (load screen only)
    int page = sys.page;
    vector<Slot> s(8);
    auto id = [&](int i) { return page == AUTO ? string(i == 0 ? "auto" : "quick") : fmt("%03d", page * 8 + i); };
    auto count = [&] { return page == AUTO ? 2 : 8; };
    Nav n;
    for (int i = 0; i < 8; i++) n.b.push_back({53.f + 460 * (i % 2), 131.f + 99 * (i / 2), 458, 97});
    for (int i = 0; i < 10; i++) n.b.push_back({411.f + 39 * i, 59, 34, 34, true, false});
    n.b.push_back({372, 59, 34, 34, !save, false});
    n.b.push_back({804, 54, 173, 48, true, false});
    const int TAB = 8, BACK = 19;
    int slot = 0;   // the cursor stays on the slots: L / R turn the pages and B goes back, the rest is for a finger
    auto refresh = [&] {
        for (int i = 0; i < 8; i++) {
            n.b[i].on = i < count();
            s[i] = i < count() ? read_slot(id(i)) : Slot();
        }
    };
    refresh();
    Layer l([&] {
        uipic(save ? "saveload/back_save" : "saveload/back_load", 0, 0);
        for (int i = 0; i < 10; i++)
            uipic(fmt("saveload/btn_page%02d_%s", i + 1, page == i ? "on" : "off"), 411.f + 39 * i, 59);
        if (!save) uipic(page == AUTO ? "saveload/btn_pagea_on" : "saveload/btn_pagea_off", 372, 59);   // convert.py draws it
        for (int i = 0; i < count(); i++) {
            const Box &b = n.b[i];
            for (int k = 0; k < 2 && n.cur == i; k++) uipic("saveload/btn_plate_back_over", b.x, b.y);   // twice: it is faint
            string head = page == AUTO ? (i ? "Lưu nhanh" : "Lưu tự động") : fmt("No.%02d", page * 8 + i + 1);
            say(head, b.x + 12, b.y + 9, 16, GOLD);
            if (!s[i].used) { say("Chưa có dữ liệu", b.x + 12, b.y + 40, 16, GREY); continue; }
            say(s[i].time, b.x + 292, b.y + 10, 14, {205, 205, 212, 255}, 2);
            Laid t = lay((s[i].who.empty() ? "" : s[i].who + ": ") + s[i].text, 15, 280, 20);
            put(t, b.x + 12, b.y + 33, WHITE, 1.3f, 1, [&](int k) { return t.g[k].y < 59 ? 1.f : 0.f; });
            Tex *p = tex(slot_file(id(i)) + ".bmp");
            pic(p, b.x + 305, b.y + 8, 1, nullptr, 144, 81);
        }
        uipic(string("saveload/btn_back_") + STATE3[n.look(BACK)], 804, 54);
        if (n.cur == BACK) glow("saveload/btn_back_off", 804, 54);
        say(save ? "A: Lưu     Y: Xóa     L / R: Đổi trang     B: Quay lại" : "A: Tải     Y: Xóa     L / R: Đổi trang     B: Quay lại",
            512, 541, 15, {200, 200, 208, 255}, 1);
    }, true);
    for (;;) {
        frame();
        int k = n.step(), to = page;
        if (n.cur < TAB) slot = n.cur;
        else if (n.cur != BACK || !in.touching) n.cur = slot;
        if (in.down & (K_L | K_ZL)) to = page ? page - 1 : save ? 9 : AUTO;
        if (in.down & (K_R | K_ZR)) to = page == (save ? 9 : AUTO) ? 0 : page + 1;
        if (k >= TAB && k <= TAB + AUTO) to = k - TAB;
        if (to != page) {
            page = to;
            if (page != AUTO) sys.page = page;
            refresh();
            if (!n.ok(slot)) slot = 0;
            if (n.cur < TAB) n.cur = slot;
        }
        if (k == BACK || in.down & K_B) return "";
        if (k >= 0 && k < 8) {
            if (save) {
                if (s[k].used && !ask("", "Ghi đè lên dữ liệu này?")) continue;
                save(id(k));
                refresh();
            } else if (s[k].used && (!ask_first || ask("", "Tải dữ liệu này?")))
                return id(k);
        }
        if (in.down & K_Y && n.cur < 8 && s[n.cur].used && ask("savedelete")) {
            remove((slot_file(id(n.cur)) + ".txt").c_str());
            remove((slot_file(id(n.cur)) + ".bmp").c_str());
            drop_tex(slot_file(id(n.cur)) + ".bmp");
            refresh();
        }
    }
}

// ---------------------------------------------------------------- history
inline void history_screen(const std::deque<LogLine> &log) {
    // The game's sizes (its script "バックログ定義"): letters of 23, rows of 29. Every entry has room for a name and three rows, so
    // that three entries fill a page.
    const float X = 92, TOP = 135, ROW = 29, STEP = ROW * 4 + 12, HGT = STEP * 3, TW = 759;
    struct Entry { Laid name, text; float y, h; };
    vector<Entry> e;
    float total = 0;
    for (auto &l : log) {
        Entry x;
        x.name = lay(l.who, 23), x.text = lay(l.text, 23, TW, ROW);
        x.y = total, x.h = std::max(STEP, (l.who.empty() ? 0 : ROW) + x.text.h + 12);
        total += x.h;
        e.push_back(x);
    }
    float most = std::max(0.f, total - HGT), pos = most;
    int cur = (int)e.size() - 1;
    bool drag = false, loose = false;   // loose: a finger or the wheel left the page between two entries
    Nav n;
    n.b = {{804, 54, 173, 48}};
    n.cur = -1;
    Layer l([&] {
        uipic("backlog/back", 0, 0);
        uipic("backlog/tip_gauge", 945, 152);
        if (most > 0) uipic("backlog/btn_scroll_slider_off", 943, 152 + 215 * pos / most);
        {
            Clip c(50, TOP, 890, HGT);
            for (int i = 0; i < (int)e.size(); i++) {
                float y = TOP + e[i].y - pos;
                if (y > TOP + HGT || y + e[i].h < TOP) continue;
                if (i == cur) pic(ui("saveload/btn_plate_back_over"), 65, y, 1, nullptr, 865, e[i].h);
                y += 6;
                if (!log[i].voice.empty()) {   // a voice that can be heard again
                    bool now = i == cur && sound.playing(Sound::VOICE);
                    for (int b = 0; b < 3; b++) {
                        float hh = now ? 6 + 6 * fabsf(sinf(NOW / 140 + b)) : 5 + 3 * b;
                        rect(75 + b * 4, y + 14 - hh / 2 + 2, 2, hh, {226, 200, 130, 255});
                    }
                }
                if (!log[i].who.empty()) put(e[i].name, X, y, GOLD);
                put(e[i].text, X, y + (log[i].who.empty() ? 0 : ROW));
            }
        }
        uipic(string("backlog/btn_back_") + (n.cur == 0 ? "over" : "off"), 804, 54);
        say("A: Nghe lại giọng     L / R: Lật trang     B: Quay lại", 512, 541, 15, {200, 200, 208, 255}, 1);
    }, true);
    auto see = [&] {   // scrolls until the marked line is on screen
        if (cur < 0) return;
        loose = false;
        if (e[cur].y < pos) pos = e[cur].y;
        if (e[cur].y + e[cur].h > pos + HGT) pos = e[cur].y + e[cur].h - HGT;
    };
    for (;;) {
        frame();
        if (in.press) n.cur = n.under(in.px, in.py), drag = n.cur < 0;
        if (in.touching && drag) pos -= in.dragy, loose = true;
        if (in.scroll) pos -= in.scroll, loose = true;
        else if (loose && !in.touching) {   // on to the nearest entry
            float to = most;
            for (auto &x : e)
                if (fabsf(x.y - pos) < fabsf(to - pos)) to = x.y;
            pos += (std::min(to, most) - pos) * 0.25f;
            if (fabsf(std::min(to, most) - pos) < 0.5f) {
                pos = std::min(to, most), loose = false;
                while (cur + 1 < (int)e.size() && e[cur].y < pos) cur++;   // the marked entry comes along
                while (cur > 0 && e[cur].y + e[cur].h > pos + HGT) cur--;
            }
        }
        if (in.rep & K_UP && cur > 0) cur--, see();
        if (in.rep & K_DOWN) {
            if (cur + 1 < (int)e.size()) cur++, see();
            else if (in.down & K_DOWN) return;
        }
        if (in.down & (K_L | K_ZL | K_LEFT) || in.down & (K_R | K_ZR | K_RIGHT)) {
            pos = clampf(pos + (in.down & (K_L | K_ZL | K_LEFT) ? -1 : 1) * HGT, 0, most), loose = true;
            for (cur = 0; cur + 1 < (int)e.size() && e[cur].y < pos;) cur++;
        }
        pos = clampf(pos, 0, most);
        bool hear = in.down & K_A;
        if (in.tap) {
            if (n.under(in.px, in.py) == 0) return;
            for (int i = 0; i < (int)e.size(); i++) {
                float y = in.py - TOP + pos;
                if (in.py > TOP && in.py < TOP + HGT && y >= e[i].y && y < e[i].y + e[i].h) cur = i, hear = true;
            }
        }
        if (hear && cur >= 0 && !log[cur].voice.empty()) sound.play(Sound::VOICE, log[cur].voice);
        if (in.down & (K_B | K_X | K_PLUS)) return;
    }
}

// ---------------------------------------------------------------- glossary
inline void glossary_screen() {
    vector<int> have;
    for (int i = 0; i < (int)script.tips.size(); i++)
        if (sys.has("tip:" + std::to_string(i))) have.push_back(i);
    Nav n;
    for (int i = 0; i < (int)have.size(); i++) n.b.push_back({45, 131.f + 42 * i, 210, 42});
    n.b.push_back({804, 54, 173, 48});
    const int BACK = (int)have.size();
    int cur = 0;
    float pos = 0, most = 0;
    Layer l([&] {
        uipic("tips/back", 0, 0);
        for (int i = 0; i < BACK; i++) {
            uipic(i == cur ? "tips/btn_bar1_on" : "tips/btn_bar1_off", 45, 127.f + 42 * i);
            if (n.cur == i) glow("tips/btn_bar1_off", 45, 127.f + 42 * i);
            say_fit(script.tips[have[i]].first, 60, 143.f + 42 * i, 16, 182, i == cur ? GOLD : WHITE);
        }
        if (BACK) {
            say_fit(script.tips[have[cur]].first, 295, 150, 28, 640, GOLD);
            Laid t = lay(script.tips[have[cur]].second, 19, 636, 29);
            most = std::max(0.f, t.h - 320);
            Clip c(280, 196, 700, 326);
            put(t, 300, 200 - pos);
            if (most > 0) rect(948, 200 + 200 * pos / most, 4, 120, {200, 170, 110, 220});
        } else say("Chưa có thuật ngữ nào.", 300, 219, 19, GREY);
        uipic(string("tips/btn_back_") + STATE3[n.look(BACK)], 804, 54);
        if (n.cur == BACK) glow("tips/btn_back_off", 804, 54);
    }, true);
    for (;;) {
        frame();
        int was = cur, k = n.step();
        if (k == BACK || in.down & K_B) return;
        if (n.cur < BACK && n.cur >= 0) cur = n.cur;
        if (cur != was) pos = 0;
        if (in.touching && in.px > 280) pos -= in.dragy;
        pos = clampf(pos - in.scroll, 0, most);
    }
}

// ---------------------------------------------------------------- names
// The console's keyboard. Its own font has no Vietnamese letters, so it is given no words to show: names_screen() says what to type.
inline string ask_text(const string &first, const string &normal) {   // nothing typed: the normal name
#ifdef __SWITCH__
    SwkbdConfig kb;
    char out[128] = "";
    string r = first;
    if (R_SUCCEEDED(swkbdCreate(&kb, 0))) {
        swkbdConfigMakePresetDefault(&kb);
        swkbdConfigSetInitialText(&kb, first.c_str());
        swkbdConfigSetStringLenMax(&kb, 16);
        if (R_SUCCEEDED(swkbdShow(&kb, out, sizeof out))) r = out;
        swkbdClose(&kb);
    }
    in.held = ~0u;   // the button that closed the keyboard is not for the screen behind it
#else
    string r = first;
    if (const char *e = getenv("MW_NAME")) r = e;
#endif
    for (auto &c : r)
        if (c == '\t' || c == '\n' || c == '\r' || c == '{' || c == '\\') c = ' ';
    while (r.size() && r.back() == ' ') r.pop_back();
    while (r.size() && r[0] == ' ') r.erase(0, 1);
    return r.empty() ? normal : r;
}

// Family name, first name and what everyone calls her; the last one follows the first name until it is changed. The game's own
// names come back with a button, or one at a time when a name is left empty.
inline void names_screen(string (&name)[3]) {
    static const char *label[3] = {"Họ", "Tên", "Mọi người gọi bạn là"};
    const float X = 262, Y = 176, P = 62, BW = 500, BH = 48;
    const int NORMAL = 3, START = 4;
    const State fresh;
    Nav n;
    for (int i = 0; i < 3; i++) n.b.push_back({X, Y + P * i, BW, BH});
    n.b.push_back({X + 30, Y + P * 3 + 14, 200, 46});
    n.b.push_back({X + 270, Y + P * 3 + 14, 200, 46});
    n.cur = START;
    Layer l([&] {
        rect(0, 0, W, H, {0, 0, 0, 130});
        rect(212, 92, 600, 376, {8, 8, 14, 200});
        say("Đặt tên nhân vật", 512, 112, 30, GOLD, 1);
        for (int i = 0; i <= START; i++) {
            const Box &b = n.b[i];
            bool on = n.cur == i;
            rect(b.x, b.y, b.w, b.h, on ? SDL_Color{190, 60, 75, 255} : SDL_Color{95, 88, 78, 255});
            rect(b.x + 1, b.y + 1, b.w - 2, b.h - 2, on ? SDL_Color{95, 18, 32, 255} : SDL_Color{26, 26, 34, 255});
            if (i >= NORMAL) { say(i == START ? "Bắt đầu" : "Tên mặc định", b.x + b.w / 2, b.y + 10, 21, WHITE, 1); continue; }
            say(label[i], b.x + 16, b.y + 13, 18, {205, 200, 190, 255});
            say_fit(name[i], b.x + 220, b.y + 11, 21, b.w - 236);
        }
        say("A: Chọn     Y: Tên mặc định", 512, 432, 15, {200, 200, 208, 255}, 1);
    });
    for (;;) {
        frame();
        int k = n.step();
        if (in.down & K_B) n.cur = START;
        if (k == NORMAL || in.down & K_Y) {
            for (int i = 0; i < 3; i++) name[i] = fresh.S[i];
            continue;
        }
        if (k == START) return;
        if (k < 0) continue;
        bool same = name[2] == name[1];
        name[k] = ask_text(name[k], k == 2 ? name[1] : fresh.S[k]);
        if (k == 1 && same) name[2] = name[1];
    }
}
