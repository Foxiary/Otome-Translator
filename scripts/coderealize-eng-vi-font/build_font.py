#!/usr/bin/env python3
"""
build_font.py - Code:Realize CHT VI mod: the English (USA) advfont with the
Vietnamese letters drawn in its style.

Why: the mod's own advfont has wide side bearings, so every line (the confirm
dialog most visibly) looks letter-spaced. The USA release draws the same text
tightly. This keeps the USA font and adds the VI letters to it.

What it does (state of 2026-12-03 17:50, the last build tried in game)
  1. Takes usa_advfont1.ffu (USA advfont1.ffu, cell 68) and pads 9 rows on
     top (PAD 9 -> cell 76, hdr9 84, a blank DEL glyph sets maxadv 81), so
     caps can stack a tone above the circumflex/breve. The explicit-size
     path draws at h/76, about 10% smaller than ENG (accepted by the user).
  2. Builds the 134 VI letters at the mod's fake code points (VI_TABLE) from
     the ENG letters and ENG marks: grave/acute/circumflex/tilde from the
     Latin-1 letters (exact ENG pixels where the letter exists), breve from
     Cyrillic й/Й, dot below from '.'; hook above (open '?' arc), horn and
     the đ bar are drawn with a round brush in the same stroke weight and
     slant. Every added mark gets the font's black outline (index 4, within
     radius 3 of the white core).
  3. Advance = rightmost core of the letter body + 7 px, the ENG rule; tone
     marks are not counted, the ơ/ư horn is (ơ/ư are letters). Every glyph
     then gets ADV_PAD 2: the game squeezes letters by a roughly fixed amount
     on screen, which at the smaller cell-76 size eats ~2 font px more than
     in ENG (settings menu measured; dialogue then ~1 px looser than ENG).
  4. Copies every code point the mod font has and the USA font lacks
     (box drawing, squared CJK units); U+2472 gets the ENG ω, as the mod
     draws ω there.

Engine facts (USA exe 0x128180/0x128220/0x124ad4, same engine in CHT):
  glyph scale = s340/hdr9, and natively s340 = hdr9;
  advance (kerning on) = s340*adv/hdr9 for multibyte chars,
                         s340*adv/maxadv(ASCII) for single-byte chars.
  With an explicit size the exe sets s340 = w (setter 0x128180) or
  h/cell*hdr9 (0x128220), and the drawn height follows h/cell.
  ASCII letters advance adv*hdr9/maxadv, so the VI letters (multibyte,
  advance adv) get adv*ADV_FIX (84/81) to space alike. The squeeze between
  letters is the engine's own: the CHT exe text 0x11f000-0x12a000 is the
  same in the original and in the VI mod.

    python3 build_font.py            -> out/advfont1_BG2312_40_7_7.ffu + previews
"""
import math
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'engines', 'otomate', 'tools'))
import ffu                                                   # noqa: E402
from PIL import Image, ImageDraw                             # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'out')
PAD, CELL = 9, 76                 # 9 rows on top for the stacked caps marks (user 2026-12-03:
                                  # smaller text is fine, keep the caps stacks above)
