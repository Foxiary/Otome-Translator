#!/usr/bin/env python3
"""
save_text.py - Reine des Fleurs (Switch, JP ROM 0100B5800C0E4000), Vietnamese mod:
the Japanese the Save / Load screens still show.

    python save_text.py story <STORY.cpk> --check
    python save_text.py story <STORY.cpk> --in-place [--backup-dir DIR]
    python save_text.py exe   <exefs/main> --check
    python save_text.py exe   <exefs/main> --out <main out>
    python save_text.py exe   <exefs/main> --install [--backup-dir DIR]
    python save_text.py saves <save folder of the game> --check
    python save_text.py saves <save folder of the game> --apply [--backup-dir DIR]

TWO STRINGS, TWO PLACES
    "新しいセーブデータ" (the label of an empty slot) is a plain UTF-8 string in the
    exe's .rodata, 27 bytes + NUL, with the next string right behind it. It becomes
    "New Save Data" padded with NULs, the same bytes the English fan TL has there,
    so nothing else in the exe moves. The exe is an NSO, which keeps a SHA-256 of each segment
    in its header and is refused at start-up when one is wrong (Ryujinx: ResultLoaderInvalidNso),
    so `exe` rewrites the .rodata hash too (fix_nso_hashes); `--check` also reports a stale hash.

    The chapter title that heads a used slot ("プロローグ－Ⅰ　天上の姫と、地上の騎士")
    is the first parameter of a call to the function at 0x1990 that every chapter
    script makes when it starts: 72 calls in 70 scripts of STORY.cpk, none of them
    translated by the mod (the English fan TL leaves them Japanese too). Each one is
    rewritten in place with the English title from TITLES below, NUL-padded to the
    block's own length, so no STCM2L pointer and no CPK offset moves. A title that is
    too long for its block is an error, never silently cut.

SAVES THAT ALREADY EXIST
    The slot shows the title and the last dialogue line that were stored in the save
    file when it was written, and loading a save brings its old title back (the title
    function only runs when a chapter starts), so a save made before the patch keeps
    its Japanese title however often it is loaded and saved again. `saves` rewrites
    them in the save files themselves, same sizes, same NUL padding:

      * the Japanese chapter title (GameData*.sav, SaveInfos.bin) becomes the TITLES
        English, exactly like the script patch;
      * SaveInfos.bin keeps the text of the last line; the mod's `#Scale[1.0]` tag in
        front of the speaker name is cut off (the slot drawer prints tags raw). New
        saves no longer get one once `reine-font/set_scale.py --strip` has run.

    The game keeps two copies of a save (`<id>/0` and `<id>/1`; `0` is the committed one
    and `1` is made from it when the game starts): both are patched. It refuses while
    Ryujinx runs, and copies the whole folder to --backup-dir first.

WHAT THIS DOES NOT FIX
    The 0xf0c8 calls with a title inside 390/490/590.DAT (chapter-pick lists) are not
    touched: their use was not traced.

STORY.cpk is written uncompressed by the mod, so the entry bytes sit in the file as
they are; --in-place overwrites them while the emulator holds the file open (the size
never changes). The exe can not be swapped while Ryujinx runs: write it with --out and
install it after closing the emulator, or use --install, which refuses while it runs.
"""
import argparse
import hashlib
import os
import re
import shutil
import struct
import subprocess
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                '..', '..', 'engines', 'otomate', 'tools'))

TITLE_CALL = 0x1990              # the function every chapter script calls with its title

NEW_SAVE_JP = '新しいセーブデータ'
NEW_SAVE_EN = 'New Save Data'

SP = '　'                    # the ideographic space that separates the parts of a title


def _t(*parts):
    return SP.join(parts)


