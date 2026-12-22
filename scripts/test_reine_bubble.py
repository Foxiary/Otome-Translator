"""Checks for scripts/reine-bubble-scale/bubble_scale.py. Run: python -I scripts/test_reine_bubble.py"""
import importlib.util
import os
import struct

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    'bubble_scale', os.path.join(here, 'reine-bubble-scale', 'bubble_scale.py'))
bs = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bs)

# the egg: rows 274-416 are wide, the curls from 418 leave ~55 px each side, nothing past 508
assert bs.free_at(400) == 112 and bs.free_at(430) == 56 and bs.free_at(273) == 0
assert bs.free_at(509) == 0 and bs.free_at(275) == min(bs.FREE[0], bs.FREE[1])
assert bs.has_descent('Nghi') and bs.has_descent('Hạ') and not bs.has_descent('Điều tra')

# one line on the centre row: the widest that fits at 1.0 is ~400 units (the "Cảm kích" photo:
# 398 units were 165 px at 0.8 and sat inside the egg)
assert bs.fits([(344, False)], 1.0) and bs.fits([(398, False)], 0.9)
assert not bs.fits([(500, False)], 1.0) and bs.best_scale([(500, False)]) == 0.7
assert bs.best_scale([(5000, False)]) is None
# two lines: the second one goes down between the curls, so it must be narrow
assert bs.fits([(199, False), (121, False)], 1.0)          # Điều / tra, seen in game
assert not bs.fits([(199, False), (300, False)], 1.0)
# never above the badge, never below the egg: too many lines do not fit at any size
assert bs.best_scale([(50, False)] * 12) is None

# layout(): fake font, every letter 40 units, a space 24
measure = lambda t: sum(24 if ch == ' ' else 40 for ch in t)
assert bs.layout('Gat dau', measure) == (1.0, 'Gat dau')            # fits on one line at 1.0
s1, t1 = bs.layout('Khong can suc manh', measure)
assert t1.count('\n') >= 1 and s1 >= 0.7, (s1, t1)                  # split, and bigger than 0.4
assert len(t1) == len('Khong can suc manh') and t1.replace('\n', ' ') == 'Khong can suc manh'
assert bs.layout(t1, measure) == (s1, t1)                           # idempotent on its own output
assert bs.layout('Tat ca ', measure)[1] == 'Tat ca '                 # no break at a trailing space
# a split that only wins 0.1 is not taken
for text in ('Cam kich', 'Dieu tra', 'Khong co'):
    s_one = bs.best_scale([(measure(text), False)])
    s, t = bs.layout(text, measure)
    assert ('\n' not in t) or s - (s_one or 0) > 0.1 + 1e-9, (text, s, t, s_one)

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
