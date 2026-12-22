"""Checks for scripts/reine-option-text/{option_text,option_layout}.py (ASCII ON / OFF, and the
slider words of the game-settings screen moved left).
Run: python -I scripts/test_reine_option.py"""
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


ot = load('option_text', 'reine-option-text', 'option_text.py')
ol = load('option_layout', 'reine-option-text', 'option_layout.py')


# --- option_text: full-width ON / OFF become ASCII, the gloss goes, the gap stays ---------------
def fix(ident, text):
    for want, rx, sub in ot.FIXES:
        if want == ident:
            return rx.subn(sub, text, count=1)
    raise KeyError(ident)


assert fix('IDS_OPTION_FACE_ON', 'ＯＮ') == ('ON', 1)
assert fix('IDS_OPTION_FACE_OFF', 'ＯＦＦ') == ('OFF', 1)
assert fix('IDS_OPTION_LOVE_ON', 'ＯＮ Bật') == ('ON', 1)              # the 2023 gloss still goes
assert fix('IDS_OPTION_LOVE_OFF', 'ＯＦＦ Tắt') == ('OFF', 1)
assert fix('IDS_OPTION_FACE_ON', 'ON')[1] == 0                          # idempotent
assert fix('IDS_OPTION_FACE_OFF', 'OFF')[1] == 0
assert fix('IDS_OPTION_VOICE_ITEM', 'ＯＮ　　 ＯＦＦ    Bật    Tắt') == ('ON　　 OFF', 1)
assert fix('IDS_OPTION_VOICE_EACH_ITEM', 'ＯＮ　　　ＯＦＦ') == ('ON　　　OFF', 1)
assert fix('IDS_OPTION_VOICE_EACH_ITEM', 'ON　　　OFF')[1] == 0
# the other fixes are untouched by this
assert fix('IDS_OPTION_RET', 'OK')[1] == 0


class FakeGstr:
    def __init__(self, recs):
        self.recs, self.n = recs, len(recs)

    def record(self, r):
        return self.recs[r]


ids = sorted({i for i, _rx, _s in ot.FIXES})
recs = [(i, 'x') for i in ids]
recs[ids.index('IDS_OPTION_FACE_ON')] = ('IDS_OPTION_FACE_ON', 'ＯＮ')
recs[ids.index('IDS_OPTION_LOVE_ON')] = ('IDS_OPTION_LOVE_ON', 'ＯＮ')
assert ot.fix_strings(FakeGstr(recs)) == {'ＯＮ': 'ON'}
# a record outside the list that shares the string blocks the change (one pool cell for both)
try:
    ot.fix_strings(FakeGstr(recs + [('IDS_SOMETHING_ELSE', 'ＯＮ')]))
    raise AssertionError('shared string not refused')
except SystemExit:
    pass

# --- option_layout: the four `mov w3, #x` -------------------------------------------------------
assert ol.mov_w3(350) == 0x52802BC3 and ol.mov_w3(680) == 0x52805503     # the stock words
assert ol.mov_w3(330) == 0x52802943 and ol.mov_w3(662) == 0x528052C3
assert [ol.SITES[k][1] for k in range(4)] == ['left', 'right', 'left', 'right']
recs = ol.records()
assert [o for o, _d in recs] == [0x7CB60, 0x7CBAC, 0x7CC44, 0x7CC90]      # .text + 0x100
assert [struct.unpack('<I', d)[0] >> 5 & 0xFFFF for _o, d in recs] == [330, 662, 330, 662]
assert [struct.unpack('<I', d)[0] >> 5 & 0xFFFF for _o, d in ol.records(300, 640)] == [300, 640, 300, 640]


def nso(words):
    """A minimal uncompressed NSO: .text at file 0x100, address 0, holding `words` {addr: w}."""
    size = 0x80000
    text = bytearray(size)
    for addr, w in words.items():
        struct.pack_into('<I', text, addr, w)
    hdr = bytearray(0x100)
    hdr[:4] = b'NSO0'
    struct.pack_into('<3I', hdr, 0x10, 0x100, 0, size)
    hdr[0x40:0x54] = bytes.fromhex(ol.BUILD_ID)
    return bytes(hdr + text)


stock = {}
for addr, side, *ctx in ol.SITES:
    for at, w in ctx:
        stock[at] = w
    stock[addr] = ol.mov_w3(350 if side == 'left' else 680)
assert ol.check_main(nso(stock)) == {0x7CA60: 350, 0x7CAAC: 680, 0x7CB44: 350, 0x7CB90: 680}
bad = dict(stock)
bad[0x7CA48] = 0x52800860                                                 # another string id
try:
    ol.check_main(nso(bad))
    raise AssertionError('wrong context not refused')
except ValueError:
    pass

# --- IPS merge: keep the others, replace my own, refuse an overlap ------------------------------
other = ol.ips_bytes([(0x3AE2C, b'\x28\x26\x80\xd2'), (0x5FAF8, b'\x00' * 12)])
assert ol.ips_state(other, recs) == 'needs the records'
merged = ol.merge(other, recs)
assert ol.ips_state(merged, recs) == 'has the records'
assert len(ol.parse_ips(merged)) == 6
assert ol.merge(merged, recs) == merged                                   # idempotent
moved = ol.merge(merged, ol.records(320, 650))
assert len(ol.parse_ips(moved)) == 6 and ol.ips_state(moved, recs) == 'has other values at my sites'
try:
    ol.merge(ol.ips_bytes([(0x7CB5E, b'\x00' * 4)]), recs)
    raise AssertionError('overlap not refused')
except ValueError:
    pass

print('ok')
