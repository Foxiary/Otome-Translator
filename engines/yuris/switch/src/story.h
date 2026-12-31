// The converted story (romfs/story.txt, romfs/lists.txt) and everything that is remembered between plays.
#pragma once
#include "base.h"

enum OpCode {
    OP_F, OP_LABEL, OP_T, OP_V, OP_BG, OP_EV, OP_ST, OP_SHAKE, OP_CAM, OP_CAMMOVE, OP_CAMGO, OP_CAMWAIT, OP_SE, OP_ESE,
    OP_BGM, OP_FACE, OP_W, OP_C, OP_SET, OP_ADD, OP_GO, OP_IF, OP_SEL, OP_SCENE, OP_SCENEEND, OP_ENDING, OP_TIP, OP_INPUT,
    OP_MOVIE, OP_TITLE, OP_SKIPOFF, OP_COUNT
};
static const char *OP_NAMES[OP_COUNT] = {
    "F", "LABEL", "T", "V", "BG", "EV", "ST", "SHAKE", "CAM", "CAMMOVE", "CAMGO", "CAMWAIT", "SE", "ESE",
    "BGM", "FACE", "W", "C", "SET", "ADD", "GO", "IF", "SEL", "SCENE", "SCENEEND", "ENDING", "TIP", "INPUT",
    "MOVIE", "TITLE", "SKIPOFF"};

struct Op {
    OpCode code;
    vector<string> a;
    const string &s(size_t i) const { static const string none; return i < a.size() ? a[i] : none; }
    int n(size_t i, int d = 0) const { return s(i).empty() || s(i) == "-" ? d : atoi(s(i).c_str()); }
};

struct Script {
    vector<Op> ops;
    vector<uint32_t> key;   // for texts and choices: a number that stays the same when other lines change
    std::unordered_map<string, int> labels;
    struct Cg { string thumb; vector<std::pair<string, string>> pics; };   // name, path
    struct Scene { int page; string label, title; };
    vector<Cg> cgs;
    vector<Scene> scenes;
    vector<std::pair<string, string>> endings, tips;
    string title_bgm;

    bool load() {
        std::unordered_map<string, int> code;
        for (int i = 0; i < OP_COUNT; i++) code[OP_NAMES[i]] = i;
        string file;
        std::unordered_map<uint32_t, int> seen;
        for (auto &l : split(read_file(ROM + "story.txt"), '\n')) {
            if (l.empty()) continue;
            vector<string> f = split(l, '\t');
            auto c = code.find(f[0]);
            if (c == code.end()) { printf("unknown operation %s\n", f[0].c_str()); return false; }
            f.erase(f.begin());
            Op o{(OpCode)c->second, f};
            if (o.code == OP_LABEL) labels[o.s(0)] = (int)ops.size();
            if (o.code == OP_F) file = o.s(0), labels["file:" + file] = (int)ops.size();
            uint32_t k = 0;
            if (o.code == OP_T || o.code == OP_SEL) {
                k = fnv(file + "\n" + l);
                k = fnv(std::to_string(seen[k]++), k);
            }
            key.push_back(k);
            ops.push_back(o);
        }
        for (auto &l : split(read_file(ROM + "lists.txt"), '\n')) {
            vector<string> f = split(l, '\t');
            if (f[0] == "CG") {
                Cg c{f[1], {}};
                for (size_t i = 2; i + 1 < f.size(); i += 2) c.pics.push_back({f[i], f[i + 1]});
                cgs.push_back(c);
            } else if (f[0] == "SCENE") scenes.push_back({atoi(f[1].c_str()), f[2], f[3]});
            else if (f[0] == "ENDING") endings.push_back({f[1], f[2]});
            else if (f[0] == "TIP") tips.push_back({f[1], f[2]});
            else if (f[0] == "TITLEBGM") title_bgm = f.size() > 1 ? f[1] : "";
        }
        return !ops.empty();
    }

    // A place in the story as "label + distance", so that saves survive small changes of the text.
    std::pair<string, int> where(int pc) const {
        for (int i = pc; i >= 0; i--) {
            if (ops[i].code == OP_LABEL) return {ops[i].s(0), pc - i};
            if (ops[i].code == OP_F) return {"file:" + ops[i].s(0), pc - i};
        }
        return {"", pc};
    }
    int find(const string &label, int off = 0) const {
        auto i = labels.find(label);
        return i == labels.end() ? -1 : std::min(i->second + off, (int)ops.size() - 1);
    }
};
inline Script script;

struct Settings {
    int text_speed = 7, auto_speed = 5;                                     // 1..10
    int master = 10, music = 6, effect = 7, ambient = 7, voice = 10;        // 0..10
    int skip_unread = 0, auto_voice = 1, read_colour = 1, cut_voice = 1;
    vector<std::pair<const char *, int *>> all() {
        return {{"text_speed", &text_speed}, {"auto_speed", &auto_speed}, {"master", &master}, {"music", &music},
                {"effect", &effect}, {"ambient", &ambient}, {"voice", &voice}, {"skip_unread", &skip_unread},
                {"auto_voice", &auto_voice}, {"read_colour", &read_colour}, {"cut_voice", &cut_voice}};
    }
};

struct System {   // shared by all saves
    Settings cfg;
    std::map<int, int> G;
    std::set<string> seen;   // "cg:name", "scene:label", "end:id", "tip:n"
    std::unordered_set<uint32_t> read;
    string names[3];         // the player's own names, for the scene list
    int page = 0;
    bool dirty = false;

