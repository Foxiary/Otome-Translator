#!/usr/bin/env python3
"""Packs the port into one installable .nsp file.

    python pack_nsp.py --build WORKDIR --romfs-image romfs.bin --control-image control.bin --keys prod.keys --out "Monochrome Wizard.nsp"

WORKDIR is what build-switch.sh made (exefs/main, exefs/main.npdm, control.nacp); romfs.bin comes from devkitPro's
build_romfs, and so does control.bin (control.nacp and icon_AmericanEnglish.dat). Two keys of the person's own console are read
from prod.keys and stay in this process: header_key and key_area_key_application_00. The file is not signed by Nintendo (nobody
but Nintendo can do that), so a console needs a custom firmware that starts unsigned programs; emulators do not care.

Layout of the containers: https://switchbrew.org/wiki/NCA , /NSP , /CNMT.
"""
import argparse
import hashlib
import os
import re
import struct
import sys

from Crypto.Cipher import AES
from Crypto.Util import Counter

TITLE = 0x0512D0C0E0000000
MEDIA = 0x200
PROGRAM, META, CONTROL = 0, 1, 2
CHUNK = 8 << 20


def sha(b):
    return hashlib.sha256(b).digest()


def pad(b, n):
    return b + bytes(-len(b) % n)


def read_keys(path):
    want = {'header_key': 32, 'key_area_key_application_00': 16}
    got = {}
    with open(path, encoding='utf-8', errors='replace') as f:
        for line in f:
            m = re.match(r'\s*(\w+)\s*=\s*([0-9A-Fa-f]+)\s*$', line)
            if m and m.group(1) in want:
                got[m.group(1)] = bytes.fromhex(m.group(2))
    for k, n in want.items():
        if len(got.get(k, b'')) != n:
            sys.exit('%s is missing in the key file' % k)
    return got


# ---------------------------------------------------------------- PFS0 (a plain list of files)
def pfs0_header(files, align=0x10):
    """files: [(name, size)]"""
    names = b''.join(n.encode() + b'\0' for n, _ in files)
    head = 0x10 + 0x18 * len(files)
    names = names + bytes(-(head + len(names)) % align)
    out = struct.pack('<4sIII', b'PFS0', len(files), len(names), 0)
    pos = off = 0
    for n, size in files:
        out += struct.pack('<QQII', pos, size, off, 0)
        pos += size
        off += len(n.encode()) + 1
    return out + names


class Pfs0Section:
    """A small PFS0 kept in memory, with its table of hashes in front."""
    kind, hash_kind = 1, 2

    def __init__(self, files, block):
        body = pfs0_header([(n, len(d)) for n, d in files], 0x20) + b''.join(d for _, d in files)
        table = b''.join(sha(body[i:i + block]) for i in range(0, len(body), block))
        start = len(pad(table, MEDIA))
        self.info = sha(table) + struct.pack('<II', block, 2) + struct.pack('<QQQQ', 0, len(table), start, len(body))
        self.data = pad(pad(table, MEDIA) + body, MEDIA)
        self.size = len(self.data)

    def chunks(self):
        yield self.data


class RomfsSection:
    """A RomFS picture on disk under six levels of hashes (IVFC)."""
    kind, hash_kind = 0, 3
    BLOCK = 0x4000

    def __init__(self, path):
        self.path = path
        n = os.path.getsize(path)
        hashes = []
        with open(path, 'rb') as f:
            while True:
                b = f.read(self.BLOCK)
                if not b:
                    break
                hashes.append(sha(b.ljust(self.BLOCK, b'\0')))
        levels = [pad(b''.join(hashes), self.BLOCK)]
        while len(levels) < 5:
            up = levels[0]
            levels.insert(0, pad(b''.join(sha(up[i:i + self.BLOCK]) for i in range(0, len(up), self.BLOCK)), self.BLOCK))
        self.info = struct.pack('<4sIII', b'IVFC', 0x20000, 0x20, 7)
        pos = 0
        for size in [len(x) for x in levels] + [n]:
            self.info += struct.pack('<QQII', pos, size, 14, 0)
            pos += size + (-size % self.BLOCK)
        self.info += bytes(0x20) + sha(levels[0])
        self.front = b''.join(levels)
        self.size = len(self.front) + n + (-n % MEDIA)

    def chunks(self):
        yield self.front
        with open(self.path, 'rb') as f:
            while True:
                b = f.read(CHUNK)
                if not b:
                    return
                yield pad(b, MEDIA)


