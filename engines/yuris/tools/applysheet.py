# -*- coding: utf-8 -*-
"""applysheet.py - turn a filled translation sheet back into YU-RIS game files.

    python applysheet.py --sheet sheet.xlsx --game "D:/Apps/monochrome wizard" --out patched
        dry run: checks every row, prints what would change, writes nothing
    python applysheet.py ... --apply
        writes the patched files into --out (never into the game folder)

Only rows with a vi_text are used. Each is matched back to its place in the game by
script + line number (story), key (names, titles, dialogs) or order (glossary), and the
sheet's jp_text must still equal the game's current text, so a sheet made from another
version of the game cannot be applied by mistake ("stale" rows are skipped).

Files written to --out (same folder layout as the game, only files that changed):
    <data>/pac/scenario.ypf   story lines, choices, name-entry window texts
    <data>/pac/ysbin.ypf      compiled definitions: speaker names, glossary, ending and
                              scene titles, confirm dialogs, weekdays, quit dialog
    bonus stories and the readme, as UTF-8 text files
Copy them over the game (keep a backup of the originals) to install.

The game reads story text as Shift-JIS (cp932), which cannot hold Vietnamese letters with
diacritics. --map FILE substitutes characters (see --suggest-map); a font in which those
code points draw the real letters is a separate step. Plain ASCII needs no map.
"""
import argparse
import collections
import csv
import json
import os
import re
import struct
import sys
import unicodedata

from openpyxl import load_workbook

import enginetexts
import lexfix
import linewrap
import ypf
import ysheet
import ystb
from ysheet import BACKLOG_CLOSE, BACKLOG_LABELS, clean, inner, split_call

FIXES = str.maketrans({'\u2013': '-', '\u2014': '\u2015', '\u00a0': ' ', '\u200b': None})
BAD_TITLE = re.compile(r'[",()\[\]]')
LEVEL2 = (0x989F, 0xEAA4)  # JIS X 0208 level-2 kanji, as Shift-JIS codes

# The game's own script (es.SCENARIO.LEXER, see lexfix.py) cuts a story line into words. It keeps
# double-byte characters and the single-byte A-Z a-z 0-9 _ . in one word and ends the word at
# anything else: a space, a comma, a bracket, a quote ... Only the first word of a text line is
# shown, so a line has to be one word. These characters (ASCII, not a word character, not the
# backslash that starts an inline code) therefore get a stand-in like the letters Shift-JIS lacks.
LEXER_WORD = re.compile(r'[A-Za-z0-9_.]')
LEXED = ('dialogue', 'thought', 'narration', 'choice')   # story categories the lexer reads as text
# Japanese writes a family name and a given name together, and the game prints them as two codes in a row
# (\TXSG(101)\TXSG(102) = Tachiki + Karen); a Latin script needs a space between them.
GLUED_NAMES = re.compile(r'(\\TXSG\(\d+\))(?=\\TXSG\()')
# Furigana: the engine reads ≪base／reading≫ and draws the reading small above the base (the whole game has one,
# op: reo1 line 971, ≪所以／ゆえん≫). It insists on the full-width ／ between the two: a translator's ASCII / is a
# separator the lexer cuts at, so it gets a stand-in letter, and the game stops with "ルビ記述エラーです" (ruby
# error). A reading above Latin text means nothing, so the markup is dropped and only the base text stays.
RUBY = re.compile('\u226a([^\u226a\u226b]*)\u226b')
RUBY_BRACKET = re.compile('[\u226a\u226b]')


def flatten_ruby(text):
    """-> (text with every ≪base／reading≫ reduced to base, how many were reduced)."""
    def base(m):
        cut = re.search('[/\uff0f]', m.group(1))
        return m.group(1)[:cut.start()] if cut else m.group(1)
    return RUBY.subn(base, text)


def separator(c):
    """True for a character that would end a word in the game's scenario lexer."""
    return c < '\x80' and c != '\\' and not LEXER_WORD.match(c)


# ---------------------------------------------------------------- encoding
class Encoder:
    def __init__(self, charmap=None):
        self.map = charmap or {}
        self.bad = collections.Counter()   # characters cp932 cannot hold, over everything converted
        self.sep = collections.Counter()   # separator characters (space, comma ...), same
        self._ok = {}

    def encodable(self, c):
        ok = self._ok.get(c)
        if ok is None:
            try:
                c.encode('cp932')
                ok = True
            except UnicodeEncodeError:
                ok = False
            self._ok[c] = ok
        return ok

    def plain(self, text):
        """The text with every letter Shift-JIS cannot hold reduced to its base letter (ế -> e, đ -> d)."""
        out = []
        for c in unicodedata.normalize('NFC', text).translate(FIXES):
            if not self.encodable(c):
                c = 'd' if c == 'đ' else 'D' if c == 'Đ' else unicodedata.normalize('NFD', c)[0]
            out.append(c)
        return ''.join(out)

    def convert(self, text, plain=False):
        """-> (text as the game can store it, sorted unencodable characters). plain: for text Windows
        draws itself - accents are removed instead of mapping letters to stand-ins."""
        if plain:
            s = self.plain(text)
            bad = sorted({c for c in s if not self.encodable(c)})
            for c in s:
                if not self.encodable(c):
                    self.bad[c] += 1
            return s, bad
        s = unicodedata.normalize('NFC', text).translate(FIXES)
        for is_code, piece in self.pieces(s):
            if not is_code:
                for c in piece:
                    if separator(c):
                        self.sep[c] += 1
        if self.map:
            s = ''.join(piece if is_code else ''.join(self.map.get(c, c) for c in piece) for is_code, piece in self.pieces(s))
        bad = sorted({c for c in s if not self.encodable(c)})
        for c in s:
            if not self.encodable(c):
                self.bad[c] += 1
        return s, bad

    @staticmethod
    def pieces(s):
        """[(is_code, text)]: s cut around its inline codes (\\r, \\TXSG(101)), which are never mapped."""
        out, pos = [], 0
        for m in ysheet.CODE.finditer(s):
            if m.start() > pos:
                out.append((False, s[pos:m.start()]))
            out.append((True, m.group()))
            pos = m.end()
        if pos < len(s):
            out.append((False, s[pos:]))
        return out

    def separators(self, s):
        """The separator characters left in s (outside inline codes)."""
        return sorted({c for is_code, piece in self.pieces(s) if not is_code for c in piece if separator(c)})


def load_map(path):
    with open(path, encoding='utf-8-sig') as f:
        m = json.load(f)
    if not isinstance(m, dict):
        raise SystemExit('%s: the map must be a JSON object {"character": "replacement", ...}' % path)
    for k, v in m.items():
        if len(k) != 1 or len(v) != 1:
            raise SystemExit('%s: "%s" -> "%s": both sides must be a single character' % (path, k, v))
        if k == '\\' or separator(v):
            raise SystemExit('%s: "%s" -> "%s": the backslash starts an inline code, and a replacement that is a space or '
                             'punctuation would still cut the line in two' % (path, k, v))
        try:
            v.encode('cp932')
        except UnicodeEncodeError:
            raise SystemExit('%s: replacement "%s" is not a Shift-JIS character' % (path, v))
    if len(set(m.values())) != len(m):
        raise SystemExit('%s: two characters map to the same replacement' % path)
    return m


# ---------------------------------------------------------------- report
class Report:
    def __init__(self):
        self.rows = []
        self.count = collections.Counter()
        self.cut = 0   # story lines the game's lexer would cut at a space or punctuation

    def add(self, status, tab, ref, category, msg=''):
        self.count[status] += 1
        if status != 'applied':
            self.rows.append((status, tab, ref, category, msg))

    def write(self, path):
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, 'w', newline='', encoding='utf-8-sig') as f:
            w = csv.writer(f)
            w.writerow(['status', 'tab', 'row_or_line', 'category', 'message'])
            w.writerows(self.rows)