    void load() {
        for (auto &l : split(read_file(SAVE + "system.txt"), '\n')) {
            vector<string> f = split(l, '\t');
            if (f.size() < 2) continue;
            if (f[0] == "G" && f.size() > 2) G[atoi(f[1].c_str())] = atoi(f[2].c_str());
            else if (f[0] == "seen") seen.insert(f[1]);
            else if (f[0] == "name" && f.size() > 2) names[std::max(0, std::min(2, atoi(f[1].c_str())))] = f[2];
            else if (f[0] == "page") page = std::max(0, std::min(9, atoi(f[1].c_str())));
            else
                for (auto &c : cfg.all())
                    if (f[0] == c.first) *c.second = std::max(0, std::min(10, atoi(f[1].c_str())));
        }
        cfg.text_speed = std::max(1, cfg.text_speed), cfg.auto_speed = std::max(1, cfg.auto_speed);
        string r = read_file(SAVE + "read.bin");
        for (size_t i = 0; i + 4 <= r.size(); i += 4) {
            uint32_t v;
            memcpy(&v, &r[i], 4);
            read.insert(v);
        }
    }
    void save() {
        string s;
        for (auto &c : cfg.all()) s += string(c.first) + "\t" + std::to_string(*c.second) + "\n";
        s += "page\t" + std::to_string(page) + "\n";
        for (auto &g : G) s += fmt("G\t%d\t%d\n", g.first, g.second);
        for (int i = 0; i < 3; i++) s += fmt("name\t%d\t", i) + names[i] + "\n";
        for (auto &x : seen) s += "seen\t" + x + "\n";
        write_file(SAVE + "system.txt", s);
        string r;
        for (uint32_t v : read) r.append((const char *)&v, 4);
        write_file(SAVE + "read.bin", r);
        dirty = false;
    }
    void mark(const string &k) { if (seen.insert(k).second) dirty = true; }
    bool has(const string &k) const { return seen.count(k) > 0; }
};
inline System sys;

struct Sprite {
    string who, path;
    float x = 0;
    int z = 200;
    string old;             // what was there before the change that is fading
    float oldx = 0;
    double t0 = -1e9;       // start of the fade
    int ms = 0;
    double shake = -1e9;    // start of a shake
    int amp = 0, period = 1, count = 0;
    char axis = 'x';
};

struct LogLine { string who, text, voice; };

struct State {   // one play
    int pc = 0;
    std::map<int, int> L;
    string S[3] = {"Tachiki", "Karen", "Karen"};
    string bg;
    float camx = 0, camy = 0;
    vector<Sprite> sp;
    string bgm, ese;
    int ese_vol = 256;
    bool replay = false;
    vector<string> choices;   // the state at each choice so far, for "previous choice"
    std::deque<LogLine> log;

    string pack(bool whole) const {
        auto w = script.where(pc);
        string s = fmt("pc\t%s\t%d\t%u\n", w.first.c_str(), w.second, script.key[pc]);
        for (auto &l : L) s += fmt("L\t%d\t%d\n", l.first, l.second);
        for (int i = 0; i < 3; i++) s += fmt("S\t%d\t", i) + S[i] + "\n";
        s += "bg\t" + bg + fmt("\t%d\t%d\n", (int)camx, (int)camy);
        for (auto &p : sp)
            if (!p.path.empty()) s += "sp\t" + p.who + "\t" + p.path + fmt("\t%d\t%d\n", (int)p.x, p.z);
        s += "bgm\t" + bgm + "\nese\t" + ese + fmt("\t%d\n", ese_vol);
        if (whole) {
            for (size_t i = choices.size() > 30 ? choices.size() - 30 : 0; i < choices.size(); i++)
                s += fmt("choice\t%d\n", (int)choices[i].size()) + choices[i];
            for (auto &l : log) s += "log\t" + l.who + "\t" + l.text + "\t" + l.voice + "\n";
        }
        return s;
    }

    bool unpack(const string &s) {
        bool ok = false;
        L.clear(), sp.clear();
        for (size_t i = 0; i < s.size();) {
            size_t e = s.find('\n', i);
            if (e == string::npos) e = s.size();
            vector<string> f = split(s.substr(i, e - i), '\t');
            i = e + 1;
            f.resize(std::max<size_t>(f.size(), 6));
            auto n = [&](int k) { return atoi(f[k].c_str()); };
            if (f[0] == "pc") {
                pc = script.find(f[1], n(2));
                ok = pc >= 0;
                uint32_t k = strtoul(f[3].c_str(), nullptr, 10);
                if (ok && k && script.key[pc] != k)   // the text moved a little: look round the old place
                    for (int d = 1; d < 400; d++) {
                        if (pc + d < (int)script.key.size() && script.key[pc + d] == k) { pc += d; break; }
                        if (pc - d >= 0 && script.key[pc - d] == k) { pc -= d; break; }
                    }
            } else if (f[0] == "L") L[n(1)] = n(2);
            else if (f[0] == "S" && n(1) >= 0 && n(1) < 3) S[n(1)] = f[2];
            else if (f[0] == "bg") bg = f[1], camx = n(2), camy = n(3);
            else if (f[0] == "sp") {
                Sprite p;
                p.who = f[1], p.path = f[2], p.x = n(3), p.z = n(4);
                sp.push_back(p);
            } else if (f[0] == "bgm") bgm = f[1];
            else if (f[0] == "ese") ese = f[1], ese_vol = n(2);
            else if (f[0] == "choice") {
                size_t len = std::min<size_t>(n(1), s.size() - std::min(i, s.size()));
                choices.push_back(s.substr(std::min(i, s.size()), len));
                i += len;
            } else if (f[0] == "log") log.push_back({f[1], f[2], f[3]});
        }
        return ok;
    }
};
