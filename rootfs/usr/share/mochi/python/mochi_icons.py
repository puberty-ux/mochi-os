"""Mochi's app icons: a symbol on a rounded tile, in three styles.

APPS says which symbol, tile tone and colours an installed app gets.
Monochrome uses the tone (dark, light or steel), Colour the app's own pair of
colours, Accent mixes both tones from the accent. Apps without a Mochi symbol
keep their own icon (in grey in Monochrome). A person can give any app another
symbol or picture (prefs "icon_custom"); desktop files are never touched, so
file associations keep working.
"""

import os

import mochi_theme

FOLDER = "/usr/share/mochi/icons"

# symbol, tone (d dark, l light, s steel), colours for the Colour style, desktop ids
_TABLE = [
    ("globe-hemisphere-west", "d", "#ff9b4a", "#e2402f", "org.mozilla.firefox firefox"),
    ("folder", "s", "#6fb4ff", "#2f6fe0", "org.gnome.Nautilus"),
    ("file-text", "l", "#69a8ff", "#2257c9", "libreoffice-writer"),
    ("table", "d", "#5fd68f", "#1d8f52", "libreoffice-calc"),
    ("presentation-chart", "s", "#ffa86b", "#dd5a26", "libreoffice-impress"),
    ("paint-brush", "l", "#ffd75e", "#c98a14", "libreoffice-draw"),
    ("function", "d", "#c79bff", "#6d3ad0", "libreoffice-math"),
    ("files", "s", "#9fb4c9", "#4f6580", "libreoffice-startcenter"),
    ("terminal", "d", "#5a5f70", "#1c1e28", "org.gnome.Ptyxis foot"),
    ("sparkle", "l", "#c79bff", "#7a3ff0", "org.mochi.AI"),
    ("gear-fine", "s", "#a9b1c2", "#5a6276", "org.mochi.Settings org.gnome.Settings"),
    ("bag", "d", "#ff8fb1", "#d43f7c", "org.gnome.Software"),
    ("calendar-blank", "l", "#ff8d84", "#d9363f", "org.gnome.Calendar"),
    ("cloud-sun", "s", "#7fd0ff", "#2c8ee0", "org.gnome.Weather"),
    ("music-notes", "l", "#ff86c8", "#c22c9a", "org.gnome.Rhythmbox3 org.gnome.Decibels org.gnome.Music"),
    ("play-circle", "d", "#9a8bff", "#4b39d6", "org.gnome.Showtime org.gnome.Totem"),
    ("camera", "s", "#7be0d2", "#1f9c93", "org.gnome.Snapshot"),
    ("book-open-text", "l", "#ffb36b", "#d86a1b", "org.gnome.Papers org.gnome.Evince"),
    ("image", "d", "#8be07a", "#2f9b48", "org.gnome.Loupe"),
    ("note-pencil", "l", "#ffd75e", "#e09a14", "org.gnome.TextEditor"),
    ("calculator", "d", "#ffb45c", "#e0701a", "org.gnome.Calculator"),
    ("user-circle", "s", "#8fb8ff", "#4a63d8", "org.gnome.Contacts"),
    ("chart-line-up", "d", "#64dcb0", "#16906c", "org.mochi.TaskManager"),
    ("clock", "d", "#7d8dff", "#3440c8", "org.gnome.clocks"),
    ("hard-drives", "s", "#a9b1c2", "#4b5468", "org.gnome.DiskUtility"),
    ("chart-pie-slice", "l", "#ffb36b", "#c2571b", "org.gnome.baobab"),
    ("file-zip", "s", "#ffd08a", "#c4842a", "org.gnome.FileRoller"),
    ("cube", "d", "#7fd0ff", "#1f6fc0", "org.gnome.Boxes"),
    ("plugs-connected", "s", "#6fdcff", "#1d86b4", "org.mochi.Connections"),
    ("paper-plane-tilt", "d", "#64dcb0", "#16906c", "org.mochi.Share"),
    ("app-window", "l", "#7fc4ff", "#2a6fd0", "org.mochi.Windows wine"),
    ("lightbulb", "l", "#ffe07a", "#dc9a16", "org.mochi.Commands"),
    ("hand", "d", "#b8a7ff", "#6a4be0", "org.mochi.Welcome"),
    ("users", "s", "#8fb8ff", "#4a63d8", "org.mochi.Settings.Users"),
    ("clock-countdown", "l", "#ff9bb8", "#cf3f72", "org.mochi.Settings.DateTime"),
    ("cloud", "s", "#8fd4ff", "#3a86d6", "org.mochi.Settings.OnlineAccounts"),
    ("squares-four", "d", "#a48bff", "#5a3ad0", "org.mochi.Settings.Apps"),
    ("info", "s", "#b0b8c8", "#5d677c", "org.mochi.Settings.About"),
    ("download-simple", "d", "#8db8ff", "#2f66d0", "liveinst anaconda org.fedoraproject.AnacondaInstaller"),
    ("printer", "s", "#a9b1c2", "#4b5468", "system-config-printer"),
    ("keyboard", "d", "#a9b1c2", "#4b5468", "org.gnome.Characters"),
    ("text-aa", "l", "#ffb36b", "#c2571b", "org.gnome.font-viewer"),
    ("envelope", "l", "#7db4ff", "#2a62d4", "org.gnome.Geary org.mozilla.thunderbird thunderbird"),
    ("list", "l", "#a9b1c2", "#4b5468", "org.gnome.Logs"),
    ("pencil-simple", "d", "#ffb36b", "#d86a1b", "swappy"),
    # More Features (mochi_features.py)
    ("scan", "d", "#7fd0ff", "#1f6fc0", "org.gnome.SimpleScan simple-scan"),
    ("clock-counter-clockwise", "l", "#5fd68f", "#1d8f52", "org.gnome.DejaDup"),
    ("broadcast", "d", "#64dcb0", "#16906c", "org.localsend.localsend_app"),
]
APPS = {}
for _symbol, _tone, _c1, _c2, _ids in _TABLE:
    for _id in _ids.split():
        APPS[_id] = (_symbol, _tone, _c1, _c2)