# ---------------------------------------------------------------- sheet
def read_sheet(path):
    wb = load_workbook(path, read_only=True, data_only=True)
    tabs = {}
    for ws in wb.worksheets:
        it = ws.iter_rows(values_only=True)
        header = next(it, None)
        if not header:
            continue
        cols = {str(h).strip(): i for i, h in enumerate(header) if h is not None}
        tabs[ws.title] = (cols, list(enumerate(it, 2)))
    wb.close()
    return tabs


def cell(row, cols, name):
    i = cols.get(name)
    v = row[i] if i is not None and i < len(row) else None
    if v is None:
        return ''
    return v if isinstance(v, str) else str(v)


def to_int(s):
    try:
        return int(float(s))
    except ValueError:
        return 0


def vi_value(row, cols, name, nl_code):
    """The translator's text of a cell, or '' (blank) / None (has a line break and no
    --newline code was given)."""
    v = cell(row, cols, name).strip(' \t\r\n')
    if not v:
        return ''
    if '\n' in v or '\r' in v:
        if nl_code is None:
            return None
        v = re.sub(r'\r\n|\r|\n', lambda m: nl_code, v)
    return v


# ---------------------------------------------------------------- compiled scripts
class Ybn:
    def __init__(self, game):
        self.arc = game.archive('ysbin')
        self.raw = {e.name: self.arc.read(e) for e in self.arc.entries}
        self.key = ystb.find_key(self.raw.values())
        self.Y = {n: ystb.Ystb(d, self.key) for n, d in self.raw.items() if d[:4] == b'YSTB'}
        self.calls = {n: y.calls() for n, y in self.Y.items()}
        self.strs = {n: y.strings() for n, y in self.Y.items()}
        self.expect = {}
        self.lit_expect = {}     # (script, resource offset) -> text, for strings inside expressions
        self.int_expect = {}     # (script, argument index) -> value, for integers given a new value

    def string(self, script, ai):
        return self.Y[script].string(ai)

    def set(self, script, ai, text):
        """Replace a string; returns an error message or ''."""
        y = self.Y[script]
        old = y.new.get(ai)
        try:
            y.set_string(ai, text)
        except (ystb.YstbError, UnicodeEncodeError) as ex:
            return str(ex)
        for j in y.shared(ai):
            if j in y.new and y.new[j] != y.new[ai]:
                if old is None:
                    del y.new[ai]
                else:
                    y.new[ai] = old
                return 'shares its bytes with another string that was given a different text'
        self.expect[(script, ai)] = text
        return ''

    def set_int(self, script, ai, value):
        """Give an integer argument a new value; returns an error message or ''."""
        y = self.Y[script]
        if y.shared(ai):
            return 'shares its bytes with another argument'
        try:
            y.set_integer(ai, value)
        except ystb.YstbError as ex:
            return str(ex)
        self.int_expect[(script, ai)] = value
        return ''

    def literal_places(self, text, script=None):
        """[(script, resource offset, argument index or None)] of every string token equal to `text`;
        the argument is set when the token is a whole argument (then set() is used), None when it sits
        inside an expression."""
        out = []
        for name, y in self.Y.items():
            if script is not None and name.replace('\\', '/').split('/')[-1] != script:
                continue
            whole = {(a[3], a[2]): i for i, a in enumerate(y.args) if a[1] == 3}
            for off, t in y.literals():
                if t == text:
                    n = struct.unpack_from('<H', y.res, off + 1)[0]
                    out.append((name, off, whole.get((off, 3 + n))))
        return out

    def set_literal(self, script, offset, text):
        """Replace a string token inside a script; returns an error message or ''."""
        try:
            self.Y[script].set_literal(offset, text)
        except (ystb.YstbError, UnicodeEncodeError) as ex:
            return str(ex)
        self.lit_expect[(script, offset)] = text
        return ''

    def runs(self, texts, max_gap):
        """[(script, [argument index per text])]: the strings `texts`, in this order, close
        together (at most max_gap arguments apart) in a compiled script."""
        out = []
        for name, S in self.strs.items():
            i = 0
            while i < len(S):
                if S[i][1] == texts[0]:
                    run, j, ok = [S[i][0]], i, True
                    for t in texts[1:]:
                        k = j + 1
                        while k < len(S) and S[k][0] - run[-1] <= max_gap and S[k][1] != t:
                            k += 1
                        if k < len(S) and S[k][0] - run[-1] <= max_gap and S[k][1] == t:
                            run.append(S[k][0])
                            j = k
                        else:
                            ok = False
                            break
                    if ok:
                        out.append((name, run))
                        i = j + 1
                        continue
                i += 1
        return out

    def changed(self):
        return {n: y.to_bytes() for n, y in self.Y.items() if y.new or y.lit}


def apply_names(ybn, tabs, enc, rep, nl, speaker_vi):
    if 'Names' not in tabs:
        return
    cols, rows = tabs['Names']
    targets = {}
    for sc, calls in ybn.calls.items():
        for name, params in calls:
            if name.lower() == 'es.char.name' and 33 in params and 34 in params:
                key, disp = ybn.string(sc, params[33]), ybn.string(sc, params[34])
                if key is not None and disp is not None:
                    targets[key] = (sc, params[34], disp)
    for rown, row in rows:
        spk, win = cell(row, cols, 'speaker_jp'), cell(row, cols, 'name_window_jp')
        vi = vi_value(row, cols, 'name_vi', nl)
        fallback = False
        if vi == '' and len(speaker_vi.get(spk, ())) == 1:
            vi, fallback = next(iter(speaker_vi[spk])), True
        if not vi:
            if vi is None:
                rep.add('problem', 'Names', rown, 'name', 'contains a line break')
            continue
        if cell(row, cols, 'note').startswith('replaced in game'):
            rep.add('ignored', 'Names', rown, 'name', '%s is typed by the player in game; "%s" is not used' % (spk, vi))
            continue
        t = targets.get(spk)
        if t is None:
            rep.add('stale', 'Names', rown, 'name', 'no speaker "%s" in the compiled name definitions' % spk)
            continue
        if t[2] != win:
            rep.add('stale', 'Names', rown, 'name', 'name window text is "%s" in the game, "%s" in the sheet' % (t[2], win))
            continue
        text, bad = enc.convert(vi)
        if bad:
            rep.add('problem', 'Names', rown, 'name', 'characters Shift-JIS cannot hold: ' + ' '.join(bad))
            continue
        err = ybn.set(t[0], t[1], text)
        if err:
            rep.add('problem', 'Names', rown, 'name', err)
        else:
            rep.add('applied', 'Names', rown, 'name', 'from speaker_vi' if fallback else '')


