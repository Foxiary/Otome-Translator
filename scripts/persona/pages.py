#!/usr/bin/env python3
"""Room for the long texts of PersonA: a second message box, titles that scroll, smaller choices.

The message box has room for three lines; a fourth is drawn over the buttons.
Texts.split puts PAGE where such a line goes on in another box, at the end of a
sentence if it can. The calls of the story stay as they are, so saves do too:
MSG, MSG_Alias, MSGW and MSGM pass their text through a new function that calls
MSG_Sub or MSGW_Sub once for every part. The voice is played with the first.

A plate of the memory list has room for a short scene title. Texts.title marks a
longer one with PAGE, and a thread of the scenario moves it through the plate,
pixel by pixel: it shows the letters that are wholly inside and fills both ends
with blanks of the font (gsx_font.BLANKS).

A long choice gets smaller letters, and so do all endings if one of them is long.

add_functions(sce, face) puts the new functions in the place of some that nothing
calls: MSG_Mixed, MSGT, MSGM_PF, MSGW_PF and SetMaxCharCount; some more are
emptied to make room.
"""
import os
import re
import struct
import sys

sys.path[:0] = [os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "engines", "gsx", "tools")]
from gsx_code import (ADD, CODE, DIVIDE, EQUAL, INT, JUMP, LAST, LENGTH, LESS, LINE, MIDDLE, MODULO, MOVE, NOTHING,  # noqa: E402
                      OBJECT, OBJECT_NUMBER, OTHER, RESIZE, SET_FONT, SET_TEXT, SLEEP, START_THREAD, STR, SUBTRACT, FUNCTION, Function, call, text,
                      variable)
from gsx_font import BLANK_SIZE, BLANKS  # noqa: E402

PAGE = "\x0c"
LINES = 3
LINE_WIDTH = 29.5                                   # em; the box has 30
SIGNS = ("\x05\u8000\u8000\u8de7", "\x05\u8000\u8000\u8de6")    # the heroine's names, which the player may change:
NAME = "Maximilienne"                               # measured as a long one
SENTENCE = re.compile(r"(?<!\bMr)(?<!\bMrs)(?<!\bMs)(?<!\bDr)(?<!\bSt)[.?!…][\"'”’)\]]*[ \b]")
PAUSE = re.compile(r"(?:[,;:—–]|\.\.\.)[\"'”’)\]]*[ \b]")
SPACE = re.compile(r"[ \b]")

PLATE = 236         # pixels a title may take in the memory list
TITLE_SIZE = BLANK_SIZE         # its letters, which stand one pixel apart
WINDOW = 228        # pixels of a title that scrolls
GAP = "          "  # before it starts again
STEP, REST = 20, 12     # milliseconds between two pixels, to which drawing adds as much; steps before it moves
ENDING, ENDING_SIZE = 326, 24   # pixels for an ending, and its letters
CHOICE = 398        # pixels for a choice
CHOICE_SIZES = (0, 10, 20), (46, 8, 16), (56, 7, 14)        # from this length on: size, which is this many pixels
CODED = 0x100       # in a string, a width of n pixels is the character n + CODED
LATIN, MORE_LATIN = range(0x20, 0x180), range(0x1E00, 0x1F00)       # letters whose width the scenario knows


