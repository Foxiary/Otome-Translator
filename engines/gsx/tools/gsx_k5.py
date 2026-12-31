#!/usr/bin/env python3
"""K5 archives and K4 images of the GSX engine.

K5: "K5\\1\\0", u32 count, u64 index offset, data, then 0x100 bytes per file:
folder (UTF-16, 0x80 bytes), name (UTF-16, 0x40), and 16 u32 fields: 1, kind
(1 image, 2 sound), u64 offset, stored size, u64?, size, ..., two FILETIMEs.

K4: a 0x10-byte header (width, height, alpha mode, frames, bits), a 0x20-byte
row per frame (u32 offset, 0, size, ..., name), then for each frame a block:
  0x00 u16 width, height   0x0C u16 bits, flags (bit 0: delta)
  0x10 u32 plain bytes     0x14 u32 alpha offset, 0x18 u32 alpha bytes
  0x1C u32 0x10 + control bytes + data bytes
  0x20 u32 control bits    0x24 u32 0x10 + control bytes
  0x28 control bits, then data bits: the pixels bottom-up as an LZ stream with
an optional delta to the pixel on the left; then the alpha (run lengths per row
for mode 0xFF, one bit per pixel for 0xFE).
"""
import struct

import numpy as np

ENTRY = 0x100


def _text(raw):
    return raw.decode("utf-16le").split("\0")[0]


class K5:
    def __init__(self, path):
        self.data = open(path, "rb").read()
        if self.data[:4] != b"K5\x01\x00":
            raise ValueError("not a K5 archive: %s" % path)
        count, index = struct.unpack_from("<IQ", self.data, 4)
        self.entries = []
        for i in range(count):
            row = self.data[index + i * ENTRY:index + (i + 1) * ENTRY]
            offset, = struct.unpack_from("<I", row, 0xC8)
            size, = struct.unpack_from("<I", row, 0xCC)
            self.entries.append((_text(row[:0x80]), _text(row[0x80:0xC0]), offset, size, row))

    def read(self, entry):
        return self.data[entry[2]:entry[2] + entry[3]]


def write(path, files):
    """files: [(entry row to copy names and times from, data)], in archive order."""
    out = bytearray(b"K5\x01\x00" + bytes(12))
    rows = []
    for row, data in files:
        row = bytearray(row)
        struct.pack_into("<Q", row, 0xC8, len(out))
        struct.pack_into("<I", row, 0xCC, len(data))
        struct.pack_into("<I", row, 0xD4, len(data))
        rows.append(row)
        out += data
    struct.pack_into("<IQ", out, 4, len(rows), len(out))
    open(path, "wb").write(out + b"".join(rows))


class _Bits:
    def __init__(self, data, at):
        self.data, self.at, self.acc, self.have = data, at, 0, 0

    def get(self, n):
        while self.have < n:
            self.acc = (self.acc << 8) | (self.data[self.at] if self.at < len(self.data) else 0)
            self.at += 1
            self.have += 8
        self.have -= n
        v = self.acc >> self.have
        self.acc &= (1 << self.have) - 1
        return v


def info(data):
    w, h = struct.unpack_from("<HH", data, 4)
    frames, = struct.unpack_from("<H", data, 0xC)
    return {"width": w, "height": h, "alpha": data[0xB], "frames": frames, "bits": data[0xF]}


