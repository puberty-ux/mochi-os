"""The top bar: Mochi menu, app and window menus | workspaces | status modules.

Which module sits where comes from Mochi Settings (bar_left, bar_middle,
bar_right). Every icon shows a real service (see services.py). Icons with no
hardware behind them (no battery, no Bluetooth adapter) are left out, and
errors show as an icon with the reason in its tooltip.
"""

import collections

from gi.repository import Gio, GLib, Gtk

import mochi_apps
import mochi_net
import mochi_person
import mochi_power

from . import services
from .common import (Edge, Layer, LayerShell, button, children, clear, forget, icon, label_for, layer_window, row,
                     set_icon, text)
from .desktop import Frost
from .symbol import Symbol

CLOCK_SCHEMA = "org.gnome.desktop.interface"
NARROW = 1180        # below this the Window, Go and Help menus live in the app menu
# On a small screen, with big letters or many parts, not all of it fits. These step aside, one after the other, until the rest does: otherwise the clock,
# the network and the way to switch the PC off would be beyond the edge. Everything here can be reached another way, too: in the app menu, in Quick
# Settings, in the launcher, or with its keys.
GIVES_WAY = ("help", "go", "window", "weather", "monitor", "profile", "ai", "search", "layout", "app", "workspaces")


def wifi_icon(strength):
    if strength is None:
        return "wifi-none"
    for limit, name in ((70, "high"), (40, "medium"), (10, "low")):
        if strength >= limit:
            return "wifi-" + name
    return "wifi-none"


Net = collections.namedtuple("Net", "icon tip problem busy", defaults=(False, False))


def radio_on(st):
    """Switched off counts at once, also while NetworkManager still takes the connection down."""
    return st["wifi_enabled"] and st.get("wifi_hardware", True)


def network_icon(st):
    """What the bar says about the network: how this PC is online, or why it isn't."""
    if not st or not st.get("available"):
        return Net("network-slash", (st or {}).get("hint") or "Network service not running", problem=True)
    d = mochi_net.in_use(st) or mochi_net.joining(st)
    if d and (d["kind"] != "wifi" or radio_on(st)):
        if d["kind"] == "wifi":
            return Net(wifi_icon(d["strength"]) if d["connected"] else "wifi-none", st["hint"], busy=not d["connected"])
        return Net("cell-signal-full" if d["kind"] == "modem" else "network", st["hint"])
    return Net(wifi_state(st).icon if any(d["kind"] == "wifi" for d in st["devices"]) else "network-slash", st["hint"])


def wifi_state(st):
    """The same for Wi-Fi alone, whatever else is connected. Without words when there are none to say."""
    if not radio_on(st):
        return Net("wifi-slash", "Off")
    wifi = [d for d in st["devices"] if d["kind"] == "wifi"]
    on = next((d for d in wifi if d["connected"]), None)
    if on:
        return Net(wifi_icon(on["strength"]), on["ssid"] or "Connected")
    if mochi_net.joining({"devices": wifi}):
        return Net("wifi-none", "Connecting…", busy=True)
    return Net("wifi-x", "Not connected")


def bluetooth_icon(st):
    """On, off, or connected to something."""
    if not st["adapters"] or not st["adapters"][0]["powered"]:
        return "bluetooth-slash"
    return "bluetooth-connected" if any(d["connected"] for d in st["devices"]) else "bluetooth"


def volume_icon(dev):
    if dev is None:
        return "speaker-none"
    if dev["muted"]:
        return "speaker-x"
    if dev["volume"] == 0:
        return "speaker-none"
    return "speaker-high" if dev["volume"] >= 50 else "speaker-low"


def battery_icon(b):
    if b["state"] in ("charging", "full"):
        return "battery-charging" if b["state"] == "charging" else "battery-full"
    for limit, name in ((85, "full"), (60, "high"), (35, "medium"), (12, "low")):
        if b["percent"] >= limit:
            return "battery-" + name
    return "battery-warning"


def default_device(devs):
    return next((d for d in devs if d["default"]), devs[0] if devs else None)


