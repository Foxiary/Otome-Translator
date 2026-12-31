# -*- coding: utf-8 -*-
"""convert.py - turn an installed Monochrome Wizard (YU-RIS, Windows) into the data folder of the Switch port.

    python -X utf8 convert.py --game "D:/Apps/monochrome wizard" --map char_map_v8.json --widths VNMinchoP.widths.json
                              --latin Newsreader.ttf --japanese SourceHanSerifCN-Regular.otf --out romfs

The game folder is only read. The output is what the port's engine (src/main.cpp) opens as romfs:/ :

    story.txt   the whole story as one list of operations, one per line, fields separated by tabs
    lists.txt   gallery, scene, ending and glossary lists
    s/ i/ v/ a/ system pictures, story pictures, voices, other sounds (file names are plain ASCII numbers)
    latin.ttf, cjk.otf, op.mpg

The story text is decoded back from the patch's stand-in characters to real Unicode, and the line breaks that the patch
put in for the Windows engine's fixed grid are taken out again: the port wraps by itself. A break that is not explained by
the width of the row (a verse, a letter) is kept.
"""
import argparse
import glob
import io
import json
import os
import re
import shutil
import sys
import threading
import wave

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'tools'))
import ypf    # noqa: E402
import ystb   # noqa: E402

PAC = 'ゲームデータ/pac'
WHO = {'ウィリアム': 'WIL', 'レオ': 'REO', 'アメリア': 'AME', 'バルド': 'BAL', 'トーマス': 'TOM'}
MACROS = {'PM': '0', 'PL': '-200', 'PR': '200'}
PLAYER = {'立木': '{101}', '花恋': '{102}', 'カレン': '{103}'}
# rows the Windows engine can hold (px); a break in a row that still had room for the next word was typed on purpose
ROW = 759


class Problem(Exception):
    pass


class Text:
    """stand-in characters -> Unicode"""

    def __init__(self, map_path, widths_path):
        with open(map_path, encoding='utf-8') as f:
            self.back = {v: k for k, v in json.load(f).items()}
        with open(widths_path, encoding='utf-8') as f:
            w = json.load(f)
        self.widths = w
        self.marker = '侖'
        wide = ''.join(chr(c) for c in range(0xFF01, 0xFF5F))
        self.back.update({c: chr(ord(c) - 0xFEE0) for c in wide if c not in self.back})
        self.back.update({'　': ' ', '―': '—', '≪': '«', '≫': '»', '・': '·', '〜': '~', 'ー': '—', '「': '“', '」': '”'})
        self.unknown = {}

    def decode(self, s):
        s = s.replace(self.marker, '')
        s = re.sub(r'\\TXSG\((\d+)\)', r'{\1}', s)
        return ''.join(self.back.get(c, c) for c in s)

    def story(self, raw):
        """A story text: breaks made for the fixed grid go, typed ones stay."""
        rows = [self.decode(r).strip() for r in re.split(r'\\[rR]', raw)]
        rows = [r for r in rows if r]
        out = ''
        for i, r in enumerate(rows):
            if not i:
                out = r
                continue
            last = rows[i - 1]
            room = ROW - self.px(last) - self.px(' ' + r.split(' ')[0])
            out += ('\\n' if room > 110 else ' ') + r
        out = re.sub(r'——+', '——', out)
        return re.sub(r' {2,}', ' ', out)

    def px(self, s):
        return 0.46 * 24 * len(s)


def number(s, default):
    s = s.strip().strip('"')
    try:
        return int(s)
    except ValueError:
        return default


def split_args(s):
    """The arguments of a command: commas outside quotes."""
    out, cur, quoted, depth = [], '', False, 0
    for c in s:
        if c == '"':
            quoted = not quoted
        elif not quoted and c == '(':
            depth += 1
        elif not quoted and c == ')':
            depth -= 1
        if c == ',' and not quoted and depth == 0:
            out.append(cur.strip())
            cur = ''
        else:
            cur += c
    out.append(cur.strip())
    return out


