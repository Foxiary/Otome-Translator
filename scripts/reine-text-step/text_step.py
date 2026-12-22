#!/usr/bin/env python3
"""
text_step.py - Reine des Fleurs (Switch, 0100B5800C0E4000): UI letters step by their own width.

    python text_step.py <exefs/main> --check
    python text_step.py <exefs/main> <main out>
    python text_step.py <exefs/main> --ips <out.ips | out dir>
    python text_step.py <exefs/main> <main out> --ips <out dir> --install

WHAT IT FIXES
    The Vietnamese mod printed the Option screen as "C à i   đ ặ t   c ấ u ..."
    and the "Quyết định" label ran into "Cancel": every letter of a text object
    sat in a fixed cell. It is the routine Collar x Malice VI (Foxiary/CxM-VI) and
    Code:Realize CHT VI already met, and Virche Evermore after them
    (engines/otomate/CLAUDE.md, "Letter spacing on UI screens"): the text-object
    drawer picks a character's pen step by a flag, and with the kerning flag
    clear (byte 0x58 of the line state, bit 2) it takes a FIXED CELL - multi-byte
    = the whole size, single-byte = a fixed fraction of it. The glyph drawer then
    centres a glyph narrower than its cell and squeezes a wider one into it.

THE SAME ENGINE, A DIFFERENT BUILD
    This is the older build of that engine (.text 0x2097e0, build id 61c457e1...).
    CxM's 20 words and Virche's 13 do not apply as they are - registers and
    addresses differ - but every routine is there, and the three that matter were
    matched by instruction sequence against CxM's original main:

    drawer 1 (text objects: Option, help line, confirm windows ...)
        record builder 0x106f50. `[rec+0x38]` pen step, `[rec+0x40]` glyph
        advance, `[rec+0x44]` scale = size / getSize() (getSize 0x100a40 = font
        header byte 9), `x25` = rec+0x44 at the flag test.
        0x1070ec  tbnz w8,#2  flag set -> 0x10712c: step = size * advance / divisor
                              flag clear -> 0x1070f0..0x107128: the fixed cell
        The flag-clear block is rewritten to step `scale * advance` - exactly
        the width the glyph drawer draws (a glyph is scale * advance wide) - so
        there is nothing left to centre or squeeze:
            sub x8,x25,#0x44 ; ldr s2,[x8,#0x40] ; ldr s1,[x25] ; scvtf s2,s2
            fmul s1,s1,s2 ; str s1,[x8,#0x38]! ; b 0x107174
        It leaves s0, s8 and s9 alone (the flag-set tail reloads them; this one
        never touched them), and ends where the stock block did, with x8 =
        rec+0x38 and s1 = the step. No call, no new code space.
        line/wrap pass 0x107330: 0x10738c is the same flag test. Flag clear
        stays on the proportional estimate at 0x1073c8 (`b`), so a line is
        judged by letters, not cells. Its ASCII divisor is byte 16 (the largest
        ASCII advance) rather than getSize(), the larger estimate, so a line is
        never judged narrower than it draws.

    save/load slot text (immediate routine 0xfdab8, CxM 0x1739e0, CR 0x119af0)
        0xfde44  fcsel s0,s15,s10,eq -> fmov s0,s15: a multi-byte letter stepped
        a whole cell (s10), now its own advance (s15); s9 is 0 here.

    OPTIONAL, measured off screenshots of the Option menu (see README):
        --tighten N      N font columns off every flag-clear step (letters overlap
                         their neighbour's outline instead of sitting beside it)
        --tighten-set N  the same on the flag-SET branch, which is the one the
                         Option menu and help line really take. There a one-byte
                         letter stepped size * adv / [font+0x10] against
                         size * adv / getSize() drawn (~10% too far), and N = 0 makes
                         it use getSize() like the rest.
        --overlap        the glyph drawer (0x106880) squeezes a glyph wider than its
                         step into the step and centres a narrower one. So a step
                         shorter than the advance made letters NARROWER, never
                         closer: needed for the two options above to mean anything.
                         `fcvtzs w8,s0 -> fcvtzs w8,s2` at 0x1068f8.
        --zero-spacing   the per-object letter spacing reads CxM-VI zeroes (0x107450,
                         0x1074ac, 0x107840); harmless here, the Option menu measures
                         at zero extra spacing.
        --invite-spacing N / --invite-buffer   the parchment letter screen, which is
                         drawer 2 layout text: its cfg spacing word (.rodata 0x24E990,
                         16 for kana) and the 256-byte buffer that cut every letter at
                         byte 255 (object grown by 0x400 at 0x4ad90).

    NOT touched otherwise: drawer 2 (layout text: dialogue, choices - its step is
    already scale * (advance + style spacing)). CxM also subtracts 12 font units
    per letter because its 2021 font is padded that much (7.5 units of side bearing
    on a 50-unit cap); this mod's advfont is packed to the ink box, so --tighten is
    the knob here, not a constant.

SAFETY
    Every word is checked before it is written: the site must hold the stock word
    or this tool's own (re-running is a no-op), anything else is refused, so a
    different build or a hand-patched file is never half-edited. The built `main`
    is re-read from its bytes: only the patched words differ in `.text`,
    `.rodata`/`.data` are identical and the three SHA256 fields agree.

    An IPS applies on top of the stock `main` and ships no game code: put it at
    exefs/<BUILD ID>.ips of the mod (Ryujinx: mods/contents/<title id>/<mod>/exefs/,
    or sdcard/atmosphere/exefs_patches/<mod>/). Offsets are .text address + 0x100.
    Only touch `exefs/main` with the game closed - it is read at start-up.
"""
import argparse
import hashlib
import os
import struct
import sys

