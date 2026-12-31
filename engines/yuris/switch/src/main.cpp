// Monochrome Wizard for Switch: start-up, title screen and extras.
#define PL_MPEG_IMPLEMENTATION
#include "game.h"

// ---------------------------------------------------------------- extras
static void view_cg(const vector<string> &pics) {
    size_t i = 0;
    double t0 = NOW;
    string old;
    Layer l([&] {
        rect(0, 0, W, H, BLACK);
        auto show = [](const string &p, float a) {
            Tex *t = tex(p);
            if (!t->w) return;
            float k = std::min(W / (float)t->w, H / (float)t->h);
            if (fabsf(t->w - W) < 8 && fabsf(t->h - H) < 8) k = 1;
            pic(t, (W - t->w * k) / 2, (H - t->h * k) / 2, a, nullptr, t->w * k, t->h * k);
        };
        if (!old.empty()) show(old, 1);
        show(pics[i], old.empty() ? 1 : clampf((NOW - t0) / 250, 0, 1));
    }, true);
    for (;;) {
        for (size_t k = i + 1; k < pics.size() && k < i + 3; k++)
            if (!texs.count(pics[k])) loader.want(pics[k]);
        frame();
        bool back = in.down & (K_LEFT | K_L);
        if (in.down & K_B) return;
        if (back && i > 0) old = pics[i--], t0 = NOW;
        if (!back && (in.down & (K_A | K_RIGHT | K_R) || in.tap)) {
            if (++i >= pics.size()) { i--; return; }
            old = pics[i - 1], t0 = NOW;
        }
    }
}

static void cg_screen() {
    static int page = 0;
    const int PER = 12, pages = ((int)script.cgs.size() + PER - 1) / PER;
    auto open = [](const Script::Cg &c) {
        vector<string> v;
        for (auto &p : c.pics)
            if (sys.has("cg:" + p.first)) v.push_back(p.second);
        return v;
    };
    Nav n;
    for (int i = 0; i < PER; i++) n.b.push_back({98.f + 208 * (i % 4), 139.f + 126 * (i / 4), 203, 121});
    for (int i = 0; i < pages; i++) n.b.push_back({690.f + 39 * i, 59, 34, 34});
    n.b.push_back({804, 54, 173, 48});
    const int BACK = PER + pages;
    vector<vector<string>> have;
    for (auto &c : script.cgs) have.push_back(open(c));
    Layer l([&] {
        uipic("extra/cgmode/back", 0, 0);
        for (int i = 0; i < pages; i++) {
            SDL_Rect part = {page == i ? 68 : 0, 0, 34, 34};
            red_pic(ui(fmt("extra/cgmode/btn_page%02d_bt3", i + 1)), 690.f + 39 * i, 59, n.cur == PER + i, &part);
        }
        for (int i = 0; i < PER; i++) {
            int k = page * PER + i;
            if (k >= (int)script.cgs.size()) break;
            const Box &b = n.b[i];
            strip("extra/cgmode/btn_plate_back_bt3", b.x, b.y, 3, n.look(i));
            if (have[k].empty()) {
                rect(b.x + 9, b.y + 8, 185, 103, {12, 12, 16, 200});
                if (n.cur == i) pic(ui("saveload/btn_plate_back_over"), b.x + 9, b.y + 8, 1, nullptr, 185, 103);
                say("?", b.x + 101, b.y + 42, 28, n.cur == i ? WHITE : GREY, 1);
            } else {   // the others are darker while the cursor is on a picture
                pic(tex(script.cgs[k].thumb), b.x + 9, b.y + 8, 1, nullptr, 185, 103);
                if (n.cur < PER && n.cur != i) rect(b.x + 9, b.y + 8, 185, 103, {0, 0, 0, 130});
            }
        }
        strip("extra/btn_back_bt3", 804, 54, 3, n.look(BACK));
        if (n.cur == BACK) glow("extra/btn_back_bt3", 804, 54, 3);
    }, true);
    for (;;) {
        frame();
        int k = n.step();
        if (in.down & (K_L | K_ZL)) page = (page + pages - 1) % pages;
        if (in.down & (K_R | K_ZR)) page = (page + 1) % pages;
        if (k >= PER && k < BACK) page = k - PER;
        if (k == BACK || in.down & K_B) return;
        if (k >= 0 && k < PER && page * PER + k < (int)have.size() && !have[page * PER + k].empty()) view_cg(have[page * PER + k]);
    }
}

