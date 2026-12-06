#!/usr/bin/env python3
"""
font_slot2.py <main in> <main out> <font offset>

Code:Realize CHT VI mod: give drawer 1 (text objects: options, help line,
confirm/simple windows, autosave notice) its own font in the engine's unused
font slot 2, so it can differ from drawer 2 (choices, message styles), which
stays on slot 1 (advfont1_BG2312_40_7_7.ffu).

The release exe cannot open loose romfs files (the loose-file open 0xae030
returns null) and adding a file to SYSTEM.CPK means rebuilding its TOC/GTOC/
ETOC, so the slot-2 font rides at <font offset> inside WINDOW/FONT/sysfont.ffu
(sysfont first, padding, then the new font; the font builder takes no size,
so slot 0 ignores the tail).

* Text grows 0x202f90 -> 0x203000 (the page tail before .rodata; ro/data
  file offsets move by 0x70) to hold two caves:
  - cave 1, called from 0x8ca28 in place of the slot-1 load: does the slot-1
    load, then loads slot 2 = /window/font/sysfont.ffu, 2048x1024, 2 pages,
    copy callback (same arguments as slot 1).
  - cave 2, called from 0x128864 (copy callback, `mov x1,x20`): x1 = copied
    file; for slot 2 add <font offset>.
* 19 callers of the text-object font setters 0x123d30/0x123dd0 pass
  `mov w1,#1` -> `mov w1,#2`. If slot 2 is not loaded the setters fall back
  to slot 0 (sysfont), so a failed load shows the small font, not a crash.
"""
import hashlib, struct, sys

TEXT_END, NEW_END = 0x202f90, 0x203000
LOADER = 0x128890
SYSFONT_PATH = 0x240a04          # "/window/font/sysfont.ffu" in .rodata


def bl(at, to):
    return 0x94000000 | (((to - at) >> 2) & 0x3ffffff)


def adrp(at, to, rd):
    d = ((to & ~0xfff) - (at & ~0xfff)) >> 12
    return 0x90000000 | ((d & 3) << 29) | (((d >> 2) & 0x7ffff) << 5) | rd


def cave1(at):
    w = [0xa9bf7bfd,                       # stp x29,x30,[sp,#-16]!
         0x910003fd,                       # mov x29,sp
         None,                             # bl loader (slot 1, args as given)
         0x52800040,                       # mov w0,#2
         0x52810001,                       # mov w1,#2048
         0x52808002,                       # mov w2,#1024
         0x52800043,                       # mov w3,#2
         0x2a1f03e4,                       # mov w4,wzr
         None,                             # adrp x5,path
         0x91000000 | ((SYSFONT_PATH & 0xfff) << 10) | (5 << 5) | 5,   # add x5,x5,#lo
         0x52800026,                       # mov w6,#1
         None,                             # bl loader (slot 2)
         0xa8c17bfd,                       # ldp x29,x30,[sp],#16
         0xd65f03c0]                       # ret
    w[2] = bl(at + 8, LOADER)
    w[8] = adrp(at + 32, SYSFONT_PATH, 5)
    w[11] = bl(at + 44, LOADER)
    return w


def cave2(off):
    assert off % 16 == 0 and off < 1 << 32
    return [0xaa1403e1,                    # mov x1,x20
            0x71000abf,                    # cmp w21,#2
            0x54000081,                    # b.ne +16 -> ret
            0xd2800009 | ((off & 0xffff) << 5),         # movz x9,#lo
            0xf2a00009 | ((off >> 16) << 5),            # movk x9,#hi,lsl#16
            0x8b090021,                    # add x1,x1,x9
            0xd65f03c0]                    # ret


SETTER_CALLS = [0x41da8, 0x41ef8, 0x43f44, 0x54c14, 0x6576c, 0x56740, 0x56a64,
                0x57f84, 0x59644, 0x59e98, 0x5b228, 0x5c6fc, 0x5d084, 0x5de34,
                0x5ed08, 0x5fcd0, 0x60a90, 0x61950, 0x65e80]


def main():
    src, dst, off = sys.argv[1], sys.argv[2], int(sys.argv[3], 0)
    d = bytearray(open(src, 'rb').read())
    flags = struct.unpack_from('<I', d, 0xc)[0]
    (tfo, tmo, tsz), (rfo, rmo, rsz), (dfo, dmo, dsz) = \
        [struct.unpack_from('<3I', d, 0x10 + i * 0x10) for i in range(3)]
    assert flags & 7 == 0, 'segments are compressed'
    assert tmo == 0 and tsz == TEXT_END and rmo == NEW_END, (hex(tsz), hex(rmo))
    text = bytearray(d[tfo:tfo + tsz])

    def put(a, old, new):
        cur = struct.unpack_from('<I', text, a)[0]
        assert cur == old, f'{a:#x}: {cur:#010x}, expected {old:#010x}'
        struct.pack_into('<I', text, a, new)

    c1 = TEXT_END
    c2 = c1 + 4 * 14
    code = cave1(c1) + cave2(off)
    text += b'\0' * (NEW_END - TEXT_END)
    for i, w in enumerate(code):
        struct.pack_into('<I', text, c1 + 4 * i, w)
    put(0x8ca28, bl(0x8ca28, LOADER), bl(0x8ca28, c1))
    put(0x128864, 0xaa1403e1, bl(0x128864, c2))
    for a in SETTER_CALLS:
        put(a, 0x52800021, 0x52800041)                 # mov w1,#1 -> #2

    grow = NEW_END - TEXT_END
    out = bytearray(d[:tfo]) + text + d[tfo + tsz:]
    struct.pack_into('<3I', out, 0x10, tfo, tmo, NEW_END)
    struct.pack_into('<3I', out, 0x20, rfo + grow, rmo, rsz)
    struct.pack_into('<3I', out, 0x30, dfo + grow, dmo, dsz)
    struct.pack_into('<I', out, 0x60, NEW_END)        # text file size
    if flags & 8:
        out[0xa0:0xc0] = hashlib.sha256(text).digest()
    open(dst, 'wb').write(out)
    print(f'caves at {c1:#x}/{c2:#x}, font offset {off:#x}, '
          f'{len(SETTER_CALLS)} setter calls -> slot 2')


if __name__ == '__main__':
    main()
