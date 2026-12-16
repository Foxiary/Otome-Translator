#!/usr/bin/env python3
"""
default_name.py - show the heroine's default name in full-width letters so it sits on the
name-entry underscores (Reine des Fleurs / Rendfleur Switch, 0100B5800C0E4000).

Why
    The default name ("Violette") is a plain ASCII string, so the name field draws it with
    proportional ASCII glyphs and the letters drift off the background underscores (77.5
    screen px apart). Letters typed from the keyboard are full-width (adv 99) and fit the
    underscores, so the default is stored full-width too.

Where it lives
    STORY.cpk  SCRIPT/init/0_init.DAT   (STCM2L script)
    instruction opcode 0x3FA0 has two params: [0] the kana default name (ヴィオレット, inside
    the instruction) and [1] the address of a second text block holding "Violette". That block
    sits after the declared end of the script and ends exactly at end of file, so it can grow
    by rewriting the tail; nothing else points past it and there is no size field to fix.

What it does
    Reads the STORY.cpk, checks that tail block, replaces its text, and writes the CPK back
    through engines/otomate/tools/cpk.py (the changed file is stored uncompressed, every other
    entry is copied byte for byte).

    python default_name.py <STORY.cpk> --dry-run
    python default_name.py <STORY.cpk> --out <new STORY.cpk>
    python default_name.py <STORY.cpk> --in-place --backup-dir <dir>     # game must be closed

The name is also kept in the system save (SystemData0000.sav, a table of 64 name slots; slot 1
is the heroine) and loaded over the script's default, so an existing save keeps showing the old
text until that slot is rewritten:

    python default_name.py --save <SystemData0000.sav> [...] --backup-dir <dir>   # Ryujinx closed

Only a slot that still holds the old default text is touched: a name the player typed stays.

    --name TEXT   default name (default Violette); ASCII is converted to full-width
    --ascii       restore the plain ASCII text instead

Runs twice without change: a file that already holds the wanted text is left alone.
"""
import argparse
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', 'engines', 'otomate', 'tools'))
import cpk          # noqa: E402
import stcm2l       # noqa: E402

ENTRY = 'SCRIPT/init/0_init.DAT'
OPCODE = 0x3FA0
BLOCK_HEADER = 16
# The name-entry screen copies the name into a 30-byte buffer (snprintf(buf, 0x1e, "%s")).
MAX_BYTES = 29


def fullwidth(text):
    out = []
    for ch in text:
        if ch == ' ':
            out.append('　')
        elif '!' <= ch <= '~':
            out.append(chr(ord(ch) + 0xFEE0))
        else:
            out.append(ch)
    return ''.join(out)


def tail_block(data):
    """(offset, payload bytes) of the second-name block, after checking it ends the file."""
    script = stcm2l.Script(data)
    hits = [i for i in script.instructions if i.opcode == OPCODE]
    if len(hits) != 1 or len(hits[0].params) != 2:
        raise SystemExit('0_init.DAT: expected exactly one opcode %#x with 2 params' % OPCODE)
    off = hits[0].params[1][0]
    flag, nwords, one, length = struct.unpack_from('<4I', data, off)
    if one != 1 or length != nwords * 4:
        raise SystemExit('block at %#x is not a text block' % off)
    end = off + BLOCK_HEADER + length
    if end != len(data):
        raise SystemExit('block at %#x ends at %#x, not at end of file (%#x): refusing'
                         % (off, end, len(data)))
    if off < script.code_end:
        raise SystemExit('block at %#x is inside the script body: layout differs' % off)
    return off, flag, data[off + BLOCK_HEADER:end]


