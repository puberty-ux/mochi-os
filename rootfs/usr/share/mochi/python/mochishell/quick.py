"""Quick Settings (Super + S): tiles, sliders and short device lists.

A tile is only "on" when the service says so: clicking asks the service,
shows "Working…", and the tile changes when the new state is read back.
Controls with nothing behind them (no Wi-Fi adapter, no battery, no
backlight) are shown disabled with the reason, or left out.
"""

import json
import subprocess

from gi.repository import GLib, Gtk, Pango

import mochi_bt
import mochi_net
import mochi_notify
import mochi_power
import mochi_prefs
import mochi_sound

from . import services
from .bar import default_device, network_icon, volume_icon, wifi_icon
from .common import Popup, clear, icon_button, label_for


def lowram_state():
    out = subprocess.run(["mochi-lowram", "status", "--json"], capture_output=True, text=True,
                         timeout=10, check=True).stdout
    return json.loads(out)["lowram_mode"] == "on"


def set_lowram(on):
    res = subprocess.run(["mochi-lowram", "on" if on else "off"], capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout).strip().splitlines()[-1] if (res.stderr or res.stdout)
                           else "AI Boost couldn't change.")
    return on


class Tile:
    def __init__(self, title, icon, on_click, more=None, more_text=None):
        self.box = Gtk.Box(spacing=4, hexpand=True)
        self.button = Gtk.Button(hexpand=True)
        self.button.add_css_class("tile")
        inner = Gtk.Box(spacing=8)
        self.icon = Gtk.Image.new_from_icon_name(icon)
        inner.append(self.icon)
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.title = Gtk.Label(label=title, xalign=0, ellipsize=Pango.EllipsizeMode.END)
        self.title.add_css_class("tile-title")
        self.sub = Gtk.Label(label="…", xalign=0, ellipsize=Pango.EllipsizeMode.END, max_width_chars=16)
        self.sub.add_css_class("dim")
        self.sub.add_css_class("caption")
        texts.append(self.title)
        texts.append(self.sub)
        inner.append(texts)
        self.button.set_child(inner)
        self.button.connect("clicked", lambda *_: on_click())
        self.box.append(self.button)
        self.name = title
        if more:
            btn = icon_button("go-next-symbolic", more_text or f"{title}: more", more, ["tile-more"])
            self.box.append(btn)

    def show(self, on, subtitle, available=True, reason=None, icon=None):
        self.button.remove_css_class("on")
        self.button.remove_css_class("unavailable")
        if on and available:
            self.button.add_css_class("on")
        if not available:
            self.button.add_css_class("unavailable")
        self.button.set_sensitive(available)
        self.sub.set_label(subtitle)
        if icon:
            self.icon.set_from_icon_name(icon)
        state = "on" if on else "off"
        text = f"{self.name}: {subtitle}" if not available else f"{self.name} is {state}. {subtitle}"
        label_for(self.button, reason or text)

    def working(self):
        self.sub.set_label("Working…")
        self.button.set_sensitive(False)


