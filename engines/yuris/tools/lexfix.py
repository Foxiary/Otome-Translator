# -*- coding: utf-8 -*-
"""lexfix.py - teach the scenario lexer of a YU-RIS ("eris") game to read half-width katakana.

Monochrome Wizard does not read its story with the engine's own parser. The story lines are cut
into tokens by a script (es.SCENARIO.LEXER, in ysbin.ypf) that treats as one word:

    Shift-JIS double-byte characters (lead byte 0x81-0x9F, 0xE0-0xFC)  and  A-Z a-z 0-9 _ . /

and ends the word at anything else: a space, a comma, a bracket ... and a half-width katakana,
which is a single byte 0xA1-0xDF. The player only ever sees the first word of a text line (the
line is handed to the text engine one word at a time and only the first is used), so a translation
whose words are separated by spaces shows just its first word.

The patch tools use half-width katakana as stand-ins for letters that Shift-JIS cannot hold
(applysheet.py --map), and map the space and the punctuation to stand-ins as well, so that a
translated line is one word to the lexer, as a Japanese line is. For that the lexer has to count
the half-width katakana as word characters. The script tests this in two places:

    @ac0 is the lead byte (character code / 256), @ac1 the low byte
    start of a word:   (ac0 >= 129 & ac0 <= 159) | (ac0 >= 224 & ac0 <= 252)
    inside a word:     acc = ac8[ac0] + ac9[(ac0 = 0) * ac1]        (two lookup tables)

and this module adds   (ac0 = 0) & (ac1 >= 161) & (ac1 <= 223)   to both. No Japanese line of the
game contains a half-width katakana, so nothing that already works changes (checked by
test_yuris.py and by the tool itself: it only edits a script when it finds the two expressions
exactly as above).

The expressions are token streams, see ystb.py: 'H' variable, 'B' / 'W' number, 'V' array and its
closing ')', and the operators = Z (>=) S (<=) & | * +.
"""
import struct

import ystb


def tok(kind, payload=b''):
    return kind + struct.pack('<H', len(payload)) + payload


def var(vid):
    return tok(b'H', b'\x40' + struct.pack('<H', vid))


def num(n):
    return tok(b'B', struct.pack('<b', n)) if -128 <= n < 128 else tok(b'W', struct.pack('<h', n))


EQ, GE, LE, AND, OR, MUL, ADD = (tok(c) for c in (b'=', b'Z', b'S', b'&', b'|', b'*', b'+'))
LOW, HIGH = 0xA1, 0xDF   # half-width katakana, the single-byte part of Shift-JIS


def katakana(ac0, ac1):
    """(ac0 = 0) and (ac1 in 0xA1..0xDF), as postfix tokens that leave a 0 / 1 on the stack."""
    return (var(ac0) + num(0) + EQ + var(ac1) + num(LOW) + GE + var(ac1) + num(HIGH) + LE + AND + AND)


def word_start(ac0):
    """The lexer's test for the first character of a word: a Shift-JIS lead byte."""
    return (var(ac0) + num(0x81) + GE + var(ac0) + num(0x9F) + LE + AND +
            var(ac0) + num(0xE0) + GE + var(ac0) + num(0xFC) + LE + AND + OR)


def word_char(ac8, ac9, ac0, ac1):
    """acc = ac8[ac0] + ac9[(ac0 = 0) * ac1]"""
    return (tok(b'V', b'\x40' + struct.pack('<H', ac8)) + var(ac0) + tok(b')', b'\x00') +
            tok(b'V', b'\x40' + struct.pack('<H', ac9)) + var(ac0) + num(0) + EQ + var(ac1) + MUL + tok(b')', b'\x00') + ADD)


# The variable numbers of the lexer's lead byte, low byte and the two lookup tables.
AC0, AC1, AC8, AC9 = 0xAC0, 0xAC1, 0xAC8, 0xAC9


def find(y):
    """([argument index of the word-start test], [argument indexes of the word-character
    expression]) in script y (an ystb.Ystb), or two empty lists."""
    start, inside = [], []
    s_sig, w_sig = word_start(AC0), word_char(AC8, AC9, AC0, AC1)
    for ai, a in enumerate(y.args):
        if a[1] != 1 or not (a[0] == 0):
            continue
        t = y.token(ai)
        if t == s_sig:
            start.append(ai)
        elif t == w_sig:
            inside.append(ai)
    return start, inside


def patch(scripts):
    """Patch the lexer in {script name: Ystb}. -> number of expressions changed (0 when this
    game's lexer is not the one this module knows). Nothing is changed unless both kinds are found."""
    found = {}
    for name, y in scripts.items():
        s, w = find(y)
        if s or w:
            found[name] = (s, w)
    if not found or not any(s for s, _ in found.values()) or not any(w for _, w in found.values()):
        return 0
    n = 0
    for name, (s, w) in found.items():
        y = scripts[name]
        for ai in s:
            y.new[ai] = word_start(AC0) + katakana(AC0, AC1) + OR
            n += 1
        for ai in w:
            y.new[ai] = word_char(AC8, AC9, AC0, AC1) + katakana(AC0, AC1) + ADD
            n += 1
    return n


def is_patched(y):
    """True when script y (parsed from a written file) holds the extended expressions."""
    for ai in range(len(y.args)):
        t = y.token(ai)
        if t == word_start(AC0) + katakana(AC0, AC1) + OR or t == word_char(AC8, AC9, AC0, AC1) + katakana(AC0, AC1) + ADD:
            return True
    return False
