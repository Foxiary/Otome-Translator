# -*- coding: utf-8 -*-
"""magia_text.py - English cell -> string the game can show (Trouble Magia, rrlib engine).

The engine draws a line break only where the string has one, keeps the box size
fixed and reads its own tags, so a cell from the sheet needs work first:
ruby made for kanji is dropped, control tags come from the JP string, the
quotes post_clean.py left open are closed, and the text is wrapped by the
font's own letter widths.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TEXT = os.path.join(HERE, 'text')
# the rrlib tools: a lib folder of its own (the package for translators), or the ones of this repository
LIB = os.environ.get('RRLIB') or next(
    (p for p in (os.path.join(HERE, 'lib'), os.path.join(HERE, '..', '..', 'engines', 'rrlib', 'tools'))
     if os.path.isfile(os.path.join(p, 'memfs.py'))), HERE)
sys.path.insert(0, LIB)

JP = re.compile('[\u3040-\u30ff\u4e00-\u9fff\uff66-\uff9f]')
RUBY = re.compile(r'#R\([^)]*\)')
POS = re.compile(r'#P\([^)]*\)')
COL_ON = re.compile(r'#C\(TR,0x[0-9a-fA-F]+\)')
COL_OFF = '#C(TR,prev)'
TAG = re.compile(r'#P\([^)]*\)|#C\([^)]*\)|#R\([^)]*\)|#KW|#T[FL]?[012]')
NAME_W = {'${FirstName}': 'Charlie', '${LastName}': 'Yuen'}      # stand-ins when measuring


def strip_tags(s):
    return TAG.sub('', s)


def variants(t):
    """text with #TF1/#TF2 (#TL1/#TL2) ... #T0 -> (as variant 1 reads, as variant 2 reads)"""
    parts = re.split(r'(#T[FL]?[012])', t)
    a = b = parts[0]
    for tag, txt in zip(parts[1::2], parts[2::2]):
        if tag[-1] in '01':
            a += txt
        if tag[-1] in '02':
            b += txt
    return a, b


def fix_quotes(en, jp):
    """Close or open the one double quote post_clean.py took off an edge."""
    if en.count('"') % 2 == 0:
        return en
    first = en.index('"')
    before, after = en[:first], en[first + 1:]
    opening = (not before or before[-1] in ' (—-“#') and after[:1] not in ('', ' ', '.', ',', '!', '?', '—')
    if en.count('"') == 1 and not opening:                    # closing quote, its opening was at the start
        lead = re.match(r'(?:\.\.\.|—|\(|#C\([^)]*\)|\s)*', en).end()
        # `Thou, X. Stone Wall"` : the name of a spell right before the quote
        return en[:lead] + '"' + en[lead:] if lead <= first else '"' + en
    m = re.search(r'([.!?—…]*\)?)$', en)                      # an opening quote never closed
    tail = en.rstrip()
    if tail.endswith(')'):
        return tail[:-1] + '")'
    return tail + '"'


def tidy(en):
    en = en.replace('\u3000', ' ').replace('’', "'").replace('‘', "'").replace('“', '"').replace('”', '"')
    en = re.sub(r'[ \t\r\n]+', ' ', en)
    en = re.sub(r' +([,.!?])(?=[\s"]|$)', r'\1', en)
    return en.strip()


def colours(en, jp):
    if not COL_ON.search(RUBY.sub('', jp)):
        return COL_ON.sub('', en).replace(COL_OFF, '')
    out, depth, i = '', 0, 0
    for m in re.finditer(r'#C\([^)]*\)', en):
        out += en[i:m.start()]
        i = m.end()
        if m.group() == COL_OFF:
            if depth:
                out += COL_OFF
                depth = 0
        else:
            out += (COL_OFF if depth else '') + m.group()
            depth = 1
    return out + en[i:] + (COL_OFF if depth else '')


def suffix(jp):
    """What the JP string ends with after its last visible character."""
    m = re.search(r'(?:#KW|\r|\n)*$', jp)
    return m.group()


def body(en, jp):
    """The English of one message, clean but not wrapped."""
    t = RUBY.sub('', en)
    t = re.sub(r'"?\s*#KW\s*\.?', '', t) if '#KW' in en else t
    t = POS.sub('', t)
    t = colours(t, jp)
    return fix_quotes(tidy(t), jp)


class Ruler(object):
    """Width of a text in the font's own pixels."""

    def __init__(self, font_path, adv=None):
        import font
        f = font.Font.load(font_path)
        self.adv = dict((c, f.glyphs[i].adv) for c, i in f.char_index.items())
        if adv:
            self.adv.update(adv)
        self.missing = {}
        self.memo = {}

    def __call__(self, s):
        if s not in self.memo:
            self.memo[s] = self.measure(s)
        return self.memo[s]

    def measure(self, s):
        for k, v in NAME_W.items():
            s = s.replace(k, v)
        w = 0
        for c in strip_tags(s):
            if c not in self.adv:
                self.missing[c] = self.missing.get(c, 0) + 1
            w += self.adv.get(c, 40)
        return w


def split_words(t):
    """Words with their tags; a break may also come after an em dash."""
    out = []
    for w in t.split(' '):
        out += [x for x in re.split(r'(?<=—)(?=[A-Za-z"$])', w)] if '—' in w[:-1] else [w]
        out[-1] += ' '
    return out


def wrap(t, ruler, width, balance=True, limits=None):
    """Lines no wider than `width`; limits: other widths line by line (the last one repeats)."""
    words = split_words(t)
    words[-1] = words[-1].rstrip(' ')
    size = [(ruler(w), ruler(w.rstrip(' '))) for w in words]     # with and without the space after it

    def lay(limit):
        lines, cur, n = [], [], 0
        for w, (full, bare) in zip(words, size):
            top = limits[min(len(lines), len(limits) - 1)] if limits else limit
            if cur and n + bare > top:
                lines.append(''.join(cur).rstrip(' '))
                cur, n = [], 0
            cur.append(w)
            n += full
        return lines + [''.join(cur).rstrip(' ')]
    best = lay(width)
    if balance and not limits and len(best) > 1:               # same number of lines, no lonely last word
        lo, hi = width * 0.45, width
        while hi - lo > 8:
            mid = (lo + hi) / 2
            if len(lay(mid)) > len(best):
                lo = mid
            else:
                hi = mid
        tight = lay(min(width, hi + (width - hi) * 0.35))
        if len(tight) == len(best):
            best = tight
    return best


def symbols(jp):
    """English for a message that has no word in it (only marks and the player's name), or None."""
    t = POS.sub('', RUBY.sub('', jp))
    a, _b = variants(t) if re.search(r'#T[FL][12]', t) else (t, t)
    a = strip_tags(a.replace('#KW', ''))
    if re.search('[ぁ-ゖァ-ヺ一-鿿]', a):
        return None
    for x, y in (('「', ''), ('」', ''), ('『', '"'), ('』', '"'), ('（', '('), ('）', ')'), ('！', '!'), ('？', '?'),
                 ('…', '...'), ('―', '—'), ('　', ' '), ('。', '.'), ('、', ', '), ('・', ' ')):
        a = a.replace(x, y)
    a = re.sub('—+', '—', a)
    a = re.sub(r'(?:\.\.\.){2,}', '......', a)
    return tidy(a) + ('#KW' if '#KW' in jp else '')