# Japanese title -> English. Names follow the English fan TL (Leon, Louis, Ghislain,
# Orpheus, Hubert). ASCII only: every glyph exists in the Latin font of the mod.
TITLES = {
    _t('プロローグ－Ⅰ', '天上の姫と、地上の騎士'): 'Prologue I: The Princess Above, the Knight Below',
    _t('プロローグ－Ⅱ', '騎士対面式'): "Prologue II: The Knights' Audience",

    _t('第１部', '共通－Ⅰ'): 'Part 1 - Common I',
    _t('第１部', '共通－Ⅱ'): 'Part 1 - Common II',
    _t('第１部', '共通－Ⅲ'): 'Part 1 - Common III',
    _t('第１部', '共通－Ⅳ'): 'Part 1 - Common IV',
    _t('第１部', '共通－Ⅴ'): 'Part 1 - Common V',
    _t('第１部', '共通－Ⅵ'): 'Part 1 - Common VI',
    _t('第１部', '共通－Ⅶ'): 'Part 1 - Common VII',
    _t('第１部', '共通－Ⅷ'): 'Part 1 - Common VIII',
    _t('第１部', 'レオン－Ⅰ', '北の騎士と、情熱の行方'): 'Part 1 - Leon I: The Northern Knight and His Passion',
    _t('第１部', 'ルイ－Ⅰ', '南の騎士の、真実と嘘'): "Part 1 - Louis I: The Southern Knight's Truth and Lies",
    _t('第１部', 'ギスラン－Ⅰ', '東の騎士と、揺るぎない誇り'): 'Part 1 - Ghislain I: The Eastern Knight and His Pride',
    _t('第１部', 'オルフェ－Ⅰ', '西の騎士の、迷いと葛藤'): "Part 1 - Orpheus I: The Western Knight's Doubts",
    _t('第１部', 'レオン－Ⅱ', '北の地に残した友へ'): 'Part 1 - Leon II: To the Friend Left in the North',
    _t('第１部', 'ルイ－Ⅱ', '南の地に抱くは虚無の心'): 'Part 1 - Louis II: An Empty Heart in the South',
    _t('第１部', 'ギスラン－Ⅱ', '東の地に宿る鋼の精神'): 'Part 1 - Ghislain II: A Spirit of Steel in the East',
    _t('第１部', 'オルフェ－Ⅱ', '西の地に馳せる想い'): 'Part 1 - Orpheus II: Thoughts Sent to the West',
    _t('第１部', 'エピローグ', '騎士叙任式'): 'Part 1 - Epilogue: The Knighting Ceremony',

    _t('第２部', 'プロローグ', 'レーヌと騎士の真の使命'): "Part 2 - Prologue: The Reine and the Knights' Mission",
    _t('第２部', '共通－Ⅰ', '最初の儀式'): 'Part 2 - Common I: The First Ritual',
    _t('第２部', '共通－Ⅱ'): 'Part 2 - Common II',
    _t('第２部', '共通－Ⅲ'): 'Part 2 - Common III',
    _t('第２部', '共通－Ⅳ'): 'Part 2 - Common IV',
    _t('第２部', 'レオン－Ⅰ', '太陽のような強さ'): 'Part 2 - Leon I: Strength Like the Sun',
    _t('第２部', 'ルイ－Ⅰ', '優しい棘'): 'Part 2 - Louis I: Gentle Thorns',
    _t('第２部', 'ギスラン－Ⅰ', '不器用な励まし'): 'Part 2 - Ghislain I: Clumsy Encouragement',
    _t('第２部', 'オルフェ－Ⅰ', 'ありのままに、正直に'): 'Part 2 - Orpheus I: As You Are, Honestly',
    _t('第２部', 'レオン－Ⅱ', '不思議な偶然'): 'Part 2 - Leon II: A Strange Coincidence',
    _t('第２部', 'ルイ－Ⅱ', '目覚めの兆し'): 'Part 2 - Louis II: Signs of Awakening',
    _t('第２部', 'ギスラン－Ⅱ', '鎧の奥の真心'): 'Part 2 - Ghislain II: The Heart Behind the Armor',
    _t('第２部', 'オルフェ－Ⅱ', '芽生え始めた感情'): 'Part 2 - Orpheus II: Budding Feelings',
    _t('第２部', 'ユベール－Ⅰ', '見守られているということ'): 'Part 2 - Hubert I: Being Watched Over',
    _t('第２部', 'ユベール－Ⅱ', '外れた歯車'): 'Part 2 - Hubert II: The Slipped Gear',
    _t('第２部', 'エピローグ', '終わりのはじまり'): 'Part 2 - Epilogue: The Beginning of the End',
    _t('幕間', '女神とレーヌ'): 'Interlude: Goddess & Reine',

    _t('第３部', 'レオン－Ⅰ', '運命の恋'): 'Part 3 - Leon I: A Fated Love',
    _t('第３部', 'レオン－Ⅱ', '向き合う心'): 'Part 3 - Leon II: Hearts Facing Each Other',
    _t('第３部', 'レオン－Ⅲ', '選択の刻'): 'Part 3 - Leon III: The Hour of Choice',
    _t('第３部', 'レオン－忠誠', '捧げるは残酷な慈悲'): 'Part 3 - Leon, Loyalty: A Cruel Mercy',
    _t('第３部', 'レオン－愛情Ⅰ', '何を、賭けられるか'): 'Part 3 - Leon, Love I: What Can You Stake?',
    _t('第３部', 'レオン－愛情Ⅱ', '選び取った未来'): 'Part 3 - Leon, Love II: The Future You Chose',
    _t('第３部', 'レオン-エピローグ', '愛の楽園'): 'Part 3 - Leon, Epilogue: Paradise of Love',
    _t('第３部', 'ルイ－Ⅰ', '希求の果て'): 'Part 3 - Louis I: The End of Longing',
    _t('第３部', 'ルイ－Ⅱ', '明かされた真実'): 'Part 3 - Louis II: The Truth Revealed',
    _t('第３部', 'ルイ－Ⅲ', '神の冠'): 'Part 3 - Louis III: The Crown of God',
    _t('第３部', 'ルイ－忠誠', '神たる覚悟'): 'Part 3 - Louis, Loyalty: Resolve to Be a God',
    _t('第３部', 'ルイ－愛情Ⅰ', '届かない熱'): 'Part 3 - Louis, Love I: Unreachable Heat',
    _t('第３部', 'ルイ－愛情Ⅱ', '恋'): 'Part 3 - Louis, Love II: Love',
    _t('第３部', 'ルイ－エピローグ', '言葉にならない想い'): 'Part 3 - Louis, Epilogue: Feelings Beyond Words',
    _t('第３部', 'ギスラン－Ⅰ', '荒れ狂う花嵐'): 'Part 3 - Ghislain I: The Raging Flower Storm',
    _t('第３部', 'ギスラン－Ⅱ', '束の間の逢瀬'): 'Part 3 - Ghislain II: A Fleeting Tryst',
    _t('第３部', 'ギスラン－Ⅲ', '悲劇の再来'): 'Part 3 - Ghislain III: Tragedy Returns',
    _t('第３部', 'ギスラン－忠誠', '託された願いの果てに'): 'Part 3 - Ghislain, Loyalty: Beyond the Wish Entrusted',
    _t('第３部', 'ギスラン－愛情', '罪の名は恋'): 'Part 3 - Ghislain, Love: Its Sin Is Love',
    _t('第３部', 'ギスラン－エピローグ', '満ちた心に添う'): 'Part 3 - Ghislain, Epilogue: Beside a Full Heart',
    _t('第３部', 'オルフェ－Ⅰ', '弱さをさらけ出せるのは'): 'Part 3 - Orpheus I: Whom I Can Show Weakness To',
    _t('第３部', 'オルフェ－Ⅱ', '可能性を、その手に'): 'Part 3 - Orpheus II: Possibility in Your Hands',
    _t('第３部', 'オルフェ－Ⅲ', '守るための決断'): 'Part 3 - Orpheus III: A Decision to Protect',
    _t('第３部', 'オルフェ－忠誠', '献身と、誓いの果てに'): 'Part 3 - Orpheus, Loyalty: Devotion and the Oath',
    _t('第３部', 'オルフェ－愛情', '未来へ続く歌'): 'Part 3 - Orpheus, Love: A Song to the Future',
    _t('第３部', 'オルフェ－エピローグ', '空の下、広い世界へ'): 'Part 3 - Orpheus, Epilogue: Under the Sky, Into the World',
    _t('第３部', 'ユベール－Ⅰ', '裏切りに溢れる涙'): 'Part 3 - Hubert I: Tears Full of Betrayal',
    _t('第３部', 'ユベール－Ⅱ', '献身の果てに見た心'): 'Part 3 - Hubert II: The Heart Seen After Devotion',
    _t('第３部', 'ユベール－服従Ⅰ', '憎しみを牙として'): 'Part 3 - Hubert, Obedience I: Hatred as Fangs',
    _t('第３部', 'ユベール－服従Ⅱ', '誓え。愛を、服従を――'): 'Part 3 - Hubert, Obedience II: Swear Love and Obedience',
    _t('第３部', 'ユベール－愛情Ⅰ', '欠けた月が満ちるには'): 'Part 3 - Hubert, Love I: Until the Moon Is Full',
    _t('第３部', 'ユベール－愛情Ⅱ', '掴みとった未来'): 'Part 3 - Hubert, Love II: The Future Seized',
    _t('第３部', 'ユベール－エピローグ', '永遠の誓いを'): 'Part 3 - Hubert, Epilogue: An Eternal Vow',
}