TOOLS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'engines', 'otomate', 'tools')
sys.path.insert(0, os.path.abspath(TOOLS))
from exefs import nso_segments, SEGMENTS                          # noqa: E402
from applyexe import build, HASH_OFF, FLAG_COMPRESSED             # noqa: E402

BUILD_ID = '61c457e16f9c0cce8ae244b97946637d00000000'     # NSO header 0x40, 20 bytes
NSO_HEADER = 0x100                                        # IPS offset = .text address + this
NOP = 0xD503201F


def b(at, to):
    """`b to` assembled at `at`."""
    return 0x14000000 | (((to - at) >> 2) & 0x3FFFFFF)


def fmov_imm(reg, value):
    """`fmov s<reg>, #value` (single precision, the 8-bit immediate form), or ValueError.

    imm8 = s:E:ffff, value = (+/-) (16 + ffff)/16 * 2^x with x = E + 1 for E < 4 and
    E - 7 above (E = 2.0 -> x = 3 ... 7 -> x = 0): 2.0 is 0x00, 3.0 is 0x08, 1.0 is 0x70.
    """
    for imm8 in range(256):
        e = (imm8 >> 4) & 7
        x = (e + 1) if e < 4 else (e - 7)
        v = (-1.0 if imm8 & 0x80 else 1.0) * ((16 + (imm8 & 15)) / 16.0) * (2.0 ** x)
        if v == value:
            return 0x1E201000 | (imm8 << 13) | reg
    raise ValueError('%r has no 8-bit float immediate' % value)


# (address in .text, stock word, new word, what it is)
_BASE = [
    # --- drawer 1, record builder: flag-clear branch (stock: fixed cell) ------
    (0x1070F0, 0x321B07E8, 0xD1011328, 'mov w8,#0x60 -> sub x8,x25,#0x44  (x8 = record)'),
    (0x1070F4, 0xBD415681, 0xBD404102, 'ldr s1,[x20,#0x154] -> ldr s2,[x8,#0x40]  (advance)'),
    (0x1070F8, 0x9B085F08, 0xBD400321, 'madd x8,x24,x8,x23 -> ldr s1,[x25]  (scale = size / getSize)'),
    (0x1070FC, 0xBC038D01, 0x5E21D842, 'str s1,[x8,#0x38]! -> scvtf s2,s2'),
    (0x107100, 0x39400669, 0x1E220821, 'ldrb w9,[x19,#1] -> fmul s1,s1,s2  (step = scale * advance)'),
    (0x107104, 0x35000389, 0xBC038D01, 'cbnz w9 -> str s1,[x8,#0x38]!  (the stock store, x8 = rec+0x38)'),
    (0x107108, 0x5281A009, b(0x107108, 0x107174), 'mov w9,#0xd00 -> b 0x107174  (the stock merge point)'),
    (0x10710C, 0x72A00049, NOP, 'movk w9,#2,lsl#16'),
    (0x107110, 0x9B096F49, NOP, 'madd x9,x26,x9,x27'),
    (0x107114, 0x52819F8A, NOP, 'mov w10,#0xcfc'),
    (0x107118, 0x72A0004A, NOP, 'movk w10,#2,lsl#16'),
    (0x10711C, 0xBC6A6922, NOP, 'ldr s2,[x9,x10]  (the fixed ASCII fraction)'),
    (0x107120, 0x1E220821, NOP, 'fmul s1,s1,s2'),
    (0x107124, 0xBD000101, NOP, 'str s1,[x8]'),
    (0x107128, 0x14000013, NOP, 'b 0x107174'),
    # --- drawer 1, line/wrap pass: take the proportional estimate -------------
    (0x10738C, 0x371001EA, b(0x10738C, 0x1073C8), 'tbnz w10,#2,0x1073c8 -> b 0x1073c8'),
    # --- save/load slot text: a multi-byte letter steps its own advance ------
    (0x0FDE44, 0x1E2A0DE0, 0x1E2041E0, 'fcsel s0,s15,s10,eq -> fmov s0,s15'),
]

