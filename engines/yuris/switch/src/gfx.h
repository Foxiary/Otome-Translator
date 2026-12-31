// Pictures and text.
#pragma once
#include "base.h"
#include <ft2build.h>
#include FT_FREETYPE_H
#include FT_STROKER_H
#include FT_GLYPH_H

inline SDL_Renderer *R = nullptr;
inline SDL_Window *WIN = nullptr;
inline float S = 1;          // screen pixels per game pixel
inline unsigned FRAME = 0;

// ---------------------------------------------------------------- loading ahead of time
// Pictures and sounds that the story needs soon are read and unpacked on another core.
struct Loader {
    std::mutex m;
    std::condition_variable cv, done;
    std::deque<string> q;
    string busy;
    std::unordered_map<string, SDL_Surface *> pics;
    std::unordered_map<string, Mix_Chunk *> snds;
    std::deque<string> order;
    bool on = false;

    static bool is_pic(const string &p) {
        string e = p.size() > 4 ? p.substr(p.size() - 4) : "";
        return e == ".png" || e == ".jpg" || e == ".bmp";
    }

    static SDL_Surface *load_pic(const string &p) {
        SDL_Surface *s = IMG_Load(((p[0] == '/' || p.find(':') != string::npos) ? p : ROM + p).c_str());
        if (!s) {
            printf("picture %s: %s\n", p.c_str(), IMG_GetError());
            return nullptr;
        }
        bool alpha = s->format->Amask || (s->format->palette && SDL_HasColorKey(s)) || s->format->palette;
        SDL_Surface *c = SDL_ConvertSurfaceFormat(s, SDL_PIXELFORMAT_ARGB8888, 0);
        SDL_FreeSurface(s);
        if (c && alpha) bleed(c);
        return c;
    }

    // Fully clear pixels take the colour of a neighbour, otherwise enlarging draws a dark rim round every figure.
    static void bleed(SDL_Surface *s) {
        int w = s->w, h = s->h, p = s->pitch / 4;
        uint32_t *a = (uint32_t *)s->pixels;
        for (int y = 0; y < h; y++)
            for (int x = 0; x < w; x++) {
                uint32_t &c = a[y * p + x];
                if (c >> 24) continue;
                uint32_t n = 0;
                if (x && a[y * p + x - 1] >> 24) n = a[y * p + x - 1];
                else if (x + 1 < w && a[y * p + x + 1] >> 24) n = a[y * p + x + 1];
                else if (y && a[(y - 1) * p + x] >> 24) n = a[(y - 1) * p + x];
                else if (y + 1 < h && a[(y + 1) * p + x] >> 24) n = a[(y + 1) * p + x];
                c = n & 0xFFFFFF;
            }
    }

    static Mix_Chunk *load_snd(const string &p) {
        Mix_Chunk *c = Mix_LoadWAV((ROM + p).c_str());
        if (!c) printf("sound %s: %s\n", p.c_str(), Mix_GetError());
        return c;
    }

    void start() {
        on = true;
        start_thread([this] {
            std::unique_lock<std::mutex> l(m);
            for (;;) {
                cv.wait(l, [this] { return !q.empty(); });
                busy = q.front();
                q.pop_front();
                string p = busy;
                if (pics.count(p) || snds.count(p)) { busy.clear(); continue; }
                l.unlock();
                SDL_Surface *s = is_pic(p) ? load_pic(p) : nullptr;
                Mix_Chunk *c = is_pic(p) ? nullptr : load_snd(p);
                l.lock();
                if (s) pics[p] = s;
                if (c) snds[p] = c;
                order.push_back(p);
                while (order.size() > 28) {   // what nobody came for
                    string o = order.front();
                    order.pop_front();
                    if (pics.count(o)) { SDL_FreeSurface(pics[o]); pics.erase(o); }
                    if (snds.count(o)) { Mix_FreeChunk(snds[o]); snds.erase(o); }
                }
                busy.clear();
                done.notify_all();
            }
        });
    }

    void stop() {   // before the program ends: nothing may be reading a file then
        std::unique_lock<std::mutex> l(m);
        on = false;
        q.clear();
        done.wait(l, [this] { return busy.empty(); });
    }