def apply_glossary(ybn, tabs, enc, rep, nl, fit=None):
    """-> {glossary title in the scripts: new title} for \\TIPS.SET references. fit: text -> text, puts the row breaks
    into a description (see apply_glossary_layout)."""
    renames = {}
    if 'Glossary' not in tabs:
        return renames
    cols, rows = tabs['Glossary']
    tx, df = [], []
    for sc, calls in ybn.calls.items():
        for name, params in calls:
            n = name.lower()
            if n == 'es.tips.tx.def.set' and 33 in params:
                tx.append((sc, params[33]))
            elif n == 'es.tips.def.set' and 33 in params:
                df.append((sc, params[33]))
    titles = [ybn.string(sc, ai) for sc, ai in df]
    new_titles = list(titles)
    todo = []
    for rown, row in rows:
        no = to_int(cell(row, cols, 'entry')) - 1
        t_vi = vi_value(row, cols, 'title_vi', nl)
        x_vi = vi_value(row, cols, 'text_vi', nl)
        if t_vi is None or x_vi is None:
            rep.add('problem', 'Glossary', rown, 'glossary', 'contains a line break')
            continue
        if not (t_vi or x_vi):
            continue
        if not 0 <= no < len(tx) or len(tx) != len(df):
            rep.add('stale', 'Glossary', rown, 'glossary', 'no entry %d in the compiled glossary' % (no + 1))
            continue
        if titles[no] != cell(row, cols, 'title_jp') or ybn.string(*tx[no]).replace('\u221d', '\\N') != cell(row, cols, 'text_jp'):
            rep.add('stale', 'Glossary', rown, 'glossary', 'entry %d differs from the game' % (no + 1))
            continue
        todo.append((rown, no, t_vi, x_vi))
    for rown, no, t_vi, x_vi in todo:
        if t_vi:
            text, bad = enc.convert(t_vi)
            if bad or BAD_TITLE.search(text):
                rep.add('problem', 'Glossary', rown, 'title', ('characters Shift-JIS cannot hold: ' + ' '.join(bad)) if bad
                        else 'a title cannot contain quotes, commas or brackets (it is a key in the scripts)')
                continue
            new_titles[no] = text
    for rown, no, t_vi, x_vi in todo:
        if t_vi and new_titles[no] != titles[no]:
            if new_titles.count(new_titles[no]) > 1:
                rep.add('problem', 'Glossary', rown, 'title', 'the same title is used by two entries')
                new_titles[no] = titles[no]
            else:
                err = ybn.set(df[no][0], df[no][1], new_titles[no])
                if err:
                    rep.add('problem', 'Glossary', rown, 'title', err)
                    new_titles[no] = titles[no]
                else:
                    renames[titles[no]] = new_titles[no]
                    rep.add('applied', 'Glossary', rown, 'title')
        if x_vi:
            text, bad = enc.convert(x_vi)
            if bad:
                rep.add('problem', 'Glossary', rown, 'text', 'characters Shift-JIS cannot hold: ' + ' '.join(bad))
                continue
            if fit:
                text = fit(text)
            err = ybn.set(tx[no][0], tx[no][1], text.replace('\\N', '\u221d'))
            if err:
                rep.add('problem', 'Glossary', rown, 'text', err)
            else:
                rep.add('applied', 'Glossary', rown, 'text')
    return renames


# The glossary window (userdefine tips定義.txt, compiled: `@T(91,n) = value`). The numbers that matter here:
GLOSS_TEXT_SIZE = 61        # description: font size (62: the same, high)
GLOSS_TEXT_PITCH = 63       # description: 文字間隔, the step the engine takes for EVERY character, 18 px in the game
GLOSS_TEXT_RANGE = 35       # description: the width of its text buffer (the screen script wraps by a character count, see tips_columns_arg)
GLOSS_TITLE_RANGE = 43      # the heading: its width
GLOSS_LIST_SIZE = (71, 72)  # the list on the left: font size
TIPS_VARIABLE = re.compile(rb'V\x03\x00@..B\x01\x00\[,\x00\x00B\x01\x00(.)\)\x01\x00\x00$', re.S)
GLOSS_MIN_STEP = 9          # the exe's spacing hook follows a line while the step is between half and 1.5 cells of the
                            # character before it (exepatch.py: 9..14 at font size 18); a larger step starts a new line


def tips_layout_args(ybn):
    """-> (script, {n: argument index of the value}) for the assignments `@T(91, n) = integer` of the glossary
    definition script, or None."""
    best = None
    for name, y in ybn.Y.items():
        found, ai = {}, 0
        for op, argc, _ in y.insts:
            if op == 0x35 and argc == 2:
                m = TIPS_VARIABLE.match(y.token(ai))
                if m and y.integer(ai + 1) is not None:
                    found[m.group(1)[0]] = ai + 1
            ai += argc
        if len(found) >= 10 and (best is None or len(found) > len(best[1])):
            best = (name, found)
    return best


def apply_glossary_layout(ybn, rep, values):
    """Set `@T(91, n)` = value for every n in values ({n: value}); -> {n: (old, new)} of what was changed.

    The description of a glossary entry is drawn one character at a time with a fixed step (文字間隔, 18 px) for EVERY
    character, a letter as much as a kanji. exepatch.py spaces the letters of the game's text by their real widths, but
    it follows a line only while the step is about the width of the character it draws; a step of twice that (18 px
    after a half-width letter of 9) looks like a gap and starts a new line, so the letters stayed where the engine put
    them, 18 px apart. A step of 10 is followed. The engine also cuts a row after 33 characters whatever their width
    (a number in the screen script, see apply_glossary_columns), so the rows are broken between words by applysheet
    (linewrap.Wrapper.block) and the 33 is raised so that the engine never cuts one itself."""
    place = tips_layout_args(ybn)
    if place is None:
        rep.add('warning', 'Glossary', '', 'layout', 'the glossary layout values (@T(91,n)) were not found in ysbin.ypf: '
                'the glossary text keeps its 18 px letter step')
        return {}
    script, args = place
    done = {}
    for n, value in sorted(values.items()):
        if n not in args:
            rep.add('warning', 'Glossary', n, 'layout', '@T(91,%d) is not in the glossary definition script' % n)
            continue
        old = ybn.Y[script].integer(args[n])
        if old == value:
            continue
        err = ybn.set_int(script, args[n], value)
        if err:
            rep.add('problem', 'Glossary', n, 'layout', '@T(91,%d): %s' % (n, err))
        else:
            done[n] = (old, value)
            rep.add('applied', 'Glossary', n, 'layout', '@T(91,%d) %d -> %d' % (n, old, value))
    return done


GLOSS_COLUMNS = 33          # the game's own constant: characters a row of a glossary description holds
GLOSS_COLUMNS_REACH = 12    # ... assigned within this many instructions after `@pitch = @T(91,63)` in the glossary screen


def tips_columns_arg(ybn):
    """-> (script, argument index) of `@columns = 33` in the glossary screen script, or None.

    The screen script does not wrap a description at @T(91,35): it starts a new row once a character would stand more than
    (columns - 1) steps from the left, with `columns` a number typed into the script (33). Changing the step or the
    range therefore leaves 33 characters a row, however narrow they are; the number has to be changed too."""
    found = []
    for name, y in ybn.Y.items():
        ai, pitch_at = 0, None
        for i, (op, argc, _) in enumerate(y.insts):
            if op == 0x35 and argc == 2:
                m = TIPS_VARIABLE.match(y.token(ai + 1))
                if m and m.group(1)[0] == GLOSS_TEXT_PITCH:
                    pitch_at = i
                elif pitch_at is not None and i - pitch_at <= GLOSS_COLUMNS_REACH and y.integer(ai + 1) == GLOSS_COLUMNS:
                    found.append((name, ai + 1))
            ai += argc
    return found[0] if len(found) == 1 else None


def apply_glossary_columns(ybn, rep, columns):
    """Let a row of a glossary description hold `columns` characters; -> (old, new) or None."""
    place = tips_columns_arg(ybn)
    if place is None:
        rep.add('warning', 'Glossary', '', 'layout', 'the number of characters per row (%d) was not found in the glossary screen script: '
                'the engine would still break a description after %d characters' % (GLOSS_COLUMNS, GLOSS_COLUMNS))
        return None
    err = ybn.set_int(place[0], place[1], columns)
    if err:
        rep.add('problem', 'Glossary', '', 'layout', 'characters per row: %s' % err)
        return None
    rep.add('applied', 'Glossary', '', 'layout', 'characters per row %d -> %d' % (GLOSS_COLUMNS, columns))
    return GLOSS_COLUMNS, columns


def glossary_value(ybn, n):
    """`@T(91,n)` from the compiled glossary definitions, or None."""
    place = tips_layout_args(ybn)
    if place is None or n not in place[1]:
        return None
    return ybn.Y[place[0]].integer(place[1][n])


def glossary_size(ybn):
    """The font size (px) the glossary description is drawn in, from the compiled definitions, or None."""
    return glossary_value(ybn, GLOSS_TEXT_SIZE)


GLOSS_LIST_MIN = 12         # the list font is never made smaller than this


def glossary_list_size(wrapper, titles, size, max_px, floor=GLOSS_LIST_MIN):
    """The font size for the list of entries: the largest up to `size` at which the widest of `titles` (stored text) is
    at most max_px wide, but not below `floor`. The list is drawn into the 210 px picture of its button
    (tips/btn_bar1), which cuts the text off where it ends: 'Năm Đại Gia Tộc Công Tước' needs 269 px at size 20."""
    widest = max([wrapper.width(t, wrapper.ref) for t in titles] or [0.0])
    if widest <= 0:
        return size
    return max(min(size, floor), min(size, int(max_px * wrapper.ref / widest)))