static void scene_screen() {
    static int tab = 0, top = 0;
    const int ROWS = 6;
    static const float TX[4] = {417, 512, 702, 607};   // the third tab stands to the right of the fourth
    vector<int> list;
    Nav n;
    for (int i = 0; i < ROWS; i++) n.b.push_back({392, 151.f + 61 * i, 532, 55});
    for (int i = 0; i < 4; i++) n.b.push_back({TX[i], 29, 83, 83});
    n.b.push_back({804, 54, 173, 48});
    const int TAB = ROWS, BACK = TAB + 4;
    auto fill = [&] {
        list.clear();
        for (int i = 0; i < (int)script.scenes.size(); i++)
            if (script.scenes[i].page == tab + 1) list.push_back(i);
        top = std::max(0, std::min(top, (int)list.size() - ROWS));
        for (int i = 0; i < ROWS; i++) n.b[i].on = top + i < (int)list.size();
    };
    fill();
    Layer l([&] {
        uipic("extra/rpmode/back", 0, 0);
        uipic(fmt("extra/rpmode/tip_c%02d", tab + 1), 0, 0);
        for (int i = 0; i < 4; i++) strip(fmt("extra/rpmode/btn_page%02d_bt3", i + 1), TX[i], 29, 3, i == tab ? 2 : n.look(TAB + i));
        for (int i = 0; i < ROWS && top + i < (int)list.size(); i++) {
            const Script::Scene &s = script.scenes[list[top + i]];
            bool on = sys.has("scene:" + s.label);
            uipic("extra/rpmode/btn_plate_back_off", 392, 151.f + 61 * i);
            if (n.cur == i) glow("extra/rpmode/btn_plate_back_off", 392, 151.f + 61 * i);
            say_fit(on ? s.title : "???", 416, 167.f + 61 * i, 20, 480, on ? WHITE : GREY);
        }
        if ((int)list.size() > ROWS) {
            float h = 366.f * ROWS / list.size();
            rect(938, 151 + (366 - h) * top / (list.size() - ROWS), 5, h, {200, 170, 110, 220});
        }
        strip("extra/btn_back_bt3", 804, 54, 3, n.look(BACK));
        if (n.cur == BACK) glow("extra/btn_back_bt3", 804, 54, 3);
    }, true);
    float drag = 0;
    for (;;) {
        frame();
        int most = std::max(0, (int)list.size() - ROWS);
        if (n.cur == ROWS - 1 && in.rep & K_DOWN && top < most) top++, in.rep &= ~K_DOWN;
        if (n.cur == 0 && in.rep & K_UP && top > 0) top--, in.rep &= ~K_UP;
        drag = in.touching ? drag - in.dragy : 0;
        drag -= in.scroll;
        while (drag > 61 && top < most) drag -= 61, top++;
        while (drag < -61 && top > 0) drag += 61, top--;
        int k = n.step(), was = tab;
        static const int NEXT[4] = {1, 3, 0, 2}, PREV[4] = {2, 0, 3, 1};   // as the tabs stand on screen
        if (in.down & (K_L | K_ZL)) tab = PREV[tab];
        if (in.down & (K_R | K_ZR)) tab = NEXT[tab];
        if (k >= TAB && k < BACK) tab = k - TAB;
        if (tab != was) top = 0, fill();
        if (k == BACK || in.down & K_B) return;
        if (k >= 0 && k < ROWS && sys.has("scene:" + script.scenes[list[top + k]].label))
            throw Go{Go::SCENE, script.scenes[list[top + k]].label};
    }
}

