# -*- coding: utf-8 -*-
"""build_script.py - text/script.tsv or the workbook -> script.membody + script.memfs.

    python build_script.py --jp <folder with the original script.*> --sheet <script.tsv | .xlsx> --out <mod>/romfs/common
                           [--text <folder with the *.tsv>] [--font standard.font.memfs] [--report x.csv]

Replaces build_membody.py / build_membody_v3.py. What those did wrong:
  - they looked for each script's position in script.memfs as a pair of u32 only.
    The first nine scripts (the whole opening) are stored as u16, so they were
    "kept", and once they moved the game read them from the wrong place: freeze.
    Here the index is read as the RSON it is and written anew, u16 -> u32 where needed.
  - they moved each string but left its byte length in the string table as it was
    for the Japanese: the game got cut or garbage strings: text gone.
    Here the whole table is rebuilt.
"""
import argparse
import collections
import csv
import os
import re
import struct
import sys
import zlib

from magia_text import (JP, TEXT, Ruler, body, colours, fix_quotes, strip_tags, suffix, symbols, tidy, variants, wrap, POS, RUBY)
import kuv
import memfs
import patch


def tsv(path):
    """{first column: second column}; \\n in a cell is a line break, # starts a comment line."""
    out = collections.OrderedDict()
    if os.path.isfile(path):
        for n, line in enumerate(open(path, encoding='utf-8-sig'), 1):
            line = line.rstrip('\r\n')
            if not line.strip() or line.startswith('# '):
                continue
            c = line.split('\t')
            if len(c) < 2:
                raise SystemExit('%s:%d: thieu cot' % (path, n))
            out[c[0].replace('\\n', '\n')] = c[1].replace('\\n', '\n')
    return out


def mark(jp):
    """Short check value of a Japanese line, blanks left out: tells whether a row still belongs to its line."""
    return '%08x' % zlib.crc32(re.sub(r'\s', '', jp).encode('utf-8'))


def read_xlsx(path):
    """The workbook -> {id: (mark of the Japanese, English)}."""
    import openpyxl
    out = {}
    for ws in openpyxl.load_workbook(path, read_only=True).worksheets:
        for r in ws.iter_rows(min_row=2, values_only=True):
            if r and r[0] and '|' in str(r[0]):
                out[str(r[0])] = (mark(r[1] or ''), r[2] or '')
    return out


def read_tsv(path):
    """script.tsv (id, mark, English) -> the same."""
    out = {}
    with open(path, encoding='utf-8-sig') as f:
        for n, line in enumerate(f, 1):
            c = line.rstrip('\r\n').split('\t')
            if line.startswith('#') or c == ['']:
                continue
            if len(c) != 3:
                raise SystemExit('%s:%d: can 3 cot (id, ma kiem, tieng Anh)' % (path, n))
            out[c[0]] = (c[1], c[2])
    return out


class Sheet(object):
    def __init__(self, rows, text_dir):
        self.rows = rows
        t = lambda n: tsv(os.path.join(text_dir, n))
        self.fix = t('lines.tsv')            # id or JP string -> English, wins over the sheet
        self.names = t('names.tsv')          # speaker name -> English
        self.choices = t('choices.tsv')
        self.terms = t('terms.tsv')          # dictionary term, no ruby -> English
        self.first = t('main.tsv').get('ルチア')      # the heroine's default first name
        self.swaps = []                      # replace.tsv: regex, text, needed Japanese
        p = os.path.join(text_dir, 'replace.tsv')
        for l in (open(p, encoding='utf-8-sig') if os.path.isfile(p) else ()):
            c = l.rstrip('\r\n').split('\t')
            if len(c) > 1 and not l.startswith('# '):
                self.swaps.append((re.compile(c[0]), c[1], c[2] if len(c) > 2 else ''))
        self.used = set()

    def line(self, rid, jp):
        flat = jp.replace('\r\n', '\n')
        for k in (rid, flat):
            if k in self.fix:
                self.used.add(k)
                return self.fix[k]
        r = self.rows.get(rid)
        en = r[1] if r and r[0] == mark(jp) else None
        if not en:
            return symbols(jp)
        plain = RUBY.sub('', jp)
        for pat, new, need in self.swaps:
            if not need or need in plain:
                en = pat.sub(new, en)
        return en


