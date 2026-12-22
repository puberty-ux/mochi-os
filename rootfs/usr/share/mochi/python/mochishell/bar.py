"""The top bar: menu + active app + workspaces | clock | status icons.

Every icon comes from a real service (see services.py). Icons that have no
hardware behind them (no battery, no Bluetooth adapter) are not shown, and
errors show as an icon with the reason in its tooltip.
"""

from gi.repository import Gio, GLib, Gtk

import mochi_hypr
import mochi_power

from .common import Edge, Layer, icon_button, label_for, layer_window

CLOCK_SCHEMA = "org.gnome.desktop.interface"


def wifi_icon(strength):
    if strength is None:
        return "network-wireless-signal-none-symbolic"
    for limit, name in ((80, "excellent"), (55, "good"), (30, "ok"), (5, "weak")):
        if strength >= limit:
            return f"network-wireless-signal-{name}-symbolic"
    return "network-wireless-signal-none-symbolic"


def network_icon(st):
    """(icon, text, problem) for the bar."""
    if not st or not st.get("available"):
        return "network-offline-symbolic", (st or {}).get("hint") or "Network service not running", True
    connected = [d for d in st["devices"] if d["connected"]]
    if connected:
        d = connected[0]
        if d["kind"] == "wifi":
            return wifi_icon(d["strength"]), st["hint"], False
        if d["kind"] == "mobile":
            return "network-cellular-connected-symbolic", st["hint"], False
        return "network-wired-symbolic", st["hint"], False
    wifi = [d for d in st["devices"] if d["kind"] == "wifi"]
    if wifi and not st["wifi_enabled"]:
        return "network-wireless-disabled-symbolic", st["hint"], False
    if wifi:
        return "network-wireless-offline-symbolic", st["hint"], False
    return "network-offline-symbolic", st["hint"], False


def volume_icon(dev):
    if dev is None:
        return "audio-volume-muted-symbolic"
    if dev["muted"] or dev["volume"] == 0:
        return "audio-volume-muted-symbolic"
    if dev["volume"] > 100:
        return "audio-volume-overamplified-symbolic"
    if dev["volume"] >= 66:
        return "audio-volume-high-symbolic"
    if dev["volume"] >= 33:
        return "audio-volume-medium-symbolic"
    return "audio-volume-low-symbolic"


def battery_icon(b):
    level = min(100, max(0, int(round(b["percent"] / 10.0)) * 10))
    name = f"battery-level-{level}"
    if b["state"] in ("charging", "full"):
        name += "-charging" if level < 100 else "-charged"
    return name + "-symbolic"


def default_device(devs):
    return next((d for d in devs if d["default"]), devs[0] if devs else None)