    void want(const string &p) {
        if (!on || p.empty() || p[0] == '#') return;
        std::lock_guard<std::mutex> l(m);
        if (p == busy || pics.count(p) || snds.count(p) || std::find(q.begin(), q.end(), p) != q.end()) return;
        q.push_back(p);
        if (q.size() > 24) q.pop_front();
        cv.notify_one();
    }

    template <class T> T *take(const string &p, std::unordered_map<string, T *> &from) {
        std::unique_lock<std::mutex> l(m);
        done.wait(l, [&] { return busy != p; });
        q.erase(std::remove(q.begin(), q.end(), p), q.end());
        auto i = from.find(p);
        if (i == from.end()) return nullptr;
        T *r = i->second;
        from.erase(i);
        order.erase(std::remove(order.begin(), order.end(), p), order.end());
        return r;
    }
    SDL_Surface *pic(const string &p) { SDL_Surface *s = take(p, pics); return s ? s : load_pic(p); }
    Mix_Chunk *snd(const string &p) { Mix_Chunk *c = take(p, snds); return c ? c : load_snd(p); }
};
inline Loader loader;

// What draw() paints, as a picture of w x h. The texture is four times as wide as needed and only its left part is used:
// Ryujinx hands back just the first quarter of every row that is read from the graphics chip.
template <class F> SDL_Surface *picture_of(int w, int h, F draw) {
    // ABGR: SDL's OpenGL ES part draws a movie into a target of any other order with red and blue exchanged
    SDL_Texture *t = SDL_CreateTexture(R, SDL_PIXELFORMAT_ABGR8888, SDL_TEXTUREACCESS_TARGET, w * 4, h);
    SDL_Surface *s = SDL_CreateRGBSurfaceWithFormat(0, w, h, 32, SDL_PIXELFORMAT_ARGB8888);
    if (!t || !s) {
        if (t) SDL_DestroyTexture(t);
        return s;
    }
    float keep = S;
    vector<uint32_t> a((size_t)w * 4 * h);
    SDL_SetRenderTarget(R, t);
    S = w / (float)W;
    SDL_SetRenderDrawColor(R, 0, 0, 0, 255);
    SDL_RenderClear(R);
    draw();
    SDL_RenderReadPixels(R, nullptr, SDL_PIXELFORMAT_ARGB8888, a.data(), w * 16);
    SDL_SetRenderTarget(R, nullptr);
    S = keep;
    SDL_DestroyTexture(t);
    for (int y = 0; y < h; y++) memcpy((char *)s->pixels + y * s->pitch, &a[(size_t)y * w * 4], w * 4);
    return s;
}

// ---------------------------------------------------------------- pictures
struct Tex {
    SDL_Texture *t = nullptr;
    int w = 0, h = 0;
    unsigned used = 0;
};
inline std::unordered_map<string, Tex> texs;
inline size_t tex_bytes = 0;

inline void drop_tex(const string &p) {
    auto i = texs.find(p);
    if (i == texs.end()) return;
    if (i->second.t) SDL_DestroyTexture(i->second.t);
    tex_bytes -= (size_t)i->second.w * i->second.h * 4;
    texs.erase(i);
}

inline Tex *tex(const string &p) {
    auto i = texs.find(p);
    if (i == texs.end()) {
        while (tex_bytes > 256u << 20) {   // the picture that was not drawn for the longest time goes first
            auto old = texs.end();
            for (auto k = texs.begin(); k != texs.end(); ++k)
                if (k->second.used + 2 < FRAME && (old == texs.end() || k->second.used < old->second.used)) old = k;
            if (old == texs.end()) break;
            drop_tex(string(old->first));
        }
        Tex t;
        if (SDL_Surface *s = loader.pic(p)) {
            t.t = SDL_CreateTextureFromSurface(R, s);
            t.w = s->w, t.h = s->h;
            SDL_SetTextureBlendMode(t.t, SDL_BLENDMODE_BLEND);
            tex_bytes += (size_t)t.w * t.h * 4;
            SDL_FreeSurface(s);
        }
        i = texs.emplace(p, t).first;
    }
    i->second.used = FRAME;
    return &i->second;
}

inline SDL_FRect place(float x, float y, float w, float h) {
    float x0 = roundf(x * S), y0 = roundf(y * S);
    return {x0, y0, roundf((x + w) * S) - x0, roundf((y + h) * S) - y0};
}

