"""Checks for scripts/reine-bubble-scale/bubble_layout.py.
Run: python -I scripts/test_reine_bubble_layout.py"""
import hashlib
import importlib.util
import os
import struct

here = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location(
    'bubble_layout', os.path.join(here, 'reine-bubble-scale', 'bubble_layout.py'))
bl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bl)


def make_nso(text, ro=b'R' * 16, data=b'D' * 16):
    head = bytearray(0x100)
    head[0:4] = b'NSO0'
    struct.pack_into('<I', head, 0x0C, 0x38)
    body = b''
    for i, seg in enumerate((text, ro, data)):
        struct.pack_into('<3I', head, 0x10 + 0x10 * i, 0x100 + len(body),
                         0 if i == 0 else 0x100000 * i, len(seg))
        struct.pack_into('<I', head, 0x60 + 4 * i, len(seg))
        head[0xA0 + 32 * i:0xC0 + 32 * i] = hashlib.sha256(seg).digest()
        body += seg
    return bytes(head) + body


text = bytearray(0x56000)
text[bl.MODE_AT:bl.MODE_AT + 4] = bl.VERTICAL
for addr, want in bl.CONTEXT:
    text[addr:addr + 4] = want
nso = make_nso(bytes(text))

# patch: one instruction, nothing else in .text moves, and the hash is then refreshed
out, state = bl.set_mode(nso)
assert state == 'patched' and len(out) == len(nso)
diff = [i for i in range(len(nso)) if nso[i] != out[i]]
at = 0x100 + bl.MODE_AT
assert diff and min(diff) >= at and max(diff) < at + 4, diff
assert out[at:at + 4] == bl.HORIZONTAL
fixed, stale = bl.save_text.fix_nso_hashes(out)
assert stale == ['text'] and bl.save_text.fix_nso_hashes(fixed) == (fixed, [])

# idempotent, and --undo restores the original bytes
assert bl.set_mode(fixed) == (fixed, 'already')
back, state = bl.set_mode(fixed, undo=True)
assert state == 'patched' and back[at:at + 4] == bl.VERTICAL
assert bl.save_text.fix_nso_hashes(back)[0] == nso

# a different exe (context bytes changed) or an unknown instruction is refused
for where in [bl.CONTEXT[0][0], bl.MODE_AT]:
    bad = bytearray(text)
    bad[where:where + 4] = b'\x1f\x20\x03\xd5'           # nop
    try:
        bl.set_mode(make_nso(bytes(bad)))
    except ValueError:
        pass
    else:
        raise AssertionError('accepted unknown code at %#x' % where)
print('ok')
