# -*- coding: utf-8 -*-
"""exepatch.py - give a YU-RIS game proportional letter spacing (kerning) and a private font.

    python exepatch.py --exe MonochromeWizard.exe --widths widths.json --out patched/MonochromeWizard.exe
        [--font-file VNMincho.ttf]

The engine draws story text one character at a time and puts every character at a fixed
position: half a cell for a single-byte character, a whole cell for a double-byte one, whatever
the glyph looks like. With Latin letters that gives gaps ("l i u") and cramped wide letters.
This patch keeps that fixed grid as the engine's own bookkeeping (line breaks, positions) but
moves each drawn character by the difference between its real width (widths.json, made by
buildfont.py) and the step the engine took, summed over the characters before it on the same
line. The step is read from the x values the engine asks for, not worked out from the font size:
the backlog lays its text out 13% tighter than the font cell says. Text longer than one
character per call (menus, labels) is advanced by the real widths directly.

A choice button's text is one such string. The script centres it by its grid width (bytes * cell / 2), which for a
Vietnamese choice is wider than the button, so the engine is asked for x = 0 and the text sits at the left edge. When
widths.json names a marker character (buildfont.py --choice-marker; applysheet.py puts it first in every choice) and a
string of several characters starts with it, hook 1 ignores that x and puts the string so that its real width is centred
on the middle of the button (--choice-center, 512: the buttons are as wide as the 1024 px window). The marker itself
is a blank glyph about a sixteenth of a pixel wide.
The same blank, drawn alone as the first character of a line, is what applysheet.py puts at the start of the
continuation lines of a quoted line: the engine indents each of them by the width of the first character of the line
before, so they must all start with one double-byte (full cell) blank. It has no width.

It only touches text drawn in a font whose face name begins with "VN" (the stand-in font from
buildfont.py), so every other font in the game behaves as before.

A speaker's name of more than 8 bytes is squeezed by the engine to a narrower cell and pushed to the right (see
NAME_CX below). Hook 1 puts such a name back at the left edge and draws it in the full cell, narrowed only when
its real width passes --name-width; hook 4 hands the engine that cell, hook 2 spaces the letters by it.

Four things are added to the exe, in a new section ".vnfix" (code, tables, line state):
    hook 1  the start of the draw-string routine: where the running x of the string begins
    hook 2  where the routine moves on to the next character of a string
    hook 3  (only with --font-file) the call that lists the installed fonts: first loads the
            font file next to the game as a private font, so it needs no installing in Windows
    hook 4  (unless --name-width 0) the read of the cell width of the character about to be drawn
The hooks are found by their exact bytes: another build of the game is refused, not guessed at.
The patched exe is written to --out; the original is never modified.
"""
import argparse
import json
import os
import struct
import sys

# ---------------------------------------------------------------- the game build this was made for
HOOK1 = 0x4276A7   # mov [esp+58h],eax ; mov edx,[esp+5Ch]       -> running x of a string starts
HOOK1_BYTES = bytes.fromhex('89442458 8b54245c')
HOOK1_BACK = 0x4276AF
HOOK2 = 0x42777D   # add [esp+58h],eax ; movzx esi,byte [ebp+edi] -> advance to the next character
HOOK2_BYTES = bytes.fromhex('01442458 0fb6743d00')
HOOK2_BACK = 0x427786
HOOK4 = 0x427710   # mov edx,[esi*4+5B8628h] -> the cell width of the character about to be drawn
HOOK4_BYTES = bytes.fromhex('8b14b528865b00')
HOOK4_BACK = 0x427717
SLOT = 0x5B8624         # current font slot
FONT_INDEX = 0x5B8604   # slot -> font index
FONT_NAMES = 0x5B85F4   # pointer to the array of face-name pointers
CELL_X = 0x5B8628       # slot -> cell width
CELL_Y = 0x5B8648       # slot -> cell height
LEAD = 0x59B4C0         # byte -> 1 when it starts a double-byte character

REF = 23                # widths.json is measured at this cell height
CENTER = 512            # the middle of a choice button, in pixels (the buttons are the width of the 1024 px window)
# A speaker's name is drawn in a cell NAME_CX wide and NAME_CY high (TD.SIZE(26, 26) as the engine fits it into the name
# box). Once it is longer than 8 bytes the engine squeezes the cell to 184 / bytes wide (never under 16) and moves the
# start of the name 6 * (22 - cell) pixels to the right (12, 24, 36 for 9, 10, 11 or more bytes). That suits a Japanese
# name, not a Vietnamese one: the letters were squeezed to a third and the name ran out of its box.
NAME_CX = 23
NAME_CY = 24
NAME_WIDTH = 208        # the widest a name may be drawn, in pixels (--name-width; 0 leaves the names to the engine).
                        # The name box shows about 217 px of it: a longer name is cut off at its right edge
NAME_MIN_CX = 14        # a name is never squeezed to a narrower cell than this
SECTION = b'.vnfix'
SEC_FLAGS = 0xE0000060  # code + initialised data, readable, writable, executable

# layout of the new section
CODE_SIZE, TAB1, KTAB, STATE, SCR, STRS, SEC_SIZE = 0x600, 0x600, 0x800, 0xC00, 0xD80, 0xE00, 0x1000
KTAB_MAX = 255
LINES = 16