inline void rect(float x, float y, float w, float h, SDL_Color c) {
    SDL_FRect d = place(x, y, w, h);
    SDL_SetRenderDrawBlendMode(R, SDL_BLENDMODE_BLEND);
    SDL_SetRenderDrawColor(R, c.r, c.g, c.b, c.a);
    SDL_RenderFillRectF(R, &d);
}

inline void pic(Tex *t, float x, float y, float a = 1, const SDL_Rect *src = nullptr, float dw = 0, float dh = 0) {
    if (!t || !t->t || a <= 0) return;
    SDL_FRect d = place(x, y, dw ? dw : src ? src->w : t->w, dh ? dh : src ? src->h : t->h);
    SDL_SetTextureAlphaMod(t->t, (Uint8)(clampf(a, 0, 1) * 255));
    SDL_RenderCopyF(R, t->t, src, &d);
}
inline Tex *ui(const string &n) { return tex("s/" + n + ".png"); }
inline void uipic(const string &n, float x, float y, float a = 1) { pic(ui(n), x, y, a); }

// One frame of a strip of n button states.
inline void strip(const string &name, float x, float y, int n, int k, float a = 1) {
    Tex *t = ui(name);
    SDL_Rect s = {t->w / n * k, 0, t->w / n, t->h};
    pic(t, x, y, a, &s);
}

// A page number: red while the cursor is on it.
inline void red_pic(Tex *t, float x, float y, bool red, const SDL_Rect *src = nullptr) {
    if (t->t) SDL_SetTextureColorMod(t->t, 255, red ? 70 : 255, red ? 80 : 255);
    pic(t, x, y, 1, src);
    if (t->t) SDL_SetTextureColorMod(t->t, 255, 255, 255);
}

// A red light that rises from the lower edge of the button under the cursor, as on the game's own save slots: many of its
// buttons have the same picture, or nearly so, whether they are pointed at or not. The light has the shape of the button's
// picture (the first of n in a strip) and is added to it, so white letters stay white.
inline void glow(const string &shape, float x, float y, int n = 1) {
    string key = "glow:" + shape;
    auto i = texs.find(key);
    if (i == texs.end()) {
        Tex t;
        if (SDL_Surface *s = loader.pic("s/" + shape + ".png")) {
            t.w = s->w / n, t.h = s->h;
            for (int v = 0; v < t.h; v++) {
                uint32_t *row = (uint32_t *)((char *)s->pixels + v * s->pitch);
                float k = 0.25f + 0.75f * v / t.h;
                for (int u = 0; u < t.w; u++) row[u] = (uint32_t)((row[u] >> 24) * k) << 24 | 0x960810;
            }
            SDL_Rect part = {0, 0, t.w, t.h};
            if ((t.t = SDL_CreateTexture(R, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, t.w, t.h))) {
                SDL_UpdateTexture(t.t, &part, s->pixels, s->pitch);
                SDL_SetTextureBlendMode(t.t, SDL_BLENDMODE_ADD);
            }
            tex_bytes += (size_t)t.w * t.h * 4;
            SDL_FreeSurface(s);
        }
        i = texs.emplace(key, t).first;
    }
    i->second.used = FRAME;
    pic(&i->second, x, y);
}

// ---------------------------------------------------------------- text
struct Glyph {
    SDL_Rect src = {0, 0, 0, 0};
    int ox = 0, oy = 0;   // from the pen to the picture's corner, in screen pixels
    float adv = 0;
};

struct Text {
    FT_Library lib = nullptr;
    FT_Face face[2] = {nullptr, nullptr};
    FT_Stroker stroker = nullptr;
    string file[2];
    SDL_Texture *atlas = nullptr;
    int ax = 1, ay = 1, row = 0, size = 0;
    std::unordered_map<uint64_t, Glyph> all;
    static const int N = 2048;

    bool init() {
        if (FT_Init_FreeType(&lib)) return false;
        const char *n[2] = {"latin.ttf", "cjk.otf"};
        for (int i = 0; i < 2; i++) {
            file[i] = read_file(ROM + n[i]);
            if (FT_New_Memory_Face(lib, (const FT_Byte *)file[i].data(), file[i].size(), 0, &face[i])) return false;
        }
        FT_Stroker_New(lib, &stroker);
        reset();
        return atlas != nullptr;
    }

