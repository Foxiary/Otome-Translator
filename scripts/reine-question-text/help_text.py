#!/usr/bin/env python3
"""
help_text.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
the Japanese punctuation left in the Help window of the picking screens.

    python help_text.py <SYSTEM.cpk> --check
    python help_text.py <SYSTEM.cpk> --in-place [--backup-dir DIR]

DATABASE/strKeyHelp.gstr, three records, two pool strings:

    HELP_COLLECT_SELECT, HELP_STANDBY_SELECT   (one shared string)
        "Chạm vào biểu tượng để chọn、#nChọn và ..."   ->  "...để chọn,#nChọn và ..."
    HELP_TARGET_SELECT
        "Lựa chọn nhân vật・Quyết định#n..."            ->  "Lựa chọn nhân vật, quyết định#n..."

The Japanese comma 、 (3 bytes) and the middle dot ・ (3 bytes) are drawn with the CJK part of the
font, so they stood out from the Latin text around them; the English fan TL writes a plain comma.

Each string is cut in place: the text after the change moves left and the freed bytes at the end
of the string become NULs, so the pool, every cell's offset and the CPK keep their sizes. The mod
writes SYSTEM.cpk uncompressed, so this may run while Ryujinx holds the file open. Re-running
changes nothing. The pool is first checked to rebuild bit for bit with gbnl.GBNL.build(), which
proves the file parses the way the engine reads it.
"""
import argparse
import os
import shutil
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', 'engines', 'otomate', 'tools'))

TARGET = 'DATABASE/strKeyHelp.gstr'

# (old bytes, new bytes): each must stay shorter or equal, the string is NUL-padded behind it
FIXES = [
    ('、'.encode('utf-8'), b','),
    ('・Q'.encode('utf-8'), b', q'),
]


def fix_string(raw):
    """Return `raw` (one pool string, no NUL) with the FIXES applied, or the same bytes."""
    out = raw
    for old, new in FIXES:
        out = out.replace(old, new)
    return out


def plan(c):
    """[(file offset, old bytes, new bytes, record ids)] for every pool string that needs a fix."""
    import struct
    import gbnl
    rows = {full: r for _i, full, r in c.files()}
    if TARGET not in rows:
        raise SystemExit('%s is not in the CPK' % TARGET)
    r = rows[TARGET]
    if r['FileSize'] != r['ExtractSize']:
        raise SystemExit('%s is stored compressed; this tool only edits plain entries' % TARGET)
    raw = c.read(r)
    g = gbnl.GBNL(raw)
    if g.build({}) != raw:
        raise SystemExit('gbnl does not rebuild %s bit for bit - refusing to touch it' % TARGET)
    ids = {}
    for _rec, off in g.slots():
        rel = struct.unpack_from('<Q', raw, off)[0]
        ids.setdefault(rel, []).append(_rec)
    writes = []
    for rel in sorted(g.strings()):
        s = g._cstr(g.pool + rel)
        new = fix_string(s)
        if new == s:
            continue
        assert len(new) < len(s)
        names = [g.record(i)[0] for i in ids.get(rel, [])]
        at = c.base + r['FileOffset'] + g.pool + rel
        writes.append((at, s, new + b'\x00' * (len(s) - len(new)), names))
    return writes


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('path', help='SYSTEM.cpk')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--in-place', action='store_true')
    ap.add_argument('--backup-dir')
    a = ap.parse_args(argv)

    import cpk
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'reine-font'))
    from vn_alias import PSEUDO

    def show(b):
        return ''.join(PSEUDO.get(ch, ch) for ch in b.rstrip(b'\x00').decode('utf-8'))

    c = cpk.CPK(a.path)
    writes = plan(c)
    for _at, old, new, names in writes:
        print('  %s\n    %s\n -> %s' % (', '.join(names), show(old), show(new)))
    print('%d string(s) to fix' % len(writes))
    if a.check or not writes:
        return 0
    if not a.in_place:
        raise SystemExit('pass --in-place (the file is edited without changing its size)')
    if a.backup_dir:
        os.makedirs(a.backup_dir, exist_ok=True)
        dst = os.path.join(a.backup_dir, 'SYSTEM.before-help-text.cpk')
        if not os.path.exists(dst):
            shutil.copyfile(a.path, dst)
            print('backup ->', dst)
    size = os.path.getsize(a.path)
    with open(a.path, 'r+b') as fh:
        for at, old, new, _names in writes:
            fh.seek(at)
            if fh.read(len(old)) != old:
                raise SystemExit('the file changed while this ran; run again')
            fh.seek(at)
            fh.write(new)
    if os.path.getsize(a.path) != size:
        raise SystemExit('size changed?!')
    if plan(cpk.CPK(a.path)):
        raise SystemExit('read-back check failed: something is still left to fix')
    print('%d string(s) written, read back clean' % len(writes))
    return 0


if __name__ == '__main__':
    sys.exit(main())
