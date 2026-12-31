"""Shared drawing helpers: draw English text in the look of the game's own cells."""
import os
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONTS = r'C:\Windows\Fonts'
FACE = {'alg': ('ALGER.TTF', 0.0), 'serif': ('timesbd.ttf', 0.0),
        'sans': ('Candara.ttf', 0.022), 'sansb': ('Candarab.ttf', 0.0)}
SS = 4                                             # supersampling


def font(face, px):
    return ImageFont.truetype(os.path.join(FONTS, FACE[face][0]), max(1, int(round(px))))


def cap(face, px=400):
    """Height of a capital above the baseline, as a part of the font size."""
    b = font(face, px).getbbox('H', anchor='ls')
    return -b[1] / px


def line_mask(text, face, size, track=0.0):
    """(4x mask array, x of the pen start, y of the baseline) for one line."""
    px = size * SS
    f = font(face, px)
    sw = int(round(FACE[face][1] * px))
    gaps = track * px
    pen, xs = 0.0, []
    if gaps:
        for i, ch in enumerate(text):
            xs.append(pen)
            pen += f.getlength(text[:i + 1]) - f.getlength(text[:i]) + gaps
        pen -= gaps
    else:
        pen = f.getlength(text)
    pad = int(px * .6)
    w, h = int(pen) + 2 * pad, int(px * 2)
    im = Image.new('L', (w, h))
    d = ImageDraw.Draw(im)
    base = int(px * 1.3)
    if gaps:
        for ch, x in zip(text, xs):
            d.text((pad + x, base), ch, font=f, fill=255, anchor='ls', stroke_width=sw)
    else:
        d.text((pad, base), text, font=f, fill=255, anchor='ls', stroke_width=sw)
    a = np.asarray(im)
    cols = np.nonzero(a.max(0))[0]
    x0, x1 = (cols[0], cols[-1] + 1) if len(cols) else (pad, pad + 1)
    return im.crop((x0, 0, x1, h)), base


def fit(text, face, size, maxw, squeeze=.8, track=0.0):
    """(mask image at 4x, baseline, size) no wider than maxw: first set
    narrower down to squeeze, then smaller."""
    m, b = line_mask(text, face, size, track)
    w = m.width / SS
    if w <= maxw:
        return m, b, size
    k = maxw / w
    if k < squeeze:
        size = size * k / squeeze
        m, b = line_mask(text, face, size, track)
        k = min(1, maxw / (m.width / SS))
    m = m.resize((max(1, int(m.width * k)), m.height), Image.LANCZOS)
    return m, b, size


def place(shape, items):
    """4x mask (H*SS, W*SS) with items = (mask, baseline, x, y of baseline, align)
    in cell pixels pasted in."""
    H, W = shape
    im = Image.new('L', (W * SS, H * SS))
    for m, b, x, y, al in items:
        px = x * SS - (0 if al == 'l' else m.width if al == 'r' else m.width / 2)
        t = Image.new('L', im.size)
        t.paste(m, (int(round(px)), int(round(y * SS - b))))
        im = Image.fromarray(np.maximum(np.asarray(im), np.asarray(t)))
    return im


