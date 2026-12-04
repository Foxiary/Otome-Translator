import sys, numpy as np, potrace
import os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'engines', 'rrlib', 'tools'))
import font as F
from PIL import Image
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen

src, out, family = sys.argv[1], sys.argv[2], sys.argv[3]
import json
fmap = json.load(open(sys.argv[4], encoding='utf-8')) if len(sys.argv) > 4 else {}
UP = 4            # trace at 4x
S = 25.0 / UP     # font units per upscaled pixel (UPM 1000, 40 px em)
f = F.Font.load(src)
# only Latin, Vietnamese and punctuation get traced (the JP kana/kanji would take hours);
# the codes the map draws Vietnamese letters on stay in
def wanted(c):
    o = ord(c)
    return 0x20 <= o < 0x250 or 0x1e00 <= o < 0x1f00 or 0x2000 <= o < 0x2070 or c in fmap.values()
inv = {}
for ch, i in f.char_index.items():
    inv.setdefault(i, []).append(ch)

def trace(alpha, ox, base):
    big = alpha.resize((alpha.width * UP, alpha.height * UP), Image.BICUBIC)
    a = np.array(big) >= 128
    if not a.any():
        return None
    pl = potrace.Bitmap(~a).trace(turdsize=6, alphamax=1.0, opttolerance=0.4)
    return pl

glyph_order = ['.notdef']
glyphs = {}
cmap = {}
metrics = {}
ymax, ymin = 0, 0
n = 0
for g in f.glyphs:
    chars = [c for c in inv.get(g.index, []) if len(c) == 1 and wanted(c)]
    if not chars:
        continue
    name = 'uni%04X' % ord(chars[0]) if ord(chars[0]) < 0x10000 else 'u%X' % ord(chars[0])
    if name in glyphs:
        continue
    al, gr = f.cell(g)
    ox, base = 8 - g.dx, 60 - g.dy
    pen = TTGlyphPen(None)
    cp = Cu2QuPen(pen, 1.0, reverse_direction=False)
    pl = trace(al, ox, base) if al.getbbox() else None
    def P(pt):
        return (round(pt.x * S - ox * 25), round((base * UP - pt.y) * S))
    if pl is not None:
        for curve in pl:
            cp.moveTo(P(curve.start_point))
            for seg in curve.segments:
                if seg.is_corner:
                    cp.lineTo(P(seg.c)); cp.lineTo(P(seg.end_point))
                else:
                    cp.curveTo(P(seg.c1), P(seg.c2), P(seg.end_point))
            cp.closePath()
    glyphs[name] = pen.glyph()
    glyph_order.append(name)
    for c in chars:
        cmap[ord(c)] = name
    metrics[name] = (g.adv * 25, 0)
    n += 1
# Vietnamese letters the game keeps on other codes -> real Unicode
for letter, code in fmap.items():
    if letter == code or ord(code) not in cmap:
        continue
    name = cmap[ord(code)]
    del cmap[ord(code)]            # that code now only stands for the letter
    cmap[ord(letter)] = name
# .notdef: empty box-less glyph
glyphs['.notdef'] = TTGlyphPen(None).glyph()
metrics['.notdef'] = (500, 0)
if 0x20 not in cmap:
    glyphs['space'] = TTGlyphPen(None).glyph(); glyph_order.append('space'); cmap[0x20] = 'space'; metrics['space'] = (400, 0)
fb = FontBuilder(1000, isTTF=True)
fb.setupGlyphOrder(glyph_order)
fb.setupCharacterMap(cmap)
fb.setupGlyf(glyphs)
for nme in glyph_order:
    glyphs[nme].recalcBounds(fb.font['glyf']) if hasattr(glyphs[nme], 'recalcBounds') else None
fb.setupHorizontalMetrics({k: (metrics[k][0], getattr(glyphs[k],'xMin',0) if glyphs[k].numberOfContours else 0) for k in glyph_order})
fb.setupHorizontalHeader(ascent=900, descent=-250)
fb.setupNameTable({'familyName': family, 'styleName': 'Regular'})
fb.setupOS2(sTypoAscender=900, sTypoDescender=-250, usWinAscent=1000, usWinDescent=300, sxHeight=550, sCapHeight=750)
fb.setupPost()
fb.save(out)
print('glyphs', n, '->', out)
