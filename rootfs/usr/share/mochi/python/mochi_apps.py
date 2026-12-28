"""Installed apps for the Mochi launcher and dock.

Apps come only from installed desktop entries (Gio), filtered the way the
desktop spec says (NoDisplay, Hidden, OnlyShowIn/NotShowIn for this session),
so nothing that isn't installed is ever shown. Each app gets one Mochi
category; search ranks name matches above keywords and descriptions.
"""

import os
import shutil
import subprocess
import time
import unicodedata

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

try:  # GLib 2.86+ moved it to GioUnix (the Gio name still works, with a warning)
    gi.require_version("GioUnix", "2.0")
    from gi.repository import GioUnix  # noqa: E402
    DesktopAppInfo = GioUnix.DesktopAppInfo
except (ImportError, ValueError):
    DesktopAppInfo = Gio.DesktopAppInfo

CATEGORIES = ["Internet", "Graphics", "Multimedia", "Productivity", "Utilities", "System", "Development", "AI"]

# Desktop-file categories -> Mochi category, checked in this order.
RULES = [
    ("AI", {"ArtificialIntelligence"}),
    ("Development", {"Development", "IDE", "Debugger", "RevisionControl"}),
    ("Internet", {"Network", "WebBrowser", "Email", "Chat", "InstantMessaging", "FileTransfer"}),
    ("Productivity", {"Office", "Calendar", "ContactManagement", "WordProcessor", "Spreadsheet",
                      "Presentation"}),
    ("Graphics", {"Graphics", "Photography", "2DGraphics", "3DGraphics", "RasterGraphics", "VectorGraphics"}),
    ("Multimedia", {"AudioVideo", "Audio", "Video", "Player", "Recorder"}),
    ("System", {"System", "Settings", "PackageManager", "Monitor", "Emulator", "HardwareSettings", "FileManager",
                "Filesystem"}),
    ("Utilities", {"Utility", "Accessories", "Calculator", "Clock", "TerminalEmulator", "TextEditor", "Archiving",
                   "Compression", "FileTools"}),
]
# A few apps whose desktop categories put them somewhere surprising.
OVERRIDES = {"org.mochi.AI": "AI", "org.mochi.Commands": "Utilities", "org.mochi.Connections": "System",
             "org.gnome.DiskUtility": "System", "org.gnome.Ptyxis": "Utilities", "org.gnome.TextEditor": "Utilities",
             "org.gnome.Weather": "Internet", "org.gnome.Papers": "Productivity", "org.gnome.Loupe": "Graphics",
             "org.gnome.Snapshot": "Graphics", "org.gnome.FileRoller": "Utilities", "org.gnome.Calculator": "Utilities"}


def fold(text):
    """Lowercase without accents, so 'cafe' finds 'Café'."""
    norm = unicodedata.normalize("NFKD", text or "")
    return "".join(c for c in norm if not unicodedata.combining(c)).casefold()


def app_id(info):
    did = info.get_id() or ""
    return did[:-8] if did.endswith(".desktop") else did


def category(info):
    aid = app_id(info)
    if aid in OVERRIDES:
        return OVERRIDES[aid]
    cats = set(filter(None, (info.get_categories() or "").split(";")))
    for name, keys in RULES:
        if cats & keys:
            return name
    return "Utilities"


def short_name(name):
    """For the small labels in the launcher: "LibreOffice Writer" -> "Writer"."""
    for suite in ("LibreOffice ", "Mochi "):
        rest = name.removeprefix(suite)
        if rest != name and len(rest) > 2:        # "Mochi AI" keeps its name
            return rest
    return name


def describe(info):
    name = info.get_display_name() or info.get_name() or app_id(info)
    return {"id": app_id(info), "name": name, "short": short_name(name),
            "generic": info.get_generic_name() or "", "comment": info.get_description() or "",
            "keywords": list(info.get_keywords() or []), "category": category(info),
            "icon": info.get_icon(), "wmclass": info.get_startup_wm_class() or "",
            "exec": info.get_executable() or "", "info": info}


def installed():
    """Visible apps for this session, sorted by name."""
    apps, wine = [], shutil.which("wine")
    for info in Gio.AppInfo.get_all():
        # GLib already leaves out entries whose program isn't installed. But not those of Windows programs: they start with "env".
        if not isinstance(info, DesktopAppInfo) or not info.should_show() or not wine and "/applications/wine/" in (info.get_filename() or ""):
            continue
        apps.append(describe(info))
    return sorted(apps, key=lambda a: fold(a["name"]))