class QuickSettings(Popup):
    namespace = "mochi-quick"

    def build(self):
        self.pending = set()
        self.error = None
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        outer.add_css_class("panel")
        outer.set_size_request(380, -1)
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT, vhomogeneous=False,
                               interpolate_size=True)
        self.stack.add_named(self._main_page(), "main")
        self.wifi_list = self._list_page("wifi", "Wi-Fi", "Mochi Connections",
                                         lambda: self.shell.spawn(["mochi-connections"]))
        self.bt_list = self._list_page("bt", "Bluetooth", "Pair a new device…",
                                       lambda: self.shell.spawn(["mochi-connections"]))
        self.out_list = self._list_page("sound-out", "Sound output", None, None)
        self.in_list = self._list_page("sound-in", "Microphone", None, None)
        outer.append(self.stack)
        self.subs = [("net", self.on_net), ("bt", self.on_bt), ("sound", self.on_sound),
                     ("power", self.on_power), ("notes", self.on_notes)]
        for key, cb in self.subs:
            self.shell.hub.on(key, cb)
        return outer

    # ---- layout
    def _main_page(self):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        head = Gtk.Box(spacing=6)
        self.battery_label = Gtk.Label(xalign=0, hexpand=True)
        self.battery_label.add_css_class("heading")
        head.append(self.battery_label)
        head.append(icon_button("preferences-system-symbolic", "Mochi Settings",
                                lambda: (self.close(), self.shell.spawn(["mochi-settings"])), ["flat"]))
        head.append(icon_button("system-lock-screen-symbolic", "Lock the screen (Super + L)",
                                lambda: (self.close(), self.shell.spawn(["mochi-lock"])), ["flat"]))
        head.append(icon_button("system-shutdown-symbolic", "Log out, restart or shut down",
                                lambda: self.shell.session.open(), ["flat"]))
        page.append(head)

        grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        self.t_wifi = Tile("Wi-Fi", "network-wireless-signal-good-symbolic", self.toggle_wifi,
                           lambda: self.open_page("wifi"), "Wi-Fi networks")
        self.t_bt = Tile("Bluetooth", "bluetooth-active-symbolic", self.toggle_bt,
                         lambda: self.open_page("bt"), "Bluetooth devices")
        self.t_dnd = Tile("Do Not Disturb", "notifications-disabled-symbolic", self.toggle_dnd)
        self.t_night = Tile("Night Light", "night-light-symbolic", self.toggle_night)
        self.t_dark = Tile("Dark style", "weather-clear-night-symbolic", self.toggle_dark)
        self.t_air = Tile("Airplane mode", "airplane-mode-symbolic", self.toggle_airplane)
        self.t_profile = Tile("Power mode", "power-profile-balanced-symbolic", self.next_profile)
        self.t_boost = Tile("AI Boost", "org.mochi.AI", self.toggle_boost)
        tiles = [self.t_wifi, self.t_bt, self.t_dnd, self.t_night, self.t_dark, self.t_air,
                 self.t_profile, self.t_boost]
        for i, t in enumerate(tiles):
            grid.attach(t.box, i % 2, i // 2, 1, 1)
        page.append(grid)

        self.vol_row = self._slider_row("audio-volume-high-symbolic", "Volume", self.set_volume,
                                        self.toggle_mute_out, lambda: self.open_page("sound-out"))
        page.append(self.vol_row["box"])
        self.mic_row = self._slider_row("audio-input-microphone-symbolic", "Microphone", self.set_mic,
                                        self.toggle_mute_in, lambda: self.open_page("sound-in"))
        page.append(self.mic_row["box"])
        self.bright_row = self._slider_row("display-brightness-symbolic", "Brightness", self.set_brightness,
                                           None, None)
        page.append(self.bright_row["box"])

        self.error_label = Gtk.Label(wrap=True, xalign=0, visible=False)
        self.error_label.add_css_class("error")
        page.append(self.error_label)
        self.night_ok = services.night_light_available()
        self.night_on = False
        self.boost_on = None
        return page

    def _slider_row(self, icon, name, on_change, on_mute, on_more):
        box = Gtk.Box(spacing=6)
        mute = icon_button(icon, f"{name}: mute or unmute", on_mute, ["flat"]) if on_mute else \
            Gtk.Image.new_from_icon_name(icon)
        box.append(mute)
        scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1)
        scale.set_hexpand(True)
        scale.set_draw_value(False)
        scale.update_property([Gtk.AccessibleProperty.LABEL], [name])
        row = {"box": box, "scale": scale, "mute": mute, "updating": False, "source": 0}

        def changed(s):
            if row["updating"]:
                return
            if row["source"]:
                GLib.source_remove(row["source"])
            row["source"] = GLib.timeout_add(120, lambda: self._slider_send(row, on_change))
        scale.connect("value-changed", changed)
        box.append(scale)
        row["value"] = Gtk.Label(width_chars=4, xalign=1)
        row["value"].add_css_class("caption")
        box.append(row["value"])
        if on_more:
            box.append(icon_button("go-next-symbolic", f"Choose the {name.lower()} device", on_more, ["flat"]))
        return row

    def _slider_send(self, row, on_change):
        row["source"] = 0
        on_change(int(row["scale"].get_value()))
        return False

    def _slider_show(self, row, value, label, sensitive=True, visible=True):
        row["box"].set_visible(visible)
        row["updating"] = True
        if value is not None and not row["source"]:
            row["scale"].set_value(value)
        row["updating"] = False
        row["scale"].set_sensitive(sensitive)
        row["value"].set_label(label)

    def _list_page(self, name, title, extra_label, extra_cb):
        page = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        head = Gtk.Box(spacing=6)
        head.append(icon_button("go-previous-symbolic", "Back", lambda: self.stack.set_visible_child_name("main"),
                                ["flat"]))
        t = Gtk.Label(label=title, xalign=0, hexpand=True)
        t.add_css_class("title")
        head.append(t)
        page.append(head)
        status = Gtk.Label(wrap=True, xalign=0)
        status.add_css_class("dim")
        page.append(status)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True)
        scroller.set_max_content_height(360)
        lst = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        scroller.set_child(lst)
        page.append(scroller)
        if extra_label:
            btn = Gtk.Button(label=extra_label)
            btn.connect("clicked", lambda *_: (self.close(), extra_cb()))
            page.append(btn)
        self.stack.add_named(page, name)
        return {"list": lst, "status": status}

    # ---- open / pages
    def before_open(self):
        self.stack.set_visible_child_name("main")
        self.error_label.set_visible(False)
        self.refresh_extra()
        self.shell.sources.power()

    def open_page(self, name, monitor=None):
        if not self.visible:
            self.open(monitor)
        self.stack.set_visible_child_name(name)
        if name == "wifi":
            services.run_bg(mochi_net.scan, done=lambda *_: None)
            self.render_wifi()
        elif name == "bt":
            self.render_bt()
        else:
            self.render_sound_lists()

    def on_escape(self):
        if self.stack.get_visible_child_name() != "main":
            self.stack.set_visible_child_name("main")
            return True
        return False

    def refresh_extra(self):
        """States no signal announces (AI Boost, Night Light): read on open."""
        def read():
            try:
                boost = lowram_state()
            except Exception:  # noqa: BLE001 - shown as "unknown"
                boost = None
            return boost, services.night_light_on() if self.night_ok else False

        def done(result, _error):
            self.boost_on, self.night_on = result or (None, False)
            self.render_tiles()
        services.run_bg(read, done=done)

    # ---- actions (each one: ask the service, then re-read)
    def act(self, key, tile, fn, *args, then=None):
        if tile:
            tile.working()

        def done(_result, error):
            if error:
                self.show_error(str(error))
            for refresh in (then or []):
                refresh()
            self.render_tiles()
        services.run_bg(fn, *args, done=done)

    def show_error(self, text):
        self.error_label.set_label(text)
        self.error_label.set_visible(True)

    def toggle_wifi(self):
        st = self.shell.hub.get("net") or {}
        self.act("wifi", self.t_wifi, mochi_net.set_wifi, not st.get("wifi_enabled"), then=[self.shell.sources.net])

    def toggle_bt(self):
        st = self.shell.hub.get("bt") or {}
        on = bool(st.get("adapters") and st["adapters"][0]["powered"])
        self.act("bt", self.t_bt, mochi_bt.set_powered, not on, then=[self.shell.sources.bt])

    def toggle_dnd(self):
        st = self.shell.hub.get("notes") or {}
        self.act("dnd", self.t_dnd, mochi_notify.set_dnd, not st.get("dnd"), then=[self.shell.sources.notes])

    def toggle_night(self):
        def flip():
            on = not services.night_light_on()
            services.set_night_light(on)
            return on

        def done(result, error):
            if error:
                self.show_error(str(error))
            else:
                self.shell.set_prefs(night_light=result)
            self.refresh_extra()
        self.t_night.working()
        services.run_bg(flip, done=done)

    def toggle_dark(self):
        dark = mochi_prefs.dark_now(self.shell.prefs["theme"])
        self.shell.set_prefs(theme="light" if dark else "dark")
        self.render_tiles()

    def toggle_airplane(self):
        net = self.shell.hub.get("net") or {}
        bt = self.shell.hub.get("bt") or {}
        radios_on = bool(net.get("wifi_enabled")) or bool(bt.get("adapters") and bt["adapters"][0]["powered"])

        def apply(turn_off):
            errors = []
            if net.get("available"):
                try:
                    mochi_net.set_wifi(not turn_off)
                    mochi_net.set_wwan(not turn_off)
                except mochi_net.NetError as err:
                    errors.append(str(err))
            if bt.get("available") and bt.get("adapters"):
                try:
                    mochi_bt.set_powered(not turn_off)
                except mochi_bt.BtError as err:
                    errors.append(str(err))
            if errors:
                raise RuntimeError(" ".join(errors))
        self.act("air", self.t_air, apply, radios_on, then=[self.shell.sources.net, self.shell.sources.bt])

    def next_profile(self):
        p = (self.shell.hub.get("power") or {}).get("profiles") or {}
        choices = [c for c, _ in p.get("choices", [])]
        if not choices:
            return
        nxt = choices[(choices.index(p["active"]) + 1) % len(choices)] if p.get("active") in choices else choices[0]
        self.act("profile", self.t_profile, mochi_power.set_profile, nxt, then=[self.shell.sources.power])

    def toggle_boost(self):
        def flip():
            return set_lowram(not lowram_state())

        def done(result, error):
            if error:
                self.show_error(str(error))
            self.refresh_extra()
        self.t_boost.working()
        services.run_bg(flip, done=done)

    def set_volume(self, value):
        dev = default_device((self.shell.hub.get("sound") or {}).get("outputs", []))
        if dev:
            services.run_bg(mochi_sound.set_volume, dev["id"], value, done=self._sound_done)

    def set_mic(self, value):
        dev = default_device((self.shell.hub.get("sound") or {}).get("inputs", []))
        if dev:
            services.run_bg(mochi_sound.set_volume, dev["id"], value, done=self._sound_done)

    def toggle_mute_out(self):
        dev = default_device((self.shell.hub.get("sound") or {}).get("outputs", []))
        if dev:
            services.run_bg(mochi_sound.set_mute, dev["id"], "toggle", done=self._sound_done)

    def toggle_mute_in(self):
        dev = default_device((self.shell.hub.get("sound") or {}).get("inputs", []))
        if dev:
            services.run_bg(mochi_sound.set_mute, dev["id"], "toggle", done=self._sound_done)

    def _sound_done(self, _result, error):
        if error:
            self.show_error(str(error))
        self.shell.sources.sound()

    def set_brightness(self, value):
        def done(_r, error):
            if error:
                self.show_error(str(error))
            self.shell.sources.power()
        services.run_bg(mochi_power.set_brightness, value, done=done)

    # ---- rendering from the hub
    def on_net(self, _st):
        self.render_tiles()
        if self.visible and self.stack.get_visible_child_name() == "wifi":
            self.render_wifi()

    def on_bt(self, _st):
        self.render_tiles()
        if self.visible and self.stack.get_visible_child_name() == "bt":
            self.render_bt()

    def on_notes(self, _st):
        self.render_tiles()

    def on_power(self, st):
        b = st.get("battery") or {}
        self.battery_label.set_label(mochi_power.battery_text(b) if b.get("present") else "Quick Settings")
        br = st.get("brightness") or {}
        self._slider_show(self.bright_row, br.get("percent"), f"{br['percent']}%" if br.get("available") else "",
                          visible=bool(br.get("available")))
        self.render_tiles()

    def on_sound(self, st):
        if not st.get("available"):
            self._slider_show(self.vol_row, None, "—", sensitive=False)
            label_for(self.vol_row["scale"], st.get("hint") or "Sound isn't available")
            self.mic_row["box"].set_visible(False)
        else:
            out = default_device(st["outputs"])
            if out:
                self._slider_show(self.vol_row, min(out["volume"], 100),
                                  "muted" if out["muted"] else f"{out['volume']}%")
                self.vol_row["mute"].get_child().set_from_icon_name(volume_icon(out))
                label_for(self.vol_row["mute"], f"{out['label']}: {'unmute' if out['muted'] else 'mute'}")
            else:
                self._slider_show(self.vol_row, None, "none", sensitive=False)
            mic = default_device(st["inputs"])
            if mic:
                self._slider_show(self.mic_row, min(mic["volume"], 100),
                                  "muted" if mic["muted"] else f"{mic['volume']}%")
                self.mic_row["mute"].get_child().set_from_icon_name(
                    "microphone-disabled-symbolic" if mic["muted"] else "audio-input-microphone-symbolic")
                label_for(self.mic_row["mute"], f"{mic['label']}: {'unmute' if mic['muted'] else 'mute'}")
            else:
                self.mic_row["box"].set_visible(False)
        if self.visible and self.stack.get_visible_child_name().startswith("sound"):
            self.render_sound_lists()

    def render_tiles(self):
        if not hasattr(self, "t_wifi"):
            return
        net = self.shell.hub.get("net") or {}
        wifi_devs = [d for d in net.get("devices", []) if d["kind"] == "wifi"]
        if not net.get("available"):
            self.t_wifi.show(False, "Not available", False, net.get("hint") or net.get("error"))
        elif not wifi_devs:
            self.t_wifi.show(False, "No adapter", False, "No Wi-Fi adapter found")
        elif not net.get("wifi_hardware", True):
            self.t_wifi.show(False, "Hardware switch off", False, net["hint"])
        else:
            on_dev = next((d for d in wifi_devs if d["connected"]), None)
            sub = on_dev["ssid"] if on_dev else ("Not connected" if net["wifi_enabled"] else "Off")
            self.t_wifi.show(net["wifi_enabled"], sub or "Connected",
                             icon=wifi_icon(on_dev["strength"]) if on_dev else network_icon(net)[0])

        bt = self.shell.hub.get("bt") or {}
        if not bt.get("available") or not bt.get("adapters"):
            self.t_bt.show(False, "No adapter" if not bt.get("kernel_adapters") else "Service stopped",
                           False, bt.get("hint"))
        else:
            a = bt["adapters"][0]
            connected = [d["name"] for d in bt["devices"] if d["connected"]]
            self.t_bt.show(a["powered"], (connected[0] if connected else "On") if a["powered"] else "Off")

        notes = self.shell.hub.get("notes") or {}
        if notes.get("available"):
            self.t_dnd.show(notes["dnd"], "Hidden" if notes["dnd"] else "Off")
        else:
            self.t_dnd.show(False, "Not available", False, "The notification service isn't running")

        if self.night_ok:
            self.t_night.show(self.night_on, "Warm colours" if self.night_on else "Off")
        else:
            self.t_night.show(False, "Not available", False,
                              "Night Light needs Hyprland and hyprsunset (not in safe graphics)")

        dark = mochi_prefs.dark_now(self.shell.prefs["theme"])
        sub = {"light": "Light", "dark": "Dark", "auto": "Automatic"}[self.shell.prefs["theme"]]
        self.t_dark.show(dark, sub)

        radios = bool(wifi_devs) or bool(bt.get("adapters"))
        if not radios:
            self.t_air.show(False, "No radios", False, "No Wi-Fi or Bluetooth adapter to switch off")
        else:
            any_on = bool(net.get("wifi_enabled") and wifi_devs) or bool(
                bt.get("adapters") and bt["adapters"][0]["powered"])
            self.t_air.show(not any_on, "Radios off" if not any_on else "Off")

        p = (self.shell.hub.get("power") or {}).get("profiles") or {}
        if p.get("available") and p.get("choices"):
            labels = dict(p["choices"])
            self.t_profile.show(p["active"] != "balanced", labels.get(p["active"], p["active"]),
                                icon=f"power-profile-{p['active']}-symbolic")
        else:
            self.t_profile.show(False, "Not available", False, "No power-profile service")

        if self.boost_on is None:
            self.t_boost.show(False, "Unknown", False, "AI Boost status couldn't be read")
        else:
            self.t_boost.show(self.boost_on, "Memory freed" if self.boost_on else "Off")

    def render_wifi(self):
        st = self.shell.hub.get("net") or {}
        page = self.wifi_list
        page["status"].set_label(st.get("hint") or "")
        clear(page["list"])
        if not st.get("available") or not st.get("wifi_enabled"):
            return

        def done(nets, error):
            clear(page["list"])
            if error:
                page["status"].set_label(str(error))
                return
            if not nets:
                page["list"].append(Gtk.Label(label="No networks found yet. Searching…", margin_top=8))
            for n in nets[:20]:
                page["list"].append(self._wifi_row(n))
        services.run_bg(mochi_net.networks, done=done)

    def _wifi_row(self, n):
        row = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin_top=4, margin_bottom=4)
        top = Gtk.Box(spacing=8)
        top.append(Gtk.Image.new_from_icon_name(wifi_icon(n["strength"])))
        name = Gtk.Label(label=n["ssid"], xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        top.append(name)
        detail = ("Connected" if n["active"] else ("Saved" if n["known"] else n["security_text"]))
        d = Gtk.Label(label=detail)
        d.add_css_class("caption")
        top.append(d)
        row.append(top)
        btn = Gtk.Button()
        btn.add_css_class("flat")
        btn.set_child(row)
        label_for(btn, f"{n['ssid']}, signal {n['strength']}%, {detail}")
        pw = Gtk.PasswordEntry(show_peek_icon=True, visible=False, placeholder_text="Password")
        status = Gtk.Label(visible=False, wrap=True, xalign=0)
        status.add_css_class("caption")
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        outer.append(btn)
        outer.append(pw)
        outer.append(status)

        def connect(password=None):
            if password is not None and not mochi_net.valid_password(n["security"], password):
                status.set_label("That password is too short for this network.")
                status.set_visible(True)
                return
            status.set_label(f"Connecting to {n['ssid']}…")
            status.set_visible(True)

            def work():
                mochi_net.connect(n["ssid"], password)
                return mochi_net.wait_connected(n["iface"])

            def done(ok, error):
                if error:
                    status.set_label(str(error))
                    if n["secure"]:
                        pw.set_visible(True)
                else:
                    status.set_label("Connected." if ok else "Couldn't connect. Check the password and try again.")
                self.shell.sources.net()
            services.run_bg(work, done=done)

        def clicked(*_):
            if n["active"]:
                return
            if n["secure"] and not n["known"]:
                pw.set_visible(True)
                pw.grab_focus()
            else:
                connect()
        btn.connect("clicked", clicked)
        pw.connect("activate", lambda e: connect(e.get_text()))
        return outer

    def render_bt(self):
        st = self.shell.hub.get("bt") or {}
        page = self.bt_list
        page["status"].set_label(st.get("hint") or "")
        clear(page["list"])
        for d in [d for d in st.get("devices", []) if d["paired"]]:
            row = Gtk.Box(spacing=8, margin_top=4, margin_bottom=4)
            row.append(Gtk.Image.new_from_icon_name((d["icon"] or "bluetooth") + "-symbolic"))
            name = Gtk.Label(label=d["name"], xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
            row.append(name)
            if d["battery"] is not None:
                b = Gtk.Label(label=f"{d['battery']}%")
                b.add_css_class("caption")
                row.append(b)
            btn = Gtk.Button(label="Disconnect" if d["connected"] else "Connect")
            fn = mochi_bt.disconnect if d["connected"] else mochi_bt.connect

            def go(_b, f=fn, addr=d["address"], button=btn):
                button.set_label("Working…")
                button.set_sensitive(False)

                def done(_r, error):
                    if error:
                        page["status"].set_label(str(error))
                    self.shell.sources.bt()
                services.run_bg(f, addr, done=done)
            btn.connect("clicked", go)
            label_for(btn, f"{'Disconnect' if d['connected'] else 'Connect'} {d['name']}")
            row.append(btn)
            page["list"].append(row)
        if st.get("available") and st.get("adapters") and not [d for d in st["devices"] if d["paired"]]:
            page["list"].append(Gtk.Label(label="No paired devices yet.", margin_top=8))

    def render_sound_lists(self):
        st = self.shell.hub.get("sound") or {}
        for page, key in ((self.out_list, "outputs"), (self.in_list, "inputs")):
            page["status"].set_label((st.get("hint") or "") if key == "outputs" else "")
            clear(page["list"])
            for d in st.get(key, []):
                btn = Gtk.CheckButton(label=d["label"] + (" (virtual)" if d["virtual"] else ""), active=d["default"])
                btn.connect("toggled", lambda b, i=d["id"]: b.get_active() and services.run_bg(
                    mochi_sound.set_default, i, done=self._sound_done))
                page["list"].append(btn)
            first = page["list"].get_first_child()
            group = None
            while first is not None:
                check = first.get_child()
                if group is None:
                    group = check
                else:
                    check.set_group(group)
                first = first.get_next_sibling()
            if not st.get(key):
                page["list"].append(Gtk.Label(label="No devices found.", margin_top=8))
