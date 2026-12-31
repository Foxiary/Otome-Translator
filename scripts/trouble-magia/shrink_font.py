# -*- coding: utf-8 -*-
"""shrink_font.py - make the font's Latin letters smaller, so an English line fits the window.

    python shrink_font.py --jp <spec_win/font> --out <mod>/romfs/spec_win/font --scale 80 [--fonts standard,...]

The Japanese font draws Latin capitals 37 px tall in a 40 px font: room for about
50 letters a line. Each letter is redrawn from its own picture at --scale %, round
its pen position and baseline; the twin *_outline font is done the same way.
Kana and kanji are not touched.
"""
import argparse
import os
import sys

from magia_text import LIB
import font as F
from PIL import Image

CHARS = [chr(c) for c in range(0x20, 0x7f)] + list('—–…“”‘’éèêëàâäçïîöôüûñÉÈÊÀÇÖÜÑ♪♥°')
PAD = 40


def shrink(path, k, out):
    f = F.Font.load(path)
    m = F.Metrics(f)
    dy0 = F.Metrics.dy0(f)
    outline = '_outline' in os.path.basename(path)
    n = 0
    for ch in CHARS:
        g = f.glyph(ch)
        if g is None:
            continue
        a, _ = f.cell(g)
        px, by = m.origin - g.dx, m.baseline - (g.dy - dy0)
        src = Image.new('L', (g.w + 2 * PAD, g.h + 2 * PAD), 0)
        src.paste(a, (PAD, PAD))
        x0, y0 = PAD + px - px / k, PAD + by - by / k
        new = src.resize((g.w, g.h), Image.BICUBIC, box=(x0, y0, x0 + g.w / k, y0 + g.h / k))
        new = new.point(lambda v: 0 if v < 4 else v)
        f.put(g, new, F.mask(new, 0 if outline else 1))
        g.adv = max(1, int(round(g.adv * k)))
        n += 1
    data = f.to_bytes()
    chk = F.Font(data)
    for ch in CHARS:
        if f.glyph(ch) and chk.glyph(ch).vals() != f.glyph(ch).vals():
            raise SystemExit('%s: %r khong doc lai dung' % (path, ch))
    os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, os.path.basename(path)), 'wb') as h:
        h.write(data)
    return n, len(data)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--jp', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--scale', type=float, default=80)
    ap.add_argument('--fonts', default='standard,standard_outline')
    a = ap.parse_args()
    for n in a.fonts.split(','):
        p = os.path.join(a.jp, n + '.font.memfs')
        print(n, *shrink(p, a.scale / 100, a.out))


if __name__ == '__main__':
    main()
