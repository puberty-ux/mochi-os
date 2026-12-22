"""mochi-shell: Mochi's desktop shell for Hyprland (GTK 4 + gtk4-layer-shell).

One process draws, on every monitor, the wallpaper, the top bar and the
dock, plus the popups (launcher, Quick Settings, Today, session menu,
shortcuts). Keyboard shortcuts reach it as GTK application actions over
D-Bus (mochi-shell-ctl), so a key press costs no Python start-up.
"""

import json
import os
import shutil
import subprocess
import sys

from gi.repository import Gdk, Gio, GLib, Gtk

import mochi_apps
import mochi_hypr
import mochi_prefs

from . import services, style
from .bar import Bar
from .common import Popup
from .desktop import Desktop
from .dock import Dock, empty_trash
from .launcher import Launcher
from .quick import QuickSettings
from .session import SessionMenu, Shortcuts
from .today import Today

APP_ID = "org.mochi.Shell"


class Confirm(Popup):
    namespace = "mochi-confirm"
    halign = Gtk.Align.CENTER
    valign = Gtk.Align.CENTER
    dim = True

    def build(self):
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        panel.add_css_class("panel")
        self.text = Gtk.Label(wrap=True, max_width_chars=44, justify=Gtk.Justification.CENTER)
        self.text.add_css_class("heading")
        panel.append(self.text)
        row = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        cancel = Gtk.Button(label="Cancel")
        cancel.connect("clicked", lambda *_: self.close())
        self.ok = Gtk.Button()
        self.ok.add_css_class("danger")
        self.ok.connect("clicked", lambda *_: (self.close(), self.action()))
        row.append(cancel)
        row.append(self.ok)
        panel.append(row)
        self.cancel = cancel
        return panel

    def ask(self, text, button, action):
        self._ensure()
        self.text.set_label(text)
        self.ok.set_label(button)
        self.action = action
        self.open()
        self.cancel.grab_focus()


