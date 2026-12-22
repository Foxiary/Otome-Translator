"""Checks for scripts/reine-chapter-cards/chapter_cards.py. Run: python -I scripts/test_reine_chaptercards.py
Needs no game files: a made-up CL3 stands in for ADV/EFFECT/<n>.CL3; jp_rows.json (the measured Japanese ink
boxes, shipped next to the tool) supplies the real row geometry."""
import importlib.util
import json
import os
import struct
import sys

import numpy as np

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', 'engines', 'otomate', 'tools'))
spec = importlib.util.spec_from_file_location(
    'chapter_cards', os.path.join(here, 'reine-chapter-cards', 'chapter_cards.py'))
cc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cc)

# --- the tables ---------------------------------------------------------------------------------
data = cc.load_data()
assert set(data['atlases']) == set(cc.ATLASES) and set(data['jp_sha1']) == set(cc.TEXTS)
assert len(cc.TEXTS) == 117 == sum(cc.EXPECT_ROWS.values())
for key, (jp, vi) in cc.TEXTS.items():
    assert jp.strip() and vi.strip() and key.split('#')[0] in cc.ATLASES, key
    assert vi.count('|') <= 1 and not vi.startswith('|') and not vi.endswith('|'), key
    assert vi != jp
for atlas, v in data['atlases'].items():
    rows = v['rows']
    assert len(rows) == cc.EXPECT_ROWS[atlas], atlas
    w, h = v['size']
    cx0, cx1 = cc.ATLASES[atlas][2]
    for x0, x1, y0, y1 in rows:
        assert cx0 <= x0 < x1 <= cx1 and 0 <= y0 < y1 <= h, (atlas, x0, x1, y0, y1)
    assert all(rows[i][3] < rows[i + 1][2] for i in range(len(rows) - 1)), atlas        # ink rows are apart
    if cc.kind_of(atlas) == 'sub':
        assert len(v['keys']) == len(rows) and all(k['x'] < 0 for k in v['keys'])
        assert all(x1 - x0 <= cc.SUB_X[1] - cc.SUB_X[0] for x0, x1, _a, _b in rows)

# --- every rectangle is whole 4x4 blocks, inside the atlas, around its own ink, and apart from the next -
for atlas, v in data['atlases'].items():
    h4 = (v['size'][1] + 3) // 4 * 4
    rects = []
    for i, (x0, x1, y0, y1) in enumerate(v['rows']):
        rect, ink, xc = cc.geometry(atlas, v['rows'], i, h4)
        rx0, ry0, rx1, ry1 = rect
        assert rx0 % 4 == ry0 % 4 == rx1 % 4 == ry1 % 4 == 0, (atlas, i)
        assert ry0 <= y0 and y1 <= ry1 <= h4 and 0 <= ry0, (atlas, i, rect, y0, y1)    # holds its Japanese ink
        assert ink[1] >= ry0 + 2 and ink[3] <= ry1 - 2 and ink[0] < ink[2]
        if cc.kind_of(atlas) == 'head':
            assert (ink[0], ink[2]) == (x0, x1) and xc == (x0 + x1) / 2.0
        else:
            assert xc == cc.SUB_C and (ink[0], ink[2]) == cc.SUB_X
        rects.append(rect)
    for a, b in zip(rects, rects[1:]):
        assert a[3] <= b[1], (atlas, a, b)                  # rewriting one row cannot touch another's blocks
rl = [cc.geometry('23.head.L', data['atlases']['23.head.L']['rows'], i, 2036)[0] for i in range(20)]
rr = [cc.geometry('23.head.R', data['atlases']['23.head.R']['rows'], i, 2036)[0] for i in range(5)]
assert all(r[2] <= 1024 for r in rl) and all(r[0] >= 1024 for r in rr)                # the two columns apart