def decode(data):
    """-> RGBA array of the first frame (the frames share one picture in PersonA)."""
    base = 0x10 + 0x20 * struct.unpack_from("<H", data, 0xC)[0]
    w, h = struct.unpack_from("<HH", data, base)
    bpp, flags = struct.unpack_from("<HH", data, base + 0xC)
    alpha, = struct.unpack_from("<I", data, base + 0x14)
    clen, = struct.unpack_from("<I", data, base + 0x24)
    px = bpp // 8
    stride = (w * px + 3) & ~3
    total = stride * h
    ctl, dat = _Bits(data, base + 0x28), _Bits(data, base + 0x28 + clen - 0x10)
    out = bytearray(total)
    delta, d = flags & 1, 0
    cg, dg = ctl.get, dat.get
    while d < total:
        if cg(1):
            if not delta:
                out[d] = dg(8)
            elif d >= px:
                out[d] = (out[d - px] + dg(9) + 1) & 255
            else:
                out[d] = dg(9) & 255
            d += 1
            continue
        if cg(1):
            pos, n = dg(14), dg(4) + 3
        else:
            pos, n = dg(9), dg(3) + 2
        s = d - pos - 1
        n = min(n, total - d)
        if not delta or d < px:
            for _ in range(n):
                out[d] = out[s]
                d += 1
                s += 1
        else:
            for _ in range(n):
                out[d] = (out[s] + out[d - px] - out[s - px]) & 255
                d += 1
                s += 1
    img = np.frombuffer(bytes(out), np.uint8).reshape(h, stride)[::-1, :w * px].reshape(h, w, px)
    rgba = np.full((h, w, 4), 255, np.uint8)
    rgba[..., 0], rgba[..., 1], rgba[..., 2] = img[..., 2], img[..., 1], img[..., 0]
    if alpha:
        at, mode = base + alpha, data[0xB]
        if mode == 0xFF:
            rows = struct.unpack_from("<%dI" % h, data, at)
            for y in range(h):
                p, x = at + rows[y], 0
                while x < w:
                    a, n = data[p], data[p + 1]
                    p += 2
                    rgba[y, x:x + n, 3] = min(255, a * 255 // 128)
                    x += n
        elif mode == 0xFE:
            row = (w + 7) // 8
            bits = np.frombuffer(data, np.uint8, row * h, at).reshape(h, row)
            rgba[..., 3] = np.unpackbits(bits, axis=1, bitorder="little")[:, :w] * 255
        else:
            raise ValueError("alpha mode %#x" % mode)
    return rgba


def _pack(raw):
    """LZ without delta -> (control bits, control bytes, data bytes)."""
    ctl, dat, n, i, last = [], [], len(raw), 0, {}
    while i < n:
        key = raw[i:i + 4]
        at = last.get(key)
        last[key] = i
        if at is not None and i - at <= 1 << 14 and len(key) == 4:
            length = 4
            most = min(18, n - i)
            while length < most and raw[at + length] == raw[i + length]:
                length += 1
            for k in range(i + 1, i + length):
                last[raw[k:k + 4]] = k
            ctl.append("01")
            dat.append(format((i - at - 1) << 4 | length - 3, "018b"))
            i += length
        else:
            ctl.append("1")
            dat.append(format(raw[i], "08b"))
            i += 1
    ctl, dat = "".join(ctl), "".join(dat)
    pack = lambda bits: int(bits.ljust((len(bits) + 7) // 8 * 8, "0"), 2).to_bytes((len(bits) + 7) // 8, "big")
    return len(ctl), pack(ctl), pack(dat)


def encode(rgba, alpha=True):
    """RGBA array -> a K4 image of one frame, 24 bits, with run-length alpha."""
    h, w = rgba.shape[:2]
    stride = (w * 3 + 3) & ~3
    raw = np.zeros((h, stride), np.uint8)
    raw[:, :w * 3] = rgba[::-1, :, 2::-1].reshape(h, w * 3)
    bits, ctl, dat = _pack(raw.tobytes())
    body = ctl + dat
    body += bytes(-len(body) % 4)
    runs = b""
    if alpha:
        rows, at = [], 4 * h
        for line in (rgba[..., 3].astype(int) * 128 + 127) // 255:
            rows.append(at)
            edges = np.flatnonzero(np.diff(line)) + 1
            for x, end in zip([0, *edges], [*edges, w]):
                while x < end:
                    count = min(255, end - x)
                    runs += bytes((line[x], count))
                    at += 2
                    x += count
        runs = struct.pack("<%dI" % h, *rows) + runs
    block = struct.pack("<HH8xHH6I", w, h, 24, 0x100, stride * h, 0x28 + len(body) if alpha else 0,
                        len(runs), 0x10 + len(ctl) + len(dat), bits, 0x10 + len(ctl))
    block += body + runs
    head = b"K4\x01\x02" + struct.pack("<HH3xBHBB", w, h, 0xFF if alpha else 0, 1, 0, 24)
    return head + struct.pack("<3I20x", 0, 0, len(block)) + block