    void reset() {
        if (atlas) SDL_DestroyTexture(atlas);
        atlas = SDL_CreateTexture(R, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STATIC, N, N);
        SDL_SetTextureBlendMode(atlas, SDL_BLENDMODE_BLEND);
        vector<uint32_t> z(N * N, 0xFFFFFFu);
        SDL_UpdateTexture(atlas, nullptr, z.data(), N * 4);
        all.clear();
        ax = ay = 1, row = 0;
    }

    // px: letter size in screen pixels; o: outline width in 1/64 screen pixels (0 = the letter itself)
    const Glyph &get(uint32_t cp, int px, int o) {
        uint64_t key = (uint64_t)cp << 32 | (uint64_t)px << 16 | o;
        auto i = all.find(key);
        if (i != all.end()) return i->second;
        Glyph g;
        int f = FT_Get_Char_Index(face[0], cp) ? 0 : 1;
        FT_UInt id = FT_Get_Char_Index(face[f], cp);
        if (!id) f = 0, id = FT_Get_Char_Index(face[0], '?');
        FT_Set_Pixel_Sizes(face[f], 0, px);
        if (FT_Load_Glyph(face[f], id, FT_LOAD_NO_HINTING | FT_LOAD_NO_BITMAP) == 0) {
            g.adv = face[f]->glyph->linearHoriAdvance / 65536.f;
            FT_Glyph gl;
            if (FT_Get_Glyph(face[f]->glyph, &gl) == 0) {
                if (o) {
                    FT_Stroker_Set(stroker, o, FT_STROKER_LINECAP_ROUND, FT_STROKER_LINEJOIN_ROUND, 0);
                    FT_Glyph_StrokeBorder(&gl, stroker, 0, 1);
                }
                if (FT_Glyph_To_Bitmap(&gl, FT_RENDER_MODE_NORMAL, nullptr, 1) == 0) {
                    FT_BitmapGlyph b = (FT_BitmapGlyph)gl;
                    int w = b->bitmap.width, h = b->bitmap.rows;
                    if (w && h) {
                        if (ax + w + 1 > N) ax = 1, ay += row + 1, row = 0;
                        if (ay + h + 1 > N) reset();
                        vector<uint32_t> px32(w * h);
                        for (int y = 0; y < h; y++)
                            for (int x = 0; x < w; x++)
                                px32[y * w + x] = (uint32_t)b->bitmap.buffer[y * b->bitmap.pitch + x] << 24 | 0xFFFFFF;
                        g.src = {ax, ay, w, h};
                        SDL_UpdateTexture(atlas, &g.src, px32.data(), w * 4);
                        g.ox = b->left, g.oy = -b->top;
                        ax += w + 1;
                        row = std::max(row, h);
                    }
                }
                FT_Done_Glyph(gl);
            }
        }
        return all[key] = g;
    }
};
inline Text text;

inline vector<uint32_t> codepoints(const string &s) {
    vector<uint32_t> r;
    for (size_t i = 0; i < s.size();) {
        u8c c = s[i];
        int n = c < 0x80 ? 1 : c < 0xE0 ? 2 : c < 0xF0 ? 3 : 4;
        uint32_t v = n == 1 ? c : c & (0xFF >> (n + 1));
        for (int k = 1; k < n && i + k < s.size(); k++) v = v << 6 | (s[i + k] & 0x3F);
        r.push_back(v);
        i += n;
    }
    return r;
}

struct Laid {   // a text cut into lines; positions in game pixels
    struct G { uint32_t cp; float x, y; };
    vector<G> g;
    float w = 0, h = 0, size = 0;
    int lines = 0;
};