def apply_system(ybn, tabs, enc, rep, nl):
    if 'System' not in tabs:
        return
    cols, rows = tabs['System']
    items = []
    for rown, row in rows:
        vi = vi_value(row, cols, 'vi_text', nl)
        items.append({'rown': rown, 'cat': cell(row, cols, 'category'), 'key': cell(row, cols, 'key'),
                      'ln': cell(row, cols, 'line_no'), 'jp': cell(row, cols, 'jp_text'), 'vi': vi,
                      'note': cell(row, cols, 'note')})
    # label -> position of the title in the compiled lists
    fam = {'endmode': {}, 'rpmode': {}}
    for sc, calls in ybn.calls.items():
        cur = {}
        for name, params in calls:
            m = re.match(r'es\.(endmode|rpmode)\.(label|name)\.set$', name.lower())
            if not m or 33 not in params:
                continue
            if m.group(2) == 'label':
                cur[m.group(1)] = ybn.string(sc, params[33])
            else:
                fam[m.group(1)][cur.get(m.group(1))] = (sc, params[33])

    def put(it, positions):
        text, bad = enc.convert(it['vi'], plain=it['cat'] in NATIVE)
        if bad:
            rep.add('problem', 'System', it['rown'], it['cat'], 'characters Shift-JIS cannot hold: ' + ' '.join(bad))
            return
        if it['cat'] in NATIVE and text != unicodedata.normalize('NFC', it['vi']).translate(FIXES):
            rep.add('warning', 'System', it['rown'], it['cat'], 'drawn by Windows, not by the game font: accents removed (%s)' % text)
        done = 0
        for sc, ai in positions:
            err = ybn.set(sc, ai, text)
            if err:
                rep.add('problem', 'System', it['rown'], it['cat'], err)
                return
            done += 1
        rep.add('applied', 'System', it['rown'], it['cat'], '%d place(s)' % done if done > 1 else '')

    ending_vi = {}
    for it in items:
        if it['vi'] is None:
            rep.add('problem', 'System', it['rown'], it['cat'], 'contains a line break')
            continue
        if it['cat'] == 'ending_title' and it['vi']:
            ending_vi[it['key']] = it['vi']
    for it in items:
        if it['cat'] == 'backlog_label' and it['vi']:
            # the label the backlog puts round a choice (`＜選択肢：` + text + `＞`): the key is the compiled script
            # (file name), the text is a string token of it, alone or inside an expression; every copy is replaced
            # the chosen text follows the opening label and precedes the closing mark with nothing between them, and a
            # spreadsheet cell does not keep leading / trailing spaces: put one back on that side
            vi = it['vi'] + ' ' if it['jp'] == BACKLOG_LABELS[0] else ' ' + it['vi'] if it['jp'] == BACKLOG_CLOSE else it['vi']
            text, bad = enc.convert(vi, plain=False)
            places = ybn.literal_places(it['jp'], it['key'])
            if bad:
                rep.add('problem', 'System', it['rown'], it['cat'], 'characters Shift-JIS cannot hold: ' + ' '.join(bad))
            elif not places:
                rep.add('stale', 'System', it['rown'], it['cat'], 'no string "%s" in %s' % (it['jp'], it['key']))
            else:
                err = ''
                for sc, off, ai in places:
                    err = ybn.set(sc, ai, text) if ai is not None else ybn.set_literal(sc, off, text)
                    if err:
                        break
                if err:
                    rep.add('problem', 'System', it['rown'], it['cat'], err)
                else:
                    rep.add('applied', 'System', it['rown'], it['cat'], '%d place(s)' % len(places) if len(places) > 1 else '')
    for it in items:
        if not it['vi'] or it['cat'] in ('confirm_message', 'confirm_caption', 'weekday', 'exit_dialog', 'backlog_label'):
            continue
        f = {'ending_title': 'endmode', 'scene_title': 'rpmode'}.get(it['cat'])
        if f is None:
            rep.add('ignored', 'System', it['rown'], it['cat'], 'unknown category')
            continue
        pos = fam[f].get(it['key'])
        if pos is None:
            rep.add('stale', 'System', it['rown'], it['cat'], 'no entry "%s" in the compiled lists' % it['key'])
        elif ybn.string(*pos) != it['jp']:
            rep.add('stale', 'System', it['rown'], it['cat'], 'title differs from the game')
        else:
            m = re.match(r'same title as ending (\S+)', it['note'])
            if m and ending_vi.get(m.group(1), it['vi']) != it['vi']:
                rep.add('warning', 'System', it['rown'], it['cat'], 'differs from the ending title %s (the note asks for the same)' % m.group(1))
            put(it, [pos])
    # sequences: confirm dialogs, weekdays, the quit dialog
    for cat, gap in (('confirm_message', 12), ('weekday', 12)):
        group = [it for it in items if it['cat'] == cat]
        if not any(it['vi'] for it in group):
            continue
        runs = ybn.runs([it['jp'] for it in group], gap)
        if not runs:
            for it in group:
                if it['vi']:
                    rep.add('stale', 'System', it['rown'], cat, 'the %d %s strings are not in the compiled scripts in this order' % (len(group), cat))
            continue
        for k, it in enumerate(group):
            if it['vi']:
                put(it, [(sc, run[k]) for sc, run in runs])
    # the title bar the confirmation dialogs share: the same string, set again in every script that asks
    for it in items:
        if it['cat'] != 'confirm_caption' or not it['vi']:
            continue
        pos = [(sc, ai) for sc, y in ybn.Y.items() for ai in y.dialog_strings(it['jp'])]
        if pos:
            put(it, pos)
        else:
            rep.add('stale', 'System', it['rown'], 'confirm_caption', 'the dialog title is not in the compiled scripts')
    quit_rows = [it for it in items if it['cat'] == 'exit_dialog']
    for a in range(0, len(quit_rows) - 1, 2):
        pair = quit_rows[a:a + 2]
        if not any(it['vi'] for it in pair):
            continue
        runs = ybn.runs([it['jp'] for it in pair], 3)
        if not runs:
            for it in pair:
                if it['vi']:
                    rep.add('stale', 'System', it['rown'], 'exit_dialog', 'the quit dialog texts are not in the compiled scripts')
            continue
        for k, it in enumerate(pair):
            if it['vi']:
                put(it, [(sc, run[k]) for sc, run in runs])


# ---------------------------------------------------------------- story scripts
def check_codes(jp, vi):
    a, b = collections.Counter(ysheet.CODE.findall(jp)), collections.Counter(ysheet.CODE.findall(vi))
    if a != b:
        return 'inline codes differ: game %s, translation %s' % (' '.join(sorted(a.elements())) or '-', ' '.join(sorted(b.elements())) or '-')
    return ''


