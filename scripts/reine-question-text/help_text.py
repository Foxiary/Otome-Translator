#!/usr/bin/env python3
"""
help_text.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
the text of the Help window on the picking screens.

    python help_text.py <SYSTEM.cpk> --check
    python help_text.py <SYSTEM.cpk> --in-place [--backup-dir DIR]

DATABASE/strKeyHelp.gstr, three records, two pool strings (COLLECT and STANDBY share one):

    HELP_TARGET_SELECT
        mod:  "#Icon[12]Chạm vào biểu tượng#nLựa chọn nhân vật・Quyết định#n#n#Icon[9]Chọn ..."
        now:  "Chạm vào biểu tượng #Icon[12]#nđể chọn và xác nhận nhân vật#n#n..."
    HELP_COLLECT_SELECT, HELP_STANDBY_SELECT
        mod:  "Chạm vào biểu tượng để chọn、#nChọn và kéo lên để quyết định#n#n..."
        now:  "Chạm vào biểu tượng để chọn,#nrồi vuốt lên để xác nhận#n#n..."

The mod kept the Japanese word order: `#Icon[12]` (the envelope) stood first, as in
"✉をタッチして", so the line read "✉ Touch the icon". Vietnamese puts the icon after the noun it
names, the way the English fan TL does ("Tap the ✉ icon"). `#Icon[n]` draws inline anywhere in
a line (the button row already has one mid-line). The A button reads "Xác nhận" (confirm),
not the word-for-word "Quyết định" of 決定; `#n` is the line break.

Each string is overwritten in place, NUL-padded up to the next string a record points at, so the
pool, every cell's offset and the CPK keep their sizes. Accented letters are written as the
mod's pseudo code points (question_text.encode). The mod writes SYSTEM.cpk uncompressed, so this
may run while Ryujinx holds the file open. Re-running changes nothing. The pool is first checked
to rebuild bit for bit with gbnl.GBNL.build(), which proves the file parses the way the engine
reads it. The Help window reads strKeyHelp.gstr when the database loads: restart the game.
"""
import argparse
import os
import shutil
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'engines', 'otomate', 'tools'))
sys.path.insert(0, HERE)

from question_text import PSEUDO, encode  # noqa: E402

TARGET = 'DATABASE/strKeyHelp.gstr'

BUTTONS = '#n#n#Icon[9]Chọn #Icon[1]Xác nhận'
TEXTS = {
    'HELP_TARGET_SELECT': 'Chạm vào biểu tượng #Icon[12]#nđể chọn và xác nhận nhân vật' + BUTTONS,
    'HELP_COLLECT_SELECT': 'Chạm vào biểu tượng để chọn,#nrồi vuốt lên để xác nhận' + BUTTONS,
    'HELP_STANDBY_SELECT': 'Chạm vào biểu tượng để chọn,#nrồi vuốt lên để xác nhận' + BUTTONS,
}


def show(b):
    """Pool bytes as the screen shows them (pseudo code points back to Vietnamese)."""
    return ''.join(PSEUDO.get(ch, ch) for ch in b.rstrip(b'\x00').decode('utf-8'))


def plan_gstr(raw):
    """[(offset in the file, old slot bytes, new slot bytes, record names)] for every string
    that needs writing. A slot runs from the string to the next offset any cell points at."""
    import gbnl
    g = gbnl.GBNL(raw)
    if g.build({}) != raw:
        raise SystemExit('gbnl does not rebuild %s bit for bit - refusing to touch it' % TARGET)
    if len(g.str_cols) != 2:
        raise SystemExit('%s has %d string columns, expected 2 (key, text)' % (TARGET, len(g.str_cols)))
    key_col, text_col = g.str_cols
    cells = {}                                   # text offset -> [record names]
    referenced = set()
    for i in range(g.n):
        row = g.tbl + i * g.stride
        key_rel = struct.unpack_from('<Q', raw, row + key_col)[0]
        text_rel = struct.unpack_from('<Q', raw, row + text_col)[0]
        referenced.update((key_rel, text_rel))
        cells.setdefault(text_rel, []).append(g.text(key_rel))
    pool_len = g.pool_end - g.pool
    writes = []
    for name in TEXTS:
        hits = [rel for rel, names in cells.items() if name in names]
        if len(hits) != 1:
            raise SystemExit('%s: record %s found %d times' % (TARGET, name, len(hits)))
    for rel, names in sorted(cells.items()):
        wanted = {TEXTS[n] for n in names if n in TEXTS}
        if not wanted:
            continue
        if len(wanted) > 1 or not all(n in TEXTS for n in names):
            raise SystemExit('%s: string at %d is shared by %s, which would need different texts'
                             % (TARGET, rel, names))
        end = min([r for r in referenced if r > rel] + [pool_len])
        old = raw[g.pool + rel:g.pool + end]
        cur = old.split(b'\x00')[0]
        if old[len(cur):].strip(b'\x00'):
            raise SystemExit('%s: bytes after the string at %d are not free NULs' % (TARGET, rel))
        payload = encode(wanted.pop())
        if len(payload) >= len(old):
            raise SystemExit('%s: %d bytes do not fit the %d-byte slot of %s (one is the NUL)'
                             % (TARGET, len(payload), len(old), names))
        new = payload + b'\x00' * (len(old) - len(payload))
        if new != old:
            writes.append((g.pool + rel, old, new, names))
    return writes


def plan(c):
    """plan_gstr() with offsets into the CPK file."""
    rows = {full: r for _i, full, r in c.files()}
    if TARGET not in rows:
        raise SystemExit('%s is not in the CPK' % TARGET)
    r = rows[TARGET]
    if r['FileSize'] != r['ExtractSize']:
        raise SystemExit('%s is stored compressed; this tool only edits plain entries' % TARGET)
    base = c.base + r['FileOffset']
    return [(base + at, old, new, names) for at, old, new, names in plan_gstr(c.read(r))]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('path', help='SYSTEM.cpk')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--in-place', action='store_true')
    ap.add_argument('--backup-dir')
    a = ap.parse_args(argv)

    import cpk
    c = cpk.CPK(a.path)
    writes = plan(c)
    for _at, old, new, names in writes:
        print('  %s\n    %s\n -> %s' % (', '.join(names), show(old), show(new)))
    print('%d string(s) to write' % len(writes))
    if a.check or not writes:
        return 0
    if not a.in_place:
        raise SystemExit('pass --in-place (the file is edited without changing its size)')
    if a.backup_dir:
        os.makedirs(a.backup_dir, exist_ok=True)
        dst = os.path.join(a.backup_dir, 'SYSTEM.before-help-retranslate.cpk')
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
        raise SystemExit('read-back check failed: something is still left to write')
    print('%d string(s) written, read back clean' % len(writes))
    return 0


if __name__ == '__main__':
    sys.exit(main())