# Tiles that aren't apps: the launcher button, Trash, Home…
EXTRA = {
    "launcher": ("squares-four", "s", "#b8a7ff", "#6a4be0"), "trash": ("trash", "l", "#a9b1c2", "#5a6276"),
    "home": ("house", "s", "#8db8ff", "#3f6fe0"), "trash-desktop": ("trash", "s", "#a9b1c2", "#5a6276"),
    "folder": ("folder", "s", "#6fb4ff", "#2f6fe0"), "file": ("file-text", "l", "#69a8ff", "#2257c9"),
    "bell": ("bell", "d", "#ff9b8f", "#d8463a"), "screenshot": ("image", "d", "#8be07a", "#2f9b48"),
    "updates": ("arrow-clockwise", "d", "#7fd0ff", "#2c7fd0"), "more": ("list", "s", "#a9b1c2", "#5a6276"),
    "hand": ("hand", "d", "#b8a7ff", "#6a4be0"),
    # What a message can be about (mochishell/notes.py)
    "warning": ("warning", "l", "#ffd75e", "#e09a14"), "info": ("info", "s", "#b0b8c8", "#5d677c"),
    "battery": ("battery-low", "d", "#ff9b8f", "#d8463a"), "network": ("wifi-high", "s", "#6fdcff", "#1d86b4"),
    "sound": ("speaker-high", "s", "#ff86c8", "#c22c9a"), "bluetooth": ("bluetooth", "d", "#8db8ff", "#2f66d0"),
    "printer": ("printer", "s", "#a9b1c2", "#4b5468"), "lock": ("lock", "d", "#a9b1c2", "#5a6276"),
    "usb": ("usb", "s", "#a9b1c2", "#5a6276"), "clipboard": ("clipboard-text", "l", "#ffd75e", "#e09a14"),
    "recording": ("video-camera", "d", "#ff9b8f", "#d8463a"), "boost": ("rocket-launch", "d", "#b8a7ff", "#6a4be0"),
}

MONO = {"d": ("#3d3f44", "#131416", "#ffffff", .34), "l": ("#fdfdfe", "#c6c9ce", "#1a1b1d", .90),
        "s": ("#a5a8ae", "#5f6268", "#ffffff", .34)}

