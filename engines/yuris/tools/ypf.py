# -*- coding: utf-8 -*-
"""ypf.py - read and write YPF archives (the YU-RIS engine's .ypf), version 500.

    python ypf.py <archive.ypf>                     list the files
    python ypf.py <archive.ypf> <folder>            extract everything to <folder>

Layout (the open-source GARbro YpfOpener describes the same format):

    header, 0x20 bytes:  "YPF\\0", version, file count, data start (= 0x20 + directory size)
    directory entry:     name hash u32 (MurmurHash2 of the name)
                         name length u8 (obfuscated by a per-game swap table)
                         name bytes, each XOR a one-byte key
                         type u8, packed u8, unpacked size u32, stored size u32,
                         offset u64, checksum u32 (MurmurHash2 of the stored bytes)
    data:                each file, zlib-compressed when packed == 1, then 4 zero bytes

The name-length swap table differs per game, so lengths are not decoded with a
table: they are recovered from the directory itself (a valid type/packed byte, an
offset inside the file, a printable name, and the directory ending exactly where
the header says). The XOR key comes from the first name, whose '.' sits 4 bytes
from its end.

write() copies every directory entry and every untouched file byte for byte and
only changes the entries it is given, so an archive written with no changes is
identical to the original.
"""
import os
import struct
import sys
import zlib

sys.setrecursionlimit(5000)
M32 = 0xFFFFFFFF


def murmur2(data, seed=0):
    """MurmurHash2 (32-bit), which YU-RIS uses for names and file checksums."""
    m = 0x5bd1e995
    n = len(data)
    h = (seed ^ n) & M32
    i = 0
    while n - i >= 4:
        k = struct.unpack_from('<I', data, i)[0]
        k = (k * m) & M32
        k ^= k >> 24
        k = (k * m) & M32
        h = ((h * m) & M32) ^ k
        i += 4
    rem = n - i
    if rem == 3:
        h ^= data[i + 2] << 16
    if rem >= 2:
        h ^= data[i + 1] << 8
    if rem >= 1:
        h ^= data[i]
        h = (h * m) & M32
    h ^= h >> 13
    h = (h * m) & M32
    h ^= h >> 15
    return h


class Entry:
    __slots__ = ('name', 'type', 'packed', 'usize', 'size', 'offset', 'fpos')

    def __repr__(self):
        return 'Entry(%r, %d bytes)' % (self.name, self.usize)