# The flag-clear block as `tighten` columns of the font's bitmap are taken off every
# letter's advance. The block holds 15 words; the plain version needs 7 and a branch, the
# tightened one 9 including the branch, so it is the same site list with other words.
_BLOCK = list(range(0x1070F0, 0x10712C, 4))

# Flag-SET path of the record builder (the kerning screens: the Option menu, help line).
# Stock: a one-byte (ASCII) letter steps size * advance / [font + 0x10] ("largest ASCII
# advance"), any other letter size * advance / getSize(). The glyph is drawn size *
# advance / getSize() wide, so an ASCII letter steps ~10% further than it is drawn
# (92 against 101 in this mod's font) while an accented letter steps exactly its width:
# measured off the Option menu, +3 px per ASCII letter and ~0 per accented one at 2000 px.
_SET_STOCK = {0x107140: 0x39400668,      # ldrb w8,[x19,#1]
              0x107148: 0x34000068,      # cbz  w8,#0x107154  (ASCII -> bl 0x101190)
              0x107150: 0x14000002,      # b    0x107158      (past the ASCII call)
              0x107154: 0x97FFE80F}      # bl   0x101190      (the ASCII divisor)

# every site any variant may touch, with its stock word
_STOCK = dict((addr, old) for addr, old, _n, _w in _BASE)
_STOCK.update(_SET_STOCK)

# Glyph drawer 0x106880..0x106904: s2 = scale * atlas advance = the width the glyph wants,
# s0 = [rec+0x38] = the pen step ("cell"). Narrower than the cell: centred in it. Wider
# (`b.pl`): squeezed into it - the quad is `fcvtzs w8,s0`, the cell. So a pen step shorter
# than the glyph never makes a letter overlap its neighbour's outline, it makes the letter
# NARROWER. `fcvtzs w8,s2` keeps the glyph's own width and lets it spill over the next cell.
_OVERLAP_STOCK = {0x1068F8: 0x1E380008}      # fcvtzs w8,s0
_STOCK.update(_OVERLAP_STOCK)

# Per-object letter spacing: the text object's [+0x15c] (set together with the line
# spacing [+0x160] by 0x1094f0) is added to the pen after every letter, and its copy in
# the line state [+0x4c] to the wrap pass's estimate and line width. Japanese screens use
# it for wide-set kana (the "letter" screen: ~15 px between Latin letters at 2000 px).
# CxM-VI zeroes the same three reads (0x17c2d0, 0x17c32c, 0x17c720).
_SPACING_STOCK = {0x107450: 0xBD404E61,      # ldr s1,[x19,#0x4c]   wrap pass: pen + estimate + spacing
                  0x1074AC: 0xBD404E61,      # ldr s1,[x19,#0x4c]   wrap pass: line width
                  0x107840: 0xBD415E61}      # ldr s1,[x19,#0x15c]  position pass: pen += step + spacing
_STOCK.update(_SPACING_STOCK)
FMOV_S1_WZR = 0x1E2703E1


# The parchment letter screen (AdvUiInvite, the knights' invitations of
# DATABASE/dbAdvInvite.gbin) is layout text - drawer 2, not a text object - so none of the
# above reaches it. It copies its 56-byte text cfg from .rodata (0x4b0c0: memcpy from
# 0x24E980, then 0xc0bf0 builds the text). Word 3 = 2 (step = glyph width + spacing), word 4
# = h spacing 16 font units, added to every letter by the layout loop (0xc26f8 ldr w9,
# [x21,#0x64]): good for kana, ~8 px between Latin letters at 1080p. Measured off a
# screenshot the extra between letters is 16.4 units on average. Only that screen reads it.
INVITE_SPACING_ADDR = 0x24E990          # .rodata, cfg 0x24E980 + 0x10
INVITE_SPACING_STOCK = 16

