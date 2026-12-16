#!/usr/bin/env python3
"""
bubble_scale.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
size the text of the A / B choice bubbles (the Ravir "timed choice" screen) to its length.

    python bubble_scale.py <STORY.cpk> --check
    python bubble_scale.py <STORY.cpk> --in-place [--backup-dir DIR]
    python bubble_scale.py <STORY.cpk> --check --rows 6.0 --floor 0.5

THE PROBLEM
    The two egg-shaped bubbles were drawn for Japanese: 2-4 characters, written one under the
    other. The layout wraps by width and the box is about one character wide, so EVERY Latin
    letter (and every space) gets a row of its own; the row pitch is proportional to the text
    scale. Photographed on a Switch at #Scale[1.0], "Chấp nhận?" (10 rows, pitch ~28 px) was 290 px
    tall in an egg with room for ~6 rows: the first two letters hid under the A / B badge and the
    "?" hung out of the bottom. The 2023 mod put #Scale[0.7] on every block, which kept most
    answers inside; the global change to 1.0 (reine-font/set_scale.py) made them overflow.

WHAT THIS DOES
    Sets the leading `#Scale[x.y]` tag of each bubble choice to the largest size at which `rows`
    rows of the string still fit. A block that has the tag only gets its digits rewritten; one whose
    tag was cut off by `reine-font/set_scale.py --strip` gets it back in front of the text (the
    strip left the 11 bytes it freed as NULs at the end of the block, so the tag always fits). The
    block keeps its length, so nothing moves:

        scale = clamp( floor_to_0.1( ROWS / characters ), FLOOR, 1.0 )     ROWS = 6.4, FLOOR = 0.5

        characters:  <=6    7    8    9    10   11+
        scale:       1.0   0.9  0.8  0.7  0.6   0.5

    One character = one row, spaces included, which is the worst case the photo shows; a
    narrower text at a small scale may pair letters in a row, so this errs on the big side of
    "fits". It is a model fitted to one photo, NOT confirmed in game: tune --rows / --floor.

WHICH CALLS
    The choice call (opcode 0x17e48 in every script that has A/B bubbles; 278 calls in 49
    scripts) has four parameters: the key (1 = B, 2 = A), the text, a flag, a `sureN` label.
    The other choice call shapes (0x17e98 in 282.DAT, with 30-39 character answers) are a
    different window and are left alone, and so is any answer longer than --max-chars (18;
    the quoted lines of 969.DAT). A text block shared with another instruction is never edited.

STORY.cpk is written uncompressed by the mod, so --in-place may run while Ryujinx holds the file
open (sizes never change). Re-running changes nothing.
"""
import argparse
import os
import re
import shutil
import struct
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', '..', 'engines', 'otomate', 'tools'))
sys.path.insert(0, os.path.join(here, '..', 'reine-font'))

from vn_alias import PSEUDO  # noqa: E402

BUBBLE_CALL = 0x17e48
ROWS = 6.4          # rows of text that fit an egg at scale 1.0
FLOOR = 0.5         # never smaller than this
MAX_CHARS = 18      # a longer answer is not a bubble answer (969.DAT quotes)
TAG = re.compile(rb'^#Scale\[(\d\.\d)\]')


def real(text):
    return ''.join(PSEUDO.get(ch, ch) for ch in text)


def tier(chars, rows=ROWS, floor=FLOOR):
    """The scale (one decimal) for an answer of `chars` characters."""
    if chars <= 0:
        return 1.0
    s = int(rows / chars * 10 + 1e-9) / 10.0
    return round(min(1.0, max(floor, s)), 1)


def block_at(data, addr):
    """(payload offset, length, whole payload, payload up to the NUL) of the STCM2L block whose
    header is at `addr`, or None."""
    if addr < 16 or addr + 16 > len(data):
        return None
    _flag, _nw, one, length = struct.unpack_from('<4I', data, addr)
    if one != 1 or not 0 < length <= 2000 or addr + 16 + length > len(data):
        return None
    full = data[addr + 16:addr + 16 + length]
    return addr + 16, length, full, full.split(b'\x00')[0]