def apply_story(game, tabs, enc, rep, nl, tips_renames, wrapper=None):
    """-> ({entry name: new bytes}, {path: {line_no: [(start, end, text)]}}, expectations)."""
    names_sorted = sorted(ysheet.load_names(game), key=len, reverse=True)
    scripts = {scr: (path, text) for scr, path, text in game.story_scripts()}
    edits = {path: collections.defaultdict(list) for path, _ in scripts.values()}
    expect = []           # (path, line_no, category, text, k, box): box n of a split text is n * 2 lines further down
    added = collections.defaultdict(dict)   # path -> {line_no: lines a split text adds below it}
    input_defaults = {}   # variable -> (old, new)
    speaker_vi = collections.defaultdict(set)
    for tab, (cols, rows) in tabs.items():
        if tab not in scripts or 'jp_text' not in cols:
            continue
        for rown, row in rows:
            v = cell(row, cols, 'speaker_vi').strip()
            if v and cell(row, cols, 'speaker_jp'):
                speaker_vi[cell(row, cols, 'speaker_jp')].add(v)
    for tab, (cols, rows) in tabs.items():
        if tab not in scripts or 'jp_text' not in cols or 'vi_text' not in cols:
            continue
        path, text = scripts[tab]
        lines = text.split('\n')
        units, _ = ysheet.parse_story(text, names_sorted)
        by = collections.defaultdict(list)
        for u in units:
            by[(u.line_no, u.category)].append(u)
        seen = collections.Counter()
        for rown, row in rows:
            cat, ln = cell(row, cols, 'category'), to_int(cell(row, cols, 'line_no'))
            k = seen[(ln, cat)]
            seen[(ln, cat)] += 1
            vi = vi_value(row, cols, 'vi_text', nl)
            if vi == '':
                continue
            ref = '%s:%d' % (tab, ln)
            if vi is None:
                rep.add('problem', tab, ln, cat, 'contains a line break (use \\r for an in-game line break, or pass --newline)')
                continue
            cands = by.get((ln, cat), [])
            u = cands[k] if k < len(cands) else None
            if u is None:
                rep.add('stale', tab, ln, cat, 'no such line in the game script')
                continue
            if clean(u.jp) != clean(cell(row, cols, 'jp_text')):
                rep.add('stale', tab, ln, cat, 'the game line differs from jp_text')
                continue
            ruby = 0
            if u.category in LEXED:
                vi, ruby = flatten_ruby(vi)
                if RUBY_BRACKET.search(vi):
                    rep.add('problem', tab, ln, cat, 'a ≪ or ≫ without its partner: the game would stop with a ruby error')
                    continue
            new, bad = enc.convert(vi, plain=u.category in NATIVE)
            if bad:
                rep.add('problem', tab, ln, cat, 'characters Shift-JIS cannot hold: ' + ' '.join(bad))
                continue
            glued = 0
            if u.category in ('dialogue', 'thought', 'narration'):
                new, glued = GLUED_NAMES.subn(lambda m: m.group(1) + enc.map.get(' ', ' '), new)
            if wrapper and wrapper.marker and u.category == 'choice':
                new = wrapper.marker + new         # the blank that makes the exe centre the button text by its real width
                wrapper.marked += 1
            wide = bool(wrapper and wrapper.marker and u.bracket and u.category in ('dialogue', 'thought'))
            if u.category in LEXED:
                sp = enc.map.get(' ', ' ')
                if wide:
                    # a quoted line: every line after a break starts with the double-byte blank (the engine indents a
                    # line by the width of the first character of the line before it); it also ends the macro name
                    new = re.sub(r'(\\[rRnN])(?:' + re.escape(sp) + r')*', lambda m: m.group(1) + wrapper.marker, new)
                else:
                    # the engine reads \r (a macro) up to the first character that is not a letter or '.', so a
                    # letter right after it would be taken as part of its name: put the stand-in space between
                    new = re.sub(r'(\\[rRnN])(?=[A-Za-z.])', lambda m: m.group(1) + sp, new)
            line = lines[ln - 1].rstrip('\r')
            a, b = u.span
            quoted = u.category in ('choice',) or u.category.startswith('input')
            if quoted:
                is_q = a > 0 and line[a - 1] == '"' and line[b:b + 1] == '"'
                if '"' in new or (not is_q and re.search(r'[,()\[\]]', new)):
                    rep.add('problem', tab, ln, cat, 'a quote%s would break the script line' % ('' if is_q else ', comma or bracket'))
                    continue
            elif u.category == 'narration':
                head = new.lstrip(' \t')
                if head.startswith(('\\', '//', '/*', '#')):
                    rep.add('problem', tab, ln, cat, 'a text line cannot start with \\, //, /* or #')
                    continue
            msg = check_codes(u.jp, new) if u.category in ('dialogue', 'thought', 'narration') else ''
            if u.category in NATIVE and new != unicodedata.normalize('NFC', vi).translate(FIXES):
                msg = 'drawn by Windows, not by the game font: accents removed (%s)' % new
            if glued:
                msg = (msg + '; ' if msg else '') + 'two names the game fills in were written together: a space was put between them'
            if ruby:
                msg = (msg + '; ' if msg else '') + 'furigana markup (≪text／reading≫) was reduced to its text: the game draws a reading only above Japanese'
            left = enc.separators(new) if u.category in LEXED else []
            if left:
                rep.cut += 1
                msg = (msg + '; ' if msg else '') + 'the game would cut the line at %s (not in --map); only the part before it shows' % (
                    ' '.join(repr(c) for c in left))
            if u.bracket and new.endswith(ysheet.CLOSE[u.bracket]):
                msg = (msg + '; ' if msg else '') + 'ends with the closing bracket (it is added automatically)'
            boxes = [new]
            if wrapper and u.category in ('dialogue', 'thought', 'narration'):
                # a quoted line is indented under its opening bracket, and the closing bracket is added after the text
                ind = len(u.bracket.encode('cp932')) * 11 if u.bracket else 0
                boxes = wrapper.pages(new, ind, ind, wide)
                new = boxes[0]
                if len(boxes) > 1:
                    # one text line per box, each followed by a blank line (the engine waits for a click there); the
                    # speaker and the opening bracket are written again, so every box is a line of its own
                    close = ysheet.CLOSE[u.bracket] if u.bracket and line[b:b + 1] == ysheet.CLOSE[u.bracket] else ''
                    eol = lines[ln - 1][len(line):] + '\n'
                    new = (close + eol + eol + line[:a]).join(boxes)
                    added[path][ln] = 2 * (len(boxes) - 1)
                    rep.add('split', tab, ln, cat, 'too long for %d rows: shown in %d boxes (%s rows)' % (
                        wrapper.max_lines, len(boxes), '+'.join(str(wrapper.rows(x)) for x in boxes)))
                elif wrapper.max_lines and wrapper.rows(new) > wrapper.max_lines:
                    msg = (msg + '; ' if msg else '') + 'takes %d rows: the game shows %d (the BackLog cuts the rest off)' % (
                        wrapper.rows(new), wrapper.max_lines)
            edits[path][ln].append((a, b, new))
            expect.append((path, ln, cat, boxes[0], k, 0))
            expect.extend((path, ln, cat, box, 0, n) for n, box in enumerate(boxes[1:], 1))
            if u.category == 'input_default':
                input_defaults[u.var] = (u.jp, new)
            rep.add('applied', tab, ln, cat)
            if msg:
                rep.add('warning', tab, ln, cat, msg)
    # references that must follow a translated glossary title / name-entry default
    refs = collections.Counter()
    for scr, (path, text) in scripts.items():
        for ln, raw in enumerate(text.split('\n'), 1):
            if 'TIPS.SET' not in raw and 'GO.SG.IF' not in raw:
                continue
            s = raw.rstrip('\r')
            cmd, spans = split_call(s)
            if cmd == 'TIPS.SET' and spans and tips_renames:
                a, b, _ = inner(s, spans[0])
                if s[a:b] in tips_renames:
                    edits[path][ln].append((a, b, tips_renames[s[a:b]]))
                    refs['TIPS.SET'] += 1
            elif cmd == 'GO.SG.IF' and len(spans) >= 3 and input_defaults:
                var = s[spans[0][0]:spans[0][1]].strip()
                a, b, _ = inner(s, spans[2])
                if var in input_defaults and s[a:b] == input_defaults[var][0]:
                    edits[path][ln].append((a, b, input_defaults[var][1]))
                    refs['GO.SG.IF'] += 1
    # a text that was split pushes every line below it down: the expectations name the lines of the script as written
    shifted = [(path, ln + sum(v for l, v in added[path].items() if l < ln) + 2 * n, cat, text, k)
               for path, ln, cat, text, k, n in expect]
    return scripts, edits, shifted, speaker_vi, refs