# The same screen copies the letter into a 256-byte buffer inside its object before laying it
# out: 0x4b108 `add x20,x19,#0x20`, 0x4b118 snprintf(x20, 0x100, "%s", text), 0x4b124
# 0x27000(x20, 0x100) puts the heroine's name in for #Name[..] (it ignores that size and grows
# the string in place), 0xc2df0(text object, x20) copies the result into its own allocation
# (strlen + 0x50 per letter, no limit). So a letter stops at byte 255: the Vietnamese ones are
# 280-400 bytes (3-byte pseudo code points), and the signature was cut ("Ky si p" in game,
# exactly byte 255; the old text lost the whole line). The object is allocated with 0x168 bytes
# at 0x4ad90 (fields up to 0x164; the buffer is read nowhere else - the draw callback 0x4ac50
# uses +0x10/+0x18/+0x120/+0x124/+0x160). --invite-buffer allocates 0x400 more and moves the
# buffer there: object 0x568, buffer 0x168..0x567, both sizes 0x400. Text after a #Name[..] tag
# must stay under 450 bytes (0x27000 copies the tail into a 0x1c2-byte stack buffer); the
# letters put the name last.
INVITE_OBJ_SIZE = 0x168
INVITE_BUF_SIZE = 0x400
_INVITE_BUF_STOCK = {0x04AD90: 0x52802D01,     # mov w1,#0x168      object size (allocator 0xeb700)
                     0x04B108: 0x91008274,     # add x20,x19,#0x20  the letter buffer
                     0x04B118: 0x321803E1,     # mov w1,#0x100      snprintf size
                     0x04B124: 0x321803E1}     # mov w1,#0x100      size passed to 0x27000 (unused)
_STOCK.update(_INVITE_BUF_STOCK)


def _movz_w(rd, imm):
    return 0x52800000 | (imm << 5) | rd


def _add_x_imm(rd, rn, imm):
    return 0x91000000 | (imm << 10) | (rn << 5) | rd


def _invite_buffer_patches():
    return [(0x04AD90, _INVITE_BUF_STOCK[0x04AD90], _movz_w(1, INVITE_OBJ_SIZE + INVITE_BUF_SIZE),
             'mov w1,#0x168 -> #%#x  (letter object + a %#x-byte text buffer)'
             % (INVITE_OBJ_SIZE + INVITE_BUF_SIZE, INVITE_BUF_SIZE)),
            (0x04B108, _INVITE_BUF_STOCK[0x04B108], _add_x_imm(20, 19, INVITE_OBJ_SIZE),
             'add x20,x19,#0x20 -> #%#x  (the buffer at the end of the object)' % INVITE_OBJ_SIZE),
            (0x04B118, _INVITE_BUF_STOCK[0x04B118], _movz_w(1, INVITE_BUF_SIZE),
             'mov w1,#0x100 -> #%#x  (snprintf size)' % INVITE_BUF_SIZE),
            (0x04B124, _INVITE_BUF_STOCK[0x04B124], _movz_w(1, INVITE_BUF_SIZE),
             'mov w1,#0x100 -> #%#x  (size passed to the #Name pass)' % INVITE_BUF_SIZE)]


def _ro_off(original, addr):
    """Offset in the .rodata segment of the memory address `addr`."""
    mem = struct.unpack_from('<I', original, 0x24)[0]               # rodata memory offset
    return addr - mem


def invite_spacing(original):
    """The letter screen's h spacing (stock 16), or ValueError for a value this tool never writes."""
    ro = dict(nso_segments(original))['rodata']
    v = struct.unpack_from('<i', ro, _ro_off(original, INVITE_SPACING_ADDR))[0]
    if not 0 <= v <= INVITE_SPACING_STOCK:
        raise ValueError('letter-screen spacing word holds %d - not stock and not this tool\'s' % v)
    return v


