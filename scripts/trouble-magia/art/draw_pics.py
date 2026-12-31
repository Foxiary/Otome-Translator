"""Redraw the prologue speech bubbles and the pages shown at start-up in English.
python draw_pics.py --jp <spec_win/image folder> --out <spec_win/image folder of the mod>"""
import argparse, os, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, '..')]
import drawlib as D
import magia_text  # noqa: F401  (puts the rrlib tools on the path)
import sprite

DARK = (51, 51, 68)
# file: (left edge of the words, first row's middle, step between rows, size, lines)
BUBBLES = {
    'pro1': ['I want to welcome you as an', 'official member of the council.', 'The school has given its approval.'],
    'pro2': ['Oh, finally!'],
    'pro3': ["Honestly, it's overdue~.", "Now you're officially one", 'of us on the council!'],
    'pro3b': ['The president kept giving', 'you work as if it were only', 'natural... heavy stuff, too.'],
    'pro4': ["Yes. In fact, you've been a huge", 'help with the practical work.'],
    'pro4b': ["And with such flawless results this", 'time, I thought it was a good', 'moment to make it official.'],
    'pro4c': ["Also, let's end the surveillance.", 'I think everyone knows', 'your character by now.'],
    'pro5': ['Oh... right, I was supposed', 'to be keeping an eye on you...', "I'd already forgotten."],
    'pro6': ["Lately, you've been coming", 'to the council room by', 'yourself quite often, huh?'],
    'pro7': ['Even for that last job, the president said,', '"Let\'s all split the work," and just', 'naturally counted you in...'],
    'pro8': ['Ahem...', "So, won't you accept this?"],
}
BOOT = {
    'lovet_attention.rtex': ['Distributing game software over the Internet',
                             'without the permission of its rights holders, and',
                             'downloading it while knowing that it is being',
                             'distributed illegally, are strictly prohibited by law.',
                             'Thank you for your understanding and cooperation.'],
    'lovet_attention2.rtex': ['This is a work of fiction.', 'The people, places and names that appear in it',
                              'are fictitious and have no relation', 'to anything that exists in reality.'],
    'lovet_autosave.rtex': ['This game saves automatically', 'whenever it stores system data.',
                            'Please do not close the game or', 'turn off the console while it is saving.'],
}


