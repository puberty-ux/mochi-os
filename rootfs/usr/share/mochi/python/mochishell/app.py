"""mochi-shell: Mochi's desktop (GTK 4 + gtk4-layer-shell).

One process draws, on every monitor, the wallpaper, the top bar and the dock,
plus the panels (launcher, Quick Settings, notifications, calendar, menus,
overview, session sheet, Mochi AI). All colours and movement come from one
Theme (mochi_theme), made from the person's settings and the wallpaper behind
the panels. Keyboard shortcuts reach the shell as GTK application actions over
D-Bus (mochi-shell-ctl), so a key press costs no Python start-up.
"""

import contextlib
import json
import os
import shutil
import subprocess
import sys

from gi.repository import Gdk, Gio, GLib, Gtk

import mochi_apps
import mochi_graphics
import mochi_hover
import mochi_hypr
import mochi_icons
import mochi_idle
import mochi_look
import mochi_net
import mochi_memory
import mochi_notify
import mochi_pages
import mochi_person
import mochi_power
import mochi_prefs
import mochi_sysinfo
import mochi_theme
import mochi_wallpaper

from . import services, style
from .assistant import Assistant
from .bar import Bar
from .calendar import CalendarPanel
from .common import Catcher, children
from .desktop import Backdrop, Desktop
from .dock import Dock, empty_trash
from .ghost import Ghost
from .launcher import Launcher
from .menus import Menus
from .notes import Notes, Toasts
from .overview import Overview
from .quick import QuickSettings
from .record import RecordSheet
from .session import Confirm, SessionMenu, Shortcuts
from .symbol import Symbol
from .tour import Tour

APP_ID = "org.mochi.Shell"
# Programs that the desktop starts by their command, and the app each of them opens.
OPENS = {"mochi-settings": "org.mochi.Settings", "gnome-software": "org.gnome.Software", "ptyxis": "org.gnome.Ptyxis"}