def patches(tighten=0, tighten_set=None, overlap=False, zero_spacing=False, invite_buffer=False):
    """The patch list.

    `tighten` = font columns taken off the pen step of every letter on the flag-clear
    text objects (autosave notice, confirm windows ...), 0 for none. The step is scale *
    advance, so a step shorter than that should let a letter's quad overlap the right edge
    of the one before. With a font whose glyphs end in a dark outline (the ADV palette's
    index 5 and 1-4) that edge is outline, and the next letter's own outline paints over
    it, so letters sit closer without touching: checked on advfont built with `ffugen
    --stroke 2 --fit-advance` over all 34,596 letter pairs of the Latin and Vietnamese
    set, 2 columns paint over no lit pixel at all, 3 columns already do for 1,147 pairs.
    BUT the glyph drawer squeezes a glyph wider than its step into the step (see
    _OVERLAP_STOCK), so without `overlap` a step shorter than the advance only makes the
    letters narrower: measured, every letter of the Option menu shrank ~10% and the gaps
    stayed the same.

    `tighten_set` does the same for the flag-SET path (the Option menu, help line), and
    makes ASCII letters step exactly like every other letter: stock divides an ASCII
    advance by [font+0x10] instead of getSize(), ~10% more, so "c n h g a m e" sat looser
    than "à ê ơ". None leaves that path stock.

    `overlap` patches the drawer so a glyph keeps its own width when the step is shorter.
    Drawer 2 (dialogue, layout text) steps by scale * (advance + spacing) >= the glyph and
    never takes that branch, so it is unchanged.

    `zero_spacing` drops the per-object letter spacing (see _SPACING_STOCK) from the pen and
    from the wrap pass, as CxM-VI does.

    `invite_buffer` lets the letter screen take letters longer than 255 bytes (see
    _INVITE_BUF_STOCK).
    """
    out = _patches_clear(tighten)
    if tighten_set is not None:
        # ASCII takes the getSize() divisor like every other letter; tighten_set columns
        # come off every letter's advance before it is divided. `mov x0,x22` at 0x107144
        # and the two calls are untouched, s9 survives the call (callee-saved) and s1 is
        # rewritten at 0x107168 before anything reads it.
        first = NOP if not tighten_set else fmov_imm(1, float(tighten_set))
        second = NOP if not tighten_set else 0x1E213929          # fsub s9,s9,s1
        out += [(0x107140, _SET_STOCK[0x107140], first,
                 'ldrb w8,[x19,#1] -> %s' % ('nop' if not tighten_set else 'fmov s1,#%g' % tighten_set)),
                (0x107148, _SET_STOCK[0x107148], second,
                 'cbz w8 -> %s  (every letter now takes getSize())' % ('nop' if not tighten_set else 'fsub s9,s9,s1'))]
    if overlap:
        out.append((0x1068F8, _OVERLAP_STOCK[0x1068F8], 0x1E380048,
                    'fcvtzs w8,s0 -> fcvtzs w8,s2  (a glyph wider than its step keeps its width)'))
    if zero_spacing:
        out += [(addr, old, FMOV_S1_WZR, 'ldr s1,[x19,#%#x] -> fmov s1,wzr  (no per-object letter spacing)'
                 % (0x15C if addr == 0x107840 else 0x4C)) for addr, old in sorted(_SPACING_STOCK.items())]
    if invite_buffer:
        out += _invite_buffer_patches()
    return sorted(out)


def _patches_clear(tighten):
    if not tighten:
        return list(_BASE)
    words = [
        0xD1011328,                        # sub  x8,x25,#0x44      x8 = record
        0xBD404102,                        # ldr  s2,[x8,#0x40]     advance
        0x5E21D842,                        # scvtf s2,s2
        fmov_imm(1, float(tighten)),       # fmov s1,#tighten
        0x1E213842,                        # fsub s2,s2,s1          advance - tighten
        0xBD400321,                        # ldr  s1,[x25]          scale = size / getSize
        0x1E220821,                        # fmul s1,s1,s2          step
        0xBC038D01,                        # str  s1,[x8,#0x38]!    the stock store
        b(0x107110, 0x107174),             # b    0x107174          the stock merge point
    ]
    words += [NOP] * (len(_BLOCK) - len(words))
    out, k = [], 0
    for addr, old, new, why in _BASE:
        if addr in _BLOCK:
            out.append((addr, old, words[_BLOCK.index(addr)],
                        why if k == 0 else 'tighten %g: block rewritten' % tighten))
            k += 1
        else:
            out.append((addr, old, new, why))
    return out


PATCHES = patches(0)


def state(text, plist=None):
    """'stock', 'patched', 'mixed' or a list of the sites that match neither."""
    kinds, bad = set(), []
    for addr, old, new, _why in (PATCHES if plist is None else plist):
        cur = struct.unpack_from('<I', text, addr)[0]
        if cur == old:
            kinds.add('stock')
        elif cur == new:
            kinds.add('patched')
        else:
            bad.append((addr, cur, old))
    if bad:
        return bad
    return kinds.pop() if len(kinds) == 1 else 'mixed'


def check_build(original):
    if original[:4] != b'NSO0':
        raise ValueError('not an NSO')
    if original[0x40:0x54].hex() != BUILD_ID:
        raise ValueError('build id %s, expected %s - this is not the Reine des Fleurs v0 main'
                         % (original[0x40:0x54].hex(), BUILD_ID))


