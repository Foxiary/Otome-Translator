// Music, voices and effects.
#pragma once
#include "gfx.h"

struct Sound {
    enum { VOICE, SE, ESE, CHANNELS };
    float master = 1, music = 1, effect = 1, ambient = 1, voice = 1;   // from the settings, 0..1
    Mix_Music *mus = nullptr;
    string bgm_path;   // what should be playing
    int bgm_fade = 0;
    bool bgm_changed = false;
    Mix_Chunk *chunk[CHANNELS] = {};
    float gain[CHANNELS] = {1, 1, 1};
    bool on = false;

    bool init() {
        Mix_Init(MIX_INIT_OGG | MIX_INIT_MP3);
        on = Mix_OpenAudio(48000, AUDIO_S16SYS, 2, 1024) == 0;
        if (!on) printf("audio: %s\n", Mix_GetError());
        else Mix_AllocateChannels(CHANNELS);
        return on;
    }

    void volumes() {
        if (!on) return;
        Mix_VolumeMusic((int)(MIX_MAX_VOLUME * master * music));
        float v[CHANNELS] = {voice, effect, ambient};
        for (int i = 0; i < CHANNELS; i++) Mix_Volume(i, (int)(MIX_MAX_VOLUME * clampf(master * v[i] * gain[i], 0, 1)));
    }

    void bgm(const string &p, int fade) {
        if (p == bgm_path) return;   // the same piece goes on playing
        bgm_path = p, bgm_fade = fade, bgm_changed = true;
        if (on && Mix_PlayingMusic()) Mix_FadeOutMusic(std::max(50, p.empty() ? fade : std::min(fade, 700)));
    }

    void update() {   // every frame
        if (!on || !bgm_changed || Mix_PlayingMusic()) return;
        bgm_changed = false;
        if (mus) Mix_FreeMusic(mus), mus = nullptr;
        if (bgm_path.empty()) return;
        mus = Mix_LoadMUS((ROM + bgm_path).c_str());
        if (!mus) printf("music %s: %s\n", bgm_path.c_str(), Mix_GetError());
        else Mix_FadeInMusic(mus, -1, std::min(bgm_fade, 700));
        volumes();
    }

    // loops: how often it plays, 0 = until it is stopped
    void play(int ch, const string &p, int fade = 0, float vol = 1, int loops = 1) {
        if (!on) return;
        if (p.empty()) { stop(ch, fade); return; }
        Mix_HaltChannel(ch);
        if (chunk[ch]) Mix_FreeChunk(chunk[ch]);
        chunk[ch] = loader.snd(p);
        if (!chunk[ch]) return;
        gain[ch] = vol;
        volumes();
        if (fade) Mix_FadeInChannel(ch, chunk[ch], loops - 1, fade);
        else Mix_PlayChannel(ch, chunk[ch], loops - 1);
    }
    void stop(int ch, int fade = 0) {
        if (!on) return;
        if (fade && Mix_Playing(ch)) Mix_FadeOutChannel(ch, fade);
        else Mix_HaltChannel(ch);
    }
    bool playing(int ch) { return on && Mix_Playing(ch) && Mix_FadingChannel(ch) != MIX_FADING_OUT; }
    void silence(int fade) {
        bgm("", fade);
        for (int i = 0; i < CHANNELS; i++) stop(i, fade);
    }
};
inline Sound sound;
