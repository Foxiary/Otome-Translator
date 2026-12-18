#!/usr/bin/env python3
"""
confirm_text.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
"Quyết định" -> "Xác nhận" wherever the interface uses it for 決定 (confirm).

    python confirm_text.py <SYSTEM.cpk> --check
    python confirm_text.py <SYSTEM.cpk> --in-place [--backup-dir DIR]

The mod translated 決定 word for word as "Quyết định" (to decide). As a button label or a
confirmation prompt Vietnamese says "Xác nhận"; the English fan TL has "Confirm" / "Are you sure?".
Every database of SYSTEM.cpk was searched (both the mod's pseudo code points and real Unicode):

    strKeyHelp.gstr    HELP_OK              Quyết định                 -> Xác nhận
    strSystem.gstr     IDS_ENTER            Quyết định                 -> Xác nhận
    strNameEntry.gstr  IDS_NAME_CHECK       Quyết định dùng tên này?   -> Xác nhận dùng tên này?
    strOption.gstr     IDS_OPTION_RET_HELP  Quyết định thay đổi cài đặt rồi trở về
                                                                       -> Xác nhận thay đổi ...
    strGame.gstr       IDS_GAME_ADV_SELECT_COLLECT_CONF, _STANDBY_CONF (one shared string)
                                            Quyết định chọn?           -> Xác nhận lựa chọn?

The other hits are prose and stay: "quyết định" (a decision) in dbAdvRavirCondition.gbin and in
262 places in the dialogue of STORY.cpk; exefs/main has none. The Help window's own button row is
help_text.py's.

HOW IT WRITES
    A string that fits is overwritten in place, NUL-padded up to the next string a cell points
    at, so the entry keeps its size. "Xác nhận lựa chọn?" is one byte longer than the slot of
    "Quyết định chọn?", so strGame.gstr is rebuilt with gbnl.build() and written back at its
    own offset into the zero padding the CPK leaves before the next entry (entries are aligned;
    the same way target_conf.py grew it), with the FileSize/ExtractSize cells of its TOC row
    patched. SYSTEM.cpk keeps its size and every other offset, so this may run while Ryujinx holds
    the file. Before writing, the whole patched file is compared byte for byte with a full
    CPK.repack() of the same entries; only the 4 KiB pages that differ are written, each one
    checked first against what was read. Accented letters are written as the mod's pseudo code
    points (question_text.encode). Re-running changes nothing. The databases are read when the
    game starts: restart the game to see it.
"""
import argparse
import os
import shutil
import struct
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'engines', 'otomate', 'tools'))
sys.path.insert(0, HERE)

from question_text import PSEUDO, encode  # noqa: E402

# (database, record key, old text, new text)
CHANGES = [
    ('DATABASE/strKeyHelp.gstr', 'HELP_OK', 'Quyết định', 'Xác nhận'),
    ('DATABASE/strSystem.gstr', 'IDS_ENTER', 'Quyết định', 'Xác nhận'),
    ('DATABASE/strNameEntry.gstr', 'IDS_NAME_CHECK',
     'Quyết định dùng tên này?', 'Xác nhận dùng tên này?'),
    ('DATABASE/strOption.gstr', 'IDS_OPTION_RET_HELP',
     'Quyết định thay đổi cài đặt rồi trở về', 'Xác nhận thay đổi cài đặt rồi trở về'),
    ('DATABASE/strGame.gstr', 'IDS_GAME_ADV_SELECT_COLLECT_CONF', 'Quyết định chọn?', 'Xác nhận lựa chọn?'),
    ('DATABASE/strGame.gstr', 'IDS_GAME_ADV_SELECT_STANDBY_CONF', 'Quyết định chọn?', 'Xác nhận lựa chọn?'),
]
PAGE = 4096


def show(s):
    """A pool string as the screen shows it (pseudo code points back to Vietnamese)."""
    if isinstance(s, bytes):
        s = s.decode('utf-8')
    return ''.join(PSEUDO.get(ch, ch) for ch in s)


def text_cells(raw):
    """(GBNL, {text offset: [record keys]}, set of every offset a cell holds)."""
    import gbnl
    g = gbnl.GBNL(raw)
    if len(g.str_cols) != 2:
        raise ValueError('%d string columns, expected 2 (key, text)' % len(g.str_cols))
    key_col, text_col = g.str_cols
    cells, referenced = {}, set()
    for i in range(g.n):
        row = g.tbl + i * g.stride
        k = struct.unpack_from('<Q', raw, row + key_col)[0]
        t = struct.unpack_from('<Q', raw, row + text_col)[0]
        referenced.update((k, t))
        cells.setdefault(t, []).append(g.text(k))
    return g, cells, referenced