def pad_to(text, size):
    """`text` as ASCII bytes, NUL-padded to `size`; at least one NUL must remain."""
    b = text.encode('ascii')
    if len(b) >= size:
        raise ValueError('%r needs %d bytes, the block holds %d (one is the NUL)'
                         % (text, len(b), size))
    return b + b'\x00' * (size - len(b))


def swap_exe_string(data, old=NEW_SAVE_JP, new=NEW_SAVE_EN):
    """Return (new_data, state) with `old` replaced by `new`, NUL-padded to the same size.
    state is 'patched', 'already' or raises if the string is not found exactly once."""
    ob = old.encode('utf-8')
    nb = new.encode('ascii')
    hits = data.count(ob)
    if hits == 0:
        # already done: the English text sits behind a NUL (or at the pool start)
        if data.count(b'\x00' + nb + b'\x00') >= 1:
            return data, 'already'
        raise ValueError('%r not found in the exe' % old)
    if hits != 1:
        raise ValueError('%r occurs %d times in the exe, expected 1' % (old, hits))
    if len(nb) >= len(ob):
        raise ValueError('replacement does not fit')
    at = data.index(ob)
    # the string must be a whole NUL-terminated one, not a piece of a longer string
    if data[at + len(ob):at + len(ob) + 1] != b'\x00' or data[at - 1:at] != b'\x00':
        raise ValueError('%r is not a whole string at %#x' % (old, at))
    out = bytearray(data)
    out[at:at + len(ob)] = nb + b'\x00' * (len(ob) - len(nb))
    assert len(out) == len(data)
    return bytes(out), 'patched'


