"""Checks for scripts/reine-font/set_scale.py. Run: python -I scripts/test_reine_setscale.py"""
import importlib.util
import os

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    'set_scale', os.path.join(here, 'reine-font', 'set_scale.py'))
ss = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ss)

blob = b'\x00#Scale[0.7]Hello\x00#Scale[1.5]Big\x00#Scale[0.7]World#n#Scale[0.7]x\x00'
out, n = ss.retag(blob, '1.0')
assert n == 3 and len(out) == len(blob)
assert out.count(b'#Scale[1.0]') == 3 and out.count(b'#Scale[0.7]') == 0
assert b'#Scale[1.5]Big' in out                      # other values are left alone
# only the digits of the three tags changed
assert sum(a != b for a, b in zip(blob, out)) == 3 * 2
# the old value is a no-op, and a different-length value is refused
assert ss.retag(blob, '0.7')[0] == blob
for bad in ('1', '10.0', '1.00', 'x.y', ''):
    try:
        ss.retag(blob, bad)
    except ValueError:
        pass
    else:
        raise AssertionError('accepted %r' % bad)
# --- strip: the leading tag goes, the block keeps its length ---------------------------------
blob = (b'\x00#Scale[1.0]Violette\x00\x00\x00' b'\x00#Scale[1.0]#Scale[1.5]Big\x00'
        b'\x00a#Scale[1.0]mid\x00' b'\x00#Scale[0.8]other\x00' b'\x00#Scale[1.0]\x00')
out, n = ss.strip(blob, '1.0')
assert len(out) == len(blob) and n == 3 + 0         # Violette, the pair's first tag, the empty one
assert out.startswith(b'\x00Violette\x00')
assert b'\x00#Scale[1.5]Big\x00' in out             # a tag that follows another one stays and wins
assert b'a#Scale[1.0]mid' in out                     # mid-text is left alone
assert b'#Scale[0.8]other' in out                    # other values are left alone
assert out.count(b'#Scale[1.0]') == 1                # only the one in the middle of a text remains
assert ss.strip(out, '1.0') == (out, 0)             # idempotent
# two tags in a row both go
assert ss.strip(b'\x00#Scale[1.0]#Scale[1.0]x\x00', '1.0')[0] == b'\x00x' + b'\x00' * 23 + b'\x00' * 0
for bad in ('1', '1.00', ''):
    try:
        ss.strip(blob, bad)
    except ValueError:
        pass
    else:
        raise AssertionError('accepted %r' % bad)
print('reine set_scale assertions passed')