def down(im):
    return np.asarray(im.resize((im.width // SS, im.height // SS), Image.BOX)).astype(np.float32) / 255


def edt(on, R):
    """Distance of every pixel to the nearest True pixel, up to R."""
    H, W = on.shape
    big = R + 1.0
    g = np.where(on, 0.0, big).astype(np.float32)
    for y in range(1, H):
        np.minimum(g[y], g[y - 1] + 1, out=g[y])
    for y in range(H - 2, -1, -1):
        np.minimum(g[y], g[y + 1] + 1, out=g[y])
    g2 = g * g
    out = g2.copy()
    for dx in range(1, R + 1):
        e = dx * dx
        np.minimum(out[:, dx:], g2[:, :-dx] + e, out=out[:, dx:])
        np.minimum(out[:, :-dx], g2[:, dx:] + e, out=out[:, :-dx])
    return np.sqrt(np.minimum(out, big * big))


def profile(cell, core, tol=40, R=18, amin=235):
    """How colour and opacity fall off with the distance from the letters of an
    original cell: (core rgb, array [R*2+1, 4] premultiplied, per half pixel)."""
    a = np.asarray(cell.convert('RGBA')).astype(np.float32)
    on = (np.abs(a[:, :, :3] - np.array(core)).max(2) <= tol) & (a[:, :, 3] >= amin)
    d = edt(on, R)
    pre = a.copy()
    pre[:, :, :3] *= a[:, :, 3:] / 255
    tab = np.zeros((R + 1, 4), np.float32)
    for r in range(1, R + 1):
        s = (d > r - .5) & (d <= r + .5)
        if s.any():
            tab[r] = np.median(pre[s], 0) if r <= 3 else pre[s].mean(0)
    tab[0] = tab[1]
    end = R
    while end > 1 and tab[end][3] < 1.5:
        end -= 1
    tab[end + 1:] = 0
    tab[R] = 0
    return tab


def glow(mask4, core, tab):
    """RGBA cell: letters in core, around them the fall-off tab."""
    R = len(tab) - 1
    step = 2                                       # distances measured at 2x
    m2 = mask4.resize((mask4.width // step, mask4.height // step), Image.BOX)
    on = np.asarray(m2) >= 128
    d = edt(on, R * SS // step) / (SS / step)
    d = np.minimum(d, R)
    out = np.stack([np.interp(d, np.arange(R + 1), tab[:, c]) for c in range(4)], 2)
    h, w = out.shape[:2]
    k = SS // step
    out = out.reshape(h // k, k, w // k, k, 4).mean((1, 3))
    a = down(mask4)[:, :, None]
    pre = np.concatenate([np.ones(out.shape[:2] + (3,), np.float32) * np.array(core, np.float32),
                          np.full(out.shape[:2] + (1,), 255, np.float32)], 2)
    return unpre(out * (1 - a) + pre * a)


def unpre(p):
    al = p[:, :, 3:]
    rgb = np.where(al > 0, p[:, :, :3] * 255 / np.maximum(al, 1e-3), 0)
    return Image.fromarray(np.clip(np.concatenate([rgb, al], 2) + .5, 0, 255).astype(np.uint8), 'RGBA')


def flat(mask4, color, alpha=255):
    a = down(mask4)
    out = np.zeros(a.shape + (4,), np.uint8)
    out[:, :, :3] = color
    out[:, :, 3] = np.clip(a * alpha + .5, 0, 255)
    return Image.fromarray(out, 'RGBA')


def main_color(cell, box=None, amin=250):
    """The most common opaque colour of a cell (its letters)."""
    a = np.asarray((cell.crop(box) if box else cell).convert('RGBA')).reshape(-1, 4)
    a = a[a[:, 3] >= amin][:, :3]
    if not len(a):
        a = np.asarray(cell.convert('RGBA')).reshape(-1, 4)
        a = a[a[:, 3] >= a[:, 3].max() - 10][:, :3]
    v, n = np.unique(a, axis=0, return_counts=True)
    return tuple(int(x) for x in v[n.argmax()])


def inpaint(img, hole, rounds=400):
    """Fill hole (bool array) of an RGB(A) image smoothly from its surroundings."""
    a = np.asarray(img).astype(np.float32)
    ys, xs = np.nonzero(hole)
    y0, y1 = max(0, ys.min() - 8), min(a.shape[0], ys.max() + 9)
    x0, x1 = max(0, xs.min() - 8), min(a.shape[1], xs.max() + 9)
    sub, h = a[y0:y1, x0:x1].copy(), hole[y0:y1, x0:x1]

    def solve(s, h):
        H, W = h.shape
        if min(H, W) > 12 and h.any():
            h2, w2 = (H + 1) // 2, (W + 1) // 2
            pad = lambda z: np.pad(z, ((0, h2 * 2 - H), (0, w2 * 2 - W)) + ((0, 0),) * (z.ndim - 2), 'edge')
            k = pad((~h).astype(np.float32))[:, :, None]
            sp = pad(s) * k
            kk = k.reshape(h2, 2, w2, 2, 1).sum((1, 3))
            low = sp.reshape(h2, 2, w2, 2, -1).sum((1, 3)) / np.maximum(kk, 1)
            low = solve(low, kk[:, :, 0] == 0)
            up = np.asarray([np.asarray(Image.fromarray(low[:, :, c]).resize((w2 * 2, h2 * 2), Image.BILINEAR))
                             for c in range(s.shape[2])]).transpose(1, 2, 0)[:H, :W]
            s = np.where(h[:, :, None], up, s)
            n = 30
        else:
            s = np.where(h[:, :, None], s[~h].mean(0) if (~h).any() else 0, s)
            n = 200
        for _ in range(n):
            p = np.pad(s, ((1, 1), (1, 1), (0, 0)), 'edge')
            avg = (p[:-2, 1:-1] + p[2:, 1:-1] + p[1:-1, :-2] + p[1:-1, 2:]) / 4
            s = np.where(h[:, :, None], avg, s)
        return s
    a[y0:y1, x0:x1] = solve(sub, h)
    return Image.fromarray(np.clip(a + .5, 0, 255).astype(np.uint8), img.mode)


def grow(on, r):
    return edt(on, int(r) + 1) <= r
