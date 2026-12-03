#!/usr/bin/env python3
"""
pack_font.py - put out/advfont1_BG2312_40_7_7.ffu into a copy of the mod's
SYSTEM.CPK (WINDOW/FONT/advfont1_BG2312_40_7_7.ffu), leaving every other file
byte-identical.

    python3 pack_font.py <installed SYSTEM.CPK> out/SYSTEM.CPK [font.ffu]

font.ffu defaults to out/advfont1_BG2312_40_7_7.ffu; pass mod_advfont1.ffu
to put the VI mod's own font back.

cpk.py writes ContentSize without the last padding and sets the Enabled*
sizes to it; the mod's own header values are put back afterwards (same as
the dictionary fix did).
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'engines', 'otomate', 'tools'))
import cpk                                                   # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
FONT = 'WINDOW/FONT/advfont1_BG2312_40_7_7.ffu'


def main():
    src, dst = sys.argv[1:3]
    font = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HERE, 'out', 'advfont1_BG2312_40_7_7.ffu')
    new_font = open(font, 'rb').read()
    m = cpk.CPK(src)
    m.repack(dst, {FONT: new_font})
    o = cpk.CPK(dst)
    if o.hdr['EtocOffset'] == m.hdr['EtocOffset']:
        buf = bytearray(o.raw)
        for k in ('ContentSize', 'EnabledPackedSize', 'EnabledDataSize'):
            o.head.patch(buf, 0, k, m.hdr[k])
        open(dst, 'wb').write(buf)
        o = cpk.CPK(dst)
    # verify: font replaced, everything else identical
    a = {f: r for _, f, r in m.files()}
    b = {f: r for _, f, r in o.files()}
    assert a.keys() == b.keys()
    same = 0
    for f in a:
        if f == FONT:
            assert o.read(b[f]) == new_font
            continue
        assert m.read(a[f], False) == o.read(b[f], False), f
        assert (a[f]['FileSize'], a[f]['ExtractSize']) == (b[f]['FileSize'], b[f]['ExtractSize']), f
        same += 1
    print(f'{FONT} replaced ({len(new_font):,} bytes); {same} other files identical')


if __name__ == '__main__':
    main()
