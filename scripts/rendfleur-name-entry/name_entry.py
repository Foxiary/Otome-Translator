#!/usr/bin/env python3
"""
name_entry.py - Rendfleur (Switch, JP ROM 0100B5800C0E4000): Latin name-entry keyboard
and English labels on the name-entry screen.

    python name_entry.py <romfs/CONTENTS dir> --parts-from <English TL NAME_ENTRY_PARTS.tid>
                         [--backup-dir DIR] [--preview DIR] [--dry-run]

It patches three entries IN PLACE (same size, so no repack, and whatever else is in
the two .cpk files is left alone - they are 4.9 GB and 78 MB and may hold other work):

    SYSTEM.cpk  DATABASE/dbWordInput.gbin                    the keyboard grid  (3,120 B)
    GAME.cpk    ADV/PARTS/NAME_ENTRY/NAME_ENTRY_BG.tid       footer: Select/Confirm/Clear/Back
    GAME.cpk    ADV/PARTS/NAME_ENTRY/NAME_ENTRY_PARTS.tid    buttons: Clear/Reset/Title/Done

HOW THE GRID WORKS (read off the JP `main`, see README.md)
    The exe lays the grid out from an id table (15 columns x 4 rows, rodata 0x249b8c);
    each id is a record of dbWordInput.gbin, which is **Shift-JIS**, not UTF-8 (so
    gbnl.GBNL.build() must not be used on it). Record = key string (the cell's label,
    one full-width char), type, variant string. Type 2 = plain key (typed at once),
    type 0 / 5 = opens a popup listing the variant string, -1 = blank, 7..10 = the
    four buttons. Only 46 plain cells + the symbol key can be selected, so:

        row 0   A B C D E F G H I J K L M N O          J K Q V X Z are popup keys:
        row 1   P Q R S T U V W X Y Z a b c d          pressing one lists  Ｊ ｊ  etc.
        row 2   e f g h i l _ m _ n o p r s t
        row 3   u _ w _ y #                            # = digits + symbols popup

    Full-width letters (U+FF21..) are used because the grid is laid out for full-width cells.
    Whether the text lines up with the cursor boxes is decided by the font (README.md,
    'Cursor alignment'): FW letters/digits must keep advance 99 at cell height 115.

BOTH .tid ARE RAW BGRA32 (fourcc 0): nothing to re-encode, the 128-byte header stays.
"""
import argparse
import hashlib
import mmap
import os
import struct
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', 'engines', 'otomate', 'tools'))
import cpk as _cpk                                   # noqa: E402

WORDINPUT = 'DATABASE/dbWordInput.gbin'
BG = 'ADV/PARTS/NAME_ENTRY/NAME_ENTRY_BG.tid'
PARTS = 'ADV/PARTS/NAME_ENTRY/NAME_ENTRY_PARTS.tid'

FONT = 'C:/Windows/Fonts/times.ttf'                 # close to the face the footer already used
FONT_SIZE = 27
BASE_Y = 950                                         # the old caps ran y = 933..949

# footer words: (text, x where the old word began, old word x-extent incl. margin)
FOOTER = [
    ('Select',  732,  726,  852),
    ('Confirm', 968,  962, 1034),
    ('Clear',  1198, 1192, 1248),
    ('Back',   1433, 1427, 1508),
]
Y0, Y1 = 920, 966                                    # rows holding the old words

# md5 of the BG as the 2023 Vietnamese patch ships it. The footer redraw is not byte-for-byte
# repeatable (it re-inpaints anti-aliasing), so a BG that is not this one is left alone
# unless --force is given.
STOCK_BG_MD5 = {'fb33afb6787eca65cebfb915b6c946cf'}


# ------------------------------------------------------------------ cpk access
class _M(mmap.mmap):
    """mmap with the bytes.index() cpk.UTF wants; CPK() itself would slurp 4.9 GB."""
    def index(self, sub, start=0, end=None):
        i = self.find(sub, start)
        if i < 0:
            raise ValueError('substring not found')
        return i


def open_cpk(path, write=False):
    f = open(path, 'r+b' if write else 'rb')
    m = _M(f.fileno(), 0, access=mmap.ACCESS_WRITE if write else mmap.ACCESS_READ)
    c = _cpk.CPK.__new__(_cpk.CPK)
    c.path, c.raw, c._f = path, m, f
    c.head = _cpk.UTF(m, 0x10)
    c.hdr = h = c.head.rows[0]
    c.toc_off, c.content_off = h['TocOffset'], h['ContentOffset']
    c.align = h['Align'] or 16
    c.toc = _cpk.UTF(m, c.toc_off + 0x10)
    c.base = min(c.toc_off, c.content_off)
    return c


