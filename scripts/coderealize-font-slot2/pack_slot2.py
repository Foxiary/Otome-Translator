#!/usr/bin/env python3
"""
pack_slot2.py <installed SYSTEM.CPK> <out SYSTEM.CPK> <sysfont.ffu> <slot-2 font.ffu>

Puts the slot-2 font (see font_slot2.py) behind WINDOW/FONT/sysfont.ffu:
sysfont bytes, zero padding to a 0x1000 boundary, then the slot-2 font with
its CJK ideographs/Hangul dropped except those used in the .gstr strings (drawer 1 shows Vietnamese; this keeps the
extra RAM small - slot 0 and slot 2 each load the whole file). Prints the
offset to pass to font_slot2.py. Every other file in the CPK stays
byte-identical.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'engines', 'otomate', 'tools'))
import cpk                                                   # noqa: E402
import ffu                                                   # noqa: E402

SYSFONT = 'WINDOW/FONT/sysfont.ffu'
# 2026-12-03: drawer 1 steps adv - 12 units (text_spacing.py); measured against
# the ENG option screen (same glyphs, ENG drawn 37/33 bigger) labels ran ~9%
# and help lines ~4% wide -> every advance -2, space a further -2.
ADV_DELTA = -2
SPACE_DELTA = -2


def u8char(t):
    return t.to_bytes((t.bit_length() + 7) // 8 or 1, 'big').decode('utf-8')


def drop(cp):
    if 0x3000 <= cp < 0x3100:                   # CJK punctuation, kana, ・
        return False
    return (0x2e80 <= cp < 0xa000 or 0xac00 <= cp < 0xd7b0
            or 0xf900 <= cp < 0xfb00 or cp >= 0x20000)


def subset(F, used=frozenset()):
    keep = []                                   # (u8int, glyph index)
    for s, e, b in F.ranges:
        for t in range(s, e):
            ch = u8char(t)
            if ch in used or not drop(ord(ch)):
                keep.append((t, b + t - s))
    keep.sort()
    ranges, gtab, bmp = [], bytearray(), bytearray()
    for i, (t, gi) in enumerate(keep):
        if ranges and ranges[-1][1] == t:
            ranges[-1][1] = t + 1
        else:
            ranges.append([t, t + 1, i])
        g = F.glyphs[gi]
        data = F.raw[F.off_bmp + g['off']:F.off_bmp + g['off'] + g['size']]
        adv = g['adv'] + ADV_DELTA + (SPACE_DELTA if t == 0x20 else 0)
        assert adv > 12, (hex(t), adv)
        gtab += struct.pack('<BBHI', adv, g['h'], len(data), len(bmp))
        bmp += data
    pal = F.raw[0x28:F.off_range]
    off_range = 0x28 + len(pal)
    off_gtab = off_range + len(ranges) * 12
    off_bmp = off_gtab + len(gtab)
    head = bytearray(0x28)
    struct.pack_into('<8H', head, 0, 0x4655, len(ranges), len(keep),
                     F._r6, F._r8, F._rA, F._rC, F._rE)
    struct.pack_into('<6I', head, 0x10, off_bmp + len(bmp) - 0x1a, off_range,
                     off_gtab, off_bmp, F._r20, F._r24)
    out = bytes(head) + pal + b''.join(struct.pack('<3I', *r) for r in ranges) \
        + bytes(gtab) + bytes(bmp)
    return out, len(keep)


def main():
    src, dst, sysf, f2 = sys.argv[1:5]
    sysfont = open(sysf, 'rb').read()
    F = ffu.FFU(open(f2, 'rb').read())
    m = cpk.CPK(src)
    used = set()                                # every char in the game's .gstr strings
    for _, f, r in m.files():
        if f.endswith('.gstr'):
            for seg in m.read(r).split(b'\0'):
                try:
                    used |= set(seg.decode('utf-8'))
                except UnicodeDecodeError:
                    pass
    font2, n = subset(F, used)
    G = ffu.FFU(font2)                          # parses back
    for ch in 'AaĐđ?':
        gi = F.index(ch)
        if gi is not None:
            assert G.bitmap(G.index(ch)) == F.bitmap(gi), ch
            assert G.glyphs[G.index(ch)]['adv'] == F.glyphs[gi]['adv'] + ADV_DELTA, ch
    off = (len(sysfont) + 0xfff) & ~0xfff
    combined = sysfont + b'\0' * (off - len(sysfont)) + font2
    miss = sorted(c for c in used if ord(c) >= 0x20 and G.index(c) is None)
    print('gstr chars the slot-2 font lacks:', ''.join(miss) or 'none')
    m.repack(dst, {SYSFONT: combined}, verbose=False)
    o = cpk.CPK(dst)
    if o.hdr['EtocOffset'] == m.hdr['EtocOffset']:
        buf = bytearray(o.raw)
        for k in ('ContentSize', 'EnabledPackedSize', 'EnabledDataSize'):
            o.head.patch(buf, 0, k, m.hdr[k])
        open(dst, 'wb').write(buf)
        o = cpk.CPK(dst)
    a = {f: r for _, f, r in m.files()}
    b = {f: r for _, f, r in o.files()}
    assert a.keys() == b.keys()
    for f in a:
        if f == SYSFONT:
            assert o.read(b[f]) == combined
        else:
            assert m.read(a[f], False) == o.read(b[f], False), f
    print(f'slot-2 font: {n} of {len(F.glyphs)} glyphs, {len(font2):,} bytes; '
          f'sysfont.ffu {len(sysfont):,} -> {len(combined):,}; offset {off:#x}')


if __name__ == '__main__':
    main()