def avatar(size, symbol_size):
    """The person's picture in a circle, or a plain figure."""
    box = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, overflow=Gtk.Overflow.HIDDEN,
                  hexpand=False)      # said outright, or the figure inside would stretch the whole bar
    box.add_css_class("avatar")
    box.set_size_request(size, size)
    path = mochi_person.picture()
    if path:
        pic = Gtk.Picture.new_for_filename(path)
        pic.set_content_fit(Gtk.ContentFit.COVER)
        pic.set_size_request(size, size)
        box.append(pic)
    else:
        img = icon("user", symbol_size)
        img.set_hexpand(True)
        box.append(img)
    return box


class Clock:
    """Date and time in the person's formats, shared by the bar and the calendar."""

    def __init__(self, changed):
        source = Gio.SettingsSchemaSource.get_default()
        self.settings = None
        if source is not None and source.lookup(CLOCK_SCHEMA, True) is not None:
            self.settings = Gio.Settings.new(CLOCK_SCHEMA)
            self.settings.connect("changed", lambda *_: changed())

    def _flag(self, key):
        return self.settings is None or self.settings.get_boolean(key)

    @property
    def twelve(self):
        return self.settings is not None and self.settings.get_string("clock-format") == "12h"

    @property
    def seconds(self):
        return self.settings is not None and self.settings.get_boolean("clock-show-seconds")

    def time(self, now, seconds=None):
        sec = ":%S" if (self.seconds if seconds is None else seconds) else ""
        return " ".join(now.format("%l:%M" + sec + " %p" if self.twelve else "%H:%M" + sec).split())

    def date(self, now, style):
        """style: words (Tue 22 Dec), numbers (22/12/2026) or hidden. The switches on
        the Date & Time page (weekday, date) count for the words."""
        if style == "hidden":
            return ""
        if style == "numbers":
            return now.format("%d/%m/%Y")
        parts = [p for p, on in (("%a", self._flag("clock-show-weekday")), ("%e %b", self._flag("clock-show-date"))) if on]
        return " ".join(now.format(" ".join(parts)).split()) if parts else ""


