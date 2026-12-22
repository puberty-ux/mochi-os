#!/usr/bin/env python3
"""Draw the icon files of Mochi's own apps: the same tiles as in the dock, for
every program that looks icons up by name.

  artwork/icons/build-apps.py [--check]
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHARE = os.path.normpath(os.path.join(HERE, "../../rootfs/usr/share"))
sys.path.insert(0, os.path.join(SHARE, "mochi/python"))
import mochi_icons  # noqa: E402

APPS = ("AI", "Commands", "Connections", "Settings", "TaskManager", "Welcome")


def draw(aid):
    symbol, tone, _c1, _c2 = mochi_icons.APPS[aid]
    top, bottom, glyph, shine = mochi_icons.MONO[tone]
    with open(os.path.join(SHARE, "mochi/icons/hicolor/scalable/actions", mochi_icons.symbol(symbol) + ".svg"), encoding="utf-8") as fh:
        text = fh.read()
    size = float(re.search(r'viewBox="0 0 (\d+)', text).group(1))
    paths = "".join(f'<path d="{d}"/>' for d in re.findall(r' d="([^"]+)"', text))
    scale = 62 / size
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">'
            f'<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/>'
            f'<stop offset="1" stop-color="{bottom}"/></linearGradient></defs>'
            '<rect x="8" y="8" width="112" height="112" rx="30" fill="url(#g)"/>'
            f'<rect x="8.5" y="8.5" width="111" height="111" rx="29.5" fill="none" stroke="#fff" stroke-opacity="{shine:g}"/>'
            f'<g fill="{glyph}" transform="translate(33 33) scale({scale:.4f})">{paths}</g></svg>\n')


def main(check):
    old = []
    for name in APPS:
        path = os.path.join(SHARE, "icons/hicolor/scalable/apps", f"org.mochi.{name}.svg")
        new = draw(f"org.mochi.{name}")
        try:
            with open(path, encoding="utf-8") as fh:
                same = fh.read() == new
        except OSError:
            same = False
        if same:
            continue
        old.append(name)
        if not check:
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(new)
    print(("out of date: " if check else "written: ") + (", ".join(old) or "none"))
    return 1 if check and old else 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
