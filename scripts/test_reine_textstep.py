#!/usr/bin/env python3
"""reine-text-step/text_step.py rewrites exactly its own words of an NSO's .text and keeps the file loadable."""
import hashlib
import importlib.util
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOLS = HERE.parent / 'engines' / 'otomate' / 'tools'
sys.path.insert(0, str(TOOLS))
spec = importlib.util.spec_from_file_location('text_step', HERE / 'reine-text-step' / 'text_step.py')
ts = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ts)
from exefs import nso_segments                              # noqa: E402

TEXT_SIZE = 0x110000


RODATA_MEM = 0x24E000                   # so the letter-screen cfg word 0x24E990 is inside


def fake_nso(text_words=None, build_id=ts.BUILD_ID, invite=ts.INVITE_SPACING_STOCK):
    """An uncompressed NSO whose .text holds the stock word at every patch site."""
    text = bytearray(TEXT_SIZE)
    for addr, old, _new, _why in ts.PATCHES:
        struct.pack_into('<I', text, addr, old)
    for addr, word in ts._STOCK.items():                # every site any variant touches, stock
        struct.pack_into('<I', text, addr, word)
    for addr, word in (text_words or {}).items():
        struct.pack_into('<I', text, addr, word)
    rodata = bytearray(b'ro' * 0x800)
    struct.pack_into('<i', rodata, ts.INVITE_SPACING_ADDR - RODATA_MEM, invite)
    rodata, data = bytes(rodata), b'da' * 0x80
    head = bytearray(0x100)
    head[:4] = b'NSO0'
    struct.pack_into('<I', head, 0x0C, 0x38)                 # uncompressed, three hashes
    head[0x40:0x54] = bytes.fromhex(build_id)
    off = 0x100
    for i, (seg, mem) in enumerate(((bytes(text), 0), (rodata, RODATA_MEM), (data, 0x250000))):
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

    # The two branches: the flag-clear block jumps to the stock merge point 0x107174, the
    # line pass to the proportional estimate at 0x1073C8.
    assert ts.b(0x107108, 0x107174) == 0x1400001B and ts.b(0x10738C, 0x1073C8) == 0x1400000F

    # The IPS patch holds exactly the patched words, at address + 0x100, and applying it
    # to the stock .text gives the patched .text.
    ips = ts.ips(stock)
    assert ips[:5] == b'PATCH' and ips[-3:] == b'EOF'
    text, pos = bytearray(before['text']), 5
    while ips[pos:pos + 3] != b'EOF':
        off = int.from_bytes(ips[pos:pos + 3], 'big') - 0x100
        size = int.from_bytes(ips[pos + 3:pos + 5], 'big')
        text[off:off + size] = ips[pos + 5:pos + 5 + size]
        pos += 5 + size
    assert bytes(text) == after['text']

    # Re-running changes nothing, and is recognised as such.
    again, start = ts.apply(produced)
    assert start == 'patched' and again == produced

    # A different build, an unknown word, or a half-patched file is refused, never edited.
    refuses(fake_nso(build_id='00' * 20), 'build id')
    refuses(fake_nso({0x10738C: 0xDEADBEEF}), '0x10738c')
    half = fake_nso({0x10738C: ts.b(0x10738C, 0x1073C8)})
    refuses(half, 'some sites are patched')
    # --tighten N: the same sites, the flag-clear block rewritten to step by advance - N.
    assert ts.fmov_imm(1, 2.0) == 0x1E201001 and ts.fmov_imm(1, 3.0) == 0x1E211001
    assert ts.fmov_imm(1, 1.0) == 0x1E2E1001 and ts.fmov_imm(1, 2.5) == 0x1E209001
    try:
        ts.fmov_imm(1, 2.3)
    except ValueError:
        pass
    else:
        raise AssertionError('2.3 has no 8-bit immediate')
    assert [a for a, _o, _n, _w in ts.patches(2)] == [a for a, _o, _n, _w in ts.PATCHES]
    for n in (1, 2, 3.5):
        tight, start = ts.apply(stock, n)
        assert start == 'stock' and ts.verify(stock, tight, n) is None, n
        text = dict(nso_segments(tight))['text']
        assert ts.detect(text) == ('patched', n)
        assert struct.unpack_from('<I', text, 0x1070FC)[0] == ts.fmov_imm(1, float(n))
        assert struct.unpack_from('<I', text, 0x107100)[0] == 0x1E213842          # fsub s2,s2,s1
        assert struct.unpack_from('<I', text, 0x107110)[0] == ts.b(0x107110, 0x107174)
        # the line pass and the save slot words do not depend on n
        for addr in (0x10738C, 0x0FDE44):
            assert struct.unpack_from('<I', text, addr)[0] == struct.unpack_from('<I', after['text'], addr)[0]
        # tightened -> plain gives exactly the plain patch, and the other way round
        plain, start = ts.apply(tight, 0)
        assert start == 'patched' and plain == produced
        assert ts.apply(produced, n)[0] == tight
        # the IPS for n applied to the stock .text is the tightened .text
        tips = ts.ips(stock, n)
        tt, pos = bytearray(before['text']), 5
        while tips[pos:pos + 3] != b'EOF':
            off = int.from_bytes(tips[pos:pos + 3], 'big') - 0x100
            size = int.from_bytes(tips[pos + 3:pos + 5], 'big')
            tt[off:off + size] = tips[pos + 5:pos + 5 + size]
            pos += 5 + size
        assert bytes(tt) == text
    # a tightened file with one block word altered is refused, not guessed at
    tight2 = bytearray(dict(nso_segments(ts.apply(stock, 2)[0]))['text'])
    struct.pack_into('<I', tight2, 0x107100, 0xDEADBEEF)
    try:
        ts.detect(tight2)
    except ValueError:
        pass
    else:
        raise AssertionError('altered tightened block accepted')
    # --tighten-set: the flag-set path (Option menu) - ASCII steps getSize() like every other
    # letter, and N columns come off every advance. None leaves those two sites stock.
    assert ts.patches(0, None) == ts.PATCHES
    assert [a for a, _o, _n, _w in ts.patches(5, 5)] == sorted(
        [a for a, _o, _n, _w in ts.PATCHES] + [0x107140, 0x107148])
    for n, m in ((0, 0), (5, 5), (2.5, 0), (0, 3), (5, None)):
        prod, start = ts.apply(stock, n, m)
        assert start == 'stock' and ts.verify(stock, prod, n, m) is None, (n, m)
        text = dict(nso_segments(prod))['text']
        assert ts.detect_full(text) == ('patched', n, m, False, False, False), (n, m)
        w0, w1 = (struct.unpack_from('<I', text, 0x107140)[0], struct.unpack_from('<I', text, 0x107148)[0])
        if m is None:
            assert (w0, w1) == (0x39400668, 0x34000068)             # stock ldrb / cbz
        elif m == 0:
            assert (w0, w1) == (ts.NOP, ts.NOP)
        else:
            assert (w0, w1) == (ts.fmov_imm(1, float(m)), 0x1E213929)   # fmov s1,#m ; fsub s9,s9,s1
        # every variant converts to every other one and back, through the same bytes
        other, st2 = ts.apply(prod, 2, 1)
        assert st2 == 'patched' and ts.verify(stock, other, 2, 1) is None
        assert ts.apply(other, n, m)[0] == prod
        tips = ts.ips(stock, n, m)
        tt, pos = bytearray(before['text']), 5
        while tips[pos:pos + 3] != b'EOF':
            off = int.from_bytes(tips[pos:pos + 3], 'big') - 0x100
            size = int.from_bytes(tips[pos + 3:pos + 5], 'big')
            tt[off:off + size] = tips[pos + 5:pos + 5 + size]
            pos += 5 + size
        assert bytes(tt) == text, (n, m)
    # --overlap: the glyph drawer keeps a glyph's own width when its step is shorter
    assert ts.patches(4, 4, False) == ts.patches(4, 4)
    assert [x for x in ts.patches(4, 4, True) if x not in ts.patches(4, 4)] == [
        (0x1068F8, 0x1E380008, 0x1E380048, 'fcvtzs w8,s0 -> fcvtzs w8,s2  (a glyph wider than its step keeps its width)')]
    for n, m, o in ((4, 4, True), (0, None, True), (4, None, True), (0, 0, True), (2.5, 3, False)):
        prod, start = ts.apply(stock, n, m, o)
        assert start == 'stock' and ts.verify(stock, prod, n, m, o) is None, (n, m, o)
        text = dict(nso_segments(prod))['text']
        assert ts.detect_full(text) == ('patched', n, m, o, False, False), (n, m, o)
        assert struct.unpack_from('<I', text, 0x1068F8)[0] == (0x1E380048 if o else 0x1E380008)
        # round trip through other variants and back
        other, st2 = ts.apply(prod, 0, 0, not o)
        assert st2 == 'patched' and ts.verify(stock, other, 0, 0, not o) is None
        assert ts.apply(other, n, m, o)[0] == prod
        tips = ts.ips(stock, n, m, o)
        tt, pos = bytearray(before['text']), 5
        while tips[pos:pos + 3] != b'EOF':
            off = int.from_bytes(tips[pos:pos + 3], 'big') - 0x100
            size = int.from_bytes(tips[pos + 3:pos + 5], 'big')
            tt[off:off + size] = tips[pos + 5:pos + 5 + size]
            pos += 5 + size
        assert bytes(tt) == text, (n, m, o)
    # --zero-spacing: the three per-object letter spacing reads become fmov s1,wzr
    zs = [x for x in ts.patches(4, 4, True, True) if x not in ts.patches(4, 4, True)]
    assert [(x[0], x[1], x[2]) for x in zs] == [(0x107450, 0xBD404E61, 0x1E2703E1),
                                                (0x1074AC, 0xBD404E61, 0x1E2703E1),
                                                (0x107840, 0xBD415E61, 0x1E2703E1)], zs
    for n, m, o, z in ((4, 4, True, True), (0, None, False, True), (2.5, 0, True, True)):
        prod, start = ts.apply(stock, n, m, o, z)
        assert start == 'stock' and ts.verify(stock, prod, n, m, o, z) is None
        text = dict(nso_segments(prod))['text']
        assert ts.detect_full(text) == ('patched', n, m, o, z, False), (n, m, o, z)
        back, st2 = ts.apply(prod, n, m, o, False)
        assert st2 == 'patched' and ts.detect_full(dict(nso_segments(back))['text'])[4] is False
        assert ts.apply(back, n, m, o, z)[0] == prod
    # merge_ips: keep another tool's records, replace ours, refuse an overlap
    rec = lambda off, data: off.to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data
    theirs = rec(0x03AE2C, b'\x28\x26\x80\xd2') + rec(0x03B250, b'\xea\x03\x00\xb2')
    old_ours = ts.ips(stock, 4, 4, True)
    existing = b'PATCH' + theirs + old_ours[5:-3] + b'EOF'
    new_ours = ts.ips(stock, 4, 4, True, True)
    merged, kept = ts.merge_ips(existing, new_ours)
    assert kept == 2 and merged.startswith(b'PATCH' + theirs) and merged.endswith(new_ours[5:])
    assert merged == b'PATCH' + theirs + new_ours[5:]
    assert ts.merge_ips(new_ours, new_ours) == (new_ours, 0)
    clash = b'PATCH' + rec(0x107450 + 0x100 - 2, b'\x00' * 8) + b'EOF'    # straddles one of our sites
    assert ts.merge_ips(clash, new_ours)[1] == 0                         # dropped as ours, not kept
    near = b'PATCH' + rec(0x107454 + 0x100, b'\x00' * 4) + b'EOF'       # next word: theirs, kept
    assert ts.merge_ips(near, new_ours)[1] == 1
    # --invite-spacing: one .rodata word (the letter screen's h spacing), rehashed
    at = ts.INVITE_SPACING_ADDR - RODATA_MEM
    for v in (0, 4):
        prod, _st = ts.apply(stock, 4, 4, True, True, v)
        assert ts.verify(stock, prod, 4, 4, True, True, v) is None
        assert ts.verify(stock, prod, 4, 4, True, True) is not None        # not the stock word
        b_, a_ = dict(nso_segments(stock))['rodata'], dict(nso_segments(prod))['rodata']
        assert a_[:at] == b_[:at] and a_[at + 4:] == b_[at + 4:]
        assert struct.unpack_from('<i', a_, at)[0] == v and ts.invite_spacing(prod) == v
        back, _st = ts.apply(prod, 4, 4, True, True)                     # flag left out: stock again
        assert ts.invite_spacing(back) == 16 and back == ts.apply(stock, 4, 4, True, True)[0]
        rec = ts._ips_records(ts.ips(stock, 4, 4, True, True, v))[-1]
        assert rec[0] == ts.INVITE_SPACING_ADDR + 0x100 and rec[1][5:] == struct.pack('<i', v)
    assert all(o != ts.INVITE_SPACING_ADDR + 0x100 for o, _r, _n in ts._ips_records(ts.ips(stock, 4, 4, True, True)))
    with_inv = ts.ips(stock, 4, 4, True, True, 0)
    assert ts.merge_ips(with_inv, ts.ips(stock, 4, 4, True, True)) == (ts.ips(stock, 4, 4, True, True), 0)
    for bad in (17, -1, 2.5):
        try:
            ts.apply(stock, invite=bad)
        except ValueError:
            pass
        else:
            raise AssertionError('invite %r accepted' % bad)
    try:
        ts.apply(fake_nso(invite=99))
    except ValueError as err:
        assert 'letter-screen spacing' in str(err), err
    else:
        raise AssertionError('a foreign letter-screen word was accepted')
    # --invite-buffer: the letter object grows by 0x400 and the text buffer moves there
    ib = [x for x in ts.patches(4, 4, True, True, True) if x not in ts.patches(4, 4, True, True)]
    assert [(x[0], x[1], x[2]) for x in ib] == [(0x04AD90, 0x52802D01, 0x5280AD01),   # mov w1,#0x568
                                                (0x04B108, 0x91008274, 0x9105A274),   # add x20,x19,#0x168
                                                (0x04B118, 0x321803E1, 0x52808001),   # mov w1,#0x400
                                                (0x04B124, 0x321803E1, 0x52808001)], ib
    for n, m, o, z, v in ((4, 4, True, True, 0), (0, None, False, False, None)):
        prod, start = ts.apply(stock, n, m, o, z, v, True)
        assert start == 'stock' and ts.verify(stock, prod, n, m, o, z, v, True) is None
        assert ts.verify(stock, prod, n, m, o, z, v) is not None              # the 4 words differ
        text = dict(nso_segments(prod))['text']
        assert ts.detect_full(text) == ('patched', n, m, o, z, True), (n, m, o, z)
        back, st2 = ts.apply(prod, n, m, o, z, v)                              # flag left out: stock again
        assert st2 == 'patched' and back == ts.apply(stock, n, m, o, z, v)[0]
        assert all(struct.unpack_from('<I', dict(nso_segments(back))['text'], a)[0] == w
                   for a, w in ts._INVITE_BUF_STOCK.items())
        assert ts.apply(back, n, m, o, z, v, True)[0] == prod
        tips = ts.ips(stock, n, m, o, z, v, True)
        tt = bytearray(before['text'])
        for off, raw, size in ts._ips_records(tips):
            if off - 0x100 < len(tt):
                tt[off - 0x100:off - 0x100 + size] = raw[5:]
        assert bytes(tt) == text, (n, m, o, z)
    assert not any(o - 0x100 in ts._INVITE_BUF_STOCK for o, _r, _n in ts._ips_records(ts.ips(stock, 4, 4, True, True)))
    refuses(fake_nso({0x04B108: 0x91010274}), 'not stock and not a variant')    # a hand-moved buffer
    # the drawer word is a site like any other: altered, the file is refused
    refuses(fake_nso({0x1068F8: 0xDEADBEEF}), 'not stock and not a variant')
    # a stock file with only one flag-set site altered is refused
    refuses(fake_nso({0x107148: 0xDEADBEEF}), 'not stock and not a variant')
    print('reine text_step assertions passed')


if __name__ == '__main__':
    main()
