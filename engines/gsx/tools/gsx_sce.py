#!/usr/bin/env python3
"""Compiled scenario of the GSX engine (<game>.sce after CRPT): its strings.

Header, u32: 0x14 code words, 0x18 functions, 0x1C bytes of labels, 0x20 bytes
of the string pool, which ends the file. For each function that has strings the
pool holds u32 function id, u32 UTF-16 units, NUL-separated UTF-16 strings. The
code names a string by its index in the function, so a string may change its
length freely. The code is u32 words: 3, (value << 16 | type) passes an argument
(type 0x20 a string, 0x21 a number) and 4, (function << 16 | 0x25) calls.

The function table and the window's menu are fixed records in the engine's data
area; their places are those of the build this was written for and are checked
on load.

Usage: gsx_sce.py <game.sce>     list the strings of every function
"""
import struct
import sys

import gsx_crypt

FUNCTIONS = 0x8C4D0     # 0x80 each: u32 id, u32 code offset; the name is 0x60 bytes before
MENU = 0x77304          # 0x100 each: text (0x80 bytes), internal name at +0x84
MENU_ROWS = 72
MENU_TEXT = 0x80
STRING, NUMBER, CALL = 0x20, 0x21, 0x25


def _text(raw):
    return raw.decode("utf-16le", "surrogatepass").split("\0")[0]


class SCE:
    def __init__(self, data):
        self.header = data[:32]
        plain, self.padding = gsx_crypt.decrypt(data)
        if plain[:4] != b"GSCE":
            raise ValueError("not a compiled GSX scenario")
        self.functions, size = struct.unpack_from("<I4xI", plain, 0x18)
        self.body = bytearray(plain[:len(plain) - size])
        self.names = []
        for i in range(self.functions):
            o = FUNCTIONS + 0x80 * i
            if struct.unpack_from("<I", plain, o)[0] != i:
                raise ValueError("the function table is not where it is expected")
            self.names.append(_text(plain[o - 0x60:o]))
        self.strings = {}
        o = len(self.body)
        while o < len(plain):
            function, units = struct.unpack_from("<II", plain, o)
            o += 8
            text = plain[o:o + 2 * units].decode("utf-16le", "surrogatepass")
            if len(plain) < o + 2 * units or not text.endswith("\0") or function in self.strings:
                raise ValueError("the string pool is damaged")
            self.strings[function] = text[:-1].split("\0")
            o += 2 * units

    def code(self, function):
        """-> start and end of the function's code in the body."""
        if function + 1 < self.functions:
            return tuple(struct.unpack_from("<I", self.body, FUNCTIONS + 0x80 * f + 4)[0] for f in (function, function + 1))
        labels, = struct.unpack_from("<I", self.body, 0x1C)
        return struct.unpack_from("<I", self.body, FUNCTIONS + 0x80 * function + 4)[0], len(self.body) - labels

    def calls(self, function):
        """-> [(called function, [(place, type, value)])] of a function, in code order; only
        arguments that are constants are listed. For set_argument, place names one of them."""
        first, end = self.code(function)
        words = struct.unpack_from("<%dI" % ((end - first) // 4), self.body, first)
        out, given = [], []
        for i, (word, following) in enumerate(zip(words, words[1:])):
            value, kind = following >> 16, following & 0xFFFF
            if word == 3 and kind in (STRING, NUMBER):
                given.append((first + 4 * (i + 1), kind, value))
            elif word == 4 and kind == CALL:
                out.append((value, given))
                given = []
        return out

    def set_argument(self, function, place, text):
        """Pass another string at one place of the code; other uses of the old one stay."""
        strings = self.strings[function]
        if text not in strings:
            strings.append(text)
        struct.pack_into("<I", self.body, place, strings.index(text) << 16 | STRING)

    def move(self, function, codes, end):
        """Write the code (u32 words) of some functions that follow each other, up to `end`. The
        game reads them one after the other, so they have to fill the space."""
        place = self.code(function)[0]
        if place + 4 * sum(map(len, codes)) != end:
            raise ValueError("the code does not fill the space")
        for f, words in enumerate(codes, function):
            struct.pack_into("<I", self.body, FUNCTIONS + 0x80 * f + 4, place)
            struct.pack_into("<%dI" % len(words), self.body, place, *words)
            place += 4 * len(words)

    def menu(self):
        """-> [text] of the menu rows, "" where a row is a separator or an end."""
        return [_text(self.body[o:o + MENU_TEXT]) for o in self._rows()]

    def set_menu(self, texts):
        for o, text in zip(self._rows(), texts, strict=True):
            raw = text.encode("utf-16le")
            if len(raw) + 2 > MENU_TEXT:
                raise ValueError("menu text is too long: " + text)
            self.body[o:o + MENU_TEXT] = raw.ljust(MENU_TEXT, b"\0")

    @staticmethod
    def _rows():
        return range(MENU, MENU + 0x100 * MENU_ROWS, 0x100)

    def build(self):
        pool = bytearray()
        for function, strings in self.strings.items():
            if any("\0" in s for s in strings):
                raise ValueError("a string holds a NUL")
            raw = ("\0".join(strings) + "\0").encode("utf-16le", "surrogatepass")
            pool += struct.pack("<II", function, len(raw) // 2) + raw
        struct.pack_into("<I", self.body, 0x20, len(pool))
        return gsx_crypt.encrypt(bytes(self.body + pool), self.padding, self.header)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: gsx_sce.py <game.sce>")
    raw = open(sys.argv[1], "rb").read()
    sce = SCE(raw)
    if sce.build() != raw:
        sys.exit("round trip failed")
    for f, strings in sce.strings.items():
        for i, s in enumerate(strings):
            print("%d\t%s\t%d\t%r" % (f, sce.names[f], i, s))