class Shell:
    def __init__(self):
        self.app = Gtk.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.app.connect("startup", self.on_startup)
        self.app.connect("activate", lambda *_: None)
        self.per_monitor = []
        self.notes_seen_upto = 0
        self.class_cache = {}

    def run(self, argv):
        return self.app.run(argv)

    # ---- start-up
    def on_startup(self, app):
        app.hold()
        self.prefs = mochi_prefs.load()
        self.dark = mochi_prefs.dark_now(self.prefs["theme"])
        self.css = Gtk.CssProvider()
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(), self.css,
                                                  Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.load_css()
        self.load_apps()
        Gio.AppInfoMonitor.get().connect("changed", lambda *_: self.reload_apps())

        self.hub = services.Hub()
        self.sources = services.Sources(self.hub)
        self.launcher = Launcher(self)
        self.quick = QuickSettings(self)
        self.today = Today(self)
        self.session = SessionMenu(self)
        self.shortcuts = Shortcuts(self)
        self.confirm = Confirm(self)
        self.popups = [self.launcher, self.quick, self.today, self.session, self.shortcuts, self.confirm]

        for name, fn in (("launcher", lambda: self.launcher.toggle()),
                         ("quick-settings", lambda: self.quick.toggle()),
                         ("today", lambda: self.today.toggle()),
                         ("session", lambda: self.session.toggle()),
                         ("shortcuts", lambda: self.shortcuts.toggle()),
                         ("dock-focus", self.focus_dock),
                         ("reload", self.reload)):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda *_a, f=fn: f())
            app.add_action(act)

        # Test hook (used by the booted-ISO checks): "state" writes what the
        # bar, dock and Quick Settings show to ~/.cache/mochi/shell-state.json;
        # "click:<tile>" presses a Quick Settings tile like a person would.
        test = Gio.SimpleAction.new("test", GLib.VariantType.new("s"))
        test.connect("activate", lambda _a, param: self.test_hook(param.get_string()))
        app.add_action(test)

        monitors = Gdk.Display.get_default().get_monitors()
        monitors.connect("items-changed", lambda *_: GLib.timeout_add(300, self.build_monitors))
        self.build_monitors()
        # The quick panel subscribes to the hub when built; build it now so its
        # tiles are ready on first open.
        self.quick._ensure()
        self.quick.refresh_extra()   # AI Boost and Night Light have no change signal
        self.today._ensure()
        self.sources.start()
        self.monitor = mochi_prefs.watch(self.on_prefs_file)
        self.apply_system_prefs(startup=True)
        GLib.timeout_add_seconds(60, self.auto_theme_tick)

    def load_css(self):
        reduced = self.prefs["reduced_motion"]
        self.css.load_from_string(style.css(self.dark, reduced) + ("" if reduced else EXTRA_CSS))

    def load_apps(self):
        self.apps = mochi_apps.installed()
        self.apps_by_id = {a["id"]: a for a in self.apps}
        self.class_cache = {}

    def reload_apps(self):
        self.load_apps()
        for m in self.per_monitor:
            m["dock"].render()

    def app_by_id(self, aid):
        return self.apps_by_id.get(aid)

    def app_for_class(self, wm_class):
        if wm_class not in self.class_cache:
            self.class_cache[wm_class] = mochi_apps.match_window(self.apps, wm_class)
        return self.class_cache[wm_class]

    def build_monitors(self):
        for m in self.per_monitor:
            for part in m.values():
                part.destroy()
        self.per_monitor = []
        monitors = Gdk.Display.get_default().get_monitors()
        for i in range(monitors.get_n_items()):
            mon = monitors.get_item(i)
            self.per_monitor.append({"desktop": Desktop(self, mon), "bar": Bar(self, mon), "dock": Dock(self, mon)})
        return False

    def close_popups(self, except_=None):
        for p in self.popups:
            if p is not except_:
                p.close()

    # ---- preferences
    def set_prefs(self, **changes):
        self.prefs.update(changes)
        mochi_prefs.save(self.prefs)
        self.apply_prefs()

    def on_prefs_file(self, prefs):
        if prefs != self.prefs:
            self.prefs = prefs
            self.apply_prefs()

    def apply_prefs(self):
        self.dark = mochi_prefs.dark_now(self.prefs["theme"])
        self.load_css()
        for m in self.per_monitor:
            m["desktop"].show_wallpaper()
            m["dock"].apply_prefs()
        self.apply_system_prefs()
        self.quick.render_tiles()

    def apply_system_prefs(self, startup=False):
        """Make the rest of the system follow: apps' colour scheme, animations,
        mako's colours, Hyprland's animations, Night Light after login."""
        mochi_prefs.apply_colour_scheme(self.dark)
        mochi_prefs.apply_motion(self.prefs["reduced_motion"])
        dark, reduced, night = self.dark, self.prefs["reduced_motion"], self.prefs["night_light"]

        def work():
            if shutil.which("makoctl"):
                subprocess.run(["makoctl", "mode", "-a" if dark else "-r", "dark"], capture_output=True, check=False)
            if mochi_hypr.available():
                try:
                    mochi_hypr.set_animations(not reduced)
                except mochi_hypr.HyprError as err:
                    print(f"mochi-shell: animations: {err}", file=sys.stderr)
            if startup and night and services.night_light_available():
                try:
                    services.set_night_light(True)
                except RuntimeError as err:
                    print(f"mochi-shell: night light: {err}", file=sys.stderr)
        services.run_bg(work)

    def auto_theme_tick(self):
        if self.prefs["theme"] == "auto" and mochi_prefs.dark_now("auto") != self.dark:
            self.apply_prefs()
        return True

    def set_pinned(self, aid, pinned):
        lst = [a for a in self.prefs["pinned"] if a != aid]
        if pinned:
            lst.append(aid)
        self.set_prefs(pinned=lst)

    def set_favourite(self, aid, fav):
        lst = [a for a in self.prefs["favourites"] if a != aid]
        if fav:
            lst.append(aid)
        self.set_prefs(favourites=lst)

    # ---- starting things
    def spawn(self, argv, name=None):
        try:
            mochi_apps.start_scoped(argv, name)
        except OSError as err:
            print(f"mochi-shell: can't start {argv[0]}: {err}", file=sys.stderr)

    def launch(self, app):
        mochi_prefs.add_recent(self.prefs, app["id"])
        mochi_prefs.save(self.prefs)
        try:
            mochi_apps.start(app)
        except (OSError, GLib.Error) as err:
            print(f"mochi-shell: can't start {app['id']}: {err}", file=sys.stderr)

    def launch_action(self, app, action):
        app["info"].launch_action(action, None)

    def open_uri(self, uri):
        try:
            Gio.AppInfo.launch_default_for_uri(uri, None)
        except GLib.Error as err:
            print(f"mochi-shell: can't open {uri}: {err.message}", file=sys.stderr)

    def safely(self, fn, *args):
        def done(_r, error):
            if error:
                print(f"mochi-shell: {fn.__name__}: {error}", file=sys.stderr)
        services.run_bg(fn, *args, done=done)

    def confirm_empty_trash(self, count):
        self.confirm.ask(f"Delete the {count} item{'s' if count != 1 else ''} in the Trash for good? "
                         "This can't be undone.", "Empty Trash", lambda: self.safely(empty_trash))

    def desktop_action(self, name):
        if name == "terminal":
            self.spawn(["ptyxis", "--new-window"])
        elif name == "files":
            self.spawn(["nautilus", "--new-window", os.path.expanduser("~")])
        elif name == "wallpaper":
            self.spawn(["mochi-settings", "--page", "appearance"])
        elif name == "display":
            self.spawn(["mochi-settings", "--page", "display"])
        elif name == "shortcuts":
            self.shortcuts.open()
        elif name == "reload":
            self.reload()

    def focus_dock(self):
        if self.per_monitor:
            self.per_monitor[0]["dock"].focus()

    def test_hook(self, command):
        if command.startswith("launch:"):
            app = self.app_by_id(command[7:])
            if app:
                self.launch(app)
            return
        if command.startswith("click:"):
            tile = getattr(self.quick, "t_" + command[6:], None)
            if tile is not None:
                tile.button.emit("clicked")
            return
        if command == "state":
            path = os.path.join(GLib.get_user_cache_dir(), "mochi", "shell-state.json")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.describe(), f, indent=2, default=str)
            os.replace(path + ".tmp", path)

    def describe(self):
        def tip(w):
            return {"visible": w.get_visible(), "text": w.get_tooltip_text() or ""}

        def children(box):
            child = box.get_first_child()
            while child is not None:
                yield child
                child = child.get_next_sibling()
        bars, docks = [], []
        for m in self.per_monitor:
            b = m["bar"]
            bars.append({"app_name": b.app_name.get_label(), "clock": b.clock_label.get_label(),
                         "workspaces": [w.get_tooltip_text() for w in children(b.ws_box)],
                         "network": tip(b.net), "bluetooth": tip(b.bt), "sound": tip(b.vol), "mic": tip(b.mic),
                         "battery": tip(b.bat_button), "bell": tip(b.bell),
                         "badge": b.badge.get_label() if b.badge.get_visible() else ""})
            docks.append([w.get_tooltip_text() for w in children(m["dock"].box)
                          if isinstance(w, Gtk.Button)])
        quick = {}
        for name in ("wifi", "bt", "dnd", "night", "dark", "air", "profile", "boost"):
            t = getattr(self.quick, "t_" + name)
            quick[name] = {"on": t.button.has_css_class("on"), "subtitle": t.sub.get_label(),
                           "available": t.button.get_sensitive() or t.sub.get_label() == "Working…"}
        session = {}
        if self.session.win is not None and hasattr(self.session, "buttons"):
            session = {k: b.get_sensitive() for k, b in self.session.buttons.items()}
        return {"monitors": len(self.per_monitor), "bars": bars, "docks": docks, "quick": quick,
                "session_buttons": session,
                "dock_size": [[m["dock"].win.get_width(), m["dock"].win.get_height()] for m in self.per_monitor],
                "dark": self.dark, "prefs": self.prefs,
                "popups": {p.namespace: p.visible for p in self.popups},
                "apps": len(self.apps)}

    def reload(self):
        """Start over with the same windows (e.g. after changing apps by hand)."""
        self.prefs = mochi_prefs.load()
        self.load_apps()
        self.apply_prefs()
        self.build_monitors()


EXTRA_CSS = """
.panel.pop { animation: mochi-pop 190ms cubic-bezier(0.22, 1, 0.36, 1); }
@keyframes mochi-pop { from { opacity: 0; transform: translateY(-8px) scale(0.98); } to { opacity: 1; transform: none; } }
.dock button.launching image { animation: mochi-bounce 600ms ease-in-out 2; }
@keyframes mochi-bounce { 0% { transform: none; } 40% { transform: translateY(-10px); } 100% { transform: none; } }
"""


def main(argv):
    shell = Shell()
    return shell.run(argv[:1])