class Boxes(object):
    """How wide a line may be in each kind of window, in the font's own pixels."""

    def __init__(self, window, lines, bubble, bubble_lines, black):
        self.window, self.lines, self.bubble, self.bubble_lines, self.black = window, lines, bubble, bubble_lines, black


def frames(d):
    """{string index: 'bubble' | 'window'} from the WinFrame calls before each message."""
    strs = kuv.parse(d)[1]
    style, out = '0', {}
    for name, args, _ in kuv.push_args(d):
        a = [strs[i] for i, _p in args]
        if name == 'WinFrame' and a[0] == 'ON' and len(a) > 1:
            style = a[1]
        elif name in ('NameMess', 'GuideMess'):
            out.setdefault(args[-1][0], style)
    return out


ICON = 1095         # the waiting icon starts here: beside a window's third line, beside the last line on an afterword page


def clear_of_icon(t, ls, ruler, width, page):
    """The lines `ls` of text `t`, laid out again if the waiting icon would cover the end of one."""
    free = lambda x: len(x) <= 3 and ruler(x[-1] if page or len(x) == 3 else '') <= ICON
    if free(ls):
        return ls
    tries = [(ICON, None), (width, (width, ICON))] if page else []
    tries += [(width, (width + k, width + k, ICON)) for k in (0, 45, 90)]
    for w, limits in tries:
        x = wrap(t, ruler, w, limits=limits)
        if free(x):
            return x
    return None


def message(en, jp, ruler, width, lines, log, where, page=False):
    """The finished string of a NameMess / GuideMess."""
    tail = suffix(jp)
    if re.search(r'#T[FL][12]', jp):
        a, b = variants(en) if re.search(r'#T[FL][12]', en) else (en, en)
        a, b = body(a, jp), body(b, jp)
        if a == b:
            tail = '\r\n' if tail.endswith('\n') else ''
            texts = [('', a)]
        else:
            k = 'L' if '#TL1' in jp else 'F'
            texts = [('#T%s1' % k, a), ('#T%s2' % k, b)]
            tail = '#T0'
    else:
        texts = [('', body(en, jp))]
    out = []
    for tag, t in texts:
        ls = wrap(t, ruler, width)
        if lines == 3:
            x = clear_of_icon(t, ls, ruler, width, page)
            if x is None:
                x = wrap(t, ruler, width, limits=(width + 90, width + 90, width))
                x = x if len(x) <= lines else ls
                if len(x) <= lines:
                    log.append(('bieu tuong cho che chu', where, len(x), t))
            ls = x
        if len(ls) > lines:
            log.append(('dai qua %d dong' % lines, where, len(ls), t))
        out.append(tag + '\r\n'.join(ls))
    pos = ''.join(POS.findall(jp)[:1])
    return pos + '\r\n'.join(out) + ('\r\n' if tail == '#T0' else '') + tail