static void ending_screen() {
    Nav n;
    n.b = {{804, 54, 173, 48}};
    Layer l([&] {
        uipic("extra/endmode/back", 0, 0);
        for (int i = 0; i < (int)script.endings.size(); i++) {
            float x = 92 + 442 * (i % 2), y = 137 + 63 * (i / 2);
            bool on = sys.has("end:" + script.endings[i].first);
            uipic("extra/endmode/btn_plate_back", x, y);
            say_fit(on ? script.endings[i].second : "???", x + 24, y + 19, 18, 350, on ? WHITE : GREY);
        }
        strip("extra/btn_back_bt3", 804, 54, 3, n.look(0));
        if (n.cur == 0) glow("extra/btn_back_bt3", 804, 54, 3);
    }, true);
    for (;;) {
        frame();
        if (n.step() == 0 || in.down & K_B) return;
    }
}

static void extra_screen(bool scenes) {
    Nav n;
    n.b = {{171, 249, 220, 62}, {403, 249, 220, 62}, {635, 249, 220, 62}, {804, 54, 173, 48}};
    Layer l([&] {
        uipic("title/back", 0, 0);
        uipic("extra/exmode/back", 0, 0);
        strip("extra/exmode/btn_rpmode_bt3", 171, 249, 3, n.look(0));
        strip("extra/exmode/btn_cgmode_bt3", 403, 249, 3, n.look(1));
        strip("extra/exmode/btn_endmode_bt3", 635, 249, 3, n.look(2));
        strip("extra/btn_back_bt3", 804, 54, 3, n.look(3));
        if (n.cur == 3) glow("extra/btn_back_bt3", 804, 54, 3);
    }, true);
    if (scenes) scene_screen();
    for (;;) {
        frame();
        int k = n.step();
        if (k == 0) scene_screen();
        if (k == 1) cg_screen();
        if (k == 2) ending_screen();
        if (k == 3 || in.down & K_B) return;
    }
}

// ---------------------------------------------------------------- title
static void title(const string &where) {
    sound.silence(500);
    sound.bgm(script.title_bgm, 500);
    if (sys.dirty) sys.save();
    static const char *name[5] = {"start", "load", "extra", "config", "end"};
    double t0 = NOW;
    Nav n;
    for (int i = 0; i < 5; i++) n.b.push_back({136.f + 151 * i, 423, 150, 80});
    Layer l([&] {
        uipic("title/back", 0, 0);
        if (layers.size() == 1) {
            uipic("title/tip_logo", 0, 0);
            uipic("title/tip_base", 0, 416);
            for (int i = 0; i < 5; i++) strip(string("title/btn_") + name[i] + "_bt3", 136.f + 151 * i, 423, 3, n.look(i));
            uipic("title/tip_base2", 0, 416);
        }
        float a = 1 - clampf((NOW - t0) / 500, 0, 1);
        if (a > 0) rect(0, 0, W, H, {0, 0, 0, (Uint8)(a * 255)});
    });
    if (where == "scenes") extra_screen(true);
    for (;;) {
        frame();
        int k = n.step();
        if (k == 0) throw Go{Go::START, "op_senntaku"};
        if (k == 1) {
            string id = slots_screen(nullptr, false);
            if (!id.empty()) throw Go{Go::LOAD, id};
        }
        if (k == 2) extra_screen(false);
        if (k == 3) settings_screen();
        if (k == 4 && ask("end")) throw Go{Go::QUIT, ""};
    }
}

static void logo() {
    for (const char *n : {"back", "tip_logo", "tip_base", "tip_base2", "btn_start_bt3", "btn_load_bt3", "btn_extra_bt3", "btn_config_bt3", "btn_end_bt3"})
        loader.want(string("s/title/") + n + ".png");
    double t0 = NOW;
    Layer l([&] {
        double t = NOW - t0;
        rect(0, 0, W, H, BLACK);
        uipic("logo", 0, 0, clampf(std::min(t / 500, (3000 - t) / 500), 0, 1));
    });
    while (NOW < t0 + 3000) {
        frame();
        if (in.down || in.tap) break;
    }
}

