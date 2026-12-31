// The opening movie (MPEG-1, decoded by pl_mpeg). A worker decodes a little ahead: one picture takes the console most of the
// time that it is shown, and some take several times as long.
#pragma once
#include "sound.h"
#include "pl_mpeg.h"

struct Movie {
    struct Pic {
        double time = 0;
        vector<u8c> y, cb, cr;
        int wy = 0, wc = 0;
    };
    static const size_t AHEAD = 12;   // pictures

    plm_t *p = nullptr;
    SDL_Texture *t = nullptr;
    SDL_AudioStream *as = nullptr;
    Job job;
    std::mutex m;                     // guards everything below and the sound stream
    std::condition_variable cv;
    std::deque<Pic> ready, spare;
    double now = 0, fed = 0, shown = 0;   // seconds: clock / sound handed over / time of the last picture
    bool video_end = false, audio_end = false, stop = false;
    int rate = 0;
    bool exact = false;               // tests with their own clock: wait for the worker

    static void pull(void *me, Uint8 *out, int n) {
        Movie *v = (Movie *)me;
        std::lock_guard<std::mutex> l(v->m);
        int got = v->as ? SDL_AudioStreamGet(v->as, out, n) : 0;
        if (got < 0) got = 0;
        memset(out + got, 0, n - got);
        int16_t *s = (int16_t *)out;
        float k = sound.master * sound.music;
        for (int i = 0; i < got / 2; i++) s[i] = (int16_t)(s[i] * k);
    }

    void work() {
        std::unique_lock<std::mutex> l(m);
        while (!stop) {
            if (as && !audio_end && fed < now + 0.7) {
                l.unlock();
                plm_samples_t *s = plm_decode_audio(p);
                l.lock();
                if (!s) audio_end = true;
                else {
                    SDL_AudioStreamPut(as, s->interleaved, s->count * 2 * sizeof(float));
                    fed = s->time + (double)s->count / rate;
                }
            } else if (!video_end && ready.size() < AHEAD) {
                Pic c;
                if (!spare.empty()) c = std::move(spare.back()), spare.pop_back();
                l.unlock();
                plm_frame_t *f = plm_decode_video(p);
                if (f) {
                    c.time = f->time, c.wy = f->y.width, c.wc = f->cb.width;
                    c.y.assign(f->y.data, f->y.data + f->y.width * f->y.height);
                    c.cb.assign(f->cb.data, f->cb.data + f->cb.width * f->cb.height);
                    c.cr.assign(f->cr.data, f->cr.data + f->cr.width * f->cr.height);
                }
                l.lock();
                if (f) ready.push_back(std::move(c));
                else video_end = true;
                cv.notify_all();
            } else cv.wait(l);
        }
    }

    bool open(const string &path) {
        p = plm_create_with_filename((ROM + path).c_str());
        if (!p || !plm_get_width(p)) return false;
        t = SDL_CreateTexture(R, SDL_PIXELFORMAT_IYUV, SDL_TEXTUREACCESS_STREAMING, plm_get_width(p), plm_get_height(p));
        if (!t) return false;
        rate = plm_get_samplerate(p);
        int f, c;
        Uint16 af;
        if (sound.on && rate && Mix_QuerySpec(&f, &af, &c)) as = SDL_NewAudioStream(AUDIO_F32SYS, 2, rate, AUDIO_S16SYS, c, f);
        if (!as) plm_set_audio_enabled(p, 0);
#ifdef __SWITCH__
        appletSetCpuBoostMode(ApmCpuBoostMode_FastLoad);
#endif
        if (!job.start([this] { work(); })) return false;
        {
            std::unique_lock<std::mutex> l(m);
            cv.wait(l, [this] { return video_end || ready.size() >= AHEAD; });
        }
        if (as) Mix_HookMusic(pull, this);
        return true;
    }

    // Brings the picture up to time `time` (seconds since the start); false when the movie is over.
    bool advance(double time) {
        Pic c;
        bool over;
        {
            std::unique_lock<std::mutex> l(m);
            now = time;
            for (;;) {
                while (!ready.empty() && ready.front().time <= now) {
                    if (c.wy) spare.push_back(std::move(c));
                    c = std::move(ready.front());
                    ready.pop_front();
                }
                cv.notify_all();
                if (!exact || video_end || !ready.empty()) break;
                cv.wait(l);
            }
            if (c.wy) shown = c.time;
            over = video_end && ready.empty() && now > shown + 0.1;
        }
        if (c.wy) {
            SDL_UpdateYUVTexture(t, nullptr, c.y.data(), c.wy, c.cb.data(), c.wc, c.cr.data(), c.wc);
            std::lock_guard<std::mutex> l(m);
            spare.push_back(std::move(c));
        }
        return !over;
    }

    void draw() {
        SDL_FRect d = place(0, 0, W, H);
        SDL_RenderCopyF(R, t, nullptr, &d);
    }

    ~Movie() {
        {
            std::lock_guard<std::mutex> l(m);
            stop = true;
            cv.notify_all();
        }
        job.join();
#ifdef __SWITCH__
        appletSetCpuBoostMode(ApmCpuBoostMode_Normal);
#endif
        if (as) {
            Mix_HookMusic(nullptr, nullptr);
            SDL_FreeAudioStream(as);
        }
        if (t) SDL_DestroyTexture(t);
        if (p) plm_destroy(p);
    }
};
