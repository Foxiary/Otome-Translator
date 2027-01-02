#!/usr/bin/env python3
"""Write functions for a compiled GSX scenario (gsx_sce.py); the operations known so far.

A function is u32 words: a header (word 1 = parameters, 2 = parameters and variables,
4 = length of the code), the types of its variables, then statements: a source line, an
operation, its operands. An operand is a type and a value, a token of an expression
(type << 16 | 1) and a value; expressions are postfix. Jumps count words from the end of
the header. A variable is 0x6000 + its number in the function; lower numbers are global.

    f = Function({"text": STR}, {"i": INT})
    f.let("i", 0)
    f.mark("loop")
    f.jump("end", unless=["i", 10, LESS])
    ...
"""
TEXT, NUMBER, STR, INT, OBJECT, FUNCTION, RESULT = range(7)         # types of an operand
SET, ADD, SUBTRACT, DIVIDE, MODULO, EQUAL, OTHER, LESS = ((9,), (4,), (5,), (7,), (8,), (0xB,), (0xC,), (0xF,))
LINE = 0x8001
LET, JUMP, JUMP_UNLESS, RETURN, NOTHING = 5, 7, 9, 0xC, 8
START_THREAD, MIDDLE, SLEEP, OBJECT_NUMBER, CODE, LENGTH = 0x1A, 0x70, 0xEB, 0xE8, 0x1E5, 0x1E8
SET_FONT, SET_TEXT, MOVE, RESIZE = 0x69, 0x72, 0x7A, 0x84            # of a text field
LAST = (RESULT, 0)                                                  # what the operation before gave


def text(number):
    """String `number` of the function's own"""
    return TEXT, number


def variable(type_, number):
    return type_, number


class Function:
    def __init__(self, parameters, variables):
        self.types = {**parameters, **variables}
        self.numbers = {name: i for i, name in enumerate(self.types)}
        self.parameters = len(parameters)
        self.code, self.marks, self.jumps = [], {}, []
        for type_ in variables.values():
            self.do({INT: 1, STR: 2}[type_])

    def _operand(self, x):
        if isinstance(x, str):
            return self.types[x], 0x6000 + self.numbers[x]
        return (NUMBER, x & 0xFFFFFFFF) if isinstance(x, int) else x

    def item(self, type_, first, index):
        """Element `index` (the name of a variable) of the global array that starts at variable `first`"""
        return type_, 0x70000000 | self.numbers[index] << 15 | first

    def do(self, operation, *operands):
        self.code += [LINE, operation, *(w for x in operands for w in self._operand(x))]

    def _expression(self, tokens):
        words = [len(tokens)]
        for t in tokens:
            if isinstance(t, tuple) and len(t) == 1:
                words += [t[0], 0]
            else:
                type_, value = self._operand(t)
                words += [type_ << 16 | 1, value]
        return words

    def let(self, target, *value):
        self.code += [LINE, LET, *self._expression([target, *value, SET])]

    def jump(self, mark, unless=None):
        self.code += [LINE, JUMP if unless is None else JUMP_UNLESS, 0]
        self.jumps.append((len(self.code) - 1, mark))
        if unless is not None:
            self.code += self._expression(unless)

    def mark(self, name):
        self.marks[name] = len(self.code)

    def call(self, function, *arguments):
        self.code += call(function, *map(self._operand, arguments))

    def words(self, size=None, module=0x20):
        """-> the function; with `size` it is filled up to that many words"""
        code = self.code + [LINE, RETURN, 0]
        for place, mark in self.jumps:
            code[place] = self.marks[mark]
        start = 8 + len(self.types)
        if size is not None:
            left = size - start - len(code)
            if left < 0 or left == 1:
                raise ValueError("the function needs %d words, there are %d" % (start + len(code), size))
            code += [LINE, RETURN, 0] * (left % 2) + [LINE, NOTHING] * ((left - 3 * (left % 2)) // 2)
        return [module, self.parameters, len(self.types), 0, len(code), 0, 0xFFFFFFFF, 0, *self.types.values(), *code]


def call(function, *arguments):
    """Words of a call; the arguments are operands (type, value)."""
    words = []
    for type_, value in arguments:
        words += [LINE, 3, *([value << 16 | {TEXT: 0x20, NUMBER: 0x21}[type_]] if type_ in (TEXT, NUMBER) else [type_, value])]
    return words + [LINE, 4, function << 16 | 0x25]