SLANT = 0.19                      # x shift per row of the ENG italic
GRAY = [0, 0, 0, 0, 0, 21, 42, 63, 84, 105, 126, 147, 168, 189, 210, 255]
OFFS = [(dx, dy) for dx in range(-3, 4) for dy in range(-3, 4) if dx*dx + dy*dy <= 9]
HDR9 = 84                         # USA 75 * 76/68
MAXADV = 81                       # USA 72 * 76/68, via a blank DEL glyph
# In game letters sit closer than their advance by a fixed share of the text
# height (~14 font px at cell 76, ~12.5 at 68: a peer session measured VI
# 30% tighter than ENG at cell 76). ADV_PAD widens every glyph by that
# difference, so cell 76 spaces like ENG at cell 68.
ADV_PAD = 2                       # cell 76 draws 68/76 of ENG size but the game tightens by a share of text height: +2 keeps ENG gaps (h-a measured 2026-12-03 17:5x)
# Advances follow the Vietnamese fonts installed on the Mac (144 measured
# 2026-12-03): toned letters and đ keep the base letter's advance (marks
# overhang), only the horn letters are wider (italic fonts: ơ +2..5%, ư
# +4..5%, Ư +5..7% of the em). fit_advances (per-letter widening) made
# đ/ố/ế/ấ visibly wider than their neighbours.
# HORN_EXTRA dropped 2026-12-03: advance = letter body + 7, marks not counted
ADV_FIX = HDR9 / MAXADV           # ASCII advance factor, given to VI too
# horn: bezier control x, end x, end height (px from the join row), brush
# width. First build (6.5, 7, 10, 5.8 / 7.5, 8, 12, 6.4) looked too big.
HORN_L = (4.5, 5.0, 7.5, 4.8)
HORN_U = (5.5, 6.0, 9.0, 5.4)
# Advances of the VI letters (fit_advances). The ENG font makes every glyph
# as wide as its rightmost ink + 7 (í 4 px wider than i), so ENG ink never
# reaches into the next letter. VI marks stick out much further:
#  - horn letters follow the ENG rule (horn tip + 7): the horn sits at the
#    height of the next letter's top and read as touching it in game when
#    it reached in (09:23 build, "Lớn");
#  - every letter: against each letter that can follow it in Vietnamese
#    (NEXT_*), its ink keeps at least min(the ENG gap of its base letter
#    against that letter, GAP_FLOOR) from it, rows within 1 counted. So a
#    mark high above a lowercase letter may overhang (no gap after ế in
#    "Tiếp", the 06:14 complaint), one level with it may not.
GAP_FLOOR = 16                    # ~ the tightest ENG pairs (La 15.7, ân 16)
NEXT_LOW = 'aeiouycmnpt'
NEXT_UP = 'AEIOUYCMNPT'
NEXT_PUNCT = '.,?!:;)"~' + '\u201d\u2026'


# ---------------------------------------------------------------- VI table
def _seq(start, letters):
    return {l: start + i for i, l in enumerate(letters)}


VI_TABLE = {}
for start, letters in [
        (0x391, 'àáảãạầấẩẫậâằắẳẵặă'), (0x3A3, 'èéẻẽẹềế'),
        (0x3B1, 'ểễệêìíỉĩịờớởỡợơòó'), (0x3C3, 'ỏõọồốổỗ'), (0x401, 'ộ'),
        (0x410, 'ôùúủũụừứửữựưỳýỷỹỵ'), (0x2470, 'đ'),
        (0x421, 'ÀÁẢÃẠẦẤẨẪẬÂẰẮẲẴẶĂ'), (0x432, 'ÈÉẺẼẸỀẾỂỄỆ'), (0xD7, 'Ê'),
        (0x43C, 'ÌÍỈĨỊ'), (0x441, 'ỒỐỔỖỘ'), (0xF7, 'Ô'), (0x446, 'ÒÓỎÕỌ'),
        (0x44B, 'ỜỚỞỠỢ'), (0x451, 'Ơ'), (0x2460, 'ÙÚỦŨỤỪỨỬỮỰƯỲÝỶỸỴ'),
        (0x2471, 'Đ')]:
    VI_TABLE.update(_seq(start, letters))
assert len(VI_TABLE) == 134 and len(set(VI_TABLE.values())) == 134


# ---------------------------------------------------------------- pixels
def cov2idx(g):
    """grey 0..255 (white core coverage) -> palette index (0 = none)."""
    if g < 40:
        return 0
    return min(range(7, 16), key=lambda i: abs(GRAY[i] - g))


class Glyph:
    def __init__(self, w, rows, adv):
        self.w, self.rows, self.adv = w, [list(r) for r in rows], adv

    def copy(self):
        return Glyph(self.w, self.rows, self.adv)

    def core(self):
        return {(x, y) for y, r in enumerate(self.rows) for x, v in enumerate(r) if v >= 5}

    def widen(self, need):
        need = (need + 7) // 8 * 8
        if need > self.w:
            for r in self.rows:
                r.extend([0] * (need - self.w))
            self.w = need

    def add(self, mark):
        """Paint a mark (dict (x,y)->core index) and give it its outline."""
        if not mark:
            return
        xs = [x for x, _ in mark]
        assert min(xs) >= 3, 'mark too far left'
        self.widen(max(xs) + 4)
        ys = [y for _, y in mark]
        assert 0 <= min(ys) and max(ys) < CELL, ('mark outside the cell', min(ys), max(ys))
        for (x, y), v in mark.items():
            self.rows[y][x] = max(self.rows[y][x], v)
        for (x, y) in mark:
            for dx, dy in OFFS:
                xx, yy = x + dx, y + dy
                if 0 <= yy < CELL and 0 <= xx < self.w and self.rows[yy][xx] == 0:
                    self.rows[yy][xx] = 4

    def outline_all(self):
        """Give every core pixel an outline (for marks the ENG cell cut off)."""
        self.add({(x, y): self.rows[y][x] for (x, y) in self.core()})