def name_check(strs, calls, first):
    """What to change in common.tat so that a player with an older save still hears the default name.

    Lines that say the heroine's name are recorded twice, with and without it, and
    CHECK_HEROINE_NAME picks the take: with, if her name is the default one. The
    default it compares with comes out of the system save, so a save the game made
    before this mod still says ルチア there: "Lucia" then counts as a name of the
    player's own and nobody ever says it. The check runs at the start of every
    chapter; here it takes the save's default name and the mod's alike. The two
    flags it also sets are read nowhere, their calls are used for the second look.

    strs, calls: the script's strings and kuv.push_args. -> [(code position of a push, new string)]"""
    want = [('Mov', 'GAMEFLAG_IS_DEFAULT_FIRSTNAME', '1'), ('Mov', 'GAMEFLAG_IS_DEFAULT_LASTNAME', '1'),
            ('Mov', 'GAMEINT_OutputTextAndSoundType', '0'),
            ('If', 'Endif_check_firstname', '(GAMESTR_HeroineFirstName == SYSTEMSTR_CONST_DefaultHeroineFirstName)'),
            ('Mov', 'GAMEFLAG_IS_DEFAULT_FIRSTNAME', '0'), ('Add', 'GAMEINT_OutputTextAndSoundType', '1'),
            ('If', 'Endif_check_lasttname', '(GAMESTR_HeroineLastName == GAMESTR_CONST_DefaultHeroineLastName)'),
            ('Mov', 'GAMEFLAG_IS_DEFAULT_LASTNAME', '0'), ('Add', 'GAMEINT_OutputTextAndSoundType', '2')]
    now = {0: ('Mov', 'GAMESTR_Reserved_0', first),
           4: ('If', 'Endif_check_firstname', '(GAMESTR_HeroineFirstName == GAMESTR_Reserved_0)'),
           7: ('If', 'Endif_check_lasttname', '(GAMESTR_HeroineLastName == SYSTEMSTR_CONST_DefaultHeroineLastName)')}
    have = [(f,) + tuple(strs[i] for i, _p in args) for f, args, _o in calls]
    at = [i for i in range(len(have)) if have[i:i + len(want)] == want]
    if len(at) != 1:
        raise SystemExit('common.tat: khong thay CHECK_HEROINE_NAME nhu ban goc')
    out = []
    for k, new in now.items():
        _f, args, end = calls[at[0] + k]
        # the name of the function is the push right before the call
        out += [(pos, s) for pos, s, old in zip([end - 5] + [p for _i, p in args], new, want[k]) if s != old]
    return out


def make_edit(jp_arc, sheet, ruler, box, log):
    raws = dict((memfs.script_name(p), jp_arc.raw(p)) for p in jp_arc.entries)

    def edit(nm, strs):
        d = raws[nm]
        h, js, _ = kuv.parse(d)
        rid = lambda i: '%s|%x' % (nm[:-4], h[16] + struct.unpack_from('<2I', d, h[10] + 8 * i)[0])
        style = frames(d)
        role = {}
        for name, args, _o in kuv.push_args(d):
            for k, (i, _p) in enumerate(args):
                r = {('NameMess', 0): 'name', ('NameMess', 1): 'text', ('GuideMess', 0): 'text',
                     ('SltAdd', 2): 'choice'}.get((name, k))
                if name == 'Mov' and k == 1 and js[args[0][0]] == 'GAMESTR_DictWords':
                    r = 'term'
                role.setdefault(i, set()).add(r or 'other')
        out = list(js)
        for i, s in enumerate(js):
            if not re.search('[^\x00-\x7f]', s) and '${' not in s:
                continue
            rs = role.get(i, set())
            use = rs - {'other'}
            if not use:
                if JP.search(s):
                    log.append(('khong ro dung lam gi', rid(i), 0, s))
                continue
            if len(use) > 1 or 'other' in rs:
                log.append(('dung cho nhieu viec: ' + '+'.join(sorted(rs)), rid(i), 0, s))
            if use == {'name', 'term'}:                 # the key must equal the glossary's term
                use = {'term'}
            r = use.pop() if len(use) == 1 else 'text'
            if r in ('name', 'choice', 'term'):
                m = re.match(r'(【CH?\d+】)?(.*)$', s, re.S)
                table = {'name': sheet.names, 'choice': sheet.choices, 'term': sheet.terms}[r]
                en = table.get(m.group(2).rstrip('\r\n'))       # one button ends with a stray CR
                if en is None and r == 'choice' and sheet.rows.get(rid(i), ('', ''))[1]:
                    en = tidy(sheet.rows[rid(i)][1])
                    if en.endswith('.') and not en.endswith('...'):
                        en = en[:-1]
                if en is None:
                    log.append(('chua dich ' + r, rid(i), 0, s))
                    continue
                out[i] = (m.group(1) or '') + en
            else:
                en = sheet.line(rid(i), s)
                if en is None:
                    log.append(('chua dich', rid(i), 0, s))
                    continue
                st = style.get(i, '0')
                width, lines = box.window, box.lines      # WinFrame 4: the bubble is a picture, the text is for the log
                if POS.search(s):
                    width, lines = box.black, 9
                out[i] = message(en, s, ruler, width, lines, log, rid(i), st == '3')
        if nm == 'common.tat':
            return out, name_check(js, kuv.push_args(d), sheet.first)
        return out
    return edit


