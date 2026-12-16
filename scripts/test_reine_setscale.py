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
print('reine set_scale assertions passed')