class Bar:
    def __init__(self, shell, monitor, picture):
        self.shell = shell
        self.monitor = monitor
        self.win = layer_window(shell.app, "mochi-bar", Layer.TOP, [Edge.TOP, Edge.LEFT, Edge.RIGHT],
                                monitor=monitor)
        self.root = Gtk.CenterBox()
        self.root.add_css_class("bar")
        away = Gtk.GestureClick()        # a click on the empty bar closes an open panel
        away.connect("released", lambda *_: shell.close_popups())
        self.root.add_controller(away)
        self.frost = Frost(picture)
        glass = Gtk.Overlay(child=self.frost)
        glass.add_overlay(self.root)
        glass.set_measure_overlay(self.root, True)
        self.win.set_child(glass)
        self.clock = Clock(lambda: self.apply_prefs())        # seconds and 24 hours need another place, and another beat
        self.ticking = 0
        self.parts = {}
        self.menu_buttons = {}
        self.layout = None
        self.rung = None                 # the newest notification that the bell has rung for (None: nothing heard yet)
        self.subs = [("windows", self.on_windows), ("net", self.on_net), ("bt", self.on_bt),
                     ("sound", self.on_sound), ("power", self.on_power), ("notes", self.on_notes),
                     ("usage", self.on_usage), ("weather", self.on_weather), ("keymap", self.on_keymap),
                     ("recording", self.on_recording)]
        self.gone = []                   # what has stepped aside
        self.fit = services.Debounce(60, self._fit)
        self.apply_prefs()
        for key, cb in self.subs:
            shell.hub.on(key, cb)
            shell.hub.on(key, self.fit)  # what it says now may be longer
        self.win.present()

    # ---- building
    def apply_prefs(self):
        p = self.shell.prefs
        layout = (p["bar_left"], p["bar_middle"], p["bar_right"], p["bar_workspaces"], p["bar_height"], p["bar_date"], self.clock.seconds,
                  p["workspace_names"], self.monitor.get_geometry().width, self.win.get_settings().get_property("gtk-xft-dpi"))
        self.win.set_default_size(-1, p["bar_height"])
        LayerShell.set_exclusive_zone(self.win, p["bar_height"])
        self.frost.set_visible(self.shell.theme.parts["bar"]["own"])
        if layout == self.layout:
            self._render_clock()
            self.fit()
            return
        self.layout = layout
        self.build()

    def _fit(self, *_):
        """Leave out what doesn't fit (see GIVES_WAY). build() starts with everything again."""
        room = self.monitor.get_geometry().width
        for name in GIVES_WAY:
            if self.win.measure(Gtk.Orientation.HORIZONTAL, -1)[0] <= room:
                break
            widget = self.parts.get(name)
            if widget is not None and name not in self.gone and widget.get_parent() is not None:
                widget.get_parent().remove(widget)
                self.gone.append(name)
        return False

    @property
    def narrow(self):
        return self.monitor.get_geometry().width < NARROW

    @property
    def in_app_menu(self):
        """The menus that belong into the bar and aren't there for lack of room: the app menu has them."""
        return self.narrow or any(name in self.gone for name in ("window", "go", "help"))

    def build(self):
        self.parts, self.menu_buttons, self.gone = {}, {}, []
        p = self.shell.prefs
        areas = []
        for names in (p["bar_left"], p["bar_middle"], p["bar_right"]):
            box = row(spacing=2, valign=Gtk.Align.CENTER)
            for name in names:
                if self.narrow and name in ("window", "go", "help"):
                    continue
                widget = getattr(self, "make_" + name)()
                self.parts[name] = widget
                box.append(widget)
            areas.append(box)
        # Nothing is said about a service before it has answered for the first time.
        for name in ("network", "bluetooth"):
            if name in self.parts:
                self.parts[name].set_visible(False)
        if "sound" in self.parts:
            self.vol.set_visible(False)
        # The recording light has no place to choose: it must never be hidden.
        self.rec = self._status("record", "Recording the screen. Click to stop.", self.shell.stop_recording)
        self.rec.add_css_class("rec")
        self.rec.set_visible(False)
        areas[2].prepend(self.rec)
        self.root.set_start_widget(areas[0])
        self.root.set_center_widget(areas[1])
        self.root.set_end_widget(areas[2])
        for key, cb in self.subs:
            if key in self.shell.hub.state:
                cb(self.shell.hub.state[key])
        self._tick()
        self._fit()                      # at once: nothing jumps on a screen where all of it fits, and that is nearly every one

    def _button(self, child, name, callback, css=("bb",)):
        return self._with_hint(button(child, name, callback, css))

    def _with_hint(self, btn):
        """While a panel is open the hint stays away: it would lie on the panel's title."""
        def asked(b, *_):
            if self.shell.panel_open:
                b.stop_emission_by_name("query-tooltip")
            return False
        btn.connect("query-tooltip", asked)
        return btn

    def _status(self, symbol, name, callback, line=False):
        return self._button(icon(symbol, line=line), name, callback, ("bb", "k"))

    def _state(self, symbol, name, callback, line=False):
        """An icon that tells how something is, and moves when that changes."""
        return self._button(Symbol(self.shell, symbol, line=line), name, callback, ("bb", "k"))

    def _menu(self, key, child, name, css=("bb",)):
        """A menu title: click opens it; with one menu open, pointing at another switches."""
        btn = button(child, name, lambda: self.shell.menus.toggle_for(key, self), css, tip=False)
        hover = Gtk.EventControllerMotion()
        hover.connect("enter", lambda *_: self.shell.menus.hover(key, self))
        btn.add_controller(hover)
        self.menu_buttons[key] = btn
        return btn

    def make_menu(self):
        return self._menu("mochi", icon("hand", 21), "Mochi menu")

    def make_app(self):
        self.app_name = text("Mochi", ("app-name",), chars=26)
        return self._menu("app", self.app_name, "App menu")

    def make_window(self):
        return self._menu("window", "Window", "Window menu")

    def make_go(self):
        return self._menu("go", "Go", "Go menu")

    def make_help(self):
        return self._menu("help", "Help", "Help menu")

    def make_workspaces(self):
        style = self.shell.prefs["bar_workspaces"]
        self.ws_box = row(spacing=2 if style != "dots" else 0, css=("ws", style), valign=Gtk.Align.CENTER)
        wheel = Gtk.EventControllerScroll(flags=Gtk.EventControllerScrollFlags.VERTICAL
                                          | Gtk.EventControllerScrollFlags.DISCRETE)
        wheel.connect("scroll", self._ws_scroll)
        self.ws_box.add_controller(wheel)
        self.ws_shown = None
        return self.ws_box

    def make_search(self):
        return self._status("magnifying-glass", "Search (Super + Space)",
                            lambda: self.shell.launcher.toggle(self.monitor), line=True)

    def make_ai(self):
        return self._status("sparkle", "Mochi AI (Super + A)", lambda: self.shell.assistant.toggle(self.monitor))

    def make_network(self):
        return self._state("network-slash", "Network", lambda: self.shell.quick.open_page("wifi", self.monitor))

    def make_bluetooth(self):
        return self._state("bluetooth", "Bluetooth", lambda: self.shell.quick.open_page("bt", self.monitor), line=True)

    def make_sound(self):
        box = row(spacing=2)
        self.mic = self._status("microphone-slash", "Microphone",
                                lambda: self.shell.quick.open_page("sound-in", self.monitor))
        self.mic.set_visible(False)
        self.vol = self._state("speaker-none", "Sound", lambda: self.shell.quick.open_page("sound-out", self.monitor))
        box.append(self.mic)
        box.append(self.vol)
        return box

    def make_battery(self):
        self.bat_icon = Symbol(self.shell, "battery-full")
        self.bat_text = Gtk.Label()
        btn = self._button(row(self.bat_icon, self.bat_text, spacing=6), "Battery",
                           lambda: self.shell.quick.toggle(self.monitor))
        btn.set_visible(False)
        return btn

    def make_notifications(self):
        self.bell_icon = Symbol(self.shell, "bell")
        self.badge = Gtk.Label(visible=False, valign=Gtk.Align.CENTER)
        self.badge.add_css_class("badge")
        return self._button(row(self.bell_icon, self.badge, spacing=5), "Notifications (Super + N)",
                            lambda: self.shell.notes.toggle(self.monitor))

    def make_clock(self):
        self.clock_label = Gtk.Label()
        return self._button(self.clock_label, "Calendar", lambda: self.shell.calendar.toggle_at(self))

    def make_user(self):
        return self._menu("user", avatar(26, 15), "You and power", ("bb", "k"))

    def make_quick(self):
        return self._status("sliders-horizontal", "Quick Settings (Super + S)",
                            lambda: self.shell.quick.toggle(self.monitor))

    def make_monitor(self):
        self.use_label = Gtk.Label(label="CPU …")
        return self._button(self.use_label, "Task Manager",
                            lambda: self.shell.spawn(["mochi-taskmanager"]))

    def make_profile(self):
        btn = self._state("gauge", "Power mode", lambda: self.shell.quick.next_profile())
        btn.set_visible(False)
        return btn

    def make_weather(self):
        self.sky = icon("cloud-sun")
        self.degrees = Gtk.Label(label="…")
        return self._button(row(self.sky, self.degrees, spacing=6), "Weather", self.shell.open_weather)

    def make_layout(self):
        self.keymap = Gtk.Label(label="EN")
        return self._button(self.keymap, "Keyboard layout", self.shell.next_layout)

    # ---- where things are (for panels that open under a button)
    def spot(self, widget):
        """(left edge, right edge) of a bar item on this screen."""
        ok, box = widget.compute_bounds(self.win)
        if not ok:
            return 10, 10
        return box.get_x(), box.get_x() + box.get_width()

    def mark(self, key):
        """Highlight the title of the open menu (None: no menu)."""
        for name, btn in self.menu_buttons.items():
            (btn.add_css_class if name == key else btn.remove_css_class)("on")

    # ---- clock
    def _render_clock(self):
        if "clock" not in self.parts:
            return
        now = GLib.DateTime.new_now_local()
        when = self.clock.time(now)
        day = self.clock.date(now, self.shell.prefs["bar_date"])
        self.clock_label.set_label(f"{day} {when}" if day else when)
        label_for(self.parts["clock"], " ".join(now.format("%A %e %B %Y").split()) + ": calendar")

    def look_at_the_clock(self):
        """The PC has slept, and its timers with it."""
        self._tick()

    def _tick(self):
        if self.ticking:
            GLib.source_remove(self.ticking)
        self.ticking = 0
        if "clock" not in self.parts:
            return False
        self._render_clock()
        now = GLib.DateTime.new_now_local()
        wait = 1000 - now.get_microsecond() // 1000 if self.clock.seconds else (60 - now.get_second()) * 1000

        def fire():
            self.ticking = 0
            self._tick()
            return False
        self.ticking = GLib.timeout_add(max(wait, 50), fire)
        return False

    # ---- state from the hub
    def on_windows(self, st):
        win = st.get("active") if st.get("available") else None
        if "app" in self.parts:
            app = self.shell.app_for(win) if win else None
            words = (win["title"], win["class"]) if win and mochi_apps.asks(win["class"]) else (win["class"], win["title"]) if win else ()
            self.app_name.set_label(app["short"] if app else next(filter(None, words), "Mochi"))
        if "workspaces" in self.parts:
            self._workspaces(st)

    def _ids(self, st):
        """The workspaces this bar shows: 1 to 4 and up on one screen, each
        screen's own ones when there are several."""
        name = self.monitor.get_connector() or ""
        screens = st.get("monitors") or []
        mine = [w for w in st["workspaces"] if len(screens) < 2 or w["monitor"] == name]
        active = next((m["workspace"] for m in screens if m["name"] == name), st["active_ws"])
        if len(screens) < 2:
            top = max([4, active] + [w["id"] for w in mine])
            ids = range(1, min(top, 10) + 1)
        else:
            ids = sorted({w["id"] for w in mine} | {active})
        return list(ids), active, {w["id"]: w["windows"] for w in mine}

    def _workspaces(self, st):
        if not st.get("available"):
            clear(self.ws_box)
            self.ws_shown = None
            self.ws_box.set_visible(False)
            return
        self.ws_box.set_visible(True)
        ids, active, counts = self._ids(st)
        style, names = self.shell.prefs["bar_workspaces"], self.shell.prefs["workspace_names"]
        if ids != self.ws_shown:
            clear(self.ws_box)
            for wid in ids:
                over = Gtk.Overlay()
                if style != "dots":
                    label = names.get(str(wid), "") if style == "names" else ""
                    over.set_child(Gtk.Label(label=label or str(wid)))
                    dot = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.END)
                    dot.add_css_class("dot")
                    over.add_overlay(dot)
                btn = self._with_hint(Gtk.Button(child=over))
                btn.dot = dot if style != "dots" else None
                btn.connect("clicked", lambda _b, n=wid: self.shell.go_workspace(n))
                self.ws_box.append(btn)
            self.ws_shown = ids
        for wid, btn in zip(ids, children(self.ws_box)):
            on, count = wid == active, counts.get(wid, 0)
            (btn.add_css_class if on else btn.remove_css_class)("on")
            (btn.add_css_class if count else btn.remove_css_class)("has")
            if btn.dot is not None:
                btn.dot.set_opacity(1 if count and not on else 0)
            name = names.get(str(wid), "")
            label_for(btn, f"Workspace {wid}" + (f" ({name})" if name else "") + (", current" if on else "")
                      + f", {count} window{'s' if count != 1 else ''} (Super + {wid % 10})")

    def _ws_scroll(self, _c, _dx, dy):
        self.shell.window("step_workspace", 1 if dy > 0 else -1)
        return True

    def _show(self, btn, symbol, tip, problem=False, visible=True, busy=False):
        btn.set_visible(visible)
        btn.get_child().show(symbol, busy)
        label_for(btn, tip)
        (btn.add_css_class if problem else btn.remove_css_class)("problem")

    def on_net(self, st):
        if "network" in self.parts:
            net = network_icon(st)
            self._show(self.parts["network"], net.icon, net.tip, net.problem, busy=net.busy)

    def on_bt(self, st):
        btn = self.parts.get("bluetooth")
        if btn is None:
            return
        if not st.get("available"):
            # No adapter at all: nothing to show. An adapter without its service is a problem.
            self._show(btn, "bluetooth-slash", st.get("hint") or "Bluetooth", True, bool(st.get("kernel_adapters")))
            return
        if not st["adapters"]:
            btn.set_visible(False)
            return
        self._show(btn, bluetooth_icon(st), st["hint"], busy=bool(st.get("doing")))
        (btn.remove_css_class if st["adapters"][0]["powered"] else btn.add_css_class)("off")

    def on_sound(self, st):
        if "sound" not in self.parts:
            return
        if not st.get("available"):
            self._show(self.vol, "speaker-none", st.get("hint") or "Sound isn't available", True)
            self.mic.set_visible(False)
            return
        out = default_device(st["outputs"])
        tip = f"Sound: {out['label']}, {'muted' if out['muted'] else str(out['volume']) + '%'}" if out \
            else "No speakers or headphones found"
        self._show(self.vol, volume_icon(out), tip, out is None)
        mic = default_device([d for d in st["inputs"] if not d["virtual"]])
        # The microphone only shows when it is muted, so "off" is never a surprise.
        self.mic.set_visible(bool(mic and mic["muted"]))
        if mic and mic["muted"]:
            label_for(self.mic, f"Microphone muted: {mic['label']}")

    def on_power(self, st):
        b = st.get("battery") or {}
        if "battery" in self.parts:
            btn = self.parts["battery"]
            btn.set_visible(bool(b.get("present")))
            if b.get("present"):
                self.bat_icon.show(battery_icon(b))
                self.bat_text.set_label(f"{b['percent']}%")
                label_for(btn, "Battery: " + mochi_power.battery_text(b))
        if "profile" in self.parts:
            p = st.get("profiles") or {}
            names = dict(p.get("choices") or [])
            self._show(self.parts["profile"], profile_icon(p.get("active")),
                       f"Power mode: {names.get(p.get('active'), 'unknown')}. Click for the next one.",
                       visible=bool(names))

    def on_notes(self, st):
        if "notifications" not in self.parts:
            return
        self.bell_icon.show("bell-slash" if st.get("dnd") else "bell")
        unseen = [n for n in st.get("items", []) if n["id"] > self.shell.notes_seen_upto]
        newest = max([n["id"] for n in unseen if n["app"] not in self.shell.prefs["quiet_apps"]], default=0)
        if self.rung is not None and newest > self.rung and not st.get("dnd"):
            self.bell_icon.do("ring")
        self.rung = max(newest, self.rung or 0)
        self.badge.set_label(str(len(unseen)) if len(unseen) < 100 else "99+")
        self.badge.set_visible(bool(unseen))
        tip = "Notifications"
        if st.get("dnd"):
            tip += ": Do Not Disturb is on"
        elif unseen:
            tip += f": {len(unseen)} new"
        if not st.get("available", True):
            tip = "Notification service isn't running"
        label_for(self.parts["notifications"], tip + " (Super + N)")

    def on_usage(self, st):
        if "monitor" in self.parts and st:
            self.use_label.set_label(f"CPU {st['cpu']:.0f}%   RAM {st['ram']:.0f}%")

    def on_weather(self, st):
        if "weather" in self.parts and st:
            set_icon(self.sky, st.get("icon") or "cloud")
            self.degrees.set_label(st.get("temperature") or "…")
            label_for(self.parts["weather"], st.get("text") or "Weather")

    def on_keymap(self, st):
        if "layout" in self.parts:
            self.parts["layout"].set_visible(bool(st) and st.get("count", 0) > 1)
            if st:
                self.keymap.set_label(st["short"])
                label_for(self.parts["layout"], f"Keyboard: {st['name']}. Click for the next layout.")

    def on_recording(self, st):
        self.rec.set_visible(bool(st))

    def destroy(self):
        if self.ticking:
            GLib.source_remove(self.ticking)
            self.ticking = 0
        for key, cb in self.subs:
            self.shell.hub.off(key, cb)
            self.shell.hub.off(key, self.fit)
        self.fit.stop()
        self.win.destroy()
        forget(self)


def profile_icon(active):
    return {"power-saver": "leaf", "performance": "lightning"}.get(active, "gauge")
