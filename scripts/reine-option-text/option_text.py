#!/usr/bin/env python3
"""
option_text.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
trim the Option screen labels the 2023 patch padded with extra words.

    python option_text.py <SYSTEM.cpk of the mod> <new SYSTEM.cpk>
    python option_text.py <SYSTEM.cpk of the mod> <new SYSTEM.cpk> --install [--backup-dir DIR]

Only DATABASE/strOption.gstr is touched, nothing else in the cpk:

    IDS_OPTION_SKIP_ALL        "強制  Buộc skip hết"                  -> "Buộc skip hết"
    IDS_OPTION_SOUND_TEXT_BGM  "ＢＧＭ Back ground music - Nhạc nền"  -> "Nhạc nền"
    IDS_OPTION_KEY_CONFIG_SKIP_TYPE
                               "Hoán đổi chế độ đã đọc/buộc skip"     -> "Hoán đổi đã đọc/buộc skip"
    IDS_OPTION_RET             "Quyết định"                           -> "OK"
    12 ON/OFF labels          "ＯＮ Bật" / "ＯＦＦ Tắt"              -> "ＯＮ" / "ＯＦＦ"
                               "ＯＮ　　 ＯＦＦ    Bật    Tắt"       -> "ＯＮ　　 ＯＦＦ"

The first one drew the Japanese word 強制 in front of the Vietnamese label; the second was so long
that it ran over the volume slider (the label column ends where "Nhỏ" begins). The third was the
longest label of the button-config screen: it ran into the "Nút ZL" column beside it, so "chế độ" is
dropped. On the main Option menu the "Quyết định" / "Cancel" pair sit on one row and the butterfly
cursor, drawn in front of "Cancel", covered the end of "Quyết định"; "OK" is short enough to clear it
(its help line IDS_OPTION_RET_HELP is untouched). The ON/OFF choices
(Option, skip flags, love gauge, face icon, voice) carried a Vietnamese gloss after each word, which
was wanted gone: ON / OFF alone read fine. The two voice-list strings lay both words out in one
string, so only their tail is cut and the gap between ＯＮ and ＯＦＦ stays as it was.

The mod writes its accented letters as stand-in code points (see scripts/reine-font/vn_alias.py),
so nothing here is retyped: each label is cut with a pattern and whatever is kept stays byte for
byte. Idempotent: a label that no longer matches is left as it is. The pool is rebuilt by
gbnl.GBNL.build(), which is first checked to reproduce the stock file bit for bit.

--install copies the result over <SYSTEM.cpk of the mod> after saving the old one in --backup-dir
(default C:/Otome/_backup_reine_option_text). It refuses while Ryujinx is running.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', 'engines', 'otomate', 'tools'))
import cpk as _cpk                                   # noqa: E402
import gbnl                                          # noqa: E402

TARGET = 'DATABASE/strOption.gstr'

ON_OFF = re.compile(r'^(ＯＮ|ＯＦＦ)\s+\S+\s*$')                    # "ＯＮ Bật"  -> "ＯＮ"
ON_OFF_PAIR = re.compile(r'^(ＯＮ\s+ＯＦＦ)\s+\S+\s+\S+\s*$')       # "ＯＮ　　 ＯＦＦ  Bật  Tắt"

# (record id, pattern, replacement for the first match)
FIXES = [
    ('IDS_OPTION_SKIP_ALL',       re.compile(r'^強制\s*'), ''),
    ('IDS_OPTION_SOUND_TEXT_BGM', re.compile(r'^ＢＧＭ\s+Back ground music\s*-\s*', re.I), ''),
    # "Hoán đổi chế độ đã đọc/buộc skip" -> "Hoán đổi đã đọc/buộc skip": 7 words, drop words 3-4
    ('IDS_OPTION_KEY_CONFIG_SKIP_TYPE', re.compile(r'^(\S+ \S+ )\S+ \S+ (\S+ \S+ skip)$'), r'\1\2'),
    # "Quyết định" (two words) -> "OK": the cursor, drawn in front of "Cancel", sat on top of its last letters
    ('IDS_OPTION_RET',            re.compile(r'^\S+ \S+$'), 'OK'),
] +[(i, ON_OFF, r'\1') for i in (
    'IDS_OPTION_ON', 'IDS_OPTION_OFF',
    'IDS_OPTION_SKIP_FLAG_ON', 'IDS_OPTION_SKIP_FLAG_OFF',
    'IDS_OPTION_LOVE_ON', 'IDS_OPTION_LOVE_OFF',
    'IDS_OPTION_FACE_ON', 'IDS_OPTION_FACE_OFF',
    'IDS_OPTION_VOICE_ITEM_ON', 'IDS_OPTION_VOICE_ITEM_OFF',
)] + [(i, ON_OFF_PAIR, r'\1') for i in (
    'IDS_OPTION_VOICE_ITEM', 'IDS_OPTION_VOICE_EACH_ITEM',
)]


def fix_strings(g):
    """{old text: new text} for the labels in FIXES that still carry the extra words."""
    records = [g.record(r) for r in range(g.n)]
    fixed_ids = {i for i, _rx, _s in FIXES}
    missing = fixed_ids - {ident for ident, _t in records}
    if missing:
        raise SystemExit('record(s) not found: %s' % sorted(missing))

    repl = {}
    for ident, text in records:
        for want, rx, sub in FIXES:
            if ident != want:
                continue
            new, n = rx.subn(sub, text, count=1)
            if not n:
                print('  %-34s already clean (%r)' % (ident, text))
                continue
            if not new:
                raise SystemExit('%s: nothing would be left of %r' % (ident, text))
            # the pool keeps one copy of equal strings: every cell that shares it changes too
            users = {i for i, t in records if t == text}
            if users - fixed_ids:
                raise SystemExit('%s: %r is also used by %s' % (ident, text, sorted(users - fixed_ids)))
            if repl.setdefault(text, new) != new:
                raise SystemExit('%s: two different fixes for %r' % (ident, text))
            print('  %-34s %r -> %r' % (ident, text, new))
    return repl


def ryujinx_running():
    if os.name != 'nt':
        return False
    out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq Ryujinx.exe', '/NH'],
                         capture_output=True, text=True).stdout
    return 'Ryujinx.exe' in out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('src', help="the mod's SYSTEM.cpk")
    ap.add_argument('out', help='where to write the fixed SYSTEM.cpk')
    ap.add_argument('--install', action='store_true',
                    help='copy OUT over SRC (old SRC goes to --backup-dir)')
    ap.add_argument('--backup-dir', default='C:/Otome/_backup_reine_option_text')
    a = ap.parse_args()

    c = _cpk.CPK(a.src)
    rows = {full: r for _i, full, r in c.files()}
    if TARGET not in rows:
        raise SystemExit('%s is not in %s' % (TARGET, a.src))
    raw = c.read(rows[TARGET])

    g = gbnl.GBNL(raw)
    if g.build({}) != raw:
        raise SystemExit('gbnl does not rebuild %s bit for bit - refusing to touch it' % TARGET)

    repl = fix_strings(g)
    if not repl:
        print('nothing to do')
        return
    new = g.build(repl)

    # the only differences must be the cells we meant to change
    g2 = gbnl.GBNL(new)
    before = {g.record(r)[0]: g.record(r)[1] for r in range(g.n)}
    after = {g2.record(r)[0]: g2.record(r)[1] for r in range(g2.n)}
    assert before.keys() == after.keys()
    changed = {k for k in before if before[k] != after[k]}
    assert changed == {k for k, _rx, _s in FIXES if before[k] in repl}, changed
    assert all(after[k] == repl[before[k]] for k in changed)

    c.repack(a.out, {TARGET: new})
    print('changed %d labels, wrote %s' % (len(changed), a.out))

    if a.install:
        if ryujinx_running():
            raise SystemExit('Ryujinx is running - close the game, then run again with --install')
        with open(a.src, 'rb') as fh:
            if fh.read() != c.raw:                   # someone rebuilt it since we read it
                raise SystemExit('%s changed while this ran - nothing installed, run again' % a.src)
        os.makedirs(a.backup_dir, exist_ok=True)
        bak = os.path.join(a.backup_dir, os.path.basename(a.src))
        if os.path.exists(bak):
            raise SystemExit('%s already exists - not overwriting an earlier backup' % bak)
        shutil.copy2(a.src, bak)
        shutil.copyfile(a.out, a.src)
        print('installed over', a.src, '(old file saved as %s)' % bak)


if __name__ == '__main__':
    main()
