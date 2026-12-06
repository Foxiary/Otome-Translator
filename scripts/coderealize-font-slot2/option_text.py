#!/usr/bin/env python3
"""
option_text.py <in SYSTEM.CPK> <out SYSTEM.CPK>

Code:Realize CHT VI mod: replace option-screen strings in
DATABASE/strOption.gstr (mod's fake encoding: VI letters at Greek/Cyrillic
code points, see videc.py). Every other file stays byte-identical.

2026-12-03: "Ảnh đại diện nhân vật chính" ran under the value pointer on the
game settings page with the slot-2 (ENG-style) font -> "Avatar nhân vật
chính". The help lines keep "ảnh đại diện nhân vật chính".
User asked: "Cài đặt tua nhanh・Tự động phát" -> "Cài đặt tua nhanh/tự động phát".
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'engines', 'otomate', 'tools'))
import cpk                                                   # noqa: E402
import gbnl                                                  # noqa: E402

GSTR = 'DATABASE/strOption.gstr'
REPL = {
    'Уnh ⑰Εi diγn nhΛn vΚt chζnh': 'Avatar nhΛn vΚt chζnh',   # Ảnh đại diện nhân vật chính
    # Cài đặt tua nhanh・Tự động phát -> Cài đặt tua nhanh/tự động phát
    'CΑi ⑰Πt tua nhanh・TК ⑰Ёng phΒt': 'CΑi ⑰Πt tua nhanh/tК ⑰Ёng phΒt',
}


def main():
    src, dst = sys.argv[1:3]
    m = cpk.CPK(src)
    rows = {f: r for _, f, r in m.files()}
    g = gbnl.GBNL(m.read(rows[GSTR]))
    have = set(g.strings().values())
    for old in REPL:
        assert old in have, f'not in {GSTR}: {old!r}'
    new = g.build(REPL)
    m.repack(dst, {GSTR: new}, verbose=False)
    o = cpk.CPK(dst)
    b = {f: r for _, f, r in o.files()}
    for f in rows:
        if f != GSTR:
            assert m.read(rows[f], False) == o.read(b[f], False), f
    after = set(gbnl.GBNL(o.read(b[GSTR])).strings().values())
    for old, nw in REPL.items():
        assert nw in after and old not in after
    print(f'{GSTR}: {len(REPL)} string(s) replaced')


if __name__ == '__main__':
    main()