class PatchError(Exception):
    pass


# ---------------------------------------------------------------- a small x86 assembler
class R(int):
    pass


EAX, ECX, EDX, EBX, ESP, EBP, ESI, EDI = (R(i) for i in range(8))


class M:
    """A memory operand [base + index*scale + disp]."""

    def __init__(self, base=None, index=None, scale=1, disp=0):
        self.base, self.index, self.scale, self.disp = base, index, scale, disp


class Asm:
    def __init__(self, origin):
        self.origin = origin
        self.b = bytearray()
        self.labels = {}
        self.fix = []        # (position, label, kind)

    @property
    def here(self):
        return self.origin + len(self.b)

    def label(self, name):
        assert name not in self.labels, name
        self.labels[name] = self.here

    def raw(self, *bs):
        for x in bs:
            self.b += bytes(x) if isinstance(x, (bytes, bytearray)) else bytes([x])

    def imm32(self, v):
        self.b += struct.pack('<I', v & 0xFFFFFFFF)

    def modrm(self, reg, rm):
        if isinstance(rm, R):
            self.b.append(0xC0 | reg << 3 | rm)
            return
        base, index, disp = rm.base, rm.index, rm.disp
        if index is None and base is None:
            self.b.append(reg << 3 | 5)
            self.imm32(disp)
            return
        if index is not None and index == ESP:
            raise PatchError('esp cannot be an index')
        if base is None:                      # [index*scale + disp32]
            self.b.append(reg << 3 | 4)
            self.b.append({1: 0, 2: 1, 4: 2, 8: 3}[rm.scale] << 6 | index << 3 | 5)
            self.imm32(disp)
            return
        if disp == 0 and base != EBP:
            mod = 0
        elif -128 <= disp <= 127:
            mod = 1
        else:
            mod = 2
        if index is None and base != ESP:
            self.b.append(mod << 6 | reg << 3 | base)
        else:
            self.b.append(mod << 6 | reg << 3 | 4)
            self.b.append({1: 0, 2: 1, 4: 2, 8: 3}[rm.scale] << 6 | (4 if index is None else index) << 3 | base)
        if mod == 1:
            self.b += struct.pack('<b', disp)
        elif mod == 2:
            self.imm32(disp)

    def mov(self, dst, src):
        if isinstance(dst, R) and isinstance(src, R):
            self.raw(0x89); self.modrm(src, dst)
        elif isinstance(dst, R) and isinstance(src, M):
            self.raw(0x8B); self.modrm(dst, src)
        elif isinstance(dst, M) and isinstance(src, R):
            self.raw(0x89); self.modrm(src, dst)
        elif isinstance(dst, R):
            self.raw(0xB8 + dst); self.imm32(src)
        elif isinstance(dst, M):
            self.raw(0xC7); self.modrm(0, dst); self.imm32(src)
        else:
            raise PatchError('mov?')

    def movzx_b(self, dst, src):
        self.raw(0x0F, 0xB6); self.modrm(dst, src)

    def movzx_w(self, dst, src):
        self.raw(0x0F, 0xB7); self.modrm(dst, src)

    def lea(self, dst, src):
        self.raw(0x8D); self.modrm(dst, src)

    def alu(self, op, dst, src):
        """op: 0 add, 1 or, 4 and, 5 sub, 6 xor, 7 cmp."""
        if isinstance(src, R):
            self.raw(op << 3 | 1); self.modrm(src, dst)
        elif isinstance(src, M):
            self.raw(op << 3 | 3); self.modrm(dst, src)
        elif -128 <= src <= 127:
            self.raw(0x83); self.modrm(op, dst); self.b += struct.pack('<b', src)
        else:
            self.raw(0x81); self.modrm(op, dst); self.imm32(src)

    def add(self, d, s): self.alu(0, d, s)
    def or_(self, d, s): self.alu(1, d, s)
    def and_(self, d, s): self.alu(4, d, s)
    def sub(self, d, s): self.alu(5, d, s)
    def xor(self, d, s): self.alu(6, d, s)
    def cmp(self, d, s): self.alu(7, d, s)

    def cmp_byte(self, mem, v):
        self.raw(0x80); self.modrm(7, mem); self.raw(v)

    def cmp_word(self, mem, v):
        self.raw(0x66, 0x81); self.modrm(7, mem); self.b += struct.pack('<H', v)

    def mov_byte(self, mem, v):
        self.raw(0xC6); self.modrm(0, mem); self.raw(v)

    def test(self, a, b):
        self.raw(0x85); self.modrm(b, a)

    def test_dx(self):
        self.raw(0x66, 0x85, 0xD2)            # test dx,dx

    def inc(self, r): self.raw(0x40 + r)
    def dec(self, r): self.raw(0x48 + r)

    def shift(self, op, r, n):                 # 4 shl, 5 shr, 7 sar
        self.raw(0xC1); self.modrm(op, r); self.raw(n)

    def shl(self, r, n): self.shift(4, r, n)
    def shr(self, r, n): self.shift(5, r, n)
    def sar(self, r, n): self.shift(7, r, n)

    def imul(self, dst, src):
        self.raw(0x0F, 0xAF); self.modrm(dst, src)

    def imul3(self, dst, src, v):
        self.raw(0x6B); self.modrm(dst, src); self.b += struct.pack('<b', v)

    def div(self, r):
        self.raw(0xF7); self.modrm(6, r)

    def push(self, v):
        if isinstance(v, R):
            self.raw(0x50 + v)
        else:
            self.raw(0x68); self.imm32(v)

    def pop(self, r): self.raw(0x58 + r)
    def pushad(self): self.raw(0x60)
    def popad(self): self.raw(0x61)
    def pushfd(self): self.raw(0x9C)
    def popfd(self): self.raw(0x9D)
    def ret(self): self.raw(0xC3)
    def nop(self): self.raw(0x90)

    def jcc(self, cc, label):                  # near conditional jump
        self.raw(0x0F, 0x80 | cc); self.fix.append((len(self.b), label)); self.imm32(0)

    def jmp(self, label):
        self.raw(0xE9); self.fix.append((len(self.b), label)); self.imm32(0)

    def call(self, label):
        self.raw(0xE8); self.fix.append((len(self.b), label)); self.imm32(0)

    def jmp_abs(self, va):
        self.raw(0xE9); self.imm32(va - (self.here + 4))

    def call_mem(self, mem):
        self.raw(0xFF); self.modrm(2, mem)

    def call_reg(self, r):
        self.raw(0xFF); self.modrm(2, r)

    def jmp_mem(self, mem):
        self.raw(0xFF); self.modrm(4, mem)

    def finish(self):
        for pos, label in self.fix:
            self.b[pos:pos + 4] = struct.pack('<i', self.labels[label] - (self.origin + pos + 4))
        return bytes(self.b)


