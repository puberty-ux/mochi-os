"""Mochi desktop preferences: one JSON file per user, applied to real settings.

~/.config/mochi/shell.json holds what only Mochi uses (dock, pinned apps,
recent apps, light/dark/automatic). Changes that other programs must follow
are written to the places those programs read:
  colour scheme   org.gnome.desktop.interface color-scheme / gtk-theme
                  (GTK 3/4 and libadwaita apps, through the settings portal)
  reduced motion  org.gnome.desktop.interface enable-animations, and
                  Hyprland's animations (applied by the shell at start)
"""

import copy
import datetime
import json
import os

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

DEFAULT_PINNED = ["org.mozilla.firefox", "org.gnome.Nautilus", "org.gnome.Software", "libreoffice-writer",
                  "libreoffice-calc", "libreoffice-impress", "org.gnome.Ptyxis", "org.mochi.Settings",
                  "org.mochi.AI"]

DEFAULTS = {
    "theme": "light",            # light | dark | auto (dark from 19:00 to 7:00)
    "reduced_motion": False,
    "dock_size": 48,             # icon size in pixels: 40, 48 or 56
    "dock_autohide": False,
    "pinned": DEFAULT_PINNED,
    "favourites": [],
    "recent": [],
    "terminal_tips": True,
    "night_light": False,
    "wallpaper": "",             # "" = Mochi's light/dark pair, else an image path
    "welcome_done": False,
}
DOCK_SIZES = (40, 48, 56)
RECENT_MAX = 8


def path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "mochi", "shell.json")


def load():
    prefs = copy.deepcopy(DEFAULTS)
    try:
        with open(path(), encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            for key, value in data.items():
                if key in DEFAULTS and isinstance(value, type(DEFAULTS[key])):
                    prefs[key] = value
    except (OSError, ValueError):
        pass
    if prefs["theme"] not in ("light", "dark", "auto"):
        prefs["theme"] = "light"
    if prefs["dock_size"] not in DOCK_SIZES:
        prefs["dock_size"] = 48
    return prefs


def save(prefs):
    p = path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({k: prefs[k] for k in DEFAULTS if k in prefs}, f, indent=2)
    os.replace(tmp, p)


def update(**changes):
    prefs = load()
    prefs.update(changes)
    save(prefs)
    return prefs


def add_recent(prefs, aid):
    recent = [a for a in prefs["recent"] if a != aid]
    prefs["recent"] = ([aid] + recent)[:RECENT_MAX]
    return prefs


def dark_now(theme, now=None):
    if theme == "dark":
        return True
    if theme == "auto":
        hour = (now or datetime.datetime.now()).hour
        return hour >= 19 or hour < 7
    return False


def _interface():
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup("org.gnome.desktop.interface", True) is None:
        return None
    return Gio.Settings.new("org.gnome.desktop.interface")


def apply_colour_scheme(dark):
    """Tell apps (GTK 4/libadwaita via color-scheme, GTK 3 via gtk-theme)."""
    s = _interface()
    if s is None:
        return False
    want = "prefer-dark" if dark else "default"
    if s.get_string("color-scheme") != want:
        s.set_string("color-scheme", want)
    theme = "Adwaita-dark" if dark else "Adwaita"
    if s.get_string("gtk-theme") != theme:
        s.set_string("gtk-theme", theme)
    Gio.Settings.sync()
    return True


def apply_motion(reduced):
    s = _interface()
    if s is None:
        return False
    if s.get_boolean("enable-animations") == reduced:
        s.set_boolean("enable-animations", not reduced)
        Gio.Settings.sync()
    return True


def watch(callback):
    """Call callback(prefs) whenever the file changes (from Mochi Settings)."""
    folder = os.path.dirname(path())
    os.makedirs(folder, exist_ok=True)
    monitor = Gio.File.new_for_path(folder).monitor_directory(Gio.FileMonitorFlags.WATCH_MOVES, None)
    name = os.path.basename(path())
    pending = []

    def fire():
        pending.clear()
        callback(load())
        return False

    def changed(_m, gfile, other, _event):
        names = {f.get_basename() for f in (gfile, other) if f is not None}
        if name in names and not pending:
            pending.append(GLib.timeout_add(150, fire))
    monitor.connect("changed", changed)
    return monitor