NSO_MAGIC = b'NSO0'
NSO_SEGMENTS = ((0x10, 0xA0, 'text'), (0x20, 0xC0, 'rodata'), (0x30, 0xE0, 'data'))


def fix_nso_hashes(data):
    """Return (data, [segment names whose hash was stale]) for an NSO executable.

    An NSO keeps a SHA-256 of each segment in its header and the loader checks it when the
    header's flags (0x38) ask for it: change one byte of .rodata and the game does not start
    (Ryujinx: ResultLoaderInvalidNso). So every edit of the exe has to end here.
    Only an NSO that is stored uncompressed can be edited byte by byte, and the same bytes
    are what the hash covers; a compressed one is refused. Anything that is not an NSO
    (a raw dump of the segments) is returned as it is."""
    if data[:4] != NSO_MAGIC:
        return data, []
    flags = struct.unpack_from('<I', data, 0x0C)[0]
    if flags & 7:
        raise ValueError('the NSO has a compressed segment (flags %#x): not supported' % flags)
    out = bytearray(data)
    stale = []
    for idx, (hdr, hash_at, name) in enumerate(NSO_SEGMENTS):
        foff, _moff, size = struct.unpack_from('<3I', data, hdr)
        packed = struct.unpack_from('<I', data, 0x60 + 4 * idx)[0]
        if packed != size or foff + size > len(data):
            raise ValueError('%s: bad size in the NSO header' % name)
        digest = hashlib.sha256(data[foff:foff + size]).digest()
        if data[hash_at:hash_at + 32] != digest:
            out[hash_at:hash_at + 32] = digest
            stale.append(name)
    return bytes(out), stale


