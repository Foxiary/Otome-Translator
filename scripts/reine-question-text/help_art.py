#!/usr/bin/env python3
"""
help_art.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
redraw the two pieces of text painted into the Help window's art, in Vietnamese.

    python help_art.py <SYSTEM.cpk> --check [--png preview.png]
    python help_art.py <SYSTEM.cpk> --in-place [--backup-dir DIR]

GLOBAL/COMMON.tid (896x1024 DXT5, linear, stored uncompressed in SYSTEM.cpk) holds the Help
window's title bar and its close prompt next to the B button. The JP game paints
"【ヘルプ】" / "ヘルプウィンドウを閉じる" there; the live mod carries the English fan TL's
"Help" / "Close Help Window". This draws

    title bar   "Trợ giúp"               centred on the bar, cap height 33 px, baseline y=702
    B prompt    "Đóng cửa sổ trợ giúp"   from x=106, cap height 30 px, baseline y=798

the cap heights and baselines being the English art's ("H" rows 669..701, "C"/"l" ..797).
Room checked against the JP art the sprites were cut for: its prompt ran to x=615, this one
ends near x=490, and the stacked marks (ổ) reach y=762, inside the B icon's rows 750..816.

Only the 4x4 blocks of two rectangles are re-encoded (Pillow >= 11.2 writes DXT5):

    title   x 180..451, y 656..723   the bar there is opaque black (alpha 243..255 per
                                     column); it is rebuilt from row 653, which no text touches
    prompt  x  96..623, y 748..819   transparent; the B icon ends at x=95 and is not touched

Every other byte of the texture stays as it is, so the CPK entry keeps its size and offset and
the file is patched in place (also while Ryujinx holds it open). Re-running changes nothing: the
two rectangles are rebuilt from scratch, not drawn over what is there. COMMON.tid is loaded with
the GLOBAL resources, so the new art shows after the game is restarted.
"""
import argparse
import io
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'engines', 'otomate', 'tools'))

TARGET = 'GLOBAL/COMMON.tid'
FONT_DIR = 'D:/VE/Font/Newsreader/static'
TITLE_FONT = 'Newsreader_24pt-SemiBold.ttf'
PROMPT_FONT = 'Newsreader_24pt-SemiBold.ttf'

TITLE = 'Trợ giúp'
PROMPT = 'Đóng cửa sổ trợ giúp'

W, H = 896, 1024
TITLE_BOX = (180, 656, 452, 724)          # x0, y0, x1, y1 (exclusive), multiples of 4
TITLE_CLEAN_ROW = 653                     # a bar row no glyph reaches: alpha per column
TITLE_CENTRE_X, TITLE_BASELINE, TITLE_CAP = 315.5, 702, 33
PROMPT_BOX = (96, 748, 624, 820)
PROMPT_X, PROMPT_BASELINE, PROMPT_CAP = 106, 798, 30
MARGIN = 2                                # ink must stay this far inside its box


def font_for_cap(path, cap):
    """The FreeType size whose 'H' is `cap` rows tall (ink, threshold 50%)."""
    from PIL import Image, ImageDraw, ImageFont
    import numpy as np
    for s10 in range(100, 1500):
        f = ImageFont.truetype(path, s10 / 10)
        im = Image.new('L', (200, 220))
        ImageDraw.Draw(im).text((20, 170), 'H', 255, font=f, anchor='ls')
        rows = np.where(np.array(im).max(1) > 127)[0]
        if len(rows) and rows.max() - rows.min() + 1 >= cap:
            return f
    raise SystemExit('no size of %s reaches cap height %d' % (path, cap))


def coverage(font, text, x, baseline, anchor):
    """Float array (H, W) in 0..1: `text` drawn white on black at (x, baseline)."""
    from PIL import Image, ImageDraw
    import numpy as np
    im = Image.new('L', (W, H))
    ImageDraw.Draw(im).text((x, baseline), text, 255, font=font, anchor=anchor)
    return np.array(im).astype(np.float64) / 255.0


def inside(cov, box, what):
    import numpy as np
    ys, xs = np.where(cov > 0)
    x0, y0, x1, y1 = box
    ink = (xs.min(), ys.min(), xs.max(), ys.max())
    if not (ink[0] >= x0 + MARGIN and ink[1] >= y0 + MARGIN
            and ink[2] < x1 - MARGIN and ink[3] < y1 - MARGIN):
        raise SystemExit('%s: ink %r leaves its box %r' % (what, ink, box))
    return ink