def plan_script(data, rows=ROWS, floor=FLOOR, max_chars=MAX_CHARS):
    """([(payload offset, old payload, new payload, old scale, new scale, text)], skipped) for
    one script. A payload is the whole block, NUL-padded to its length."""
    import stcm2l
    scr = stcm2l.Script(data)
    refs = {}                               # block header address -> number of params using it
    for ins in scr.instructions:
        for value, jump, _tag in ins.params:
            if jump == 0x40000000:
                refs[value] = refs.get(value, 0) + 1
    edits, skipped = [], []
    for ins in scr.instructions:
        if ins.global_call != 1 or ins.opcode != BUBBLE_CALL or len(ins.params) != 4:
            continue
        label = block_at(data, ins.params[3][0]) if ins.params[3][1] == 0x40000000 else None
        if not label or not re.match(rb'sure\d*$', label[3]):
            continue
        blk = block_at(data, ins.params[1][0]) if ins.params[1][1] == 0x40000000 else None
        if blk is None:
            skipped.append((ins.off, 'no text block'))
            continue
        at, length, _full, raw = blk
        m = TAG.match(raw)
        if refs.get(ins.params[1][0], 0) != 1:
            skipped.append((ins.off, 'block shared with another instruction'))
            continue
        try:
            text = raw.decode('utf-8')
        except UnicodeDecodeError:
            skipped.append((ins.off, 'not UTF-8'))
            continue
        body_raw = raw[len(b'#Scale[1.0]'):] if m else raw
        body = real(body_raw.decode('utf-8'))
        if '#' in body:
            skipped.append((ins.off, 'carries other tags: %r' % body))
            continue
        if len(body) > max_chars:
            skipped.append((ins.off, 'too long for a bubble (%d): %r' % (len(body), body)))
            continue
        want = tier(len(body), rows, floor)
        old = float(m.group(1)) if m else 1.0
        if abs(want - old) < 1e-9:
            continue
        new = ('#Scale[%.1f]' % want).encode('ascii') + body_raw
        if len(new) + 1 > length:
            skipped.append((ins.off, 'no room for the tag (%d bytes, block holds %d): %r'
                            % (len(new), length - 1, body)))
            continue
        old_payload = data[at:at + length]
        edits.append((at, old_payload, new + b'\x00' * (length - len(new)), old, want, body))
    return edits, skipped


def plan(cpkfile, rows=ROWS, floor=FLOOR, max_chars=MAX_CHARS):
    """(writes, skipped): writes is [(file offset, old payload, new payload, old scale, new scale,
    text, entry)]."""
    writes, skipped = [], []
    for _i, full, r in cpkfile.files():
        if not (full.startswith('SCRIPT/') and full.endswith('.DAT')):
            continue
        if r['FileSize'] != r['ExtractSize']:
            raise SystemExit('%s is stored compressed; this tool only edits plain entries' % full)
        data = cpkfile.read(r)
        edits, sk = plan_script(data, rows, floor, max_chars)
        base = cpkfile.base + r['FileOffset']
        for off, old_payload, new_payload, old, ns, body in edits:
            writes.append((base + off, old_payload, new_payload, old, ns, body, full))
        skipped += [(full, off, why) for off, why in sk]
    return writes, skipped


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('path', help='STORY.cpk')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--in-place', action='store_true')
    ap.add_argument('--backup-dir')
    ap.add_argument('--rows', type=float, default=ROWS, help='rows that fit at scale 1.0 (%s)' % ROWS)
    ap.add_argument('--floor', type=float, default=FLOOR, help='smallest scale (%s)' % FLOOR)
    ap.add_argument('--max-chars', type=int, default=MAX_CHARS)
    a = ap.parse_args(argv)

    import cpk
    c = cpk.CPK(a.path)
    writes, skipped = plan(c, a.rows, a.floor, a.max_chars)
    seen = {}
    for _at, _op, _np, old, new, body, _full in writes:
        seen.setdefault(body, (old, new, 0))
        o, n, k = seen[body]
        seen[body] = (o, n, k + 1)
    if a.check:
        for body, (old, new, k) in sorted(seen.items(), key=lambda x: (len(x[0]), x[0])):
            print('  %2d  %.1f -> %.1f  x%-2d %s' % (len(body), old, new, k, body))
    for full, off, why in skipped:
        print('  skipped %s %#x: %s' % (full, off, why))
    print('%d bubble answers to resize (%d distinct), %d skipped' % (len(writes), len(seen), len(skipped)))
    if a.check or not writes:
        return 0
    if not a.in_place:
        raise SystemExit('pass --in-place (the file is edited without changing its size)')
    if a.backup_dir:
        os.makedirs(a.backup_dir, exist_ok=True)
        dst = os.path.join(a.backup_dir, 'STORY.before-bubble-scale.cpk')
        if not os.path.exists(dst):
            shutil.copyfile(a.path, dst)
            print('backup ->', dst)
    size = os.path.getsize(a.path)
    with open(a.path, 'r+b') as fh:
        for at, old_payload, new_payload, _o, _n, _body, _full in writes:
            fh.seek(at)
            if fh.read(len(old_payload)) != old_payload:
                raise SystemExit('the file changed while this ran; run again')
            fh.seek(at)
            fh.write(new_payload)
    if os.path.getsize(a.path) != size:
        raise SystemExit('size changed?!')
    w2, _s2 = plan(cpk.CPK(a.path), a.rows, a.floor, a.max_chars)
    if w2:
        raise SystemExit('read-back check failed: %d answers still need a change' % len(w2))
    print('%d answers resized, read back clean' % len(writes))
    return 0


if __name__ == '__main__':
    sys.exit(main())
