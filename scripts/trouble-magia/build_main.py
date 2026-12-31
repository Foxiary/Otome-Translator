# -*- coding: utf-8 -*-
"""build_main.py - put the English of names.tsv, main.tsv and glossary.tsv into the game's program.

    python build_main.py --jp <original exefs/main> --out <mod>/exefs/main --font <ui.font.memfs> [--text text]

A string is never written over: the English goes to a new area behind the
program's data and every pointer to the Japanese is turned to it (engines/rrlib/tools/exetext.py).
Text the player never sees (script compiler errors, file names) stays as it is.
"""
import argparse
import collections
import os
import re
import struct
import sys

from magia_text import TEXT, RUBY, Ruler, tidy, wrap
import exetext
from build_script import tsv

GLOSSARY = 0x5131F0          # {u32 heading kana, u32 0, term, description, 0}
ENTRIES = 153
# The dictionary's ten tabs were the rows of the kana table; its entries are now
# sorted A-Z and each tab holds the letters below (art/draw_ui.py draws them).
TABS = [('あ', 'AB'), ('か', 'CD'), ('さ', 'EF'), ('た', 'GHIJ'), ('な', 'KL'),
        ('は', 'M'), ('ま', 'NOPQ'), ('や', 'R'), ('ら', 'S'), ('わ', 'TUVWXYZ')]


def sort_key(term):
    t = re.sub(r'^(The|A|An) ', '', term)
    return re.sub(r"[^A-Z0-9 ]", '', t.upper())


def tab(term):
    c = sort_key(term)[0]
    return ord(next((k for k, letters in TABS if c in letters), TABS[0][0]))
QUIET = re.compile('エラー|不正|行目|バイトコード|ポリゴン|頂点|チャンク|LWO|JSON|未定義|ファイル|読み取り|警告|呼び出し|グローバル|関数|'
                   r'エラー箇所|対応|マップ|乗倍|1024の|64bit|必須|^】|^【C')


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--jp', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--font', required=True)
    ap.add_argument('--text', default=TEXT)
    ap.add_argument('--dict-width', type=int, default=670)
    a = ap.parse_args()
    raw = open(a.jp, 'rb').read()
    exe = exetext.Exe(raw)
    ruler = Ruler(a.font)
    t = lambda n: tsv(os.path.join(a.text, n))
    texts = dict(t('names.tsv'))
    texts.update(t('main.tsv'))
    writes, left = {}, []
    img = exe.img
    gl = [l.rstrip('\r\n').split('\t') for l in open(os.path.join(a.text, 'glossary.tsv'), encoding='utf-8-sig')
          if l.strip() and not l.startswith('#')]
    if len(gl) != ENTRIES:
        raise SystemExit('glossary.tsv: %d muc, phai la %d' % (len(gl), ENTRIES))
    terms = tsv(os.path.join(a.text, 'terms.tsv'))
    slots = [struct.unpack_from('<2I2Q', img, GLOSSARY + 32 * i) for i in range(ENTRIES)]
    for i, (n, term, desc) in enumerate(gl):
        kana, zero, pt, pd = slots[i]
        if int(n) != i or zero or pt not in exe.strings or pd not in exe.strings:
            raise SystemExit('glossary %d: bang khong dung cho' % i)
        if terms.get(RUBY.sub('', exe.strings[pt])) != term:
            raise SystemExit('terms.tsv khac glossary.tsv: %r' % term)
        if [len(exe.refs[p]) for p in (pt, pd)] != [1, 1]:
            raise SystemExit('glossary %d: chuoi dung o cho khac nua, khong sap xep lai duoc' % i)
    order = sorted(gl, key=lambda g: (sort_key(g[1]), int(g[0])))
    words = [(GLOSSARY + 32 * i, tab(g[1])) for i, g in enumerate(order)]
    if [w for _, w in words] != sorted(w for _, w in words):
        raise SystemExit('tab khong theo thu tu')
    # The dictionary's list cuts a term of 14 characters or more down to 12 + an
    # ellipsis (full-width letters); the row holds 30 Latin ones, so: 31 -> 27.
    # cmp x9, #14 / add x8, x9, #36, #40, #44 (the last three characters kept)
    for at, old, was, now in ((0xb4064, 0xf100393f, 14, 31), (0xb4074, 0x91009128, 36, 96),
                              (0xb4084, 0x9100a128, 40, 100), (0xb408c, 0x9100b128, 44, 104)):
        if struct.unpack_from('<I', img, at)[0] != old:
            raise SystemExit('ma lenh o 0x%x khac ban game nay' % at)
        words.append((at, old + (now - was << 10)))
    for n, term, desc in order:
        if len(term) > 30 and term.find(term[24:27]) != 24:
            raise SystemExit('danh sach tu dien se cat sai: %r' % term)
    for i, (n, term, desc) in enumerate(order):
        pt, pd = slots[i][2:]
        for p, s in ((pt, term), (pd, '\n'.join(wrap(tidy(desc), ruler, a.dict_width)))):
            if writes.get(p, s) != s:
                raise SystemExit('glossary %d: chuoi dung chung' % i)
            writes[p] = s
    for p, s in exe.strings.items():
        if p in writes:
            continue
        if s in texts:
            writes[p] = texts[s]
        elif not QUIET.search(s):
            left.append((hex(p), s))
    for p, s in writes.items():
        jp = exe.strings[p]
        if re.findall(r'%\w+', jp) != re.findall(r'%\w+', s) or re.findall(r'#C\([^)]*\)', jp) != re.findall(r'#C\([^)]*\)', s):
            raise SystemExit('tag/%%ls khac ban goc: %r' % s)
        ruler(s.replace('\n', ''))
    new, where = exetext.build(exe, writes, words=words)
    bad = exetext.verify(new, exe, writes, where)
    back = exetext.Nso(new).image()
    for i, g in enumerate(order):
        k, z, pt, pd = struct.unpack_from('<2I2Q', back, GLOSSARY + 32 * i)
        if k != tab(g[1]) or exetext.read_text(back, pt) != g[1]:
            bad.append('muc tu dien %d sai: %r' % (i, g[1]))
    print('%d chuoi; con lai %d (loi trinh bien dich, khong hien trong game); ky tu font khong co: %s' % (len(writes), len(left), ruler.missing))
    if bad:
        print('LOI', bad[:20])
        return 1
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    open(a.out, 'wb').write(new)
    print('kiem tra: OK ->', a.out, len(new))
    return 0


if __name__ == '__main__':
    sys.exit(main())
