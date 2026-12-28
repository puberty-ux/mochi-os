#!/usr/bin/env python3
"""Write the look files every new user starts with (rootfs/etc/skel), from the
same code that writes them later (mochi_look), for Mochi's default settings.

  scripts/update-skel.py            write them
  scripts/update-skel.py --check    only say whether they are up to date

Run it after changing the default look; the checks fail if it was forgotten.
Needs PyGObject and GdkPixbuf (it measures the default wallpaper)."""

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "../rootfs"))
os.environ["MOCHI_WALLPAPERS"] = os.path.join(ROOT, "usr/share/mochi/wallpapers")
sys.path.insert(0, os.path.join(ROOT, "usr/share/mochi/python"))

import mochi_look  # noqa: E402
import mochi_prefs  # noqa: E402
import mochi_theme  # noqa: E402
import mochi_wallpaper  # noqa: E402


def files():
    """path under rootfs -> text"""
    prefs = mochi_prefs.clean({})
    picture = mochi_wallpaper.file_for(prefs["wallpaper"])
    grid = mochi_wallpaper.cells(mochi_wallpaper.render(picture, 1920, 1080))
    theme = mochi_theme.resolve(prefs, wall=mochi_wallpaper.backdrop([grid]))
    installed = picture.replace(ROOT, "")
    home = "etc/skel/.config/"
    fuzzel = mochi_look.fuzzel_ini(theme)
    return {
        home + "mochi/mako.conf": mochi_look.mako_conf(theme),
        home + "mochi/hyprlock.conf": mochi_look.hyprlock_conf(theme, prefs, installed),
        home + "mochi/swaylock.conf": mochi_look.swaylock_conf(theme, installed),
        home + "mochi/fuzzel.ini": fuzzel,
        home + "mako/config": mochi_look.MAKO_FILE,
        home + "gtk-4.0/gtk.css": mochi_look.GTK_FILE, home + "gtk-3.0/gtk.css": mochi_look.GTK_FILE,
        home + "gtk-4.0/mochi.css": mochi_look.gtk4_css(theme), home + "gtk-3.0/mochi.css": mochi_look.gtk3_css(theme),
        "usr/share/mochi/fuzzel.ini": fuzzel.replace(
            mochi_look.NOTE + ".", "Mochi's default look for fuzzel (scripts/update-skel.py). "
                                   "~/.config/fuzzel/fuzzel.ini overrides it."),
    }


def main(argv):
    old = []
    for name, text in files().items():
        path = os.path.join(ROOT, name)
        try:
            with open(path, encoding="utf-8") as fh:
                same = fh.read() == text
        except OSError:
            same = False
        if not same:
            old.append(name)
            if "--check" not in argv:
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(text)
    print("up to date" if not old else ("out of date: " if "--check" in argv else "written: ") + ", ".join(old))
    return 1 if old and "--check" in argv else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
