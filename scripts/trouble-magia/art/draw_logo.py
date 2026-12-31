"""Redraw the title logo in English: the ribbon, the four subtitle cells and the opening's thumbnail.
python draw_logo.py --src <export folder> --out <work folder>"""
import argparse, math, os, sys
import numpy as np
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import drawlib as D

S = 8                                              # drawn this much larger, then reduced


def circle(p, q, r):
    ax, ay, bx, by, cx, cy = *p, *q, *r
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    return ux, uy, math.hypot(ax - ux, ay - uy)


def ramp(stops, h):
    y = np.linspace(0, 1, h)
    return np.stack([np.interp(y, [s[0] for s in stops], [s[1][c] for s in stops]) for c in range(3)], 1)


PINK = [(0, (252, 236, 250)), (.35, (250, 200, 250)), (1, (246, 98, 246))]
YELLOW = [(0, (255, 255, 250)), (.4, (252, 250, 190)), (1, (248, 242, 130))]
OUTLINE, SHADOW = (32, 22, 28), (0, 48, 150)


def letter(ch, px, stops, face='sansb'):
    """Letter image at S times size (RGB ramp + mask), and its advance."""
    f = D.font(face, px * S)
    adv = f.getlength(ch)
    pad = int(px * S * .4)
    m = Image.new('L', (int(adv) + 2 * pad, int(px * S * 1.6)))
    base = int(px * S * 1.1)
    ImageDraw.Draw(m).text((pad, base), ch, font=f, fill=255, anchor='ls')
    top = base - int(D.cap(face) * px * S)
    col = np.zeros((m.height, 3))
    r = ramp(stops, base - top)
    col[top:base] = r
    col[:top], col[base:] = r[0], r[-1]
    rgb = Image.fromarray(np.broadcast_to(col[:, None], (m.height, m.width, 3)).astype(np.uint8).copy(), 'RGB')
    return rgb, m, adv, pad, base


def star(size):
    s = int(size * S)
    im = Image.new('L', (2 * s, 2 * s))
    t = np.linspace(0, 2 * math.pi, 200, endpoint=False)
    c, q = np.cos(t), np.sin(t)
    ImageDraw.Draw(im).polygon([(s + s * abs(a) ** 2.6 * np.sign(a), s + s * 1.0 * abs(b) ** 2.6 * np.sign(b)) for a, b in zip(c, q)], fill=255)
    return im


