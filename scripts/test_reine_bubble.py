"""Checks for scripts/reine-bubble-scale/bubble_scale.py. Run: python -I scripts/test_reine_bubble.py"""
import importlib.util
import os
import struct

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    'bubble_scale', os.path.join(here, 'reine-bubble-scale', 'bubble_scale.py'))
bs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bs)

# the size ladder
want = {1: 1.0, 2: 1.0, 6: 1.0, 7: 0.9, 8: 0.8, 9: 0.7, 10: 0.6, 11: 0.5, 12: 0.5, 18: 0.5, 40: 0.5}
for n, s in want.items():
    assert bs.tier(n) == s, (n, bs.tier(n), s)
assert bs.tier(0) == 1.0
# never bigger than the engine's own size, never below the floor, never grows with length
last = 1.0
for n in range(1, 60):
    t = bs.tier(n)
    assert bs.FLOOR <= t <= 1.0 and t <= last
    last = t
assert bs.tier(10, rows=8.0) == 0.8 and bs.tier(30, floor=0.3) == 0.3

# a tag is eleven bytes, so the digits can be swapped in place and the tag can come back into
# the room `set_scale.py --strip` left
assert len('#Scale[0.9]') == len('#Scale[1.0]') == 11
assert bs.TAG.match(b'#Scale[0.7]Gat dau').group(1) == b'0.7'
assert bs.TAG.match(b'Gat dau') is None

# block_at reads the STCM2L block header (flag, nwords, one, length) and its payload
payload = b'#Scale[0.8]Be troubled\x00\x00'
blk = struct.pack('<4I', 0, len(payload) // 4, 1, len(payload)) + payload
data = b'\x00' * 32 + blk
at, length, full, text = bs.block_at(data, 32)
assert (at, length, full, text) == (48, len(payload), payload, b'#Scale[0.8]Be troubled')
assert bs.block_at(data, 0) is None and bs.block_at(data, len(data)) is None

# real() puts the mod's pseudo code points back to the letters
assert bs.real('GΚt ⑰Ζu') == 'Gật đầu'
print('ok')