class Bar:
    def __init__(self, shell, monitor):
        self.shell = shell
        self.monitor = monitor
        self.win = layer_window(shell.app, "mochi-bar", Layer.TOP, [Edge.TOP, Edge.LEFT, Edge.RIGHT],
                                monitor=monitor, exclusive="auto")
        root = Gtk.CenterBox()
        root.add_css_class("bar")

        # ---- left: menu, active app, workspaces
        left = Gtk.Box(spacing=2)
        logo = Gtk.Button()
        logo.set_child(Gtk.Image.new_from_icon_name("org.mochi.Logo"))
        label_for(logo, "Apps (Super + Space)")
        logo.connect("clicked", lambda *_: shell.launcher.toggle(monitor))
        left.append(logo)
        self.app_name = Gtk.Label(label="Mochi", ellipsize=3, max_width_chars=28)
        self.app_name.add_css_class("app-name")
        left.append(self.app_name)
        self.ws_box = Gtk.Box(spacing=0, margin_start=6, valign=Gtk.Align.CENTER)
        left.append(self.ws_box)
        root.set_start_widget(left)

        # ---- centre: clock -> calendar and notifications
        self.clock = Gtk.Button()
        self.clock_label = Gtk.Label()
        self.clock_label.add_css_class("clock")
        self.clock.set_child(self.clock_label)
        self.clock.connect("clicked", lambda *_: shell.today.toggle(monitor))
        root.set_center_widget(self.clock)

        # ---- right: status icons
        right = Gtk.Box(spacing=0)
        self.mic = self._indicator(right, "microphone-disabled-symbolic", "Microphone",
                                   lambda: shell.quick.open_page("sound-in", monitor))
        self.net = self._indicator(right, "network-offline-symbolic", "Network",
                                   lambda: shell.quick.open_page("wifi", monitor))
        self.bt = self._indicator(right, "bluetooth-active-symbolic", "Bluetooth",
                                  lambda: shell.quick.open_page("bt", monitor))
        self.vol = self._indicator(right, "audio-volume-muted-symbolic", "Sound",
                                   lambda: shell.quick.open_page("sound-out", monitor))
        self.bat_button = Gtk.Button(visible=False)
        bat_box = Gtk.Box(spacing=3)
        self.bat_icon = Gtk.Image.new_from_icon_name("battery-missing-symbolic")
        self.bat_text = Gtk.Label()
        bat_box.append(self.bat_icon)
        bat_box.append(self.bat_text)
        self.bat_button.set_child(bat_box)
        self.bat_button.connect("clicked", lambda *_: shell.quick.toggle(monitor))
        right.append(self.bat_button)

        self.bell = Gtk.Button()
        bell_box = Gtk.Box(spacing=3)
        self.bell_icon = Gtk.Image.new_from_icon_name("preferences-system-notifications-symbolic")
        self.badge = Gtk.Label(visible=False, valign=Gtk.Align.CENTER)
        self.badge.add_css_class("badge")
        bell_box.append(self.bell_icon)
        bell_box.append(self.badge)
        self.bell.set_child(bell_box)
        label_for(self.bell, "Notifications (Super + N)")
        self.bell.connect("clicked", lambda *_: shell.today.toggle(monitor))
        right.append(self.bell)

        right.append(icon_button("emblem-system-symbolic", "Quick Settings (Super + S)",
                                 lambda: shell.quick.toggle(monitor)))
        right.append(icon_button("system-shutdown-symbolic", "Lock, log out, restart or shut down",
                                 lambda: shell.session.toggle(monitor)))
        root.set_end_widget(right)
        self.win.set_child(root)

        self.clock_settings = self._clock_settings()
        self._tick()
        self.subs = [("windows", self.on_windows), ("net", self.on_net), ("bt", self.on_bt),
                     ("sound", self.on_sound), ("power", self.on_power), ("notes", self.on_notes)]
        for key, cb in self.subs:
            shell.hub.on(key, cb)
        self.win.present()

    def _indicator(self, box, icon, text, callback):
        btn = icon_button(icon, text, callback)
        box.append(btn)
        return btn

    def _set(self, btn, icon, text, problem=False, visible=True):
        btn.set_visible(visible)
        btn.get_child().set_from_icon_name(icon)
        label_for(btn, text)
        if problem:
            btn.add_css_class("state-error")
        else:
            btn.remove_css_class("state-error")

    # ---- clock: follows GNOME's clock settings (12/24 h, weekday, date, seconds),
    # which the "Date & Time" page changes.
    def _clock_settings(self):
        source = Gio.SettingsSchemaSource.get_default()
        if source is None or source.lookup(CLOCK_SCHEMA, True) is None:
            return None
        s = Gio.Settings.new(CLOCK_SCHEMA)
        s.connect("changed", lambda *_: self._render_clock())
        return s

    def _clock_format(self):
        """(date format, time format, shows seconds) from the clock settings."""
        s = self.clock_settings
        twelve = s is not None and s.get_string("clock-format") == "12h"
        seconds = s is not None and s.get_boolean("clock-show-seconds")
        weekday = s is None or s.get_boolean("clock-show-weekday")
        date = s is None or s.get_boolean("clock-show-date")
        time_fmt = ("%l:%M" if twelve else "%H:%M") + (":%S" if seconds else "") + (" %p" if twelve else "")
        date_fmt = " ".join(p for p, on in (("%a", weekday), ("%e %b", date)) if on)
        return date_fmt, time_fmt, seconds

    def time_format(self):
        return self._clock_format()[1]

    def _render_clock(self):
        date_fmt, time_fmt, _ = self._clock_format()
        now = GLib.DateTime.new_now_local()
        when = " ".join(now.format(time_fmt).split())
        day = " ".join(now.format(date_fmt).split()) if date_fmt else ""
        self.clock_label.set_label(f"{day}   {when}" if day else when)
        label_for(self.clock, " ".join(now.format("%A %e %B %Y").split())
                  + " — calendar and notifications (Super + N)")

    def _tick(self):
        self._render_clock()
        _, _, seconds = self._clock_format()
        now = GLib.DateTime.new_now_local()
        wait = 1000 - now.get_microsecond() // 1000 if seconds else (60 - now.get_second()) * 1000
        GLib.timeout_add(max(wait, 50), self._tick)
        return False

    # ---- state from the hub
    def on_windows(self, st):
        win = st.get("active") if st.get("available") else None
        if win:
            app = self.shell.app_for_class(win["class"])
            self.app_name.set_label(app["name"] if app else (win["class"] or win["title"] or "Mochi"))
        else:
            self.app_name.set_label("Mochi")
        child = self.ws_box.get_first_child()
        while child:
            nxt = child.get_next_sibling()
            self.ws_box.remove(child)
            child = nxt
        if not st.get("available"):
            return
        ids = {w["id"]: w for w in st["workspaces"]}
        ids.setdefault(st["active_ws"], {"id": st["active_ws"], "windows": 0})
        for wid in sorted(ids):
            btn = Gtk.Button(valign=Gtk.Align.CENTER)
            btn.add_css_class("ws-button")
            dot = Gtk.Box()
            dot.add_css_class("ws-dot")
            if wid == st["active_ws"]:
                dot.add_css_class("active")
            if ids[wid].get("windows"):
                dot.add_css_class("has-windows")
            btn.set_child(dot)
            count = ids[wid].get("windows", 0)
            label_for(btn, f"Workspace {wid}" + (" (current)" if wid == st["active_ws"] else "")
                      + f", {count} window{'s' if count != 1 else ''} (Super + {wid % 10})")
            btn.connect("clicked", lambda _b, n=wid: self.shell.safely(mochi_hypr.focus_workspace, n))
            self.ws_box.append(btn)

    def on_net(self, st):
        icon, text, problem = network_icon(st)
        self._set(self.net, icon, text, problem)

    def on_bt(self, st):
        if not st.get("available") and not st.get("kernel_adapters"):
            self.bt.set_visible(False)  # no adapter at all: nothing to show
            return
        if not st.get("available"):
            self._set(self.bt, "bluetooth-disabled-symbolic", st.get("hint", "Bluetooth"), True)
            return
        if not st["adapters"]:
            self.bt.set_visible(False)
            return
        a = st["adapters"][0]
        connected = [d for d in st["devices"] if d["connected"]]
        icon = ("bluetooth-active-symbolic" if connected else "bluetooth-symbolic") if a["powered"] \
            else "bluetooth-disabled-symbolic"
        self._set(self.bt, icon, st["hint"])
        if a["powered"]:
            self.bt.remove_css_class("state-off")
        else:
            self.bt.add_css_class("state-off")

    def on_sound(self, st):
        if not st.get("available"):
            self._set(self.vol, "audio-volume-muted-symbolic", st.get("hint") or "Sound isn't available", True)
            self.mic.set_visible(False)
            return
        out = default_device(st["outputs"])
        text = f"Sound: {out['label']}, {'muted' if out['muted'] else str(out['volume']) + '%'}" if out \
            else "No speakers or headphones found"
        self._set(self.vol, volume_icon(out), text, out is None)
        mic = default_device([d for d in st["inputs"] if not d["virtual"]])
        # The microphone only shows when it is muted, so "off" is never a surprise.
        if mic and mic["muted"]:
            self._set(self.mic, "microphone-disabled-symbolic", f"Microphone muted: {mic['label']}")
        else:
            self.mic.set_visible(False)

    def on_power(self, st):
        b = st.get("battery") or {}
        if not b.get("present"):
            self.bat_button.set_visible(False)
            return
        self.bat_button.set_visible(True)
        self.bat_icon.set_from_icon_name(battery_icon(b))
        self.bat_text.set_label(f"{b['percent']}%")
        label_for(self.bat_button, "Battery: " + mochi_power.battery_text(b))

    def on_notes(self, st):
        items = st.get("items", [])
        if st.get("dnd"):
            self.bell_icon.set_from_icon_name("notifications-disabled-symbolic")
        else:
            self.bell_icon.set_from_icon_name("preferences-system-notifications-symbolic")
        unseen = [n for n in items if n["id"] > self.shell.notes_seen_upto]
        self.badge.set_label(str(len(unseen)) if len(unseen) < 100 else "99+")
        self.badge.set_visible(bool(unseen))
        text = "Notifications"
        if st.get("dnd"):
            text += ": Do Not Disturb is on"
        elif unseen:
            text += f": {len(unseen)} new"
        if not st.get("available", True):
            text = "Notification service isn't running"
        label_for(self.bell, text + " (Super + N)")

    def destroy(self):
        for key, cb in self.subs:
            self.shell.hub.off(key, cb)
        self.win.destroy()
