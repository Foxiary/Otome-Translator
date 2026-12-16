#!/usr/bin/env python3
"""
name_field.py - Rendfleur (Switch, 0100B5800C0E4000): the name field steps one underscore per letter.

    python name_field.py <exefs/main> --check
    python name_field.py <exefs/main> --ips <out dir | out.ips>
    python name_field.py <exefs/main> --ips <out dir> --pitch 41

WHAT IT FIXES
    The name-entry screen draws the heroine's name over seven underscores that the
    background picture carries, 82 px apart. The JP game types full-width letters, and
    its text object steps `scale * (advance + 48)` per letter: with a full-width advance
    of 99 and scale 64/115 that is 81.8 px - the underscore pitch. The default name
    comes from the script as ASCII ("Violette"), and ASCII letters have advances of 29
    (i) .. 66 (V), so the same step put them 60, 40, 52, 40, 49 ... px apart, nowhere
    near the underscores. Making the typed letters ASCII as well needs code, and an IPS
    cannot add any (see "Traps" in README.md), so the patch changes the step instead.

    The text object takes its layout from a 56-byte cfg built in the exe
    (engines/otomate/CLAUDE.md, "Letter spacing on UI screens", drawer 2):

        word 3  pitch mode   0 = cell + spacing, 2 = glyph advance + spacing (the name
                             field), 1 = the spacing alone, in layout units, no font scale
                             (the layout loop at 0xC26B8 adds [state+0x64] as it is)
        word 4  h spacing    the signed short at [screen + 0x40BC]  (stock 48)
        word 5  v spacing    the signed short at [screen + 0x40BE]  (stock 0)

    Mode 1 with a spacing of 41 gives every letter - full-width or ASCII, whatever its
    advance - exactly one underscore pitch. The unit is the layout unit, HALF a picture
    pixel: the first try, 82, stepped 164 px (155 on a 2000 px screenshot), and the
    marker's own formula, `base - 2 + 41 * n`, steps 41 for the same reason. Stock mode 2
    is then 0.278 * (99 + 48) = 40.9 units. The first letter starts where it always did,
    and the glyph is still drawn from its left edge, so a narrow letter sits at the
    left of its underscore, a wide one fills it.

    CENTRING (--shift, default 7 = 14 px)
        The glyph is drawn from its left edge, so a narrow letter sits at the left of its
        underscore: measured off the screenshot the ink centres were 8..18.5 px left of the
        underscore centres, 14.6 px on average = 7.7 layout units. The text is drawn at the
        shorts [screen+0x40B8] (x = 298) / [+0x40BA] (y), and the yellow marker is placed from
        the same x (`base - 2 + 41 n`, 0x3B360..0x3B3BC), so the base is moved and the marker's
        `-2` grows by the same amount, which leaves the marker where it was:
        0x03AD2C  mov x8,#0x12a -> mov x8,#(0x12a + shift)
        0x03B38C  mov w10,#0xfffe -> mov w10,#(0x10000 - 2 - shift)     (n = 0)
        0x03B394  sub w9,w9,#2 -> sub w9,w9,#(2 + shift)                (n >= 1)
        Typed full-width letters, which were centred, move right by the same amount.

    8 words for the pitch:
        0x03AD34  movk x8,#0x30,lsl#32 -> movk x8,#<pitch>,lsl#32
                  the screen constructor, the one place the spacing short is written
        0x03B150 0x03B234 0x03B5BC 0x03E1C8 0x03E5C0 0x03E830 0x03EA1C
                  mov x10,#0x200000002 -> mov x10,#0x100000001
                  the seven places that (re)build the name field's cfg; the `movk x10,#0xb`
                  after each one keeps word 2 = 0xB, so word 3 goes from 2 to 1
        NOT touched: the two other mode-2 text objects of this class of screens
                  (0x03B09C, 0x03DFFC - they read other spacing shorts) and the typed-letter
                  and marker code.

SAFETY
    Every word is checked before it is written: the site must hold the stock word or
    this tool's own, anything else is refused. An IPS applies over the stock main and
    ships no game code: put it at <mod>/exefs/<BUILD ID>.ips (Ryujinx:
    mods/contents/0100b5800c0e4000/<mod>/exefs/). Offsets are .text address + 0x100.
    The exe is read at start-up only - restart the game after installing.
"""
import argparse
import os
import struct
import sys

BUILD_ID = '61c457e16f9c0cce8ae244b97946637d00000000'     # NSO header 0x40, 20 bytes
NSO_HEADER = 0x100
STOCK_PITCH = 48
DEFAULT_PITCH = 41                  # layout units = 82 px: NAME_ENTRY_BG underscores 591, 673, 755 ... (64 wide)

