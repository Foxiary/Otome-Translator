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
    python set_scale.py <STORY.cpk> --strip --in-place # drop the leading #Scale[1.0] altogether

--strip (after the tags are at 1.0, the engine's own size): the Save / Load slot prints the
speaker name of the last line raw, so "#Scale[1.0]Violette" showed up in it. A tag at the very
start of a text block is cut off and the text moved left over it, NUL-filled to the old length,
so the block keeps its size and nothing else moves (the same trick as reine-save-text). A line
that starts without a tag draws at 1.0, like the JP script; the 18 tags that follow another one
(`#Scale[1.0]#Scale[1.5]...`, from the JP script) are kept and still win. Every STCM2L block is
read back before and after and must differ by exactly the cut tag.

The new file is written beside the target and checked first; nothing is replaced
unless the checks pass. If the target is held open (Ryujinx running) it can not be
swapped, so pass --in-place: the bytes are then written over the file, which is
safe because the size and every offset stay the same.
"""
import argparse
import os
import re
import struct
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


def strip(data, value='1.0'):
    """Return (new_data, count): every `#Scale[<value>]` run at the start of a NUL-delimited
    text block is cut off, the rest of the text moves left and the gap is NUL-filled, so the
    length is unchanged."""
    if not VALUE.match(value):
        raise ValueError('scale must look like 1.0, got %r' % value)
    tag = ('#Scale[%s]' % value).encode('ascii')
    rx = re.compile(rb'(?<=\x00)((?:' + re.escape(tag) + rb')+)([^\x00]*)')
    count = 0

    def cut(m):
        nonlocal count
        count += len(m.group(1)) // len(tag)
        return m.group(2) + b'\x00' * len(m.group(1))

    out = rx.sub(cut, data)
    if len(out) != len(data):
        raise ValueError('length changed')
    return out, count


def check_strip(cpkfile_old, cpkfile_new, value='1.0'):
    """Compare every entry of the old and the new CPK. An entry that differs must be exactly the
    strip of the old one, and every cut tag must sit at the start of a real STCM2L data block
    (header `nwords, 1, length` with length = 4 * nwords right before it) that still holds the
    text: the text without its tag, then NULs up to the block's own length. A script must also
    walk to the end as before, with the same number of instructions. Returns the number of
    blocks that lost a tag."""
    import stcm2l
    tag = ('#Scale[%s]' % value).encode('ascii')
    rx = re.compile(rb'(?<=\x00)((?:' + re.escape(tag) + rb')+)([^\x00]*)')
    old_rows = {full: r for _i, full, r in cpkfile_old.files()}
    new_rows = {full: r for _i, full, r in cpkfile_new.files()}
    if old_rows.keys() != new_rows.keys():
        raise SystemExit('check failed: the entry list differs')
    changed = 0
    for full, r in old_rows.items():
        a, b = cpkfile_old.read(r), cpkfile_new.read(new_rows[full])
        if a == b:
            continue
        if strip(a, value)[0] != b:
            raise SystemExit('check failed: %s differs by more than the cut tags' % full)
        for m in rx.finditer(a):
            at = m.start()
            if at < 12:
                raise SystemExit('check failed: %s: tag at %#x has no block header' % (full, at))
            nwords, one, length = struct.unpack_from('<3I', a, at - 12)
            tagged = len(m.group(1)) + len(m.group(2))
            if one != 1 or length != nwords * 4 or tagged + 1 > length:
                raise SystemExit('check failed: %s: no block of its own at %#x (%d, %d, %d)'
                                 % (full, at, nwords, one, length))
            want = m.group(2) + b'\x00' * (length - len(m.group(2)))
            if b[at:at + length] != want or b[at - 12:at] != a[at - 12:at]:
                raise SystemExit('check failed: %s: block at %#x does not hold the bare text' % (full, at))
            changed += 1
        if full.startswith('SCRIPT/') and full.endswith('.DAT'):
            sa, sb = stcm2l.Script(a), stcm2l.Script(b)
            if not (sa.landed and sb.landed) or len(sa.instructions) != len(sb.instructions):
                raise SystemExit('check failed: %s no longer walks like the original' % full)
    return changed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('story', help="the mod's STORY.cpk")
    ap.add_argument('--to', default='1.0', help='new scale, three characters (default 1.0)')
    ap.add_argument('--strip', action='store_true',
                    help='cut the leading #Scale[--to] tags off instead of changing them')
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
    if a.strip:
        return main_strip(a, data, cpk)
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


def main_strip(a, data, cpk):
    new, n = strip(data, a.to)
    c = cpk.CPK(a.story)
    lead = sum(strip(c.read(r), a.to)[1] for _i, _full, r in c.files())
    print('%s: %d leading #Scale[%s] tags (%d read through the CPK)'
          % (a.story, n, a.to, lead))
    if n != lead:
        raise SystemExit('some entry is compressed: its tags were not counted; refusing')
    if a.check or n == 0:
        return 0
    dest = a.out or a.story
    tmp = dest + '.tmp'
    with open(tmp, 'wb') as fh:
        fh.write(new)
    try:
        changed = check_strip(c, cpk.CPK(tmp), a.to)
        if os.path.getsize(tmp) != len(data) or changed == 0:
            raise SystemExit('check failed: size %d vs %d, %d blocks changed'
                             % (os.path.getsize(tmp), len(data), changed))
    except BaseException:
        os.remove(tmp)
        raise
    print('read back: %d script blocks lost their tag, every block kept its place and size' % changed)
    if a.in_place:
        try:
            with open(dest, 'r+b') as fh:
                fh.write(new)
        finally:
            os.remove(tmp)
        if open(dest, 'rb').read() != new:
            raise SystemExit('the file read back differs from what was written')
    else:
        try:
            os.replace(tmp, dest)
        except PermissionError:
            os.remove(tmp)
            raise SystemExit('%s is held open (is the game running?): close it, or use '
                             '--in-place' % dest)
    print('%d #Scale[%s] tags cut -> %s' % (n, a.to, dest))
    return 0


if __name__ == '__main__':
    sys.exit(main())