def ribbon(im):
    a = np.asarray(im).astype(np.float32)
    H, W = a.shape[:2]
    k = 670 / 1500                                 # the points below were read off a 1500 px wide crop at (110, 60)
    P = lambda x, y: (110 + x * k, 60 + y * k)
    up = circle((150, 222), (425, 165.5), (675, 213.5))       # the two light lines, measured on the cell
    lo = circle((225, 308), (425, 264), (625, 307))
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    top = up[1] - np.sqrt(np.maximum(up[2] ** 2 - (xx - up[0]) ** 2, 0)) + 3
    bot = lo[1] - np.sqrt(np.maximum(lo[2] ** 2 - (xx - lo[0]) ** 2, 0)) - 3
    zone = (yy > top) & (yy < bot)
    x0, x1 = P(118, 0)[0], P(1318, 0)[0]
    zone &= (xx > x0) & (xx < x1)
    # the slanted ends of the ribbon stay
    l0, l1, r0, r1 = P(62, 385), P(172, 560), P(1352, 372), P(1262, 560)
    zone &= xx > l0[0] + (yy - l0[1]) * (l1[0] - l0[0]) / (l1[1] - l0[1]) + 13
    zone &= xx < r0[0] + (yy - r0[1]) * (r1[0] - r0[0]) / (r1[1] - r0[1]) - 13
    spark = np.zeros((H, W), bool)                 # the four sparkles over the letters stay
    for sx, sy, rx, ry in [(543, 278, 34, 46), (594, 290, 33, 42), (1101, 300, 34, 46), (1146, 326, 34, 42)]:
        cx, cy = P(sx, sy)
        u, v = np.abs(xx - cx) / (rx * k), np.abs(yy - cy) / (ry * k)
        spark |= (u ** .62 + v ** .62 < 1.12)
    hole = zone & ~spark
    # the ribbon's colour changes from left to right only: take it column by column
    # from the darkest rows beside the two lines, then smooth out the letters' shadows
    cols = np.arange(int(x0), int(x1) + 1)
    bg = np.full((W, 3), np.nan, np.float32)
    for x in cols:
        ys = np.nonzero(zone[:, x] & ~spark[:, x])[0]
        if len(ys) < 12:
            continue
        near = np.concatenate([ys[:3], ys[-5:]])
        c = a[near, x, :3]
        c = c[c.max(1) < 150]
        if len(c):
            bg[x] = np.median(c, 0)
    ok = np.nonzero(~np.isnan(bg[:, 0]))[0]
    for c in range(3):
        v = np.interp(np.arange(W), ok, bg[ok, c])
        v = np.array([np.median(v[max(0, x - 14):x + 15]) for x in range(W)])
        bg[:, c] = np.convolve(np.pad(v, 8, 'edge'), np.ones(17) / 17, 'valid')
    far = np.abs(a[:, :, :3] - bg[None]).max(2) > 9            # letters, outlines, shadows
    far &= zone & ~spark
    dirty = D.grow(far, 3) & zone & ~spark
    a[:, :, :3] = np.where(dirty[:, :, None], np.broadcast_to(bg[None], (H, W, 3)), a[:, :, :3])
    a[:, :, 3] = np.where(dirty, 255, a[:, :, 3])

    # shadows of the old letters that reached the lower light line
    rr = np.sqrt((xx - lo[0]) ** 2 + (yy - lo[1]) ** 2) - lo[2]
    for x in range(260, 600):
        for y in np.nonzero((np.abs(rr[:, x]) < 5) & (yy[:, x] < lo[1]))[0]:
            v = []
            for d in list(range(-26, -13)) + list(range(14, 27)):
                q = lo[1] - math.sqrt((lo[2] + rr[y, x]) ** 2 - (x + d - lo[0]) ** 2)
                f = int(q); v.append(a[f, x + d, :3] * (1 - q + f) + a[f + 1, x + d, :3] * (q - f))
            m = np.median(v, 0)
            if np.abs(a[y, x, :3] - m).max() > 22:
                a[y, x, :3] = m

    # the letters, along the middle of the two lines
    cx, cy, R = (up[0] + lo[0]) / 2, (up[1] + lo[1]) / 2, (up[2] + lo[2]) / 2
    box = (150, 100, 720, 330)
    big = lambda mode: Image.new(mode, ((box[2] - box[0]) * S, (box[3] - box[1]) * S))
    ink, ink_rgb = big('L'), big('RGB')
    word = [(c, PINK if i < 3 else YELLOW) for i, c in enumerate('TROUBLE')] + [('*', None)] + \
           [(c, PINK if i < 3 else YELLOW) for i, c in enumerate('MAGIA')]
    px, track = 62, 4.5
    gap = 30
    adv = [gap if c == '*' else D.font('sansb', px * S).getlength(c) / S + track for c, _ in word]
    total = sum(adv) - track
    mid = P(712, 0)[0]
    s0 = -total / 2
    drop = D.cap('sansb') * px / 2 + 3
    sm = big('L')
    for (c, st), w in zip(word, adv):
        th = (s0 + (w - (track if c != '*' else 0)) / 2 + (mid - cx)) / R
        s0 += w
        if c == '*':
            t = star(9)
            x, y = cx + R * math.sin(th), cy - (R - 2) * math.cos(th)
            sm.paste(t, (int((x - box[0]) * S - t.width / 2), int((y - box[1]) * S - t.height / 2)))
            continue
        rgb, m, ad, pad, base = letter(c, px, st)
        # pivot = middle of the letter on its baseline
        half = int(max(m.size) * 1.2)
        cm, cr = Image.new('L', (2 * half, 2 * half)), Image.new('RGB', (2 * half, 2 * half))
        at = (int(half - pad - ad / 2), int(half - base))
        cm.paste(m, at); cr.paste(rgb, at)
        edge = np.asarray(cr).copy()
        cm, cr = cm.rotate(-math.degrees(th), Image.BICUBIC), Image.fromarray(edge).rotate(-math.degrees(th), Image.BICUBIC)
        x, y = cx + (R - drop) * math.sin(th), cy - (R - drop) * math.cos(th)
        pos = (int((x - box[0]) * S - half), int((y - box[1]) * S - half))
        ink_rgb.paste(cr, pos, cm.point(lambda v: 255 if v else 0))
        t = big('L'); t.paste(cm, pos)
        ink = Image.fromarray(np.maximum(np.asarray(ink), np.asarray(t)))
    all_ = np.maximum(np.asarray(ink), np.asarray(sm))
    h2 = Image.fromarray(all_).resize((all_.shape[1] // 4, all_.shape[0] // 4), Image.BOX)      # 2x
    d = D.edt(np.asarray(h2) > 127, 12) / 2
    down2 = lambda z: z.reshape(z.shape[0] // 2, 2, z.shape[1] // 2, 2).mean((1, 3))[:, :, None]
    out_m = down2(np.clip(2.6 - d + .5, 0, 1))
    sh = np.clip(3.4 - d + .5, 0, 1)
    sh = down2(np.roll(np.roll(sh, 5, 0), 3, 1))
    reduce = lambda z: np.asarray(z.resize((z.width // S, z.height // S), Image.BOX)).astype(np.float32)
    star_m = reduce(sm)[:, :, None] / 255
    ink_m = reduce(ink)[:, :, None] / 255
    pre = np.asarray(ink_rgb).astype(np.float32) * (np.asarray(ink)[:, :, None] / 255)
    pre = pre.reshape(pre.shape[0] // S, S, pre.shape[1] // S, S, 3).mean((1, 3))
    v = a[box[1]:box[3], box[0]:box[2], :3]
    keep = spark[box[1]:box[3], box[0]:box[2]][:, :, None]
    n = v * (1 - sh) + np.array(SHADOW) * sh
    n = n * (1 - out_m) + np.array(OUTLINE) * out_m
    n = n * (1 - star_m) + np.array((0, 160, 215)) * star_m
    n = n * (1 - ink_m) + pre
    a[box[1]:box[3], box[0]:box[2], :3] = np.where(keep, v, n)
    return Image.fromarray(np.clip(a + .5, 0, 255).astype(np.uint8), 'RGBA')


EDGE, DEEP = (78, 38, 116), (0, 48, 176)
CREAM = [(0, (255, 255, 250)), (1, (252, 244, 226))]
ROSE = [(0, (255, 205, 255)), (.5, (255, 226, 255)), (1, (255, 196, 250))]
GOLD = [(0, (252, 246, 60)), (.4, (255, 255, 118)), (.7, (253, 238, 148)), (1, (252, 210, 158))]
ICE = [(0, (72, 200, 244)), (.35, (150, 222, 241)), (.55, (238, 244, 243)), (.8, (200, 214, 243)), (1, (130, 168, 238))]


def sub(size, words):
    """One subtitle cell: words = [(text, font size, colours)]; the words share a baseline and fill the cell."""
    W, H = size
    x, items = 0, []
    fs = 1.0
    while True:
        items, x = [], 0
        for t, px, st in words:
            f = D.font('sansb', px * fs * S)
            items.append((t, px * fs, st, x))
            x += f.getlength(t) / S
        if x <= W - 9:
            break
        fs *= .985
    cap = D.cap('sansb') * max(p for _, p, _, _ in items)
    base = (H + cap) / 2 - 1
    ink = np.zeros((H * S, W * S), np.uint8)
    rgb = np.zeros((H * S, W * S, 3), np.float32)
    left = 4
    for t, px, st, x in items:
        m = Image.new('L', (W * S, H * S))
        ImageDraw.Draw(m).text(((left + x) * S, base * S), t, font=D.font('sansb', px * S), fill=255, anchor='ls')
        m = np.asarray(m)
        top, bot = int((base - D.cap('sansb') * px * 1.08) * S), int((base + px * .05) * S)
        col = np.zeros((H * S, 3), np.float32)
        r = ramp(st, bot - top)
        col[:] = r[-1]
        col[:max(top, 0)] = r[0]
        col[max(top, 0):bot] = r[max(0, -top):][:bot - max(top, 0)]
        rgb = np.where(m[:, :, None] > 0, col[:, None], rgb)
        ink = np.maximum(ink, m)
    h2 = ink.reshape(H * 2, S // 2, W * 2, S // 2).mean((1, 3))
    d = D.edt(h2 > 127, 10) / 2
    down2 = lambda z: z.reshape(H, 2, W, 2).mean((1, 3))[:, :, None]
    e = np.clip(2.2 - d + .5, 0, 1)
    s = np.zeros_like(e)
    for k in range(1, 7):                           # the blue side of the raised letters
        s[k:] = np.maximum(s[k:], e[:-k])
    e, s = down2(e), down2(s)
    pre = (rgb * (ink[:, :, None] / 255)).reshape(H, S, W, S, 3).mean((1, 3))
    k = (ink / 255.).reshape(H, S, W, S).mean((1, 3))[:, :, None]
    al = s
    p = np.array(DEEP) * s
    p, al = p * (1 - e) + np.array(EDGE) * e, al * (1 - e) + e
    p, al = p * (1 - k) + pre, al * (1 - k) + k
    return D.unpre(np.concatenate([p, al * 255], 2).astype(np.float32))


SUBS = {
    'trm_ttl_rogo_txt01': [('~', 34, CREAM), (' A ', 44, CREAM), ('Girl', 56, ROSE), (' with ', 38, CREAM), ('Secrets,', 48, ROSE)],
    'trm_ttl_rogo_txt02': [('to ', 44, CREAM), ('Win', 78, GOLD), (' Her ', 50, CREAM), ('Future,', 78, GOLD)],
    'trm_ttl_rogo_txt03': [('Enrolls', 58, ICE), (' in a ', 38, CREAM), ('Foreign', 58, ICE)],
    'trm_ttl_rogo_txt04': [('Magic School', 44, CREAM), (' ~', 34, CREAM)],
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--out', required=True)
    z = ap.parse_args()
    d = os.path.join(z.out, 'trm_ttl', 'trm_ttl')
    os.makedirs(d, exist_ok=True)
    src = os.path.join(z.src, 'trm_ttl', 'trm_ttl')
    ribbon(Image.open(os.path.join(src, 'trm_ttl_rogo.png')).convert('RGBA')).save(os.path.join(d, 'trm_ttl_rogo.png'))
    for n, w in SUBS.items():
        sub(Image.open(os.path.join(src, n + '.png')).size, w).save(os.path.join(d, n + '.png'))


if __name__ == '__main__':
    main()