def load(f, ch, pad=PAD):
    gi = f.index(ch)
    if gi is None:
        raise KeyError(ch)
    w, h, rs = f.bitmap(gi)
    return Glyph(w, padrows(rs, w, pad), f.glyphs[gi]['adv'])


def padrows(rs, w, pad):
    """pad rows on top, fill/crop to CELL; only empty rows may be cropped
    (USA row 67 is empty in every glyph)."""
    keep = CELL - pad
    assert not any(any(r) for r in rs[keep:]), 'cropping ink'
    return [[0]*w for _ in range(pad)] + [list(r) for r in rs[:keep]] + \
        [[0]*w for _ in range(keep - min(len(rs), keep))]


def strip(g, keep):
    """Keep core pixels where keep(x,y), and outline pixels next to them."""
    core = {p for p in g.core() if keep(*p)}
    out = Glyph(g.w, [[0]*g.w for _ in range(CELL)], g.adv)
    for (x, y) in core:
        out.rows[y][x] = g.rows[y][x]
    for (x, y) in core:
        for dx, dy in OFFS:
            xx, yy = x + dx, y + dy
            if 0 <= yy < CELL and 0 <= xx < g.w and out.rows[yy][xx] == 0 and g.rows[yy][xx]:
                out.rows[yy][xx] = 4
    return out


# ---------------------------------------------------------------- marks
def mark_of(f, acc, rowlim):
    """Core pixels of the accent of an ENG letter (rows above rowlim)."""
    g = load(f, acc)
    return {(x, y): v for y in range(rowlim) for x in range(g.w)
            if (v := g.rows[y][x]) >= 5}


def box(m):
    xs = [x for x, _ in m]
    ys = [y for _, y in m]
    return min(xs), min(ys), max(xs), max(ys)


def cx(m):
    x0, _, x1, _ = box(m)
    return (x0 + x1) / 2


def shift(m, dx, dy=0):
    return {(x + dx, y + dy): v for (x, y), v in m.items()}


def put(m, cxt=None, top=None, bottom=None):
    """Move a mark so its centre x / top row / bottom row land where asked."""
    x0, y0, x1, y1 = box(m)
    dx = 0 if cxt is None else round(cxt - (x0 + x1) / 2)
    dy = 0
    if top is not None:
        dy = top - y0
    elif bottom is not None:
        dy = bottom - y1
    return shift(m, dx, dy)


def scale(m, sx, sy=None):
    sy = sx if sy is None else sy
    x0, y0, x1, y1 = box(m)
    w, h = x1 - x0 + 1, y1 - y0 + 1
    im = Image.new('L', (w, h))
    for (x, y), v in m.items():
        im.putpixel((x - x0, y - y0), GRAY[v])
    nw, nh = max(1, round(w * sx)), max(1, round(h * sy))
    im = im.resize((nw, nh), Image.LANCZOS)
    ox = round(x0 + (w - nw) / 2)
    oy = y1 + 1 - nh                        # keep the bottom row
    out = {}
    for y in range(nh):
        for x in range(nw):
            v = cov2idx(im.getpixel((x, y)))
            if v:
                out[(ox + x, oy + y)] = v
    return out


