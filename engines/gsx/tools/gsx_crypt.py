#!/usr/bin/env python3
"""CRPT container of the GSX engine (.sce scenario, .gsdb database, saves).

Header 32 bytes: "CRPT", u32 version (0x30001), u32 plain size, zeros. Then
blocks of 1024 bytes. Within a block the bytes are stored at places 0x2c,
0x2c+0x17, ... (mod 1024); each is XORed with the running value before it, and
the running value XORed with a fixed table (a 32-bit LCG) gives the plain byte.
"""
import struct
import sys

import numpy as np

BLOCK = 1024
VERSION = 0x30001


def _table():
    out, x = [], 0x915354A9
    for _ in range(BLOCK // 4):
        out.append(x)
        x = (x * 0x41C64E6D + 0x3039) & 0xFFFFFFFF
    return np.frombuffer(struct.pack("<256I", *out), np.uint8)


TABLE = _table()
PLACES = (0x2C + 0x17 * np.arange(BLOCK)) % BLOCK


def decrypt(data):
    """-> (plain, padding). Padding is what follows the plain data in the last block."""
    if data[:4] != b"CRPT":
        raise ValueError("not a CRPT container")
    version, size = struct.unpack_from("<II", data, 4)
    if version != VERSION:
        raise ValueError("CRPT version %#x is not supported" % version)
    body = np.frombuffer(data, np.uint8, offset=32)
    if len(body) % BLOCK or size > len(body):
        raise ValueError("CRPT body is truncated")
    stored = body.reshape(-1, BLOCK)[:, PLACES]
    plain = (np.bitwise_xor.accumulate(stored, axis=1) ^ TABLE).tobytes()
    return plain[:size], plain[size:]


def encrypt(plain, padding=b"", header=None):
    size = len(plain)
    fill = -size % BLOCK
    pad = (padding[:fill] + bytes(fill))[:fill]
    running = np.frombuffer(plain + pad, np.uint8).reshape(-1, BLOCK) ^ TABLE
    before = np.zeros_like(running)
    before[:, 1:] = running[:, :-1]
    body = np.zeros_like(running)
    body[:, PLACES] = running ^ before
    head = bytearray(header[:32] if header else b"CRPT" + struct.pack("<I", VERSION) + bytes(24))
    struct.pack_into("<I", head, 8, size)
    return bytes(head) + body.tobytes()


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: gsx_crypt.py <in.sce|in.gsdb> <out.bin>")
    raw = open(sys.argv[1], "rb").read()
    plain, pad = decrypt(raw)
    if encrypt(plain, pad, raw) != raw:
        sys.exit("round trip failed")
    open(sys.argv[2], "wb").write(plain)
    print("%d bytes, round trip OK" % len(plain))
