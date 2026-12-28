"""Mochi desktop preferences: one JSON file per user, applied to real settings.

~/.config/mochi/shell.json holds what only Mochi uses (look, glass, wallpaper,
top bar, dock, movement, pinned apps…). Changes that other programs must
follow are written to the places those programs read:
  colour scheme   org.gnome.desktop.interface color-scheme / gtk-theme
                  (GTK 3/4 and libadwaita apps, through the settings portal)
  reduced motion  org.gnome.desktop.interface enable-animations, and
                  Hyprland's animations (applied by the shell)

Every key has a default and a check: a missing, old or broken value falls
back to the default instead of breaking the desktop. Files from before
Mochi Glass (no "version") are translated, never thrown away.
"""

import contextlib
import copy
import fcntl
import json
import os
import re

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

import mochi_theme  # noqa: E402

VERSION = 2
DEFAULT_PINNED = ["org.mozilla.firefox", "org.gnome.Nautilus", "libreoffice-writer", "org.gnome.Ptyxis",
                  "org.mochi.AI", "org.mochi.Settings", "org.gnome.Calendar", "org.gnome.Weather",
                  "org.gnome.Rhythmbox3", "org.gnome.Showtime"]
OLD_PINNED = ["org.mozilla.firefox", "org.gnome.Nautilus", "org.gnome.Software", "libreoffice-writer",
              "libreoffice-calc", "libreoffice-impress", "org.gnome.Ptyxis", "org.mochi.Settings", "org.mochi.AI"]
DEFAULT_FAVOURITES = ["org.mozilla.firefox", "org.gnome.Nautilus", "libreoffice-writer", "org.gnome.Showtime",
                      "org.gnome.Papers", "org.gnome.Snapshot", "org.gnome.Ptyxis", "org.mochi.AI",
                      "org.mochi.Settings", "org.gnome.Software", "org.gnome.Calendar", "org.gnome.Weather",
                      "org.gnome.Calculator", "org.gnome.TextEditor", "org.gnome.Contacts"]

# Top bar modules: id -> name shown in Mochi Settings.
BAR_MODULES = {
    "menu": "Mochi menu", "app": "App name", "window": "Window", "go": "Go", "help": "Help",
    "workspaces": "Workspaces", "search": "Search", "ai": "Mochi AI", "network": "Network",
    "bluetooth": "Bluetooth", "sound": "Sound", "battery": "Battery", "notifications": "Notifications",
    "clock": "Clock and date", "user": "You and power", "quick": "Quick Settings", "monitor": "System monitor",
    "profile": "Power profile", "weather": "Weather", "layout": "Keyboard layout",
}
MOTION_PARTS = ("windows", "workspaces", "launcher", "dock", "panels", "notifications", "icons")
RECENT_MAX = 10


# ---------------------------------------------------------------- checks
def _one_of(*choices):
    return lambda v: v in choices


def _whole(low, high):
    return lambda v: isinstance(v, int) and not isinstance(v, bool) and low <= v <= high


def _number(low, high):
    return lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and low <= v <= high


def _bool(v):
    return isinstance(v, bool)


def _text(v):
    return isinstance(v, str) and len(v) < 4096


