#!/usr/bin/env python3
"""Turn Phosphor's drawings into the symbolic icons Mochi installs.

  artwork/icons/build-icons.py PHOSPHOR_CORE_DIR     (npm package @phosphor-icons/core)

Symbolic means one colour: programs paint them in their text colour."""

import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "../../rootfs/usr/share/mochi/icons/hicolor/scalable/actions")


def names():
    with open(os.path.join(HERE, "icons.txt"), encoding="utf-8") as fh:
        for line in fh:
            for word in line.split("#")[0].split():
                name, _, style = word.partition(":")
                yield name, style or "fill"


def main(core):
    os.makedirs(OUT, exist_ok=True)
    count = 0
    for name, style in names():
        with open(os.path.join(core, "assets", style, f"{name}-{style}.svg"), encoding="utf-8") as fh:
            paths = re.findall(r'<path d="([^"]+)"\s*/>', fh.read())
        if not paths:
            sys.exit(f"{name}: only plain paths are supported")
        target = f"mochi-{name}{'-line' if style == 'bold' else ''}-symbolic.svg"
        with open(os.path.join(OUT, target), "w", encoding="utf-8") as fh:
            fh.write('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="16" viewBox="0 0 256 256">'
                     + "".join(f'<path fill="#2e3436" d="{p}"/>' for p in paths) + "</svg>\n")
        count += 1
    shutil.copy(os.path.join(core, "LICENSE"), os.path.join(HERE, "LICENSE-phosphor"))
    shutil.copy(os.path.join(core, "LICENSE"), os.path.join(OUT, "../../../LICENSE-phosphor"))
    print(count, "icons")


if __name__ == "__main__":
    main(sys.argv[1])