def locate(c, name):
    """(absolute offset, size) of an uncompressed entry."""
    for _i, full, r in c.files():
        if full == name:
            if r['FileSize'] != r['ExtractSize']:
                raise SystemExit('%s is compressed in %s' % (name, c.path))
            return c.base + r['FileOffset'], r['FileSize']
    raise SystemExit('%s not found in %s' % (name, c.path))


# ------------------------------------------------------------ dbWordInput.gbin
def build_wordinput(d):
    h = d.rfind(b'GBNL')
    tbl, n, stride, ncol, tbl_end, _n_slot, pool_off = struct.unpack_from('<7I', d, h + 0x14)
    assert (tbl, n, stride, ncol) == (0, 55, 48, 7), 'not the stock dbWordInput'

    def cs(rel):
        s = pool_off + rel
        return d[s:d.index(b'\0', s)].decode('cp932')

    recs = []
    for i in range(n):
        b = d[i * stride:(i + 1) * stride]
        recs.append(dict(
            id=struct.unpack_from('<i', b, 0)[0],
            key=cs(struct.unpack_from('<q', b, 8)[0]),
            type=struct.unpack_from('<i', b, 16)[0],
            var=cs(struct.unpack_from('<q', b, 24)[0]),
            cnt=struct.unpack_from('<i', b, 32)[0],
            raw=b))

    up = lambda c: chr(0xFF21 + ord(c) - 65)
    lo = lambda c: chr(0xFF41 + ord(c) - 97)

    # cells the exe can select, in screen order (record index == id for 0..50)
    cells = list(range(0, 36)) + [37] + list(range(39, 46)) + [47, 49]
    pair = set('JKQVXZ')                       # the six rarest letters share one key
    layout = [(c, 'pair' if c in pair else 'plain') for c in 'ABCDEFGHIJKLMNOPQRSTUVWXYZ']
    layout += [(c, 'plain') for c in 'abcdefghijklmnopqrstuvwxyz' if c.upper() not in pair]
    assert len(layout) == len(cells) == 46

    for cid, (c, kind) in zip(cells, layout):
        r = recs[cid]
        assert r['id'] == cid
        if kind == 'pair':
            r.update(key=up(c), type=0, var=up(c) + lo(c.lower()), cnt=2)
        elif c.isupper():
            r.update(key=up(c), type=2, var=up(c), cnt=1)
        else:
            r.update(key=lo(c), type=2, var=lo(c), cnt=1)

    # the old 記 key: digits + symbols (popup lines are cut every 32 bytes = 16 chars)
    sym = '０１２３４５６７８９' + '！？．，－＋' + '＆＠＃＄％＝～／（）・' + '\u3000'
    assert len(sym) == 28 and recs[50]['id'] == 50 and recs[50]['type'] == 5
    recs[50].update(key='＃', var=sym, cnt=len(sym))

    pool, seen = bytearray(), {}

    def add(s):
        if s not in seen:
            seen[s] = len(pool)
            pool.extend(s.encode('cp932') + b'\0')
        return seen[s]

    out = bytearray()
    for r in recs:
        b = bytearray(r['raw'])
        struct.pack_into('<q', b, 8, add(r['key']))
        struct.pack_into('<i', b, 16, r['type'])
        struct.pack_into('<q', b, 24, add(r['var']))
        struct.pack_into('<i', b, 32, r['cnt'])
        out += b
    room = h - pool_off
    assert len(pool) <= room
    pool.extend(b'\0' * (room - len(pool)))          # keep the size: it is patched in place
    foot = bytearray(d[h:h + 64])
    struct.pack_into('<I', foot, 0x28, len(seen))    # n_slot = distinct strings (CR's file agrees)
    return bytes(out) + d[tbl_end:pool_off] + bytes(pool) + bytes(foot)


# ------------------------------------------------------------------ textures
def _dilate(m, r):
    out = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            out |= np.roll(np.roll(m, dy, 0), dx, 1)
    return out