LONG = 300   # seconds


def small_wav(data):
    """Some effects are 96 kHz / 24 bit, one of them 100 MB long: 48 kHz / 16 bit is what the console plays."""
    with wave.open(io.BytesIO(data)) as w:
        ch, width, rate, n = w.getparams()[:4]
        raw = w.readframes(n)
    if width == 2 and rate == 48000 and n > LONG * rate:
        # one steady background noise, 9 minutes and 100 MB: a shorter piece whose end fades into its start
        a = np.frombuffer(raw, '<i2').reshape(-1, ch).astype(np.float32)
        head, size, lap = 5 * rate, 90 * rate, 2 * rate
        k = np.linspace(0, 1, lap, dtype=np.float32)[:, None]
        b = a[head:head + size].copy()
        b[-lap:] = b[-lap:] * np.sqrt(1 - k) + a[head - lap:head] * np.sqrt(k)
        out = io.BytesIO()
        with wave.open(out, 'wb') as w:
            w.setparams((ch, 2, rate, 0, 'NONE', ''))
            w.writeframes(np.clip(np.rint(b), -32768, 32767).astype('<i2').tobytes())
        return out.getvalue()
    if width == 2 and rate <= 48000:
        return data
    if width != 3 or rate not in (48000, 96000):
        raise Problem('sound with %d Hz and %d bytes per sample' % (rate, width))
    b = np.frombuffer(raw, np.uint8).reshape(-1, 3)
    a = (b[:, 0].astype(np.int32) << 8 | b[:, 1].astype(np.int32) << 16 | b[:, 2].astype(np.int32) << 24) >> 8
    a = a.reshape(-1, ch).astype(np.float32) / 256
    if rate == 96000:   # low-pass, then every second sample
        k = np.arange(-31, 32)
        f = np.sinc(k * 0.46) * np.hamming(63)
        f = (f / f.sum()).astype(np.float32)
        a = np.stack([np.convolve(a[:, c], f, 'same')[::2] for c in range(ch)], 1)
    out = io.BytesIO()
    with wave.open(out, 'wb') as w:
        w.setparams((ch, 2, 48000, 0, 'NONE', ''))
        w.writeframes(np.clip(np.rint(a), -32768, 32767).astype('<i2').tobytes())
    return out.getvalue()


class Assets:
    """Game files by the name the scripts use, copied once under a short ASCII name."""

    def __init__(self, out):
        self.out = out
        self.index = {}
        self.used = {}
        self.shortened = set()   # sounds that must be repeated because only a piece is kept
        self.count = {}

    def add(self, arc):
        for e in arc.entries:
            p = e.name.replace('\\', '/')
            self.index[os.path.splitext(p)[0].lower()] = (arc, e)

    def find(self, name):
        return self.index.get(name.replace('\\', '/').lower())

    def take(self, name, kind):
        """The port's path of game file `name` (no extension), or None when the game does not have it."""
        hit = self.find(name)
        if hit is None:
            return None
        arc, e = hit
        if e.name not in self.used:
            n = self.count[kind] = self.count.get(kind, 0) + 1
            path = '%s/%05d%s' % (kind, n, os.path.splitext(e.name)[1].lower())
            self.used[e.name] = path
            self.write(path, arc.read(e))
        return self.used[e.name]

    def write(self, path, data):
        dst = os.path.join(self.out, path)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        if path.endswith('.wav'):
            small = small_wav(data)
            if len(small) < len(data) / 4:
                self.shortened.add(path)
            data = small
        if os.path.exists(dst) and os.path.getsize(dst) == len(data):
            return
        with open(dst, 'wb') as f:
            f.write(data)


