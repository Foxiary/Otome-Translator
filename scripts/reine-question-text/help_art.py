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

    title bar   "Trợ giúp"               Newsreader SemiBold, centred on the bar, cap height 33 px,
                                         baseline y=702 (the English "H": rows 669..701)
    B prompt    "Đóng cửa sổ trợ giúp"   with the game's own font, WINDOW/FONT/advfont.ffu of the
                                         same SYSTEM.cpk (white letters, dark outline), so it looks
                                         like the "✥Chọn Ⓐ Xác nhận" row the engine draws above it;
                                         B icon + text centred in the window

THE B ROW, MEASURED ON A SCREENSHOT OF THE GAME (2000 px wide, 1080p frame 1816 px wide)
    The engine draws this window's text at 0.516 screen px per glyph pixel, each letter
    `advance + 0.5` glyph px after the last (fitted on four lines of the window, mean error under
    10 grey levels), the pen 6 px right of the Ⓐ icon's ink and the icon's centre level with
    row 58 of the 115-row glyph cell. The art is drawn 1:1 at 1080p, so in texture pixels that is
    a scale of 0.516 * 1920 / 1816 = 0.5455 and a gap of 6.3. The window's centre falls on
    texture x = 321.5 of the prompt sprite: the JP prompt (B icon x=29 to text end x=615) was
    centred there. The B icon + text group (~554 px) is centred on it and must stay inside
    29..615, the span the JP art proves the sprite shows.

    The B icon is moved, not redrawn: its 17x18 DXT5 blocks (x ix..ix+67, rows 748..819, ink
    from ix+1) are copied byte for byte to the new block column, so the move is a multiple of 4.

Only the 4x4 blocks of two rectangles are re-encoded (Pillow >= 11.2 writes DXT5):

    title   x 180..451, y 656..723   the bar there is opaque black (alpha 243..255 per
                                     column); it is rebuilt from row 653, which no text touches
    prompt  x  28..639, y 748..819   transparent but for the B icon, which is found wherever it
                                     is (at x=29 in the English art), so a re-run lands on the
                                     same bytes