TIGHTEN_CANDIDATES = [0.5 * k for k in range(1, 17)]


def _matches(text, plist):
    want = dict(_STOCK)
    for addr, _old, new, _why in plist:
        want[addr] = new
    return all(struct.unpack_from('<I', text, a)[0] == w for a, w in want.items())


def detect_full(text):
    """(state, tighten, tighten_set, overlap, zero_spacing, invite_buffer) of a main's .text:
    ('stock', 0, None, False, False, False), or ('patched', n, m, o, z, ib) with the values it
    was built with (m None = flag-set path untouched).
    Every known site must hold exactly what that variant writes (or its stock word);
    anything else is refused."""
    if _matches(text, []):
        return 'stock', 0, None, False, False, False
    for ib in (False, True):
        for z, o in ((False, False), (False, True), (True, False), (True, True)):
            for m in [None, 0] + TIGHTEN_CANDIDATES:
                for n in [0] + TIGHTEN_CANDIDATES:
                    if _matches(text, patches(n, m, o, z, ib)):
                        return 'patched', n, m, o, z, ib
    first = state(text, _BASE)
    if first == 'mixed':
        raise ValueError('some sites are patched and some are not - refusing to guess')
    bad = [(a, struct.unpack_from('<I', text, a)[0], w) for a, w in sorted(_STOCK.items())
           if struct.unpack_from('<I', text, a)[0] != w]
    raise ValueError('not stock and not a variant of this tool: %d sites differ, first %s'
                     % (len(bad), '%#x holds %08x, stock %08x' % bad[0]))


def detect(text):
    """(state, tighten) - detect_full() without the flag-set part."""
    return detect_full(text)[:2]


def patched_text(original, tighten=0, tighten_set=None, overlap=False, zero_spacing=False,
                 invite=None, invite_buffer=False):
    """(patched segments, state it started in). `invite` = the letter screen's h spacing
    (None = stock 16), `invite_buffer` its 1 KB text buffer."""
    check_build(original)
    invite_spacing(original)
    segs = dict(nso_segments(original))
    ro = bytearray(segs['rodata'])
    struct.pack_into('<i', ro, _ro_off(original, INVITE_SPACING_ADDR),
                     INVITE_SPACING_STOCK if invite is None else _check_invite(invite))
    segs['rodata'] = bytes(ro)
    text = bytearray(segs['text'])
    start = detect_full(text)[0]
    # back to stock first, so a site the new variant does not touch is not left behind
    for addr, old in _STOCK.items():
        struct.pack_into('<I', text, addr, old)
    for addr, _old, new, _why in patches(tighten, tighten_set, overlap, zero_spacing, invite_buffer):
        struct.pack_into('<I', text, addr, new)
    segs['text'] = bytes(text)
    return segs, start


def _check_invite(v):
    if not isinstance(v, int) or not 0 <= v <= INVITE_SPACING_STOCK:
        raise ValueError('--invite-spacing must be a whole number 0..%d' % INVITE_SPACING_STOCK)
    return v


def apply(original, tighten=0, tighten_set=None, overlap=False, zero_spacing=False, invite=None,
          invite_buffer=False):
    """(new NSO bytes, state it started in)."""
    segs, start = patched_text(original, tighten, tighten_set, overlap, zero_spacing, invite,
                               invite_buffer)
    return build(original, segs), start


def verify(original, produced, tighten=0, tighten_set=None, overlap=False, zero_spacing=False,
           invite=None, invite_buffer=False):
    """Re-read `produced`: None when it is exactly `original` plus the patches."""
    before = dict(nso_segments(original))
    after = dict(nso_segments(produced))
    if after['data'] != before['data']:
        return 'data differs from the original'
    ro_b, ro_a, at = before['rodata'], after['rodata'], _ro_off(original, INVITE_SPACING_ADDR)
    want = INVITE_SPACING_STOCK if invite is None else invite
    if len(ro_a) != len(ro_b) or ro_a[:at] != ro_b[:at] or ro_a[at + 4:] != ro_b[at + 4:] \
            or struct.unpack_from('<i', ro_a, at)[0] != want:
        return 'rodata differs from the original beyond the letter-screen spacing word'
    a, b_ = before['text'], after['text']
    if len(a) != len(b_):
        return '.text changed size'
    sites = {addr: new for addr, _o, new, _w in
             patches(tighten, tighten_set, overlap, zero_spacing, invite_buffer)}
    for off in range(0, len(a), 4):
        want = sites.get(off, _STOCK.get(off, struct.unpack_from('<I', a, off)[0]))
        if struct.unpack_from('<I', b_, off)[0] != want:
            return '.text differs at %#x' % off
    if struct.unpack_from('<I', produced, 0x0C)[0] & FLAG_COMPRESSED:
        return 'a segment is still compressed'
    for i, (name, _hdr) in enumerate(SEGMENTS):
        if produced[HASH_OFF[i]:HASH_OFF[i] + 32] != hashlib.sha256(after[name]).digest():
            return 'hash of %s does not match' % name
    return None