class Story:
    def __init__(self, assets, text, names, st_folders, face_defs, voice_defs, tips, gallery):
        self.a, self.t, self.names, self.gallery = assets, text, names, gallery
        self.st_folders, self.face_defs, self.voice_defs, self.tips = st_folders, face_defs, voice_defs, tips
        self.ops, self.labels, self.missing, self.unknown = [], set(), {}, {}
        self.z = self.selgo = None
        self.shake = None

    def op(self, *f):
        f = [str(x) for x in f]
        if any('\t' in x or '\n' in x for x in f):
            raise Problem('a field holds a tab or a line break: %r' % (f,))
        self.ops.append('\t'.join(f))

    def miss(self, kind, name, where):
        self.missing.setdefault((kind, name), where)

    # ---- pictures and sounds
    def picture(self, folder, name, where):
        low = name.lower()
        p = self.a.take('cg/%s/%s' % (folder, name), 'i')
        if p:
            return p
        if low in ('black', 'white'):
            return '#' + low
        for other in ('bg', 'ev'):
            p = self.a.take('cg/%s/%s' % (other, name), 'i')
            if p:
                return p
        self.miss(folder, name, where)
        return ''

    def standing(self, name, where):
        for head, folder in self.st_folders:
            if name.startswith(head):
                p = self.a.take('cg/stand/%s%s' % (folder, name), 'i')
                if p:
                    return p
        p = self.a.take('cg/stand/' + name, 'i')
        if not p:
            self.miss('stand', name, where)
        return p or ''

    def voice(self, name, where):
        for head, folder in self.voice_defs:
            if name.startswith(head):
                p = self.a.take('voice/%s%s' % (folder, name), 'v')
                if p:
                    return p
        tail = '/' + name.lower()
        for k in self.a.index:
            if k.startswith('voice/') and k.endswith(tail):
                return self.a.take(k, 'v')
        self.miss('voice', name, where)
        return ''

    def sound(self, folder, name, where):
        p = self.a.take('%s/%s' % (folder, name), 'a')
        if not p:
            self.miss(folder, name, where)
        return p or ''

    def rule(self, s):
        s = s.strip().strip('"')
        return (self.a.take('cg/tr/' + s, 'i') or '') if s and not s.isdigit() else ''

    # ---- lines
    def file(self, name, src):
        src = re.sub(r'/\*.*?\*/', '', src, flags=re.S)
        self.op('F', name)
        for no, line in enumerate(src.splitlines(), 1):
            where = '%s:%d' % (name, no)
            s = line.strip()
            if not s or s.startswith('//'):
                continue
            if s.startswith('#'):
                lab = s[1:].split('//')[0].strip()
                if lab in self.labels:
                    raise Problem('%s: label %s is defined twice' % (where, lab))
                self.labels.add(lab)
                self.op('LABEL', lab)
            elif re.match(r'\\(?!TXSG|r|R(?!P\.))', s):
                self.command(s, where)
            else:
                self.say(s)

    def say(self, s):
        m = re.match(r'^([^「（]{1,14})([「（])(.*)$', s)
        if m and m.group(1) in self.names:
            key, body = m.group(1), m.group(3)
            if body and body[-1] in '」）':
                body = body[:-1]
            body = self.t.story(body)
            if m.group(2) == '（':
                body = '(' + body + ')'
            self.op('T', self.names[key], body)
        else:
            self.op('T', '', self.t.story(s))

    def command(self, s, where):
        m = re.match(r'\\([^\s(/]+)\s*(?:\((.*)\))?', s)
        body = s
        if '(' in s:   # cut a // comment that follows the closing bracket
            depth = quoted = 0
            for i, c in enumerate(s):
                if c == '"':
                    quoted ^= 1
                elif not quoted and c == '(':
                    depth += 1
                elif not quoted and c == ')':
                    depth -= 1
                    if not depth:
                        body = s[:i + 1]
                        break
            m = re.match(r'\\([^\s(/]+)\s*\((.*)\)$', body)
        if not m:
            raise Problem('%s: cannot read %r' % (where, s))
        name = m.group(1)
        a = split_args(m.group(2)) if m.lastindex and m.lastindex >= 2 and m.group(2) is not None else []
        a = [MACROS.get(x[1:], x) if x.startswith('\\') else x for x in a]
        g = lambda i, d='': a[i].strip().strip('"') if i < len(a) and a[i].strip() else d   # noqa: E731
        n = lambda i, d: number(g(i), d)                                                   # noqa: E731

        if name == 'VO':
            self.op('V', self.voice(g(0), where) if g(0) else '')
        elif name in ('BG', 'EV'):
            seen = g(0) if g(0) in self.gallery else ''   # most gallery pictures are shown with \BG
            self.op(name, self.picture(name.lower(), g(0), where), n(2, 750 if name == 'BG' else 800),
                    self.rule(a[3]) if len(a) > 3 else '', seen)
        elif name in WHO:
            self.op('ST', WHO[name], self.standing(g(0), where) if g(0) else '', n(1, 250), g(2, '-'),
                    self.z if self.z is not None else '-')
            self.z = None
            if self.shake:
                self.op('SHAKE', WHO[name], *self.shake)
                self.shake = None
        elif name == 'SP.ZZ':
            self.z = n(0, 200)
        elif name == 'SP.CLX':
            self.shake = ('x', n(0, 0), n(1, 0), n(2, 1))
        elif name in ('CM.CLX', 'CM.CLY'):
            self.op('SHAKE', '*', name[-1].lower(), n(0, 0), n(1, 0), n(2, 1))
        elif name == 'EV.CMXYZ':
            self.op('CAM', n(0, 0), n(1, 0))
        elif name == 'CM.SXYZ':
            self.op('CAMMOVE', n(0, 0), n(1, 0), n(3, 0))
        elif name == 'CM.GO':
            self.op('CAMGO')
        elif name == 'CM.WA':
            self.op('CAMWAIT')
        elif name in ('SE', 'ESE'):
            f = self.sound('se', g(0), where) if g(0) else ''
            self.op(name, f, n(1, 0), n(2, 256), 0 if f in self.a.shortened else n(3, 1))
        elif name == 'BGM':
            if g(0).startswith('，'):   # the script's own slip: a full-width comma, so "stop" was read as a file name
                a = ['', g(0)[1:]]
            self.op('BGM', self.sound('bgm', g(0), where) if g(0) else '', n(1, 1000))
        elif name == 'FACE':
            f = ''
            if g(0):
                f = next((self.a.take('cg/face/%s%s' % (d, g(0)), 'i') for h, d in self.face_defs if g(0).startswith(h)), None)
                if not f:
                    self.miss('face', g(0), where)
            self.op('FACE', f or '')
        elif name == 'WA':
            self.op('W', n(0, 0))
        elif name == 'c':
            self.op('C')
        elif name in ('L', 'G', 'L.P', 'G.P'):
            if len(a) == 1:    # \L(110) = 0
                v = re.search(r'\)\s*=\s*(-?\d+)', s)
                a.append(v.group(1))
            self.op('ADD' if name.endswith('.P') else 'SET', name[0], n(0, 0), n(1, 0))
        elif name == 'GO':
            self.op('GO', g(0))
        elif name in ('GO.IF', 'GO.L.IF', 'GO.G.IF', 'GO.SG.IF'):
            kind = {'GO.G.IF': 'G', 'GO.SG.IF': 'S'}.get(name, 'L')
            self.op('IF', kind, n(0, 0), g(1), g(2), g(3), g(4))
        elif name == 'SEL.GO':
            self.selgo = [x for x in a if x]
        elif name == 'SEL':
            t = [self.t.decode(re.sub(r'\\[rR]', ' ', x.strip().strip('"'))).strip() for x in a if x.strip()]
            if not self.selgo or len(self.selgo) != len(t):
                raise Problem('%s: %d choices, %s' % (where, len(t), self.selgo))
            self.op('SEL', *[y for pair in zip(self.selgo, t) for y in pair])
            self.selgo = None
        elif name == 'RP.SET':
            self.op('SCENE', g(0))
        elif name == 'RP.END':
            self.op('SCENEEND', g(0))
        elif name == 'END.SET':
            self.op('ENDING', g(0))
        elif name == 'TIPS.SET':
            t = self.t.decode(g(0))
            if t not in self.tips:
                self.miss('tips', t, where)
            else:
                self.op('TIP', self.tips.index(t))
        elif name == 'INPUT.G':
            self.op('INPUT', n(0, 0), g(2))
        elif name == 'MOVIE':
            self.op('MOVIE', n(1, 0))
        elif name in ('GO.TITLE', 'END', 'TITLE'):
            self.op('TITLE')
        elif name == 'SKIP.OFF':
            self.op('SKIPOFF')
        elif name == 'UI.RELOAD' or name.startswith(('LOGO.', 'SP.', 'FOUT', 'FIN')):
            pass
        else:
            self.unknown.setdefault(name, where)