def brush(pts, width, ss=8):
    """Round-brush stroke along a polyline (canvas coordinates)."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, y0 = int(min(xs) - width) - 1, int(min(ys) - width) - 1
    x1, y1 = int(max(xs) + width) + 2, int(max(ys) + width) + 2
    im = Image.new('L', ((x1 - x0) * ss, (y1 - y0) * ss))
    d = ImageDraw.Draw(im)
    r = width / 2 * ss
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        n = max(1, int(math.hypot(bx - ax, by - ay) * ss / 2))
        for k in range(n + 1):
            t = k / n
            px = (ax + (bx - ax) * t - x0) * ss
            py = (ay + (by - ay) * t - y0) * ss
            d.ellipse([px - r, py - r, px + r, py + r], fill=255)
    im = im.reduce(ss)
    out = {}
    for y in range(im.height):
        for x in range(im.width):
            v = cov2idx(im.getpixel((x, y)))
            if v:
                out[(x0 + x, y0 + y)] = v
    return out


def sheared(pts, yref):
    return [(x + SLANT * (yref - y), y) for x, y in pts]


def hook(R, stem, width, a0=150, a1=-95):
    """Hook above, its stem foot at (0,0); y grows downward. Open on the
    lower left like a '?' (the 205..-85 arc of the first builds read as a
    ring, user 2026-12-03)."""
    cy = -(stem + R)
    pts = []
    for a in range(a0, a1 - 1, -5):
        t = math.radians(a)
        pts.append((R * math.cos(t), cy - R * math.sin(t)))
    pts.append((0.0, 0.0))
    return brush(sheared(pts, 0.0), width)


def bezier(p0, p1, p2, n=24):
    return [((1-t)**2*p0[0] + 2*(1-t)*t*p1[0] + t*t*p2[0],
             (1-t)**2*p0[1] + 2*(1-t)*t*p1[1] + t*t*p2[1])
            for t in (i / n for i in range(n + 1))]


def near(m, core, gap):
    """True if a mark core pixel is within `gap` (Chebyshev) of core."""
    return any((x + dx, y + dy) in core for (x, y) in m
               for dx in range(-gap, gap + 1) for dy in range(-gap, gap + 1))


def nudge_right(m, core, gap=2, limit=20):
    for _ in range(limit):
        if not near(m, core, gap):
            return m
        m = shift(m, 1)
    return m


# ---------------------------------------------------------------- build VI
def build_vi(f):
    P = PAD
    L_ROW = 20 + P    # lowercase marks: rows above the x-height (a top 21+P)
    U_ROW = 7 + P     # caps marks: ENG rows 0-6 (A top 8+P)
    LOW, UP = 'aeiouy', 'AEIOUY'
    acc = {('G', 'l'): 'àèìòù', ('A', 'l'): 'áéíóúý', ('C', 'l'): 'âêîôû', ('T', 'l'): 'ãõ',
           ('G', 'u'): 'ÀÈÌÒÙ', ('A', 'u'): 'ÁÉÍÓÚÝ', ('C', 'u'): 'ÂÊÎÔÛ', ('T', 'u'): 'ÃÕ'}
    import unicodedata

    def base_of(c):
        return unicodedata.normalize('NFD', c)[0]

    # exact ENG marks per base letter
    exact = {}
    for (t, case), chars in acc.items():
        for c in chars:
            exact[(base_of(c), t)] = mark_of(f, c, L_ROW if case == 'l' else U_ROW)
    # type offsets vs the circumflex, measured on a / A (tilde on o / O too)
    off = {}
    for b in 'aA':
        for t in 'GACT':
            off[(b, t)] = cx(exact[(b, t)]) - cx(exact[(b, 'C')])
    anchor = {}
    for b in LOW + UP:
        if (b, 'C') in exact:
            anchor[b] = cx(exact[(b, 'C')])
        else:
            ref = 'a' if b.islower() else 'A'
            anchor[b] = cx(exact[(b, 'A')]) - off[(ref, 'A')]

    def mk(b, t):
        if (b, t) in exact:
            return dict(exact[(b, t)])
        ref = 'a' if b.islower() else 'A'
        if t == 'T' and b.isupper():
            ref = 'O'                     # Õ tilde: flatter than Ã's
        m = exact[(ref, t)]
        target = anchor[b] + off[('a' if b.islower() else 'A', t)]
        return shift(m, round(target - cx(m)))

    # marks drawn here (positions relative to canvas)
    dot = mark_of(f, '.', CELL)          # the period core
    breve_l = mark_of(f, 'й', L_ROW)
    breve_u = mark_of(f, 'Й', U_ROW)
    hook_l = hook(4.6, 2.0, 3.4)
    hook_u = hook(4.0, 1.0, 3.2)

    bases = {b: load(f, b) for b in LOW + UP + 'd'}
    dotless = strip(load(f, 'ì'), lambda x, y: y >= L_ROW)
    dotless.adv = bases['i'].adv

    out = {}

    def body_adv(body):
        """User 2026-12-03 18:xx: advance = rightmost stroke of the letter
        itself + 7 px (the ENG rule), marks not counted."""
        return max(x for x, _ in body.core()) + 7

    def tone_mark(b, t, case):
        """Single tone/quality mark over base b (normal position)."""
        if t in 'GACT':
            return mk(b, t)
        if t == 'H':
            if case == 'l':
                return put(hook_l, cxt=anchor[b] + 1, bottom=19 + P)
            return put(hook_u, cxt=anchor[b] + 1, bottom=6 + P)
        raise ValueError(t)

    def fit_above(m, bottom, top_min=0):
        """Put m with its lowest row at `bottom`, flattened if it would
        rise above row top_min."""
        room = bottom - top_min + 1
        while box(m)[3] - box(m)[1] + 1 > room:
            m = scale(m, 1.0, (room - 0.4) / (box(m)[3] - box(m)[1] + 1))
        return put(m, bottom=bottom)

    def stack_tone(b, t, case):
        """Tone mark for a circumflex/breve letter, in its stacked size."""
        if case == 'l':
            if t == 'H':
                return scale(hook_l, 0.85)
            if t == 'T':
                return scale(mk(b, 'T'), 1.0, 0.85)
            return scale(mk(b, t), 0.82)
        return hook_u if t == 'H' else mk(b, t)

    def beside(m, mark, core, top=0):
        """Tone up right of a circumflex, 2 px clear of the letter."""
        return nudge_right(put(m, cxt=box(mark)[2] - 1, top=top), core, gap=2)

    def dot_below(g, b):
        core = g.core()
        rows = [p for p in core if 41 + P <= p[1] <= 50 + P]
        x0 = min(p[0] for p in rows)
        x1 = max(p[0] for p in rows)
        c = (x0 + x1) / 2 - SLANT * 8
        d = put(scale(dot, 0.9), cxt=c, top=54 + P)
        if b == 'y':
            # y: the tail runs down-left under the body; sit right of it
            d = put(scale(dot, 0.9), cxt=(x0 + x1) / 2 + 2, top=53 + P)
            d = nudge_right(d, core, gap=3)
        return d

    def horn(g, b):
        core = g.core()
        if b == 'o':
            r0 = 24 + P
        elif b == 'u':
            r0 = 23 + P
        elif b == 'O':
            r0 = 13 + P
        else:                               # U
            r0 = 12 + P
        xr = max(x for x, y in core if y == r0)
        cx_, ex, ey, w = HORN_L if b.islower() else HORN_U
        pts = bezier((xr - 2, r0 + 1), (xr + cx_, r0 + 1), (xr + ex, r0 - ey))
        return brush(sheared(pts, r0), w)

    TONES = {'̀': 'G', '́': 'A', '̉': 'H', '̃': 'T', '̣': 'D'}
    for ch in VI_TABLE:
        case = 'l' if ch.islower() else 'u'
        if ch in 'đĐ':
            continue
        nfd = unicodedata.normalize('NFD', ch)
        b = nfd[0]
        quality = [c for c in nfd[1:] if c in '̛̂̆']
        tones = [TONES[c] for c in nfd[1:] if c in TONES]
        tone = tones[0] if tones else None
        q = quality[0] if quality else None
        # exact ENG letter if it exists
        if ch in 'àáâãèéêìíòóôõùúý' + 'ÀÁÂÃÈÉÊÌÍÒÓÔÕÙÚÝ':
            g = load(f, ch)
            if case == 'u':
                g.outline_all()            # ENG cut the outline at the cell top
            g.adv = body_adv(bases[b])     # ENG gives í/Í/ì/Ì extra width
            out[ch] = g
            continue
        g = (dotless if (b == 'i' and tone not in (None, 'D')) else bases[b]).copy()
        adv = body_adv(bases[b])           # i keeps its dot's width
        if q == '̛':                  # horn
            hm = horn(g, b)
            g.add(hm)
            adv = body_adv(g)              # ơ/ư are letters: the horn counts
        # Stacked marks. Lowercase stay inside the ENG rows P..P+19: acute,
        # grave and hook go up right of the circumflex, the tilde above a
        # slightly flatter one; over a breve (lowered, flatter) the tone is
        # centred above, flattened to fit. Caps use the padding rows: tone
        # up right above the circumflex, tilde / tone stacked above the
        # breve (as in the 09:39 build; the 11:34 cell-68 build put them
        # beside, which the user did not like).
        if q == '̂':                  # circumflex (+ tone)
            circ = mk(b, 'C')
            if tone == 'T' and case == 'l':
                circ = scale(circ, 1.0, 0.75)          # keeps its bottom row
            g.add(circ)
            if tone in ('G', 'A', 'H'):
                top = P if case == 'l' else 2
                g.add(beside(stack_tone(b, tone, case), circ, g.core(), top=top))
            elif tone == 'T':
                m = stack_tone(b, tone, case)
                if case == 'u':
                    m = scale(m, 1.0, 0.8)
                m = put(m, cxt=cx(circ) + 1)
                g.add(fit_above(m, box(circ)[1] - (2 if case == 'l' else 3), top_min=P if case == 'l' else 0))
        elif q == '̆':                # breve (+ tone)
            br = breve_l if case == 'l' else breve_u
            br = put(br, cxt=anchor[b] + 1)
            if case == 'u':
                br = put(br, bottom=6 + P)
            elif tone in ('G', 'A', 'H', 'T'):
                br = put(scale(br, 1.0, 0.8), bottom=17 + P)
            g.add(br)
            if tone in ('G', 'A', 'H', 'T'):
                m = stack_tone(b, tone, case)
                if case == 'u':
                    m = scale(m, 1.0, 0.7) if tone == 'T' else scale(m, 0.9, 0.75)
                    m = put(m, cxt=cx(br) + (off[('A', tone)] if tone in 'GA' else 0))
                    g.add(fit_above(m, box(br)[1] - 3))
                else:
                    m = put(m, cxt=cx(br) + (off[('a', tone)] if tone in 'GA' else 0))
                    g.add(fit_above(m, box(br)[1] - 2, top_min=P))
        elif tone in ('G', 'A', 'H', 'T'):
            m = tone_mark(b, tone, case)
            if q == '̛' and b in 'oO':
                pass
            g.add(m)
        if tone == 'D':
            g.add(dot_below(g, b))
        g.adv = adv
        out[ch] = g

    # đ: bar across the d ascender; Đ: the ENG Ð
    d = bases['d'].copy()
    core = d.core()
    y = 12 + P
    xs = [x for x, yy in core if yy == y]
    bar = brush([(min(xs) - 5.5, y), (max(xs) + 2.0, y)], 4.6)   # short right end: clears the i dot in "đi"
    d.add(bar)
    d.adv = body_adv(bases['d'])
    out['đ'] = d
    D = load(f, 'Ð')
    D.adv = body_adv(load(f, 'D'))
    out['Đ'] = D
    for g in out.values():
        g.adv = round(g.adv * ADV_FIX)
    return out


def profile(g):
    """leftmost and rightmost core column of every row."""
    left, right = {}, {}
    for x, y in g.core():
        left[y] = min(left.get(y, x), x)
        right[y] = max(right.get(y, x), x)
    return left, right


def gap0(right_a, left_b, dy=1):
    """Smallest ink gap with b placed at advance 0 (add a's advance);
    None if the two never share a row (within dy)."""
    best = None
    for y, r in right_a.items():
        for yy in range(y - dy, y + dy + 1):
            if yy in left_b:
                d = left_b[yy] - r
                best = d if best is None or d < best else best
    return best


def fit_advances(f, vi):
    import unicodedata
    eng = {}
    for c in set(NEXT_LOW + NEXT_UP + NEXT_PUNCT + 'aeiouyAEIOUYdD'):
        if f.index(c) is not None:
            g = load(f, c)
            eng[c] = (profile(g), g.adv * ADV_FIX)
    vprof = {c: profile(g) for c, g in vi.items()}
    horn_o = [c for c in vi if unicodedata.normalize('NFD', c)[0] in 'oO' and '\u031b' in unicodedata.normalize('NFD', c)]
    vowels = [c for c in vi if c not in 'đĐ']
    for ch, g in vi.items():
        b = {'đ': 'd', 'Đ': 'D'}.get(ch) or unicodedata.normalize('NFD', ch)[0]
        (_, base_r), base_adv = eng[b]
        nexts = [c for c in NEXT_LOW + NEXT_PUNCT if c in eng]
        if ch.isupper():
            nexts += [c for c in NEXT_UP if c in eng]
        if ch in 'ưƯ':
            nexts += horn_o                 # ươ
        if ch in 'đĐ':
            nexts += [c for c in vowels if ch == 'Đ' or c.islower()]
        right = vprof[ch][1]
        need = g.adv
        for n in nexts:
            left_b = eng[n][0][0] if n in eng else vprof[n][0]
            cur = gap0(right, left_b)
            if cur is None:
                continue
            ref = gap0(base_r, left_b)
            target = GAP_FLOOR if ref is None else min(ref + base_adv, GAP_FLOOR)
            need = max(need, math.ceil(target - cur - 0.5))   # ASCII advances are fractional
        g.adv = need


# ---------------------------------------------------------------- font file
def u8i(cp):
    return int.from_bytes(chr(cp).encode('utf-8'), 'big')


def serialise(template, glyphs):
    """glyphs: {codepoint: Glyph}. Header, palette and trailer follow the
    template (USA advfont); cell height fields set to CELL."""
    t = template.raw
    keys = sorted(glyphs, key=u8i)
    ranges, entries = [], []
    for cp in keys:
        k = u8i(cp)
        if ranges and ranges[-1][1] == k:
            ranges[-1][1] = k + 1
        else:
            ranges.append([k, k + 1, len(entries)])
        g = glyphs[cp]
        assert g.w % 8 == 0 and len(g.rows) == CELL
        entries.append((g.adv, ffu.FFU.pack_bitmap(g.rows)))
    pal = t[0x28:template.off_range]
    off_range = 0x28 + len(pal)
    off_gtab = off_range + len(ranges) * 12
    off_bmp = off_gtab + len(entries) * 8
    gtab, bmp = bytearray(), bytearray()
    for adv, data in entries:
        assert adv < 256 and len(data) < 65536
        gtab += struct.pack('<BBHI', adv, CELL, len(data), len(bmp))
        bmp += data
    head = bytearray(t[:0x28])
    struct.pack_into('<HH', head, 2, len(ranges), len(entries))
    head[0x09] = HDR9
    head[0x0A] = CELL
    head[0x0E] = CELL
    struct.pack_into('<4I', head, 0x10, off_bmp + len(bmp), off_range, off_gtab, off_bmp)
    end = max(g['off'] + g['size'] for g in template.glyphs) + template.off_bmp
    trailer = bytearray(t[end:])
    assert trailer[1] == template._rA & 0xff
    trailer[1] = CELL
    body = bytes(head) + pal + b''.join(struct.pack('<3I', *r) for r in ranges) + bytes(gtab) + bytes(bmp)
    return body + bytes(trailer)


def mod_rows(rs):
    """mod glyph (cell 75, ink rows 7..74, baseline 59) -> CELL rows with the
    baseline on row 50 + PAD."""
    shift = 9 - PAD                     # 0 at cell 76 (baseline 59 already)
    assert not any(any(r) for r in rs[:shift]), 'mod ink lost'
    rows = [list(r) for r in rs[shift:]]
    return (rows + [[0] * len(rs[0]) for _ in range(CELL)])[:CELL]


def all_glyphs(f, pad, rowfix=None):
    out = {}
    for s, e, b in f.ranges:
        for k in range(s, e):
            ch = k.to_bytes((k.bit_length() + 7) // 8, 'big').decode('utf-8')
            gi = b + (k - s)
            w, h, rs = f.bitmap(gi)
            rows = rowfix(rs) if rowfix else padrows(rs, w, pad)
            out[ord(ch)] = Glyph(w, rows, f.glyphs[gi]['adv'])
    return out


# ---------------------------------------------------------------- previews
def render(glyphs_by_char, pal, text, scale_=1, bg=(70, 72, 96, 255), adv_scale=None, track=0.0):
    ims = []
    for c in text:
        g = glyphs_by_char(c)
        if g is None:
            continue
        im = Image.new('RGBA', (g.w, CELL))
        im.putdata([tuple(pal[v]) for r in g.rows for v in r])
        ims.append((im, g.adv * (adv_scale(c) if adv_scale else 1)))
    W = int(sum(a for _, a in ims)) + 80
    out = Image.new('RGBA', (W, CELL), bg)
    x = 20.0
    for im, a in ims:
        out.alpha_composite(im, (int(round(x)), 0))
        x += a - track
    if scale_ != 1:
        out = out.resize((int(out.width * scale_), int(out.height * scale_)), Image.LANCZOS)
    return out


def stack(images, bg=(70, 72, 96, 255)):
    W = max(i.width for i in images)
    H = sum(i.height for i in images)
    out = Image.new('RGBA', (W, H), bg)
    y = 0
    for i in images:
        out.alpha_composite(i, (0, y))
        y += i.height
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    usa = ffu.load(os.path.join(HERE, 'usa_advfont1.ffu'))
    mod = ffu.load(os.path.join(HERE, 'mod_advfont1.ffu'))
    assert usa._rA & 0xff == 68 and mod._rA & 0xff == 75
    vi = build_vi(usa)

    glyphs = all_glyphs(usa, PAD)
    mod_all = all_glyphs(mod, 0, rowfix=lambda rs: [list(r) for r in rs])
    extra = sorted(set(mod_all) - set(glyphs) - set(VI_TABLE.values()))
    for cp in extra:
        g = mod_all[cp]
        glyphs[cp] = Glyph(g.w, mod_rows(g.rows), g.adv)
    # the mod draws ω at U+2472 (⑲); give it the ENG ω (U+03C9, which the
    # VI letters take over below)
    glyphs[0x2472] = glyphs[0x3C9].copy()
    assert 0x7F not in glyphs and max(g.adv for c, g in glyphs.items() if c < 0x80) + ADV_PAD < MAXADV
    for ch, g in vi.items():
        glyphs[VI_TABLE[ch]] = g
    for g in glyphs.values():
        g.adv += ADV_PAD
    glyphs[0x7F] = Glyph(8, [[0]*8 for _ in range(CELL)], MAXADV)   # sets maxadv
    data = serialise(usa, glyphs)
    path = os.path.join(OUT, 'advfont1_BG2312_40_7_7.ffu')
    open(path, 'wb').write(data)
    print(f'wrote {path}: {len(data)} bytes, {len(glyphs)} glyphs, '
          f'{len(extra)} copied from the mod font')

    # read back and preview
    new = ffu.load(path)
    assert new._rA & 0xff == CELL and new.n_glyph == len(glyphs) and new.raw[9] == HDR9
    pal = new.palettes[0]
    rev = {v: k for k, v in VI_TABLE.items()}
    enc = {k: chr(v) for k, v in VI_TABLE.items()}

    def from_new(c):
        cc = enc.get(c, c)
        gi = new.index(cc)
        if gi is None:
            return None
        w, h, rs = new.bitmap(gi)
        return Glyph(w, rs, new.glyphs[gi]['adv'])

    def from_mod(c):
        cc = enc.get(c, c)
        gi = mod.index(cc)
        if gi is None:
            return None
        w, h, rs = mod.bitmap(gi)
        return Glyph(w, mod_rows(rs), mod.glyphs[gi]['adv'])

    # engine advance: ASCII adv*hdr9/maxadv, multibyte adv
    def adv_new(c):
        return ADV_FIX if ord(enc.get(c, c)) < 0x80 else 1.0

    def adv_mod(c):
        return 72 / 58 if ord(enc.get(c, c)) < 0x80 else 1.0

    eng = render(lambda c: from_new(c) if c.isascii() else None, pal,
                 'Return to the title screen. Are you sure?', 0.5, adv_scale=adv_new)
    lines = ['Quay về màn hình chính. Bạn có chắc không?', 'Có      Không',
             'Ừ, ta hiểu rồi. Ở đây đợi một lát nhé, Cardia.',
             'ẤY ĐỪNG! Lưỡi kiếm ấy rất sắc. Thật ư? Ổn rồi.']
    rows = []
    for t in lines:
        rows.append(render(from_mod, mod.palettes[0], t, 0.5, adv_scale=adv_mod))
        rows.append(render(from_new, pal, t, 0.5, adv_scale=adv_new))
    stack(rows + [eng]).save(os.path.join(OUT, 'preview_lines.png'))
    low = ''.join(c for c in VI_TABLE if c.islower())
    up = ''.join(c for c in VI_TABLE if c.isupper())
    sheet = []
    for chunk in [low[i:i+23] for i in range(0, len(low), 23)] + [up[i:i+23] for i in range(0, len(up), 23)]:
        sheet.append(render(from_new, pal, ' '.join(chunk), 1.0))
    stack(sheet).save(os.path.join(OUT, 'preview_table.png'))
    # as the game sets it: letters ~18 px closer than the font advance (17:34 settings screenshot; 14 was too loose)
    # (measured on the 09:2x settings screenshot), outline not drawn
    gpal = [tuple(p) for p in pal]
    gpal[4] = (0, 0, 0, 0)
    dark = (10, 10, 12, 255)
    game = ['Cài đặt trò chơi Hướng dẫn thao tác Bật/Tắt giọng nói Hủy',
            'BGM Movie Nhỏ Lớn Giọng nói Cài đặt riêng từng nhân vật',
            'Thiết lập âm lượng BGM. Tiếp tục dùng tên trước đó.',
            'đi người với mới ầm ấy ẩn ẫn ặt ắt ằn ẳng ẵm ễ ỗi ộ',
            'ẤY ẦM ẨN ẪN ẶT ẮT ẰN ẲNG ẴM ẾT ỀU ỂN ỄN ỐC ỒN ỔN ỖI ĐƯỢC NGƯỜI Ước',
            'Return to the title screen. Are you sure?']
    stack([render(from_new, gpal, t, 0.75, bg=dark, adv_scale=adv_new, track=18 * CELL / 76) for t in game],
          bg=dark).save(os.path.join(OUT, 'preview_game.png'))


if __name__ == '__main__':
    main()
