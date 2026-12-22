"""Checks for scripts/reine-question-text/{help_text,help_art,confirm_text}.py (the Help window,
and "Quyết định" -> "Xác nhận" on the confirm labels).
Run: python -I scripts/test_reine_help.py"""
import importlib.util
import os
import struct
import sys

here = os.path.dirname(os.path.abspath(__file__))


def load(name, *path):
    spec = importlib.util.spec_from_file_location(name, os.path.join(here, *path))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


ht = load('help_text', 'reine-question-text', 'help_text.py')
ha = load('help_art', 'reine-question-text', 'help_art.py')
ct = load('confirm_text', 'reine-question-text', 'confirm_text.py')
import gbnl  # noqa: E402  (on sys.path through help_text)

# --- the texts --------------------------------------------------------------------------------
target = ht.TEXTS['HELP_TARGET_SELECT']
# the envelope follows the noun that names it, never leads the line as in Japanese
assert not target.startswith('#Icon') and 'biểu tượng #Icon[12]#n' in target
assert target.count('#Icon[12]') == 1
assert ht.TEXTS['HELP_COLLECT_SELECT'] == ht.TEXTS['HELP_STANDBY_SELECT']   # they share one string
for t in ht.TEXTS.values():
    assert t.endswith(ht.BUTTONS) and '、' not in t and '・' not in t
    assert ht.show(ht.encode(t)) == t                                     # pseudo code points round-trip


# --- a tiny GSTL shaped like strKeyHelp.gstr ----------------------------------------------------
def gstl(records, pad=None):
    """records: [(key, text)], texts may repeat (then the cells share one string).
    pad: {key: n} free NULs left after that record's text, as an earlier in-place cut leaves."""
    pad = pad or {}
    pool, rel = bytearray(), {}
    cells = []
    for key, text in records:
        for s in (key, text):
            b = s.encode('utf-8')
            if b not in rel:
                rel[b] = len(pool)
                pool += b + b'\x00'
                if s == text:
                    pool += b'\x00' * pad.get(key, 0)
        cells.append((rel[key.encode('utf-8')], rel[text.encode('utf-8')]))
    tbl, stride = 0x40, 16
    tbl_end = tbl + stride * len(cells)
    pool_off = tbl_end + 8
    hdr = bytearray(b'GSTL' + b'\x00' * 0x3C)
    struct.pack_into('<7I', hdr, 0x14, tbl, len(cells), stride, 2, tbl_end, 2 * len(cells), pool_off)
    body = b''.join(struct.pack('<QQ', k, t) for k, t in cells)
    return bytes(hdr) + body + struct.pack('<HHHH', 5, 0, 5, 8) + bytes(pool)


def enc(s):
    return ht.encode(s).decode('utf-8')


OLD_TARGET = enc('#Icon[12]Chạm vào biểu tượng#nLựa chọn nhân vật, quyết định'
                 '#n#n#Icon[9]Chọn #Icon[1]Quyết định')
OLD_COLLECT = enc('Chạm vào biểu tượng để chọn,#nChọn và kéo lên để quyết định'
                  '#n#n#Icon[9]Chọn #Icon[1]Quyết định')
recs = [('HELP_OK', enc('Quyết định')), ('HELP_TARGET_SELECT', OLD_TARGET),
        ('HELP_COLLECT_SELECT', OLD_COLLECT), ('HELP_STANDBY_SELECT', OLD_COLLECT)]
raw = gstl(recs, pad={'HELP_TARGET_SELECT': 1, 'HELP_COLLECT_SELECT': 2})
assert gbnl.GBNL(raw).build({}) == raw

writes = ht.plan_gstr(raw)
assert len(writes) == 2
assert [w[3] for w in writes] == [['HELP_TARGET_SELECT'], ['HELP_COLLECT_SELECT', 'HELP_STANDBY_SELECT']]
new = bytearray(raw)
for at, old, rep, _names in writes:
    assert new[at:at + len(old)] == old and len(rep) == len(old) and rep.endswith(b'\x00')
    new[at:at + len(rep)] = rep
new = bytes(new)
assert len(new) == len(raw)
g = gbnl.GBNL(new)
got = {g.record(i)[0]: ht.show(g.record(i)[1].encode('utf-8')) for i in range(g.n)}
assert got['HELP_OK'] == 'Quyết định'                                   # untouched record
for key, text in ht.TEXTS.items():
    assert got[key] == text, (key, got[key])
assert ht.plan_gstr(new) == []                                           # re-run: nothing to do

# a slot too small is refused, never cut
tight = gstl([('HELP_TARGET_SELECT', 'x'), ('HELP_COLLECT_SELECT', OLD_COLLECT),
              ('HELP_STANDBY_SELECT', OLD_COLLECT)])
try:
    ht.plan_gstr(tight)
except SystemExit as e:
    assert 'do not fit' in str(e)
