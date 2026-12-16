"""Change the `#Scale[0.7]` tag in front of every dialogue line of the Reine des
Fleurs Vietnamese mod.

The mod's STORY.cpk holds the translated scripts, and almost every text block
starts with `#Scale[0.7]` (90,858 of them in 184 scripts; the JP scripts have
none). It shrinks the text *and* the line pitch to 0.7: on screen that is
23.1 against the JP game's 33 frame px per line, whatever font is installed -
the pitch was 23.1 with the cell-84 font and again with the cell-115 one. So
a bigger font can not make the text as big as the Japanese: this tag has to
change.

The new value must be as long as the old one (`0.9`, `1.0`, `1.2`), so the file
keeps its size, every offset in the CPK and every STCM2L pointer stays valid,
and nothing needs rebuilding. The mod writes STORY.cpk uncompressed, which is
what makes a plain byte search sufficient; the script refuses to go on if a tag
count read through the CPK differs from the count in the raw file, because that
would mean some entry is compressed and was not touched.

    python set_scale.py <STORY.cpk> --check            # count only
    python set_scale.py <STORY.cpk> --to 1.0           # swap the file for the new one
    python set_scale.py <STORY.cpk> --to 1.0 --in-place # overwrite it (emulator running)
    python set_scale.py <STORY.cpk> --to 1.0 --out X   # leave the input alone

The new file is written beside the target and checked first; nothing is replaced
unless the checks pass. If the target is held open (Ryujinx running) it can not be
swapped, so pass --in-place: the bytes are then written over the file, which is
safe because the size and every offset stay the same.
"""
import argparse
import os
import re
import sys

OLD = b'#Scale[0.7]'
VALUE = re.compile(r'^\d\.\d$')


def retag(data, to, old=OLD):
    """Return (new_data, count). `to` is the three-character scale, e.g. '1.0'."""
    if not VALUE.match(to):
        raise ValueError('scale must look like 0.9 or 1.2 (same length as 0.7), got %r' % to)
    new = ('#Scale[%s]' % to).encode('ascii')
    if len(new) != len(old):
        raise ValueError('replacement changes the length')
    n = data.count(old)
    out = data.replace(old, new)
    if len(out) != len(data):
        raise ValueError('length changed')
    return out, n


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('story', help="the mod's STORY.cpk")
    ap.add_argument('--to', default='1.0', help='new scale, three characters (default 1.0)')
    ap.add_argument('--check', action='store_true', help='count the tags and stop')
    ap.add_argument('--out', help='write here instead of replacing the input')
    ap.add_argument('--in-place', action='store_true',
                    help='overwrite the existing file instead of swapping it in '
                         '(needed while the emulator has it open)')
    a = ap.parse_args(argv)

    here = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, os.path.join(here, '..', '..', 'engines', 'otomate', 'tools'))
    import cpk

    data = open(a.story, 'rb').read()
    raw = data.count(OLD)
    c = cpk.CPK(a.story)
    via_cpk = sum(c.read(r).count(OLD) for _i, _full, r in c.files())
    print('%s: %d tags in the raw file, %d read through the CPK' % (a.story, raw, via_cpk))
    if raw != via_cpk:
        raise SystemExit('some entry is compressed: its tags were not counted; refusing')
    if a.check or raw == 0:
        return 0

    out, n = retag(data, a.to)
    dest = a.out or a.story
    tmp = dest + '.tmp'
    with open(tmp, 'wb') as fh:
        fh.write(out)
    try:
        # the written file must parse, hold no old tag and as many new ones
        chk = cpk.CPK(tmp)
        left = sum(chk.read(r).count(OLD) for _i, _full, r in chk.files())
        new = ('#Scale[%s]' % a.to).encode('ascii')
        got = sum(chk.read(r).count(new) for _i, _full, r in chk.files())
        if os.path.getsize(tmp) != len(data) or left or got < n:
            raise SystemExit('check failed: size %d vs %d, %d old tags left, %d new of %d'
                             % (os.path.getsize(tmp), len(data), left, got, n))
    except BaseException:
        os.remove(tmp)
        raise
    if a.in_place:
        try:
            with open(dest, 'r+b') as fh:
                fh.write(out)
        finally:
            os.remove(tmp)
        if open(dest, 'rb').read() != out:
            raise SystemExit('the file read back differs from what was written')
    else:
        try:
            os.replace(tmp, dest)
        except PermissionError:
            os.remove(tmp)
            raise SystemExit('%s is held open (is the game running?): close it, or use '
                             '--in-place' % dest)
    print('%d tags set to #Scale[%s] -> %s' % (n, a.to, dest))
    return 0


if __name__ == '__main__':
    sys.exit(main())