def ips(original, tighten=0, tighten_set=None, overlap=False, zero_spacing=False, invite=None,
        invite_buffer=False):
    """IPS bytes that turn the stock main into the patched one (one record per run of words).
    The letter-screen word is written only when `invite` is given (offsets are memory
    address + 0x100 in every segment)."""
    check_build(original)
    text = dict(nso_segments(original))['text']
    detect_full(text)
    invite_spacing(original)
    out = bytearray(b'PATCH')
    runs = []
    for addr, _old, new, _why in sorted(patches(tighten, tighten_set, overlap, zero_spacing, invite_buffer)):
        if runs and runs[-1][0] + 4 * len(runs[-1][1]) == addr:
            runs[-1][1].append(new)
        else:
            runs.append((addr, [new]))
    for addr, words in runs:
        data = b''.join(struct.pack('<I', w) for w in words)
        out += (addr + NSO_HEADER).to_bytes(3, 'big') + len(data).to_bytes(2, 'big') + data
    if invite is not None:
        out += (INVITE_SPACING_ADDR + NSO_HEADER).to_bytes(3, 'big') + (4).to_bytes(2, 'big') \
            + struct.pack('<i', _check_invite(invite))
    return bytes(out + b'EOF')


def _ips_records(data):
    """[(offset, raw record bytes, length it writes)] of an IPS file; RLE records kept whole."""
    if data[:5] != b'PATCH':
        raise ValueError('not an IPS file')
    pos, out = 5, []
    while data[pos:pos + 3] != b'EOF':
        off = int.from_bytes(data[pos:pos + 3], 'big')
        size = int.from_bytes(data[pos + 3:pos + 5], 'big')
        if size:
            end, length = pos + 5 + size, size
        else:                                                  # RLE: u16 count, u8 value
            end, length = pos + 8, int.from_bytes(data[pos + 5:pos + 7], 'big')
        out.append((off, data[pos:end], length))
        pos = end
        if pos + 3 > len(data):
            raise ValueError('IPS ends without EOF')
    return out


def merge_ips(existing, ours):
    """`ours` plus every record of `existing` that touches none of this tool's sites, so an
    IPS another tool shares (the mod has one per build id) keeps the other tool's words.
    A record of theirs overlapping one of ours is refused rather than guessed at."""
    sites = [(addr + NSO_HEADER, addr + NSO_HEADER + 4) for addr in list(_STOCK) + [INVITE_SPACING_ADDR]]
    theirs = [r for r in _ips_records(existing)
              if not any(r[0] < hi and lo < r[0] + r[2] for lo, hi in sites)]
    mine = _ips_records(ours)
    for o, _raw, n in theirs:
        for o2, _raw2, n2 in mine:
            if o < o2 + n2 and o2 < o + n:
                raise ValueError('IPS record at %#x overlaps one of ours at %#x' % (o, o2))
    body = b''.join(raw for _o, raw, _n in sorted(theirs + mine, key=lambda r: r[0]))
    return b'PATCH' + body + b'EOF', len(theirs)


def install(main_path, ips_bytes, title_id, mod_name, merge=False):
    appdata = os.environ.get('APPDATA')
    if not appdata:
        return '!! no APPDATA - cannot find the Ryujinx mods folder'
    dst_dir = os.path.join(appdata, 'Ryujinx', 'mods', 'contents', title_id, mod_name, 'exefs')
    os.makedirs(dst_dir, exist_ok=True)
    if main_path:
        with open(os.path.join(dst_dir, 'main'), 'wb') as fh:
            fh.write(open(main_path, 'rb').read())
    dst = os.path.join(dst_dir, BUILD_ID.upper() + '.ips')
    if merge and os.path.exists(dst):
        ips_bytes = merge_ips(open(dst, 'rb').read(), ips_bytes)[0]
    with open(dst, 'wb') as fh:
        fh.write(ips_bytes)
    return dst_dir


