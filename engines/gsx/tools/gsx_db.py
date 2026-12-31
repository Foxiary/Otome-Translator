"""GSX database (*.gsdb): read the tables' strings and replace them.

A decrypted database is made of 0x400-byte pages. Header (page 0), u32:
  0x0C table count   0x10 first FAT page   0x14 FAT page count
  0x18 first table page   0x1C table page count   0x20 page count
FAT: 8 bytes per page - u16 kind (low byte) and table number (high byte),
u16 0, u32 next page of a string pool (0 at the end).
Table record (0x80): name, then u32s; [5] = the first page of the string index,
[11] = the page whose first u32 is the number of strings.
Index row (16 bytes): u16 2, u16 bytes, u32 offset, u32 previous, u32 next row.
Index pages follow one another; the pool pages are chained through the FAT, and
a string may run over the end of its page into the next page of the chain.

Usage: python gsx_db.py <file.gsdb> [table]     list the strings
"""
import struct
import sys

import gsx_crypt

PAGE = 0x400
POOL = 8            # FAT kind of a string pool page


class GSDB:
    def __init__(self, data):
        self.plain, self.padding = gsx_crypt.decrypt(data)
        self.header = data[:0x20]
        b = self.b = bytearray(self.plain)
        if b[:4] != b'GSDB':
            raise ValueError('not a GSX database')
        n, self.fat, self.fat_pages, table = struct.unpack_from('<4I', b, 0x0C)
        self.tables = {}
        for i in range(n):
            o = table * PAGE + 0x80 * i
            name = b[o:o + 0x40].decode('utf-16le').split('\0')[0]
            page, count = struct.unpack_from('<I20xI', b, o + 0x54)
            if count:
                count, = struct.unpack_from('<I', b, count * PAGE)
            self.tables[name] = page, count

    def _next(self, page):
        return struct.unpack_from('<I', self.b, self.fat * PAGE + 8 * page + 4)[0]

    def _read(self, off, size):
        out = b''
        while True:
            part = self.b[off:min(off + size, (off // PAGE + 1) * PAGE)]
            out += part
            size -= len(part)
            if not size:
                return out
            page = self._next(off // PAGE)
            if not page:
                raise ValueError('a string runs past the last page of its pool')
            off = page * PAGE

    def _rows(self, table):
        page, count = self.tables[table]
        for o in range(page * PAGE, page * PAGE + 16 * count, 16):
            used, size, off = struct.unpack_from('<HHI', self.b, o)
            if used != 2:
                raise ValueError(f'{table}: {o:#x} is not an index row')
            yield o, off, size

    def strings(self, table):
        """[(index row offset, text)] in index order."""
        return [(o, self._read(off, size).decode('utf-16le')) for o, off, size in self._rows(table)]

    def replace(self, table, texts):
        """texts: {index row offset: new text}; new pages are added to the pool."""
        texts = {o: t.encode('utf-16le') for o, t in texts.items()}
        rows = {o: off for o, off, size in self._rows(table) if size}
        if set(texts) - set(rows):
            raise KeyError('not an index row of this table')
        if not texts:
            return
        last = next(iter(rows.values())) // PAGE
        while self._next(last):
            last = self._next(last)
        page = fill = PAGE
        for o, t in texts.items():
            if len(t) > PAGE:
                raise ValueError('text too long')
            if fill + len(t) > PAGE:
                page, = struct.unpack_from('<I', self.b, 0x20)
                if page >= self.fat_pages * PAGE // 8:
                    raise ValueError('no room left in the page table')
                self.b += bytes(PAGE)
                struct.pack_into('<I', self.b, 0x20, page + 1)
                at = self.fat * PAGE + 8 * page
                self.b[at:at + 4] = self.b[self.fat * PAGE + 8 * last:][:4]
                struct.pack_into('<I', self.b, self.fat * PAGE + 8 * last + 4, page)
                last, fill = page, 0
            self.b[page * PAGE + fill:page * PAGE + fill + len(t)] = t
            struct.pack_into('<HHI', self.b, o, 2, len(t), page * PAGE + fill)
            fill += len(t)

    def build(self):
        return gsx_crypt.encrypt(bytes(self.b), self.padding, self.header)


if __name__ == '__main__':
    db = GSDB(open(sys.argv[1], 'rb').read())
    for name in sys.argv[2:] or db.tables:
        print(f'[{name}]')
        for o, t in db.strings(name):
            print(f'{o:#x}\t{t}')