def title_edits(cpkfile):
    """[(entry name, offset inside the entry, block length, Japanese text)] for every call
    to the title function in every script of the CPK."""
    import stcm2l
    found = []
    for _i, full, r in cpkfile.files():
        if not (full.startswith('SCRIPT/') and full.endswith('.DAT')):
            continue
        if r['FileSize'] != r['ExtractSize']:
            raise SystemExit('%s is stored compressed; this tool only edits plain entries' % full)
        scr = stcm2l.Script(cpkfile.read(r))
        for ins in scr.instructions:
            if ins.global_call == 1 and ins.opcode == TITLE_CALL and ins.blocks:
                b = ins.blocks[0]
                found.append((full, b.data_off, b.length, b.text()))
    return found


def plan_story(cpkfile):
    """Resolve each title call. Returns (writes, untranslated, done) where writes is
    [(file offset, bytes, jp, en)]."""
    writes, missing, done = [], [], 0
    rows = {full: r for _i, full, r in cpkfile.files()}
    for full, off, length, jp in title_edits(cpkfile):
        en = TITLES.get(jp)
        if en is None:
            if jp and jp.isascii():
                done += 1
            else:
                missing.append((full, jp))
            continue
        payload = pad_to(en, length)
        writes.append((cpkfile.base + rows[full]['FileOffset'] + off, payload, jp, en, full))
    return writes, missing, done


def ryujinx_running():
    try:
        out = subprocess.run(['tasklist', '/FI', 'IMAGENAME eq Ryujinx.exe'], capture_output=True,
                             text=True).stdout
    except OSError:
        return False
    return 'Ryujinx.exe' in out


def do_story(a):
    import cpk
    c = cpk.CPK(a.path)
    writes, missing, done = plan_story(c)
    for full, jp in missing:
        print('  NO ENGLISH TITLE for %s: %r' % (full, jp))
    if a.check:
        for _o, _p, jp, en, full in writes:
            print('  %-16s %s -> %s' % (full, jp.replace(SP, ' '), en))
    print('%d title calls to translate, %d already English, %d without a translation'
          % (len(writes), done, len(missing)))
    if missing:
        return 1
    if a.check or not writes:
        return 0
    if not a.in_place:
        raise SystemExit('pass --in-place (the file is edited without changing its size)')
    if a.backup_dir:
        os.makedirs(a.backup_dir, exist_ok=True)
        dst = os.path.join(a.backup_dir, 'STORY.before-save-text.cpk')
        if not os.path.exists(dst):
            shutil.copyfile(a.path, dst)
            print('backup ->', dst)
    size = os.path.getsize(a.path)
    with open(a.path, 'r+b') as fh:
        for off, payload, _jp, _en, _full in writes:
            fh.seek(off)
            fh.write(payload)
    if os.path.getsize(a.path) != size:
        raise SystemExit('size changed?!')
    chk = cpk.CPK(a.path)
    w2, m2, d2 = plan_story(chk)
    if w2 or m2 or d2 != len(writes) + done:
        raise SystemExit('read-back check failed: %d left, %d missing, %d English'
                         % (len(w2), len(m2), d2))
    print('%d titles written, read back clean' % len(writes))
    return 0


def do_exe(a):
    data = open(a.path, 'rb').read()
    new, state = swap_exe_string(data)
    new, stale = fix_nso_hashes(new)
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
        if ryujinx_running():
            raise SystemExit('Ryujinx is running: close it first')
        if a.backup_dir:
            os.makedirs(a.backup_dir, exist_ok=True)
            dst = os.path.join(a.backup_dir, 'main.before-save-text')
            if not os.path.exists(dst):
                shutil.copyfile(a.path, dst)
                print('backup ->', dst)
        if open(a.path, 'rb').read() != data:
            raise SystemExit('the exe changed while this ran; run again')
        with open(a.path, 'wb') as fh:
            fh.write(new)
        if open(a.path, 'rb').read() != new:
            raise SystemExit('read-back differs')
        if fix_nso_hashes(new)[1]:
            raise SystemExit('the NSO hashes are still stale after the write')
        print('installed')
    else:
        raise SystemExit('pass --out FILE or --install')
    return 0

SCALE_TAG = re.compile(rb'(?<=\x00)((?:#Scale\[\d\.\d\])+)([^\x00]*)')
TEXT_RUN = re.compile(rb'(?<=\x00)([^\x00]{6,300})(?=\x00)')
TITLE_BYTES = {jp.encode('utf-8'): en for jp, en in TITLES.items()}


