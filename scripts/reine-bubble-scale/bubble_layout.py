#!/usr/bin/env python3
"""
bubble_layout.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
write the text of the A / B choice bubbles (the Ravir "timed choice" screen) across, not down.

    python bubble_layout.py <exefs/main> --check
    python bubble_layout.py <exefs/main> --out <main out>
    python bubble_layout.py <exefs/main> --install [--backup-dir DIR]
    python bubble_layout.py <exefs/main> --install --undo [--backup-dir DIR]

WHY THE LETTERS STAND ONE UNDER THE OTHER
    The bubble answer is not laid out by the dialogue engine but by the UI text engine
    (0xc0bf0 creates it from a 0x38-byte template, 0xc2df0 sets the string). Its field +0x24 is
    the layout mode: 1 and 2 are horizontal (right / centred), 3-5 are VERTICAL Japanese
    writing - the newline routine at 0xc1f80 tests `mode > 2` and then starts a new column to
    the left instead of a new line below, and every glyph advances downwards. The function that
    makes the bubble text (0x55c40.., name ADV_UI_RAVIR_SELECT_TEXT, template at 0x24ec70)
    sets the mode to 5 (vertical, centred on the egg) for the normal bubbles:

        0x55cf4  mov w8, #5        <- this one: 5 = vertical, centred
        0x55cf8  mov w9, #0xa      (colour of the text)
        ...
        0x55d10  mov w8, #2        (the other bubble kind already uses 2 = horizontal, centred)

    So Vietnamese "Gật đầu" came out as G / ậ / t / (space) / đ / ầ / u, taller than the egg,
    whatever the #Scale. The English fan TL changes no code here (its exe differs from the
    Japanese one only in 27 rodata bytes), so its bubbles stand vertical too.

WHAT THIS DOES
    Changes the 5 into 2 (one instruction, 4 bytes in .text): the answer is one horizontal
    line centred on the egg. The .text SHA-256 in the NSO header is rewritten as well
    (save_text.fix_nso_hashes), or the game would not start (ResultLoaderInvalidNso).
    Mode 2 has no vertical centring, so the line hangs from the point the vertical text was
    centred on; how it looks has to be checked in game, and the #Scale of each answer
    (bubble_scale.py) has to be tuned for a line instead of a column.

    --undo puts the 5 back. Refuses while Ryujinx runs: the exe is read only at start-up.
"""
import argparse
import importlib.util
import os
import shutil
import struct
import sys

here = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location(
    'save_text', os.path.join(here, '..', 'reine-save-text', 'save_text.py'))
save_text = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(save_text)

MODE_AT = 0x55cf4                       # .text address of `mov w8, #5`
VERTICAL = bytes.fromhex('a8008052')    # mov w8, #5
HORIZONTAL = bytes.fromhex('48008052')  # mov w8, #2
# the instructions around it, which must be there unchanged: this is the right function
CONTEXT = ((0x55cf8, bytes.fromhex('49018052')),    # mov w9, #0xa
           (0x55d10, bytes.fromhex('e8031f32')),    # mov w8, #2 (the other bubble kind)
           (0x55d14, bytes.fromhex('e90b0032')))    # mov w9, #7


def text_offset(data, addr):
    """File offset of .text address `addr` in an uncompressed NSO (or a raw .text dump)."""
    if data[:4] != save_text.NSO_MAGIC:
        return addr
    flags = struct.unpack_from('<I', data, 0x0C)[0]
    if flags & 1:
        raise ValueError('.text is compressed (flags %#x): not supported' % flags)
    foff, moff, size = struct.unpack_from('<3I', data, 0x10)
    if not moff <= addr < moff + size - 4:
        raise ValueError('%#x is outside .text' % addr)
    return foff + addr - moff


def set_mode(data, undo=False):
    """Return (new data, state); state is 'patched' or 'already'. Raises on unknown bytes."""
    for addr, want in CONTEXT:
        at = text_offset(data, addr)
        if data[at:at + 4] != want:
            raise ValueError('unexpected code at %#x (%s): not the exe this was made for'
                             % (addr, data[at:at + 4].hex()))
    old, new = (HORIZONTAL, VERTICAL) if undo else (VERTICAL, HORIZONTAL)
    at = text_offset(data, MODE_AT)
    have = data[at:at + 4]
    if have == new:
        return data, 'already'
    if have != old:
        raise ValueError('unexpected code at %#x (%s)' % (MODE_AT, have.hex()))
    out = bytearray(data)
    out[at:at + 4] = new
    return bytes(out), 'patched'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[2])
    ap.add_argument('path', help='exefs/main')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--out')
    ap.add_argument('--install', action='store_true')
    ap.add_argument('--undo', action='store_true', help='back to vertical (the original)')
    ap.add_argument('--backup-dir')
    a = ap.parse_args(argv)

    data = open(a.path, 'rb').read()
    new, state = set_mode(data, a.undo)
    new, stale = save_text.fix_nso_hashes(new)
    if state == 'already' and stale:
        state = 'hash of %s is stale (the game would not start)' % ', '.join(stale)
        todo = True
    else:
        todo = state == 'patched'
    print('%s: %s' % (a.path, 'needs patching' if (a.check and state == 'patched') else state))
    if a.check or not todo:
        return 0
    if a.out:
        with open(a.out, 'wb') as fh:
            fh.write(new)
        print('written ->', a.out)
    elif a.install:
        if save_text.ryujinx_running():
            raise SystemExit('Ryujinx is running: close it first')
        if a.backup_dir:
            os.makedirs(a.backup_dir, exist_ok=True)
            dst = os.path.join(a.backup_dir, 'main.before-bubble-layout')
            if not os.path.exists(dst):
                shutil.copyfile(a.path, dst)
                print('backup ->', dst)
        if open(a.path, 'rb').read() != data:
            raise SystemExit('the exe changed while this ran; run again')
        with open(a.path, 'wb') as fh:
            fh.write(new)
        back = open(a.path, 'rb').read()
        if back != new or save_text.fix_nso_hashes(back)[1]:
            raise SystemExit('read-back differs')
        print('installed')
    else:
        raise SystemExit('pass --out FILE or --install')
    return 0


if __name__ == '__main__':
    sys.exit(main())