# --- a made-up CL3: a TID with the right header, and a CWD with one object and its key -----------
def make_tid(name, w, h, fill):
    hp = (h + 3) // 4 * 4
    pay = bytearray(w * hp)
    pay[:] = fill * (len(pay) // len(fill))
    head = bytearray(0x80)
    head[0:3] = b'TID'
    head[3] = 0x80
    struct.pack_into('<I', head, 4, 0x80 + len(pay))
    head[0x20:0x20 + len(name.encode('cp932'))] = name.encode('cp932')
    struct.pack_into('<2I', head, 0x44, w, h)
    struct.pack_into('<I', head, 0x58, len(pay))
    struct.pack_into('<I', head, 0x5C, 0x80)
    head[0x64:0x68] = b'DXT5'
    return bytes(head) + bytes(pay)


W, H = 1136, 130
tid = make_tid('章タイトル_レオン個別タイトル_2', W, H, bytes(range(16)))
d0 = b'CL3L' + b'\x00' * 28 + tid
found = cc.find_tids(d0)
assert len(found) == 1 and found[0][2:4] == (W, H) and found[0][5] == W * 132
info = cc.atlas_info(d0, '26.title')
assert d0[info['pay']:info['pay'] + 16] == bytes(range(16)) and info['h4'] == 132
for bad, atlas in ((b'CL3L', '26.title'), (d0 + tid, '26.title'), (d0, '26.head')):   # none / two / other: refuse
    try:
        cc.atlas_info(bad, atlas)
    except SystemExit:
        pass
    else:
        raise AssertionError('accepted a CL3 without exactly one matching atlas')

# the CWD: objects at +0x100 (record 316), keys at +0x240 (76), the table of 4 sections at +0x600
cwd = bytearray(b'CWDL003\x00' + b'\x00' * 0x800)
tab = 0x600
for k, (nm, cnt, sz, off) in enumerate([('CW_OBJECT', 2, 316, 0x100), ('CW_KEY', 1, 76, 0x380),
                                         ('CW_FILE', 0, 848, 0x700), ('CW_CLIP', 0, 256, 0x700)]):
    cwd[tab + 44 * k:tab + 44 * k + len(nm)] = nm.encode()
    struct.pack_into('<3I', cwd, tab + 44 * k + 32, cnt, sz, off)
for n, (nm, k0) in enumerate([('見出し_第３部レオン', 0xffffffff), ('タイトル名_レオン個別_共通01', 0)]):
    o = 0x100 + 316 * n
    b = nm.encode('cp932')
    cwd[o + 8:o + 8 + len(b)] = b
    struct.pack_into('<I', cwd, o + 28 * 4, k0)
struct.pack_into('<f', cwd, 0x380 + 7 * 4, -45.5)
d = b'CL3L' + b'\x00' * 12 + bytes(cwd) + b'\x00' * 64 + tid          # TID after the CWD, as in the files
objs = cc.title_objects(d)
assert [(i, n, x) for i, n, _at, x in objs] == [(1, 'タイトル名_レオン個別_共通01', -45.5)]
assert d[objs[0][2]:objs[0][2] + 4] == struct.pack('<f', -45.5)
try:
    cc.title_objects(b'CL3L' + b'\x00' * 64)
except SystemExit:
    pass
else:
    raise AssertionError('accepted a CL3 without a CWD')

# --- planning one card on the made-up CL3 ------------------------------------------------------
info = cc.atlas_info(d, '26.title')
fake = {'atlases': {'26.title': dict(rows=[[3, 351, 3, 106]], size=[W, H],
                                     keys=[dict(name=objs[0][1], at=objs[0][2], x=-45.5)])}}
edits, meta, rgba = cc.plan_card('26.title#0', d, info, fake, 'Mối tình định mệnh')
rect = meta['rect']
assert rect == (0, 0, 1124, 112), rect
assert len(edits) == 112 // 4 + 1                                    # one run per block row, then the key
*runs, (kat, kold, knew) = edits
assert all(len(o) == len(n) == 1124 // 4 * 16 for _a, o, n in runs)
assert kat == objs[0][2] and kold == struct.pack('<f', -45.5)
# the text is centred in the row (x 562) and the object moves so that point lands where the JP ink centre was
assert abs(struct.unpack('<f', knew)[0] - (-45.5 + (177 - cc.SUB_C) / 2.0)) < 1e-4
ys, xs = np.where(rgba[:, :, 3] > 0)
assert abs((xs.min() + xs.max() + 1) / 2.0 - cc.SUB_C) <= 2
assert meta['px'] == cc.STYLE['sub']['max_px']                       # short line: biggest size
wrong = dict(fake['atlases']['26.title'], keys=[dict(name='x', at=objs[0][2], x=-45.5)])
try:
    cc.plan_card('26.title#0', d, info, {'atlases': {'26.title': wrong}})
except SystemExit:
    pass
else:
    raise AssertionError('accepted a different object than the one measured')

# --- drawing ----------------------------------------------------------------------------------------
checked = 0
for key, (jp, vi) in cc.TEXTS.items():
    atlas, row = key.split('#')
    row = int(row)
    h4 = (data['atlases'][atlas]['size'][1] + 3) // 4 * 4
    rect, ink, xc = cc.geometry(atlas, data['atlases'][atlas]['rows'], row, h4)
    kind = cc.kind_of(atlas)
    rgba, px = cc.draw_row(kind, vi, rect, xc, ink)
    x0, y0, x1, y1 = rect
    assert rgba.shape == (y1 - y0, x1 - x0, 4) and rgba.dtype == np.uint8
    ys, xs = np.where(rgba[:, :, 3] > 0)
    assert len(xs) > 100, key
    assert xs.min() + x0 >= ink[0] - 1 and xs.max() + 1 + x0 <= ink[2] + 1, key          # inside the box
    assert ys.min() + y0 >= ink[1] - 1 and ys.max() + 1 + y0 <= ink[3] + 1, key
    assert abs((xs.min() + xs.max() + 1) / 2.0 + x0 - xc) <= 2, key                      # centred where wanted
    assert 12 <= px <= cc.STYLE[kind]['max_px'], (key, px)
    if key in ('26.title#0', '23.head.L#4', '33.head#2', '23.t01#4'):
        solid = rgba[:, :, 3] == 255
        cols = rgba[solid][:, :3]
        fill = np.array(cc.STYLE[kind]['fill'])
        halo = np.array(cc.STYLE[kind]['halo'])
        assert (np.abs(cols - fill).sum(axis=1) < 30).any() and (np.abs(cols - halo).sum(axis=1) < 30).any()
        _r2, px2 = cc.draw_row(kind, vi + ' và hơn thế nữa', rect, xc, ink)
        assert px2 <= px, (key, px, px2)                    # a longer line never gets a bigger font
    checked += 1
assert checked == 117
try:                                                      # nothing fits: error, not a clipped draw
    rect, ink, xc = cc.geometry('23.t01', data['atlases']['23.t01']['rows'], 4, 2036)
    cc.draw_row('sub', 'Kỵ sĩ ' * 40, rect, xc, ink)
except SystemExit:
    pass
else:
    raise AssertionError('drew a line no size fits')

# --- encoding: one 16-byte block per 4x4, in raster order; clear pixels decode back to clear ------
blk = cc.encode_dxt5(np.zeros((8, 16, 4), dtype=np.uint8))
assert len(blk) == (8 // 4) * (16 // 4) * 16
rng = np.random.default_rng(1)
a = rng.integers(0, 256, (12, 40, 4), dtype=np.uint8)
assert cc.encode_dxt5(a) == b''.join(cc.encode_dxt5(np.ascontiguousarray(a[y:y + 4])) for y in range(0, 12, 4))
from PIL import Image
rect, ink, xc = cc.geometry('23.head.L', data['atlases']['23.head.L']['rows'], 4, 2036)
rgba, _px = cc.draw_row('head', cc.TEXTS['23.head.L#4'][1], rect, xc, ink)
blocks = cc.encode_dxt5(rgba)
w, h = rect[2] - rect[0], rect[3] - rect[1]
back = np.asarray(Image.frombytes('RGBA', (w, h), blocks, 'bcn', (3,)))
assert back.shape == rgba.shape
assert np.abs(back[:, :, 3].astype(int) - rgba[:, :, 3].astype(int)).mean() < 2.0       # alpha survives DXT5
assert (back[rgba[:, :, 3] == 0][:, 3] < 8).mean() > 0.97                                 # clear stays clear

print('ok')