MODE2 = 0xB21F03EA                  # mov x10,#0x200000002   (word 2 / word 3 of the cfg)
MODE1 = 0xB20003EA                  # mov x10,#0x100000001
MODE_SITES = [0x3B150, 0x3B234, 0x3B5BC, 0x3E1C8, 0x3E5C0, 0x3E830, 0x3EA1C]
PITCH_SITE = 0x3AD34                # movk x8,#<pitch>,lsl#32


def movk_hi32(reg, imm16):
    """`movk x<reg>, #imm16, lsl #32`."""
    return 0xF2C00000 | (imm16 << 5) | reg


def movz(reg, imm16, wide=False):
    """`mov x/w<reg>, #imm16` (movz)."""
    return (0xD2800000 if wide else 0x52800000) | (imm16 << 5) | reg


STOCK_BASE_X = 0x12A                # name field origin x (layout units): `mov x8,#0x12a` at BASE_SITE
BASE_SITE = 0x3AD2C
MARK_ZERO_SITE = 0x3B38C            # mov w10,#0xfffe  (marker x with no letter: base - 2)
MARK_SUB_SITE = 0x3B394             # sub w9,w9,#2     (marker x for n letters: base - 2 + 41 n)
STOCK_MARK_ZERO = 0x321F3BEA
STOCK_MARK_SUB = 0x51000929
DEFAULT_SHIFT = 7                   # layout units = 14 px, see the docstring


def patches(pitch=DEFAULT_PITCH, shift=DEFAULT_SHIFT):
    """[(address in .text, stock word, new word, what)]."""
    if not 0 < pitch < 0x8000:
        raise ValueError('pitch must fit a signed short')
    if not 0 <= shift <= 40:
        raise ValueError('shift is 0..40 layout units')
    out = [(PITCH_SITE, movk_hi32(8, STOCK_PITCH), movk_hi32(8, pitch),
            'name-field h spacing %d -> %d' % (STOCK_PITCH, pitch))]
    for a in MODE_SITES:
        out.append((a, MODE2, MODE1, 'cfg word 3: mode 2 (advance + spacing) -> 1 (spacing only)'))
    if shift:
        out += [
            (BASE_SITE, movz(8, STOCK_BASE_X, True), movz(8, STOCK_BASE_X + shift, True),
             'name field origin x %d -> %d' % (STOCK_BASE_X, STOCK_BASE_X + shift)),
            (MARK_ZERO_SITE, STOCK_MARK_ZERO, movz(10, 0x10000 - (2 + shift)),
             'marker x, no letters: base-2 -> base-%d (stays put)' % (2 + shift)),
            (MARK_SUB_SITE, STOCK_MARK_SUB, 0x51000000 | ((2 + shift) << 10) | (9 << 5) | 9,
             'marker x, n letters: sub w9,w9,#2 -> #%d (stays put)' % (2 + shift)),
        ]
    return out


def nso_text(nso):
    """.text of an uncompressed NSO (the Reine main is stored uncompressed)."""
    if nso[:4] != b'NSO0':
        raise ValueError('not an NSO')
    flags = struct.unpack_from('<I', nso, 0x0C)[0]
    if flags & 1:
        raise ValueError('.text is LZ4-compressed - give an uncompressed main')
    off, _mem, size = struct.unpack_from('<3I', nso, 0x10)
    return nso[off:off + size]


def check_build(nso):
    if nso[0x40:0x54].hex() != BUILD_ID:
        raise ValueError('build id %s, expected %s - this is not the Reine des Fleurs v0 main'
                         % (nso[0x40:0x54].hex(), BUILD_ID))


def state(text, pitch=DEFAULT_PITCH, shift=DEFAULT_SHIFT):
    """'stock', 'patched', 'mixed' or the list of sites that match neither."""
    kinds, bad = set(), []
    for addr, old, new, _why in patches(pitch, shift):
        cur = struct.unpack_from('<I', text, addr)[0]
        if cur == old:
            kinds.add('stock')
        elif cur == new:
            kinds.add('patched')
        else:
            bad.append((addr, cur, old))
    if bad:
        return bad
    return kinds.pop() if len(kinds) == 1 else 'mixed'


def ips(nso, pitch=DEFAULT_PITCH, shift=DEFAULT_SHIFT):
    """IPS bytes that turn the stock main into the patched one."""
    check_build(nso)
    text = nso_text(nso)
    st = state(text, pitch, shift)
    if isinstance(st, list):
        raise ValueError('; '.join('%#x holds %08x, expected %08x' % s for s in st))
    out = bytearray(b'PATCH')
    for addr, _old, new, _why in sorted(patches(pitch, shift)):
        data = struct.pack('<I', new)
        out += (addr + NSO_HEADER).to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data
    return bytes(out + b'EOF')


