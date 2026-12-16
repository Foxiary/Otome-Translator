#!/usr/bin/env python3
"""
question_text.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
the question the game prints on the black bar of the "whose story?" screens.

    python question_text.py <STORY.cpk> --check
    python question_text.py <STORY.cpk> --in-place [--backup-dir DIR]

THE PROBLEM
    The picking screens (who to ask, which memory to recall, which page to read...) print
    a Japanese question on their black bar, e.g. 誰の話を聞きに行きますか. The mod never
    translated it: the English fan TL re-pointed the call to an English string, the Vietnamese
    mod left the original Japanese block in place. (COLLECT_BG01.tid has the Vietnamese
    question baked in, but the screen that shows the portraits uses COLLECT_BG02, which has
    only "Help" - so the question has to come from the script.)

WHERE IT LIVES
    STORY.cpk, SCRIPT/*.DAT: a call to the script function 0x15474 (0x154c4 in 119.DAT, where
    every address is 0x50 higher) whose only parameter is the text block. 54 calls in 40
    scripts, 9 distinct questions (QUESTIONS below).

WHAT THIS DOES
    Overwrites each Japanese block in place with the Vietnamese question, NUL-padded to the
    block's own length, so no STCM2L pointer and no CPK offset moves (same trick as
    reine-save-text/save_text.py). Accented letters are written as the mod's pseudo code
    points (reine-font/vn_alias.py), because the mod's fonts have no real Vietnamese range.
    A question that does not fit its block is an error, never silently cut. No #Scale tag:
    the Japanese ones have none either, and every Vietnamese question below is at most
    1373 font units wide against 1330 / 1386 for the widest Japanese ones.

STORY.cpk is written uncompressed by the mod, so --in-place may run while Ryujinx holds the
file open (the size never changes). Re-running changes nothing.
"""
import argparse
import os
import shutil
import sys

here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(here, '..', '..', 'engines', 'otomate', 'tools'))
sys.path.insert(0, os.path.join(here, '..', 'reine-font'))

from vn_alias import PSEUDO  # noqa: E402

QUESTION_CALLS = (0x15474, 0x154c4)      # 0x154c4 only in SCRIPT/119.DAT

# Japanese -> Vietnamese. The English fan TL's wording is the reference (Leon, Louis,
# Ghislain, Orpheus, Hubert; Milene).
QUESTIONS = {
    '誰の話を聞きに行きますか': 'Bạn muốn nghe chuyện từ ai?',
    '誰の話を聞きますか': 'Nghe chuyện của ai?',
    'どの記憶を思い出しますか': 'Bạn muốn nhớ lại ký ức nào?',
    'どのページを見ますか': 'Bạn muốn xem trang nào?',
    '彼の真実のヒントとなるのは？': 'Manh mối về sự thật của anh ấy?',
    '誰の報告書を読みますか': 'Đọc báo cáo của ai?',
    '女神・ミレーヌの話とは': 'Chuyện về Nữ thần Milene',
    '女神の存在が不可欠な理由とは': 'Vì sao Nữ thần không thể thiếu?',
    '聞いて欲しい話は？': 'Nói chuyện với ai?',
}

_REAL_TO_PSEUDO = {real: pseudo for pseudo, real in PSEUDO.items()}


def encode(text):
    """`text` with every Vietnamese letter moved onto its pseudo code point, as UTF-8 bytes.
    Ê and Ô have no slot in the mod's fonts and are refused."""
    out = []
    for ch in text:
        if ch.isascii():
            out.append(ch)
        elif ch in _REAL_TO_PSEUDO:
            out.append(_REAL_TO_PSEUDO[ch])
        else:
            raise ValueError('%r has no glyph slot in the mod font (in %r)' % (ch, text))
    return ''.join(out).encode('utf-8')