def rebuild(data, text):
    off, flag, payload = tail_block(data)
    raw = text.encode('utf-8')
    if len(raw) > MAX_BYTES:
        raise SystemExit('%r needs %d bytes, the name buffer holds %d' % (text, len(raw), MAX_BYTES))
    length = (len(raw) + 1 + 3) & ~3              # at least one NUL, padded to 4
    body = raw + b'\x00' * (length - len(raw))
    new = data[:off] + struct.pack('<4I', flag, length // 4, 1, length) + body
    return new, payload.split(b'\x00')[0].decode('utf-8')


def game_running():
    try:
        out = subprocess.run(['tasklist', '/FO', 'CSV', '/NH'], capture_output=True, text=True).stdout
    except OSError:
        return False
    return any(l.lower().startswith('"ryujinx') for l in out.splitlines())


def patch_save(path, old, new, backup_dir):
    """Rewrite name slot 1 of a SystemData0000.sav when it still holds the old default."""
    b = bytearray(open(path, 'rb').read())
    words = struct.unpack_from('<13I', b, 0)
    base, rec = words[8], words[10]
    if words[1] != len(b) or rec != 64 or base + 2 * rec > len(b):
        raise SystemExit('%s: unexpected header (size %#x, base %#x, record %d)'
                         % (path, words[1], base, rec))
    off = base + rec                              # slot 1
    cur = bytes(b[off:off + rec]).split(b'\x00')[0].decode('utf-8', 'replace')
    if cur == new:
        print('%s: slot 1 already %r' % (path, new))
        return
    if cur != old:
        print('%s: slot 1 is %r, not the old default %r: left alone' % (path, cur, old))
        return
    raw = new.encode('utf-8')
    if len(raw) >= rec:
        raise SystemExit('name too long for a 64-byte slot')
    print('%s: slot 1 %r -> %r' % (path, cur, new))
    if backup_dir is None:
        return                                    # dry run
    os.makedirs(backup_dir, exist_ok=True)
    tag = os.path.basename(os.path.dirname(os.path.dirname(os.path.abspath(path)))) + '_' + \
        os.path.basename(os.path.dirname(os.path.abspath(path)))
    bak = os.path.join(backup_dir, tag + '_' + os.path.basename(path))
    if not os.path.exists(bak):
        shutil.copy2(path, bak)
        print('  backup:', bak)
    b[off:off + rec] = raw + b'\x00' * (rec - len(raw))
    with open(path, 'wb') as fh:
        fh.write(b)
    print('  written')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument('story', nargs='?')
    ap.add_argument('--save', nargs='+', metavar='SAV')
    ap.add_argument('--name', default='Violette')
    ap.add_argument('--ascii', action='store_true')
    ap.add_argument('--out')
    ap.add_argument('--in-place', action='store_true')
    ap.add_argument('--backup-dir')
    ap.add_argument('--dry-run', action='store_true')
    a = ap.parse_args()

    text = a.name if a.ascii else fullwidth(a.name)
    if a.save:
        old, new = (fullwidth(a.name), a.name) if a.ascii else (a.name, text)
        if not a.dry_run and game_running():
            raise SystemExit('Ryujinx is running: close it first, it rewrites the save on exit')
        for p in a.save:
            patch_save(p, old, new, None if a.dry_run else a.backup_dir)
        return
    if not a.story:
        ap.error('give a STORY.cpk, or --save')
    c = cpk.CPK(a.story)
    row = next((r for _i, full, r in c.files() if full == ENTRY), None)
    if row is None:
        raise SystemExit('%s not found in %s' % (ENTRY, a.story))
    data = c.read(row)
    new, old = rebuild(data, text)
    print('%s: %r -> %r (%d -> %d bytes)' % (ENTRY, old, text, len(data), len(new)))
    if new == data:
        print('already in place, nothing to do')
        return
    stcm2l.Script(new)                            # still walks to EXPORT_DATA
    if a.dry_run or not (a.out or a.in_place):
        print('dry run, nothing written')
        return

    dst = a.out or os.path.join(tempfile.gettempdir(), 'STORY.default_name.cpk')
    c.repack(dst, {ENTRY: new})
    chk = cpk.CPK(dst)
    got = {full: r for _i, full, r in chk.files()}
    assert chk.read(got[ENTRY]) == new, 'written entry differs'
    old_files = {full: r for _i, full, r in c.files()}
    assert set(got) == set(old_files), 'entry list changed'
    for full, r in old_files.items():
        if full != ENTRY:
            assert hashlib.md5(c.read(r, decompress=False)).digest() == \
                hashlib.md5(chk.read(got[full], decompress=False)).digest(), full
    print('verified: only %s differs' % ENTRY)

    if a.in_place:
        if not a.backup_dir:
            raise SystemExit('--in-place needs --backup-dir')
        os.makedirs(a.backup_dir, exist_ok=True)
        bak = os.path.join(a.backup_dir, os.path.basename(a.story))
        if os.path.exists(bak):
            print('backup already there, kept:', bak)
        else:
            shutil.copy2(a.story, bak)
            print('backup:', bak)
        os.replace(dst, a.story)
        print('installed:', a.story)
    else:
        print('wrote', dst)


if __name__ == '__main__':
    main()
