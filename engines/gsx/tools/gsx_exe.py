#!/usr/bin/env python3
"""Patch the GSX engine (GSX 3.0, PersonA.exe) so that it can show Vietnamese.

  fonts    The engine lists the installed fonts once. Before that, a font file
           beside the exe is loaded for this process only. If the PC has no
           MS Mincho, the file's serif face is listed under that name, so the
           game's Mincho setting works.
  glyphs   One function draws a character and measures it. Latin characters
           (below U+0370, U+1E00-1FFF and the dashes – —) are taken from the file's faces, the
           serif one for Mincho and the sans one for the others; Japanese
           characters keep the font the game asked for.
  tops     A glyph was cut off at the top of its line, which cuts the marks of
           capitals such as "Ế"; now only the top of the layer cuts it.
  refresh  While a text is typed, only its line is drawn again; now 8 pixels
           above and below it are too.
  wrap     Lines break at any character. When a Latin word does not fit, the
           line now ends at the space before it.
  texts    Messages of the engine get new strings in the added section.

The addresses are those of the PersonA 1.01 exe; every patched place is checked
for the original bytes first.
"""
import os
import struct
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "yuris", "tools"))
from exepatch import (Asm, M, Pe, at, EAX, EBP, EBX, ECX, EDI, EDX, ESI, ESP,  # noqa: E402
                      JAE, JB, JE, JGE, JLE, JNE)

FONT_LIST, FONT_COUNT, LIST_FONTS = 0x4AAF94, 0x4AD028, 0x46AF39    # LOGFONTW, 0x5C each
WIDTHS = 0x4CA1D0                   # + 0x34 * character
GETOBJECT, LAST_FONT = 0x851A40, 0x851A44       # in the unused end of .data's last page
MINCHO = "ＭＳ 明朝"

PLACES = {                          # address: (original bytes, stub, bytes to replace)
    "fonts": (0x433AB1, "e883740300"),
    "glyphs": (0x42E3BB, "ff15d0f04700"),
    "refresh": (0x465B28, "ff7424488b4c24502b4c244c"),
    "wrap": (0x4670BD, "0fb7178b45ac"),
}
# first row of the glyph to draw = max(0, -(line top + glyph top)), was max(0, -glyph top)
TOPS = 0x466145, "85d27d0c8b8ee4a14c002b4dcc894d34", "8bca034d64f7d97e03894d3490909090"
REFRESH_MORE = 8


def _wide(s):
    return (s + "\0").encode("utf-16le")


class _Asm(Asm):
    """Asm whose mov and push also take the name of a label."""

    def __init__(self, origin):
        super().__init__(origin)
        self.names = []

    def imm32(self, v):
        if isinstance(v, str):
            self.names.append((len(self.b), v))
            v = 0
        super().imm32(v)

    def finish(self):
        for pos, name in self.names:
            struct.pack_into("<I", self.b, pos, self.labels[name])
        return super().finish()