def _texts(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def _text_map(v):
    return isinstance(v, dict) and all(isinstance(k, str) and isinstance(x, str) for k, x in v.items())


def _modules(v):
    return _texts(v) and all(x in BAR_MODULES for x in v) and len(set(v)) == len(v)


def _switches(names):
    return lambda v: isinstance(v, dict) and all(k in names and isinstance(x, bool) for k, x in v.items())


def _glass(v):
    if not isinstance(v, dict):
        return False
    for part, own in v.items():
        if part not in ("all", *mochi_theme.PARTS) or not isinstance(own, dict):
            return False
        for key, value in own.items():
            if key in mochi_theme.SHIFTS:
                if not _whole(-100, 100)(value):
                    return False
            elif key == "radius":
                if not _whole(0, 48)(value):
                    return False
            elif key != "blur" or not isinstance(value, bool):
                return False
    return True


def _custom(v):
    return isinstance(v, dict) and v.get("base") in mochi_theme.LOOKS and all(
        isinstance(v.get(k, ""), str) for k in ("tint", "accent"))


def _times(v):
    return isinstance(v, list) and all(
        isinstance(x, list) and len(x) == 2 and isinstance(x[1], str)
        and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", str(x[0])) for x in v)


_LIGHT, _DARK = ("pure", "silver", "custom"), ("graphite", "colour", "custom")

# key -> (default, check, page it belongs to for "Restore defaults")
SCHEMA = {
    # look
    "mode": ("light", _one_of("light", "dark", "auto"), "appearance"),
    "look_light": ("pure", _one_of(*_LIGHT), "appearance"),
    "look_dark": ("graphite", _one_of(*_DARK), "appearance"),
    "custom": (mochi_theme.DEFAULT_CUSTOM, _custom, "appearance"),
    "keep_wallpaper": (True, _bool, "appearance"),
    # glass
    "glass": ({}, _glass, "glass"),
    "blur": (None, lambda v: v is None or _whole(0, 60)(v), "glass"),       # None: the look's own
    "glass_style": ("frosted", _one_of("frosted", "lens"), "glass"),
    "reduce_transparency": (False, _bool, "glass"),
    "blur_off": (False, _bool, "glass"),
    # icons
    "icons": ("auto", _one_of("auto", "mono", "colour", "accent", "theme"), "icons"),
    "icon_custom": ({}, _text_map, "icons"),
    # wallpaper: a Mochi wallpaper's id or a picture's path
    "wallpaper": ("first-light", _text, "wallpaper"),
    "wallpaper_fit": ("fill", _one_of("fill", "fit", "stretch", "crop"), "wallpaper"),
    "wallpaper_x": (50, _whole(0, 100), "wallpaper"),
    "wallpaper_y": (50, _whole(0, 100), "wallpaper"),
    "wallpaper_zoom": (130, _whole(100, 400), "wallpaper"),
    "wallpaper_dim": (0, _whole(0, 80), "wallpaper"),
    "wallpaper_blur": (0, _whole(0, 60), "wallpaper"),
    "wallpaper_change": ("off", _one_of("off", "daily", "times"), "wallpaper"),
    "wallpaper_since": (0, _whole(0, 9999999), "wallpaper"),                 # the day "daily" began
    "wallpaper_times": ([["07:00", "first-light"], ["18:00", "first-light-dusk"], ["22:00", "eclipse"]],
                        _times, "wallpaper"),
    "wallpaper_screens": ({}, _text_map, "wallpaper"),                       # monitor name -> wallpaper
    "wallpaper_spaces": ({}, _text_map, "wallpaper"),                        # workspace number -> wallpaper
    "lock_wallpaper": ("", _text, "wallpaper"),                              # "" = same as the desktop
    "pictures": ([], _texts, None),                                          # the person's own pictures
    # top bar
    "bar_left": (["menu", "app", "window", "go", "help"], _modules, "topbar"),
    "bar_middle": (["workspaces"], _modules, "topbar"),
    "bar_right": (["search", "ai", "network", "bluetooth", "sound", "battery", "notifications", "clock", "user"],
                  _modules, "topbar"),
    "bar_date": ("words", _one_of("words", "numbers", "hidden"), "topbar"),
    "bar_workspaces": ("numbers", _one_of("numbers", "dots", "names"), "topbar"),
    "bar_height": (40, _whole(32, 56), "topbar"),
    "workspace_names": ({}, _text_map, "topbar"),
    # dock
    "dock_position": ("bottom", _one_of("bottom", "left", "right"), "dock"),
    "dock_size": (52, _whole(36, 72), "dock"),
    "dock_gap": (10, _whole(2, 24), "dock"),
    "dock_magnify": (45, _whole(0, 100), "dock"),
    "dock_autohide": (False, _bool, "dock"),
    "dock_dots": (True, _bool, "dock"),
    "dock_every_screen": (True, _bool, "dock"),
    "pinned": (DEFAULT_PINNED, _texts, None),
    # movement
    "reduced_motion": (False, _bool, "motion"),
    "motion_speed": (1.0, _number(0.25, 3), "motion"),
    "motion_strength": (100, _whole(0, 150), "motion"),
    "motion_parts": ({}, _switches(MOTION_PARTS), "motion"),
    "minimise_effect": ("fly", _one_of("fly", "genie"), "motion"),           # genie: an experiment
    # accessibility
    "high_contrast": (False, _bool, "access"),
    "magnifier": (False, _bool, "access"),
    "screen_reader": (False, _bool, "access"),
    # graphics. The last two are read by mochi-graphics before the desktop starts.
    "performance": ("auto", _one_of("auto", *mochi_theme.PERFORMANCE), "graphics"),
    "pointer": ("auto", _one_of("auto", "desktop", "card"), "graphics"),     # who draws the mouse pointer
    "drawing": ("auto", _one_of("auto", "vulkan", "gl", "cairo"), "graphics"),       # how apps draw
    # power: minutes without anybody at the PC. 0: never
    "screen_off": (0, _whole(0, 240), "power"),
    "sleep_after": (0, _whole(0, 480), "power"),
    "ask_again": (True, _bool, "power"),                                     # the password, after the PC slept or the screen was off
    # desktop
    "desktop_icons": (True, _bool, "desktop"),
    "desktop_mark": (True, _bool, "desktop"),
    "widgets": ({"monitor": False}, _switches(("monitor", "clock", "weather")), "desktop"),
    # everything else
    "favourites": (DEFAULT_FAVOURITES, _texts, None),
    "recent": ([], _texts, None),
    "quiet_apps": ([], _texts, None),                                        # apps whose popups stay hidden
    "terminal_tips": (True, _bool, None),
    "night_light": (False, _bool, None),
    "do_not_disturb": (False, _bool, None),                                  # mako forgets it with every start
    "welcome_done": (False, _bool, None),
}
DEFAULTS = {key: spec[0] for key, spec in SCHEMA.items()}
PAGES = ("appearance", "glass", "wallpaper", "icons", "topbar", "dock", "motion", "access", "graphics", "power", "desktop")


def path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "mochi", "shell.json")


def migrate(data):
    """Settings from before Mochi Glass, in today's words."""
    new = {k: v for k, v in data.items() if k in SCHEMA and k not in ("dock_size", "pinned", "wallpaper")}
    if data.get("theme") in ("light", "dark", "auto"):
        new["mode"] = data["theme"]
    if data.get("dock_size") in (40, 48, 56) and data["dock_size"] != 48:
        new["dock_size"] = {40: 44, 56: 60}[data["dock_size"]]
    if data.get("wallpaper"):          # a picture the person chose
        new["wallpaper"] = data["wallpaper"]
        new["pictures"] = [data["wallpaper"]]
    if isinstance(data.get("pinned"), list) and data["pinned"] != OLD_PINNED:
        new["pinned"] = data["pinned"]
    if new.get("favourites") == []:    # untouched: the old default was empty
        del new["favourites"]
    return new


def clean(data):
    """A complete, valid set of preferences from whatever `data` holds."""
    prefs = copy.deepcopy(DEFAULTS)
    if not isinstance(data, dict):
        return prefs
    if "version" not in data:
        data = migrate(data)
    if data.get("low_resource") is True and "performance" not in data:       # a switch, before there were four modes
        data = dict(data, performance="low")
    for key, (_default, check, _page) in SCHEMA.items():
        if key in data:
            try:
                good = check(data[key])
            except (TypeError, ValueError, AttributeError):
                good = False
            if good:
                prefs[key] = copy.deepcopy(data[key])
    # A module can only be in one place.
    seen = set()
    for area in ("bar_left", "bar_middle", "bar_right"):
        prefs[area] = [m for m in prefs[area] if not (m in seen or seen.add(m))]
    return prefs


def load():
    try:
        with open(path(), encoding="utf-8") as f:
            return clean(json.load(f))
    except (OSError, ValueError):
        return clean({})


def save(prefs):
    p = path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = f"{p}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump({"version": VERSION, **{k: prefs[k] for k in DEFAULTS if k in prefs}}, f, indent=2)
    os.replace(tmp, p)


@contextlib.contextmanager
def _locked():
    """One writer at a time: the shell and Mochi Settings share this file."""
    folder = os.path.dirname(path())
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, ".lock"), "w", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield


def update(**changes):
    """Change some keys, keeping whatever another program saved meanwhile."""
    unknown = set(changes) - set(SCHEMA)
    if unknown:
        raise KeyError(f"unknown preference: {', '.join(sorted(unknown))}")
    with _locked():
        prefs = load()
        prefs.update(changes)
        prefs = clean({"version": VERSION, **prefs})
        save(prefs)
    return prefs


def to_disk():
    """What was chosen outlives a power cut a moment later. By itself the file system writes it down within half a minute. (Slow: not on the main thread.)"""
    for place in (path(), os.path.dirname(path())):
        with contextlib.suppress(OSError):
            handle = os.open(place, os.O_RDONLY)
            try:
                os.fsync(handle)
            finally:
                os.close(handle)


def restore(page):
    """Restore defaults for one Settings page."""
    return update(**{k: copy.deepcopy(d) for k, (d, _c, p) in SCHEMA.items() if p == page})


def changed(prefs, page):
    """Does this page differ from its defaults?"""
    return any(prefs[k] != d for k, (d, _c, p) in SCHEMA.items() if p == page)


def add_recent(prefs, aid):
    recent = [a for a in prefs["recent"] if a != aid]
    prefs["recent"] = ([aid] + recent)[:RECENT_MAX]
    return prefs