class Texts:
    def __init__(self, faces):
        """faces: [{character: width in em}], the serif one first; the player can choose any for the messages."""
        self.faces = faces

    def lines(self, string):
        """-> lines that a message takes in the wider face"""
        for sign in SIGNS:
            string = string.replace(sign, NAME)
        return max(self._lines(string, face) for face in self.faces)

    @staticmethod
    def _lines(string, face):
        count = 0
        for part in string.split("\b"):
            count += 1
            line = -face[" "]
            for word in part.split(" "):
                width = sum(face.get(c, 1) for c in word)     # others are Japanese: a whole cell
                line += face[" "] + width
                if line > LINE_WIDTH and line > width:
                    count += 1
                    line = width
        return count

    def split(self, string):
        if self.lines(string) <= LINES:
            return string
        for wanted in SENTENCE, PAUSE, SPACE:
            parts = [(string[:m.end() - 1], string[m.end():]) for m in wanted.finditer(string)]
            if wanted is SENTENCE:                  # "..." may stand inside one
                parts = [p for p in parts if not re.sub(r"^\W+", "", p[1])[:1].islower()]
            parts = [p for p in parts if self.lines(p[0]) <= LINES and p[1]]
            whole = [p for p in parts if self.lines(p[1]) <= LINES]
            if whole:
                return PAGE.join(min(whole, key=lambda p: abs(len(p[0]) - len(p[1]))))
            if parts and wanted is not SPACE and len(parts[-1][0]) > len(string) / 4:
                return parts[-1][0] + PAGE + self.split(parts[-1][1])
        if not parts:
            raise ValueError("a word is wider than the message box: %r" % string)
        return parts[-1][0] + PAGE + self.split(parts[-1][1])

    def title(self, string):
        """-> what the memory list gets; PAGE before a title that has to scroll"""
        return PAGE * (sum(pixels(self.faces[0], c) for c in string) > PLATE) + string


    def choice(self, string):
        """-> the choice; a wide one with empty letters at its end, because the scenario goes by the length"""
        width = max(sum(face.get(c, 1) for c in string) for face in self.faces)
        for (length, _, height), after in zip(CHOICE_SIZES, [s[0] for s in CHOICE_SIZES[1:]] + [len(string) + 1]):
            if len(string) < after and width * height <= CHOICE:
                return string.ljust(length, chr(BLANKS[0]))
        raise ValueError("no room for the choice %r" % string)

    def long_ending(self, endings):
        return any(sum(self.faces[0].get(c, 1) for c in e) * ENDING_SIZE > ENDING for e in endings)


def pixels(face, character):
    return round(face.get(character, 1) * TITLE_SIZE) + 1


def paged(target, types, place, voice=None):
    """A function with the parameters of `target` that calls it for each part of parameter `place`."""
    names = ["p%d" % i for i in range(len(types))]
    string = names[place]
    f = Function(dict(zip(names, types)), {"at": INT, "length": INT, "next": INT, "rest": INT, "part": STR})
    f.mark("again")
    f.do(LENGTH, string)
    f.let("length", LAST)
    f.let("at", 0)
    f.mark("look")
    f.jump("last", unless=["at", "length", LESS])
    f.do(MIDDLE, string, "at", 1)
    f.let("part", LAST)
    f.do(CODE, "part")
    f.let("next", LAST)
    f.jump("other", unless=["next", ord(PAGE), EQUAL])
    f.do(MIDDLE, string, 0, "at")
    f.let("part", LAST)
    f.let("next", "at", 1, ADD)
    f.let("rest", "length", "next", SUBTRACT)
    f.do(MIDDLE, string, "next", "rest")
    f.let(string, LAST)
    f.call(target, *("part" if n == string else n for n in names))
    if voice is not None:
        f.let(names[voice], text(0))
    f.jump("again")
    f.mark("other")
    f.let("at", "at", 1, ADD)
    f.jump("look")
    f.mark("last")
    f.call(target, *names)
    return f


# DebugSceneNameList, DebugSceneNoList and DebugSceneCount, which the game does not use: for each row the widths
# of the letters and then twice the letters, for each row the width of the title, and the steps of the thread
TITLES, WIDTHS, CLOCK = 0x4631, 0x4AE1, 0x4630
MENU, SCENE = variable(INT, 0x2B), variable(INT, 0x32)      # the screen that is open; the scene that plays, or -1
CHOICE_FUNCTION = "SetMaxCharCount"         # its place
FONT = variable(INT, 0xE0F)         # of the messages: 0 Gothic, 1 Mincho
FIELDS, ROWS = 0x14E, 18            # the first text field of the memory list and their number


