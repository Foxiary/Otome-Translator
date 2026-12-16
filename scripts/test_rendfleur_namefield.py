#!/usr/bin/env python3
"""rendfleur-name-entry/name_field.py patches exactly its 8 words and refuses anything it does not recognise."""
import importlib.util
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location('name_field', HERE / 'rendfleur-name-entry' / 'name_field.py')
nf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nf)

TEXT_SIZE = 0x40000


def fake_nso(overrides=None, build_id=nf.BUILD_ID):
    """An uncompressed NSO whose .text holds the stock word at every patch site."""
    text = bytearray(TEXT_SIZE)
    for addr, old, _new, _why in nf.patches():
        struct.pack_into('<I', text, addr, old)
    for addr, word in (overrides or {}).items():
        struct.pack_into('<I', text, addr, word)
    head = bytearray(0x100)
    head[:4] = b'NSO0'
    head[0x40:0x54] = bytes.fromhex(build_id)
    struct.pack_into('<3I', head, 0x10, 0x100, 0, len(text))
    return bytes(head) + bytes(text)


def test_encodings():
    # the two words the exe holds are `mov x10,#imm` bitmask immediates: 0x200000002 and 0x100000001
    assert nf.MODE2 == 0xB21F03EA and nf.MODE1 == 0xB20003EA
    assert nf.movk_hi32(8, 0x30) == 0xF2C00608         # the stock `movk x8,#0x30,lsl#32`
    assert nf.movk_hi32(8, 41) == 0xF2C00528


def test_ips_is_the_patch():
    nso = fake_nso()
    text = nf.nso_text(nso)
    assert nf.state(text) == 'stock'
    new = nf.apply_ips(text, nf.ips(nso))
    assert nf.state(new) == 'patched'
    changed = {o for o in range(0, len(text), 4) if text[o:o + 4] != new[o:o + 4]}
    assert changed == {a for a, *_ in nf.patches()} and len(changed) == 11
    assert struct.unpack_from('<I', new, nf.PITCH_SITE)[0] == nf.movk_hi32(8, nf.DEFAULT_PITCH)


def test_shift_zero_is_the_pitch_only():
    nso = fake_nso()
    text = nf.nso_text(nso)
    new = nf.apply_ips(text, nf.ips(nso, shift=0))
    changed = {o for o in range(0, len(text), 4) if text[o:o + 4] != new[o:o + 4]}
    assert len(changed) == 8 and nf.BASE_SITE not in changed


def _marker_x(base, n, zero_const, sub):
    """The marker x the exe computes at 0x3B360..0x3B3BC (counter = 2 per letter)."""
    c = 2 * n
    w10 = (base + zero_const) & 0xFFFFFFFF
    w9 = ((c >> 1) * 0x29 + ((base - sub) & 0xFFFF)) & 0xFFFFFFFF
    pick = w9 if c < 0xE else (0xFFD7 + (w9 & 0xFFFF)) & 0xFFFFFFFF
    x = (w10 if c < 1 else pick) & 0xFFFF
    return x - 0x10000 if x >= 0x8000 else x


def test_shift_keeps_the_marker_where_it_was():
    for shift in (1, 7, 12):
        by_addr = {a: new for a, _o, new, _w in nf.patches(shift=shift)}
        zero = (by_addr[nf.MARK_ZERO_SITE] >> 5) & 0xFFFF           # movz w10,#imm16
        sub = (by_addr[nf.MARK_SUB_SITE] >> 10) & 0xFFF             # sub w9,w9,#imm12
        base = (by_addr[nf.BASE_SITE] >> 5) & 0xFFFF
        assert base == nf.STOCK_BASE_X + shift
        for n in range(0, 9):
            assert _marker_x(base, n, zero, sub) == _marker_x(nf.STOCK_BASE_X, n, 0xFFFE, 2)


def _rec(off, data):
    return off.to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data


def test_merge_keeps_both_sets_and_is_idempotent():
    mine = nf.ips(fake_nso())
    theirs = b'PATCH' + _rec(0x1000F0, b'\x01\x02\x03\x04') + _rec(0x107240, b'\xAA' * 60) + b'EOF'
    merged = nf.merge_ips(theirs, mine)
    got = dict(nf.parse_ips(merged))
    assert got[0x1000F0] == b'\x01\x02\x03\x04' and got[0x107240] == b'\xAA' * 60
    assert {o: d for o, d in nf.parse_ips(mine)}.items() <= got.items()
    assert len(got) == len(nf.parse_ips(mine)) + 2
    assert [o for o, _d in nf.parse_ips(merged)] == sorted(got)        # sorted, no duplicates
    assert nf.merge_ips(merged, mine) == merged                         # run again: same file


def test_merge_replaces_my_old_words_after_a_new_shift():
    nso = fake_nso()
    old = nf.merge_ips(b'PATCH' + _rec(0x1000F0, b'\x00' * 4) + b'EOF', nf.ips(nso, shift=7))
    new = nf.merge_ips(old, nf.ips(nso, shift=4))
    assert dict(nf.parse_ips(new))[nf.BASE_SITE + nf.NSO_HEADER] == struct.pack('<I', nf.movz(8, 0x12A + 4, True))
    assert len(nf.parse_ips(new)) == len(nf.parse_ips(old))


def test_merge_refuses_a_foreign_overlap():
    mine = nf.ips(fake_nso())
    theirs = b'PATCH' + _rec(nf.PITCH_SITE + nf.NSO_HEADER - 4, b'\x00' * 8) + b'EOF'
    try:
        nf.merge_ips(theirs, mine)
    except ValueError:
        return
    raise AssertionError('overlap not refused')


def test_refuses_the_unknown():
    for bad in (fake_nso({nf.PITCH_SITE: 0}), fake_nso({nf.MODE_SITES[3]: 0xD503201F}),
                fake_nso({nf.MARK_SUB_SITE: 0xD503201F})):
        try:
            nf.ips(bad)
        except ValueError:
            continue
        raise AssertionError('accepted a main it does not know')
    try:
        nf.ips(fake_nso(build_id='00' * 20))
    except ValueError:
        pass
    else:
        raise AssertionError('accepted another build')


def test_half_patched_is_mixed_not_stock():
    mixed = fake_nso({nf.MODE_SITES[0]: nf.MODE1})
    assert nf.state(nf.nso_text(mixed)) == 'mixed'


if __name__ == '__main__':
    for name, fn in sorted(globals().items()):
        if name.startswith('test_'):
            fn()
            print('ok', name)
