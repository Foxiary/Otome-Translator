# -*- coding: utf-8 -*-
"""JP ui font (ô save) -> TTF with Vietnamese letters composed from its own letters + drawn marks."""
import sys, unicodedata, math, numpy as np, potrace
sys.path.insert(0, '/Users/trangvttran/Documents/Otome/matsurika/tools')
import font as F
from PIL import Image, ImageDraw
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
from fontTools.pens.cu2quPen import Cu2QuPen

src, out, family = sys.argv[1:4]
UP, K = 4, 16
S = 25.0 / UP
f = F.Font.load(src)
W, H = 60, 62
SW = 3.4                     # mark stroke width, px

def poly(pts, closed=False):
    return pts

def bez(p0, p1, p2, n=10):
    return [((1-t)**2*p0[0]+2*(1-t)*t*p1[0]+t*t*p2[0], (1-t)**2*p0[1]+2*(1-t)*t*p1[1]+t*t*p2[1]) for t in [i/n for i in range(n+1)]]

class Canvas:
    def __init__(self):
        self.im = Image.new('L', (W*K, H*K), 0); self.d = ImageDraw.Draw(self.im)
    def stroke(self, pts, w=SW):
        r = w*K/2
        P = [(x*K, y*K) for x, y in pts]
        for a, b in zip(P, P[1:]):
            self.d.line([a, b], fill=255, width=int(round(w*K)))
        for x, y in P:
            self.d.ellipse([x-r, y-r, x+r, y+r], fill=255)
    def dot(self, x, y, r=2.2):
        self.d.ellipse([(x-r)*K, (y-r)*K, (x+r)*K, (y+r)*K], fill=255)
    def mask(self):
        return np.array(self.im.resize((W*UP, H*UP), Image.LANCZOS)) >= 128

# marks in px: (x relative to cx, y relative to top, up = negative); level = extra height
def mark(cv, kind, cx, top, lvl=0, dx=0):
    x0, y0 = cx + dx, top - lvl
    if kind == 'acute':
        cv.stroke([(x0-2, y0-3.2), (x0+0.5, y0-6), (x0+3.2, y0-9.5)])
    elif kind == 'grave':
        cv.stroke([(x0-3.2, y0-9.5), (x0-0.5, y0-6), (x0+2, y0-3.2)])
    elif kind == 'hook':
        cv.stroke(bez((x0-2.2, y0-8.2), (x0+3.2, y0-10.8), (x0+2.8, y0-6.8)) + bez((x0+2.8, y0-6.8), (x0+2.3, y0-5), (x0, y0-4.6)))
    elif kind == 'tilde':
        k = 0.8 if abs(lvl - 5.7) < 0.01 else 1.0
        cv.stroke(bez((x0-5.5*k, y0-6.2), (x0-3*k, y0-10.5), (x0, y0-7.2)) + bez((x0, y0-7.2), (x0+3*k, y0-4), (x0+5.5*k, y0-8.4)))
    elif kind == 'circ':
        cv.stroke([(x0-5, y0-2.2), (x0, y0-7), (x0+5, y0-2.2)])
    elif kind == 'breve':
        cv.stroke(bez((x0-5, y0-5.5), (x0, y0+1.1), (x0+5, y0-5.5), 12))

TONES = {'̀': 'grave', '́': 'acute', '̉': 'hook', '̃': 'tilde'}

def compose(ch):
    """-> (base char, canvas mask extra, extra advance) or None."""
    d = unicodedata.normalize('NFD', ch)
    base, marks = d[0], list(d[1:])
    if ch in 'đĐ':
        base, marks = ('D' if ch == 'Đ' else 'd'), ['bar']
    return base, marks

def cell_up(base):
    g = f.glyph(base)
    al, _ = f.cell(g)
    a = np.array(al)
    if base == 'i':
        a[:29, :] = 0                      # dotless i
    return g, a

