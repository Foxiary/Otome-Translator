#!/usr/bin/env python3
"""
option_layout.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
move the slider words of the game-settings screen (Chậm / Nhanh, Nhạt / Đậm) to the left.

    python option_layout.py <exefs/main> --check [--merge-into <IPS | dir>]
    python option_layout.py <exefs/main> --merge-into <IPS | dir> [--backup-dir DIR]
    python option_layout.py <exefs/main> --ips <out.ips | dir>
    python option_layout.py <exefs/main> --merge-into <IPS | dir> --left 330 --right 662

THE PROBLEM
    On the Option > game-settings screen (UI_OPTION_GAME: Chế độ skip, Tốc độ chạy chữ, Message
    window, Face icon...) the two sliders have a word at each end. The Japanese ones are two
    characters (遅い/速い, 薄い/濃い); the Vietnamese ones are longer, so "Chậm" ran into the
    ornament at the left end of the slider, "Nhạt" touched it, and "Nhanh" crossed the pink
    border of the window onto the striped panel behind it.

WHERE THE POSITIONS LIVE
    Not in the strings: the function at 0x7C8A0 of exefs/main builds the whole screen as one
    text, each label prefixed with "#FontPos[%d,%d]" (rodata 0x22D23A), x and y as immediates:

        0x7CA48  w0 = 0x42 IDS_OPTION_TEXT_SPEED_SLOW   0x7CA60  mov w3, #350   (y 68)
        0x7CA94  w0 = 0x43 IDS_OPTION_TEXT_SPEED_FAST   0x7CAAC  mov w3, #680   (y 68)
        0x7CB2C  w0 = 0x3E IDS_OPTION_TEXT_FRAME_LIGHT  0x7CB44  mov w3, #350   (y 102)
        0x7CB78  w0 = 0x3F IDS_OPTION_TEXT_FRAME_SHADE  0x7CB90  mov w3, #680   (y 102)

    x is the left edge of the word; one unit is about 1.9 px of a 2000 px wide Ryujinx window
    (2 px at 1920x1080). Measured on the user's screenshot: the slider ornament spans x ~1039..1514
    px, the window border starts at 1676 px; "Chậm" inked 939..1053, "Nhanh" 1565..1695.

WHAT THIS DOES
    Rewrites the four immediates: left words 350 -> 330 (Chậm ends ~22 px before the ornament),
    right words 680 -> 662 (Nhanh sits ~15 px from the ornament and ~15 px inside the border).
    The other labels of the column (Đã đọc, ON at 350; Buộc skip hết, OFF at 500) do not move.
    --left / --right choose other values. Four 4-byte IPS records (offset = .text address +
    0x100), merged into the mod's shared <BUILD ID>.ips the way target_conf.py does it: a record
    of mine (same offset, 4 bytes) is replaced, any other overlap is refused. exefs/main itself is
    only read (to check that these four sites hold what this was written for), so its NSO hashes
    are not touched.

    The skip & auto-read sub-screen (0x7E4xx) puts its own Chậm / Nhanh at x 150 / 480 after
    "Tốc độ" at 64; this does not move those.

The exe is read when the game starts: restart the game to see it. On a real Switch the IPS goes
in atmosphere/exefs_patches/<folder>/<BUILD ID>.ips.
"""
import argparse
import os
import shutil
import struct
import sys

BUILD_ID = '61c457e16f9c0cce8ae244b97946637d00000000'     # NSO header 0x40, 20 bytes
NSO_HEADER = 0x100                                        # IPS offset = .text address + this
STOCK_LEFT, STOCK_RIGHT = 350, 680
DEFAULT_LEFT, DEFAULT_RIGHT = 330, 662

# (address of `mov w3, #x`, side, (address, word) of the string id load, (address, word) of y)
SITES = (
    (0x7CA60, 'left',  (0x7CA48, 0x52800840), (0x7CA64, 0x52800884)),   # TEXT_SPEED_SLOW  "Chậm"
    (0x7CAAC, 'right', (0x7CA94, 0x52800860), (0x7CAB0, 0x52800884)),   # TEXT_SPEED_FAST  "Nhanh"
    (0x7CB44, 'left',  (0x7CB2C, 0x321F13E0), (0x7CB48, 0x52800CC4)),   # TEXT_FRAME_LIGHT "Nhạt"
    (0x7CB90, 'right', (0x7CB78, 0x320017E0), (0x7CB94, 0x52800CC4)),   # TEXT_FRAME_SHADE "Đậm"
)


def mov_w3(x):
    """movz w3, #x"""
    if not 0 <= x < 0x10000:
        raise ValueError('x out of range: %r' % x)
    return 0x52800003 | (x << 5)


def text_word(data, addr):
    """The 32-bit word at .text address `addr` of an uncompressed NSO."""
    if data[:4] != b'NSO0':
        raise ValueError('not an NSO file')
    flags = struct.unpack_from('<I', data, 0x0C)[0]
    if flags & 1:
        raise ValueError('.text is compressed (flags %#x): not supported' % flags)
    foff, moff, size = struct.unpack_from('<3I', data, 0x10)
    if not moff <= addr <= moff + size - 4:
        raise ValueError('%#x is outside .text' % addr)
    return struct.unpack_from('<I', data, foff + addr - moff)[0]


