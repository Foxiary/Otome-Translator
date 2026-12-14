#!/usr/bin/env python3
"""textstep.py rewrites exactly its own words of an NSO's .text and keeps the file loadable."""
import hashlib
import struct
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parents[1] / 'engines' / 'otomate' / 'tools'
sys.path.insert(0, str(TOOLS))
import textstep as ts                                       # noqa: E402
from exefs import nso_segments                              # noqa: E402

TEXT_SIZE = 0x110000


def fake_nso(text_words=None, build_id=ts.BUILD_ID):
    """An uncompressed NSO whose .text holds the stock word at every patch site."""
    text = bytearray(TEXT_SIZE)
    for addr, old, _new, _why in ts.PATCHES:
        struct.pack_into('<I', text, addr, old)
    for addr, word in (text_words or {}).items():
        struct.pack_into('<I', text, addr, word)
    rodata, data = b'ro' * 0x100, b'da' * 0x80
    head = bytearray(0x100)
    head[:4] = b'NSO0'
    struct.pack_into('<I', head, 0x0C, 0x38)                 # uncompressed, three hashes
    head[0x40:0x54] = bytes.fromhex(build_id)
    off = 0x100
    for i, (seg, mem) in enumerate(((bytes(text), 0), (rodata, 0x112000), (data, 0x114000))):
        struct.pack_into('<3I', head, 0x10 + 0x10 * i, off, mem, len(seg))
        struct.pack_into('<I', head, 0x60 + 4 * i, len(seg))
        head[0xA0 + 0x20 * i:0xC0 + 0x20 * i] = hashlib.sha256(seg).digest()
        off += len(seg)
    return bytes(head) + bytes(text) + rodata + data


def refuses(nso, needle):
    try:
        ts.apply(nso)
    except ValueError as err:
        assert needle in str(err), err
        return
    raise AssertionError('expected a ValueError containing %r' % needle)


def main():
    stock = fake_nso()
    produced, start = ts.apply(stock)
    assert start == 'stock', start
    assert ts.verify(stock, produced) is None

    before, after = dict(nso_segments(stock)), dict(nso_segments(produced))
    assert after['rodata'] == before['rodata'] and after['data'] == before['data']
    changed = [o for o in range(0, TEXT_SIZE, 4)
               if before['text'][o:o + 4] != after['text'][o:o + 4]]
    assert changed == sorted(a for a, _o, _n, _w in ts.PATCHES), [hex(c) for c in changed]
    for addr, _old, new, _why in ts.PATCHES:
        assert struct.unpack_from('<I', after['text'], addr)[0] == new, hex(addr)
    for i, name in enumerate(('text', 'rodata', 'data')):
        assert produced[0xA0 + 0x20 * i:0xC0 + 0x20 * i] == hashlib.sha256(after[name]).digest(), name

    # The two branches: the flag-clear block ends in `b 0x10D7E0` (bl getSize), the line
    # pass jumps to the proportional estimate at 0x10DA74.
    assert ts.b(0x10D7A8, 0x10D7E0) == 0x1400000E and ts.b(0x10DA38, 0x10DA74) == 0x1400000F

    # Re-running changes nothing, and is recognised as such.
    again, start = ts.apply(produced)
    assert start == 'patched' and again == produced

    # A different build, an unknown word, or a half-patched file is refused, never edited.
    refuses(fake_nso(build_id='00' * 20), 'build id')
    refuses(fake_nso({0x10DA38: 0xDEADBEEF}), '0x10da38')
    half = fake_nso({0x10DA38: ts.b(0x10DA38, 0x10DA74)})
    refuses(half, 'some sites are patched')
    print('textstep assertions passed')


if __name__ == '__main__':
    main()
