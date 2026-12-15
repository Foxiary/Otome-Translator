# -*- coding: utf-8 -*-
"""ystb.py - read and patch the compiled scripts (.ybn, "YSTB") of a YU-RIS game.

    python ystb.py <ysbin.ypf> [text]               list the Japanese strings of every script

Format, version 0x22b (the 4 sections after the 0x20-byte header are XOR-ed with a
per-game 32-bit key; a trailing 1-3 bytes use the key's low bytes):

    header   "YSTB", version, instruction count, code size, args size, resources size,
             offsets size, 0
    code     4 bytes per instruction: opcode, argument count, u16
    args     12 bytes each: value u16, type u16, size u32, offset u32 (into resources).
             An argument with value 0 and type 0 is a JUMP: its "size" is the number of the
             instruction to jump to, not a length (always <= the instruction count; checked
             on all 9528 of them in Monochrome Wizard), and only its offset is a resource position.
    resources  the argument data (a token stream per argument)
    offsets  4 bytes per instruction (source positions; not touched here)

A string is the token  'M' <length u16> '"' text '"'  (length counts the quotes), cp932.
A command call is opcode 0x2b whose first argument is the command name; its other
arguments carry the parameter number in `value` (33 = first, 34 = second ...).

The resources are one shared byte space: most arguments own their bytes back to back,
but some (whole expressions) are a range that covers bytes owned by other arguments. So a
string is never patched by rebuilding the offsets argument by argument. Instead the bytes
of the string are replaced and every argument range of the script is mapped through that
replacement (a position after the string moves by the size difference; a position inside
it stays inside the new string). Jump targets are the exception: the instruction numbers
do not change when a string does, so their size field is copied as it is. (Mapping it as
if it were a length changed jump targets whenever a string sat inside the "range" and made
the game loop forever; see test_jump_targets_are_not_ranges.)
"""
import bisect
import collections
import struct
import sys

CALL = 0x2b
DIALOG = 0x0a   # the instruction that opens a Windows message box: message = parameter 1, title = parameter 0
MIN_VERSION = 0x1CB


class YstbError(ValueError):
    pass


def _xor(buf, header, key):
    """XOR the four sections in place (the same call encrypts and decrypts)."""
    pos = 0x20
    for i in range(3, 7):
        size = header[i]
        for j in range(0, size - 3, 4):
            struct.pack_into('<I', buf, pos + j, struct.unpack_from('<I', buf, pos + j)[0] ^ key)
        k = key
        for j in range(size & ~3, size):
            buf[pos + j] ^= k & 0xFF
            k >>= 8
        pos += size


