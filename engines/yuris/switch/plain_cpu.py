#!/usr/bin/env python3
"""plain_cpu.py main.elf - takes out instructions of newer CPUs that GCC 15's exception code carries.

They stand behind a test that is never true on the console's Cortex-A57, so nothing changes there; but emulators translate the
whole function and stop at an instruction they do not know."""
import struct
import sys

NOP, ZERO = 0xD503201F, 0xAA1F03E0             # nop / mov xN, xzr
RULES = {0xD53B2520: ZERO,                      # mrs xN, gcspr_el0
         0xD53BD0A0: ZERO,                      # mrs xN, tpidr2_el0
         0xD51BD0A0: NOP,                       # msr tpidr2_el0, xN
         0xD52B7720: NOP}                       # gcspopm xN

with open(sys.argv[1], 'rb') as f:
    d = bytearray(f.read())
off, size, count = struct.unpack_from('<Q', d, 0x20)[0], *struct.unpack_from('<HH', d, 0x36)
done = 0
for i in range(count):
    kind, flags, start, _, _, n = struct.unpack_from('<IIQQQQ', d, off + i * size)
    if kind != 1 or not flags & 1:              # loaded and executable
        continue
    for p in range(start, start + n - 3, 4):
        w = struct.unpack_from('<I', d, p)[0]
        new = RULES.get(w & ~31)
        if new is not None:
            struct.pack_into('<I', d, p, new | (w & 31 if new == ZERO else 0))
            done += 1
if done > 40:
    sys.exit('too many matches: %d' % done)
with open(sys.argv[1], 'wb') as f:
    f.write(d)
print('%d instructions replaced' % done)