JE, JNE, JB, JAE, JBE, JA = 0x4, 0x5, 0x2, 0x3, 0x6, 0x7
JL, JGE, JLE, JG = 0xC, 0xD, 0xE, 0xF         # signed
UNKNOWN = 0x7FFFFFFF                            # "this character has no width in widths.json"


def at(va):
    return M(disp=va)


# ---------------------------------------------------------------- the code that goes into the new section
def build_code(base, imports, with_font, marker=None, center=CENTER, name_width=NAME_WIDTH):
    """Machine code for the hooks. `base` is the virtual address of the section. marker: the Shift-JIS code of the
    character that makes hook 1 centre a whole string (see below), or None. name_width: see NAME_WIDTH (0 = off)."""
    a = Asm(base)
    T1, KT, ST, SC = base + TAB1, base + KTAB, base + STATE, base + SCR
    GW, WP, RR, KNOWN, LOADED, BLANK, FRESH = SC + 0, SC + 4, SC + 8, SC + 12, SC + 16, SC + 20, SC + 24
    RSUM, SHIFT, NAMECX = SC + 28, SC + 32, SC + 36      # NAMECX: the cell width a name is drawn in, 0 = as the table says

    def cellx(reg, label):                    # reg = the cell width in force (ecx = slot)
        if name_width:
            a.mov(reg, at(NAMECX)); a.test(reg, reg); a.jcc(JNE, label)
        a.mov(reg, M(index=ECX, scale=4, disp=CELL_X))
        if name_width:
            a.label(label)

    # ---- fontvn: eax = 1 when the font being drawn with is called "VN..."
    a.label('fontvn')
    a.mov(ECX, at(SLOT))
    a.mov(EAX, M(index=ECX, scale=4, disp=FONT_INDEX))
    a.mov(EDX, at(FONT_NAMES))
    a.test(EDX, EDX); a.jcc(JE, 'fv_no')
    a.mov(EDX, M(EDX, EAX, 4))
    a.test(EDX, EDX); a.jcc(JE, 'fv_no')
    a.cmp_word(M(EDX), 0x4E56)               # 'V','N'
    a.jcc(JNE, 'fv_no')
    a.mov(EAX, 1); a.ret()
    a.label('fv_no')
    a.xor(EAX, EAX); a.ret()

    # ---- widths: for the character at esi -> edi = bytes in it, [GW] = grid step, [WP] = real width
    # (both in 1/16 pixel), [KNOWN] = 1 when widths.json has the character
    a.label('widths')
    a.movzx_b(EAX, M(ESI))
    a.movzx_b(EDI, M(EAX, disp=LEAD))
    a.inc(EDI)
    a.mov(ECX, at(SLOT))
    cellx(EDX, 'wc1')
    a.imul(EDX, EDI)
    a.shr(EDX, 1)
    a.shl(EDX, 4)
    a.mov(at(GW), EDX)
    a.mov(at(WP), EDX)
    a.mov(M(disp=KNOWN), 0)
    a.mov(M(disp=BLANK), 0)
    a.cmp(EDI, 1)
    a.jcc(JNE, 'w_two')
    a.movzx_w(EDX, M(index=EAX, scale=2, disp=T1))
    a.jmp('w_have')
    a.label('w_two')
    a.movzx_b(EDX, M(ESI, disp=1))
    a.shl(EAX, 8)
    a.or_(EAX, EDX)                           # shift-jis code
    a.mov(EBX, KT)
    a.mov(ECX, M(EBX))
    a.xor(EDX, EDX)
    a.test(ECX, ECX); a.jcc(JE, 'w_have')
    a.label('w_k')
    a.mov(EDX, M(EBX, disp=4))
    a.xor(EDX, EAX)
    a.test_dx(); a.jcc(JE, 'w_found')
    a.add(EBX, 4)
    a.dec(ECX); a.jcc(JNE, 'w_k')
    a.xor(EDX, EDX); a.jmp('w_have')
    a.label('w_found')
    a.shr(EDX, 16)
    a.label('w_have')
    a.mov(EAX, EDX); a.shr(EAX, 15); a.and_(EAX, 1); a.mov(at(BLANK), EAX)   # bit 15: the glyph is blank
    a.and_(EDX, 0x7FFF)
    a.test(EDX, EDX); a.jcc(JE, 'w_done')
    a.mov(M(disp=KNOWN), 1)
    a.mov(ECX, at(SLOT))
    a.mov(EAX, M(index=ECX, scale=4, disp=CELL_Y))
    a.imul(EDX, EAX)                           # width * cell height / REF
    if name_width:                             # a name drawn in a cell NAMECX wide (of NAME_CX): squeezed to that
        a.mov(EBX, at(NAMECX)); a.test(EBX, EBX); a.jcc(JE, 'wy_plain')
        a.imul(EDX, EBX)
        a.add(EDX, REF * NAME_CX // 2)
        a.mov(EAX, EDX)
        a.xor(EDX, EDX)
        a.mov(ECX, REF * NAME_CX)
        a.div(ECX)
        a.jmp('wy_have')
        a.label('wy_plain')
    a.add(EDX, REF // 2)
    a.mov(EAX, EDX)
    a.xor(EDX, EDX)
    a.mov(ECX, REF)
    a.div(ECX)
    if name_width:
        a.label('wy_have')
    a.mov(at(WP), EAX)
    a.label('w_done')
    a.ret()

    # ---- center: esi = a whole string that starts with the marker. The script centres it by its grid width, which is
    # wider than a Vietnamese choice (the x it asks for is 0), so the x asked for is replaced: the string is drawn with
    # its real widths, centred on `center` ([esp+32]: the return address of this call is on the stack).
    if marker is not None:
        a.label('center')
        a.mov(M(disp=RSUM), 0)
        a.push(ESI)
        a.label('c_loop')
        a.movzx_b(EAX, M(ESI)); a.test(EAX, EAX); a.jcc(JE, 'c_done')
        a.call('widths')
        a.mov(EAX, at(WP)); a.add(M(disp=RSUM), EAX)    # a character without a width counts as its grid step
        a.add(ESI, EDI)
        a.jmp('c_loop')
        a.label('c_done')
        a.pop(ESI)
        a.mov(EAX, center * 32 + 16); a.sub(EAX, at(RSUM))
        a.sar(EAX, 5)                                   # middle - real width / 2, 1/16 px -> px, rounded
        a.mov(M(ESP, disp=28 + 4), EAX)
        a.ret()

    # ---- namefix: esi = a string of several characters. A speaker's name that the engine squeezed (the cell is NAME_CY
    # high and narrower than NAME_CX) is drawn in the full cell again, from where an unsqueezed name starts: the x asked
    # for is moved back by the 6 * (22 - cell) the engine added. Only when the name then would be wider than
    # NAME_WIDTH (real widths) is the cell narrowed, to NAME_WIDTH / width of its natural size, never under NAME_MIN_CX.
    # The cell table is left as the engine set it (a name is drawn in several passes, each one asks the table again, and
    # so does the next draw): the cell this string is drawn in is NAMECX, which hook 4 hands to the engine in place of
    # the table's value and hook 1 clears at the start of every string. hook 2 spaces the characters by the same cell,
    # so the letters and the gaps squeeze together.
    if name_width:
        a.label('namefix')
        a.mov(ECX, at(SLOT))
        a.mov(EAX, M(index=ECX, scale=4, disp=CELL_Y)); a.cmp(EAX, NAME_CY); a.jcc(JNE, 'nf_out')
        a.mov(EDX, M(index=ECX, scale=4, disp=CELL_X))
        a.cmp(EDX, NAME_CX); a.jcc(JAE, 'nf_out')           # the engine left it alone: a short name
        a.cmp(EDX, 8); a.jcc(JB, 'nf_out')                  # not a name cell after all
        a.mov(EAX, 22); a.sub(EAX, EDX); a.jcc(JG, 'nf_pos')
        a.xor(EAX, EAX); a.jmp('nf_sh')
        a.label('nf_pos')
        a.imul3(EAX, EAX, 6)
        a.label('nf_sh')
        a.mov(at(SHIFT), EAX)                               # what the engine added to x
        a.mov(at(NAMECX), NAME_CX)                          # measure the name in the full cell
        a.mov(M(disp=RSUM), 0)
        a.push(ESI)
        a.label('nf_loop')
        a.movzx_b(EAX, M(ESI)); a.test(EAX, EAX); a.jcc(JE, 'nf_done')
        a.call('widths')
        a.mov(EAX, at(WP)); a.add(M(disp=RSUM), EAX)
        a.add(ESI, EDI)
        a.jmp('nf_loop')
        a.label('nf_done')
        a.pop(ESI)
        a.mov(EAX, NAME_CX * name_width * 16)
        a.mov(ECX, at(RSUM)); a.test(ECX, ECX); a.jcc(JE, 'nf_nat')
        a.xor(EDX, EDX); a.div(ECX)                         # eax = cell that makes the name name_width wide
        a.cmp(EAX, NAME_CX); a.jcc(JAE, 'nf_nat')
        a.cmp(EAX, NAME_MIN_CX); a.jcc(JAE, 'nf_set')
        a.mov(EAX, NAME_MIN_CX); a.jmp('nf_set')
        a.label('nf_nat')
        a.mov(EAX, NAME_CX)
        a.label('nf_set')
        a.mov(at(NAMECX), EAX)
        a.mov(EAX, at(SHIFT)); a.sub(M(ESP, disp=28 + 4), EAX)   # x asked for, back to the start of the name
        a.label('nf_out')
        a.ret()

    # ---- hook 1: start of a string.  eax = x the script asked for.
    a.label('hook1')
    a.pushfd(); a.pushad()                    # [esp+28] = eax, original frame at esp+36
    if name_width:
        a.mov(at(NAMECX), 0)
    a.mov(ESI, M(ESP, disp=36 + 0x5C))
    a.test(ESI, ESI); a.jcc(JE, 'h1_out')
    a.call('fontvn'); a.test(EAX, EAX); a.jcc(JE, 'h1_out')
    a.movzx_b(EAX, M(ESI)); a.test(EAX, EAX); a.jcc(JE, 'h1_out')
    if marker is not None:                    # a string that starts with the marker and has more after it: centre it
        a.cmp_byte(M(ESI), marker >> 8); a.jcc(JNE, 'h1_nm')
        a.cmp_byte(M(ESI, disp=1), marker & 0xFF); a.jcc(JNE, 'h1_nm')
        a.cmp_byte(M(ESI, disp=2), 0); a.jcc(JE, 'h1_nm')     # the marker alone (the backlog draws one character a call)
        a.call('center'); a.jmp('h1_out')
        a.label('h1_nm')
    a.call('widths')
    a.cmp_byte(M(ESI, EDI, 1), 0); a.jcc(JNE, 'h1_multi')   # more than one character: hook 2 spaces those
    a.mov(EBX, M(ESP, disp=28))               # x asked for
    a.mov(EDX, M(ESP, disp=36 + 0x54))        # y
    a.mov(EBP, ST); a.mov(ECX, LINES)
    a.label('h1_s')                            # the line (y within 3) this character belongs to
    a.mov(EAX, M(EBP)); a.sub(EAX, EDX); a.add(EAX, 3); a.cmp(EAX, 6); a.jcc(JBE, 'h1_f')
    a.add(EBP, 24); a.dec(ECX); a.jcc(JNE, 'h1_s')
    a.mov(EAX, at(RR))                         # a new line: take the next slot
    a.imul3(EAX, EAX, 24); a.lea(EBP, M(EAX, disp=ST))
    a.mov(EAX, at(RR)); a.inc(EAX); a.and_(EAX, LINES - 1); a.mov(at(RR), EAX)
    a.mov(M(EBP), EDX)
    a.mov(M(EBP, disp=4), -10000); a.mov(M(EBP, disp=8), 0)
    a.mov(M(EBP, disp=12), 0); a.mov(M(EBP, disp=16), 0)
    # A character is drawn in several passes (an outline at x-1 / x+1, then the character itself) and the
    # first of them is at the exact x the script asked for. The line slot holds the character in progress:
    #   +4 A its x, +8 E what it adds to the drawn position (its real width), +12 D its drift, +16 its grid width.
    # The step the engine took from the last character to this one is read from the x values themselves
    # (x - A), because some screens (the backlog) lay text out with another size than the font cell says.
    a.label('h1_f')
    a.mov(EAX, EBX); a.sub(EAX, M(EBP, disp=4))   # eax = step from the character in progress
    a.lea(ECX, M(EAX, disp=2)); a.cmp(ECX, 4); a.jcc(JBE, 'h1_same')   # within 2 px: another pass of it
    a.lea(ECX, M(EAX, EAX, 1))                 # ecx = twice the step
    a.mov(EDX, M(EBP, disp=16))                # the grid width of the character before
    a.cmp(ECX, EDX); a.jcc(JL, 'h1_fresh')     # a step shorter than half of it, or backwards: a new line
    a.lea(EDX, M(EDX, EDX, 2, 2))              # 3 * grid + 2
    a.cmp(ECX, EDX); a.jcc(JG, 'h1_fresh')     # a step longer than one and a half of it: a gap, a new line
    a.mov(ECX, M(EBP, disp=12))                # drift so far
    a.mov(EDX, M(EBP, disp=8))
    a.cmp(EDX, UNKNOWN); a.jcc(JE, 'h1_nk')    # the character before has no known width: leave the drift
    a.add(ECX, EDX)
    a.mov(EDX, EAX); a.shl(EDX, 4); a.sub(ECX, EDX)
    a.label('h1_nk')
    a.mov(M(disp=FRESH), 0); a.jmp('h1_upd')
    a.label('h1_fresh')                        # a fresh line: no drift yet
    a.xor(ECX, ECX)
    a.mov(M(disp=FRESH), 1)
    a.label('h1_upd')                          # ecx = this character's drift: it becomes the one in progress
    a.mov(M(EBP, disp=4), EBX)
    a.mov(M(EBP, disp=12), ECX)
    a.mov(EAX, at(WP))
    a.cmp(at(KNOWN), 0); a.jcc(JNE, 'h1_k')
    a.mov(EAX, UNKNOWN); a.jmp('h1_e')
    a.label('h1_k')
    a.cmp(at(FRESH), 0); a.jcc(JE, 'h1_e')     # a blank at the start of a line (the stand-in space after an
    a.cmp(at(BLANK), 0); a.jcc(JE, 'h1_e')     # in-game line break) takes no room
    a.xor(EAX, EAX)
    a.label('h1_e')
    a.mov(M(EBP, disp=8), EAX)
    a.mov(EAX, at(GW)); a.shr(EAX, 4); a.mov(M(EBP, disp=16), EAX)
    a.jmp('h1_have')
    a.label('h1_same')                         # another pass of the character in progress: same drift
    a.mov(ECX, M(EBP, disp=12))
    a.label('h1_have')                         # ecx = drift in 1/16 pixel
    a.lea(EAX, M(ECX, disp=8)); a.sar(EAX, 4); a.add(EAX, EBX)
    a.mov(M(ESP, disp=28), EAX)                # x to draw at
    a.label('h1_out')
    a.popad(); a.popfd()
    a.mov(M(ESP, disp=0x58), EAX)              # the instructions the hook replaced
    a.mov(EDX, M(ESP, disp=0x5C))
    a.jmp_abs(HOOK1_BACK)

    a.label('h1_multi')                        # a string of several characters: a speaker's name may need namefix
    if name_width:
        a.call('namefix')
    a.jmp('h1_out')

    # ---- hook 2: moving on inside a string.  eax = the engine's advance for the character just drawn.
    a.label('hook2')
    a.pushfd(); a.pushad()                     # edi at [esp], ebp at [esp+8], eax at [esp+28]
    a.call('fontvn'); a.test(EAX, EAX); a.jcc(JE, 'h2_out')
    a.mov(ESI, M(ESP)); a.add(ESI, M(ESP, disp=8))
    a.movzx_b(EAX, M(ESI)); a.test(EAX, EAX); a.jcc(JE, 'h2_out')
    a.call('widths')
    a.cmp(at(KNOWN), 0); a.jcc(JE, 'h2_out')
    a.mov(EAX, at(WP)); a.add(EAX, 8); a.shr(EAX, 4)
    a.mov(M(ESP, disp=28), EAX)
    a.label('h2_out')
    a.popad(); a.popfd()
    a.add(M(ESP, disp=0x58), EAX)
    a.movzx_b(ESI, M(EBP, EDI, 1))
    a.jmp_abs(HOOK2_BACK)

    # ---- hook 4: the cell width of the character about to be drawn (replaces mov edx,[esi*4+CELL_X], esi = slot)
    if name_width:
        a.label('hook4')
        a.mov(EDX, at(NAMECX)); a.test(EDX, EDX); a.jcc(JNE, 'h4_out')
        a.mov(EDX, M(index=ESI, scale=4, disp=CELL_X))
        a.label('h4_out')
        a.jmp_abs(HOOK4_BACK)

    # ---- hook 3: load the font file privately before the game lists the installed fonts
    if with_font:
        a.label('hook3')
        a.cmp_byte(at(LOADED), 0); a.jcc(JNE, 'h3_go')
        a.mov_byte(at(LOADED), 1)
        a.pushad()
        a.push(base + STRS + 0)                # "gdi32.dll"
        a.call_mem(at(imports['LoadLibraryA']))
        a.push(base + STRS + 16)               # "AddFontResourceExA"
        a.push(EAX)
        a.call_mem(at(imports['GetProcAddress']))
        a.test(EAX, EAX); a.jcc(JE, 'h3_skip')
        a.push(0); a.push(0x10); a.push(base + STRS + 48)   # AddFontResourceExA(path, FR_PRIVATE, 0)
        a.call_reg(EAX)
        a.label('h3_skip')
        a.popad()
        a.label('h3_go')
        a.jmp_mem(at(imports['EnumFontFamiliesExA']))

    if len(a.b) > CODE_SIZE:
        raise PatchError('code section overflow (%d bytes)' % len(a.b))
    return a.finish(), a.labels


# ---------------------------------------------------------------- the PE file
class Pe:
    def __init__(self, data):
        self.d = bytearray(data)
        if self.d[:2] != b'MZ':
            raise PatchError('not an executable')
        self.pe = struct.unpack_from('<I', self.d, 0x3C)[0]
        if self.d[self.pe:self.pe + 4] != b'PE\0\0':
            raise PatchError('no PE header')
        self.nsec, = struct.unpack_from('<H', self.d, self.pe + 6)
        self.opt_size, = struct.unpack_from('<H', self.d, self.pe + 20)
        self.opt = self.pe + 24
        if struct.unpack_from('<H', self.d, self.opt)[0] != 0x10B:
            raise PatchError('not a 32-bit executable')
        self.base, = struct.unpack_from('<I', self.d, self.opt + 28)
        self.sec_align, self.file_align = struct.unpack_from('<II', self.d, self.opt + 32)
        self.image_size, = struct.unpack_from('<I', self.d, self.opt + 56)
        self.headers_size, = struct.unpack_from('<I', self.d, self.opt + 60)
        self.secs = []
        for i in range(self.nsec):
            o = self.opt + self.opt_size + i * 40
            name = bytes(self.d[o:o + 8]).rstrip(b'\0')
            vs, va, rs, rp = struct.unpack_from('<IIII', self.d, o + 8)
            self.secs.append((name, va, vs, rp, rs))

    def off(self, va):
        rva = va - self.base
        for name, sva, vs, rp, rs in self.secs:
            if sva <= rva < sva + rs:
                return rp + rva - sva
        raise PatchError('address %#x is not in the file' % va)

    def read(self, va, n):
        o = self.off(va)
        return bytes(self.d[o:o + n])

    def imports(self):
        """{function name: address of its import slot}."""
        d = self.d
        rva, size = struct.unpack_from('<II', d, self.opt + 96 + 8)
        out = {}
        o = self.off(self.base + rva)

        def rva_off(r):
            return self.off(self.base + r)
        while True:
            ilt, _, _, name, iat = struct.unpack_from('<IIIII', d, o)
            if not name:
                break
            p = rva_off(ilt or iat)
            slot = self.base + iat
            while True:
                v, = struct.unpack_from('<I', d, p)
                if not v:
                    break
                if not v & 0x80000000:
                    fn = bytes(d[rva_off(v) + 2:]).split(b'\0')[0].decode('ascii', 'replace')
                    out.setdefault(fn, slot)
                p += 4
                slot += 4
            o += 20
        return out

    def add_section(self, name, data, flags):
        end = self.opt + self.opt_size + self.nsec * 40
        if bytes(self.d[end:end + 40]) != bytes(40) or end + 40 > self.headers_size:
            raise PatchError('no room for another section header')
        va = (self.image_size + self.sec_align - 1) // self.sec_align * self.sec_align
        last_end = max(rp + rs for _, _, _, rp, rs in self.secs)
        if len(self.d) != last_end:
            raise PatchError('the file has data after its last section (a signature or overlay); not touched')
        rp = (len(self.d) + self.file_align - 1) // self.file_align * self.file_align
        vsize = len(data)
        rsize = (vsize + self.file_align - 1) // self.file_align * self.file_align
        self.d += bytes(rp - len(self.d))
        self.d += data + bytes(rsize - len(data))
        self.d[end:end + 40] = name.ljust(8, b'\0') + struct.pack('<IIIIIIHHI', vsize, va, rsize, rp, 0, 0, 0, 0, flags)
        struct.pack_into('<H', self.d, self.pe + 6, self.nsec + 1)
        new_image = (va + vsize + self.sec_align - 1) // self.sec_align * self.sec_align
        struct.pack_into('<I', self.d, self.opt + 56, new_image)
        struct.pack_into('<I', self.d, self.opt + 64, 0)       # checksum: unused for an exe
        self.nsec += 1
        return self.base + va


def find_calls(pe, slot):
    """Addresses of every `call dword ptr [slot]` (FF 15 slot) in the file's code section."""
    name, va, vs, rp, rs = pe.secs[0]
    blob = bytes(pe.d[rp:rp + rs])
    pat = b'\xff\x15' + struct.pack('<I', slot)
    out = []
    i = blob.find(pat)
    while i >= 0:
        out.append(pe.base + va + i)
        i = blob.find(pat, i + 1)
    return out


def load_widths(path):
    with open(path, encoding='utf-8') as f:
        w = json.load(f)
    if w.get('ref') != REF:
        raise PatchError('widths.json was measured at cell %s, this patch expects %d' % (w.get('ref'), REF))
    single = {int(k): int(v) for k, v in w['single'].items()}
    double = {int(k): int(v) for k, v in w['double'].items()}
    if any(not 1 <= k <= 255 for k in single) or any(not 0x8140 <= k <= 0xFFFC for k in double):
        raise PatchError('widths.json holds a character code outside the Shift-JIS range')
    if any(not 1 <= v <= 0x7FFF for v in list(single.values()) + list(double.values())):
        raise PatchError('widths.json holds a width outside 1/16 .. 2047 pixels')
    if len(double) > KTAB_MAX:
        raise PatchError('%d double-byte characters in widths.json, the patch holds %d' % (len(double), KTAB_MAX))
    for k in w.get('blank', []):                 # blank glyphs (spaces): bit 15 of the width
        for tab in (single, double):
            if k in tab:
                tab[k] |= 0x8000
    return single, double


def load_marker(path):
    """The Shift-JIS code of the centring marker widths.json names (buildfont.py --choice-marker), or None."""
    with open(path, encoding='utf-8') as f:
        m = json.load(f).get('marker')
    if m is None:
        return None
    m = int(m)
    if not 0x8140 <= m <= 0xFFFC:
        raise PatchError('the marker in widths.json is not a double-byte Shift-JIS code')
    return m


def patch(exe_bytes, single, double, font_file=None, marker=None, center=CENTER, name_width=NAME_WIDTH):
    if marker is not None and marker not in double:
        raise PatchError('the marker %04X has no width in widths.json' % marker)
    pe = Pe(exe_bytes)
    if pe.read(HOOK1, 8) != HOOK1_BYTES or pe.read(HOOK2, 9) != HOOK2_BYTES or pe.read(HOOK4, 7) != HOOK4_BYTES:
        raise PatchError('the exe is not the build this patch was made for (hook sites differ), or it is already patched')
    if any(name == SECTION for name, *_ in pe.secs):
        raise PatchError('the exe already has a %s section' % SECTION.decode())
    imp = pe.imports()
    need = ['EnumFontFamiliesExA', 'LoadLibraryA', 'GetProcAddress'] if font_file else []
    missing = [n for n in need if n not in imp]
    if missing:
        raise PatchError('the exe does not import ' + ', '.join(missing))
    enum_sites = []
    if font_file:
        enum_sites = find_calls(pe, imp['EnumFontFamiliesExA'])   # the game lists the fonts twice: to count, to fill
        if not 1 <= len(enum_sites) <= 4:
            raise PatchError('expected the call to EnumFontFamiliesExA once or twice, found %d' % len(enum_sites))
    # the section is built for the address it will get
    va = pe.base + (pe.image_size + pe.sec_align - 1) // pe.sec_align * pe.sec_align
    code, labels = build_code(va, imp, bool(font_file), marker, center, name_width)
    sec = bytearray(SEC_SIZE)
    sec[:len(code)] = code
    for b, w in single.items():
        struct.pack_into('<H', sec, TAB1 + 2 * b, w)
    struct.pack_into('<I', sec, KTAB, len(double))
    for i, (k, w) in enumerate(sorted(double.items())):
        struct.pack_into('<I', sec, KTAB + 4 + 4 * i, k | w << 16)
    for i in range(LINES):                      # every line slot starts out unused
        struct.pack_into('<I', sec, STATE + 24 * i, 0x80000000)
    if font_file:
        enc = font_file.encode('cp932')
        if len(enc) > SEC_SIZE - STRS - 48 - 1:
            raise PatchError('font file name too long')
        sec[STRS:STRS + 10] = b'gdi32.dll\0'
        sec[STRS + 16:STRS + 16 + 19] = b'AddFontResourceExA\0'
        sec[STRS + 48:STRS + 48 + len(enc) + 1] = enc + b'\0'
    got = pe.add_section(SECTION, bytes(sec), SEC_FLAGS)
    assert got == va, (got, va)
    # now the hooks: a jump into the section, padded with nops up to the end of whole instructions
    def jump(site, length, target):
        o = pe.off(site)
        pe.d[o:o + length] = b'\xe9' + struct.pack('<i', target - (site + 5)) + b'\x90' * (length - 5)
    jump(HOOK1, 8, labels['hook1'])
    jump(HOOK2, 9, labels['hook2'])
    if name_width:
        jump(HOOK4, 7, labels['hook4'])
    for site in enum_sites:
        o = pe.off(site)
        pe.d[o:o + 6] = b'\xe8' + struct.pack('<i', labels['hook3'] - (site + 5)) + b'\x90'
    return bytes(pe.d), code, labels


def main(argv=None):
    ap = argparse.ArgumentParser(description='Proportional letter spacing (and an optional private font) for a YU-RIS game exe.')
    ap.add_argument('--exe', required=True, help="the game's original .exe (never modified)")
    ap.add_argument('--widths', required=True, help='widths.json from buildfont.py')
    ap.add_argument('--out', required=True, help='where to write the patched .exe')
    ap.add_argument('--font-file', metavar='NAME', help='font file beside the game exe to load as a private font (e.g. VNMincho.ttf)')
    ap.add_argument('--choice-center', type=int, default=CENTER, metavar='PX', help='x of the middle of a choice button (default %d)' % CENTER)
    ap.add_argument('--name-width', type=int, default=NAME_WIDTH, metavar='PX', help='the widest a speaker name is drawn, in pixels; '
                    'a longer name is squeezed to fit, and a name of more than 8 bytes is no longer pushed right by the engine '
                    '(default %d; 0 leaves the names to the engine)' % NAME_WIDTH)
    ap.add_argument('--listing', action='store_true', help='print a disassembly of the added code (needs capstone)')
    a = ap.parse_args(argv)
    if os.path.realpath(a.exe) == os.path.realpath(a.out):
        raise SystemExit('--out must not be the original exe')
    try:
        single, double = load_widths(a.widths)
        marker = load_marker(a.widths)
        with open(a.exe, 'rb') as f:
            data = f.read()
        new, code, labels = patch(data, single, double, a.font_file, marker, a.choice_center, a.name_width)
    except PatchError as e:
        raise SystemExit('exepatch: %s' % e)
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(a.out, 'wb') as f:
        f.write(new)
    print('patched exe written: %s (%d -> %d bytes); %d single-byte, %d double-byte widths%s%s' % (
        a.out, len(data), len(new), len(single), len(double), '; private font ' + a.font_file if a.font_file else '',
        '; choices centred on x=%d (marker %04X)' % (a.choice_center, marker) if marker is not None else ''))
    if a.listing:
        import capstone
        md = capstone.Cs(capstone.CS_ARCH_X86, capstone.CS_MODE_32)
        names = {v: k for k, v in labels.items()}
        for ins in md.disasm(code, min(labels.values())):
            if ins.address in names:
                print('%s:' % names[ins.address])
            print('  %08x  %-6s %s' % (ins.address, ins.mnemonic, ins.op_str))
    return 0


if __name__ == '__main__':
    sys.exit(main())
