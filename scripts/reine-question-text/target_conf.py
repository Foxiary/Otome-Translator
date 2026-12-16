#!/usr/bin/env python3
"""
target_conf.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
the yes/no box after picking whose story to hear.

    python target_conf.py system <SYSTEM.cpk> --check
    python target_conf.py system <SYSTEM.cpk> --in-place [--backup-dir DIR]
    python target_conf.py exe <exefs/main> --check [--merge-into <IPS | dir>]
    python target_conf.py exe <exefs/main> --merge-into <IPS | dir>
    python target_conf.py exe <exefs/main> --ips <out.ips | dir>

THE PROBLEM
    The box read "GhislainBắt đầu câu chuyện?". The exe glues the man's name in FRONT of the
    question, which suits Japanese (ギスランの…) and English ("Ghislain" + "'s story is about to
    begin. Are you sure?"), but Vietnamese puts the owner last: "Bắt đầu câu chuyện của Ghislain?".
    A string edit alone cannot move the name.

WHERE IT LIVES
    The question is IDS_GAME_ADV_SELECT_TARGET_CONF, record 11 of DATABASE/strGame.gstr in
    SYSTEM.cpk. The only reader of record 11 is the function at 0x5F9A0 of exefs/main:

        0x5F9C8  w0 = man id (1..5)   bl 0x64B90 (strGame getter)  -> x20 = name
        0x5F9D4  w0 = 0xB             bl 0x64B90                   -> x0  = question
        0x5F9F8  mov x4, x0                         second %s = question
        0x5F9FC  adrp x2, 0x22C000 / add x2,#0x7F   format = "%s%s" (shared by ~180 callers)
        0x5FA18  mov x3, x20                        first %s = name
        0x5FA2C  bl 0x97650                         snprintf(x19 + 8, 0x100, fmt, ...)

WHAT THIS DOES
    exe: the question itself becomes the format and the name its one argument -
        0x5F9F8  mov x4, x0   -> mov x2, x0
        0x5F9FC  adrp x2      -> nop
        0x5FA00  add x2       -> nop
    (x3 = name is untouched; x4 is no longer read.) One 12-byte IPS record at 0x5FAF8.
    system: the question becomes "Bắt đầu câu chuyện của %s?" (pseudo code points, see
    question_text.encode). The string is 8 bytes longer, so strGame.gstr is rebuilt with
    gbnl.build() and written back at its own offset: the CPK aligns entries to 2048 bytes and
    the file had 308 bytes of zero padding behind it. Only that entry, its padding and the two
    size cells of its TOC row change; SYSTEM.cpk keeps its size and every other offset, so this
    may run while Ryujinx holds the file. Before writing, the result is compared with a full
    CPK.repack() of the same change, byte for byte.

    The two halves only make sense together. Mixed up they do not crash: the new string with the
    stock exe prints "Ghislain" + "...của %s?" literally; the new exe with the old string prints
    the question without the name.

The database and the exe are read when the game starts: restart the game to see it. On a real
Switch the IPS belongs in atmosphere/exefs_patches/<folder>/<BUILD ID>.ips and SYSTEM.cpk in
atmosphere/contents/0100B5800C0E4000/romfs/CONTENTS/.
"""
import argparse
import os
import shutil
import struct
import sys
import tempfile

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', '..', 'engines', 'otomate', 'tools'))
sys.path.insert(0, here)

from question_text import encode  # noqa: E402

# ------------------------------------------------------------------------------- the string
TARGET = 'DATABASE/strGame.gstr'
KEY = 'IDS_GAME_ADV_SELECT_TARGET_CONF'
OLD_TEXT = 'Bắt đầu câu chuyện?'
NEW_TEXT = 'Bắt đầu câu chuyện của %s?'
OLD = encode(OLD_TEXT).decode('utf-8')
NEW = encode(NEW_TEXT).decode('utf-8')

# ---------------------------------------------------------------------------------- the exe
BUILD_ID = '61c457e16f9c0cce8ae244b97946637d00000000'     # NSO header 0x40, 20 bytes
NSO_HEADER = 0x100                                        # IPS offset = .text address + this
NOP = 0xD503201F
SITES = [
    (0x5F9F8, 0xAA0003E4, 0xAA0003E2, 'mov x4,x0 -> mov x2,x0: the question is the format'),
    (0x5F9FC, 0xB0000E62, NOP, 'adrp x2,0x22c000 ("%s%s") -> nop'),
    (0x5FA00, 0x9101FC42, NOP, 'add x2,x2,#0x7f -> nop'),
]


def format_ok(fmt):
    """The new string is handed to snprintf as a format with ONE char* argument: exactly one
    %s and no other conversion."""
    rest = fmt.replace('%s', '', 1)
    return fmt.count('%s') == 1 and '%' not in rest


assert format_ok(NEW_TEXT) and '%' not in OLD_TEXT