Every other byte of the texture stays as it is, so the CPK entry keeps its size and offset and
the file is patched in place (also while Ryujinx holds it open). Re-running changes nothing: the
two rectangles are rebuilt from scratch, not drawn over what is there. COMMON.tid is loaded with
the GLOBAL resources, so the new art shows after the game is restarted.
"""
import argparse
import io
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'engines', 'otomate', 'tools'))

TARGET = 'GLOBAL/COMMON.tid'
FONT_ENTRY = 'WINDOW/FONT/advfont.ffu'
FONT_DIR = 'D:/VE/Font/Newsreader/static'
TITLE_FONT = 'Newsreader_24pt-SemiBold.ttf'

TITLE = 'Trợ giúp'
PROMPT = 'Đóng cửa sổ trợ giúp'

W, H = 896, 1024
TITLE_BOX = (180, 656, 452, 724)          # x0, y0, x1, y1 (exclusive), multiples of 4
TITLE_CLEAN_ROW = 653                     # a bar row no glyph reaches: alpha per column
TITLE_CENTRE_X, TITLE_BASELINE, TITLE_CAP = 315.5, 702, 33
MARGIN = 2                                # ink must stay this far inside its box

PROMPT_BOX = (28, 748, 640, 820)
PROMPT_SCALE = 0.516 * 1920 / 1816       # texture px per glyph px
STEP_EXTRA = 0.5                          # glyph px the engine adds to each advance
ICON_GAP = 6.3                            # texture px from the icon's ink to the pen
ICON_ROW = 58                             # glyph cell row level with the icon's centre
CELL = 115                                # glyph cell height of advfont.ffu
WINDOW_CENTRE_X = 321.5                   # the window's centre in the prompt sprite
SAFE_X = (29, 615)                        # what the JP art proves the sprite shows
ICON_W, ICON_ROWS = 68, (748, 820)        # the B icon's block span (ink from x+1, rows 750..816)
ICON_INK_W = 67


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


def inside(alpha, box, what, x_range=None):
    """Ink box of `alpha` (H, W); it must sit MARGIN inside `box` (and inside x_range)."""
    import numpy as np
    ys, xs = np.where(alpha > 0)
    x0, y0, x1, y1 = box
    ink = (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))
    if not (ink[0] >= x0 + MARGIN and ink[1] >= y0 + MARGIN
            and ink[2] < x1 - MARGIN and ink[3] < y1 - MARGIN):
        raise SystemExit('%s: ink %r leaves its box %r' % (what, ink, box))
    if x_range and not (x_range[0] <= ink[0] and ink[2] <= x_range[1]):
        raise SystemExit('%s: ink x %d..%d leaves %r' % (what, ink[0], ink[2], x_range))
    return ink


def ffu_glyphs(ffu):
    """ch -> (RGBA uint8 array of the glyph cell, advance) from an advfont-style .ffu."""
    import numpy as np
    pal = np.array(ffu.palettes[0], np.uint8)

    def glyph(ch):
        gi = ffu.index(ch)
        if gi is None:
            raise SystemExit('%r is not in the font' % ch)
        _w, _h, rows = ffu.bitmap(gi)
        return pal[np.array(rows, np.uint8)], ffu.glyphs[gi]['adv']
    return glyph


def render_line(glyphs, text, scale, dx=0.0, dy=0.0):
    """`text` laid out like the engine does (step = advance + STEP_EXTRA), scaled by `scale`,
    its pen origin shifted by (dx, dy) < 1 texture px. Returns straight-alpha RGBA float array."""
    from PIL import Image
    import numpy as np
    cells = [glyphs(ch) for ch in text]
    pad_x, pad_y = int(round(dx / scale)), int(round(dy / scale))
    pens, pen = [], float(pad_x)
    for img, adv in cells:
        pens.append(int(round(pen)))
        pen += adv + STEP_EXTRA
    wide = max(p + img.shape[1] for p, (img, _a) in zip(pens, cells)) + 8
    high = max(img.shape[0] for img, _a in cells) + pad_y + 8
    canvas = np.zeros((high, wide, 4))                 # premultiplied, source-over in order
    for p, (img, _a) in zip(pens, cells):
        src = img.astype(np.float64)
        a = src[..., 3:4] / 255
        h, w = img.shape[:2]
        dst = canvas[pad_y:pad_y + h, p:p + w]
        dst[..., :3] = src[..., :3] * a + dst[..., :3] * (1 - a)
        dst[..., 3:4] = 255 * a + dst[..., 3:4] * (1 - a)
    im = Image.fromarray(np.clip(np.rint(canvas), 0, 255).astype(np.uint8), 'RGBa')
    im = im.resize((max(1, round(wide * scale)), max(1, round(high * scale))), Image.LANCZOS)
    return np.array(im.convert('RGBA')).astype(np.float64)


def find_icon(a):
    """Block x of the B icon in the decoded texture `a` (float RGBA)."""
    import numpy as np
    cols = np.where((a[750:817, :SAFE_X[1], 3] > 8).any(0))[0]
    if not len(cols):
        raise SystemExit('no B icon in rows 750..816 - not the expected art')
    ix = int(cols[0]) - 1
    if ix % 4 or a[750:817, ix + 1:ix + 1 + ICON_INK_W, 3].max() < 255:
        raise SystemExit('the B icon at x=%d is not where its blocks start + 1' % (ix + 1))
    return ix


def prompt_layout(glyphs):
    """(icon block x, pen x, cell top y, rendered text) of the centred B row."""
    probe = render_line(glyphs, PROMPT, PROMPT_SCALE)
    import numpy as np
    right = np.where(probe[..., 3].max(0) > 0)[0].max() + 1          # pen -> end of ink
    group = ICON_INK_W + ICON_GAP + right
    ix = int(round((WINDOW_CENTRE_X - group / 2 - 1) / 4)) * 4
    pen_x = ix + 1 + ICON_INK_W + ICON_GAP
    top_y = (750 + 816) / 2 - ICON_ROW * PROMPT_SCALE
    text = render_line(glyphs, PROMPT, PROMPT_SCALE, pen_x % 1, top_y % 1)
    return ix, int(pen_x), int(top_y), text


def target(img, font_dir, glyphs):
    """(decoded texture with the two rectangles redrawn as uint8 RGBA, (icon from, icon to))."""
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

    # prompt: lift the icon out, clear the box, put the icon back centred, then the text
    src = find_icon(a)
    r0, r1 = ICON_ROWS
    icon = a[r0:r1, src:src + ICON_W].copy()
    dst, pen_x, top_y, text = prompt_layout(glyphs)
    x0, y0, x1, y1 = PROMPT_BOX
    a[y0:y1, x0:x1] = 0
    a[r0:r1, dst:dst + ICON_W] = icon
    h, w = text.shape[:2]
    layer = np.zeros((H, W, 4))
    layer[top_y:top_y + h, pen_x:pen_x + w] = text[:H - top_y, :W - pen_x]
    inside(layer[..., 3], PROMPT_BOX, 'prompt', SAFE_X)
    if np.where(layer[..., 3].max(0) > 0)[0].min() < dst + ICON_W:
        raise SystemExit('the prompt text runs into the B icon blocks')
    al = layer[..., 3:4] / 255
    a[..., :3] = layer[..., :3] * al + a[..., :3] * (1 - al)
    a[..., 3:4] = layer[..., 3:4] + a[..., 3:4] * (1 - al)
    group = (dst + 1, int(np.where(layer[..., 3].max(0) > 0)[0].max()))
    if not (SAFE_X[0] <= group[0] and group[1] <= SAFE_X[1]):
        raise SystemExit('the B row %r leaves %r' % (group, SAFE_X))

    out = np.clip(np.rint(a), 0, 255).astype(np.uint8)
    # outside the two boxes nothing may differ from the decoded input
    keep = np.ones((H, W), bool)
    for bx0, by0, bx1, by1 in (TITLE_BOX, PROMPT_BOX):
        keep[by0:by1, bx0:bx1] = False
    if (out[keep] != np.array(img.convert('RGBA'))[keep]).any():
        raise SystemExit('drawing spilled outside the boxes')
    return out, (src, dst)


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


def patch_payload(payload, rgba, icon=None):
    """New payload with the blocks of TITLE_BOX and PROMPT_BOX re-encoded from `rgba`, and the
    B icon's blocks copied byte for byte from block column icon[0] to icon[1] of `payload`."""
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
    if icon:
        src, dst = icon
        assert src % 4 == dst % 4 == 0
        for by in range(ICON_ROWS[0] // 4, ICON_ROWS[1] // 4):
            s = (by * per_row + src // 4) * 16
            d = (by * per_row + dst // 4) * 16
            out[d:d + ICON_W * 4] = payload[s:s + ICON_W * 4]
    return bytes(out)


def plan(c, font_dir):
    """(file offset of the entry, old entry bytes, new entry bytes, new RGBA)."""
    import tid
    from ffu import FFU
    rows = {full: r for _i, full, r in c.files()}
    for name in (TARGET, FONT_ENTRY):
        if name not in rows:
            raise SystemExit('%s is not in the CPK' % name)
    r = rows[TARGET]
    if r['FileSize'] != r['ExtractSize']:
        raise SystemExit('%s is stored compressed; this tool only edits plain entries' % TARGET)
    raw = c.read(r)
    t = tid.TID(raw)
    if (t.width, t.height, t.fourcc) != (W, H, b'DXT5') or t.payload_size != W * H:
        raise SystemExit('%s is %dx%d %r, expected %dx%d DXT5'
                         % (TARGET, t.width, t.height, t.fourcc, W, H))
    font = FFU(c.read(rows[FONT_ENTRY]))
    rgba, icon = target(t.image(), font_dir, ffu_glyphs(font))
    body = patch_payload(t.body(), rgba, icon)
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
