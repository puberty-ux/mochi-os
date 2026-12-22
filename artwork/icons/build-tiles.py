#!/usr/bin/env python3
"""Draw Mochi's tiles as icon files, for programs that look icons up by name:
the icons of Mochi's own apps, and the folders in Files (icon themes "Mochi" and
"Mochi-Colour", everything else comes from Adwaita).

  artwork/icons/build-tiles.py [--check]
"""

import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SHARE = os.path.normpath(os.path.join(HERE, "../../rootfs/usr/share"))
sys.path.insert(0, os.path.join(SHARE, "mochi/python"))
import mochi_icons  # noqa: E402

APPS = ("AI", "Commands", "Connections", "Settings", "TaskManager", "Welcome")
# standard icon name -> (Mochi symbol, colours for the colour style)
PLACES = {
    "folder": ("folder", "#6fb4ff", "#2f6fe0"), "folder-open": ("folder", "#6fb4ff", "#2f6fe0"),
    "folder-drag-accept": ("folder", "#6fb4ff", "#2f6fe0"), "inode-directory": ("folder", "#6fb4ff", "#2f6fe0"),
    "folder-documents": ("file-text", "#69a8ff", "#2257c9"), "folder-download": ("download-simple", "#7fd0ff", "#2c7fd0"),
    "folder-music": ("music-notes", "#ff8fc6", "#c0348f"), "folder-pictures": ("image", "#8be07a", "#2f9b48"),
    "folder-videos": ("film-strip", "#b8a7ff", "#6a4be0"), "folder-publicshare": ("users", "#8fb8ff", "#4a63d8"),
    "folder-templates": ("files", "#9fb4c9", "#4f6580"), "folder-remote": ("cloud", "#8fd4ff", "#3a86d6"),
    "user-home": ("house", "#8db8ff", "#3f6fe0"), "user-desktop": ("desktop", "#8db8ff", "#3f6fe0"),
    "user-trash": ("trash", "#a9b1c2", "#5a6276"), "user-trash-full": ("trash", "#a9b1c2", "#5a6276"),
    "user-bookmarks": ("star", "#ffd75e", "#c98a14"), "network-workgroup": ("globe", "#8fd4ff", "#3a86d6"),
    "network-server": ("database", "#a9b1c2", "#5a6276"), "drive-harddisk": ("hard-drives", "#a9b1c2", "#5a6276"),
    "drive-removable-media": ("usb", "#ffb38a", "#d8622c"), "media-removable": ("usb", "#ffb38a", "#d8622c"),
}
THEME = """[Icon Theme]
Name={name}
Comment=Mochi's folders; everything else comes from Adwaita
Inherits=Adwaita,hicolor
Hidden=true
Directories=scalable/places

[scalable/places]
Context=Places
Size=64
MinSize=16
MaxSize=512
Type=Scalable
"""


def draw(symbol, top, bottom, glyph, shine):
    with open(os.path.join(SHARE, "mochi/icons/hicolor/scalable/actions", mochi_icons.symbol(symbol) + ".svg"), encoding="utf-8") as fh:
        text = fh.read()
    size = float(re.search(r'viewBox="0 0 (\d+)', text).group(1))
    paths = "".join(f'<path d="{d}"/>' for d in re.findall(r' d="([^"]+)"', text))
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">'
            f'<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{top}"/>'
            f'<stop offset="1" stop-color="{bottom}"/></linearGradient></defs>'
            '<rect x="8" y="8" width="112" height="112" rx="30" fill="url(#g)"/>'
            f'<rect x="8.5" y="8.5" width="111" height="111" rx="29.5" fill="none" stroke="#fff" stroke-opacity="{shine:g}"/>'
            f'<g fill="{glyph}" transform="translate(33 33) scale({62 / size:.4f})">{paths}</g></svg>\n')


def files():
    """{path under usr/share: contents}"""
    out = {}
    for name in APPS:
        symbol, tone, _c1, _c2 = mochi_icons.APPS[f"org.mochi.{name}"]
        out[f"icons/hicolor/scalable/apps/org.mochi.{name}.svg"] = draw(symbol, *mochi_icons.MONO[tone])
    for theme, colour in (("Mochi", False), ("Mochi-Colour", True)):
        out[f"icons/{theme}/index.theme"] = THEME.format(name=theme.replace("-", ", ").lower().capitalize())
        for name, (symbol, c1, c2) in PLACES.items():
            colours = (c1, c2, "#ffffff", .34) if colour else mochi_icons.MONO["s"]
            out[f"icons/{theme}/scalable/places/{name}.svg"] = draw(symbol, *colours)
    return out


def main(check):
    old = []
    for name, text in files().items():
        path = os.path.join(SHARE, name)
        try:
            with open(path, encoding="utf-8") as fh:
                if fh.read() == text:
                    continue
        except OSError:
            pass
        old.append(name)
        if not check:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(text)
    print(f"{'out of date' if check else 'written'}: {len(old)} files" + (f" ({', '.join(old[:5])}…)" if old and check else ""))
    return 1 if check and old else 0


if __name__ == "__main__":
    sys.exit(main("--check" in sys.argv))