def save_titles(data):
    """Return (new_data, count): every whole NUL-delimited Japanese chapter title is replaced
    by its English one, NUL-padded to the Japanese length plus its terminator."""
    out = bytearray(data)
    n = 0
    for m in TEXT_RUN.finditer(data):
        en = TITLE_BYTES.get(m.group(1))
        if en is None:
            continue
        # the Japanese text and its own NUL: one title (Louis III) needs exactly that much
        out[m.start():m.end() + 1] = pad_to(en, m.end() + 1 - m.start())
        n += 1
    return bytes(out), n


def save_tags(data):
    """Return (new_data, count): `#Scale[x.y]` runs at the start of a text are cut off, the
    text moves left and the gap is NUL-filled."""
    n = 0

    def cut(m):
        nonlocal n
        n += 1
        return m.group(2) + b'\x00' * len(m.group(1))

    out = SCALE_TAG.sub(cut, data)
    assert len(out) == len(data)
    return out, n


def plan_saves(root):
    """[(path, old bytes, new bytes, titles, tags)] for every file under <root>/0 and <root>/1
    (or <root> itself) that needs a change."""
    dirs = [os.path.join(root, d) for d in ('0', '1') if os.path.isdir(os.path.join(root, d))]
    dirs = dirs or [root]
    plan = []
    for d in dirs:
        for name in sorted(os.listdir(d)):
            full = os.path.join(d, name)
            if not os.path.isfile(full):
                continue
            if not (name == 'SaveInfos.bin' or (name.startswith('GameData') and name.endswith('.sav'))):
                continue
            old = open(full, 'rb').read()
            new, titles = save_titles(old)
            tags = 0
            if name == 'SaveInfos.bin':
                new, tags = save_tags(new)
            if new != old:
                plan.append((full, old, new, titles, tags))
    return plan


def do_saves(a):
    plan = plan_saves(a.path)
    for full, _old, _new, titles, tags in plan:
        print('  %-72s %d title(s), %d tag(s)' % (full, titles, tags))
    print('%d file(s) to change' % len(plan))
    if a.check or not plan:
        return 0
    if not a.apply:
        raise SystemExit('pass --apply')
    if ryujinx_running():
        raise SystemExit('Ryujinx is running: close it first (it writes the save back when it quits)')
    root = os.path.abspath(a.path)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    dst = os.path.join(a.backup_dir, '%s.%s' % (os.path.basename(root.rstrip('\\/')), stamp))
    shutil.copytree(root, dst)
    print('backup ->', dst)
    for full, old, new, _t, _g in plan:
        if open(full, 'rb').read() != old:
            raise SystemExit('%s changed while this ran; run again' % full)
        with open(full, 'r+b') as fh:
            fh.write(new)
        if open(full, 'rb').read() != new:
            raise SystemExit('read-back differs: %s' % full)
    if plan_saves(a.path):
        raise SystemExit('read-back check failed: something is still left to change')
    print('%d file(s) written, read back clean' % len(plan))
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('story', help='translate the chapter titles in STORY.cpk')
    s.add_argument('path')
    s.add_argument('--check', action='store_true')
    s.add_argument('--in-place', action='store_true')
    s.add_argument('--backup-dir')
    e = sub.add_parser('exe', help='translate the empty-slot label in exefs/main')
    e.add_argument('path')
    e.add_argument('--check', action='store_true')
    e.add_argument('--out')
    e.add_argument('--install', action='store_true')
    e.add_argument('--backup-dir')
    v = sub.add_parser('saves', help='fix the title and the tag in the save files that exist already')
    v.add_argument('path', help='the game\'s save folder (holds 0/ and 1/), e.g. '
                                '%%APPDATA%%/Ryujinx/bis/user/save/0000000000000005')
    v.add_argument('--check', action='store_true')
    v.add_argument('--apply', action='store_true')
    v.add_argument('--backup-dir', default='C:/Otome/_backup_reine_saves')
    a = ap.parse_args(argv)
    return {'story': do_story, 'exe': do_exe, 'saves': do_saves}[a.cmd](a)


if __name__ == '__main__':
    sys.exit(main())