def compiled(game):
    """{script number: [(command, {parameter: string or integer})]} of the compiled definition scripts."""
    arc = ypf.Ypf(os.path.join(game, PAC, 'ysbin.ypf'))
    blobs = {e.name: arc.read(e) for e in arc.entries}
    key = ystb.find_key(blobs.values())
    out = {}
    for name, data in blobs.items():
        m = re.search(r'yst(\d+)\.ybn$', name)
        if m and data[:4] == b'YSTB':
            y = ystb.Ystb(data, key)
            out[int(m.group(1))] = [(c, {p: y.string(i) if y.string(i) is not None else y.integer(i) for p, i in a.items()})
                                    for c, a in y.calls()]
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for x in ('game', 'map', 'widths', 'latin', 'japanese', 'out'):
        ap.add_argument('--' + x, required=True)
    ap.add_argument('--story-only', action='store_true', help='write story.txt and lists.txt, keep the files already there')
    o = ap.parse_args()
    pac = os.path.join(o.game, PAC)
    os.makedirs(o.out, exist_ok=True)
    text = Text(o.map, o.widths)
    calls = [c for _, cs in sorted(compiled(o.game).items()) for c in cs]
    P = lambda c: [a for n, a in calls if n == c]                                          # noqa: E731

    names = {}
    for a in P('es.CHAR.NAME'):
        names[a[33]] = PLAYER.get(a[33]) or text.decode(a.get(34) or a[33])
    st_folders = sorted(((a[33], a[35]) for a in P('es.SP.ST.FOLDER.DEF') if a.get(33) and a.get(35)), key=lambda x: -len(x[0]))
    print('names %d, sprite folders %d' % (len(names), len(st_folders)))

    script = ypf.Ypf(os.path.join(pac, 'script.ypf')).texts()
    src = '\n'.join(script.values())
    src = re.sub(r'^\s*//.*$', '', src, flags=re.M)
    if not st_folders:
        st_folders = sorted(re.findall(r'\\SP\.ST\.FOLDER\.DEF\("([^"]+)",,"([^"]+)"\)', src), key=lambda x: -len(x[0]))
        print('sprite folders from the script source: %d' % len(st_folders))
    faces = re.findall(r'\\FACE\.DEF\("([^"]+)",\s*"([^"]+)"', src)
    voices = sorted(re.findall(r'\\VO\.PATH\.STR\("([^"]+)"\)[^\n]*\n\s*\\VO\.PATH\.FOLDER\("([^"]+)"\)', src), key=lambda x: -len(x[0]))
    print('faces %d, voice folders %d' % (len(faces), len(voices)))

    tips, body = [], None
    for n, a in calls:
        if n == 'es.TIPS.TX.DEF.SET':
            body = a[33]
        elif n == 'es.TIPS.DEF.SET' and body is not None:
            tips.append((text.decode(a[33]), body))
            body = None

    assets = Assets(o.out)
    for arc in ('cg', 'cgsys', 'bgm', 'se', 'voice'):
        assets.add(ypf.Ypf(os.path.join(pac, arc + '.ypf')))
    print('game files: %d' % len(assets.index))

    st = Story(assets, text, names, st_folders, faces, voices, [t for t, _ in tips],
               {a[33] for a in P('es.CGMODE.CG.SET')})
    for name, s in sorted(ypf.Ypf(os.path.join(pac, 'scenario.ypf')).texts().items()):
        base = os.path.splitext(os.path.basename(name))[0]
        if base not in ('start', 'scenario_start'):
            st.file(base, s)
    used = {x for l in st.ops for x in jumps(l)}
    gone = sorted(x for x in used if x and x not in st.labels)
    with open(os.path.join(o.out, 'story.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(st.ops) + '\n')

    lists = []
    cgs = []
    for n, a in calls:
        if n == 'es.CGMODE.CG.SET':
            cgs.append(a[33])
        elif n == 'es.CGMODE.THUMB.SET':
            thumb = a[33]
        elif n == 'es.CGMODE.DEF.SET':
            pics = [(c, st.picture('ev', c, 'gallery')) for c in cgs]
            lists.append('\t'.join(['CG', assets.take('cg/thumb_cg/' + thumb, 'i') or ''] + [x for p in pics for x in p]))
            cgs = []
        elif n in ('es.RPMODE.LABEL.SET', 'es.ENDMODE.LABEL.SET'):
            label = a[33]
        elif n in ('es.RPMODE.NAME.SET', 'es.ENDMODE.NAME.SET'):
            title = text.decode(a[33])
        elif n == 'es.RPMODE.DEF.SET':
            lists.append('\t'.join(['SCENE', str(a[1]), label, title]))
        elif n == 'es.ENDMODE.DEF.SET':
            lists.append('\t'.join(['ENDING', label, title]))
    for t, b in tips:
        paras = [text.story(p) for p in re.split(r'\\N\s*\\N|∝∝', b)]
        paras = [re.sub(r'\s*∝\s*', ' ', p.replace('\\N', ' ')).strip() for p in paras]
        lists.append('\t'.join(['TIP', t, '\\n\\n'.join(paras)]))
    with open(os.path.join(o.out, 'lists.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write('\n'.join(lists) + '\n')

    # system pictures and sounds keep their names (those the port asks for are all ASCII)
    for k, (arc, e) in assets.index.items():
        p = e.name.replace('\\', '/')
        if p.startswith('cgsys/') and p.isascii():
            assets.write('s/' + p[len('cgsys/'):].lower(), arc.read(e))
    sysfiles = [k for k in assets.index if k.startswith(('se/sysse', 'sysse')) or k.startswith('bgm/')]
    title = assets.take('bgm/title', 'a')
    print('title music: %s; sounds: %s' % (title, [k for k in sysfiles if 'sysse' in k][:6]))
    with open(os.path.join(o.out, 'lists.txt'), 'a', encoding='utf-8', newline='\n') as f:
        f.write('TITLEBGM\t%s\n' % (title or ''))

    kana = [l for l in st.ops if l[:2] in ('T\t', 'SE') and l[:4] != 'SE\ta' and re.search('[぀-ヿ㐀-鿿]', re.sub(r'^T\t[^\t]*', '', l))
            and l.split('\t')[0] in ('T', 'SEL')]
    print('operations %d, text %d, labels %d' % (len(st.ops), sum(l.startswith('T\t') for l in st.ops), len(st.labels)))
    print('jumps to labels that do not exist: %s' % gone)
    print('commands not understood: %s' % st.unknown)
    print('files the game itself does not have: %d' % len(st.missing))
    for (kind, name), where in list(st.missing.items())[:60]:
        print('   %s %s (%s)' % (kind, name, where))
    print('texts that still hold Japanese: %d' % len(kana))
    for l in kana[:12]:
        print('   ', l[:120])

    if not o.story_only:
        shutil.copyfile(os.path.join(pac, 'op_movie.mpg'), os.path.join(o.out, 'op.mpg'))
    fonts(o, st.ops + lists)
    letter_button(o.out)
    return 1 if gone or st.unknown else 0


def jumps(l):
    f = l.split('\t')
    if f[0] == 'GO':
        return [f[1]]
    if f[0] == 'IF':
        return f[5:7]
    if f[0] == 'SEL':
        return f[1::2]
    return []


def fonts(o, lines):
    """The Latin font as it is, and the Japanese one cut down to the characters the Latin font lacks."""
    from fontTools import subset
    from fontTools.ttLib import TTFont
    shutil.copyfile(o.latin, os.path.join(o.out, 'latin.ttf'))
    have = set(TTFont(o.latin).getBestCmap())
    want = {ord(c) for l in lines for c in l} | {ord(c) for c in '♪♥★☆●○◆◇■□▲▼←→↑↓…―'}
    want |= set(range(0x3040, 0x30FF))
    need = sorted(c for c in want if c not in have and c > 0x20)
    opt = subset.Options()
    opt.layout_features = []
    opt.name_IDs = ['*']
    f = subset.load_font(o.japanese, opt)
    s = subset.Subsetter(opt)
    s.populate(unicodes=need)
    s.subset(f)
    subset.save_font(f, os.path.join(o.out, 'cjk.otf'), opt)
    lack = [chr(c) for c in need if c not in f.getBestCmap()]
    print('Japanese font: %d characters, in neither font: %s' % (len(need), lack))


def letter_button(out):
    """saveload/btn_pagea_*.png: the page button of the automatic and the quick save, which the game does not have.

    An A on the game's own page button. The button without a number comes from its ten pictures: where a number can stand, the
    colour is a plane laid through the pixels around it."""
    from PIL import Image, ImageDraw, ImageFont
    name = os.path.join(out, 's', 'saveload', 'btn_page%s_%s.png')
    font = ImageFont.truetype(os.path.join(out, 'latin.ttf'), 232)
    for state in ('off', 'on'):
        a = np.stack([np.asarray(Image.open(name % ('%02d' % i, state)).convert('RGBA')).astype(float) for i in range(1, 11)])
        pic = a.max(0)
        y, x = np.mgrid[0:34, 0:34]
        disc = np.hypot(x - 16.6, y - 16.6) < 11
        number = np.zeros((34, 34), bool)
        number[10:24, 6:28] = True
        around = np.zeros((34, 34), bool)
        around[8:26, 5:29] = True
        around &= disc & ~number
        plane = np.linalg.lstsq(np.c_[x[around], y[around], np.ones(around.sum())], pic[around][:, :3], rcond=None)[0]
        put = number & disc
        pic[put, :3] = np.c_[x[put], y[put], np.ones(put.sum())] @ plane
        ink = tuple(int(v) for v in a[:, 10:24, 8:26, :3].min((0, 1, 2))) + (255,)
        mask = Image.new('L', (34 * 16, 34 * 16), 0)
        ImageDraw.Draw(mask).text((269, 346), 'A', 255, font=font, anchor='ms', stroke_width=5)
        button = Image.fromarray(pic.round().clip(0, 255).astype('uint8'), 'RGBA')
        Image.composite(Image.new('RGBA', (34, 34), ink), button, mask.resize((34, 34), Image.LANCZOS)).save(name % ('a', state))


if __name__ == '__main__':
    result = []
    sys.setrecursionlimit(100000)
    threading.stack_size(200 * 1024 * 1024)   # ypf.py walks the directory by recursion: 6600 voices deep
    t = threading.Thread(target=lambda: result.append(main()))
    t.start()
    t.join()
    sys.exit(result[0] if result else 1)
