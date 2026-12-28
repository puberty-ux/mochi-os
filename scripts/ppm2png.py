#!/usr/bin/env python3
"""Tiny helpers for the boot test, using only the Python standard library.

  ppm2png.py IN.ppm OUT.png     convert a QEMU screendump to PNG
  ppm2png.py --describe IN.png  print its size and what it shows: "blank", "text or a logo", "garbled" or "a desktop"
"""

import collections
import struct
import sys
import zlib


def read_ppm(path):
    with open(path, "rb") as handle:
        data = handle.read()
    fields, pos = [], 0
    while len(fields) < 4:
        while data[pos:pos + 1].isspace():
            pos += 1
        if data[pos:pos + 1] == b"#":
            pos = data.index(b"\n", pos) + 1
            continue
        end = pos
        while not data[end:end + 1].isspace():
            end += 1
        fields.append(data[pos:end])
        pos = end
    if fields[0] != b"P6" or int(fields[3]) != 255:
        raise ValueError("only 8-bit binary PPM (P6) is supported")
    width, height = int(fields[1]), int(fields[2])
    pixels = data[pos + 1:pos + 1 + width * height * 3]
    return width, height, pixels


def write_png(path, width, height, pixels):
    def chunk(kind, body):
        return (struct.pack(">I", len(body)) + kind + body
                + struct.pack(">I", zlib.crc32(kind + body) & 0xFFFFFFFF))
    stride = width * 3
    raw = b"".join(b"\x00" + pixels[y * stride:(y + 1) * stride] for y in range(height))
    with open(path, "wb") as handle:
        handle.write(b"\x89PNG\r\n\x1a\n")
        handle.write(chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)))
        handle.write(chunk(b"IDAT", zlib.compress(raw, 6)))
        handle.write(chunk(b"IEND", b""))


def read_png(path):
    with open(path, "rb") as handle:
        data = handle.read()
    pos, width, height, idat = 8, 0, 0, b""
    while pos < len(data):
        length = struct.unpack(">I", data[pos:pos + 4])[0]
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        if kind == b"IHDR":
            width, height = struct.unpack(">II", body[:8])
        elif kind == b"IDAT":
            idat += body
        pos += 12 + length
    raw = zlib.decompress(idat)
    stride = width * 3
    rows = []
    prev = bytearray(stride)
    for y in range(height):
        start = y * (stride + 1)
        ftype = raw[start]
        row = bytearray(raw[start + 1:start + 1 + stride])
        # Undo PNG row filters (QEMU's libpng uses them; our own writer uses none).
        if ftype == 1:
            for i in range(3, stride):
                row[i] = (row[i] + row[i - 3]) & 0xFF
        elif ftype == 2:
            for i in range(stride):
                row[i] = (row[i] + prev[i]) & 0xFF
        elif ftype == 3:
            for i in range(stride):
                left = row[i - 3] if i >= 3 else 0
                row[i] = (row[i] + ((left + prev[i]) >> 1)) & 0xFF
        elif ftype == 4:
            for i in range(stride):
                a = row[i - 3] if i >= 3 else 0
                b = prev[i]
                c = prev[i - 3] if i >= 3 else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                row[i] = (row[i] + pred) & 0xFF
        rows.append(bytes(row))
        prev = row
    return width, height, b"".join(rows)


def describe(path):
    """What is on the screen? Measured on real pictures: text has 2 to 13 colours and the boot logo 129, both on 92 to 99 % of one colour. The desktop has 2400
    to 3500 (170 on a screen with 16 bits), one of them on 22 to 37 %, and neighbouring pixels differ by 2 to 5. Where the kernel and the graphics card disagree
    about the mode, there are as many colours, and neighbours differ by 17 to 40: confetti."""
    width, height, pixels = read_png(path)
    points = collections.Counter(pixels[i:i + 3] for i in range(0, len(pixels) - 2, 3 * 7))
    ground = points.most_common(1)[0][1] / sum(points.values())            # how much of it is one single colour
    differ = count = 0
    for y in range(0, height, 8):
        row = pixels[y * width * 3:(y + 1) * width * 3]
        differ += sum(abs(a - b) for a, b in zip(row, row[3:]))
        count += len(row) - 3
    rough = differ / max(count, 1)
    if len(points) < 2:
        verdict = "blank"
    elif len(points) < 60 or ground > .8:
        verdict = "text or a logo"
    else:
        verdict = "garbled" if rough > 10 else "a desktop"
    return f"{width}x{height}, {len(points)} colours, {ground:.0%} of it one colour, neighbours differ by {rough:.1f}: {verdict}"


def main(argv):
    if len(argv) == 2 and argv[0] == "--describe":
        print(describe(argv[1]))
        return 0
    if len(argv) != 2:
        print(__doc__.strip(), file=sys.stderr)
        return 2
    width, height, pixels = read_ppm(argv[0])
    write_png(argv[1], width, height, pixels)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