def build_story(game, scripts, edits, rep):
    """-> {entry name: new bytes} (only scripts with edits)."""
    out, arc = {}, game.archive('scenario')
    for scr, (path, text) in scripts.items():
        per = edits[path]
        if not per:
            continue
        entry = next(e for e in arc.entries if e.name.replace('\\', '/') == path)
        if text.encode('cp932') != arc.read(entry):
            rep.add('problem', scr, '', 'file', 'the script does not survive a decode/encode round trip; left unchanged')
            continue
        lines = text.split('\n')
        for ln, lst in per.items():
            core = lines[ln - 1].rstrip('\r')
            tail = lines[ln - 1][len(core):]
            prev = len(core) + 1
            for a, b, new in sorted(lst, reverse=True):
                if b > prev:
                    rep.add('problem', scr, ln, 'file', 'two edits overlap on this line')
                    break
                core = core[:a] + new + core[b:]
                prev = a
            lines[ln - 1] = core + tail
        out[path] = '\n'.join(lines)
    return out


# ---------------------------------------------------------------- bonus stories and readme
def apply_textfiles(game, tabs, enc, rep):
    """-> {path: bytes}."""
    out = {}
    files = [(tab, p, 'utf-8-sig', ysheet.bonus_line) for tab, p in game.bonus]
    files += [(ysheet.MANUAL_TAB, p, 'cp932', ysheet.manual_line) for p in game.manual[:1]]
    for tab, p, encoding, extract in files:
        if tab not in tabs:
            continue
        cols, rows = tabs[tab]
        lines, nl, bom = ysheet.read_text_file(p, encoding)
        n = 0
        for rown, row in rows:
            vi = vi_value(row, cols, 'vi_text', '\n')
            if not vi:
                continue
            ln = to_int(cell(row, cols, 'line_no'))
            cur = extract(lines[ln - 1]) if 0 < ln <= len(lines) else None
            if cur is None or clean(cur) != clean(cell(row, cols, 'jp_text')):
                rep.add('stale', tab, ln, 'text', 'the game file differs from jp_text')
                continue
            vi = unicodedata.normalize('NFC', vi).translate(FIXES)
            lines[ln - 1] = vi.replace('\n', nl) + ('\r' if lines[ln - 1].endswith('\r') else '')
            n += 1
            rep.add('applied', tab, ln, 'text')
        if n:
            text = '\n'.join(lines)
            data = None
            if encoding == 'cp932':
                try:
                    data = text.encode('cp932')
                except UnicodeEncodeError:
                    rep.add('warning', tab, '', 'file', 'the readme has characters Shift-JIS cannot hold; written as UTF-8')
            if data is None:
                data = (b'\xef\xbb\xbf' if bom or encoding == 'cp932' else b'') + text.encode('utf-8')
            out[p] = data
    return out


# ---------------------------------------------------------------- unused kanji for --suggest-map
def game_chars(game, ybn):
    used = set()
    for _, _, text in game.story_scripts():
        used.update(text)
    for S in ybn.strs.values():
        for _, s in S:
            used.update(s)
    return used


# Half-width katakana are single bytes in Shift-JIS (0xA1-0xDF), so the engine gives them a
# half-width cell, like a Latin letter. They make the best stand-ins for frequent letters. The
# order puts the ones a line-breaking rule could treat specially (punctuation, voiced marks) last.
HALF_ORDER = (list(range(0xB1, 0xDE)) + list(range(0xA6, 0xB1)) + [0xDE, 0xDF] + list(range(0xA1, 0xA6)))
OLD_FONT = 'ＭＳ 明朝'   # the game's default face name, "ＭＳ 明朝"
# Text that Windows draws itself (name-entry windows, the quit dialog, the confirmation dialogs) uses
# the system font, not the game's, so a stand-in character would show as the katakana or kanji it
# really is. Those rows get plain letters instead: accents removed, nothing mapped. Write them in
# English (or plain ASCII) in the sheet; a Vietnamese text loses its accents here and reads badly.
NATIVE = ('input_prompt', 'input_default', 'input_caption', 'exit_dialog', 'confirm_message', 'confirm_caption')


def spare_halfwidth(used):
    """Half-width katakana that appear nowhere in the game's text, best stand-ins first."""
    out = []
    for b in HALF_ORDER:
        c = bytes([b]).decode('cp932')
        if c not in used:
            out.append(c)
    return out


def apply_font(ybn, name, rep):
    """Point every place that sets the default font at `name` (a face installed in Windows)."""
    try:
        name.encode('cp932')
    except UnicodeEncodeError:
        raise SystemExit('--font: "%s" cannot be stored in Shift-JIS; use a plain ASCII name' % name)
    n = 0
    for script, S in ybn.strs.items():
        for ai, s in S:
            if s == OLD_FONT:
                err = ybn.set(script, ai, name)
                if err:
                    rep.add('problem', script, ai, 'font', err)
                else:
                    n += 1
    if not n:
        rep.add('warning', '', '', 'font', 'no string "%s" found: the game may name its font elsewhere' % OLD_FONT)
    return n


def spare_kanji(used):
    """Level-2 kanji that appear nowhere in the game's text, in Shift-JIS order."""
    out = []
    for lead in range(LEVEL2[0] >> 8, (LEVEL2[1] >> 8) + 1):
        for trail in range(0x40, 0xFD):
            code = lead << 8 | trail
            if trail == 0x7F or not LEVEL2[0] <= code <= LEVEL2[1]:
                continue
            try:
                c = bytes([lead, trail]).decode('cp932')
            except UnicodeDecodeError:
                continue
            if len(c) == 1 and '\u4e00' <= c <= '\u9fff' and c not in used:
                out.append(c)
    return out


