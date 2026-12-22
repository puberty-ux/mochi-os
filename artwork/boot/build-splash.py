#!/usr/bin/env python3
"""Draw the pictures of the boot splash (the hand, and a small ring that turns)
and the hand for the installer.

  artwork/boot/build-splash.py        (needs Pillow and rsvg-convert)

Also the password field for encrypted disks. Plymouth shows them
(rootfs/usr/share/plymouth/themes/mochi/mochi.plymouth). Its small keyboard
pictures come from Fedora's "spinner" theme and are copied when the ISO is built."""

import io
import os
import subprocess

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
SHARE = os.path.normpath(os.path.join(HERE, "../../rootfs/usr/share"))
OUT = os.path.join(SHARE, "plymouth/themes/mochi")
FRAMES, SIZE, BIG = 36, 44, 8


def picture(svg, size, colour=None):
    with open(os.path.join(SHARE, svg), encoding="utf-8") as fh:
        text = fh.read()
    if colour:
        text = text.replace("#2e3436", colour)
    png = subprocess.run(["rsvg-convert", "-w", str(size), "-h", str(size)], input=text.encode(), capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(png)).convert("RGBA")


def field(wide, high):
    """The password field: a pill of glass."""
    im = Image.new("RGBA", (wide * BIG, high * BIG), (255, 255, 255, 0))
    ImageDraw.Draw(im).rounded_rectangle((0, 0, wide * BIG - 1, high * BIG - 1), high * BIG // 2, fill=(255, 255, 255, 36),
                                         outline=(255, 255, 255, 110), width=BIG)
    return im.resize((wide, high), Image.LANCZOS)


def dot(size, across):
    im = Image.new("RGBA", (size * BIG, size * BIG), (255, 255, 255, 0))
    edge = (size - across) * BIG // 2
    ImageDraw.Draw(im).ellipse((edge, edge, size * BIG - edge, size * BIG - edge), fill=(255, 255, 255, 255))
    return im.resize((size, size), Image.LANCZOS)


def ring(turn):
    """An open ring, drawn large and made small for smooth edges."""
    side = SIZE * BIG
    im = Image.new("RGBA", (side, side), (255, 255, 255, 0))
    draw = ImageDraw.Draw(im)
    pad, wide = 5 * BIG, 3 * BIG
    box = (pad, pad, side - pad, side - pad)
    draw.arc(box, 0, 360, fill=(255, 255, 255, 46), width=wide)
    draw.arc(box, turn - 90, turn + 10, fill=(255, 255, 255, 255), width=wide)
    return im.resize((SIZE, SIZE), Image.LANCZOS)


def main():
    os.makedirs(OUT, exist_ok=True)
    picture("mochi/logo/mochi-white.svg", 168).save(os.path.join(OUT, "watermark.png"), optimize=True)
    lock = Image.new("RGBA", (32, 18), (255, 255, 255, 0))      # with room between it and the field
    lock.paste(picture("mochi/icons/hicolor/scalable/actions/mochi-lock-symbolic.svg", 18, "#ffffff"), (0, 0))
    lock.save(os.path.join(OUT, "lock.png"), optimize=True)
    field(320, 42).save(os.path.join(OUT, "entry.png"), optimize=True)
    dot(14, 9).save(os.path.join(OUT, "bullet.png"), optimize=True)
    for n in range(FRAMES):
        frame = ring(n * 360 / FRAMES)
        frame.save(os.path.join(OUT, f"throbber-{n + 1:04d}.png"), optimize=True)
        if n == 0:               # Plymouth wants an ending too; this theme stops where it is
            frame.save(os.path.join(OUT, "animation-0001.png"), optimize=True)
    logo = os.path.join(SHARE, "cockpit/branding/fedora-mochi")
    os.makedirs(logo, exist_ok=True)
    picture("mochi/logo/mochi-black.svg", 128).save(os.path.join(logo, "logo.png"), optimize=True)
    tile = picture("icons/hicolor/scalable/apps/org.mochi.Logo.svg", 192)
    tile.save(os.path.join(logo, "apple-touch-icon.png"), optimize=True)
    tile.save(os.path.join(logo, "favicon.ico"), sizes=[(16, 16), (32, 32), (48, 48)])
    print(FRAMES, "frames,", sum(os.path.getsize(os.path.join(OUT, f)) for f in os.listdir(OUT)) // 1024, "KB")


if __name__ == "__main__":
    main()