# ---------------------------------------------------------------- NCA
def xts(key, data, sector_size=0x200):
    """AES-XTS the way the console does it: the sector number is written big-endian."""
    k1, k2 = AES.new(key[:16], AES.MODE_ECB), AES.new(key[16:], AES.MODE_ECB)
    out = bytearray()
    for s in range(0, len(data), sector_size):
        t = int.from_bytes(k2.encrypt((s // sector_size).to_bytes(16, 'big')), 'little')
        for i in range(s, s + sector_size, 16):
            m = t.to_bytes(16, 'little')
            c = k1.encrypt(bytes(a ^ b for a, b in zip(data[i:i + 16], m)))
            out += bytes(a ^ b for a, b in zip(c, m))
            t <<= 1
            if t >> 128:
                t = (t & (1 << 128) - 1) ^ 0x87
    return bytes(out)


def write_nca(path, keys, content, sections):
    """Returns (id as text, sha256, size); the file is named after its id by the caller."""
    key = hashlib.sha256(b'monochrome wizard port %d' % content).digest()[:16]   # nothing secret: the area key covers it
    start, entries, heads = 0xC00, b'', []
    for n, s in enumerate(sections):
        entries += struct.pack('<IIII', start // MEDIA, (start + s.size) // MEDIA, 1, 0)
        h = struct.pack('<HBBB3x', 2, s.kind, s.hash_kind, 3) + s.info
        h = h.ljust(0x140, b'\0') + struct.pack('<II', n + 1, 0)
        heads.append(h.ljust(0x200, b'\0'))
        start += s.size
    head = bytes(0x200)
    head += struct.pack('<4sBBBBQQII', b'NCA3', 0, content, 0, 0, start, TITLE, 0, 0x000C1100)
    head += bytes(0x20)                                    # key generation, rights id
    head += entries.ljust(0x40, b'\0')
    head += b''.join(sha(h) for h in heads).ljust(0x80, b'\0')
    area = bytes(32) + key + bytes(16)
    head += AES.new(keys['key_area_key_application_00'], AES.MODE_ECB).encrypt(area)
    head = head.ljust(0x400, b'\0') + b''.join(heads).ljust(0x800, b'\0')
    assert len(head) == 0xC00
    head = xts(keys['header_key'], head)
    digest = hashlib.sha256(head)
    with open(path, 'wb') as f:
        f.write(head)
        pos = 0xC00
        for n, s in enumerate(sections):
            for c in s.chunks():
                ctr = Counter.new(64, prefix=struct.pack('>II', 0, n + 1), initial_value=pos >> 4)
                c = AES.new(key, AES.MODE_CTR, counter=ctr).encrypt(c)
                f.write(c)
                digest.update(c)
                pos += len(c)
        assert pos == start, (pos, start)
    return digest.hexdigest()[:32], digest.digest(), start


def cnmt(contents):
    out = struct.pack('<QIBBHHHB3xII', TITLE, 0, 0x80, 0, 0x10, len(contents), 0, 0, 0, 0)
    out += struct.pack('<QII', TITLE + 0x800, 0, 0)
    for kind, digest, size in contents:
        out += digest + digest[:16] + size.to_bytes(6, 'little') + bytes([kind, 0])
    return out + bytes(0x20)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for a in ('build', 'romfs-image', 'control-image', 'keys', 'out'):
        ap.add_argument('--' + a, required=True)
    a = ap.parse_args()
    keys = read_keys(a.keys)

    def part(name):
        with open(os.path.join(a.build, name), 'rb') as f:
            return f.read()

    tmp = a.out + '.parts'
    os.makedirs(tmp, exist_ok=True)
    made = []   # (file name in the nsp, path, content type for the cnmt, sha256, size)

    def add(name, content, record, sections, tail='.nca'):
        p = os.path.join(tmp, name)
        cid, digest, size = write_nca(p, keys, content, sections)
        made.append((cid + tail, p, record, digest, size))
        print('%-8s %s%s  %d bytes' % (name, cid, tail, size))

    exefs = Pfs0Section([('main', part('exefs/main')), ('main.npdm', part('exefs/main.npdm'))], 0x10000)
    add('program', PROGRAM, 1, [exefs, RomfsSection(a.romfs_image)])
    add('control', CONTROL, 3, [RomfsSection(a.control_image)])
    meta = cnmt([(r, d, s) for _, _, r, d, s in made])
    add('meta', META, 0, [Pfs0Section([('Application_%016x.cnmt' % TITLE, meta)], 0x1000)], '.cnmt.nca')

    with open(a.out + '.new', 'wb') as f:
        f.write(pfs0_header([(n, s) for n, _, _, _, s in made]))
        for _, p, _, _, _ in made:
            with open(p, 'rb') as g:
                while True:
                    b = g.read(CHUNK)
                    if not b:
                        break
                    f.write(b)
    os.replace(a.out + '.new', a.out)
    for _, p, _, _, _ in made:   # the three parts written above
        os.remove(p)
    os.rmdir(tmp)
    print('%s: %.1f MB' % (a.out, os.path.getsize(a.out) / 1e6))


if __name__ == '__main__':
    main()