def show_title(thread):
    """Function (text field, its row, title), which also starts the thread. Its strings: "", GAP, the
    widths of LATIN and MORE_LATIN."""
    f = Function({"field": INT, "row": INT, "title": STR},
                 {"code": INT, "at": INT, "count": INT, "width": INT, "part": STR, "widths": STR})
    clock = variable(INT, CLOCK)

    def code_of(*operands):
        f.do(MIDDLE, *operands)
        f.let("part", LAST)
        f.do(CODE, "part")

    f.let(f.item(STR, TITLES, "row"), text(0))
    code_of("title", 0, 1)
    f.let("code", LAST)
    f.jump("short", unless=["code", ord(PAGE), EQUAL])
    f.do(MIDDLE, "title", 1, 255)
    f.let("title", LAST, text(1), ADD)
    f.do(LENGTH, "title")
    f.let("count", LAST)
    f.let("widths", text(0))
    f.let("width", 0)
    f.let("at", 0)
    f.mark("letter")
    f.jump("packed", unless=["at", "count", LESS])
    code_of("title", "at", 1)
    f.let("code", LAST, LATIN.start, SUBTRACT)
    f.jump("more", unless=["code", len(LATIN), LESS])
    f.jump("known")
    f.mark("more")
    f.let("code", "code", MORE_LATIN.start - LATIN.stop, SUBTRACT)
    f.mark("known")
    code_of(text(2), "code", 1)
    f.let("width", "width", LAST, ADD, CODED, SUBTRACT)
    f.let("widths", "widths", "part", ADD)
    f.let("at", "at", 1, ADD)
    f.jump("letter")
    f.mark("packed")
    f.let(f.item(INT, WIDTHS, "row"), "width")
    f.let(f.item(STR, TITLES, "row"), "widths", "title", ADD, "title", ADD)
    f.let("title", text(0))
    f.let("code", clock)
    f.let(clock, 1)
    f.jump("short", unless=["code", 0, EQUAL])
    f.do(START_THREAD, (FUNCTION, thread))
    f.mark("short")
    f.do(SET_TEXT, "field", "title")
    return f


def scroll():
    """The thread. Its strings: "", the blanks by their width, from 1 on."""
    f = Function({}, {"menu": INT, "first": INT, "row": INT, "field": INT, "count": INT, "width": INT, "moved": INT,
                      "letter": INT, "start": INT, "x": INT, "end": INT, "w": INT, "title": STR, "part": STR, "shown": STR})
    clock = variable(INT, CLOCK)

    def width_of(letter):
        f.let("w", letter, "count", MODULO)
        f.do(MIDDLE, "title", "w", 1)
        f.let("part", LAST)
        f.do(CODE, "part")
        f.let("w", LAST, CODED, SUBTRACT)

    def append(*operands):
        f.do(MIDDLE, *operands)
        f.let("shown", "shown", LAST, ADD)

    def append_blank(mark):                         # of x pixels
        f.jump(mark, unless=[0, "x", LESS])
        f.let("w", "x", 1, SUBTRACT)
        append(text(1), "w", 1)
        f.mark(mark)

    f.let("menu", MENU)
    f.do(OBJECT_NUMBER, (OBJECT, FIELDS))
    f.let("first", LAST)
    f.mark("step")
    f.do(SLEEP, STEP)
    f.jump("step", unless=[SCENE, 0, LESS])         # a scene that is saved changes MENU for a moment
    f.jump("closed", unless=[MENU, "menu", EQUAL])
    f.let(clock, clock, 1, ADD)
    f.let("row", 0)
    f.mark("row")
    f.jump("step", unless=["row", ROWS, LESS])
    f.let("title", f.item(STR, TITLES, "row"))
    f.jump("next", unless=["title", text(0), OTHER])
    f.do(LENGTH, "title")
    f.let("count", LAST, 3, DIVIDE)
    f.let("width", f.item(INT, WIDTHS, "row"))
    f.let("moved", "width", REST, ADD)
    f.let("moved", clock, "moved", MODULO, REST, SUBTRACT)
    f.jump("moving", unless=["moved", 0, LESS])
    f.let("moved", 0)
    f.mark("moving")
    f.let("start", 0)                               # the letters that have left on the left side
    f.let("x", 0)
    f.mark("left")
    f.jump("inside", unless=["x", "moved", LESS])
    width_of("start")
    f.let("x", "x", "w", ADD)
    f.let("start", "start", 1, ADD)
    f.jump("left")
    f.mark("inside")
    f.let("x", "x", "moved", SUBTRACT)
    f.let("shown", text(0))
    append_blank("letters")
    f.let("letter", "start")
    f.mark("more")
    width_of("letter")
    f.let("end", "x", "w", ADD)
    f.jump("full", unless=["end", WINDOW + 1, LESS])
    f.let("x", "end")
    f.let("letter", "letter", 1, ADD)
    f.jump("more")
    f.mark("full")
    f.let("letter", "letter", "start", SUBTRACT)
    f.let("start", "start", "count", ADD)
    append("title", "start", "letter")
    f.let("x", WINDOW, "x", SUBTRACT)
    append_blank("whole")
    f.let("field", "first", "row", ADD)
    f.do(SET_TEXT, "field", "shown")
    f.mark("next")
    f.let("row", "row", 1, ADD)
    f.jump("row")
    f.mark("closed")
    f.let(clock, 0)
    return f