def new_database(name, raw, changes):
    """(new bytes, [(keys, old shown, new shown)]) for one database; same bytes when done.
    `changes`: [(key, old, new)] of this database."""
    g, cells, referenced = text_cells(raw)
    if g.build({}) != raw:
        raise ValueError('%s does not rebuild bit for bit - refusing to touch it' % name)
    by_key = {k: (old, new) for k, old, new in changes}
    out = bytearray(raw)
    grow = {}                                   # exact pool string -> replacement (gbnl.build)
    done = []
    pool_len = g.pool_end - g.pool
    seen = set()
    for rel, keys in sorted(cells.items()):
        mine = [k for k in keys if k in by_key]
        if not mine:
            continue
        seen.update(mine)
        if len(mine) != len(keys) or len({by_key[k] for k in mine}) != 1:
            raise ValueError('%s: the string of %s is shared by %s' % (name, mine, keys))
        old, new = by_key[mine[0]]
        cur = g._cstr(g.pool + rel)
        if show(cur) == new:
            continue
        if show(cur) != old:
            raise ValueError('%s %s holds %r, expected %r' % (name, mine[0], show(cur), old))
        # no other cell may show the same text, or build() below would change it too
        same = [k for r, ks in cells.items() if r != rel and g._cstr(g.pool + r) == cur for k in ks]
        if same:
            raise ValueError('%s: %r is also the text of %s' % (name, old, same))
        payload = encode(new)
        end = min([r for r in referenced if r > rel] + [pool_len])
        slot = raw[g.pool + rel:g.pool + end]
        if slot[len(cur):].strip(b'\x00'):
            raise ValueError('%s: bytes after %s are not free NULs' % (name, mine))
        if len(payload) < len(slot):
            out[g.pool + rel:g.pool + end] = payload + b'\x00' * (len(slot) - len(payload))
        else:
            grow[cur.decode('utf-8')] = payload.decode('utf-8')
        done.append((mine, old, new))
    missing = set(by_key) - seen
    if missing:
        raise ValueError('%s has no record %s' % (name, sorted(missing)))
    out = bytes(out)
    if grow:
        import gbnl
        out = gbnl.GBNL(out).build(grow)
    # read back: every record shows its new text, every other record is unchanged
    g2, _c, _r = text_cells(out)
    if g2.n != g.n:
        raise ValueError('%s: record count changed' % name)
    for i in range(g.n):
        before, after = g.record(i), g2.record(i)
        if before[0] in by_key:
            if show(after[1]) != by_key[before[0]][1]:
                raise ValueError('%s %s reads back %r' % (name, before[0], show(after[1])))
        elif after != before:
            raise ValueError('%s record %d (%s) changed' % (name, i, before[0]))
    return out, done


def plan(c):
    """(patched copy of the whole CPK, {entry: new bytes}, [(entry, keys, old, new)])."""
    rows = {full: (i, r) for i, full, r in c.files()}
    offsets = sorted(c.base + r['FileOffset'] for _i, _f, r in c.files())
    end_of_content = c.content_off + c.hdr['ContentSize']
    buf = bytearray(c.raw)
    entries, report = {}, []
    for name in dict.fromkeys(n for n, *_ in CHANGES):
        if name not in rows:
            raise ValueError('%s is not in the CPK' % name)
        idx, r = rows[name]
        if r['FileSize'] != r['ExtractSize']:
            raise ValueError('%s is stored compressed; this tool only edits plain entries' % name)
        raw = c.read(r)
        new, done = new_database(name, raw, [(k, o, n) for f, k, o, n in CHANGES if f == name])
        if new == raw:
            continue
        start = c.base + r['FileOffset']
        nxt = min([o for o in offsets if o > start] + [end_of_content])
        room = nxt - start
        if len(new) > room:
            raise ValueError('%s: %d bytes do not fit the %d before the next entry' % (name, len(new), room))
        if len(new) != len(raw):
            if any(c.raw[start + r['FileSize']:nxt]):
                raise ValueError('the padding behind %s is not zero' % name)
            buf[start:nxt] = new + b'\x00' * (room - len(new))
            for cell in ('FileSize', 'ExtractSize'):
                if not c.toc.patch(buf, idx, cell, len(new)):
                    raise ValueError('TOC cell %s of %s is not patchable' % (cell, name))
        else:
            buf[start:start + len(new)] = new
        entries[name] = new
        report += [(name, keys, old, newt) for keys, old, newt in done]
    return bytes(buf), entries, report


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('path', help='SYSTEM.cpk')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--in-place', action='store_true')
    ap.add_argument('--backup-dir')
    a = ap.parse_args(argv)

    import cpk
    c = cpk.CPK(a.path)
    try:
        buf, entries, report = plan(c)
    except ValueError as e:
        raise SystemExit(str(e))
    for name, keys, old, new in report:
        print('  %s %s\n    %s\n -> %s' % (name.split('/')[-1], ', '.join(keys), old, new))
    if not entries:
        print('nothing to change: every confirm label already says "Xác nhận"')
        return 0
    # the same entries through a full repack must give the very same file
    fd, tmp = tempfile.mkstemp(suffix='.cpk')
    os.close(fd)
    try:
        c.repack(tmp, entries, verbose=False)
        with open(tmp, 'rb') as fh:
            same = fh.read() == buf
    finally:
        os.remove(tmp)
    if not same:
        raise SystemExit('!! the in-place result differs from CPK.repack(); not writing')
    pages = [i for i in range(0, len(buf), PAGE) if buf[i:i + PAGE] != c.raw[i:i + PAGE]]
    print('%d string(s) in %d database(s), %d 4 KiB page(s) to write'
          % (len(report), len(entries), len(pages)))
    if a.check:
        return 0
    if not a.in_place:
        raise SystemExit('pass --in-place (the file keeps its size)')
    if a.backup_dir:
        os.makedirs(a.backup_dir, exist_ok=True)
        dst = os.path.join(a.backup_dir, 'SYSTEM.before-confirm-text.cpk')
        if not os.path.exists(dst):
            shutil.copyfile(a.path, dst)
            print('backup ->', dst)
    size = os.path.getsize(a.path)
    with open(a.path, 'r+b') as fh:
        for i in pages:
            fh.seek(i)
            if fh.read(PAGE) != bytes(c.raw[i:i + PAGE]):
                raise SystemExit('the file changed while this ran; run again')
        for i in pages:
            fh.seek(i)
            fh.write(buf[i:i + PAGE])
    if os.path.getsize(a.path) != size:
        raise SystemExit('size changed?!')
    if plan(cpk.CPK(a.path))[1]:
        raise SystemExit('read-back check failed: something is still left to change')
    print('written, read back clean')
    return 0


if __name__ == '__main__':
    sys.exit(main())
