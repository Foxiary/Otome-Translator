#!/usr/bin/env python3
"""
text_spacing.py <main in> <main out>

Code:Realize CHT VI mod: letter spacing, ported from Collar x Malice VI
(github.com/Foxiary/CxM-VI, save/savelist_ips.py + CLAUDE.md "Letter spacing
on UI screens") - same engine, same padded 2021-style VI font. Input = the
keyboard-port build (main.before here); every site checks its old word.

What CxM ships, and the CR addresses (CxM JP .text in brackets):

* Save/load slot text (immediate routine 0x1196f0): multi-byte chars stepped
  a full cell. fcsel -> fmov s0,s12 (step = own advance; CR keeps its -6
  draw-unit spacing in s13). [CxM 0x1739EC] - confirmed in game 2026-12-03.

* Drawer 1 = text objects (options, help line, confirm/simple windows,
  autosave notice, chapter banners...). Stock: without kerning a fixed cell,
  with kerning ASCII stretched by 72/58 (adv / max ASCII adv); then a per-UI
  pixel spacing (obj+76) and per-font pitch (obj+348) are added, and the
  glyph drawer centres a glyph narrower than its step and squeezes a wider
  one into it (so cutting the step squeezed letters - the "condensed"
  option menu at pitch -8.5). Now: every char takes the proportional path,
  divides by getSize (0x11c0e8, leaf) for single- and multi-byte alike,
  minus 12 font units; UI spacing and pitch reads are zeroed; the glyph is
  drawn at its own width from the pen.
    0x120868 tbnz w8,#2 -> b                        [0x17BF44]
    0x1208bc..c8 -> mov x0,x22; bl getSize; fmov s1,#-12; fadd s9,s9,s1  [0x17BF98]
    0x120b1c tbnz w10,#2 -> b      (line-width pass) [0x17C20C]
    0x120ba0..ac -> bl getSize; fmov s1,#-12; fadd s11,s11,s1; nop      [0x17C2A8]
    0x120bdc, 0x120c48 ldr s1,[x19,#76] -> fmov s1,wzr   [0x17C2D0, 0x17C32C]
    0x120f08 ldr s1,[x19,#348] -> fmov s1,wzr            [0x17C720]
    0x120d98/0x120e14/0x120e70 same pitch read in a CHT-only variant of that
      pass (not in CxM JP) -> zeroed too
    0x120138 b.pl (centre/squeeze) -> b 0x120158         [0x17B750]
    0x120154 scvtf s2,w8 -> nop                          [0x17B774]

* Drawer 2 = layout text (choices, message styles, dictionary): step =
  scale * (advance + style spacing). 0xd0c60 add w8,w9,w8 -> sub w8,w8,#12
  [0x1286E8]; vertical text keeps its own value.
"""
import hashlib, struct, sys

GETSIZE = 0x11c0e8


def bl(at, to):
    return 0x94000000 | (((to - at) >> 2) & 0x3ffffff)


FMOV_M12 = 0x1e351001                     # fmov s1, #-12.0
PATCHES = [  # (address, old word, new word)
    (0x119af0, 0x1e200d80, 0x1e204180),   # fcsel s0,s12,s0,eq -> fmov s0,s12
    # drawer 1, glyph pass
    (0x120868, 0x37100208, 0x14000010),   # tbnz w8,#2,+64 -> b +64
    (0x1208bc, 0x39400668, 0xaa1603e0),   # ldrb w8,[x19,#1] -> mov x0,x22
    (0x1208c0, 0xaa1603e0, bl(0x1208c0, GETSIZE)),
    (0x1208c4, 0x34000068, FMOV_M12),     # cbz w8 -> fmov s1,#-12
    (0x1208c8, 0x97ffee08, 0x1e212929),         # bl getSize -> fadd s9,s9,s1
    # drawer 1, line-width pass
    (0x120b1c, 0x3710018a, 0x1400000c),   # tbnz w10,#2,+48 -> b +48
    (0x120ba0, 0x34000078, bl(0x120ba0, GETSIZE)),  # cbz w24 -> bl getSize
    (0x120ba4, 0x97ffed51, FMOV_M12),           # bl getSize -> fmov s1,#-12
    (0x120ba8, 0x14000002, 0x1e21296b),   # b +8 -> fadd s11,s11,s1
    (0x120bac, 0x97ffeec6, 0xd503201f),         # bl maxadv -> nop
    (0x120bdc, 0xbd404e61, 0x1e2703e1),   # ldr s1,[x19,#76] -> fmov s1,wzr
    (0x120c48, 0xbd404e61, 0x1e2703e1),   # ldr s1,[x19,#76] -> fmov s1,wzr
    # drawer 1, pitch (obj+348)
    (0x120d98, 0xbd415e66, 0x1e2703e6),         # ldr s6,[x19,#348] -> fmov s6,wzr
    (0x120e14, 0xbd415e67, 0x1e2703e7),         # ldr s7,[x19,#348] -> fmov s7,wzr
    (0x120e70, 0xbd415e66, 0x1e2703e6),         # ldr s6,[x19,#348] -> fmov s6,wzr
    (0x120f08, 0xbd415e61, 0x1e2703e1),         # ldr s1,[x19,#348] -> fmov s1,wzr
    # drawer 1, glyph drawer: own width, no centring/squeeze
    (0x120138, 0x540000c5, 0x14000008),         # b.pl +24 -> b 0x120158
    (0x120154, 0x1e220102, 0xd503201f),         # scvtf s2,w8 -> nop
    # drawer 2
    (0xd0c60, 0x0b080128, 0x51003108),          # add w8,w9,w8 -> sub w8,w8,#12
]


def main():
    src, dst = sys.argv[1:3]
    d = bytearray(open(src, 'rb').read())
    flags = struct.unpack_from('<I', d, 0xc)[0]
    fo, _, sz = struct.unpack_from('<3I', d, 0x10)
    assert flags & 1 == 0, 'text segment is compressed'
    for site, old, new in PATCHES:
        cur = struct.unpack_from('<I', d, fo + site)[0]
        assert cur == old, f'{site:#x}: {cur:#010x}, expected {old:#010x}'
        struct.pack_into('<I', d, fo + site, new)
    if flags & 8:                                    # text hash
        d[0xa0:0xc0] = hashlib.sha256(d[fo:fo + sz]).digest()
    open(dst, 'wb').write(d)
    print(f'{len(PATCHES)} words patched')


if __name__ == '__main__':
    main()