def dark_now(mode, now=None):
    return mochi_theme.dark_now(mode, now)


def choose_look(prefs, look):
    """The changes that make `look` the current one: it takes its own slot
    (light or dark), and the mode follows when it would not show now."""
    dark = mochi_theme.tokens_for(look, prefs)["dark"]
    changes = {"look_dark" if dark else "look_light": look}
    if mochi_theme.dark_now(prefs["mode"]) != dark:
        changes["mode"] = "dark" if dark else "light"
    if look != "custom" and look in mochi_theme.LOOKS and not prefs["keep_wallpaper"]:
        changes["wallpaper"] = mochi_theme.LOOKS[look]["wallpaper"]
    elif look == "custom" and not prefs["keep_wallpaper"]:
        changes["wallpaper"] = "drift-mono"
    return changes


def customise(prefs, **mixins):
    """Accent or glass colour on top of today's look: becomes the Custom look."""
    look = mochi_theme.look_now(prefs)
    custom = dict(prefs["custom"]) if look == "custom" else {"base": look, "tint": "", "accent": ""}
    custom.update(mixins)
    trial = dict(prefs, custom=custom)
    return {"custom": custom, **choose_look(dict(trial, keep_wallpaper=True), "custom")}


# ---------------------------------------------------------------- the rest of the system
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


POINTER = 24          # the normal size, in px


def apply_icon_theme(style):
    """Folders in Files and other apps follow Mochi's icon style (not when a person
    chose another icon theme: then style is "theme")."""
    s = _interface()
    name = {"mono": "Mochi", "accent": "Mochi", "colour": "Mochi-Colour"}.get(style)
    if s is not None and name and s.get_string("icon-theme") != name:
        s.set_string("icon-theme", name)
        Gio.Settings.sync()


# Hyprland can't minimise for an app, and ignores an app's maximise button so that apps
# don't open over the tiling. There these buttons would do nothing: only Close is shown.
BUTTONS = {"hyprland": "appmenu:close", "safe": "appmenu:minimize,maximize,close"}


def apply_buttons(session):
    """The title bar buttons of other apps, unless a person chose their own order."""
    source = Gio.SettingsSchemaSource.get_default()
    if source is None or source.lookup("org.gnome.desktop.wm.preferences", True) is None:
        return
    s = Gio.Settings.new("org.gnome.desktop.wm.preferences")
    now = s.get_string("button-layout")
    if now in BUTTONS.values() and now != BUTTONS[session]:
        s.set_string("button-layout", BUTTONS[session])
        Gio.Settings.sync()


def pointer_size():
    s = _interface()
    size = s.get_int("cursor-size") if s is not None else POINTER
    return size if size > 0 else POINTER


def set_pointer_size(px):
    s = _interface()
    if s is not None and s.get_int("cursor-size") != px:
        s.set_int("cursor-size", px)
        Gio.Settings.sync()
    apply_pointer()


def apply_pointer():
    """Hyprland draws the pointer itself and doesn't read that setting: tell it."""
    import mochi_hypr
    s = _interface()
    if s is not None and mochi_hypr.available():
        mochi_hypr.request(f"setcursor {s.get_string('cursor-theme') or 'Adwaita'} {pointer_size()}")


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

    def changed_file(_m, gfile, other, _event):
        names = {f.get_basename() for f in (gfile, other) if f is not None}
        if name in names and not pending:
            pending.append(GLib.timeout_add(50, fire))
    monitor.connect("changed", changed_file)
    return monitor