# ---------------------------------------------------------------- main
def verify(game, out, wrote, scenario_text, ybn_new, ybn, expect, names_sorted, rep, lexed=()):
    """Re-open the written archives and check they hold exactly what was planned:
    untouched files byte for byte, patched scripts parsed again and compared."""
    bad = 0

    def fail(tab, ref, msg):
        nonlocal bad
        bad += 1
        rep.add('problem', tab, ref, 'verify', msg)

    for kind, rel in wrote:
        arc, src = ypf.Ypf(os.path.join(out, rel)), game.archive(kind)
        if [e.name for e in arc.entries] != [e.name for e in src.entries]:
            fail(kind, '', 'the file list changed')
            continue
        for e in arc.entries:
            got, norm = arc.read(e), e.name.replace('\\', '/')
            if kind == 'scenario' and norm in scenario_text:
                if got != scenario_text[norm].encode('cp932'):
                    fail(norm, '', 'written script differs from the plan')
                    continue
                units, _ = ysheet.parse_story(got.decode('cp932'), names_sorted)
                by = collections.defaultdict(list)
                for u in units:
                    by[(u.line_no, u.category)].append(u)
                for path, ln, cat, new, k in expect:
                    if path == norm and ysheet.HAS_TEXT.search(new):
                        cands = by.get((ln, cat), [])
                        if k >= len(cands) or cands[k].jp != new:
                            fail(norm, ln, 'the line does not read back as the translation')
            elif kind == 'ysbin' and e.name in ybn_new:
                if got != ybn_new[e.name]:
                    fail(e.name, '', 'written script differs from the plan')
                    continue
                z = ystb.Ystb(got, ybn.key)
                o = ybn.Y[e.name]
                changed = {ai for (sc, ai) in ybn.expect if sc == e.name}
                for (sc, ai), text in ybn.expect.items():
                    if sc == e.name and z.string(ai) != text:
                        fail(e.name, ai, 'written string differs from the plan')
                for (sc, ai), value in ybn.int_expect.items():
                    if sc == e.name and z.integer(ai) != value:
                        fail(e.name, ai, 'written integer differs from the plan')
                if len(z.args) != len(o.args) or z.insts != o.insts:
                    fail(e.name, '', 'script structure changed')
                if any(sc == e.name for sc, _ in ybn.lit_expect):
                    # strings inside expressions: every string token must read back as planned, in the same order
                    wanted = {off: t for (sc, off), t in ybn.lit_expect.items() if sc == e.name}
                    wanted.update({o.args[ai][3]: t for (sc, ai), t in ybn.expect.items() if sc == e.name})
                    if [t for _, t in z.literals()] != [wanted.get(off, t) for off, t in o.literals()]:
                        fail(e.name, '', 'a string inside an expression does not read back as planned')
                if e.name in lexed and not lexfix.is_patched(z):
                    fail(e.name, '', 'the lexer change did not read back')
                for i in range(len(o.args)):
                    if i not in changed and o.string(i) != z.string(i) and not any(j in changed for j in o.shared(i)):
                        fail(e.name, i, 'an untouched string changed')
                        break
                # every argument keeps its kind; a jump keeps its target; data nobody edited keeps its bytes
                edits = o._edits()
                for i, (u, w) in enumerate(zip(o.args, z.args)):
                    if (u[0], u[1]) != (w[0], w[1]):
                        fail(e.name, i, 'an argument changed kind')
                        break
                    if (u[0], u[1]) == (0, 0):
                        if u[2] != w[2]:
                            fail(e.name, i, 'a jump target changed (%d -> %d)' % (u[2], w[2]))
                            break
                    elif not any(s < u[3] + u[2] and u[3] < en for s, en, _ in edits) and                             o.res[u[3]:u[3] + u[2]] != z.res[w[3]:w[3] + w[2]]:
                        fail(e.name, i, 'data nobody edited changed')
                        break
            elif got != src.read(src.by_name[e.name]):
                fail(e.name, '', 'an untouched file changed')
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description='Apply a filled translation sheet to a YU-RIS game (writes a patch folder).')
    ap.add_argument('--sheet', required=True, help='the filled .xlsx sheet')
    ap.add_argument('--game', required=True, help='game folder (never modified)')
    ap.add_argument('--out', help='folder for the patched files (required with --apply)')
    ap.add_argument('--apply', action='store_true', help='write the files (default is a dry run)')
    ap.add_argument('--map', help='JSON {"char": "replacement"} for characters Shift-JIS cannot hold')
    ap.add_argument('--suggest-map', metavar='FILE', help='write a suggested map for the unencodable characters of the sheet, then stop')
    ap.add_argument('--no-halfwidth', action='store_true', help='with --suggest-map: use kanji only, no half-width katakana')
    ap.add_argument('--font', metavar='NAME', help='face name the game should use instead of "MS Mincho" (a font installed in Windows, plain ASCII)')
    ap.add_argument('--no-lexfix', action='store_true', help="do not extend the game's scenario lexer to read half-width katakana (see lexfix.py)")
    ap.add_argument('--no-engine-texts', action='store_true', help="leave the engine's own Windows texts in Japanese (tray menu, restore-size question, "
                    "version box, start-up errors; see enginetexts.py)")
    ap.add_argument('--wrap', metavar='WIDTHS.JSON', help='break story lines between words, with the letter widths buildfont.py --proportional wrote (see linewrap.py)')
    ap.add_argument('--wrap-grid-px', type=int, default=781, help='with --wrap: what the engine fits in a line, in its own 11 px per half-width character (default 781)')
    ap.add_argument('--wrap-prop-px', type=int, default=759, help='with --wrap: the widest a line may be drawn, with real letter widths (default 759)')
    ap.add_argument('--wrap-max-lines', type=int, default=3, help='with --wrap: rows the game shows of one text (default 3; 0 = no limit). '
                    'A text that takes more has the breaks the translator typed dropped, so a row ends only where the frame is reached')
    ap.add_argument('--split-long', action='store_true', help='with --wrap: a text that still takes more than --wrap-max-lines rows is shown in two or '
                    'more boxes instead of being cut off: its line in the script becomes one line per box, each followed by a blank line, '
                    'the speaker written again; the cuts fall after a sentence where possible, and the first box is filled as far as it goes')
    ap.add_argument('--glossary-pitch', type=int, default=10, help='with --wrap: the step the glossary window takes for every character of '
                    'a description, in px (the game has 18, one kanji; default 10, between half the font size and 1.5 times half of it)')
    ap.add_argument('--glossary-range', type=int, default=680, help='with --wrap: the width of a description\'s text buffer (the game has 600). '
                    'The engine\'s own wrap is range // pitch characters a row (the game types 33 into its screen script; applysheet writes this number there), '
                    'so that it never comes before applysheet breaks a row; default 680')
    ap.add_argument('--glossary-px', type=int, default=592, help='with --wrap: the widest a description row may be drawn, in px (default 592)')
    ap.add_argument('--glossary-title-range', type=int, default=560, help='with --wrap: the width of an entry\'s heading (the game has 400; '
                    '"Năm Đại Gia Tộc Công Tước" is 403 px at its size 30)')
    ap.add_argument('--glossary-list-px', type=int, default=196, help='with --wrap: the list of entries on the left is drawn into a 210 px picture that cuts '
                    'a longer title off; its font size (the game has 20) is made the largest at which every translated title fits this width '
                    '(default 196: the picture cuts off at about 200; 0 = leave the size alone)')
    ap.add_argument('--glossary-list-size', type=int, default=0, help='with --wrap: use this font size for the list of entries instead of fitting it')
    ap.add_argument('--no-glossary-fit', action='store_true', help='with --wrap: leave the glossary window alone (letters 18 px apart)')
    ap.add_argument('--report', help='CSV of skipped rows and warnings (default: <out>/applysheet_report.csv with --apply)')
    ap.add_argument('--newline', metavar='CODE', help='what a line break typed inside a vi_text cell becomes, e.g. "\\r"')
    ap.add_argument('--strict', action='store_true', help='write nothing unless every filled row can be applied')
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if a.apply and not a.out:
        ap.error('--apply needs --out')
    game = ysheet.Game(a.game)
    if a.out and os.path.realpath(a.out) == os.path.realpath(game.root):
        raise SystemExit('--out must not be the game folder: the patch is written beside it, never over it')
    enc = Encoder(load_map(a.map) if a.map else None)
    nl = a.newline
    rep = Report()
    tabs = read_sheet(a.sheet)
    ybn = Ybn(game)

    if a.split_long and not (a.wrap and a.wrap_max_lines):
        ap.error('--split-long needs --wrap and a --wrap-max-lines above 0')
    wrapper = None
    if a.wrap:
        stored = lambda chars: ''.join(enc.map.get(c, c) for c in chars)       # how the game holds punctuation and quotes
        wrapper = linewrap.Wrapper(a.wrap, enc.map.get(' ', ' '), a.wrap_grid_px, a.wrap_prop_px, max_lines=a.wrap_max_lines,
                                   split=a.split_long, sentence_end=stored(linewrap.SENTENCE_END), pause=stored(linewrap.PAUSE),
                                   closer=stored(linewrap.CLOSER), pairs=tuple((stored(o), stored(c)) for o, c in linewrap.PAIRS))
    fit, gloss = None, {}
    if wrapper and not a.no_glossary_fit:
        size = glossary_size(ybn)
        if size is None:
            rep.add('warning', 'Glossary', '', 'layout', 'the glossary window was not found in ysbin.ypf: its letters keep the 18 px step')
        else:
            low, high = (size + 1) // 2, size * 3 // 4 + 1       # what exepatch.py's hook 1 follows (see GLOSS_MIN_STEP)
            if not low <= a.glossary_pitch <= high:
                ap.error('--glossary-pitch must be %d..%d for a font size of %d (exepatch.py only follows a step of about the width '
                         'of the letter)' % (low, high, size))
            capacity = a.glossary_range // a.glossary_pitch
            fit = lambda text: wrapper.block(text, size, a.glossary_px, capacity - 2)
            gloss = {GLOSS_TEXT_PITCH: a.glossary_pitch, GLOSS_TEXT_RANGE: a.glossary_range, GLOSS_TITLE_RANGE: a.glossary_title_range}
    tips = apply_glossary(ybn, tabs, enc, rep, nl, fit)
    columns = None
    if gloss:
        list_size = a.glossary_list_size
        if not list_size and a.glossary_list_px:
            current = glossary_value(ybn, GLOSS_LIST_SIZE[0])
            if current:
                list_size = glossary_list_size(wrapper, list(tips.values()), current, a.glossary_list_px)
        if list_size:
            gloss.update({n: list_size for n in GLOSS_LIST_SIZE})
        gloss = apply_glossary_layout(ybn, rep, gloss)
        columns = apply_glossary_columns(ybn, rep, capacity)
    scripts, edits, expect, speaker_vi, refs = apply_story(game, tabs, enc, rep, nl, tips, wrapper)
    apply_names(ybn, tabs, enc, rep, nl, speaker_vi)
    apply_system(ybn, tabs, enc, rep, nl)
    if not a.no_engine_texts:
        enginetexts.apply(ybn, rep)
    texts = apply_textfiles(game, tabs, enc, rep)
    if a.font:
        print('font: %d place(s) now name "%s"' % (apply_font(ybn, a.font, rep), a.font))
    lexed = set()
    if any(len(v.encode('cp932')) == 1 for v in enc.map.values()):   # half-width katakana stand-ins
        if a.no_lexfix:
            rep.add('warning', '', '', 'lexer', "half-width katakana stand-ins end a word in the game's scenario lexer: only the text before the first one shows (--no-lexfix)")
        else:
            where = [n for n, y in ybn.Y.items() if any(lexfix.find(y))]
            n = lexfix.patch(ybn.Y)
            if n:
                lexed = set(where)
                print('lexer: %d expression(s) extended so half-width katakana belong to a word (%s)' % (n, ', '.join(sorted(lexed))))
            else:
                rep.add('warning', '', '', 'lexer', 'the scenario lexer was not found in ysbin.ypf (a different game?): story lines with half-width katakana stand-ins would show only their first word')

    if a.suggest_map:
        used = game_chars(game, ybn)
        # letters Shift-JIS lacks, and the spaces and punctuation the game's lexer would cut a line at
        count = enc.bad + enc.sep
        bad = [c for c, _ in sorted(count.items(), key=lambda kv: (-kv[1], kv[0])) if c not in enc.map]
        half = [] if a.no_halfwidth else spare_halfwidth(used)
        spare = spare_kanji(used)
        if len(bad) > len(half) + len(spare):
            raise SystemExit('%d characters to map, only %d unused stand-ins available' % (len(bad), len(half) + len(spare)))
        # the most frequent characters take the half-width cells, the rest take kanji
        subs = half[:len(bad)] + spare[:max(0, len(bad) - len(half))]
        with open(a.suggest_map, 'w', encoding='utf-8') as f:
            json.dump(dict(zip(bad, subs)), f, ensure_ascii=False, indent=1)
        nh = min(len(bad), len(half))
        print('%d characters need a replacement (%d letters Shift-JIS lacks, %d spaces and punctuation marks); suggestions written to %s' % (
            len(bad), sum(1 for c in bad if c in enc.bad), sum(1 for c in bad if c in enc.sep), a.suggest_map))
        print('  %d most frequent -> half-width katakana (%.1f%% of the occurrences), %d -> unused kanji' % (
            nh, 100.0 * sum(count[c] for c in bad[:nh]) / max(1, sum(count[c] for c in bad)), len(bad) - nh))
        return 0
    if enc.map:
        used = game_chars(game, ybn)
        clash = sorted(v for v in enc.map.values() if v in used)
        if clash:
            rep.add('warning', '', '', 'map', 'replacement kanji also used by the game text, those places would change too: ' + ' '.join(clash))

    scenario_text = build_story(game, scripts, edits, rep)
    ybn_new = ybn.changed()

    # ---- summary
    c = rep.count
    print('rows applied: %d (%d with a warning)   skipped: stale %d, problem %d   ignored: %d' % (
        c['applied'], c['warning'], c['stale'], c['problem'], c['ignored']))
    if wrapper:
        print('line breaks inserted between words: %d' % wrapper.breaks)
        print('texts that lost a typed break which only copied a Japanese wrap (it followed a stretch of more than one row): %d' %
              wrapper.reflowed)
        if wrapper.max_lines:
            print('texts that took more than %d rows: typed breaks dropped in %d, still too long in %d (see the report)' % (
                wrapper.max_lines, wrapper.flattened, wrapper.overlong))
            if wrapper.split:
                print('texts shown in more than one box: %d (%d boxes added, see "split" in the report)' % (wrapper.paged, wrapper.boxes_added))
        if wrapper.marker:
            print('choices started with the centring marker: %d' % wrapper.marked)
        if fit:
            print('glossary: %d row break(s) put between words in the descriptions; window values: %s' % (
                wrapper.block_breaks, ', '.join(['@T(91,%d) %d -> %d' % (n, o, v) for n, (o, v) in sorted(gloss.items())] +
                                                (['characters per row %d -> %d' % columns] if columns else [])) or 'unchanged'))
    print('would change: %d story script(s), %d compiled script(s), %d text file(s)' % (len(scenario_text), len(ybn_new), len(texts)))
    if refs:
        print('references rewritten: ' + ', '.join('%s x%d' % kv for kv in sorted(refs.items())))
    if rep.cut:
        print('WARNING: %d story line(s) hold a space or punctuation mark that is not in --map. The game would cut such a line there '
              '(only the first word shows). Run --suggest-map again: it now includes them.' % rep.cut)
    for status, tab, ref, cat, msg in [r for r in rep.rows if r[0] in ('problem', 'stale')][:15]:
        print('  %s  %s %s [%s] %s' % (status, tab, ref, cat, msg))
    if c['problem'] + c['stale'] > 15:
        print('  ... %d more in the report' % (c['problem'] + c['stale'] - 15))
    if a.strict and c['problem'] + c['stale']:
        if a.report:
            rep.write(a.report)
        print('--strict: nothing written')
        return 1
    if not (scenario_text or ybn_new or texts):
        if a.report:
            rep.write(a.report)
        print('nothing to apply: no filled vi_text row could be used')
        return 0
    if not a.apply:
        if a.report:
            rep.write(a.report)
        print('dry run: nothing written (add --apply --out <folder> to write the patch)')
        return 0

    # ---- write
    wrote = []   # (archive name or 'text', path relative to the game folder)
    out = os.path.abspath(a.out)
    for kind, src, repl in (
            ('scenario', game.archive('scenario'), {e.name: scenario_text[e.name.replace('\\', '/')].encode('cp932')
                                                    for e in game.archive('scenario').entries
                                                    if e.name.replace('\\', '/') in scenario_text}),
            ('ysbin', ybn.arc, ybn_new)):
        if repl:
            dst = os.path.join(out, game.rel(src.path))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            src.write(dst, repl)
            wrote.append((kind, game.rel(src.path)))
    for p, data in texts.items():
        dst = os.path.join(out, game.rel(p))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        with open(dst, 'wb') as f:
            f.write(data)
        wrote.append(('text', game.rel(p)))
    ours = {os.path.normcase(os.path.join(out, rel)) for _, rel in wrote}
    stale = sorted(os.path.relpath(os.path.join(r, n), out) for r, _, ns in os.walk(out) for n in ns
                   if os.path.normcase(os.path.join(r, n)) not in ours and not n.lower().endswith('.csv'))
    if stale:
        print('WARNING: %s already held file(s) this run did not write, left over from an earlier run; '
              'do not install them with this patch:' % out)
        for rel in stale:
            print('   ' + rel)
    bad = verify(game, out, [w for w in wrote if w[0] != 'text'], scenario_text, ybn_new, ybn, expect,
                 sorted(ysheet.load_names(game), key=len, reverse=True), rep, lexed)
    report = a.report or os.path.join(out, 'applysheet_report.csv')
    rep.write(report)
    print('wrote %d file(s) under %s' % (len(wrote), out))
    for _, rel in wrote:
        print('   ' + rel)
    print('report: %s' % report)
    if bad:
        print('VERIFY FAILED for %d item(s); do not install' % bad)
        return 1
    print('verified: every written archive re-opens and holds exactly the planned text')
    return 0


if __name__ == '__main__':
    sys.exit(main())
