"""The opening movie's thumbnail: find where the Japanese logo sits in it, lay the English one there.
python draw_thumb.py --src <export folder> --out <work folder>  (after draw_logo.py)"""
import argparse, os
import numpy as np
from PIL import Image

ap = argparse.ArgumentParser(); ap.add_argument('--src', required=True); ap.add_argument('--out', required=True)
z = ap.parse_args()
jp = lambda n: Image.open(os.path.join(z.src, 'trm_ttl', 'trm_ttl', n + '.png')).convert('RGBA')
en = lambda n: Image.open(os.path.join(z.out, 'trm_ttl', 'trm_ttl', n + '.png')).convert('RGBA')
th = Image.open(os.path.join(z.src, 'trm_mov', 'mov_thunb_opening', 'mov_thunb.png')).convert('RGBA')
T = np.asarray(th).astype(np.float32)[:, :, :3]


def scaled(im, s):
    a = np.asarray(im).astype(np.float32)
    p = np.concatenate([a[:, :, :3] * a[:, :, 3:] / 255, a[:, :, 3:]], 2)
    w, h = round(im.width * s), round(im.height * s)
    return np.stack([np.asarray(Image.fromarray(p[:, :, c], 'F').resize((w, h), Image.BOX if s < .5 else Image.LANCZOS)) for c in range(4)], 2)


def find(im, s, xs, ys):
    p = scaled(im, s)
    k = p[:, :, 3] > 250
    if k.sum() < 40:
        return 1e9, 0, 0
    best = (1e9, 0, 0)
    h, w = k.shape
    for y in ys:
        for x in xs:
            if x < 0 or y < 0 or x + w > T.shape[1] or y + h > T.shape[0]:
                continue
            e = np.abs(T[y:y + h, x:x + w][k] - p[k][:, :3]).mean()
            best = min(best, (float(e), x, y))
    return best


logo = jp('trm_ttl_rogo')
r = min((find(logo, s, range(70, 112, 2), range(4, 30, 2)) + (s,) for s in np.arange(.22, .29, .005)))
r = min((find(logo, s, range(r[1] - 3, r[1] + 4), range(r[2] - 3, r[2] + 4)) + (s,) for s in np.arange(r[3] - .005, r[3] + .0051, .001)))
print('logo: sai lech %.1f tai (%d,%d) ti le %.3f' % r)
s = r[3]
out = np.asarray(th).astype(np.float32).copy()


def lay(im, x, y):
    p = scaled(im, s)
    h, w = p.shape[:2]
    a = p[:, :, 3:] / 255
    out[y:y + h, x:x + w, :3] = out[y:y + h, x:x + w, :3] * (1 - a) + p[:, :, :3]


lay(en('trm_ttl_rogo'), r[1], r[2])
for n in ('01', '02', '03', '04'):
    f = find(jp('trm_ttl_rogo_txt' + n), s, range(110, 200), range(85, 165))
    print('dong %s: sai lech %.1f tai (%d,%d)' % ((n,) + f))
    lay(en('trm_ttl_rogo_txt' + n), f[1], f[2])
d = os.path.join(z.out, 'trm_mov', 'mov_thunb_opening'); os.makedirs(d, exist_ok=True)
Image.fromarray(np.clip(out + .5, 0, 255).astype(np.uint8), 'RGBA').save(os.path.join(d, 'mov_thunb.png'))