def bubble(im, lines):
    a = np.asarray(im).astype(np.float32)
    al = a[:, :, 3] > 250
    core = (np.abs(a[:, :, :3] - np.array(DARK)).max(2) < 60) & al
    ys, xs = np.nonzero(core)
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    rows = np.nonzero(core.any(1))[0]
    n = 1 + int((np.diff(rows) > 6).sum())                       # rows of Japanese
    hole = np.zeros_like(core)
    cy0, cy1 = max(0, y0 - 12), min(im.height, y1 + 12)
    cx0, cx1 = max(0, x0 - 12), min(im.width, x1 + 12)
    hole[cy0:cy1, cx0:cx1] = D.grow(core[cy0:cy1, cx0:cx1], 7)
    # the bubble has upright stripes: fill each column from above and below
    for x in range(cx0, cx1):
        col = hole[:, x]
        if not col.any():
            continue
        good = np.nonzero(~col & al[:, x] & (a[:, x, :3].min(1) < 215))[0]
        bad = np.nonzero(col)[0]
        for c in range(3):
            a[bad, x, c] = np.interp(bad, good, a[good, x, c])
    size = 38
    step = 66
    mid = (y0 + y1) / 2
    # room: how far right each row may go inside the bubble
    items = []
    fill = a[:, :, 3] > 250
    inside = fill & ~((a[:, :, :3].min(2) > 235))
    lim = []
    for i in range(len(lines)):
        cy = mid + (i - (len(lines) - 1) / 2) * step
        band = inside[int(cy - 16):int(cy + 17)].all(0)
        r = np.nonzero(band)[0]
        lim.append((r.min() + 18, r.max() - 18))
    left = max(x0, max(l for l, _ in lim))
    sizes = []
    for t, (l, r) in zip(lines, lim):
        m, b, s = D.fit(t, 'sans', size, r - left, .86)
        sizes.append(s)
    size = min(sizes)
    for i, (t, (l, r)) in enumerate(zip(lines, lim)):
        cy = mid + (i - (len(lines) - 1) / 2) * step
        m, b, s = D.fit(t, 'sans', size, r - left, .86)
        items.append((m, b, left, cy + D.cap('sans') * s / 2, 'l'))
    H, W = im.height, im.width
    box = (max(0, left - 20), max(0, int(mid - 140)), min(W, max(r for _, r in lim) + 30), min(H, int(mid + 140)))
    moved = [(m, b, x - box[0], y - box[1], q) for m, b, x, y, q in items]
    m4 = D.place((box[3] - box[1], box[2] - box[0]), moved)
    m2 = m4.resize((m4.width // 2, m4.height // 2), Image.BOX)
    d = D.edt(np.asarray(m2) > 127, 12) / 2
    ring = np.clip(3.6 - d + .5, 0, 1)
    ring = ring.reshape(ring.shape[0] // 2, 2, ring.shape[1] // 2, 2).mean((1, 3))[:, :, None]
    ink = D.down(m4)[:, :, None]
    s = a[box[1]:box[3], box[0]:box[2], :3]
    s = s * (1 - ring) + 255 * ring
    s = s * (1 - ink) + np.array(DARK, np.float32) * ink
    a[box[1]:box[3], box[0]:box[2], :3] = s
    return Image.fromarray(np.clip(a + .5, 0, 255).astype(np.uint8), 'RGBA'), size, n


def page(im, lines):
    a = np.asarray(im).astype(np.float32)
    x0, y0, x1, y1 = 480, 350, 1440, 730
    s = a[y0:y1, x0:x1]
    core = s[:, :, :3].sum(2) < 420
    ink = tuple(np.median(s[s[:, :, :3].sum(2) < 180][:, :3], 0))
    hole = np.zeros(a.shape[:2], bool)
    hole[y0:y1, x0:x1] = D.grow(core, 9)
    a = np.asarray(D.inpaint(im, hole)).astype(np.float32)
    ys = np.nonzero(core.any(1))[0]
    mid = y0 + (ys[0] + ys[-1] + 1) / 2
    step, size = 60, 40
    items = []
    for i, t in enumerate(lines):
        m, b, z = D.fit(t, 'sans', size, 920, .9)
        items.append((m, b, 960 - x0 + 5, mid - y0 + (i - (len(lines) - 1) / 2) * step + D.cap('sans') * z / 2, 'c'))
    f = D.down(D.place((y1 - y0, x1 - x0), items))[:, :, None]
    s = a[y0:y1, x0:x1, :3]
    a[y0:y1, x0:x1, :3] = s * (1 - f) + np.array(ink) * f
    return Image.fromarray(np.clip(a + .5, 0, 255).astype(np.uint8), 'RGBA')


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--jp', required=True)
    ap.add_argument('--out', required=True)
    z = ap.parse_args()
    cut = os.path.join(z.out, 'scenario', 'cut')
    os.makedirs(cut, exist_ok=True)
    for n, lines in BUBBLES.items():
        im = Image.open(os.path.join(z.jp, 'scenario', 'cut', n + '.png'))
        assert im.mode == 'RGBA', im.mode
        out, size, rows = bubble(im, lines)
        out.save(os.path.join(cut, n + '.png'))
        print(n, 'size %.0f' % size, 'rows', rows, '->', len(lines))
    arc = sprite.Archive(os.path.join(z.jp, 'boot.memfs'))
    new = {}
    for p, t in arc.textures.items():
        img = page(t.image(), BOOT[p.strip('/')])
        new[p] = t.rebuild(img)
        assert sprite.Texture(new[p]).image().tobytes() == img.tobytes()
    mem, body = arc.build(new)
    open(os.path.join(z.out, 'boot.memfs'), 'wb').write(mem)
    open(os.path.join(z.out, 'boot.membody'), 'wb').write(body)
    print('boot', len(arc.body), '->', len(body))


if __name__ == '__main__':
    main()