# Symbols offered when a person changes one app's icon.
CHOICES = ["globe-hemisphere-west", "folder", "file-text", "table", "presentation-chart", "terminal", "sparkle",
           "gear-fine", "bag", "calendar-blank", "cloud-sun", "music-notes", "play-circle", "camera",
           "book-open-text", "image", "note-pencil", "calculator", "user-circle", "chart-line-up", "clock",
           "hard-drives", "cube", "lightbulb", "users", "cloud", "squares-four", "download-simple", "paint-brush",
           "files", "envelope", "chat-circle", "film-strip", "radio", "code", "game-controller", "translate",
           "printer", "keyboard", "palette", "map-pin", "database", "heart", "star", "rocket-launch", "bug",
           "headphones", "microphone", "desktop", "hand"]


# These read better as plain strokes than as filled shapes.
STROKES = {"arrow-clockwise", "arrow-left", "arrow-right", "arrow-square-out", "arrows-in-simple", "arrows-out-simple",
           "caret-down", "caret-left", "caret-right", "caret-up", "caret-up-down", "check", "circle-notch", "code",
           "corners-out", "dots-six-vertical", "dots-three", "magnifying-glass", "minus", "plus", "power", "square", "x"}


def symbol(name, line=False):
    """The installed icon name of a Mochi symbol."""
    return f"mochi-{name}{'-line' if line or name in STROKES else ''}-symbolic"


def tile_for(aid, custom=None):
    """How to draw app `aid`: ("symbol", name, tone, c1, c2), ("picture", path) or None (its own icon)."""
    own = (custom or {}).get(aid, "")       # "symbol:NAME", "own" (the app's icon) or a picture's path
    base = APPS.get(aid) or EXTRA.get(aid)
    if own == "own":
        return None
    if own.startswith("symbol:"):
        name = own[7:]
        if name in CHOICES:
            return ("symbol", name, *(base[1:] if base else ("d", "#8f9bff", "#4b55d0")))
    elif own and os.path.isfile(own):
        return ("picture", own)
    if base:
        return ("symbol", *base)
    return None


# ---------------------------------------------------------------- colours of the Accent style
def _lab(colour):
    def lin(c):
        c /= 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (lin(c) for c in mochi_theme.rgb(colour))
    lms = (0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b,
           0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b,
           0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    l_, m, s = (c ** (1 / 3) for c in lms)
    return (0.2104542553 * l_ + 0.7936177850 * m - 0.0040720468 * s,
            1.9779984951 * l_ - 2.4285922050 * m + 0.4505937099 * s,
            0.0259040371 * l_ + 0.7827717662 * m - 0.8086757660 * s)


def _hex(lab):
    lt, a, b = lab
    l_, m, s = ((lt + 0.3963377774 * a + 0.2158037573 * b) ** 3, (lt - 0.1055613458 * a - 0.0638541728 * b) ** 3,
                (lt - 0.0894841775 * a - 1.2914855480 * b) ** 3)
    rgb = (4.0767416621 * l_ - 3.3077115913 * m + 0.2309699292 * s,
           -1.2684380046 * l_ + 2.6097574011 * m - 0.3413193965 * s,
           -0.0041960863 * l_ - 0.7034186147 * m + 1.7076147010 * s)

    def enc(c):
        c = max(0.0, min(1.0, c))
        return round(255 * (12.92 * c if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055))
    return mochi_theme.hexa([enc(c) for c in rgb])


def blend(a, b, part):
    """Mix two colours the way eyes expect (OKLab), `part` of b."""
    return _hex(tuple(x + (y - x) * part for x, y in zip(_lab(a), _lab(b))))


def tile_colours(style, tone, c1, c2, accent, on_accent):
    """(top, bottom, symbol colour, strength of the light top edge)."""
    if style == "colour":
        return c1, c2, "#ffffff", .34
    if style == "accent":
        if tone == "l":
            return "#ffffff", blend("#ffffff", accent, .30), blend("#000000", accent, .62), .90
        return blend("#ffffff", accent, .62), blend("#000000", accent, .92), on_accent, .34
    return MONO[tone]