// ---------------------------------------------------------------- tests on PC
#ifndef __SWITCH__
// Plays the whole story many times with different choices, without drawing, and tells what was never reached.
static int walk_story(int runs) {
    game.walk = true;
    game.visited.assign(script.ops.size(), 0);
    std::map<int, vector<int>> taken;   // how often each answer was given
    std::map<string, int> ends;
    srand(1);
    game.choose = [&](int pc, int n) {
        auto &t = taken[pc];
        t.resize(n);
        int k = rand() % 3 ? (int)(std::min_element(t.begin(), t.end()) - t.begin()) : rand() % n;
        t[k]++;
        return k;
    };
    auto run = [&](const string &label, bool replay) {
        try {
            game.begin(label, replay);
            game.play();
        } catch (Go &g) {
            auto w = script.where(game.st.pc);
            ends[(replay ? "scene list <- " : g.arg == "scenes" ? "LEFT AS A SCENE <- " : "title <- ") + w.first]++;
        }
    };
    for (int i = 0; i < runs; i++) run("op_senntaku", false);
    int before = std::count(game.visited.begin(), game.visited.end(), 1);
    for (auto &s : script.scenes)
        for (int i = 0; i < 12; i++) run(s.label, true);
    printf("%d of %d operations reached from New Game, %d with the scene list\n", before, (int)script.ops.size(),
           (int)std::count(game.visited.begin(), game.visited.end(), 1));
    for (auto &e : ends) printf("  %5d  %s\n", e.second, e.first.c_str());
    printf("never reached:\n");
    for (int i = 0; i < (int)script.ops.size(); i++) {
        if (game.visited[i]) continue;
        int j = i, t = 0;
        while (j < (int)script.ops.size() && !game.visited[j]) t += script.ops[j++].code == OP_T;
        auto w = script.where(i);
        printf("  %s +%d: %d operations, %d texts\n", w.first.c_str(), w.second, j - i, t);
        i = j;
    }
    return 0;
}

// Sets every text the way the game does and tells which ones do not fit or hold letters that no font has.
static int check_texts() {
    std::map<int, int> lines;
    std::map<uint32_t, int> none;
    int cut = 0, high = 0;
    for (auto &o : script.ops) {
        if (o.code == OP_T) {
            if (lay(game.expand(o.s(1)), 23, 759, 29).lines > 3) high++;   // as in history_screen()
            game.set_words(o.s(0), o.s(1));
            lines[(int)(game.laid.size * 10) * 100 + game.laid.lines]++;
            if (game.laid.lines > 5) cut++;
        }
        if (o.code == OP_T || o.code == OP_SEL)
            for (auto &a : o.a)
                for (uint32_t c : codepoints(game.expand(a)))
                    if (c != '\n' && !FT_Get_Char_Index(text.face[0], c) && !FT_Get_Char_Index(text.face[1], c)) none[c]++;
    }
    for (auto &l : lines) printf("size %.1f, %d lines: %d texts\n", l.first / 100 / 10., l.first % 100, l.second);
    printf("too long: %d\nmore than 3 lines in the history: %d\nletters without a glyph:", cut, high);
    for (auto &c : none) printf(" U+%04X x%d", c.first, c.second);
    printf("\n");
    return 0;
}
#endif