def main():
    ap = argparse.ArgumentParser(description='letters step by their own width (Reine des Fleurs exefs/main)')
    ap.add_argument('nso', help='the stock exefs/main of 0100B5800C0E4000 v0')
    ap.add_argument('out', nargs='?', help='where to write the patched main')
    ap.add_argument('--check', action='store_true', help='only say which state the file is in')
    ap.add_argument('--ips', metavar='PATH', help='write the IPS patch (a directory gets <BUILD ID>.ips)')
    ap.add_argument('--tighten', type=float, default=0.0, metavar='N',
                    help='take N columns of the font bitmap off every letter step on UI screens '
                         '(letters sit closer; story dialogue is untouched). 2 is safe for every '
                         'letter pair of a --stroke 2 font; default 0')
    ap.add_argument('--tighten-set', type=float, default=None, metavar='N',
                    help='the same for the flag-set path (the Option menu and screens that kerned '
                         'before); also makes ASCII letters step their drawn width. 0 = ASCII fix '
                         'only. Default: that path stays stock')
    ap.add_argument('--overlap', action='store_true',
                    help='draw a glyph wider than its step at its own width instead of squeezing it '
                         'into the step. Without it --tighten only makes letters narrower')
    ap.add_argument('--zero-spacing', action='store_true',
                    help='drop the per-object letter spacing (wide-set kana screens such as the '
                         'letter screen), as CxM-VI does')
    ap.add_argument('--invite-spacing', type=int, default=None, metavar='N',
                    help='h spacing of the letter screen (knights\' invitations), font units; stock '
                         '16, which is for kana. Default: stock')
    ap.add_argument('--invite-buffer', action='store_true',
                    help='let the letter screen show letters longer than 255 bytes (stock cuts them '
                         'there: the Vietnamese signature line went missing)')
    ap.add_argument('--merge-ips', action='store_true',
                    help='if the IPS file already exists, keep its records that touch none of this '
                         "tool's sites (another tool's patches in the same build-id IPS)")
    ap.add_argument('--install', action='store_true',
                    help='also copy into the Ryujinx mods exefs folder (game closed)')
    ap.add_argument('--title-id', default='0100b5800c0e4000')
    ap.add_argument('--mod-name', default='vn-translation')
    a = ap.parse_args()

    original = open(a.nso, 'rb').read()
    if a.check:
        st, n, m, o, z, ib = detect_full(dict(nso_segments(original))['text'])
        print('%s (tighten %g, tighten-set %s, overlap %s, zero-spacing %s, invite-spacing %d, '
              'invite-buffer %s)' % (st, n, m, o, z, invite_spacing(original), ib))
        return 0
    if not a.out and not a.ips:
        ap.error('give an output main, --ips, or --check')

    produced = None
    if a.out:
        produced, start = apply(original, a.tighten, a.tighten_set, a.overlap, a.zero_spacing,
                                a.invite_spacing, a.invite_buffer)
        bad = verify(original, produced, a.tighten, a.tighten_set, a.overlap, a.zero_spacing,
                     a.invite_spacing, a.invite_buffer)
        if bad:
            print('!! CHECK FAILED - %s' % bad)
            return 1
        os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
        with open(a.out, 'wb') as fh:
            fh.write(produced)
        print('%s: %s -> %d words, %s bytes -> %s' % (
            os.path.basename(a.nso), start,
            len(patches(a.tighten, a.tighten_set, a.overlap, a.zero_spacing, a.invite_buffer)),
            format(len(produced), ','), a.out))
    ips_bytes = ips(original, a.tighten, a.tighten_set, a.overlap, a.zero_spacing, a.invite_spacing,
                    a.invite_buffer)
    if a.ips:
        path = a.ips
        if os.path.isdir(path) or path.endswith(('/', '\\')):
            os.makedirs(path, exist_ok=True)
            path = os.path.join(path, BUILD_ID.upper() + '.ips')
        else:
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        out_bytes, kept = ips_bytes, 0
        if a.merge_ips and os.path.exists(path):
            out_bytes, kept = merge_ips(open(path, 'rb').read(), ips_bytes)
        with open(path, 'wb') as fh:
            fh.write(out_bytes)
        print('IPS: %d bytes -> %s%s' % (len(out_bytes), path,
                                          ' (kept %d records of the existing file)' % kept if a.merge_ips else ''))
    if a.install:
        print('installed: %s' % install(a.out, ips_bytes, a.title_id, a.mod_name, a.merge_ips))
    return 0


if __name__ == '__main__':
    sys.exit(main())
