# -*- coding: utf-8 -*-
"""ysheet.py - what the translation sheet of a YU-RIS game is made of.

Shared by extractsheet.py (game -> sheet) and applysheet.py (sheet -> game), so both
read the game files the same way. Tuned for Monochrome Wizard (the file names and the
script conventions below come from that game); other YU-RIS games with the same
conventions should work, others will need the constants adjusted.

Where the text lives:
    pac/scenario.ypf   the story: plain-text scripts the engine reads while playing
    pac/script.ypf     the engine's definition scripts as plain text (glossary, ending and
                       scene titles, confirm dialogs ...); only a source copy - the game
                       itself runs the compiled version in pac/ysbin.ypf
    <data>/*/*.txt     bonus short stories and the readme, ordinary text files
"""
import glob
import os
import re

import ypf

ILLEGAL = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')
HAS_TEXT = re.compile(r'[\u3040-\u30ff\u3400-\u9fffA-Za-z\uff21-\uff3a\uff41-\uff5a0-9\uff10-\uff19]')
CODE = re.compile(r'\\[A-Za-z]+(?:\(\d+\))?')
JP = re.compile(r'[\u3040-\u30ff\u3400-\u9fff]')
CLOSE = {'「': '」', '（': '）'}
# what the backlog shows for a choice: BACKLOG_LABELS[0] + the chosen text + BACKLOG_CLOSE; the others are the
# same label without a text (nothing chosen yet) - all strings of the compiled scripts
BACKLOG_LABELS = ('＜選択肢：', '＜選択肢＞', '＜選択肢：未選択＞', '<選択肢>')
BACKLOG_CLOSE = '＞'

STORY_COLS = ['record_id', 'category', 'script', 'line_no', 'label', 'speaker_jp', 'speaker_vi',
              'bracket', 'jp_text', 'vi_text', 'voice', 'note']
BONUS_TAB = {'600DL': 'bonus_600DL', '800DL': 'bonus_800DL', '1100DL': 'bonus_1100DL', '人気投票': 'bonus_poll'}
MANUAL_GLOB = 'MonochromeWizard_*.txt'
MANUAL_TAB = 'manual'


def clean(s):
    return ILLEGAL.sub('', s)


# ---------------------------------------------------------------- game folder
class Game:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        if not os.path.isdir(self.root):
            raise SystemExit('game folder not found: %s' % root)
        self._arc, self._texts = {}, {}
        self.bonus = []   # [(tab, path)]
        base = glob.escape(self.root)
        for d in sorted(glob.glob(base + '/*/')):
            for p in sorted(glob.glob(glob.escape(d) + '*/*.txt')):
                name = os.path.basename(p)
                tab = next((v for k, v in BONUS_TAB.items() if k in name), None)
                if tab:
                    self.bonus.append((tab, p))
        self.manual = sorted(glob.glob(base + '/*/' + MANUAL_GLOB))

    def archive_path(self, name):
        hits = sorted(glob.glob(glob.escape(self.root) + '/*/pac/%s.ypf' % name))
        if not hits:
            raise SystemExit('%s.ypf not found under %s (expected <data folder>/pac/%s.ypf)' % (name, self.root, name))
        return hits[0]

    def archive(self, name):
        if name not in self._arc:
            self._arc[name] = ypf.Ypf(self.archive_path(name))
        return self._arc[name]

    def texts(self, name):
        """{'folder/file.txt': text} of a plain-text archive (scenario, script)."""
        if name not in self._texts:
            self._texts[name] = self.archive(name).texts()
        return self._texts[name]

    def script_file(self, suffix):
        for k, v in self.texts('script').items():
            if k.endswith(suffix):
                return v
        raise KeyError(suffix)

    def rel(self, path):
        return os.path.relpath(path, self.root)

    def story_scripts(self):
        """[(tab name, entry name, text)] in a stable order."""
        groups = ['op', 'will', 'reo', 'thomas', 'rp', 'scenario', 'start']

        def key(n):
            g = next((i for i, p in enumerate(groups) if n.startswith(p)), len(groups))
            return (g, n)

        out = []
        for path, text in self.texts('scenario').items():
            scr = os.path.basename(path)[:-4]
            out.append((scr, path, text))
        out.sort(key=lambda x: key(x[0]))
        return out


# ---------------------------------------------------------------- script syntax
def split_call(s):
    """'\\CMD(a, "b,c", d)  // x' -> ('CMD', [(start, end), ...]) : the span of every
    argument in s (spaces and quotes included)."""
    m = re.match(r'[ \t]*\\([A-Za-z0-9_.]+)\s*\(', s)
    if not m:
        return None, []
    i = m.end()
    spans, begin, depth, inq = [], i, 0, False
    while i < len(s):
        c = s[i]
        if c == '"':
            inq = not inq
        elif inq:
            pass
        elif c in '([':
            depth += 1
        elif c in ')]':
            if depth == 0:
                break
            depth -= 1
        elif c == ',' and depth == 0:
            spans.append((begin, i))
            begin = i + 1
        i += 1
    spans.append((begin, i))
    return m.group(1), spans