def _code(origin, imports, font_file, serif, sans):
    a = _Asm(origin)
    slot = lambda name: at(imports[name])

    # void fonts(HDC), in place of the engine's own function, which it calls
    a.label("fonts")
    a.push(EBX), a.push(ESI), a.push(EDI)
    a.alu(5, ESP, 0x420)
    a.lea(EAX, M(ESP))
    a.push(0x1F0), a.push(EAX), a.push(0)
    a.call_mem(slot("GetModuleFileNameW"))
    a.lea(ECX, M(ESP, EAX, 2))
    a.label("folder")
    a.sub(ECX, 2)
    a.cmp_word(M(ECX), ord("\\"))
    a.jcc(JNE, "folder")
    a.mov(EDX, "file")
    a.label("name")
    a.add(ECX, 2)
    a.movzx_w(EAX, M(EDX))
    a.raw(0x66), a.mov(M(ECX), EAX)
    a.add(EDX, 2)
    a.test(EAX, EAX)
    a.jcc(JNE, "name")
    a.push("gdi32")
    a.call_mem(slot("LoadLibraryW"))
    a.mov(ESI, EAX)
    a.push("GetObjectW"), a.push(ESI)
    a.call_mem(slot("GetProcAddress"))
    a.mov(at(GETOBJECT), EAX)
    a.push("AddFontResourceExW"), a.push(ESI)
    a.call_mem(slot("GetProcAddress"))
    a.test(EAX, EAX)
    a.jcc(JE, "loaded")
    a.lea(ECX, M(ESP))
    a.push(0), a.push(0x10), a.push(ECX)        # FR_PRIVATE
    a.call_reg(EAX)
    a.label("loaded")
    a.add(ESP, 0x420)
    a.mov(EAX, M(ESP, disp=16))
    a.push(EAX)
    a.raw(0xE8), a.imm32(LIST_FONTS - (a.here + 4))
    a.pop(ECX)
    a.mov(ESI, "mincho")
    a.call("find")
    a.test(EAX, EAX)
    a.jcc(JNE, "listed")
    a.mov(ESI, "serif")
    a.call("find")
    a.test(EAX, EAX)
    a.jcc(JE, "listed")
    a.mov_byte(M(EAX, disp=0x17), 0x80)         # SHIFTJIS_CHARSET
    a.mov(EDX, "mincho")
    a.lea(ECX, M(EAX, disp=0x1C))
    a.call("copy")
    a.label("listed")
    a.pop(EDI), a.pop(ESI), a.pop(EBX)
    a.ret()

    # copy the string at edx to ecx
    a.label("copy")
    a.movzx_w(EAX, M(EDX))
    a.raw(0x66), a.mov(M(ECX), EAX)
    a.add(EDX, 2), a.add(ECX, 2)
    a.test(EAX, EAX)
    a.jcc(JNE, "copy")
    a.ret()

    # eax = the listed font whose name is the string at esi, or 0
    a.label("find")
    a.mov(EDI, at(FONT_LIST))
    a.mov(ECX, at(FONT_COUNT))
    a.label("find_next")
    a.test(ECX, ECX)
    a.jcc(JLE, "find_none")
    a.xor(EDX, EDX)
    a.label("find_same")
    a.movzx_w(EAX, M(ESI, EDX, 2))
    a.raw(0x66), a.cmp(M(EDI, EDX, 2, 0x1C), EAX)
    a.jcc(JNE, "find_other")
    a.inc(EDX)
    a.test(EAX, EAX)
    a.jcc(JNE, "find_same")
    a.mov(EAX, EDI)
    a.ret()
    a.label("find_other")
    a.add(EDI, 0x5C)
    a.dec(ECX)
    a.jmp("find_next")
    a.label("find_none")
    a.xor(EAX, EAX)
    a.ret()

    # SelectObject(HDC, HFONT) of the glyph function; its frame has the character at ebp+8
    a.label("glyphs")
    a.mov(EAX, M(EBP, disp=8))
    a.cmp(EAX, 0x370)
    a.jcc(JB, "latin")
    a.cmp(EAX, 0x1E00)
    a.jcc(JB, "select")
    a.cmp(EAX, 0x2000)
    a.jcc(JB, "latin")
    a.cmp(EAX, 0x2013)
    a.jcc(JB, "select")
    a.cmp(EAX, 0x2015)
    a.jcc(JAE, "select")
    a.label("latin")
    a.mov(EDX, at(GETOBJECT))
    a.test(EDX, EDX)
    a.jcc(JE, "select")
    a.mov(EAX, M(ESP, disp=8))
    a.sub(ESP, 0x5C)
    a.lea(ECX, M(ESP))
    a.push(ECX), a.push(0x5C), a.push(EAX)
    a.call_reg(EDX)
    a.test(EAX, EAX)
    a.jcc(JE, "unwind")
    a.mov(EDX, "sans")
    a.cmp_word(M(ESP, disp=0x1C + 6), ord(MINCHO[3]))
    a.jcc(JNE, "face")
    a.mov(EDX, "serif")
    a.label("face")
    a.lea(ECX, M(ESP, disp=0x1C))
    a.call("copy")
    a.mov_byte(M(ESP, disp=0x17), 1)            # DEFAULT_CHARSET
    a.raw(0xF7), a.modrm(3, M(ESP))             # neg lfHeight: the em, not the cell, has this height
    a.mov(EAX, at(LAST_FONT))
    a.test(EAX, EAX)
    a.jcc(JE, "create")
    a.push(EAX)
    a.call_mem(slot("DeleteObject"))
    a.label("create")
    a.lea(ECX, M(ESP))
    a.push(ECX)
    a.call_mem(slot("CreateFontIndirectW"))
    a.mov(at(LAST_FONT), EAX)
    a.test(EAX, EAX)
    a.jcc(JE, "unwind")
    a.mov(M(ESP, disp=0x5C + 8), EAX)
    a.label("unwind")
    a.add(ESP, 0x5C)
    a.label("select")
    a.jmp_mem(slot("SelectObject"))

    # The area to refresh: [esp+48] = first row, [esp+4c] = the row after the last
    a.label("refresh")
    a.mov(EAX, M(ESP, disp=0x48))
    a.sub(EAX, REFRESH_MORE)
    a.jcc(JGE, "below")
    a.xor(EAX, EAX)
    a.label("below")
    a.mov(ECX, M(ESP, disp=0x4C))
    a.add(ECX, REFRESH_MORE)
    a.cmp(ECX, M(EBX, disp=0x350))              # the height of the layer
    a.jcc(JLE, "inside")
    a.mov(ECX, M(EBX, disp=0x350))
    a.label("inside")
    a.sub(ECX, EAX)
    a.push(EAX)
    a.jmp_abs(0x465B34)

    # The character at edi does not fit: ebx = characters in the line so far,
    # [ebp-54] = line, [ebp-64] = width with this character
    a.label("wrap")
    a.movzx_w(EAX, M(EDI))
    a.cmp(EAX, 0x20)
    a.jcc(JE, "hang")
    a.cmp(EAX, 0x2E80)
    a.jcc(JAE, "break")
    a.push(ESI), a.push(EBX)
    a.mov(EDX, M(ESI, disp=0x2B0))
    a.mov(EAX, M(EBP, disp=-0x54))
    a.mov(EDX, M(EDX, EAX, 4))
    a.mov(ECX, EBX)
    a.add(EBX, EBX)
    a.sub(EBX, EDI)
    a.raw(0xF7), a.modrm(3, EBX)                # neg: ebx = edi - 2 * characters
    a.xor(ESI, ESI)
    a.label("back")
    a.test(ECX, ECX)
    a.jcc(JLE, "nowhere")
    a.movzx_w(EAX, M(EDX, ECX, 2, -2))
    a.cmp(EAX, 0x20)
    a.jcc(JE, "found")
    a.jcc(JB, "nowhere")
    a.cmp(EAX, 0x2E80)
    a.jcc(JAE, "found")
    a.raw(0x66), a.cmp(M(EBX, ECX, 2, -2), EAX)
    a.jcc(JNE, "nowhere")
    a.imul3(EAX, EAX, 0x34)
    a.add(ESI, M(EAX, disp=WIDTHS))
    a.dec(ECX)
    a.jmp("back")
    a.label("found")                            # the word starts at character ecx
    a.pop(EBX)
    a.mov(EAX, EBX)
    a.sub(EAX, ECX)
    a.jcc(JE, "here")
    a.movzx_w(EDX, M(EDI))
    a.imul3(EDX, EDX, 0x34)
    a.add(ESI, M(EDX, disp=WIDTHS))
    a.add(EAX, EAX)
    a.sub(EDI, EAX)
    a.mov(EBX, ECX)
    a.movzx_w(EDX, M(EDI))
    a.imul3(EDX, EDX, 0x34)
    a.sub(ESI, M(EDX, disp=WIDTHS))
    a.sub(M(EBP, disp=-0x64), ESI)
    a.label("here")
    a.pop(ESI)
    a.jmp("break")
    a.label("nowhere")
    a.pop(EBX), a.pop(ESI)
    a.label("break")
    a.mov(ECX, M(EBP, disp=-0x64))
    a.movzx_w(EDX, M(EDI))
    a.mov(EAX, M(EBP, disp=-0x54))
    a.jmp_abs(0x4670C3)
    a.label("hang")
    a.jmp_abs(0x467186)

    for name, raw in (("file", _wide(font_file)), ("gdi32", _wide("gdi32.dll")), ("mincho", _wide(MINCHO)),
                      ("serif", _wide(serif)), ("sans", _wide(sans)),
                      ("GetObjectW", b"GetObjectW\0"), ("AddFontResourceExW", b"AddFontResourceExW\0")):
        a.raw(bytes(-len(a.b) % 4))
        a.label(name)
        a.raw(raw)
    return a


