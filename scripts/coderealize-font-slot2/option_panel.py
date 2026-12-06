#!/usr/bin/env python3
"""
option_panel.py <main in> <main out> [width]

Code:Realize CHT VI mod: widen the black panel of the option page that holds
"Chế độ tua nhanh" (Đã đọc / Bắt buộc), "Tốc độ chữ" and "Avatar nhân vật
chính". With the slot-2 font "Bắt buộc" ran into its right edge.

Option panels are text objects whose size is a constant in the creation
parameter block, x9 = (h << 32) | w as floats. The UI works in a 960x540
space drawn at 2x (1920x1080). This page's panel (draw callback 0x5cf60,
GOT +0x360) is created with w 658, h 204:
    0x5d6e8  mov  x9, #0x8000
    0x5d6ec  movk x9, #0x4424, lsl #16     ; w = 658.0
    0x5d700  movk x9, #0x434c, lsl #48     ; h = 204.0
The frame (0x7c580) spans x - 57 .. x + w + 34; values sit at x + 350 /
x + 600, x = 96. Only the movk at 0x5d6ec changes, so the width moves in
steps of 4 (658, 662, ... 682 ...). Default 682 (+24 UI = +48 screen px).
Text does not move, only the frame's right side (gear corner).

2026-12-03 first try widened the 620x340 panel at 0x579a8 instead (another
page); it had no effect on this page.

The text segment is hashed in the NSO header; the hash is recomputed.
"""
import hashlib
import struct
import sys

AT = 0x5d6ec
OLD_W = 658.0


def movk_x9_16(f):
    bits = struct.unpack('<I', struct.pack('<f', f))[0]
    assert bits & 0xffff == 0x8000, f'{f}: width must be 658 + 4k (low half 0x8000)'
    return 0xf2a00009 | ((bits >> 16) << 5)              # movk x9, #hi, lsl #16


def main():
    src, dst = sys.argv[1:3]
    width = float(sys.argv[3]) if len(sys.argv) > 3 else 682.0
    d = bytearray(open(src, 'rb').read())
    flags = struct.unpack_from('<I', d, 0xc)[0]
    tfo, tmo, tsz = struct.unpack_from('<3I', d, 0x10)
    assert flags & 7 == 0, 'segments are compressed'
    cur = struct.unpack_from('<I', d, tfo + AT)[0]
    assert cur == movk_x9_16(OLD_W), f'{AT:#x}: {cur:#010x} (already patched?)'
    struct.pack_into('<I', d, tfo + AT, movk_x9_16(width))
    if flags & 8:
        d[0xa0:0xc0] = hashlib.sha256(d[tfo:tfo + tsz]).digest()
    open(dst, 'wb').write(d)
    print(f'option panel (Chế độ tua nhanh page) width {OLD_W:g} -> {width:g}')


if __name__ == '__main__':
    main()