def check_tags(jp, en):
    """Tags the engine reads must come in pairs and match the JP kind."""
    bad = []
    if len(re.findall(r'#C\(TR,0x', en)) != en.count('#C(TR,prev)'):
        bad.append('#C khong dong')
    if ('#KW' in jp) != ('#KW' in en):
        bad.append('#KW')
    if bool(POS.search(jp)) != bool(POS.search(en)):
        bad.append('#P')
    left = re.sub(r'#P\(\d+,\d+\)|#C\(TR,(?:0x[0-9a-f]+|prev)\)|#KW|#T[FL][12]|#T0|\$\{(?:First|Last)Name\}', '', en)
    if re.search(r'#[A-Z]|\$|\{|\}', left):
        bad.append('tag la: ' + left[:60])
    if JP.search(left):
        bad.append('con tieng Nhat')
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--jp', required=True)
    ap.add_argument('--sheet', default=os.path.join(TEXT, 'script.tsv'))
    ap.add_argument('--out', required=True)
    ap.add_argument('--text', default=TEXT)
    ap.add_argument('--font', required=True)
    ap.add_argument('--report')
    ap.add_argument('--window', type=int, default=1160)
    ap.add_argument('--lines', type=int, default=3)
    ap.add_argument('--bubble', type=int, default=440)
    ap.add_argument('--bubble-lines', type=int, default=4)
    ap.add_argument('--black', type=int, default=1000)
    a = ap.parse_args()

    jp = memfs.Archive(os.path.join(a.jp, 'script.memfs'), os.path.join(a.jp, 'script.membody'))
    rows = (read_tsv if a.sheet.lower().endswith('.tsv') else read_xlsx)(a.sheet)
    sheet = Sheet(rows, a.text)
    ruler = Ruler(a.font)
    log = []
    body_, mem, rep = patch.build(jp, jp, restore=False, untag_offscreen=False,
                                  edit=make_edit(jp, sheet, ruler, Boxes(a.window, a.lines, a.bubble, a.bubble_lines, a.black), log))
    problems = patch.verify(body_, mem, jp, {}, check_tags=False)
    out = memfs.Archive(data=(mem, body_))
    n = same = 0
    for p in jp.entries:
        d = jp.raw(p)
        if not kuv.is_kuv(d):
            if out.raw(p) != d:
                problems.append('%s bi doi' % p)
            continue
        js, es = kuv.parse(d)[1], kuv.parse(out.raw(p))[1]
        for i, (j, e) in enumerate(zip(js, es)):
            if j != e:
                n += 1
                for b in check_tags(j, e):
                    problems.append('%s #%d %s: %r' % (memfs.script_name(p), i, b, e[:90]))
    kinds = collections.Counter(re.sub(r'\d+', 'N', x[0]) for x in log)
    print('%d chuoi da doi; noi rong u16 -> u32: %d muc; membody %d -> %d byte' % (
        n, len(rep['widened']), len(jp.body), len(body_)))
    print('bao cao:', dict(kinds), '| ky tu font khong co:', ruler.missing)
    for k in [k for k in sheet.fix if k not in sheet.used]:
        print('lines.tsv: khong dung den', repr(k)[:80])
    if a.report:
        with open(a.report, 'w', newline='', encoding='utf-8-sig') as f:
            csv.writer(f).writerows([('kind', 'id', 'n', 'text')] + log)
    if problems:
        print('KIEM TRA LOI (%d):' % len(problems))
        for x in problems[:40]:
            print('  ' + x)
        return 1
    print('kiem tra: OK - code giong ban goc, moi muc trong index tro dung script')
    patch.write_files(a.out, (('script.membody', body_), ('script.memfs', mem)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