def build_glyph(ch):
    base, marks = compose(ch)
    g, a = cell_up(base)
    ys, xs = np.where(a > 100)
    left, right, top, bot = xs.min(), xs.max()+1, ys.min(), ys.max()+1
    cx = (left + right) / 2.0
    cv = Canvas()
    adv = g.adv
    upper = base.isupper()
    tone = [TONES[m] for m in marks if m in TONES]
    shape = [m for m in marks if m in ('̂', '̆')]
    horn = '̛' in marks
    dotb = '̣' in marks
    dx = 0
    if horn:
        cv.stroke([(right-3.2, top+5.5), (right+0.8, top+3), (right+3.8, top-1.6)])
        adv += 3; dx = -1
        right = right + 3
    lvl = 0
    if shape:
        mark(cv, 'circ' if shape[0] == '̂' else 'breve', cx, top, 0, dx)
        lvl = 6.5
    if tone:
        t = tone[0]
        tdx = dx
        if shape and shape[0] == '̂':
            tdx = 6 if t == 'acute' else (-6 if t == 'grave' else 3.5)
            if t in ('hook', 'tilde'):
                tdx = 0
            lvl = 5.5 if t in ('acute', 'grave') else 5
        elif shape and shape[0] == '̆':
            lvl = 5.7
            tdx = 0
        if not shape and t in ('hook', 'tilde'):
            lvl = -1.6                      # plain letter: sit lower
        mark(cv, t, cx, top, lvl, tdx)
    if dotb:
        if bot > 56:                        # y: no room below the tail
            cv.dot(right + 3.2, bot - 2.4)
        else:
            cv.dot(cx, 57.0, 2.6)
    if marks == ['bar']:
        if base == 'd':
            cv.stroke([(right-11.5, 29.4), (right-0.2, 28.4)], 2.8)
        else:
            cv.stroke([(left-3.8, 38), (left+9, 38)])
    big = Image.fromarray(a).resize((W*UP, H*UP), Image.BICUBIC)
    m = (np.array(big) >= 128) | cv.mask()
    return g, m, adv

def comma_mask(m, ch):
    """',' and the lower half of ';' redrawn with a visible tail (the JP comma is a bare blob)."""
    cv = Canvas()
    cv.dot(12.6, 47.6, 2.5)
    cv.stroke(bez((13.3, 48.6), (13.6, 52.2), (10.8, 55.2)), 2.8)
    mk = cv.mask()
    if ch == ';':
        keep = m.copy()
        keep[40 * UP:, :] = False
        return keep | mk
    return mk

def trace(m, ox, base_row, pen):
    pl = potrace.Bitmap(~m).trace(turdsize=6, alphamax=1.0, opttolerance=0.4)
    cp = Cu2QuPen(pen, 1.0, reverse_direction=False)
    P = lambda p: (round(p.x*S - ox*25), round((base_row*UP - p.y)*S))
    for c in pl:
        cp.moveTo(P(c.start_point))
        for s in c.segments:
            if s.is_corner:
                cp.lineTo(P(s.c)); cp.lineTo(P(s.end_point))
            else:
                cp.curveTo(P(s.c1), P(s.c2), P(s.end_point))
        cp.closePath()

inv = {}
for ch, i in f.char_index.items():
    inv.setdefault(i, []).append(ch)
order, glyphs, cmap, metrics = ['.notdef'], {}, {}, {}
def add(name, chars, glyph, adv):
    glyphs[name] = glyph; order.append(name); metrics[name] = adv * 25
    for c in chars: cmap[ord(c)] = name
for g in f.glyphs:
    chars = [c for c in inv.get(g.index, []) if len(c) == 1]
    if not chars: continue
    name = 'uni%04X' % ord(chars[0])
    if name in glyphs: continue
    al, _ = f.cell(g)
    pen = TTGlyphPen(None)
    if al.getbbox():
        big = Image.fromarray(np.array(al)).resize((W*UP, H*UP), Image.BICUBIC)
        mm = np.array(big) >= 128
        if chars[0] in ',;':
            mm = comma_mask(mm, chars[0])
        trace(mm, 8 - g.dx, 60 - g.dy, pen)
    add(name, chars, pen.glyph(), g.adv)
VN = [c for c in 'ÀÁẢÃẠĂẰẮẲẴẶÂẦẤẨẪẬÈÉẺẼẸÊỀẾỂỄỆÌÍỈĨỊÒÓỎÕỌÔỒỐỔỖỘƠỜỚỞỠỢÙÚỦŨỤƯỪỨỬỮỰỲÝỶỸỴĐ']
VN = VN + [c.lower() for c in VN]
for ch in VN:
    g, m, adv = build_glyph(ch)
    pen = TTGlyphPen(None)
    trace(m, 8 - g.dx, 60 - g.dy, pen)
    add('uni%04X' % ord(ch), [ch], pen.glyph(), adv)
glyphs['.notdef'] = TTGlyphPen(None).glyph(); metrics['.notdef'] = 500
if 0x20 not in cmap:
    glyphs['space'] = TTGlyphPen(None).glyph(); order.append('space'); cmap[0x20] = 'space'; metrics['space'] = 300
fb = FontBuilder(1000, isTTF=True)
fb.setupGlyphOrder(order); fb.setupCharacterMap(cmap); fb.setupGlyf(glyphs)
gl = fb.font['glyf']
fb.setupHorizontalMetrics({k: (metrics[k], (gl[k].xMin if gl[k].numberOfContours else 0)) for k in order})
fb.setupHorizontalHeader(ascent=900, descent=-250)
fb.setupNameTable({'familyName': family, 'styleName': 'Regular'})
fb.setupOS2(sTypoAscender=900, sTypoDescender=-250, usWinAscent=1100, usWinDescent=300, sxHeight=550, sCapHeight=750)
fb.setupPost(); fb.save(out)
print('glyphs', len(order), '->', out)