def target(img, font_dir):
    """The decoded texture with the two rectangles redrawn (numpy uint8 RGBA)."""
    import numpy as np
    a = np.array(img.convert('RGBA')).astype(np.float64)

    # title: rebuild the bar from a clean row, then lay white text over it
    x0, y0, x1, y1 = TITLE_BOX
    bar_alpha = a[TITLE_CLEAN_ROW, x0:x1, 3].copy()
    if a[TITLE_CLEAN_ROW, x0:x1, :3].max() > 8 or bar_alpha.min() < 200:
        raise SystemExit('row %d of the title bar is not plain black - not the expected art'
                         % TITLE_CLEAN_ROW)
    a[y0:y1, x0:x1, :3] = 0
    a[y0:y1, x0:x1, 3] = bar_alpha[None, :]
    f = font_for_cap(os.path.join(font_dir, TITLE_FONT), TITLE_CAP)
    c = coverage(f, TITLE, TITLE_CENTRE_X, TITLE_BASELINE, 'ms')
    inside(c, TITLE_BOX, 'title')
    for ch in range(3):
        a[..., ch] = a[..., ch] * (1 - c) + 255 * c
    a[..., 3] = a[..., 3] * (1 - c) + 255 * c

    # prompt: clear to transparent white, the text is white with alpha = coverage
    x0, y0, x1, y1 = PROMPT_BOX
    if a[750:817, 29:96, 3].max() < 255:
        raise SystemExit('the B icon is not at x 29..95, y 750..816 - not the expected art')
    a[y0:y1, x0:x1, :3] = 255
    a[y0:y1, x0:x1, 3] = 0
    f = font_for_cap(os.path.join(font_dir, PROMPT_FONT), PROMPT_CAP)
    c = coverage(f, PROMPT, PROMPT_X, PROMPT_BASELINE, 'ls')
    inside(c, PROMPT_BOX, 'prompt')
    a[..., 3] = np.where(c > 0, 255 * c, a[..., 3])          # box was cleared: alpha = coverage
    out = np.clip(np.rint(a), 0, 255).astype(np.uint8)
    # outside the two boxes nothing may differ from the decoded input
    keep = np.ones((H, W), bool)
    for bx0, by0, bx1, by1 in (TITLE_BOX, PROMPT_BOX):
        keep[by0:by1, bx0:bx1] = False
    if (out[keep] != np.array(img.convert('RGBA'))[keep]).any():
        raise SystemExit('drawing spilled outside the boxes')
    return out


def encode_dxt5(rgba):
    """DXT5 blocks of a (h, w, 4) uint8 array, h and w multiples of 4, in raster block order."""
    from PIL import Image
    h, w = rgba.shape[:2]
    buf = io.BytesIO()
    Image.fromarray(rgba, 'RGBA').save(buf, 'DDS', pixel_format='DXT5')
    data = buf.getvalue()
    if data[:4] != b'DDS ' or data[0x54:0x58] != b'DXT5':
        raise SystemExit('Pillow did not write a plain DXT5 DDS')
    body = data[128:]
    if len(body) != w * h:
        raise SystemExit('unexpected DDS payload size %d for %dx%d' % (len(body), w, h))
    return body


def patch_payload(payload, rgba):
    """New payload with the blocks of TITLE_BOX and PROMPT_BOX re-encoded from `rgba`."""
    out = bytearray(payload)
    per_row = W // 4
    for x0, y0, x1, y1 in (TITLE_BOX, PROMPT_BOX):
        assert x0 % 4 == y0 % 4 == x1 % 4 == y1 % 4 == 0
        blocks = encode_dxt5(rgba[y0:y1, x0:x1].copy())
        bw = (x1 - x0) // 4
        for by in range((y1 - y0) // 4):
            src = blocks[by * bw * 16:(by + 1) * bw * 16]
            at = ((y0 // 4 + by) * per_row + x0 // 4) * 16
            out[at:at + len(src)] = src
    return bytes(out)


def plan(c, font_dir):
    """(file offset of the entry, old entry bytes, new entry bytes, new RGBA)."""
    import tid
    rows = {full: r for _i, full, r in c.files()}
    if TARGET not in rows:
        raise SystemExit('%s is not in the CPK' % TARGET)
    r = rows[TARGET]
    if r['FileSize'] != r['ExtractSize']:
        raise SystemExit('%s is stored compressed; this tool only edits plain entries' % TARGET)
    raw = c.read(r)
    t = tid.TID(raw)
    if (t.width, t.height, t.fourcc) != (W, H, b'DXT5') or t.payload_size != W * H:
        raise SystemExit('%s is %dx%d %r, expected %dx%d DXT5'
                         % (TARGET, t.width, t.height, t.fourcc, W, H))
    rgba = target(t.image(), font_dir)
    body = patch_payload(t.body(), rgba)
    new = raw[:t.data_off] + body + raw[t.data_off + t.payload_size:]
    assert len(new) == len(raw)
    return c.base + r['FileOffset'], raw, new, rgba


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('path', help='SYSTEM.cpk')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--in-place', action='store_true')
    ap.add_argument('--backup-dir')
    ap.add_argument('--font-dir', default=FONT_DIR, help='folder with the Newsreader static TTFs')
    ap.add_argument('--png', help='write the redrawn texture (as the game will decode it) here')
    a = ap.parse_args(argv)

    import cpk
    import tid
    c = cpk.CPK(a.path)
    at, old, new, _rgba = plan(c, a.font_dir)
    changed = sum(1 for i in range(0, len(old), 16) if old[i:i + 16] != new[i:i + 16])
    if a.png:
        tid.TID(new).image().save(a.png)
        print('preview ->', a.png)
    if old == new:
        print('%s already carries the Vietnamese art' % TARGET)
        return 0
    print('%s: %d of %d 16-byte blocks to rewrite' % (TARGET, changed, len(old) // 16))
    if a.check:
        return 0
    if not a.in_place:
        raise SystemExit('pass --in-place (the file is edited without changing its size)')
    if a.backup_dir:
        os.makedirs(a.backup_dir, exist_ok=True)
        dst = os.path.join(a.backup_dir, 'SYSTEM.before-help-art.cpk')
        if not os.path.exists(dst):
            shutil.copyfile(a.path, dst)
            print('backup ->', dst)
    size = os.path.getsize(a.path)
    with open(a.path, 'r+b') as fh:
        fh.seek(at)
        if fh.read(len(old)) != old:
            raise SystemExit('the file changed while this ran; run again')
        fh.seek(at)
        fh.write(new)
    if os.path.getsize(a.path) != size:
        raise SystemExit('size changed?!')
    if plan(cpk.CPK(a.path), a.font_dir)[1] != new:
        raise SystemExit('read-back check failed')
    print('written, read back clean')
    return 0


if __name__ == '__main__':
    sys.exit(main())