def show_choice():
    """Function (text field, choice): the letters and the place of the field. Its strings: the two fonts."""
    f = Function({"field": INT, "choice": STR}, {"length": INT, "size": INT, "y": INT, "font": STR})
    f.do(LENGTH, "choice")
    f.let("length", LAST)
    for at, size, height in CHOICE_SIZES:
        f.jump("under%d" % at, unless=[at - 1, "length", LESS])
        f.let("size", size)
        f.let("y", 13 + (CHOICE_SIZES[0][2] - height) // 2)
        f.mark("under%d" % at)
    f.let("font", text(0))
    f.jump("gothic", unless=[FONT, 1, EQUAL])
    f.let("font", text(1))
    f.mark("gothic")
    f.do(SET_FONT, "field", "font", "size")
    f.do(MOVE, "field", 60, "y")
    f.do(RESIZE, "field", CHOICE, 30)
    return f


def add_functions(sce, face):
    """face: the widths of the serif face"""
    emptied = ["MSG_TimeRanged", "MSG_PF_Alias", "MSG_NoWait_Alias", "SetMixCharVoice"]
    chain = [emptied[0], "MSG_Alias", *emptied[1:], "MSG_Mixed", "MSG_Sub", "MSGT", "MSGM", "MSGM_PF", "MSGW", "MSGW_PF"]   # they follow each other
    number = {n: sce.names.index(n) for n in ("MSG", "MSGW_Sub", "ShowMemoirPage", "SELECTW", "Select_Initialize", "ApplyMsgOption",
                                                   CHOICE_FUNCTION, *chain)}
    first = number[chain[0]]
    if [number[n] for n in chain] != list(range(first, first + len(chain))):
        raise ValueError("the message functions are not in the expected order")

    def code(name):
        a, b = sce.code(number[name])
        return list(struct.unpack_from("<%dI" % ((b - a) // 4), sce.body, a))

    new = {"MSG_Mixed": scroll(),
           "MSGT": paged(number["MSG_Sub"], [INT, INT, STR, STR, STR, INT, INT, INT, INT], 4, 3),
           "MSGM_PF": paged(number["MSGW_Sub"], [INT, STR, INT, INT], 1),
           "MSGW_PF": show_title(number["MSG_Mixed"]),
           **{n: Function({}, {}) for n in emptied}}
    bodies = [new[n].words() if n in new else code(n) for n in chain]
    end = sce.code(number[chain[-1]])[1]
    bodies[-1] = new[chain[-1]].words((end - sce.code(first)[0]) // 4 - sum(map(len, bodies[:-1])))
    sce.move(first, bodies, end)
    old = code(CHOICE_FUNCTION)
    sce.move(number[CHOICE_FUNCTION], [show_choice().words(len(old), module=old[0])], sce.code(number[CHOICE_FUNCTION])[1])
    for name in new:
        sce.strings[number[name]] = ["", "".join(map(chr, BLANKS))]
    sce.strings[number[CHOICE_FUNCTION]] = ["ＭＳ ゴシック", "ＭＳ 明朝"]
    sce.strings[number["MSGW_PF"]] = ["", GAP, "".join(chr(pixels(face, chr(c)) + CODED) for c in (*LATIN, *MORE_LATIN))]
    for names, old, target in ((("MSG", "MSG_Alias"), "MSG_Sub", "MSGT"), (("MSGM", "MSGW"), "MSGW_Sub", "MSGM_PF")):
        for name in names:
            replace(sce, number[name], [number[old] << 16 | 0x25], [number[target] << 16 | 0x25])
    row, title, field = (INT, 0x6002), (STR, 0x6007), (INT, 0x6008)
    replace(sce, number["ShowMemoirPage"],          # title = Trim(title), show it in the field
            [0x8224, 0x12F, *title, 0x224, 5, 3, 0x20001, 0x6007, 0x60001, 0, 9, 0, 0x225, 0x72, *field, *title],
            call(number["MSGW_PF"], field, row, title) + [LINE, NOTHING] * 2)
    field, choice = (INT, 0x6003), (STR, 0x7000980C)        # SELECTW: a colour that is the same for both styles
    shade = [0x137, *field, 1, 0xFFFFFF]
    old = [0x1A7, 10, 1, 0x30001, 0xE0F, 2, 0, 0x205, 1, 0x210, 0x81A9, 7, 0x218, 0x81A9, 0xB, 0x1AA, *shade,
           0x81AC, 7, 0x218, 0x81AC, 0xB, 0x1AD, *shade]
    decoration = [0x81AF, 3, *field, 0x81AF, 3, 0x10021, 0x1AF, 4, sce.names.index("DummyDecoOp") << 16 | 0x25]
    place = [0x1B0, MOVE, *field, 1, 60, 1, 13, 0x1B1, RESIZE, *field, 1, CHOICE, 1, 30]
    new = [LINE, *shade, *decoration, *call(number[CHOICE_FUNCTION], field, choice)]
    spare = len(old + decoration + place) - len(new)
    replace(sce, number["SELECTW"], old + decoration + place,
            new + [LINE, JUMP, 0x232] * (spare % 2) + [LINE, NOTHING] * ((spare - 3 * (spare % 2)) // 2))
    choice, colour = (STR, 0x7001180C), [*field, INT, 0x6001]       # the same when the player changes the font
    replace(sce, number["Select_Initialize"],
            [0x46, SET_FONT, *field, STR, 0x6000, 1, 10, 0x47, 0x137, *colour, 0x48, 0x137, *colour, 0x8049, JUMP, 0x1A],
            [*call(number[CHOICE_FUNCTION], field, choice), 0x47, 0x137, *colour, *[0x8049, JUMP, 0x1A] * 2])
    fringe = [0x110, 0x6D, INT, 0x6001]                             # without the outline, which eats small letters
    replace(sce, number["ApplyMsgOption"], [*fringe, INT, 0xE12], [*fringe, 1, 0])


def smaller_endings(sce):
    """Letters of 20 pixels instead of 24, and wider fields around the same centre"""
    field = INT, 0x6008
    for old, new in (([0x7A, *field, 1, 380], [0x7A, *field, 1, 343]), ([RESIZE, *field, 1, ENDING], [RESIZE, *field, 1, 400]),
                     ([SET_FONT, *field, 0, 4, 1, 12], [SET_FONT, *field, 0, 4, 1, 10])):
        replace(sce, sce.names.index("エンディングリスト画面_Proc"), old, new)


def replace(sce, function, old, new):
    a, b = sce.code(function)
    old, new = (struct.pack("<%dI" % len(w), *w) for w in (old, new))
    if sce.body[a:b].count(old) != 1 or len(old) != len(new):
        raise ValueError("%s is not the function of 1.01" % sce.names[function])
    place = sce.body.index(old, a, b)
    sce.body[place:place + len(new)] = new