# ============================================================================ SYSTEM.cpk
def _record(g, key):
    """(row index, absolute offset of its text cell) of the record named `key`."""
    name_col, text_col = g.str_cols[0], g.str_cols[1]
    for i in range(g.n):
        base = g.tbl + i * g.stride
        if g.text(struct.unpack_from('<Q', g.raw, base + name_col)[0]) == key:
            return i, base + text_col
    raise ValueError('%s has no record %s' % (TARGET, key))


def gstr_state(data):
    """('stock' | 'done' | the text found, GBNL)."""
    import gbnl
    g = gbnl.GBNL(data)
    _i, cell = _record(g, KEY)
    text = g.text(struct.unpack_from('<Q', data, cell)[0])
    return {OLD: 'stock', NEW: 'done'}.get(text, text), g


def new_gstr(data):
    """strGame.gstr with the question turned into the format; every other record unchanged."""
    import gbnl
    st, g = gstr_state(data)
    if st == 'done':
        return data
    if st != 'stock':
        raise ValueError('%s holds %r, expected %r' % (KEY, st, OLD_TEXT))
    if g.build({}) != data:
        raise ValueError('%s does not rebuild bit for bit - refusing to rewrite it' % TARGET)
    cells = [struct.unpack_from('<Q', data, o)[0] for _r, o in g.slots()]
    if sum(1 for v in cells if g.text(v) == OLD) != 1:
        raise ValueError('%r is shared by several cells; build() would change them all' % OLD_TEXT)
    out = g.build({OLD: NEW})
    st2, g2 = gstr_state(out)
    if st2 != 'done' or g2.n != g.n:
        raise ValueError('rebuilt %s does not read back' % TARGET)
    for i in range(g.n):
        if i != _record(g, KEY)[0] and g2.record(i) != g.record(i):
            raise ValueError('record %d changed' % i)
    return out


def plan_cpk(c):
    """(state, new CPK bytes or None). The entry is rewritten at its own offset."""
    rows = list(c.files())
    hit = [(i, r) for i, full, r in rows if full == TARGET]
    if len(hit) != 1:
        raise ValueError('%s not found in the CPK' % TARGET)
    idx, r = hit[0]
    if r['FileSize'] != r['ExtractSize']:
        raise ValueError('%s is stored compressed; this tool only edits plain entries' % TARGET)
    data = c.read(r)
    st, _g = gstr_state(data)
    if st == 'done':
        return 'done', None
    new = new_gstr(data)
    start = c.base + r['FileOffset']
    nxt = min([c.base + o['FileOffset'] for _i, _f, o in rows if c.base + o['FileOffset'] > start]
              + [c.content_off + c.hdr['ContentSize']])
    room = nxt - start
    if len(new) > room:
        raise ValueError('%d bytes do not fit the %d before the next entry' % (len(new), room))
    if any(c.raw[start + r['FileSize']:nxt]):
        raise ValueError('the padding behind %s is not zero' % TARGET)
    buf = bytearray(c.raw)
    buf[start:nxt] = new + b'\x00' * (room - len(new))
    for name in ('FileSize', 'ExtractSize'):
        if not c.toc.patch(buf, idx, name, len(new)):
            raise ValueError('TOC cell %s is not patchable' % name)
    return 'stock', bytes(buf)


def cmd_system(a):
    import cpk
    c = cpk.CPK(a.path)
    st, buf = plan_cpk(c)
    if st == 'done':
        print('%s already says %r' % (KEY, NEW_TEXT))
        return 0
    # the same change through a full repack must give the very same bytes
    fd, tmp = tempfile.mkstemp(suffix='.cpk')
    os.close(fd)
    try:
        c.repack(tmp, {TARGET: new_gstr(c.read([r for _i, f, r in c.files() if f == TARGET][0]))},
                 verbose=False)
        with open(tmp, 'rb') as fh:
            same = fh.read() == buf
    finally:
        os.remove(tmp)
    if not same:
        raise SystemExit('!! in-place result differs from CPK.repack(); not writing')
    diff = [i for i in range(0, len(buf), 4096) if buf[i:i + 4096] != c.raw[i:i + 4096]]
    print('%s: %r -> %r (%d changed 4 KiB pages)' % (KEY, OLD_TEXT, NEW_TEXT, len(diff)))
    if a.check:
        return 0
    if not a.in_place:
        raise SystemExit('pass --in-place (the file keeps its size)')
    if a.backup_dir:
        os.makedirs(a.backup_dir, exist_ok=True)
        dst = os.path.join(a.backup_dir, 'SYSTEM.before-target-conf.cpk')
        if not os.path.exists(dst):
            shutil.copyfile(a.path, dst)
            print('backup ->', dst)
    size = os.path.getsize(a.path)
    with open(a.path, 'r+b') as fh:
        for i in diff:
            fh.seek(i)
            fh.write(buf[i:i + 4096])
    if os.path.getsize(a.path) != size:
        raise SystemExit('size changed?!')
    st2, _ = plan_cpk(cpk.CPK(a.path))
    if st2 != 'done':
        raise SystemExit('read-back check failed')
    print('written, read back clean')
    return 0