def apply_ips(text, ips_bytes):
    """Apply an IPS to a copy of `text` (offsets carry the 0x100 header); for the tests."""
    assert ips_bytes[:5] == b'PATCH' and ips_bytes[-3:] == b'EOF'
    t, p = bytearray(text), 5
    while ips_bytes[p:p + 3] != b'EOF':
        off = int.from_bytes(ips_bytes[p:p + 3], 'big') - NSO_HEADER
        n = int.from_bytes(ips_bytes[p + 3:p + 5], 'big')
        t[off:off + n] = ips_bytes[p + 5:p + 5 + n]
        p += 5 + n
    return bytes(t)


def parse_ips(data):
    """[(offset incl. the 0x100 header, bytes)] of a plain IPS (no RLE records)."""
    if data[:5] != b'PATCH' or data[-3:] != b'EOF':
        raise ValueError('not an IPS file')
    out, p = [], 5
    while data[p:p + 3] != b'EOF':
        off = int.from_bytes(data[p:p + 3], 'big')
        n = int.from_bytes(data[p + 3:p + 5], 'big')
        if n == 0:
            raise ValueError('RLE record at %#x - not supported' % off)
        out.append((off, data[p + 5:p + 5 + n]))
        p += 5 + n
    return out


def merge_ips(base, mine):
    """`base` (another tool's IPS, e.g. text_step.py's) plus `mine`, as one IPS.

    Records of `base` that sit exactly on one of my 4-byte sites are replaced (so merging again
    after changing --pitch / --shift just works); any other overlap is an error."""
    mine_recs = parse_ips(mine)
    mine_at = {o for o, _d in mine_recs}
    keep = [(o, d) for o, d in parse_ips(base) if not (o in mine_at and len(d) == 4)]
    for o, d in keep:
        for mo, md in mine_recs:
            if o < mo + len(md) and mo < o + len(d):
                raise ValueError('record at %#x (%d bytes) overlaps my site %#x' % (o, len(d), mo))
    out = bytearray(b'PATCH')
    for o, d in sorted(keep + mine_recs):
        out += o.to_bytes(3, 'big') + len(d).to_bytes(2, 'big') + d
    return bytes(out + b'EOF')


def main():
    ap = argparse.ArgumentParser(description='name field: one letter per underscore (Reine des Fleurs exefs/main)')
    ap.add_argument('nso', help='exefs/main of 0100B5800C0E4000 v0 (stock, or the vn-translation one)')
    ap.add_argument('--check', action='store_true', help='only say which state the file is in')
    ap.add_argument('--ips', metavar='PATH', help='write the IPS (a directory gets <BUILD ID>.ips)')
    ap.add_argument('--pitch', type=int, default=DEFAULT_PITCH,
                    help='layout units per letter, default %d (= 82 px, the underscore pitch of NAME_ENTRY_BG)' % DEFAULT_PITCH)
    ap.add_argument('--shift', type=int, default=DEFAULT_SHIFT,
                    help='move the name field right by N layout units (= 2N px) so the letters sit in the '
                         'middle of their underscores; the marker stays put. 0 = off. Default %d' % DEFAULT_SHIFT)
    ap.add_argument('--merge-into', metavar='PATH',
                    help='add my records to an existing IPS (a file, or a directory holding <BUILD ID>.ips) '
                         'instead of writing a new one; run it again after that IPS was regenerated')
    a = ap.parse_args()

    nso = open(a.nso, 'rb').read()
    check_build(nso)
    st = state(nso_text(nso), a.pitch, a.shift)
    if isinstance(st, list):
        print('!! ' + '; '.join('%#x holds %08x, expected %08x' % s for s in st))
        return 1
    if a.check or not (a.ips or a.merge_into):
        print(st)
        return 0
    data = ips(nso, a.pitch, a.shift)
    if a.merge_into:
        path = a.merge_into
        if os.path.isdir(path):
            path = os.path.join(path, BUILD_ID.upper() + '.ips')
        merged = merge_ips(open(path, 'rb').read(), data)
        tmp = path + '.tmp'
        with open(tmp, 'wb') as fh:
            fh.write(merged)
        os.replace(tmp, path)
        print('main is %s; merged %d words into %s (%d bytes)' % (st, len(patches(a.pitch, a.shift)), path, len(merged)))
        return 0
    path = a.ips
    if os.path.isdir(path) or path.endswith(('/', '\\')):
        os.makedirs(path, exist_ok=True)
        path = os.path.join(path, BUILD_ID.upper() + '.ips')
    else:
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, 'wb') as fh:
        fh.write(data)
    print('main is %s; IPS %d bytes (%d words, pitch %d, shift %d) -> %s'
          % (st, len(data), len(patches(a.pitch, a.shift)), a.pitch, a.shift, path))
    return 0


if __name__ == '__main__':
    sys.exit(main())