class Ystb:
    def __init__(self, data, key):
        if data[:4] != b'YSTB':
            raise YstbError('not a YSTB script')
        h = list(struct.unpack_from('<8I', data, 0))
        if h[1] < MIN_VERSION:
            raise YstbError('script version 0x%x is not supported' % h[1])
        if 0x20 + sum(h[3:7]) != len(data):
            raise YstbError('section sizes do not add up to the file size')
        buf = bytearray(data)
        _xor(buf, h, key)
        self.key, self.header = key, h
        n_inst, code_sz, args_sz, res_sz, off_sz = h[2], h[3], h[4], h[5], h[6]
        p = 0x20
        self.code = bytes(buf[p:p + code_sz])
        p += code_sz
        raw_args = bytes(buf[p:p + args_sz])
        p += args_sz
        self.res = bytes(buf[p:p + res_sz])
        p += res_sz
        self.offsets = bytes(buf[p:p + off_sz])
        if code_sz != n_inst * 4 or args_sz % 12:
            raise YstbError('unexpected section layout')
        self.insts = [struct.unpack_from('<BBH', self.code, i * 4) for i in range(n_inst)]
        self.args = [list(struct.unpack_from('<HHII', raw_args, i * 12)) for i in range(args_sz // 12)]
        if sum(argc for _, argc, _ in self.insts) != len(self.args):
            raise YstbError('argument table does not match the instructions (wrong key?)')
        # (value 0, type 0) arguments are spans that may run past the end; every other
        # argument has to lie inside the resources
        bad = sum(1 for v, t, sz, off in self.args if (v or t) and off + sz > res_sz)
        if bad * 20 > len(self.args):
            raise YstbError('argument ranges are outside the resources (wrong key?)')
        self.new = {}  # argument index -> replacement token bytes
        self.lit = {}  # (start, end) of a string token inside the resources -> replacement token bytes

    # ------------------------------------------------------------ reading
    def token(self, ai):
        a = self.args[ai]
        return self.res[a[3]:a[3] + a[2]]

    def string(self, ai):
        """The text of a string argument without its quotes, or None."""
        a = self.args[ai]
        if a[1] != 3:
            return None
        t = self.token(ai)
        if len(t) < 5 or t[:1] != b'M':
            return None
        n = struct.unpack_from('<H', t, 1)[0]
        if len(t) != 3 + n or t[3:4] != b'"' or t[-1:] != b'"':
            return None
        try:
            return t[4:-1].decode('cp932')
        except UnicodeDecodeError:
            return None

    def integer(self, ai):
        """The value of an argument that is a plain integer literal ('B' 1 byte, 'W' 2 bytes), or None."""
        a = self.args[ai]
        t = self.token(ai)
        if a[1] != 1 or len(t) < 4 or t[:1] not in (b'B', b'W'):
            return None
        n = 1 if t[:1] == b'B' else 2
        if len(t) != 3 + n or struct.unpack_from('<H', t, 1)[0] != n:
            return None
        return int.from_bytes(t[3:], 'little')

    def strings(self):
        """[(argument index, text)] of every string argument."""
        out = []
        for i in range(len(self.args)):
            s = self.string(i)
            if s is not None:
                out.append((i, s))
        return out

    def literals(self):
        """[(offset in the resources, text)] of every string token, also those inside an expression
        (`"<" + variable + ">"`), which strings() does not see: an argument that is a whole expression is
        not a string. The offset is where the token starts (its 'M')."""
        out, res, i = [], self.res, 0
        while i < len(res) - 5:
            if res[i] == 0x4D and res[i + 3] == 0x22:
                n = struct.unpack_from('<H', res, i + 1)[0]
                if n >= 2 and i + 3 + n <= len(res) and res[i + 2 + n] == 0x22:
                    try:
                        out.append((i, res[i + 4:i + 2 + n].decode('cp932')))
                        i += 3 + n
                        continue
                    except UnicodeDecodeError:
                        pass
            i += 1
        return out

    def calls(self):
        """[(command name, {parameter number: argument index})] for every command call."""
        out = []
        ai = 0
        for op, argc, _ in self.insts:
            mine = range(ai, ai + argc)
            ai += argc
            if op == CALL and argc:
                name = self.string(mine[0])
                if name is not None:
                    out.append((name, {self.args[i][0]: i for i in mine[1:]}))
        return out

    def dialog_strings(self, text):
        """Argument indexes of the strings equal to `text` in a script that opens a message box (opcode 10).
        The title bar of the engine's confirmation dialogs is such a string, set in each script that asks."""
        if not any(op == DIALOG for op, _, _ in self.insts):
            return []
        return [i for i, s in self.strings() if s == text]

    def shared(self, ai):
        """Other arguments that point at exactly the same bytes as argument ai."""
        a = self.args[ai]
        return [i for i, b in enumerate(self.args) if i != ai and b[2] == a[2] and b[3] == a[3]]

    # ------------------------------------------------------------ patching
    def set_string(self, ai, text):
        """Replace string argument ai. text is str (encoded as cp932) or bytes."""
        if self.string(ai) is None:
            raise YstbError('argument %d is not a string' % ai)
        body = text if isinstance(text, bytes) else text.encode('cp932')
        if b'"' in body:
            raise YstbError('a compiled string cannot contain a double quote')
        n = len(body) + 2
        if n > 0xFFFF:
            raise YstbError('string too long')
        self.new[ai] = b'M' + struct.pack('<H', n) + b'"' + body + b'"'

    def set_integer(self, ai, value):
        """Give integer argument ai a new value (0..65535). A value of 0..127 is written as 'B' (1 byte), a larger one
        as 'W' (2 bytes): the game's own scripts store 164 as 'W', so 'B' is kept to what is certainly small. The
        argument owns its bytes, so the others only move when the size changes."""
        if self.integer(ai) is None:
            raise YstbError('argument %d is not an integer' % ai)
        if not 0 <= value <= 0xFFFF:
            raise YstbError('integer %d is out of range' % value)
        if value < 128:
            self.new[ai] = b'B\x01\x00' + bytes([value])
        else:
            self.new[ai] = b'W\x02\x00' + struct.pack('<H', value)

    def set_literal(self, offset, text):
        """Replace the string token that starts at `offset` of the resources (see literals()), wherever it
        sits: alone in an argument or inside an expression. Every argument range is mapped as for set_string."""
        body = text if isinstance(text, bytes) else text.encode('cp932')
        if b'"' in body:
            raise YstbError('a compiled string cannot contain a double quote')
        if not any(o == offset for o, _ in self.literals()):
            raise YstbError('no string token at resource offset %d' % offset)
        n = struct.unpack_from('<H', self.res, offset + 1)[0]
        if len(body) + 2 > 0xFFFF:
            raise YstbError('string too long')
        self.lit[(offset, offset + 3 + n)] = b'M' + struct.pack('<H', len(body) + 2) + b'"' + body + b'"'

    def _edits(self):
        """Sorted [(old start, old end, new bytes)], one per replaced range."""
        by_range = {}
        for ai, tok in self.new.items():
            a = self.args[ai]
            key = (a[3], a[3] + a[2])
            if by_range.setdefault(key, tok) != tok:
                raise YstbError('two arguments share bytes but got different strings')
        for key, tok in self.lit.items():
            if by_range.setdefault(key, tok) != tok:
                raise YstbError('a string was given two different texts')
        edits = sorted((s, e, t) for (s, e), t in by_range.items())
        for x, y in zip(edits, edits[1:]):
            if y[0] < x[1]:
                raise YstbError('replaced strings overlap')
        return edits

    def to_bytes(self):
        edits = self._edits()
        if edits:
            res = bytearray()
            pos = 0
            for s, e, t in edits:
                res += self.res[pos:s]
                res += t
                pos = e
            res += self.res[pos:]
        else:
            res = bytearray(self.res)
        starts = [s for s, _, _ in edits]
        ends = [e for _, e, _ in edits]
        cum = [0]  # cum[k] = size change of the first k edits
        for s, e, t in edits:
            cum.append(cum[-1] + len(t) - (e - s))

        def mp(x):
            k = bisect.bisect_right(ends, x)  # edits that end at or before x
            if k < len(edits) and starts[k] < x < ends[k]:  # x falls inside edit k
                s, e, t = edits[k]
                ns = s + cum[k]
                ne = ns + len(t)
                if e - x <= x - s:  # nearer the end: keep the distance to the end
                    return max(ns + 1, ne - (e - x))
                return min(ns + (x - s), ne - 1)
            return x + cum[k]

        raw_args = bytearray()
        for v, t, sz, off in self.args:
            if sz == 0 and off == 0:
                raw_args += struct.pack('<HHII', v, t, 0, 0)
                continue
            if v == 0 and t == 0:   # a jump: `sz` is the target instruction, only the offset is a position
                raw_args += struct.pack('<HHII', v, t, sz, mp(off))
                continue
            ns, ne = mp(off), mp(off + sz)
            raw_args += struct.pack('<HHII', v, t, ne - ns, ns)
        h = list(self.header)
        h[4], h[5] = len(raw_args), len(res)
        buf = bytearray(struct.pack('<8I', *h)) + self.code + raw_args + res + self.offsets
        _xor(buf, h, self.key)
        return bytes(buf)


def find_key(blobs):
    """The XOR key of a game's scripts: most of the code and argument bytes are small
    numbers, so the commonest 32-bit word is the key. Checked by parsing."""
    big = sorted((b for b in blobs if b[:4] == b'YSTB'), key=len, reverse=True)[:3]
    if not big:
        raise YstbError('no YSTB scripts')
    for data in big:
        h = struct.unpack_from('<8I', data, 0)
        words = collections.Counter()
        pos = 0x20
        for i in range(3, 7):
            for j in range(0, h[i] - 3, 4):
                words[struct.unpack_from('<I', data, pos + j)[0]] += 1
            pos += h[i]
        for key, _ in words.most_common(6):
            try:
                if Ystb(data, key).strings():  # a wrong key shifts the argument types, so no string is found
                    return key
            except YstbError:
                continue
    raise YstbError('could not find the script key')


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    from ypf import Ypf
    arc = Ypf(argv[1])
    blobs = {e.name: arc.read(e) for e in arc.entries}
    key = find_key(blobs.values())
    print('key 0x%08x' % key)
    import re
    jp = re.compile(r'[぀-ヿ㐀-鿿]')
    for name, data in sorted(blobs.items()):
        if data[:4] != b'YSTB':
            continue
        y = Ystb(data, key)
        found = [s for _, s in y.strings() if jp.search(s)]
        if found:
            print('%s: %d' % (name, len(found)))
            if len(argv) > 2 and argv[2] == 'text':
                for s in found:
                    print('   ', s)
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