int main(int argc, char **argv) {
    (void)argc, (void)argv;
#ifdef __SWITCH__
    romfsInit();
    padConfigureInput(1, HidNpadStyleSet_NpadStandard);
    padInitializeAny(&pad);
    hidInitializeTouchScreen();
    mkdir("sdmc:/switch", 0777);
#ifdef SELFTEST   // build-switch.sh ... selftest: plays sdmc:/mwtest/test.txt, writes there
    SAVE = "sdmc:/mwtest/save/";
    if (freopen("sdmc:/mwtest/log.txt", "w", stdout)) setvbuf(stdout, nullptr, _IOLBF, 1024);
    test.on = true, test.lines = split(read_file("sdmc:/mwtest/test.txt"), '\n');
    while (test.lines.size() && test.lines.back().empty()) test.lines.pop_back();
#endif
    int ww = 1920, wh = 1080;
    Uint32 wf = SDL_WINDOW_FULLSCREEN;
#else
    // monochrome <romfs folder> <save folder> [walk N | check | test FILE]
    ROM = argc > 1 ? string(argv[1]) + "/" : "romfs/";
    SAVE = argc > 2 ? string(argv[2]) + "/" : "save/";
    int ww = getenv("MW_W") ? atoi(getenv("MW_W")) : 1280, wh = ww * 9 / 16;
    Uint32 wf = SDL_WINDOW_RESIZABLE;
    string mode = argc > 3 ? argv[3] : "";
    if (mode == "walk") {
        if (!script.load()) return 1;
        return walk_story(argc > 4 ? atoi(argv[4]) : 300);
    }
    if (mode == "test") test.on = true, test.lines = split(read_file(argv[4]), '\n');
    if (test.on) while (test.lines.size() && test.lines.back().empty()) test.lines.pop_back();
#endif
    mkdir(SAVE.substr(0, SAVE.size() - 1).c_str(), 0777);
    SDL_SetHint(SDL_HINT_RENDER_SCALE_QUALITY, "1");
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO | SDL_INIT_EVENTS)) { printf("SDL: %s\n", SDL_GetError()); return 1; }
    WIN = SDL_CreateWindow("Monochrome Wizard", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED, ww, wh, wf);
    Uint32 rf = SDL_RENDERER_PRESENTVSYNC;
#ifndef __SWITCH__
    if (test.on) rf = 0;
#endif
    R = SDL_CreateRenderer(WIN, -1, SDL_RENDERER_ACCELERATED | rf);
    if (!R) R = SDL_CreateRenderer(WIN, -1, SDL_RENDERER_SOFTWARE);
    if (!R) { printf("renderer: %s\n", SDL_GetError()); return 1; }
    int ow, oh;
    SDL_GetRendererOutputSize(R, &ow, &oh);
    S = ow / (float)W;
    IMG_Init(IMG_INIT_PNG | IMG_INIT_JPG);
    if (!text.init()) { printf("fonts missing\n"); return 1; }
    if (!script.load()) { printf("story missing\n"); return 1; }
    sys.load();
#ifndef __SWITCH__
    if (mode == "check") return check_texts();
#endif
    sound.init();
    const Settings &c = sys.cfg;
    sound.master = c.master / 10.f, sound.music = c.music / 10.f, sound.effect = c.effect / 10.f;
    sound.ambient = c.ambient / 10.f, sound.voice = c.voice / 10.f;
    sound.volumes();
    loader.start();

    Go next{Go::TITLE, "logo"};
    while (next.k != Go::QUIT) {
        try {
            if (next.k == Go::TITLE && next.arg == "logo") logo();
            if (next.k == Go::TITLE) title(next.arg);
            if (next.k == Go::START) game.begin(next.arg, false), game.play();
            if (next.k == Go::SCENE) game.begin(next.arg, true), game.play();
            if (next.k == Go::LOAD) game.resume(next.arg), game.play();
        } catch (Go &g) {
            next = g;
        }
    }
    if (sys.dirty) sys.save();
    loader.stop();
    if (sound.on) Mix_CloseAudio();
    SDL_DestroyRenderer(R);
    SDL_DestroyWindow(WIN);
    SDL_Quit();
    fclose(stdout);
    _Exit(0);   // the loader thread never ends by itself; the system closes the game's files
}