def patch(exe, font_file, serif, sans, texts):
    """texts: {original message: new message}. -> the patched exe"""
    pe = Pe(exe)
    if any(name == b".vi" for name, *_ in pe.secs):
        raise ValueError("the exe is patched already")
    origin = pe.base + pe.image_size
    a = _code(origin, pe.imports(), font_file, serif, sans)
    text_places = []
    for old, new in texts.items():
        a.raw(bytes(-len(a.b) % 4))
        target = a.here
        a.raw(_wide(new))
        text_places += [(o, target) for o in _references(pe, old)]
    if pe.add_section(b".vi", a.finish(), 0x60000020) != origin:
        raise ValueError("the new section is not where its code expects it")
    for name, (va, old) in PLACES.items():
        old = bytes.fromhex(old)
        if pe.read(va, len(old)) != old:
            raise ValueError("%#x: this is not the exe the patch was made for" % va)
        op = 0xE8 if name in ("fonts", "glyphs") else 0xE9
        new = struct.pack("<Bi", op, a.labels[name] - (va + 5)).ljust(len(old), b"\x90")
        pe.d[pe.off(va):pe.off(va) + len(old)] = new
    va, old, new = TOPS
    if pe.read(va, 16) != bytes.fromhex(old):
        raise ValueError("%#x: this is not the exe the patch was made for" % va)
    pe.d[pe.off(va):pe.off(va) + 16] = bytes.fromhex(new)
    for o, target in text_places:
        struct.pack_into("<I", pe.d, o, target)
    return bytes(pe.d)


def _references(pe, text):
    """File offsets of the immediates in push/mov instructions that name this string."""
    raw, out = b"\0\0" + _wide(text), []
    _, _, _, code, size = pe.secs[0]
    at_ = pe.d.find(raw)
    while at_ >= 0:
        address = struct.pack("<I", pe.base + at_ + 2)      # raw and virtual places are equal in this exe
        o = pe.d.find(address, code, code + size)
        while o >= 0:
            if pe.d[o - 1] == 0x68 or 0xB8 <= pe.d[o - 1] <= 0xBF:
                out.append(o)
            o = pe.d.find(address, o + 1, code + size)
        at_ = pe.d.find(raw, at_ + 2)
    if not out:
        raise ValueError("no code uses the message: " + text)
    return out