# ================================================================================= exe / IPS
def nso_text(nso):
    if nso[:4] != b'NSO0':
        raise ValueError('not an NSO')
    if nso[0x40:0x54].hex() != BUILD_ID:
        raise ValueError('build id %s, expected %s' % (nso[0x40:0x54].hex(), BUILD_ID))
    if struct.unpack_from('<I', nso, 0x0C)[0] & 1:
        raise ValueError('.text is LZ4-compressed - give an uncompressed main')
    off, _mem, size = struct.unpack_from('<3I', nso, 0x10)
    return nso[off:off + size]


def text_state(text):
    """'stock', 'patched', 'mixed' or [(addr, found, stock)] for sites that match neither."""
    kinds, bad = set(), []
    for addr, old, new, _why in SITES:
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


def record():
    """(IPS offset, bytes) of the one record this tool writes."""
    addr = SITES[0][0]
    assert all(SITES[k][0] == addr + 4 * k for k in range(len(SITES)))
    return addr + NSO_HEADER, b''.join(struct.pack('<I', new) for _a, _o, new, _w in SITES)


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
        off = int.from_bytes(data[p:p + 3], 'big')
        n = int.from_bytes(data[p + 3:p + 5], 'big')
        if n:
            end, length = p + 5 + n, n
        else:
            end, length = p + 8, int.from_bytes(data[p + 5:p + 7], 'big')
        out.append((off, data[p:end], length))
        p = end
        if p + 3 > len(data):
            raise ValueError('IPS ends without EOF')
    return out


def merge(existing):
    """`existing` plus my record. A record exactly at my offset and length is replaced; any
    other overlap is refused."""
    off, data = record()
    keep = []
    for o, raw, n in parse_ips(existing):
        if o == off and n == len(data):
            continue
        if o < off + len(data) and off < o + n:
            raise ValueError('IPS record at %#x (%d bytes) overlaps mine at %#x' % (o, n, off))
        keep.append((o, raw))
    mine = off.to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data
    return b'PATCH' + b''.join(raw for _o, raw in sorted(keep + [(off, mine)])) + b'EOF'


def ips_has_mine(existing):
    off, data = record()
    return any(raw[5:] == data for o, raw, n in parse_ips(existing) if o == off and n == len(data))


def _ips_path(path):
    if os.path.isdir(path) or path.endswith(('/', '\\')):
        return os.path.join(path, BUILD_ID.upper() + '.ips')
    return path


def cmd_exe(a):
    st = text_state(nso_text(open(a.path, 'rb').read()))
    if isinstance(st, list):
        print('!! ' + '; '.join('%#x holds %08x, expected %08x' % s for s in st))
        return 1
    print('main: %s' % st)
    if a.check:
        if a.merge_into:
            p = _ips_path(a.merge_into)
            has = os.path.exists(p) and ips_has_mine(open(p, 'rb').read())
            print('%s: %s' % (p, 'has the record' if has else 'needs the record'))
        return 0
    if a.merge_into:
        p = _ips_path(a.merge_into)
        old = open(p, 'rb').read() if os.path.exists(p) else b'PATCHEOF'
        if a.backup_dir and os.path.exists(p):
            os.makedirs(a.backup_dir, exist_ok=True)
            dst = os.path.join(a.backup_dir, os.path.basename(p) + '.before-target-conf')
            if not os.path.exists(dst):
                shutil.copyfile(p, dst)
                print('backup ->', dst)
        merged = merge(old)
        tmp = p + '.tmp'
        with open(tmp, 'wb') as fh:
            fh.write(merged)
        os.replace(tmp, p)
        print('merged my record into %s (%d -> %d bytes)' % (p, len(old), len(merged)))
        return 0
    if a.ips:
        p = _ips_path(a.ips)
        os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
        with open(p, 'wb') as fh:
            fh.write(ips_bytes([record()]))
        print('IPS -> %s' % p)
        return 0
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('system', help='rewrite the question in SYSTEM.cpk')
    s.add_argument('path')
    s.add_argument('--check', action='store_true')
    s.add_argument('--in-place', action='store_true')
    s.add_argument('--backup-dir')
    e = sub.add_parser('exe', help='make the question the snprintf format (IPS)')
    e.add_argument('path', help='exefs/main (stock or the mod one), only read')
    e.add_argument('--check', action='store_true')
    e.add_argument('--ips', metavar='PATH', help='write an IPS with only my record')
    e.add_argument('--merge-into', metavar='PATH',
                   help="add my record to the mod's <BUILD ID>.ips (file or directory)")
    e.add_argument('--backup-dir')
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):          # a cp932 console cannot print ắ
        sys.stdout.reconfigure(errors='backslashreplace')
    return cmd_system(a) if a.cmd == 'system' else cmd_exe(a)


if __name__ == '__main__':
    sys.exit(main())