else:
    raise AssertionError('wrote a string longer than its slot')

# a string shared with a record this tool does not own is refused
shared = gstl([('HELP_OTHER', OLD_COLLECT), ('HELP_TARGET_SELECT', OLD_TARGET),
               ('HELP_COLLECT_SELECT', OLD_COLLECT), ('HELP_STANDBY_SELECT', OLD_COLLECT)])
try:
    ht.plan_gstr(shared)
except SystemExit as e:
    assert 'shared' in str(e)
else:
    raise AssertionError('rewrote a string another record shows')

# --- the art --------------------------------------------------------------------------------
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

for x0, y0, x1, y1 in (ha.TITLE_BOX, ha.PROMPT_BOX):
    assert x0 % 4 == y0 % 4 == x1 % 4 == y1 % 4 == 0
    assert 0 <= x0 < x1 <= ha.W and 0 <= y0 < y1 <= ha.H
# the boxes do not overlap, the clean bar row lies outside the title box; the prompt box holds the
# English icon's blocks (x 28..95) and the whole span the JP art shows
assert ha.TITLE_BOX[3] <= ha.PROMPT_BOX[1]
assert not ha.TITLE_BOX[1] <= ha.TITLE_CLEAN_ROW < ha.TITLE_BOX[3]
assert ha.PROMPT_BOX[0] <= 28 and ha.SAFE_X[1] < ha.PROMPT_BOX[2]
assert ha.PROMPT_BOX[1] <= ha.ICON_ROWS[0] < ha.ICON_ROWS[1] <= ha.PROMPT_BOX[3]
assert abs(ha.PROMPT_SCALE - 0.5455) < 0.0005

# DXT5 through Pillow: white text-like alpha survives within a few levels
ramp = np.zeros((8, 16, 4), np.uint8)
ramp[..., :3] = 255
ramp[..., 3] = np.tile(np.linspace(0, 255, 16).astype(np.uint8), (8, 1))
blocks = ha.encode_dxt5(ramp)
assert len(blocks) == 16 * 8
back = np.array(Image.frombytes('RGBA', (16, 8), blocks, 'bcn', (3,)))
assert np.abs(back[..., 3].astype(int) - ramp[..., 3]).max() <= 24
assert (back[..., :3] == 255).all()