class Shell:
    def __init__(self):
        self.app = Gtk.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.app.connect("startup", self.on_startup)
        self.app.connect("activate", lambda *_: None)
        self.app.connect("shutdown", self.on_shutdown)
        self.per_monitor = []                # one {"bar", "dock", "desktop", "catcher"} per screen
        self.popups = []
        self.tidying = 0
        self.spot = None
        self.notes_seen_upto = 0
        self.class_cache = {}
        self.last_look = None
        self.css_text = ""
        self.swapping = 0
        self.recheck = 0
        self.looking = False
        self.look_again = False
        self.wall_timer = 0
        self.awaited = None, 0               # the app that was asked for last (None: any), and until when it counts

    def run(self, argv):
        return self.app.run(argv)

    # ---- start-up
    def on_startup(self, app):
        app.hold()
        self.safe = bool(os.environ.get("MOCHI_SAFE_GRAPHICS"))
        self.has_gpu = os.environ.get("GSK_RENDERER") != "cairo"
        if mochi_look.update_old_configs() and mochi_hypr.available():
            services.run_bg(mochi_hypr.request, "reload")
        self.prefs = mochi_prefs.load()
        self.pointer = self.prefs["pointer"]
        mochi_hover.tooltips_ignore_pointer()
        Gtk.Widget.set_default_direction(Gtk.TextDirection.LTR)      # its words are English, also where the system speaks Persian
        # A blinking text mark is redrawn all the time, and all the glass behind it with it.
        Gtk.Settings.get_default().props.gtk_cursor_blink = False
        display = Gdk.Display.get_default()
        Gtk.IconTheme.get_for_display(display).add_search_path(os.environ.get("MOCHI_ICONS", mochi_icons.FOLDER))
        self.theme = self.new_theme()
        self.dark = self.theme.dark
        self.css, self.glide = Gtk.CssProvider(), Gtk.CssProvider()     # the look; and how it changes, only while it does
        for sheet, above in ((self.css, 10), (self.glide, 11)):
            sheet.connect("parsing-error", lambda _p, section, err: print(
                f"mochi-shell: style: {section.to_string()}: {err.message}", file=sys.stderr))
            # Above the person's gtk.css (which is for apps), so the shell always looks right.
            Gtk.StyleContext.add_provider_for_display(display, sheet, Gtk.STYLE_PROVIDER_PRIORITY_USER + above)
        self.load_css()
        self.load_apps()
        self.new_apps = mochi_apps.Watch(self.reload_apps)

        self.hub = services.Hub()
        self.wm = self.find_windows()
        self.sources = services.Sources(self.hub, self.wm)
        self.menus, self.launcher, self.quick = Menus(self), Launcher(self), QuickSettings(self)
        self.notes, self.calendar, self.assistant = Notes(self), CalendarPanel(self), Assistant(self)
        self.overview, self.session = Overview(self), SessionMenu(self)
        self.shortcuts, self.confirm, self.recorder = Shortcuts(self), Confirm(self), RecordSheet(self)
        self.popups = [self.menus, self.launcher, self.quick, self.notes, self.calendar, self.assistant,
                       self.overview, self.session, self.shortcuts, self.confirm, self.recorder]
        self.toasts = Toasts(self)
        self.ghost, self.tour = Ghost(self), Tour(self)
        self.hub.on("windows", self.overview.on_windows)
        self.hub.on("urgent", self.wants_front)
        self.portal = None                   # the network that wanted a sign-in: said once
        self.room = None                     # how little room the disk had when it was said
        self.hub.on("net", self.wants_sign_in)
        self.idle = ""                       # what hypridle was told last
        # Whatever makes the PC sleep (a menu, the lid of a laptop): it waits until the screen is locked.
        self.guard = mochi_power.Guard(self.before_sleep, self.awake)

        for name, fn in (("launcher", lambda: self.launcher.toggle()), ("quick-settings", lambda: self.quick.toggle()),
                         ("notifications", lambda: self.notes.toggle()), ("today", lambda: self.notes.toggle()),
                         ("calendar", self.toggle_calendar), ("assistant", lambda: self.assistant.toggle()),
                         ("overview", lambda: self.overview.toggle()), ("session", lambda: self.session.toggle()),
                         ("shortcuts", lambda: self.shortcuts.toggle()), ("dock-focus", self.focus_dock),
                         ("tour", lambda: self.tour.toggle()),
                         ("minimise", self.minimise_active), ("record", self.toggle_recording),
                         ("recording-changed", self.check_recording),
                         ("reload", self.reload)):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda *_a, f=fn: f())
            app.add_action(act)
        for name, fn in (("minimise-window", self.minimise), ("restore-window", self.restore_address),
                         # Test hook (used by the booted-ISO checks): "state" writes what the desktop
                         # shows to ~/.cache/mochi/shell-state.json; "click:<tile>" presses a tile.
                         ("test", self.test_hook)):
            act = Gio.SimpleAction.new(name, GLib.VariantType.new("s"))
            act.connect("activate", lambda _a, param, f=fn: f(param.get_string()))
            app.add_action(act)

        monitors = display.get_monitors()
        self.screens_changed = services.Debounce(300, self.build_monitors)
        monitors.connect("items-changed", self.screens_changed)
        self.build_monitors()
        # Quick Settings subscribes to the hub when built; build it now so its
        # tiles are ready on first open.
        self.quick._ensure()
        self.notes._ensure()
        services.run_bg(self._start_notifications, done=lambda *_: self.hub.on("notes", self._remember_quiet))
        self.sources.start()
        self.write_down = services.Debounce(700, lambda: services.run_bg(mochi_prefs.to_disk))
        self.monitor = mochi_prefs.watch(self.on_prefs_file)
        self.apply_system_prefs(startup=True)
        self._extras()
        self.check_recording()               # it may be running since before the desktop restarted
        GLib.timeout_add_seconds(3, self.session_news)
        GLib.timeout_add_seconds(6, self.graphics_news)
        GLib.timeout_add_seconds(30, self.clock_tick)

    def find_windows(self):
        """Who manages the windows: Hyprland, or labwc in the safe session."""
        if mochi_hypr.available():
            return mochi_hypr
        try:
            import mochi_labwc
            return mochi_labwc.Windows(lambda: self.sources.windows())
        except Exception as err:  # noqa: BLE001 - the desktop works without a window list
            print(f"mochi-shell: no window list: {err}", file=sys.stderr)
            return None

    @property
    def full(self):
        """The full desktop (Hyprland), not the safe session."""
        return self.wm is mochi_hypr

    def can(self, what):
        return hasattr(self.wm, what)

    def window(self, what, *args):
        """Ask for a window or workspace change: focus_window, close_window, minimise…"""
        if not self.can(what):
            return
        if self.full:
            self.safely(getattr(self.wm, what), *args)
            return
        try:                                  # labwc's connection belongs to this thread
            getattr(self.wm, what)(*args)
        except Exception as err:  # noqa: BLE001 - e.g. the window closed meanwhile
            print(f"mochi-shell: {what}: {err}", file=sys.stderr)

    def on_shutdown(self, _app):
        self.guard.end()
        self._own_notifications(False)       # mako shows its own popups again

    @staticmethod
    def _own_notifications(on):
        if shutil.which("makoctl"):
            for _ in range(20 if on else 1):  # mako may still be starting at login
                res = subprocess.run(["makoctl", "mode", "-a" if on else "-r", mochi_look.SHELL_MODE],
                                     capture_output=True, check=False)
                if res.returncode == 0:
                    return
                import time
                time.sleep(.5)

    def _start_notifications(self):
        """(In the background) mako forgets Do Not Disturb with every start. Mochi doesn't."""
        self._own_notifications(True)
        if self.prefs["do_not_disturb"]:
            with contextlib.suppress(mochi_notify.NotifyError):
                mochi_notify.set_dnd(True)

    def _remember_quiet(self, st):
        """Whoever switched it: Quick Settings, Mochi Settings, or makoctl. Nothing that is drawn hangs on it, so it is only written down."""
        if st.get("available") and st["dnd"] != self.prefs["do_not_disturb"]:
            self.prefs = mochi_prefs.update(do_not_disturb=st["dnd"])

    # ---- sleeping
    def before_sleep(self):
        """(On a thread; the PC waits for it.)"""
        if self.prefs["ask_again"] and not mochi_power.is_live():
            mochi_power.lock_screen()

    def awake(self):
        """Timers stand still while the PC sleeps. What they were waiting for may be long past."""
        for m in self.per_monitor:
            m["bar"].look_at_the_clock()
        self.clock_tick()
        if self.wall_timer:                  # wallpapers that change with the time of day
            GLib.source_remove(self.wall_timer)
            self._next_wallpaper()
        self.sources.weather_again()

    # ---- the look
    def new_theme(self):
        grids = [m["desktop"].grid for m in self.per_monitor if m["desktop"].grid]
        return mochi_theme.resolve(self.prefs, wall=mochi_wallpaper.backdrop(grids, self.prefs["wallpaper_dim"])
                                   if grids else None, safe=self.safe)

    def load_css(self, animate=False):
        t = self.theme
        text = style.points(style.sheet(t, self.prefs["dock_size"], self.prefs["bar_height"], extra_sizes=range(36, 73)))
        if text == self.css_text:
            return
        self.css_text = text
        if self.swapping:
            GLib.source_remove(self.swapping)
            self.swapping = 0
        glide = style.swap(t, text) if animate else ""
        self.glide.load_from_string(glide)
        self.css.load_from_string(text)
        self.tidy()                       # the old one was big, and so are the wallpapers that often change with it
        if glide:
            def settled():
                self.swapping = 0
                self.glide.load_from_string("")
                return False
            self.swapping = GLib.timeout_add(mochi_theme.ms(t, 500) + 120, settled)

    def time(self, base, part=None):
        """Milliseconds after the person's speed setting (0: no movement)."""
        return mochi_theme.ms(self.theme, base, part)

    def moves(self, part=None):
        """Does this part of the desktop move at all? (Never in safe graphics.)"""
        return self.time(100, part) > 0 and not self.safe

    def clock_text(self, now):
        for m in self.per_monitor:
            return m["bar"].clock.time(now, seconds=False)
        return now.format("%H:%M")

    # ---- apps
    def load_apps(self):
        self.apps = mochi_apps.installed()
        self.apps_by_id = {a["id"]: a for a in self.apps}
        self.class_cache = {}

    def reload_apps(self):
        self.load_apps()
        for m in self.per_monitor:
            m["dock"].render()
            m["desktop"].fill_icons()

    def app_by_id(self, aid):
        return self.apps_by_id.get(aid)

    def app_for_class(self, wm_class):
        if wm_class not in self.class_cache:
            # Apps that hide from the launcher (the welcome guide) have a name and icon too.
            self.class_cache[wm_class] = mochi_apps.match_window(self.apps, wm_class) or mochi_apps.lookup(wm_class)
        return self.class_cache[wm_class]

    def app_for(self, win):
        """The app that a window belongs to: by its class, or by the other windows of the same program (LibreOffice's first
        dialog is just called "soffice"). None for something unknown, and for a question of the system."""
        if mochi_apps.asks(win["class"]):
            return None
        app = self.app_for_class(win["class"])
        if app is None and win.get("pid"):
            mates = [c for c in (self.hub.get("windows") or {}).get("clients", []) if c.get("pid") == win["pid"]]
            app = next(filter(None, (self.app_for_class(c["class"]) for c in sorted(mates, key=lambda c: c["focus"]))), None)
        return app

    def app_for_note(self, note):
        """The app a notification came from, by its desktop entry or its name."""
        app = self.apps_by_id.get(note.get("desktop") or "")
        if app:
            return app
        name = (note.get("app") or "").casefold()
        return next((a for a in self.apps if a["name"].casefold() == name), None) if name else None

    @staticmethod
    def app_from_file(path):
        try:
            info = mochi_apps.DesktopAppInfo.new_from_filename(path)
        except TypeError:
            info = None
        return mochi_apps.describe(info) if info else None

    # ---- monitors
    def build_monitors(self, afresh=False):
        """A bar, a dock and a desktop on every screen. The screens that stay keep theirs: plugging one in
        must not take the wallpaper off the others for a moment."""
        monitors = Gdk.Display.get_default().get_monitors()
        there = [monitors.get_item(i) for i in range(monitors.get_n_items())]
        stay = [m for m in self.per_monitor if m["bar"].monitor in there and not afresh]
        gone = [m for m in self.per_monitor if all(m is not s for s in stay)]
        self.per_monitor = stay[:]
        for m in gone:
            for part in m.values():
                part.destroy()
        for mon in there:
            if all(m["bar"].monitor is not mon for m in stay):
                picture = Backdrop()
                self.per_monitor.append({"bar": Bar(self, mon, picture), "dock": Dock(self, mon, picture)})
                self.per_monitor[-1].update(desktop=Desktop(self, mon, picture), catcher=Catcher(self, mon))
                if not getattr(mon, "watched", False):
                    mon.watched = True
                    mon.connect("invalidate", self.screen_gone)
                    for what in ("geometry", "scale"):          # one change can bring both: look a moment later
                        mon.connect("notify::" + what, lambda m, _what: GLib.timeout_add(250, self.fit_screen, m))
        self.per_monitor.sort(key=lambda m: there.index(m["bar"].monitor))
        self.tidy()
        if gone or len(stay) < len(there):
            for m in stay:                    # another screen may be the main one now
                m["dock"].apply_prefs()
                m["desktop"].apply_prefs()
        return False

    def screen_gone(self, monitor):
        """Unplugged. What was on it goes at once: gtk4-layer-shell would put its bar and dock on another
        screen, on top of the ones there, until the next look at the list of screens."""
        self.ghost.screen_gone(monitor)
        for p in self.popups:
            if p.visible and p.monitor is monitor:
                p.close()
        for m in [m for m in self.per_monitor if m["bar"].monitor is monitor]:
            self.per_monitor = [other for other in self.per_monitor if other is not m]
            for part in m.values():
                part.destroy()

    def fit_screen(self, monitor):
        """This screen has another resolution or scale: another wallpaper, icons that fit, menus that fit."""
        for m in self.per_monitor:
            if m["bar"].monitor is monitor:
                for part in ("bar", "dock", "desktop"):
                    m[part].apply_prefs()
        return False

    def _parts(self, monitor):
        return next((m for m in self.per_monitor if m["bar"].monitor is monitor), None) or \
            (self.per_monitor[0] if self.per_monitor else None)

    def is_main(self, monitor):
        first = Gdk.Display.get_default().get_monitors().get_item(0)
        return monitor is first

    def monitor_now(self):
        """The screen the pointer (Hyprland's focus) is on."""
        screens = Gdk.Display.get_default().get_monitors()
        focused = next((m["name"] for m in (self.hub.get("windows") or {}).get("monitors") or [] if m["focused"]), None)
        found = [screens.get_item(i) for i in range(screens.get_n_items())]
        return next((m for m in found if m.get_connector() == focused), found[0] if found else None)

    def dock_on(self, monitor):
        m = self._parts(monitor)
        dock = m["dock"] if m and "dock" in m else None
        return dock if dock is not None and dock.shown_here else None

    def desk_on(self, monitor):
        m = self._parts(monitor)
        return m["desktop"] if m else None

    # ---- panels
    def close_popups(self, except_=None):
        for p in self.popups:
            if p is not except_:
                p.close()

    @property
    def panel_open(self):
        return any(p.visible for p in self.popups)

    def tidy(self):
        """Something big is gone: a panel, a screen, a picture. A while later its memory goes back to the system."""
        if self.tidying:
            GLib.source_remove(self.tidying)
        self.tidying = GLib.timeout_add_seconds(4, self._tidy)

    def _tidy(self):
        if any(p.visible for p in self.popups) or any(m["dock"].pointer is not None for m in self.per_monitor):
            return True                   # something moves, or is about to: 4 seconds later, then
        self.tidying = 0
        mochi_memory.give_back()
        return False

    def hush(self):
        """A hint in the bar that is showing goes away when a panel opens."""
        for m in self.per_monitor:
            m["bar"].win.trigger_tooltip_query()

    def right_side_busy(self):
        """Is a panel open where new notifications slide in?"""
        return any(p.visible and p.across == "right" for p in self.popups)

    def catch(self, on):
        """Notice clicks outside the open panel."""
        for m in self.per_monitor:
            m["catcher"].show(on)

    def free_spots(self, monitor):
        """Places that keep working while a panel is open: the bar, the dock, notification cards."""
        area = monitor.get_geometry()
        spots = [(0, 0, area.width, self.prefs["bar_height"])]
        dock = self.dock_on(monitor)
        if dock and dock.spot():
            spots.append(dock.spot())
        return spots + self.toasts.spots(monitor)

    def below(self, monitor, rect):
        """What is under this place: "over" (a window), "icons" (something on the desktop) or "" (only
        the wallpaper). Panels get more solid where their text needs it."""
        if self.over_windows(monitor, rect):
            return "over"
        desk = self.desk_on(monitor)
        return "icons" if desk and desk.holds(rect) else ""

    def over_windows(self, monitor, rect):
        st = self.hub.get("windows") or {}
        name = monitor.get_connector() if monitor else ""
        screen = next((m for m in st.get("monitors") or [] if m["name"] == name), None)
        if screen is None:
            return True
        x, y, w, h = rect
        for c in st.get("clients", []):
            if c["workspace"] != screen["workspace"]:
                continue
            cx, cy, cw, ch = c["rect"]
            cx, cy = cx - screen["x"], cy - screen["y"]
            if cx < x + w and x < cx + cw and cy < y + h and y < cy + ch:
                return True
        return False

    def toggle_calendar(self):
        m = self._parts(self.monitor_now())
        if m:
            self.calendar.toggle_at(m["bar"])

    # ---- preferences
    def set_prefs(self, **changes):
        """Change settings and show them at once."""
        self.prefs = mochi_prefs.update(**changes)
        self.apply_prefs()

    def on_prefs_file(self, prefs):
        self.write_down()
        if prefs != self.prefs:
            self.prefs = prefs
            self.apply_prefs()

    def apply_prefs(self):
        before = (self.theme.look, self.theme.icons, self.theme["tint"], self.theme["acc"])
        self.theme = self.new_theme()
        self.dark = self.theme.dark
        after = (self.theme.look, self.theme.icons, self.theme["tint"], self.theme["acc"])
        self.load_css(animate=before != after)
        for m in self.per_monitor:
            m["bar"].apply_prefs()
            m["dock"].apply_prefs()
            m["desktop"].apply_prefs()
        self.apply_system_prefs()
        self.quick.render_tiles()
        self._extras()
        if self.prefs["night_light"] != (self.hub.get("extra") or {}).get("night"):
            self.sources.extra()             # Mochi Settings has the same switch

    def wallpaper_changed(self):
        """Another picture behind the glass: check that text is still readable on it."""
        self.theme = self.new_theme()
        self.load_css()
        self.apply_look()

    def apply_look(self):
        """Hyprland, mako, lock screen, other apps (files + live), one run at a time."""
        if self.looking:
            self.look_again = True
            return
        self.looking = True
        pointer = self.prefs["pointer"]          # what this run hands to Hyprland, whatever is chosen meanwhile

        def done(_changed, error):
            self.looking = False
            if error:
                print(f"mochi-shell: look: {error}", file=sys.stderr)
            if self.pointer != pointer and self.full:
                self.pointer = pointer           # Hyprland looks at it when the pointer is loaded anew
                self.safely(mochi_prefs.apply_pointer)
            if self.look_again:
                self.look_again = False
                self.apply_look()
        services.run_bg(mochi_look.apply, self.theme, self.prefs, mochi_person.picture() or "", done=done)

    def apply_system_prefs(self, startup=False):
        """Make the rest of the system follow: apps' colour scheme and animations,
        Hyprland, notifications, lock screen; after login also Night Light, a
        bigger pointer and the screen reader."""
        mochi_prefs.apply_colour_scheme(self.dark)
        mochi_prefs.apply_motion(self.prefs["reduced_motion"])
        mochi_prefs.apply_icon_theme(self.theme.icons)
        self.apply_look()
        if startup:
            mochi_prefs.apply_buttons("safe" if self.safe else "hyprland")
        idle = mochi_idle.text(self.prefs, self.full, mochi_power.is_live())
        if idle != self.idle:
            self.idle = idle
            services.run_bg(mochi_idle.apply, idle, done=lambda _r, err: err and print(f"mochi-shell: idle: {err}", file=sys.stderr))
        if startup and self.prefs["night_light"]:
            def night():
                if services.night_light_available():
                    services.set_night_light(True)
            services.run_bg(night, done=lambda _r, err: err and print(f"mochi-shell: night light: {err}", file=sys.stderr))
        if startup and mochi_prefs.pointer_size() != mochi_prefs.POINTER:
            mochi_prefs.apply_pointer()
        if startup and self.prefs["screen_reader"]:
            services.run_bg(lambda: subprocess.run(["mochi-screen-reader", "on"], stdout=subprocess.DEVNULL,
                                                   stderr=subprocess.DEVNULL, timeout=60))
        if self.wall_timer:
            GLib.source_remove(self.wall_timer)
            self.wall_timer = 0
        left = mochi_wallpaper.next_change(self.prefs)
        if left is not None:
            self.wall_timer = GLib.timeout_add_seconds(max(1, int(left) + 1), self._next_wallpaper)

    def _next_wallpaper(self):
        self.wall_timer = 0
        for m in self.per_monitor:
            m["desktop"].show_wallpaper()
        self.apply_system_prefs()
        return False

    def _extras(self):
        """Run the small samplers only while something on the desktop shows them."""
        shown = self.prefs["bar_left"] + self.prefs["bar_middle"] + self.prefs["bar_right"]
        self.sources.watch_usage(self.prefs["widgets"].get("monitor", False) or "monitor" in shown)
        self.sources.watch_weather(self.prefs["widgets"].get("weather", False) or "weather" in shown)

    def clock_tick(self):
        if self.prefs["mode"] == "auto" and mochi_prefs.dark_now("auto") != self.dark:
            self.apply_prefs()
        self.disk_news()
        return True

    def set_pinned(self, aid, pinned):
        lst = [a for a in self.prefs["pinned"] if a != aid]
        self.set_prefs(pinned=lst + [aid] if pinned else lst)

    def set_favourite(self, aid, fav):
        lst = [a for a in self.prefs["favourites"] if a != aid]
        self.set_prefs(favourites=lst + [aid] if fav else lst)

    # ---- starting things
    def expect(self, app_id=None, seconds=10):
        self.awaited = app_id, GLib.get_monotonic_time() + seconds * 1_000_000

    def wants_front(self, address):
        """An app wants its window in front. Hyprland only takes note, so nothing pushes itself before what a person
        does. But when this app has just been opened here, and its window is minimised or on another workspace, then
        that window is what the person wants to see."""
        app_id, until = self.awaited
        client = self.client(address)
        if client and GLib.get_monotonic_time() < until and app_id in (None, self.icon_key(client)):
            self.awaited = None, 0
            self.show_window(client)

    def spawn(self, argv, name=None):
        if argv[0] in OPENS:
            self.expect(OPENS[argv[0]])
        try:
            mochi_apps.start_scoped(argv, name)
        except OSError as err:
            self.say(f"Couldn't start {argv[0]}", str(err))

    def launch(self, app):
        self.expect(app["id"])
        self.prefs = mochi_prefs.update(recent=mochi_prefs.add_recent(dict(self.prefs), app["id"])["recent"])
        try:
            mochi_apps.start(app)
        except (OSError, GLib.Error) as err:
            print(f"mochi-shell: can't start {app['id']}: {err}", file=sys.stderr)
            self.say(f"Couldn't start {app['name']}", getattr(err, "message", str(err)))

    def launch_id(self, aid):
        app = self.app_by_id(aid)
        if app:
            self.launch(app)

    def new_window(self, app):
        """The app's own "New window" action, or simply starting it again."""
        info = app["info"]
        action = next((a for a in info.list_actions() or [] if a.replace("_", "-").lower() == "new-window"), None)
        if action:
            self.launch_action(app, action)
        else:
            self.launch(app)

    def launch_action(self, app, action):
        self.expect(app["id"])
        app["info"].launch_action(action, None)

    def app_details(self, app):
        self.spawn(["gnome-software", f"--details={app['id']}.desktop"])

    def open_uri(self, uri):
        self.expect(seconds=5)                # whatever opens it
        try:
            Gio.AppInfo.launch_default_for_uri(uri, None)
        except GLib.Error as err:
            print(f"mochi-shell: can't open {uri}: {err.message}", file=sys.stderr)
            self.say("Couldn't open that", err.message)

    def open_folder(self, path):
        self.open_uri(GLib.filename_to_uri(path, None))

    def show_in_files(self, path):
        def call():
            Gio.bus_get_sync(Gio.BusType.SESSION, None).call_sync(
                "org.freedesktop.FileManager1", "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1",
                "ShowItems", GLib.Variant("(ass)", ([GLib.filename_to_uri(path, None)], "")), None,
                Gio.DBusCallFlags.NONE, 15000, None)
        services.run_bg(call, done=lambda _r, err: err and self.open_folder(os.path.dirname(path)))

    def open_terminal(self, folder):
        self.spawn(["ptyxis", "--new-window", "-d", folder] if shutil.which("ptyxis") else
                   ["foot", "--working-directory", folder])

    def open_settings(self, page=None, app=None):
        argv = ["mochi-settings"]
        if page:
            page = mochi_pages.RENAMED.get(page, page)
            argv += ["--page", page if page in mochi_pages.KEYS else "home"]
        if app:
            argv += ["--app", app]
        self.spawn(argv)

    def open_weather(self):
        self.launch_id("org.gnome.Weather")

    def screenshot(self, kind):
        GLib.timeout_add(self.time(170, "panels") + 80, lambda: self.spawn(["mochi-screenshot", kind]) and False)

    def next_layout(self):
        device = (self.hub.get("keymap") or {}).get("device") or "main"
        self.safely(mochi_hypr.request, f"switchxkblayout {device} next")

    def say(self, title, body="", button=None, run=None):
        """A notification from the desktop itself. With a button there is something to decide:
        then it stays until the person reacts."""
        if not shutil.which("notify-send"):
            return
        if button is None:
            subprocess.Popen(["notify-send", "-a", "Mochi", title, body], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return
        services.run_bg(lambda: subprocess.run(["notify-send", "-u", "critical", "-a", "Mochi", "-A", f"go={button}", title, body],
                                               capture_output=True, text=True, check=False).stdout.strip(),
                        done=lambda said, _error: said == "go" and run())

    # ---- a hotel's or café's network
    def wants_sign_in(self, st):
        """It lets nobody out before its own page was filled in. Said once; the message goes away when the internet is there."""
        used = mochi_net.in_use(st) if st.get("connectivity") == "portal" else None
        name = used and (used["ssid"] or used["connection"] or used["label"])
        title = "{} wants you to sign in".format
        if name and name != self.portal:
            self.say(title(name), "Fill in its page first, then the internet works here.", "Open the page", self.sign_in)
        elif self.portal and st.get("connectivity") in ("full", "none"):
            old = title(self.portal)                       # asked for now: the panel's list of messages can be a moment behind
            services.run_bg(lambda: [mochi_notify.dismiss(n["id"]) for n in mochi_notify.current() if n["summary"] == old])
        if name or st.get("connectivity") in ("full", "none"):
            self.portal = name

    def sign_in(self):
        self.open_uri(mochi_net.portal_page())

    # ---- the session
    def session_news(self):
        """What mochi-hyprland had to do so that there is a desktop."""
        mistake = os.environ.get("MOCHI_OWN_MISTAKE", "")
        if mistake:
            place, _, what = mistake.partition(": ")
            path, _, line = place.rpartition(":")
            where = f"Line {line}: {what[:1].upper()}{what[1:]}." if line.isdigit() else ""
            self.say("Your own Hyprland file has a mistake", f"Mochi started without it. {where or mistake}".strip(),
                     "Open the file", lambda: self.spawn(["gnome-text-editor", path or mistake]))
        elif os.environ.get("MOCHI_RESTARTED"):
            folder = os.path.join(GLib.get_user_cache_dir(), "hyprland")
            self.say("The desktop crashed and started again", "What was open is closed. Hyprland has written down what happened.", "Show it", lambda: self.open_uri(GLib.filename_to_uri(folder)))
        return False

    # ---- a disk that gets full
    def disk_news(self):
        """Said while there is still room to do something about it: programs that can't save any more say the strangest things.
        Once; and once more when only a quarter of that is left."""
        part, free = services.room_left()
        if part > 1.5:
            self.room = None                 # there is room again: next time it counts anew
        elif part < 1 and (self.room is None or part < self.room / 4):
            self.room = part
            live = mochi_power.is_live()
            self.say("The live USB's memory is almost full" if live else "The disk is almost full",
                     f"{mochi_sysinfo.human(free)} left. " + ("What you save here is only kept in the PC's memory. Delete something, or install Mochi." if live else
                                                             "When it is full, apps can't save anything any more. Delete what you don't need, and empty the Trash."),
                     "See what is there", lambda: self.open_settings("storage"))

    # ---- graphics
    def graphics_news(self):
        """Say it when the way of drawing had to change. Where Mochi knows of a fault and
        draws another way, check once per driver version that this way is right."""
        def settings():
            self.open_settings("graphics")
        text = mochi_graphics.message()
        if text:
            self.say("Graphics", text, "Open Graphics", settings)
        way = os.environ.get("GSK_RENDERER", "")
        if self.safe or way in ("", "cairo"):
            return False

        def look():
            if not mochi_graphics.now()["known"] or way in mochi_graphics.remembered()["tests"]:
                return None
            return mochi_graphics.test((way,))[way]

        def seen(result, error):
            if error:
                print(f"mochi-shell: picture test: {error}", file=sys.stderr)
            elif result and result["ok"] is False:
                self.say("Graphics", f"{mochi_graphics.NAMES[way]} doesn't draw right on this PC: {result['says']}.",
                         "Open Graphics", settings)
        GLib.timeout_add_seconds(20, lambda: services.run_bg(look, done=seen) and False)     # not while everything starts
        return False

    # ---- recording the screen
    def start_recording(self):
        self.recorder.open()

    def stop_recording(self):
        services.run_bg(lambda: subprocess.run(["mochi-record", "stop"], capture_output=True, check=False, timeout=60),
                        done=lambda *_: self.check_recording())

    def toggle_recording(self):
        if self.hub.get("recording"):
            self.stop_recording()
        else:
            self.recorder.toggle()

    def record(self, mode, sound):
        argv = ["mochi-record", "start", mode, *(["--sound"] if sound else [])]
        GLib.timeout_add(self.time(170, "panels") + 120, lambda: services.run_bg(
            lambda: subprocess.run(argv, capture_output=True, check=False, timeout=600),
            done=lambda *_: self.check_recording()) and False)

    def check_recording(self):
        """Keep the red light honest: ask the service, and look again while it runs.
        mochi-record calls this when it starts and stops, also from a terminal. (Not by
        systemd's own signals: every question about a unit causes one, so asking never ends.)"""
        def done(result, _error):
            on = bool(result)
            if on != bool(self.hub.get("recording")):
                self.hub.set("recording", on)
            if on and not self.recheck:
                def again():
                    self.recheck = 0
                    self.check_recording()
                    return False
                self.recheck = GLib.timeout_add_seconds(5, again)
        services.run_bg(lambda: subprocess.run(["systemctl", "--user", "is-active", "--quiet", "mochi-recording"],
                                               check=False).returncode == 0, done=done)

    # ---- windows
    def go_workspace(self, n):
        self.window("focus_workspace", n)

    def client(self, address):
        return next((c for c in (self.hub.get("windows") or {}).get("clients", []) if c["address"] == address), None)

    def show_window(self, client):
        """Go to a window; a minimised one comes back to its place first."""
        if client["minimised"] or client["address"] in self.ghost.flights:
            self.ghost.back(client)
        else:
            self.window("focus_window", client["address"])

    def restore_address(self, address):
        client = self.client(address)
        if client:
            self.show_window(client)
        else:                                 # newer than the desktop's list
            self.window("restore", address)

    def icon_key(self, client):
        """Which icon in the dock belongs to this window."""
        app = self.app_for(client)
        return app["id"] if app else "class:" + client["class"]

    def minimise_active(self):
        """Put the window in front away. Hyprland is asked which one that is: the
        shell's own list can be a moment behind right after a change."""
        if self.full:
            services.run_bg(mochi_hypr.active_window, done=lambda win, _error: win and self.minimise(win["address"]))
            return
        win = (self.hub.get("windows") or {}).get("active")
        if win:
            self.minimise(win["address"])

    def minimise(self, address):
        """Put a window away, into its icon in the dock."""
        client = self.client(address)
        if client:
            self.ghost.away(client)
        else:                                 # newer than the desktop's list
            self.window("minimise", address)

    def safely(self, fn, *args):
        def done(_r, error):
            if error:
                print(f"mochi-shell: {fn.__name__}: {error}", file=sys.stderr)
        services.run_bg(fn, *args, done=done)

    # ---- notifications
    def dismiss_notes(self, ids, live):
        def work():
            if live:
                for i in ids:
                    try:
                        mochi_notify.dismiss(i)
                    except mochi_notify.NotifyError:
                        pass
        services.run_bg(work, done=lambda *_: self.sources.hide_notifications(ids))

    # ---- small jobs
    def confirm_empty_trash(self, count):
        self.confirm.ask("Empty the Trash?", f"{count} item{'s are' if count != 1 else ' is'} deleted for good. "
                         "This can't be undone.", "Empty Trash", lambda: self.safely(empty_trash))

    def desktop_action(self, name):
        if name == "terminal":
            self.open_terminal(GLib.get_home_dir())
        elif name == "files":
            self.open_folder(GLib.get_home_dir())

    def focus_dock(self):
        dock = self.dock_on(self.monitor_now())
        if dock:
            self.close_popups()
            dock.focus()

    def reload(self):
        """Start over with the same settings (e.g. after changing apps by hand)."""
        self.prefs = mochi_prefs.load()
        self.load_apps()
        self.apply_prefs()
        self.build_monitors(afresh=True)

    # ---- what the tests read
    def test_hook(self, command):
        kind, _, value = command.partition(":")
        if kind == "launch":
            self.launch_id(value)
        elif kind == "click":
            tile = getattr(self.quick, "t_" + value, None)
            if tile is not None:
                tile.button.emit("clicked")
        elif kind == "menu":
            bar = self.per_monitor[0]["bar"]
            if value in bar.menu_buttons:
                self.menus.toggle_for(value, bar)
        elif kind == "page":
            self.quick.open_page(value)
        elif kind == "search":
            self.launcher.entry.set_text(value)
        elif kind == "dock":               # click an icon of the first dock, by its key
            dock = self.per_monitor[0]["dock"]
            for item in dock.items:
                if item.key == value:
                    dock.activate(item)
                    break
        elif kind == "press":              # a button in the open panel, by what it says
            for panel in self.popups:
                w = find_button(panel.win, value) if panel.visible else None
                if w is not None:
                    w.emit("clicked")
                    break
        elif kind == "where":              # its place on the first screen, for a real mouse
            self.spot = self.find_spot(value)
        elif kind == "state":
            path = os.path.join(GLib.get_user_cache_dir(), "mochi", "shell-state.json")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.describe(), f, indent=2, default=str)
            os.replace(path + ".tmp", path)

    def find_spot(self, words):
        bar = self.per_monitor[0]["bar"]
        places = [(p.win, p.origin_px()) for p in self.popups if p.visible] + [(bar.win, (0, 0))]
        if self.toasts.cards:
            places.append((self.toasts.win, self.toasts.origin_px(bar.monitor)))
        for window, (x, y) in places:
            w = find_button(window, words)
            ok, box = w.compute_bounds(window) if w is not None else (False, None)
            if ok:
                return [round(x + box.get_x() + box.get_width() / 2), round(y + box.get_y() + box.get_height() / 2)]
        return None

    def describe(self):
        def tip(b, name):
            w = b.parts.get(name)
            if w is None:
                return {"visible": False, "text": ""}
            if name == "sound":
                w = b.vol
            return {"visible": w.get_visible(), "text": w.get_tooltip_text() or ""}

        def seen(symbol):
            """An icon that can move: which one it is, whether it moves now, and whether that is because something is under way."""
            return {"icon": symbol.name, "moves": bool(symbol.ticking), "busy": symbol.busy}
        bars, docks, spots = [], [], []
        for m in self.per_monitor:
            b, d = m["bar"], m["dock"]
            bars.append({"app_name": b.app_name.get_label() if "app" in b.parts else "",
                         "clock": b.clock_label.get_label() if "clock" in b.parts else "",
                         "modules": list(b.parts), "wants": b.win.measure(Gtk.Orientation.HORIZONTAL, -1)[0], "gone": b.gone,
                         "workspaces": [w.get_tooltip_text() for w in children(b.ws_box)] if "workspaces" in b.parts else [],
                         "network": tip(b, "network"), "bluetooth": tip(b, "bluetooth"), "sound": tip(b, "sound"),
                         "battery": tip(b, "battery"), "bell": tip(b, "notifications"),
                         "badge": b.badge.get_label() if "notifications" in b.parts and b.badge.get_visible() else "",
                         "recording": b.rec.get_visible(),
                         "icons": {name: seen(find_symbol(w)) for name, w in b.parts.items() if find_symbol(w)}})
            docks.append([i.title + d.state(i.group) for i in d.items])
            spots.append([{"key": i.key, "at": round(getattr(i, "now", 0)), "scale": round(i.scale, 3)} for i in d.items])
        quick = {}
        for name in ("wifi", "bt", "dnd", "night", "dark", "air", "profile", "boost", "vpn"):
            t = getattr(self.quick, "t_" + name)
            quick[name] = {"on": t.button.has_css_class("on"), "subtitle": t.sub.get_label(),
                           "available": t.button.get_sensitive() or t.sub.get_label() == "Working…",
                           "shown": t.box.get_visible(), **seen(t.icon)}
        for name in ("bright", "vol", "mic"):
            info = getattr(self.quick, name + "_row")
            quick[name] = {"value": round(info["scale"].get_value()), "shown": info["box"].get_visible(), **seen(info["icon"])}
        t = self.theme
        return {"monitors": len(self.per_monitor), "bars": bars, "docks": docks, "dock_spots": spots, "quick": quick,
                "session_buttons": {k: b.get_sensitive() for k, b in getattr(self.session, "buttons", {}).items()},
                "dock_bounds": [[round(v) for v in m["dock"].bounds] for m in self.per_monitor],
                "dock_at": [[round(v) for v in m["dock"].spot() or ()] for m in self.per_monitor],
                "dock_hidden": [m["dock"].hidden.end for m in self.per_monitor], "dock_ticks": [m["dock"].ticks for m in self.per_monitor],
                "dark": self.dark, "look": t.look, "icons": t.icons, "accent": t["acc"], "blur": t.blur_on, "performance": t.performance,
                "alpha": {k: p["alpha"] for k, p in t.parts.items()}, "motion": t.motion, "prefs": self.prefs,
                "wallpapers": [m["desktop"].shown[0] if m["desktop"].shown else "" for m in self.per_monitor],
                "flights": {a: [one.home, round(one.way.at(GLib.get_monotonic_time()), 3), one.drawn] for a, one in self.ghost.flights.items()},
                "popups": {p.name: p.visible for p in self.popups}, "toasts": len(self.toasts.cards),
                "note_pictures": pictures_on(self.notes.panel.list) if self.notes.win else [],
                "page_says": words_on(self.quick.stack.get_visible_child()) if self.quick.visible else [],
                "at": {p.name: [round(v) for v in p.rect()] for p in self.popups if p.visible and p.room is not None},
                "on": {p.name: [c for c in ("icons", "over") if any(pane.has_css_class(c) for pane in p.panes())] for p in self.popups if p.visible},
                "frost": [[m["bar"].frost.get_mapped(), m["dock"].row.frost.get_mapped()] for m in self.per_monitor],
                "overview_frost": bool(self.overview.win) and self.overview.frost.get_mapped(),
                "page": [self.quick.stack.get_visible_child_name(), self.quick.stack.get_transition_running()],
                "launcher": self.launcher.describe(), "assistant": self.assistant.describe(), "spot": self.spot, "tour": self.tour.told(),
                "apps": len(self.apps)}