class Watch:
    """changed() whenever an app comes, goes or changes. Keep this object: whoever lets go of GIO's own hears nothing any more.

    GIO has an ear at the folder with the apps' entries, but not at the folders inside it, and that is where Wine puts those of Windows programs.
    So here is one for them, and when something moves there, GIO is told to look again: a small file comes and goes in the folder it listens to."""

    def __init__(self, changed):
        self.changed, self.folder, self.ears, self.soon = changed, os.path.join(GLib.get_user_data_dir(), "applications"), {}, 0
        self.gio = Gio.AppInfoMonitor.get()
        self.gio.connect("changed", self.heard)
        self.look()

    def heard(self, _gio):
        self.changed()
        self.look()

    def look(self):
        """Have an ear at every folder below. What was put into a new one before that is not lost: GIO looks again in any case."""
        there = {folder for folder, _subs, _files in os.walk(self.folder)} - {self.folder}
        for gone in set(self.ears) - there:
            self.ears.pop(gone).cancel()
        for new in there - set(self.ears):
            self.ears[new] = ear = Gio.File.new_for_path(new).monitor_directory(Gio.FileMonitorFlags.NONE, None)
            ear.connect("changed", self.moved)
            self.moved()

    def moved(self, *_what):
        self.soon = self.soon or GLib.timeout_add(700, self.nudge)

    def nudge(self):
        self.soon = 0
        try:
            nudge = os.path.join(self.folder, f".mochi-{os.getpid()}")
            with open(nudge, "w", encoding="ascii"):
                pass
            os.unlink(nudge)
        except OSError:                                          # a home without room, or a folder that belongs to somebody else
            self.changed()
        return False


def lookup(aid):
    try:
        info = DesktopAppInfo.new(aid + ".desktop")
    except TypeError:
        info = None
    return describe(info) if info else None


def score(app, query):
    """Higher is better; 0 means no match."""
    q = fold(query).strip()
    if not q:
        return 1
    name = fold(app["name"])
    words = name.replace("-", " ").split()
    if name == q:
        return 100
    if name.startswith(q):
        return 90
    if any(w.startswith(q) for w in words):
        return 80
    if q in name:
        return 70
    if any(fold(k).startswith(q) for k in app["keywords"]):
        return 60
    if fold(app["generic"]).find(q) >= 0:
        return 50
    if any(q in fold(k) for k in app["keywords"]):
        return 45
    if q in fold(app["comment"]):
        return 30
    if q in fold(app["exec"]) or q in fold(app["id"]):
        return 20
    return 0


def search(apps, query):
    hits = [(score(a, query), a) for a in apps]
    return [a for s, a in sorted(hits, key=lambda h: (-h[0], fold(h[1]["name"]))) if s > 0]


# Windows that ask something for an app or for the system: which file, may it use the camera, your password.
QUESTIONS = ("xdg-desktop-portal", "polkit-mate-authentication-agent", "gcr-prompter")


def asks(wm_class):
    """Is this window a question, and not an app?"""
    return (wm_class or "").startswith(QUESTIONS)


SAME = {"soffice": "libreoffice-startcenter"}          # LibreOffice's window before it has a document, e.g. when it brings back what a power cut took


def match_window(apps, wm_class):
    """Which installed app a window belongs to (by its class / app id)."""
    if not wm_class:
        return None
    wc = SAME.get(wm_class.lower(), wm_class.lower())
    for a in apps:
        if a["wmclass"] and a["wmclass"].lower() == wc:
            return a
    for a in apps:
        aid = a["id"].lower()
        if aid == wc or aid.rsplit(".", 1)[-1] == wc or a["exec"].lower() == wc:
            return a
    return None


def match_sound(apps, names):
    """Which installed app a program that plays belongs to: by its ids, or by the name that it gives itself."""
    said = {name.casefold() for name in names}
    return next(filter(None, (match_window(apps, name) for name in names)), None) or next((a for a in apps if a["name"].casefold() in said), None)


def launch(app, context=None):
    info = app["info"] if isinstance(app, dict) else app
    return info.launch([], context)


def start_scoped(argv, name=None):
    """Start a program in its own systemd scope, app-mochi-<name>-<n>.scope
    (the freedesktop naming): it outlives whoever started it, and Task Manager
    can tell which app its processes belong to."""
    env = dict(os.environ)
    env.pop("LD_PRELOAD", None)
    safe = "".join(c if c.isalnum() or c in "._" else "_" for c in (name or os.path.basename(argv[0])))[:60]
    cmd = list(argv)
    if shutil.which("systemd-run"):
        unit = f"app-mochi-{safe}-{os.getpid()}-{int(time.monotonic() * 1000) % 1000000}.scope"
        cmd = ["systemd-run", "--user", "--scope", "--collect", "--quiet", "--slice=app.slice",
               f"--unit={unit}", "--", *argv]
    return subprocess.Popen(cmd, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, start_new_session=True)


def start(app):
    """Start an installed app the way the launcher does."""
    path = app["info"].get_filename()
    if app["info"].get_boolean("DBusActivatable"):
        # The bus starts these (in their own unit). Ask from this long-lived
        # process: a short-lived `gio launch` can leave before the request is
        # handled, and then nothing opens (seen while filming the tour).
        return launch(app)
    if path and shutil.which("gio"):
        return start_scoped(["gio", "launch", path], name=app["id"])
    return launch(app)


def from_unit_name(apps, name):
    """The app a scope name (app-mochi-<name>-…) or window belongs to."""
    if not name:
        return None
    for a in apps:
        if name in (a["id"], a["id"].replace("-", "_")) or name.lower() == a["exec"].lower():
            return a
    return None