def pad_to(payload, size):
    """`payload` NUL-padded to `size`; at least one NUL must remain."""
    if len(payload) >= size:
        raise ValueError('%d bytes do not fit a block of %d (one is the NUL)' % (len(payload), size))
    return payload + b'\x00' * (size - len(payload))


ENCODED = {jp: encode(vn) for jp, vn in QUESTIONS.items()}
DONE = {v: jp for jp, v in ENCODED.items()}


def question_calls(cpkfile):
    """[(entry name, opcode, block offset inside the entry, block length, raw payload bytes)]
    for every question call of every script."""
    import stcm2l
    found = []
    for _i, full, r in cpkfile.files():
        if not (full.startswith('SCRIPT/') and full.endswith('.DAT')):
            continue
        if r['FileSize'] != r['ExtractSize']:
            raise SystemExit('%s is stored compressed; this tool only edits plain entries' % full)
        data = cpkfile.read(r)
        scr = stcm2l.Script(data)
        for ins in scr.instructions:
            if ins.global_call != 1 or ins.opcode not in QUESTION_CALLS or len(ins.blocks) != 1:
                continue
            b = ins.blocks[0]
            payload = data[b.data_off:b.data_off + b.length].split(b'\x00')[0]
            found.append((full, ins.opcode, b.data_off, b.length, payload))
    return found


def plan(cpkfile):
    """Returns (writes, unknown, done): writes is [(file offset, bytes, jp, vn, entry)];
    unknown is [(entry, payload)] for a question this table has no answer for."""
    rows = {full: r for _i, full, r in cpkfile.files()}
    writes, unknown, done = [], [], 0
    for full, _op, off, length, payload in question_calls(cpkfile):
        try:
            jp = payload.decode('utf-8')
        except UnicodeDecodeError:
            jp = None
        if jp in QUESTIONS:
            writes.append((cpkfile.base + rows[full]['FileOffset'] + off,
                           pad_to(ENCODED[jp], length), jp, QUESTIONS[jp], full))
        elif payload in DONE:
            done += 1
        else:
            unknown.append((full, payload))
    return writes, unknown, done


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('path', help='STORY.cpk')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--in-place', action='store_true')
    ap.add_argument('--backup-dir')
    a = ap.parse_args(argv)

    import cpk
    c = cpk.CPK(a.path)
    writes, unknown, done = plan(c)
    for full, payload in unknown:
        print('  NO TRANSLATION for %s: %r' % (full, payload.decode('utf-8', 'replace')))
    if a.check:
        seen = set()
        for _o, payload, jp, vn, _full in writes:
            if jp not in seen:
                seen.add(jp)
                print('  %s -> %s  (%d of %d bytes)' % (jp, vn, len(ENCODED[jp]), len(payload) - 1))
    print('%d question calls to translate, %d already Vietnamese, %d without a translation'
          % (len(writes), done, len(unknown)))
    if unknown:
        return 1
    if a.check or not writes:
        return 0
    if not a.in_place:
        raise SystemExit('pass --in-place (the file is edited without changing its size)')
    if a.backup_dir:
        os.makedirs(a.backup_dir, exist_ok=True)
        dst = os.path.join(a.backup_dir, 'STORY.before-question-text.cpk')
        if not os.path.exists(dst):
            shutil.copyfile(a.path, dst)
            print('backup ->', dst)
    size = os.path.getsize(a.path)
    with open(a.path, 'r+b') as fh:
        for off, payload, _jp, _vn, _full in writes:
            fh.seek(off)
            fh.write(payload)
    if os.path.getsize(a.path) != size:
        raise SystemExit('size changed?!')
    w2, u2, d2 = plan(cpk.CPK(a.path))
    if w2 or u2 or d2 != len(writes) + done:
        raise SystemExit('read-back check failed: %d left, %d unknown, %d Vietnamese'
                         % (len(w2), len(u2), d2))
    print('%d questions written, read back clean' % len(writes))
    return 0


if __name__ == '__main__':
    sys.exit(main())