def check_main(data):
    """Raise unless every site is the code this was written for. Returns {addr: x it holds}."""
    if data[0x40:0x54].hex() != BUILD_ID:
        raise ValueError('build id %s, expected %s' % (data[0x40:0x54].hex(), BUILD_ID))
    have = {}
    for addr, side, *ctx in SITES:
        for at, want in ctx:
            if text_word(data, at) != want:
                raise ValueError('unexpected code at %#x (%08x, expected %08x): not the exe this '
                                 'was made for' % (at, text_word(data, at), want))
        w = text_word(data, addr)
        if w & 0xFFE0001F != 0x52800003:
            raise ValueError('%#x is not `mov w3, #imm` (%08x)' % (addr, w))
        have[addr] = (w >> 5) & 0xFFFF
    return have


def records(left=DEFAULT_LEFT, right=DEFAULT_RIGHT):
    """[(IPS offset, 4 bytes)] for the four sites."""
    x = {'left': left, 'right': right}
    return [(addr + NSO_HEADER, struct.pack('<I', mov_w3(x[side]))) for addr, side, *_c in SITES]


def ips_bytes(recs):
    out = bytearray(b'PATCH')
    for o, d in sorted(recs):
        out += o.to_bytes(3, 'big') + len(d).to_bytes(2, 'big') + d
    return bytes(out + b'EOF')


def parse_ips(data):
    """[(offset, raw record, length written)]; RLE records are kept whole."""
    if data[:5] != b'PATCH':
        raise ValueError('not an IPS file')
    p, out = 5, []
    while data[p:p + 3] != b'EOF':
        if p + 5 > len(data):
            raise ValueError('IPS ends without EOF')
        off = int.from_bytes(data[p:p + 3], 'big')
        n = int.from_bytes(data[p + 3:p + 5], 'big')
        if n:
            end, length = p + 5 + n, n
        else:
            end, length = p + 8, int.from_bytes(data[p + 5:p + 7], 'big')
        out.append((off, data[p:end], length))
        p = end
    return out


def merge(existing, recs):
    """`existing` plus `recs`. A record exactly at one of my offsets with my length is replaced;
    any other overlap is refused."""
    mine = {o: d for o, d in recs}
    keep = []
    for o, raw, n in parse_ips(existing):
        if o in mine and n == len(mine[o]):
            continue
        for mo, md in mine.items():
            if o < mo + len(md) and mo < o + n:
                raise ValueError('IPS record at %#x (%d bytes) overlaps mine at %#x' % (o, n, mo))
        keep.append((o, raw))
    new = [(o, o.to_bytes(3, 'big') + len(d).to_bytes(2, 'big') + d) for o, d in recs]
    return b'PATCH' + b''.join(raw for _o, raw in sorted(keep + new)) + b'EOF'


def ips_state(existing, recs):
    """'has the records', 'needs the records' or 'has other values at my sites'."""
    found = {o: raw[5:] for o, raw, n in parse_ips(existing) if raw[3:5] != b'\0\0'}
    if all(found.get(o) == d for o, d in recs):
        return 'has the records'
    if any(o in found for o, _d in recs):
        return 'has other values at my sites'
    return 'needs the records'


def _ips_path(path):
    if os.path.isdir(path) or path.endswith(('/', '\\')):
        return os.path.join(path, BUILD_ID.upper() + '.ips')
    return path


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('path', help='exefs/main (stock or the mod one), only read')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--left', type=int, default=DEFAULT_LEFT,
                    help='x of Chậm / Nhạt (stock %d, default %d)' % (STOCK_LEFT, DEFAULT_LEFT))
    ap.add_argument('--right', type=int, default=DEFAULT_RIGHT,
                    help='x of Nhanh / Đậm (stock %d, default %d)' % (STOCK_RIGHT, DEFAULT_RIGHT))
    ap.add_argument('--ips', metavar='PATH', help='write an IPS with only my records')
    ap.add_argument('--merge-into', metavar='PATH',
                    help="add my records to the mod's <BUILD ID>.ips (file or directory)")
    ap.add_argument('--backup-dir')
    a = ap.parse_args(argv)

    have = check_main(open(a.path, 'rb').read())
    print('main: x = %s' % ', '.join('%d' % have[addr] for addr, *_r in SITES))
    recs = records(a.left, a.right)

    if a.check:
        if a.merge_into:
            p = _ips_path(a.merge_into)
            st = ips_state(open(p, 'rb').read(), recs) if os.path.exists(p) else 'does not exist'
            print('%s: %s' % (p, st))
        return 0
    if a.merge_into:
        p = _ips_path(a.merge_into)
        old = open(p, 'rb').read() if os.path.exists(p) else b'PATCHEOF'
        if a.backup_dir and os.path.exists(p):
            os.makedirs(a.backup_dir, exist_ok=True)
            dst = os.path.join(a.backup_dir, os.path.basename(p) + '.before-option-layout')
            if not os.path.exists(dst):
                shutil.copyfile(p, dst)
                print('backup ->', dst)
        merged = merge(old, recs)
        tmp = p + '.tmp'
        with open(tmp, 'wb') as fh:
            fh.write(merged)
        os.replace(tmp, p)
        print('merged %d records into %s (%d -> %d bytes)' % (len(recs), p, len(old), len(merged)))
        return 0
    if a.ips:
        p = _ips_path(a.ips)
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
        with open(p, 'wb') as fh:
            fh.write(ips_bytes(recs))
        print('IPS -> %s' % p)
        return 0
    raise SystemExit('pass --check, --merge-into or --ips')


if __name__ == '__main__':
    if hasattr(sys.stdout, 'reconfigure'):          # a cp932 console cannot print ậ
        sys.stdout.reconfigure(errors='backslashreplace')
    sys.exit(main())