def build_bg(d):
    raw = bytearray(d)
    w, h = struct.unpack_from('<II', raw, 0x44)
    off = struct.unpack_from('<I', raw, 0x5C)[0]
    assert (w, h) == (1920, 1080) and raw[0x64:0x68] == b'\0\0\0\0', 'not the stock BG'
    px = np.frombuffer(raw, dtype=np.uint8, count=w * h * 4, offset=off).reshape(h, w, 4).copy()
    font = ImageFont.truetype(FONT, FONT_SIZE)
    for word, x, e0, e1 in FOOTER:
        e1 = max(e1, x + int(font.getlength(word)) + 8)   # new word may be wider than the old
        reg = px[Y0:Y1, e0:e1, :3].astype(np.float32)
        ink = _dilate(reg.max(axis=2) > 60, 3)            # old glyphs + anti-aliasing
        bg = reg.copy()
        # the bar is only black on its left; toward its right end it fades to dark purple,
        # so rebuild each row from its nearest clean pixels instead of filling with black
        for yy in range(bg.shape[0]):
            good = np.where(~ink[yy])[0]
            assert len(good) > 2
            for c in range(3):
                bg[yy, :, c] = np.interp(np.arange(bg.shape[1]), good, reg[yy, good, c])
        mask = Image.new('L', (e1 - e0 + 40, Y1 - Y0), 0)
        ImageDraw.Draw(mask).text((x - e0, BASE_Y - Y0), word, font=font, fill=255, anchor='ls')
        m = (np.asarray(mask)[:, :e1 - e0].astype(np.float32) / 255.0)[..., None]
        px[Y0:Y1, e0:e1, :3] = np.clip(bg * (1 - m) + 255 * m, 0, 255).astype(np.uint8)
    raw[off:off + w * h * 4] = px.tobytes()
    return bytes(raw)


def build_parts(mod, en):
    for name, t in (('current', mod), ('English TL', en)):
        assert len(t) == 799872 and struct.unpack_from('<II', t, 0x44) == (1136, 176) \
            and t[0x64:0x68] == b'\0\0\0\0', '%s PARTS is not 1136x176 BGRA32' % name
    # the TL's header differs in a few bytes nobody has explained: keep our own, take the pixels
    return mod[:128] + en[128:]


def save_png(tid, path):
    w, h = struct.unpack_from('<II', tid, 0x44)
    o = struct.unpack_from('<I', tid, 0x5C)[0]
    Image.frombytes('RGBA', (w, h), tid[o:o + w * h * 4], 'raw', 'BGRA').save(path)


# ---------------------------------------------------------------------- main
def md5(b):
    return hashlib.md5(b).hexdigest()


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('contents', help='romfs/CONTENTS folder holding GAME.cpk and SYSTEM.cpk')
    ap.add_argument('--parts-from', help="the English fan TL's NAME_ENTRY_PARTS.tid "
                    '(Clear / Reset / Title / Done); without it the buttons are left alone')
    ap.add_argument('--backup-dir', help='keep the original bytes of each entry here '
                    '(an existing backup is never overwritten)')
    ap.add_argument('--preview', help='write PNG previews here')
    ap.add_argument('--force', action='store_true',
                    help='redraw the footer even if the BG is not the stock Vietnamese-patch one')
    ap.add_argument('--dry-run', action='store_true', help='build and report, write nothing')
    a = ap.parse_args()

    write = not a.dry_run
    sysc = open_cpk(os.path.join(a.contents, 'SYSTEM.cpk'), write)
    gamec = open_cpk(os.path.join(a.contents, 'GAME.cpk'), write)
    jobs = []                                        # (cpk, entry name, builder)
    jobs.append((sysc, WORDINPUT, build_wordinput))
    jobs.append((gamec, BG, build_bg))
    if a.parts_from:
        en = open(a.parts_from, 'rb').read()
        jobs.append((gamec, PARTS, lambda cur: build_parts(cur, en)))

    if a.backup_dir:
        os.makedirs(a.backup_dir, exist_ok=True)
    if a.preview:
        os.makedirs(a.preview, exist_ok=True)

    for c, name, build in jobs:
        off, size = locate(c, name)
        cur = bytes(c.raw[off:off + size])
        if name == BG and md5(cur) not in STOCK_BG_MD5 and not a.force:
            print('%-44s not the stock BG (already patched?) - skipped, use --force to redraw' % name)
            continue
        new = build(cur)
        assert len(new) == size, (name, len(new), size)
        state = 'already patched' if new == cur else 'changes %d bytes' % sum(x != y for x, y in zip(new, cur))
        print('%-44s @%-11d %9d B  %s  md5 %s -> %s' % (name, off, size, state, md5(cur)[:8], md5(new)[:8]))
        if a.backup_dir:
            bk = os.path.join(a.backup_dir, os.path.basename(c.path) + '__' + name.replace('/', '_'))
            if not os.path.exists(bk):
                open(bk, 'wb').write(cur)
        if a.preview and name.endswith('.tid'):
            save_png(new, os.path.join(a.preview, os.path.basename(name).replace('.tid', '.png')))
        if write and new != cur:
            c.raw[off:off + size] = new
            c.raw.flush()
            assert bytes(c.raw[off:off + size]) == new, 'readback mismatch for ' + name
    print('dry run, nothing written' if a.dry_run else 'done')


if __name__ == '__main__':
    main()