# only the blocks of the two boxes change
rgba = np.full((ha.H, ha.W, 4), 255, np.uint8)
payload = bytes(ha.W * ha.H)
out = ha.patch_payload(payload, rgba)
assert len(out) == len(payload)
o = np.frombuffer(out, np.uint8).reshape(-1, 16)
changed = np.where(o.any(1))[0]
bx, by = changed % (ha.W // 4) * 4, changed // (ha.W // 4) * 4
inside = np.zeros(len(changed), bool)
for x0, y0, x1, y1 in (ha.TITLE_BOX, ha.PROMPT_BOX):
    inside |= (bx >= x0) & (bx < x1) & (by >= y0) & (by < y1)
assert inside.all()
n_blocks = sum((x1 - x0) * (y1 - y0) // 16 for x0, y0, x1, y1 in (ha.TITLE_BOX, ha.PROMPT_BOX))
assert len(changed) == n_blocks

# the icon's blocks are copied byte for byte, from the payload as it was
marked = bytearray(ha.W * ha.H)
per_row = ha.W // 4
for by in range(ha.ICON_ROWS[0] // 4, ha.ICON_ROWS[1] // 4):
    for bx in range(28 // 4, (28 + ha.ICON_W) // 4):
        at = (by * per_row + bx) * 16
        marked[at:at + 16] = bytes([by % 251, bx]) * 8
out = ha.patch_payload(bytes(marked), np.zeros((ha.H, ha.W, 4), np.uint8), (28, 44))
for by in range(ha.ICON_ROWS[0] // 4, ha.ICON_ROWS[1] // 4):
    for bx in range(28 // 4, (28 + ha.ICON_W) // 4):
        s_at = (by * per_row + bx) * 16
        d_at = (by * per_row + bx + 4) * 16
        assert out[d_at:d_at + 16] == marked[s_at:s_at + 16]


# the B row with a stand-in font: square letters, advance 36
def fake_glyphs(ch):
    cell = np.zeros((ha.CELL, 40, 4), np.uint8)
    cell[30:90, 4:30] = (255, 255, 255, 255)
    return cell, 36


one = ha.render_line(fake_glyphs, 'a', 1.0)
two = ha.render_line(fake_glyphs, 'aa', 1.0)
ink = np.where(two[..., 3].max(0) > 127)[0]
assert ink.min() == 4 and ink.max() == round(36 + ha.STEP_EXTRA) + 29             # step = adv + 0.5
assert one.shape[0] == two.shape[0]

if os.path.isdir(ha.FONT_DIR):
    art = np.zeros((ha.H, ha.W, 4), np.uint8)
    art[650:728, 70:562, 3] = 255                                         # the black title bar
    art[750:817, 29:96] = (0, 0, 0, 255)                                  # the B icon
    before = art.copy()
    done, (src, dst) = ha.target(Image.fromarray(art, 'RGBA'), ha.FONT_DIR, fake_glyphs)
    assert src == 28 and dst % 4 == 0 and dst != src
    x0, y0, x1, y1 = ha.TITLE_BOX
    assert done[y0:y1, x0:x1, 0].max() == 255                             # white title text
    assert ha.find_icon(done.astype(float)) == dst                       # the icon moved whole
    assert (done[750:817, dst + 1:dst + 68] == before[750:817, 29:96]).all()
    row = np.where((done[748:820, :, 3] > 0).any(0))[0]
    assert ha.SAFE_X[0] <= row.min() and row.max() <= ha.SAFE_X[1]
    assert abs((row.min() + row.max()) / 2 - ha.WINDOW_CENTRE_X) <= 2.5   # centred in the window
    keep = np.ones((ha.H, ha.W), bool)
    for x0, y0, x1, y1 in (ha.TITLE_BOX, ha.PROMPT_BOX):
        keep[y0:y1, x0:x1] = False
    assert (done[keep] == before[keep]).all()
    again, (src2, dst2) = ha.target(Image.fromarray(done, 'RGBA'), ha.FONT_DIR, fake_glyphs)
    assert (again == done).all() and src2 == dst2 == dst                  # redrawn, not drawn over
    f = ha.font_for_cap(os.path.join(ha.FONT_DIR, ha.TITLE_FONT), ha.TITLE_CAP)
    c = ha.coverage(f, 'H', 100, 200, 'ls')
    rows = np.where((c > 0.5).any(1))[0]
    assert rows.max() - rows.min() + 1 == ha.TITLE_CAP
else:
    print('skip: no fonts at', ha.FONT_DIR)

# --- "Quyết định" -> "Xác nhận" (confirm_text.py) -------------------------------------------
for _f, _k, old, new in ct.CHANGES:
    assert 'Quyết định' in old and new == old.replace('Quyết định', 'Xác nhận').replace(' chọn?', ' lựa chọn?')
    ct.encode(new)                                                        # every letter has a slot

# fits: overwritten in place, the file keeps its size, the neighbour is untouched
raw = gstl([('HELP_OK', enc('Quyết định')), ('HELP_ADVANCE', enc('Tiếp tục'))])
new, done = ct.new_database('k', raw, [('HELP_OK', 'Quyết định', 'Xác nhận')])
assert len(new) == len(raw) and done == [(['HELP_OK'], 'Quyết định', 'Xác nhận')]
g = gbnl.GBNL(new)
assert ct.show(g.record(0)[1]) == 'Xác nhận' and ct.show(g.record(1)[1]) == 'Tiếp tục'
assert ct.new_database('k', new, [('HELP_OK', 'Quyết định', 'Xác nhận')]) == (new, [])   # re-run

# one byte too long for its slot: the pool is rebuilt, the shared string changes for both keys
CONF = [('A_CONF', 'Quyết định chọn?', 'Xác nhận lựa chọn?'), ('B_CONF', 'Quyết định chọn?', 'Xác nhận lựa chọn?')]
raw = gstl([('IDS_FIRST', enc('Có')), ('A_CONF', enc('Quyết định chọn?')),
            ('B_CONF', enc('Quyết định chọn?')), ('IDS_LAST', enc('Không'))])
assert len(ct.encode('Xác nhận lựa chọn?')) == len(ct.encode('Quyết định chọn?')) + 1
new, done = ct.new_database('g', raw, CONF)
assert len(new) == len(raw) + 1 and done == [(['A_CONF', 'B_CONF'], 'Quyết định chọn?', 'Xác nhận lựa chọn?')]
g = gbnl.GBNL(new)
got = {g.record(i)[0]: ct.show(g.record(i)[1]) for i in range(g.n)}
assert got == {'IDS_FIRST': 'Có', 'A_CONF': 'Xác nhận lựa chọn?', 'B_CONF': 'Xác nhận lựa chọn?',
               'IDS_LAST': 'Không'}
assert ct.new_database('g', new, CONF) == (new, [])

# refused: unexpected text, a string shared with a record not in the list, a missing record
for records, why in (([('A_CONF', enc('Chọn?')), ('B_CONF', enc('Chọn?'))], 'expected'),
                     ([('A_CONF', enc('Quyết định chọn?')), ('B_CONF', enc('Quyết định chọn?')),
                       ('C_OTHER', enc('Quyết định chọn?'))], 'shared'),
                     ([('A_CONF', enc('Quyết định chọn?'))], 'no record')):
    try:
        ct.new_database('g', gstl(records), CONF)
    except ValueError as e:
        assert why in str(e), (why, e)
    else:
        raise AssertionError('accepted: ' + why)

print('ok')