def words_on(widget):
    """What a person reads on a widget: its tooltip and the labels inside it."""
    found = [widget.get_tooltip_text() or "", getattr(widget, "called", "")]
    if isinstance(widget, Gtk.Label):
        found.append(widget.get_label())
    for child in children(widget):
        found += words_on(child) if child.get_visible() else []
    return [w for w in found if w]


def find_symbol(widget):
    """The first icon under `widget` that can move."""
    if isinstance(widget, Symbol):
        return widget
    return next(filter(None, map(find_symbol, children(widget))), None)


def pictures_on(widget):
    """The pictures under `widget` that aren't part of a button, by name (for the tests)."""
    if isinstance(widget, Gtk.Image):
        return [widget.get_icon_name() or (widget.get_gicon().to_string() if widget.get_gicon() else "")]
    return [name for child in children(widget) if not isinstance(child, Gtk.Button) for name in pictures_on(child)]


def find_button(widget, text):
    """The first button under `widget` that says `text` and can be pressed (for the tests)."""
    if isinstance(widget, Gtk.Button) and widget.get_mapped() and widget.get_sensitive() and any(
            text in w for w in words_on(widget)):
        return widget
    return next(filter(None, (find_button(child, text) for child in children(widget))), None)


def main(argv):
    shell = Shell()
    return shell.run(argv[:1])
