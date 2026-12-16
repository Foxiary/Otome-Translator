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
# an NSO keeps a SHA-256 per segment; editing .rodata must refresh it or the game won't start
import hashlib
import struct


def make_nso(text, ro, data, flags=0x38):
    head = bytearray(0x100)
    head[0:4] = b'NSO0'
    struct.pack_into('<I', head, 0x0C, flags)
    off = 0x100
    body = b''
    for i, seg in enumerate((text, ro, data)):
        struct.pack_into('<3I', head, 0x10 + 0x10 * i, off + len(body), 0, len(seg))
        struct.pack_into('<I', head, 0x60 + 4 * i, len(seg))
        head[0xA0 + 32 * i:0xC0 + 32 * i] = hashlib.sha256(seg).digest()
        body += seg
    return bytes(head) + body


nso = make_nso(b'T' * 64, b'RO\x00' + jp + b'\x00' + b'\x00' * 9, b'D' * 32)
assert st.fix_nso_hashes(nso) == (nso, [])               # a good NSO is left alone
edited, state = st.swap_exe_string(nso)
assert state == 'patched'
fixed, stale = st.fix_nso_hashes(edited)
assert stale == ['rodata'] and len(fixed) == len(edited)  # only the changed segment is stale
assert st.fix_nso_hashes(fixed) == (fixed, [])
assert fixed[:0xC0] == edited[:0xC0] and fixed[0xE0:] == edited[0xE0:]   # nothing else touched
assert st.fix_nso_hashes(b'RO\x00raw dump') == (b'RO\x00raw dump', [])   # not an NSO: untouched
try:
    st.fix_nso_hashes(make_nso(b'T' * 8, b'R' * 8, b'D' * 8, flags=0x39))
except ValueError:
    pass
else:
    raise AssertionError('accepted a compressed NSO')
# --- existing saves: title and tag, same size ---------------------------------------------
jp_title = next(iter(st.TITLES))                       # the prologue title
fld = b'\x00' * 8 + jp_title.encode('utf-8') + b'\x00' * 40
new, n = st.save_titles(fld)
assert n == 1 and len(new) == len(fld)
assert new.startswith(b'\x00' * 8 + st.TITLES[jp_title].encode('ascii') + b'\x00')
assert st.save_titles(new) == (new, 0)                  # idempotent
# a Japanese text that is not a title is left alone, and so is a title glued to other text
other = b'\x00' + 'あいうえおかきくけこ'.encode('utf-8') + b'\x00'
assert st.save_titles(other) == (other, 0)
glued = b'\x00x' + jp_title.encode('utf-8') + b'\x00'
assert st.save_titles(glued) == (glued, 0)
# every title fits the Japanese text plus its terminator (Louis III uses all of it)
for jp, en in st.TITLES.items():
    assert len(en) < len(jp.encode('utf-8')) + 1, (jp, en)

slot = b'\x00' * 7 + b'#Scale[1.0]Violette\n"...Akane, Ruri?"' + b'\x00' * 30
new, n = st.save_tags(slot)
assert n == 1 and len(new) == len(slot)
assert new.startswith(b'\x00' * 7 + b'Violette\n"...Akane, Ruri?"\x00')
assert st.save_tags(new) == (new, 0)
# a tag in the middle of a text is not touched (only the start is cut)
mid = b'\x00abc#Scale[1.0]x\x00'
assert st.save_tags(mid) == (mid, 0)

import tempfile
with tempfile.TemporaryDirectory() as tmp:
    for sub in ('0', '1'):
        os.makedirs(os.path.join(tmp, sub))
        with open(os.path.join(tmp, sub, 'SaveInfos.bin'), 'wb') as fh:
            fh.write(b'\x00' * 16 + jp_title.encode('utf-8') + b'\x00' * 20 + slot)
        with open(os.path.join(tmp, sub, 'GameData0001.sav'), 'wb') as fh:
            fh.write(b'\x00' * 8 + jp_title.encode('utf-8') + b'\x00' * 8 + b'#Scale[1.0]Violette\x00')
        with open(os.path.join(tmp, sub, 'SystemData0000.sav'), 'wb') as fh:
            fh.write(b'\x00' + jp_title.encode('utf-8') + b'\x00')     # not a file this touches
    plan = st.plan_saves(tmp)
    assert len(plan) == 4, plan
    assert sorted((os.path.basename(p), t, g) for p, _o, _n, t, g in plan) == [
        ('GameData0001.sav', 1, 0), ('GameData0001.sav', 1, 0),
        ('SaveInfos.bin', 1, 1), ('SaveInfos.bin', 1, 1)]
    for p, _o, new_bytes, _t, _g in plan:
        with open(p, 'wb') as fh:
            fh.write(new_bytes)
    assert st.plan_saves(tmp) == []
    # the GameData message log keeps its tag (the log screen parses it), only the title changed
    gd = open(os.path.join(tmp, '0', 'GameData0001.sav'), 'rb').read()
    assert b'#Scale[1.0]Violette' in gd and jp_title.encode('utf-8') not in gd

print('reine save_text assertions passed')
