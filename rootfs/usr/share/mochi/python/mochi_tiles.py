"""App icons as Mochi draws them: a symbol on a rounded tile (docs/DESIGN.md, "Icons").

The widget (tile) and its stylesheet (tiles), shared by the desktop and by
Mochi's own apps. Which app gets which symbol is in mochi_icons."""

import gi

gi.require_version("Gtk", "4.0")
from gi.repository import Gio, Gtk  # noqa: E402

import mochi_icons  # noqa: E402
from mochi_theme import css as rgba  # noqa: E402


def white(alpha):
    return rgba((255, 255, 255), alpha)


def black(alpha):
    return rgba((0, 0, 0), alpha)


def tile(size, app=None, key=None, custom=None, own=False):
    """An app's icon at `size` px: Mochi's tile, a person's picture, or its own icon.

    app: an entry of mochi_apps, key: an id from mochi_icons.EXTRA,
    own: always the app's own icon (an icon theme was chosen)."""
    aid = key or (app["id"] if app else "")
    spec = mochi_icons.tile_for(aid, custom)
    if own and not key and (spec is None or spec[0] == "symbol"):
        spec = None
    if spec and spec[0] == "symbol":
        _, name, tone, c1, c2 = spec
        img = Gtk.Image.new_from_icon_name(mochi_icons.symbol(name))
        for c in ("icon-tile", f"tone-{tone}", f"z{size}", f"c{c1[1:]}{c2[1:]}"):
            img.add_css_class(c)
        img.set_halign(Gtk.Align.CENTER)
        img.set_valign(Gtk.Align.CENTER)
        return img
    if spec:
        gicon = Gio.FileIcon.new(Gio.File.new_for_path(spec[1]))
    else:
        gicon = app["icon"] if app and app.get("icon") else Gio.ThemedIcon.new("application-x-executable")
    img = Gtk.Image.new_from_gicon(gicon)
    img.set_pixel_size(size)
    img.add_css_class("own-icon")
    img.set_halign(Gtk.Align.CENTER)
    img.set_valign(Gtk.Align.CENTER)
    return img


def tiles(t, sizes, style=None, scope=""):
    """The stylesheet for app tiles at every size in use, in the current icon style
    (or `style`, for tiles inside `scope`: ".try-colour " for example)."""
    icons = style or t.icons
    style = icons if icons != "theme" else "mono"
    out = []
    for size in sorted(set(sizes)):
        out.append(f"{scope}.z{size} {{ min-width: {size}px; min-height: {size}px; border-radius: {round(size * .27)}px; "
                   f"-gtk-icon-size: {round(size * .54)}px; }}"
                   f"{scope}.own-icon.z{size} {{ -gtk-icon-size: {size}px; }}")

    def rule(selector, tone, c1, c2):
        top, bottom, symbol, shine = mochi_icons.tile_colours(style, tone, c1, c2, t["acc"], t["onacc"])
        out.append(f"{scope}{selector} {{ color: {symbol}; background-image: linear-gradient(180deg, {top}, {bottom}); "
                   f"box-shadow: inset 0 1px 0 {white(shine)}, inset 0 -1px 0 {black(.20)}"
                   + ("" if t.low else f", 0 3px 8px {black(.24)}") + "; }")
    if style == "colour":
        seen = set()
        for symbol, tone, c1, c2 in (*mochi_icons.APPS.values(), *mochi_icons.EXTRA.values(),
                                     ("", "d", "#8f9bff", "#4b55d0")):
            if (c1, c2) not in seen:
                seen.add((c1, c2))
                rule(f".icon-tile.c{c1[1:]}{c2[1:]}", tone, c1, c2)
    else:
        for tone in "dls":
            rule(f".icon-tile.tone-{tone}", tone, "#000000", "#000000")
    out.append(f"{scope}.own-icon {{ " + ("-gtk-icon-filter: grayscale(1);" if icons == "mono" else "") + " }")
    return "\n".join(out)