class Ypf:
    def __init__(self, path):
        self.path = path
        fsize = os.path.getsize(path)
        with open(path, 'rb') as f:
            hdr = f.read(0x20)
            if hdr[:4] != b'YPF\0':
                raise ValueError('%s is not a YPF archive' % path)
            self.header = hdr
            self.version, count, self.data_start = struct.unpack_from('<III', hdr, 4)
            self.directory = bytearray(f.read(self.data_start - 0x20))
        self.extra = 0x12 + (4 if self.version >= 0x1D9 else 0)
        self.entries, self.key = self._parse(count, fsize)
        self.by_name = {e.name: e for e in self.entries}

    # ------------------------------------------------------------ directory
    def _parse(self, count, fsize):
        idx, extra, start = self.directory, self.extra, self.data_start
        total = len(idx)

        def name_ok(raw, key):
            s = bytes(b ^ key for b in raw)
            if any(c < 0x20 for c in s):
                return False
            try:
                s.decode('cp932')
            except UnicodeDecodeError:
                return False
            return True

        def entry_ok(pos, m, key):
            if m < 1 or pos + m + extra > total:
                return False
            t, p = idx[pos + m], idx[pos + m + 1]
            if t > 9 or p > 1:
                return False
            usize, size, off = struct.unpack_from('<IIQ', idx, pos + m + 2)
            if off + size > fsize or off < start:
                return False
            if p == 0 and usize != size:
                return False
            return name_ok(idx[pos:pos + m], key)

        def walk(key):
            out = []

            def rec(pos, i):
                if i == count:
                    return pos == total
                p = pos + 5  # name hash (4) + length byte (1)
                for m in range(1, 256):
                    if p + m >= total:
                        break
                    if entry_ok(p, m, key):
                        out.append((p, m))
                        if rec(p + m + extra, i + 1):
                            return True
                        out.pop()
                return False

            return out if rec(0, 0) else None

        for m in range(4, 256):
            key = idx[5 + m - 4] ^ ord('.')
            if entry_ok(5, m, key):
                found = walk(key)
                if found:
                    entries = []
                    for p, m in found:
                        e = Entry()
                        e.name = bytes(b ^ key for b in idx[p:p + m]).decode('cp932')
                        e.fpos = p + m
                        e.type, e.packed = idx[p + m], idx[p + m + 1]
                        e.usize, e.size, e.offset = struct.unpack_from('<IIQ', idx, p + m + 2)
                        entries.append(e)
                    return entries, key
        raise ValueError('%s: cannot parse the directory' % self.path)

    # ------------------------------------------------------------ reading
    def read_stored(self, e):
        with open(self.path, 'rb') as f:
            f.seek(e.offset)
            return f.read(e.size)

    def read(self, e):
        data = self.read_stored(e)
        return zlib.decompress(data) if e.packed else data

    def texts(self, encoding='cp932'):
        """{name with / separators: decoded text} for every file."""
        return {e.name.replace('\\', '/'): self.read(e).decode(encoding) for e in self.entries}

    # ------------------------------------------------------------ writing
    def write(self, dst, replacements):
        """Write a copy of the archive to dst. replacements maps an entry name (as in
        .entries) to its new uncompressed bytes; every other file is copied as stored."""
        for name in replacements:
            if name not in self.by_name:
                raise KeyError('no such file in the archive: %s' % name)
        idx = bytearray(self.directory)
        # Files with the same content can share one stored blob (same offset and size).
        groups = {}
        for e in self.entries:
            groups.setdefault((e.offset, e.size), []).append(e)
        keys = sorted(groups)
        # the bytes after each stored blob (4 zero bytes in the games seen) are kept as they are
        gaps = []
        with open(self.path, 'rb') as f:
            for i, (off, size) in enumerate(keys):
                f.seek(off + size)
                nxt = keys[i + 1][0] if i + 1 < len(keys) else None
                gaps.append(f.read(nxt - (off + size)) if nxt is not None else f.read())
        blobs = []
        pos = self.data_start
        for key, gap in zip(keys, gaps):
            kept = [e for e in groups[key] if e.name not in replacements]
            if kept:
                stored = self.read_stored(kept[0])
                for e in kept:
                    struct.pack_into('<Q', idx, e.fpos + 10, pos)
                blobs.append(stored + gap)
                pos += len(stored) + len(gap)
            for e in groups[key]:
                if e.name not in replacements:
                    continue
                raw = replacements[e.name]
                stored = zlib.compress(raw, 9) if e.packed else raw
                struct.pack_into('<IIQI', idx, e.fpos + 2, len(raw), len(stored), pos, murmur2(stored))
                blobs.append(stored + gap)
                pos += len(stored) + len(gap)
        tmp = dst + '.tmp'
        with open(tmp, 'wb') as out:
            out.write(self.header)
            out.write(idx)
            for b in blobs:
                out.write(b)
        os.replace(tmp, dst)


def main(argv):
    if len(argv) < 2:
        print(__doc__)
        return 2
    arc = Ypf(argv[1])
    if len(argv) == 2:
        print('version 0x%x, %d files, name key 0x%02x' % (arc.version, len(arc.entries), arc.key))
        for e in arc.entries:
            print('%s\t%d bytes%s' % (e.name, e.usize, ' (zlib)' if e.packed else ''))
        return 0
    for e in arc.entries:
        dest = os.path.join(argv[2], *e.name.split('\\'))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with open(dest, 'wb') as f:
            f.write(arc.read(e))
    print('extracted %d files to %s' % (len(arc.entries), argv[2]))
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv))
