#!/usr/bin/env python3
"""
bubble_scale.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
size the text of the A / B choice bubbles (the Ravir "timed choice" screen) to its length.

    python bubble_scale.py <STORY.cpk> --check
    python bubble_scale.py <STORY.cpk> --in-place [--backup-dir DIR]
    python bubble_scale.py <STORY.cpk> --check --floor 0.4 --max-lines 4 --margin 5 [--system SYSTEM.cpk]

THE PROBLEM
    The two egg-shaped bubbles were made for Japanese: 2-4 characters written in a column. The
    exe lays the answer out in VERTICAL writing (layout mode 5), so every Latin letter and every
    space took a row and a Vietnamese answer stood taller than the egg at any #Scale.
    bubble_layout.py switches the exe to horizontal, centred text (mode 2). The engine never wraps
    a line by itself: it breaks only at a line feed (LF, CR LF, a literal \n or #n).

WHAT THIS DOES
    Gives each answer line breaks and a `#Scale` so that every line stays in the white of the egg,
    clear of its ring, badge and curls. A space is turned into a LF (same length, nothing moves).
    Widths are the advances of WINDOW/FONT/advfont.ffu read from the SYSTEM.cpk next to STORY.cpk
    (of the stored text, i.e. the mod's pseudo code points, which is what the font holds).

    The egg, from in-game screenshots (Ryujinx window, 1774 px for the 1280 px screen):
      * a line is the 115-unit font cell tall, 60 px at #Scale[1.0]; 0.522 px per unit;
      * the block of lines is centred on row 389 whatever the number of lines, each line centred
        across ("Điều\ntra" at 1.0 and "Cảm\nkích" at 0.9 were photographed to check this);
      * FREE holds the free half-width, row by row: +-57 px under the A / B badge, +-112 px at
        rows 390-416, then the two curls leave a channel of +-55 px from row 418; the egg ends at
        508. A line needs half its width + MARGIN at every row it covers (accent to foot, and the
        part below the baseline for g, p, q, y and the dot under a letter).
    Every way of breaking at the spaces, up to MAX_LINES lines, is tried; the largest scale wins,
    but fewer lines are kept when they lose only 0.1 ("Cảm kích" stays one line at 0.9). An answer
    that does not fit even at FLOOR keeps one line at FLOOR and is noted.

    A block that has the tag gets it rewritten; one whose tag was cut off by
    `reine-font/set_scale.py --strip` gets it back in front of the text (the strip left the 11
    bytes it freed as NULs at the end of the block, so the tag always fits); at 1.0 the tag is
    taken off. The block keeps its length, so nothing moves.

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
FLOOR = 0.4         # never smaller than this
MAX_LINES = 4
MAX_CHARS = 18      # a longer answer is not a bubble answer (969.DAT quotes)
FONT = 'WINDOW/FONT/advfont.ffu'
UNKNOWN = 50        # advance assumed for a character the font has no glyph for
TAG = re.compile(rb'^#Scale\[(\d\.\d)\]')

# --- the egg, measured on in-game screenshots (Ryujinx window: the 1280x720 screen is 1774 px
# wide, so 1 px here = 0.72 screen px; every number below is in those window px) ------------
PX = 60.0 / 115     # px per advfont unit at #Scale[1.0]: a line is the 115-unit font cell, 60 px
Y_CENTER = 389      # the block of lines is centred on this row, whatever the number of lines
INK_TOP = 0.15      # of a line: room above the highest accent
BASELINE = 0.75     # of a line: where the baseline sits
DESCENT = 0.20      # of a line: below the baseline for g, p, q, y and the dot under ạ ệ ọ ...
MARGIN = 5          # px kept free between a letter and the pattern
TOP = 274           # the A / B badge ends above this row
FREE_FROM = 274     # FREE[i] = free half-width (px from the egg's centre line) at row
FREE_STEP = 2       #   FREE_FROM + i * FREE_STEP: white of the egg, up to its coloured ring
FREE = (            #   and, from row 418, the two curls
    57, 58, 60, 62, 64, 65, 67, 68, 70, 71, 73, 75, 76, 77, 79, 80, 82, 83, 84, 85, 86, 87,
    88, 90, 91, 92, 92, 94, 94, 95, 96, 97, 98, 98, 99, 100, 101, 102, 102, 103, 103, 104, 104,
    105, 106, 106, 106, 108, 108, 108, 108, 109, 110, 110, 110, 110, 110, 111, 111, 111, 111,
    112, 112, 112, 112, 112, 112, 112, 112, 112, 112, 112,                      # rows 274-416
    64, 62, 60, 57, 57, 56, 56, 55, 55, 55, 55, 55, 55, 56, 56, 56, 57, 58, 58, 60, 62, 64,
    66, 68, 69, 59, 57, 56, 56, 56, 56, 57,                                    # 418-480 curls
    67, 71, 81, 81, 81, 80, 79, 76, 74, 72, 70, 68, 65, 59)                    # 482-508 bottom
BOTTOM = FREE_FROM + FREE_STEP * (len(FREE) - 1)


def real(text):
    return ''.join(PSEUDO.get(ch, ch) for ch in text)


def free_at(y):
    """Free half-width (px) at window row `y`; 0 outside the measured rows."""
    if y < FREE_FROM or y > BOTTOM:
        return 0
    i = (y - FREE_FROM) // FREE_STEP
    nxt = FREE[i + 1] if i + 1 < len(FREE) else 0
    return FREE[i] if (y - FREE_FROM) % FREE_STEP == 0 else min(FREE[i], nxt)


def has_descent(text):
    """True if a letter of `text` (real letters) reaches below the baseline."""
    import unicodedata
    return any(ch in 'gjpqyQ,;' or '̣' in unicodedata.normalize('NFD', ch) for ch in text)


def fits(lines, scale, margin=MARGIN):
    """True if the lines [(width in advfont units, descends?)] drawn at `scale` stay inside the
    white of the egg: each line centred, the block centred on Y_CENTER."""
    p = 115 * scale                                      # one line, in font units
    top = -len(lines) * p / 2
    for k, (units, desc) in enumerate(lines):
        cell = top + k * p
        y0 = Y_CENTER + (cell + INK_TOP * p) * PX
        y1 = Y_CENTER + (cell + (BASELINE + (DESCENT if desc else 0.02)) * p) * PX
        if y0 < TOP or y1 > BOTTOM:
            return False
        need = units * scale * PX / 2 + margin
        for y in range(int(y0), int(y1 + 0.999) + 1):
            if need > free_at(y):
                return False
    return True


def best_scale(lines, floor=FLOOR, margin=MARGIN):
    """The largest scale 1.0, 0.9, ... >= floor at which `lines` fit, or None."""
    s = 10
    while s >= int(round(floor * 10)):
        if fits(lines, s / 10.0, margin):
            return s / 10.0
        s -= 1
    return None


def layout(stored, measure, floor=FLOOR, max_lines=MAX_LINES, margin=MARGIN):
    """(scale, text) for one answer: the stored text (pseudo code points, no tag) with some of its
    spaces turned into line feeds, and the largest scale at which every line fits. A split that
    only gains 0.1 over fewer lines is not taken. (None, stored) if nothing fits at `floor`."""
    import itertools
    flat = stored.replace('\n', ' ')
    gaps = [i for i, ch in enumerate(flat)
            if ch == ' ' and flat[:i].strip() and flat[i + 1:].strip() and flat[i - 1] != ' ']
    options = []
    for n in range(0, min(max_lines - 1, len(gaps)) + 1):
        for cut in itertools.combinations(gaps, n):
            text = ''.join('\n' if i in cut else ch for i, ch in enumerate(flat))
            lines = [(measure(ln), has_descent(real(ln))) for ln in text.split('\n')]
            s = best_scale(lines, floor, margin)
            if s is not None:
                options.append((s, n, max(u for u, _d in lines), text))
    if not options:
        return None, flat
    top = max(o[0] for o in options)
    near = [o for o in options if o[0] >= top - 0.1 - 1e-9]
    s, _n, _w, text = min(near, key=lambda o: (o[1], -o[0], o[2]))
    return s, text


def font_measure(system_cpk):
    """A function: stored text (the mod's pseudo code points, no tags) -> width in advfont units.
    Read from the font the mod installs, so a rebuilt font is measured as it is."""
    import cpk
    import ffu
    c = cpk.CPK(system_cpk)
    rows = {full: r for _i, full, r in c.files()}
    if FONT not in rows:
        raise SystemExit('%s has no %s' % (system_cpk, FONT))
    font = ffu.FFU(c.read(rows[FONT]))

    def measure(text):
        units = 0
        for ch in text:
            gi = font.index(ch)
            units += font.raw[font.off_gtab + gi * 8] if gi is not None else UNKNOWN
        return units
    return measure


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


def plan_script(data, measure, floor=FLOOR, max_chars=MAX_CHARS, max_lines=MAX_LINES,
                margin=MARGIN):
    """([(payload offset, old payload, new payload, old scale, new scale, text, lines)], skipped)
    for one script. A payload is the whole block, NUL-padded to its length. `measure` gives the
    width of the stored text (font_measure)."""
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
        want, text = layout(body_raw.decode('utf-8'), measure, floor, max_lines, margin)
        if want is None:
            want = floor
            skipped.append((ins.off, 'does not fit even at %.1f on %d lines, one line at %.1f: %r'
                            % (floor, max_lines, floor, body)))
        old = float(m.group(1)) if m else 1.0
        # no tag at 1.0: that is the engine's own size, and it keeps the block as it was made;
        # a line feed takes the place of a space, so the length never changes
        new = (b'' if want == 1.0 else ('#Scale[%.1f]' % want).encode('ascii')) + text.encode('utf-8')
        if new == raw:
            continue
        if len(new) + 1 > length:
            skipped.append((ins.off, 'no room for the tag (%d bytes, block holds %d): %r'
                            % (len(new), length - 1, body)))
            continue
        old_payload = data[at:at + length]
        edits.append((at, old_payload, new + b'\x00' * (length - len(new)), old, want,
                      real(text), text.count('\n') + 1))
    return edits, skipped


def plan(cpkfile, measure, floor=FLOOR, max_chars=MAX_CHARS, max_lines=MAX_LINES, margin=MARGIN):
    """(writes, skipped): writes is [(file offset, old payload, new payload, old scale, new scale,
    text, lines, entry)]."""
    writes, skipped = [], []
    for _i, full, r in cpkfile.files():
        if not (full.startswith('SCRIPT/') and full.endswith('.DAT')):
            continue
        if r['FileSize'] != r['ExtractSize']:
            raise SystemExit('%s is stored compressed; this tool only edits plain entries' % full)
        data = cpkfile.read(r)
        edits, sk = plan_script(data, measure, floor, max_chars, max_lines, margin)
        base = cpkfile.base + r['FileOffset']
        for off, old_payload, new_payload, old, ns, body, lines in edits:
            writes.append((base + off, old_payload, new_payload, old, ns, body, lines, full))
        skipped += [(full, off, why) for off, why in sk]
    return writes, skipped


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('path', help='STORY.cpk')
    ap.add_argument('--system', help='SYSTEM.cpk with the font (default: next to STORY.cpk)')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--in-place', action='store_true')
    ap.add_argument('--backup-dir')
    ap.add_argument('--floor', type=float, default=FLOOR, help='smallest scale (%s)' % FLOOR)
    ap.add_argument('--max-lines', type=int, default=MAX_LINES, help='(%s)' % MAX_LINES)
    ap.add_argument('--margin', type=float, default=MARGIN,
                    help='px kept free next to the pattern (%s)' % MARGIN)
    ap.add_argument('--max-chars', type=int, default=MAX_CHARS)
    a = ap.parse_args(argv)

    import cpk
    system = a.system or os.path.join(os.path.dirname(os.path.abspath(a.path)), 'SYSTEM.cpk')
    measure = font_measure(system)
    c = cpk.CPK(a.path)
    opts = (a.floor, a.max_chars, a.max_lines, a.margin)
    writes, skipped = plan(c, measure, *opts)
    seen = {}
    for _at, _op, _np, old, new, body, lines, _full in writes:
        seen.setdefault(body, (old, new, lines, 0))
        o, n, li, k = seen[body]
        seen[body] = (o, n, li, k + 1)
    if a.check:
        for body, (old, new, lines, k) in sorted(seen.items(), key=lambda x: (x[1][2], -x[1][1], x[0])):
            print('  %d line%s  %.1f -> %.1f  x%-2d %s' % (lines, ' ' if lines == 1 else 's', old, new,
                                                          k, body.replace('\n', ' / ')))
    for full, off, why in skipped:
        print('  note %s %#x: %s' % (full, off, why))
    print('%d bubble answers to resize (%d distinct), %d notes' % (len(writes), len(seen), len(skipped)))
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
        for at, old_payload, new_payload, _o, _n, _body, _lines, _full in writes:
            fh.seek(at)
            if fh.read(len(old_payload)) != old_payload:
                raise SystemExit('the file changed while this ran; run again')
            fh.seek(at)
            fh.write(new_payload)
    if os.path.getsize(a.path) != size:
        raise SystemExit('size changed?!')
    w2, _s2 = plan(cpk.CPK(a.path), measure, *opts)
    if w2:
        raise SystemExit('read-back check failed: %d answers still need a change' % len(w2))
    print('%d answers resized, read back clean' % len(writes))
    return 0


if __name__ == '__main__':
    sys.exit(main())
