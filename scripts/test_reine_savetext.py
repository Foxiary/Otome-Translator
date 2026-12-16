"""Checks for scripts/reine-save-text/save_text.py. Run: python -I scripts/test_reine_savetext.py"""
import importlib.util
import os

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    'save_text', os.path.join(here, 'reine-save-text', 'save_text.py'))
st = importlib.util.module_from_spec(spec)
spec.loader.exec_module(st)

# every English title is plain ASCII, non-empty, and the keys are distinct Japanese
assert len(st.TITLES) == 69, len(st.TITLES)
for jp, en in st.TITLES.items():
    assert en.isascii() and en.strip() == en and 8 <= len(en) <= 70, en
    assert not jp.isascii(), jp

# padding keeps the block size and always leaves a NUL
assert st.pad_to('Part 1', 28) == b'Part 1' + b'\x00' * 22
assert st.pad_to('x' * 27, 28)[-1] == 0
for bad in ('x' * 28, 'x' * 40):
    try:
        st.pad_to(bad, 28)
    except ValueError:
        pass
    else:
        raise AssertionError('accepted an overlong title')

# the exe string: same size, whole-string only, idempotent
jp = st.NEW_SAVE_JP.encode('utf-8')
assert len(jp) == 27
blob = b'UiIcons\x00' + jp + b'\x00' + b'\x00' * 4 + b'%4d/%02d\x00tail'
out, state = st.swap_exe_string(blob)
assert state == 'patched' and len(out) == len(blob)
assert out.startswith(b'UiIcons\x00New Save Data\x00') and out.endswith(b'%4d/%02d\x00tail')
assert st.swap_exe_string(out) == (out, 'already')
for bad in (b'nothing here', blob + jp + b'\x00', b'x' + jp + b'\x00'):
    try:
        st.swap_exe_string(bad)
    except ValueError:
        pass
    else:
        raise AssertionError('accepted %r' % bad[:12])
print('reine save_text assertions passed')