// Breaks at spaces and after long dashes; "\n" (two characters in the data, or a real one) starts a new line.
inline Laid lay(const string &str, float size, float maxw = 1e9f, float pitch = 0) {
    Laid l;
    l.size = size;
    if (!pitch) pitch = size * 1.4f;
    int px = std::max(1, (int)roundf(size * S));
    float k = 1 / S, x = 0, y = 0;
    string s = str;
    for (size_t p; (p = s.find("\\n")) != string::npos;) s.replace(p, 2, "\n");
    vector<uint32_t> c = codepoints(s);
    size_t line = 0, brk = 0;   // first letter of the line / of the word that may move down
    auto newline = [&] { x = 0, y += pitch; line = brk = l.g.size(); };
    for (size_t i = 0; i < c.size(); i++) {
        if (c[i] == '\n') { newline(); continue; }
        float a = text.get(c[i], px, 0).adv * k;
        if (c[i] == ' ' || c[i] == 0x3000) {
            if (l.g.size() == line && y > 0) continue;   // no space at the start of a wrapped line
            l.g.push_back({c[i], x, y});
            x += a;
            brk = l.g.size();
            continue;
        }
        if (x + a > maxw && l.g.size() > line) {
            if (brk == line) brk = l.g.size();   // one word longer than the line
            float dx = brk < l.g.size() ? l.g[brk].x : x;
            y += pitch;
            for (size_t j = brk; j < l.g.size(); j++) l.g[j].x -= dx, l.g[j].y = y;
            x -= dx;
            line = brk;
        }
        l.g.push_back({c[i], x, y});
        x += a;
        if (c[i] == 0x2014 || c[i] >= 0x3040) {
            bool more = i + 1 < c.size() && (c[i + 1] == 0x2014 || c[i + 1] == '.' || c[i + 1] == ',' || c[i + 1] == '!' ||
                                             c[i + 1] == '?' || c[i + 1] == ')' || c[i + 1] == 0x201D);
            if (!more) brk = l.g.size();
        }
    }
    for (auto &g : l.g)
        if (g.cp != ' ') l.w = std::max(l.w, g.x + text.get(g.cp, px, 0).adv * k);
    l.lines = c.empty() ? 0 : (int)roundf(y / pitch) + 1;
    l.h = l.lines * pitch;
    return l;
}

static const SDL_Color WHITE = {255, 255, 255, 255}, BLACK = {0, 0, 0, 255}, GOLD = {226, 200, 130, 255},
                       GREY = {150, 150, 158, 255};

// shown(i) = how far letter i has appeared, 0..1
inline void put(const Laid &l, float x, float y, SDL_Color c = WHITE, float outline = 1.6f, float alpha = 1,
                const std::function<float(int)> &shown = nullptr) {
    int px = std::max(1, (int)roundf(l.size * S)), o = (int)(outline * S * 64);
    float base = l.size * 0.86f;
    for (int pass = o ? 0 : 1; pass < 2; pass++) {
        SDL_Color k = pass ? c : BLACK;
        for (size_t i = 0; i < l.g.size(); i++) {
            if (l.g[i].cp == ' ' || l.g[i].cp == 0x3000) continue;
            float a = alpha * (shown ? shown((int)i) : 1);
            if (a <= 0) continue;
            const Glyph g = text.get(l.g[i].cp, px, pass ? 0 : o);
            if (!g.src.w) continue;
            SDL_FRect d = {roundf((x + l.g[i].x) * S) + g.ox, roundf((y + l.g[i].y + base) * S) + g.oy, (float)g.src.w,
                           (float)g.src.h};
            SDL_SetTextureColorMod(text.atlas, k.r, k.g, k.b);
            SDL_SetTextureAlphaMod(text.atlas, (Uint8)(clampf(a, 0, 1) * k.a));
            SDL_RenderCopyF(R, text.atlas, &g.src, &d);
        }
    }
}

// align: 0 left, 1 centre, 2 right of x
inline float say(const string &s, float x, float y, float size, SDL_Color c = WHITE, int align = 0, float outline = 1.6f,
                 float alpha = 1) {
    Laid l = lay(s, size);
    put(l, x - l.w * align / 2, y, c, outline, alpha);
    return l.w;
}

// Text that must fit a width: smaller letters first, then cut with "...".
inline void say_fit(const string &s, float x, float y, float size, float maxw, SDL_Color c = WHITE, float outline = 1.6f) {
    float w = lay(s, size).w;
    if (w > maxw) size = std::max(size * 0.74f, size * maxw / w * 0.99f);
    string t = s;
    while (t.size() > 1 && lay(t == s ? t : t + "...", size).w > maxw) {
        do t.pop_back(); while (t.size() && ((u8c)t.back() & 0xC0) == 0x80);
        if (t.size() && (u8c)t.back() >= 0xC0) t.pop_back();
    }
    say(t == s ? t : t + "...", x, y, size, c, 0, outline);
}