def inner(s, span):
    """The text of an argument without surrounding blanks and quotes: (start, end, quoted)."""
    a, b = span
    while a < b and s[a] in ' \t\u3000':
        a += 1
    while b > a and s[b - 1] in ' \t\u3000':
        b -= 1
    if b - a >= 2 and s[a] == '"' and s[b - 1] == '"':
        return a + 1, b - 1, True
    return a, b, False


def load_names(game):
    """{script key: (display, variable)} from the character name definitions."""
    names = {}
    for l in game.script_file('userdefine/キャラ名定義.txt').split('\n'):
        t = l.strip(' \t\u3000\r')
        if t.startswith('//'):
            continue
        m = re.match(r'\\CHAR\.NAME\(\s*"([^"]+)"\s*,\s*"?([^",]*?)"?\s*,\s*"[^"]*"\s*(?:,\s*(\d+))?', t.replace('\u3000', ' '))
        if m:
            names[m.group(1)] = (m.group(2).strip(), m.group(3) or '')
    return names


# ---------------------------------------------------------------- story scripts
class Unit:
    """One translatable piece of a story script line. span is the part of the line
    (without its trailing \\r) that a translation replaces."""
    __slots__ = ('category', 'line_no', 'label', 'speaker', 'bracket', 'jp', 'voice', 'note', 'span', 'var')

    def __init__(self, category, line_no, label, speaker, bracket, jp, voice, note, span, var=''):
        self.category, self.line_no, self.label = category, line_no, label
        self.speaker, self.bracket, self.jp, self.voice, self.note = speaker, bracket, jp, voice, note
        self.span, self.var = span, var


def parse_story(text, names_sorted):
    """-> (units, info). info counts the lines left out ('notext') and the odd ones."""
    units = []
    label, voice, in_block = '', '', False
    notext = ascii_odd = 0
    for ln, raw in enumerate(text.split('\n'), 1):
        s = raw.rstrip('\r')
        t = s.strip(' \t')
        if in_block:
            if '*/' in t:
                in_block = False
            continue
        if t.startswith('/*'):
            if '*/' not in t:
                in_block = True
            continue
        if not t or t.startswith('//'):
            continue
        if t.startswith('#'):
            m = re.match(r'#(\S+)', t)
            if m:
                label = m.group(1)
            continue
        if t.startswith('\\'):
            cmd, spans = split_call(s)
            if cmd == 'VO' and spans:
                a, b, _ = inner(s, spans[0])
                voice = s[a:b]
            elif cmd == 'SEL':
                n = len(spans)
                for i, sp in enumerate(spans, 1):
                    a, b, _ = inner(s, sp)
                    if HAS_TEXT.search(s[a:b]):
                        units.append(Unit('choice', ln, label, '', '', s[a:b], '', 'choice %d of %d' % (i, n), (a, b)))
            elif cmd == 'INPUT.G' and len(spans) >= 4:
                var = s[spans[0][0]:spans[0][1]].strip()
                for k, (cat, note) in enumerate([
                        ('input_prompt', 'name entry for variable G(%s)' % var),
                        ('input_default', 'default text of G(%s); compared in \\GO.SG.IF (%s) elsewhere - keep both in sync, or leave as is' % (var, var)),
                        ('input_caption', 'caption of the entry window')], 1):
                    a, b, _ = inner(s, spans[k])
                    units.append(Unit(cat, ln, label, '', '', s[a:b], '', note, (a, b), var))
            continue
        if t[0] not in '@$' and t[0].isascii() and t[0].isalpha():
            ascii_odd += 1
        # ---- a text line
        spk = bracket = ''
        a, b = 0, len(s)
        for nm in names_sorted:
            if s.startswith(nm) and len(s) > len(nm) and s[len(nm)] in CLOSE:
                spk, bracket = nm, s[len(nm)]
                a = len(nm) + 1
                trimmed = s[a:].rstrip(' \t\u3000')
                if trimmed.endswith(CLOSE[bracket]):
                    b = a + len(trimmed) - 1
                break
        body = s[a:b]
        v, voice = voice, ''
        if not HAS_TEXT.search(body):
            notext += 1
            continue
        cat = 'narration' if not spk else ('dialogue' if bracket == '「' else 'thought')
        codes = sorted(set(CODE.findall(body)))
        note = ('codes: ' + ' '.join(codes)) if codes else ''
        units.append(Unit(cat, ln, label, spk, bracket, body, v, note, (a, b)))
    return units, {'notext': notext, 'ascii_odd': ascii_odd}


# ---------------------------------------------------------------- bonus / readme text files
def read_text_file(path, encoding):
    """-> (lines without line ends, newline string, had BOM)."""
    with open(path, 'rb') as f:
        raw = f.read()
    bom = raw.startswith(b'\xef\xbb\xbf')
    text = raw.decode(encoding)
    nl = '\r\n' if '\r\n' in text else '\n'
    return text.split('\n'), nl, bom


def bonus_line(raw):
    """The sheet text of a bonus file line, or None when the line is not listed."""
    s = raw.rstrip('\r')
    if not s.replace('\u200b', '').strip(' \t\u3000'):
        return None
    s = s.replace('\u200b', '')
    return s if HAS_TEXT.search(s) else None


def manual_line(raw):
    s = raw.rstrip('\r')
    return s if HAS_TEXT.search(s) else None
