"""Quick Settings (Super + S): tiles, sliders and short device lists, with the
newest notifications underneath.

A tile is only "on" when the service says so: clicking asks the service, and
the tile changes when the new state is read back ("Working…" if that takes long).
Controls with nothing behind them (no Wi-Fi adapter, no battery, no
backlight, no VPN set up) are shown greyed with the reason, or left out.
"""

import time

from gi.repository import GLib, Gtk, Pango

import mochi_apps
import mochi_bt
import mochi_hover
import mochi_net
import mochi_notify
import mochi_power
import mochi_prefs
import mochi_radio
import mochi_sound
from mochi_tiles import tile

from . import services
from .bar import bluetooth_icon, default_device, profile_icon, volume_icon, wifi_icon, wifi_state
from .common import SHADOW, Popup, button, children, clear, column, icon, icon_button, is_inside, label_for, row, text
from .notes import NotesPanel
from .services import lowram_state, set_lowram
from .symbol import Symbol

WIDE = 336
LIST = 340                     # px: a longer list scrolls
PAGE = LIST + 160              # a page with such a list: its title, two lines of text and the button under it
SEARCH = 30                    # seconds that new Bluetooth devices are looked for
FEW = 10                       # characters: all the width that a text of changing length asks for; it gets the room there is.
                               # (Else a battery's words or an error decided how wide the whole panel is.)


def device_icon(kind):
    """The picture of a Bluetooth device, by what BlueZ calls it."""
    return next((symbol for word, symbol in (("audio", "headphones"), ("keyboard", "keyboard"), ("mouse", "mouse"), ("phone", "device-mobile")) if word in (kind or "")),
                "bluetooth")


class Tile:
    """A switch: its icon, its name and how things are."""

    def __init__(self, shell, title, symbol, on_click, more=None, more_text=None, line=False):
        self.name = title
        self.on = None                       # what it showed last (None: nothing, or it can't be switched)
        self.waits = False                   # for the service: until then nothing is said, and clicks don't count
        self.slow = 0                        # the clock that says "Working…"
        self.icon = Symbol(shell, symbol, 20, line)
        self.icon.set_halign(Gtk.Align.START)
        self.title = text(title, ("name",))
        self.sub = text("…", ("sub",), chars=16)
        self.button = Gtk.Button(hexpand=True, child=column(
            self.icon, column(self.title, self.sub, valign=Gtk.Align.END, vexpand=True)))
        self.button.add_css_class("qs-tile")
        self.button.connect("clicked", lambda *_: self.waits or on_click())
        self.box = Gtk.Overlay(child=self.button, hexpand=True)
        self.more = None
        if more:
            self.more = icon_button("caret-right", more_text or f"{title}: more", more, ("qs-more",), line=True)
            self.more.set_halign(Gtk.Align.END)
            self.more.set_valign(Gtk.Align.START)
            self.more.set_margin_top(9)
            self.more.set_margin_end(9)
            self.box.add_overlay(self.more)

    def show(self, on, subtitle, available=True, reason=None, symbol=None, busy=False):
        if self.waits:
            return
        on = bool(on and available)
        (self.button.add_css_class if on else self.button.remove_css_class)("on")
        if self.more:
            (self.more.add_css_class if on else self.more.remove_css_class)("on-tile")
        self.button.set_sensitive(available)
        self.sub.set_label(subtitle)
        self.icon.show(symbol or self.icon.name, busy)
        if available and self.on is not None and on != self.on:
            self.icon.switched(on)
        self.on = on if available else None
        state = "on" if on else "off"
        said = f"{self.name}: {subtitle}" if not available else f"{self.name} is {state}"
        if available and subtitle.casefold() != state:
            said += f". {subtitle}"
        label_for(self.button, reason or said, tip=False)
        self.button.set_tooltip_text(reason)       # only when it says more than the tile does

    def working(self, on=True):
        """Most services answer in the blink of an eye. Only when one takes longer the switch says so: words that are there
        and gone again look like a flicker."""
        self.waits = on
        if self.slow:
            GLib.source_remove(self.slow)
            self.slow = 0
        if on:
            self.slow = GLib.timeout_add(250, self._still_working)

    def _still_working(self):
        self.slow = 0
        self.sub.set_label("Working…")
        return False


class Line(Gtk.Button):
    """One line of a list: a picture, a name, and how it is. When that changes, the line changes where it stands. It isn't replaced:
    else a press on it could be lost, and the keyboard would be on another line all of a sudden."""

    __gtype_name__ = "MochiLine"

    def __init__(self):
        super().__init__()
        self.act = self.face = None          # what a click does; what it shows
        self.add_css_class("result")
        self.connect("clicked", lambda b: b.act and b.act())

    def put(self, symbol, title, detail, active=False, line=False, called=None):
        face = (symbol, title, detail, bool(active), line, called)
        if face == self.face:
            return
        self.face = face
        names = column(text(title, ("strong",)), text(detail, ("small", "dim")) if detail else None, hexpand=True, valign=Gtk.Align.CENTER)
        self.set_child(row(icon(symbol, 18, line), names, icon("check", 14, True) if active else None, spacing=12))
        label_for(self, called or f"{title}{', ' + detail if detail else ''}", tip=False)


def renew(box, keys, make):
    """The lines with these keys, in this order. Those that are there already stay the same widgets."""
    there, before = {}, None
    for w in children(box):
        if hasattr(w, "key") and w.key not in there:
            there[w.key] = w
        else:
            box.remove(w)                    # words in place of a list
    for key in keys:
        w = there.pop(key, None)
        if w is None:
            w = make(key)
            w.key = key
            box.insert_child_after(w, before)
        elif w.get_prev_sibling() is not before:
            box.reorder_child_after(w, before)
        before = w
    for w in there.values():
        box.remove(w)
    return list(children(box))


class WifiRow(Gtk.Box):
    """One network in the list: its line, and under it the password field and what is happening.
    Its handlers ask for the row instead of holding it: a widget that holds itself never goes away."""

    __gtype_name__ = "MochiWifiRow"

    def __init__(self, quick):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.quick, self.n = quick, {}
        self.stays = False                   # somebody types a password here, or wants to know how it ends: nothing changes here meanwhile
        self.waits = False                   # for that answer
        self.line = Line()
        self.line.connect("clicked", lambda b: b.get_parent().clicked())
        self.password = Gtk.PasswordEntry(show_peek_icon=True, visible=False, placeholder_text="Password")
        self.password.connect("activate", lambda e: e.get_parent().join(e.get_text()))
        self.status = Gtk.Label(visible=False, wrap=True, xalign=0, max_width_chars=FEW)
        self.status.add_css_class("small")
        self.status.add_css_class("dim")
        for w in (self.line, self.password, self.status):
            self.append(w)

    def put(self, n):
        """What is known about the network by now. None: it is out of reach."""
        if self.stays:
            return
        self.fold()
        self.n = n or dict(self.n, strength=0, active=False)
        detail = "Out of reach" if not n else "Connected" if n["active"] else "Saved" if n["known"] else n["security_text"]
        self.line.put(wifi_icon(self.n["strength"]), self.n["ssid"], detail, self.n["active"],
                      called=f"{self.n['ssid']}, signal {self.n['strength']}%, {detail}")
        self.line.set_sensitive(bool(n))

    def say(self, message):
        self.status.set_label(message)
        self.status.set_visible(True)

    def fold(self):
        """Only the line is left. If somebody was typing below it, the keyboard is on the line now."""
        if is_inside(self.quick.win.get_focus(), self.password):
            self.line.grab_focus()
        self.password.set_visible(False)
        self.status.set_visible(False)

    def let_go(self):
        """Somebody went elsewhere."""
        self.stays = False
        self.fold()

    def clicked(self):
        if self.n["active"] or self.waits:
            return
        self.quick.let_go_of_networks(but=self)
        self.stays = True
        if self.n["secure"] and not self.n["known"]:
            self.password.set_visible(True)
            self.password.grab_focus()
        else:
            self.join()

    def join(self, password=None):
        n = self.n
        problem = mochi_net.valid_password(n["security"], password) if password is not None else None
        if problem or self.waits:
            self.say(problem or self.status.get_label())
            return
        self.waits = True
        self.say(f"Connecting to {n['ssid']}…")

        def done(_device, error):
            def tell():
                self.waits = False
                if error and self.stays:     # and a chance to type another password, also for a saved network
                    self.say(str(error))
                    self.password.set_visible(n["secure"])
                    self.password.grab_focus()
                elif not error:
                    self.stays = False
                    self.say("Connected.")
                    self.quick.render_wifi()
            self.quick.shell.sources.net.now(tell)       # together with the line above the list, and the bar
        services.run_bg(mochi_net.join, n["ssid"], password, done=done)


class QuickSettings(Popup):
    name = "quick"
    namespace = "mochi-quick"
    origin = (0.78, 0.0)
    first = "main"                 # the page it opens with
    bt_trouble = ""                # why the last thing asked for on the Bluetooth page didn't work
    finding = 0                    # the clock of a search for new Bluetooth devices
    agent = asked = None           # who answers BlueZ while a device is being paired; its question that waits for the person
    looked = 0                     # how often it was asked which networks are nearby: only the last answer counts
    opened = False                 # that page was just opened: whatever the order was, now the strongest come first

    def build(self):
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT_RIGHT, vhomogeneous=False,
                               interpolate_size=True)
        self.lists, self.app_rows, self.near = {}, {}, []
        self.stack.add_named(self._main_page(), "main")
        self.sign_in = button("Sign in to this network", "Sign in to this network", lambda: (self.close(), self.shell.sign_in()), ("chip", "on"), tip=False)
        self.sign_in.set_halign(Gtk.Align.START)
        self.wifi_list = self._list_page("wifi", "Wi-Fi", "All connections",
                                         lambda: self.shell.spawn(["mochi-connections"]), above=self.sign_in)
        self.near_title, self.near_list = text("New devices nearby", ("small", "dim"), margin_top=8, margin_start=10), column(spacing=2)
        self.bt_list = self._list_page("bt", "Bluetooth", "Pair a new device", self.look_for_devices, stays=True,
                                       more=("All devices", lambda: self.shell.spawn(["mochi-connections"])),
                                       above=self._question(), below=column(self.near_title, self.near_list, spacing=4))
        self.app_list = column(spacing=6, margin_start=6, margin_end=10)
        self.out_list = self._list_page("sound-out", "Sound output", "Sound settings", lambda: self.shell.open_settings("sound"),
                                        below=column(text("Apps that play", ("small", "dim"), margin_top=8, margin_start=10), self.app_list,
                                                     spacing=4))
        self.out_list["mouse"].connect("notify::contains-pointer", self.left_apps)
        self.in_list = self._list_page("sound-in", "Microphone", "Sound settings",
                                       lambda: self.shell.open_settings("sound"))
        self.vpn_list = self._list_page("vpn", "VPN", "Network settings",
                                        lambda: self.shell.open_settings("network"))
        self.power_list = self._list_page("power", "Power mode", "Power settings",
                                          lambda: self.shell.open_settings("power"))
        for page in children(self.stack):
            page.set_valign(Gtk.Align.START)          # while the glass grows over it or away from it, too
        self.panel = column(self.stack, css=("glass", "quick"))
        self.panel.set_size_request(WIDE, -1)
        self.notes = NotesPanel(self.shell, self, limit=3)
        self.notes.box.set_visible(False)
        self.subs = [("net", self.on_net), ("bt", self.on_bt), ("sound", self.on_sound), ("power", self.on_power),
                     ("brightness", self.on_brightness), ("extra", lambda _st: self.render_tiles()), ("notes", self.on_notes)]
        for key, cb in self.subs:
            self.shell.hub.on(key, cb)
        return column(self.panel, self.notes.box, spacing=10)

    def panes(self):
        return [self.panel, self.notes.box]

    def input_rects(self):
        out = []
        for pane in self.panes():
            ok, box = pane.compute_bounds(self.win)
            if ok and pane.get_visible():
                out.append((box.get_x(), box.get_y(), box.get_width(), box.get_height()))
        return out or [(SHADOW[3], SHADOW[0], WIDE, 100)]

    # ---- layout
    def _main_page(self):
        self.grid = Gtk.Grid(column_spacing=8, row_spacing=8, column_homogeneous=True)
        page = self.open_page
        shell = self.shell
        self.t_wifi = Tile(shell, "Wi-Fi", "wifi-high", self.toggle_wifi, lambda: page("wifi"), "Wi-Fi networks")
        self.t_bt = Tile(shell, "Bluetooth", "bluetooth", self.toggle_bt, lambda: page("bt"), "Bluetooth devices", line=True)
        self.t_night = Tile(shell, "Night Light", "moon", self.toggle_night)
        self.t_dnd = Tile(shell, "Do Not Disturb", "bell", self.toggle_dnd)
        self.t_profile = Tile(shell, "Power mode", "gauge", self.next_profile, lambda: page("power"), "Power modes")
        self.t_air = Tile(shell, "Airplane mode", "airplane-tilt", self.toggle_airplane)
        self.t_dark = Tile(shell, "Dark style", "circle-half", self.toggle_dark)
        self.t_boost = Tile(shell, "AI Boost", "rocket-launch", self.toggle_boost)
        self.t_vpn = Tile(shell, "VPN", "shield", self.toggle_vpn, lambda: page("vpn"), "VPN connections")
        for i, t in enumerate((self.t_wifi, self.t_bt, self.t_night, self.t_dnd, self.t_profile, self.t_air,
                               self.t_dark, self.t_boost, self.t_vpn)):
            self.grid.attach(t.box, i % 2, i // 2, 2 if t is self.t_vpn else 1, 1)

        self.bright_row = self._slider_row("sun", "Brightness", self.set_brightness)
        self.vol_row = self._slider_row("speaker-high", "Volume", self.set_volume, self.toggle_mute_out,
                                        lambda: page("sound-out"))
        self.mic_row = self._slider_row("microphone", "Microphone", self.set_mic, self.toggle_mute_in,
                                        lambda: page("sound-in"))
        sliders = column(self.bright_row["box"], self.vol_row["box"], self.mic_row["box"], css=("card", "sliders"),
                         spacing=4)
        self.error_label = Gtk.Label(wrap=True, xalign=0, visible=False, wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=FEW)
        self.error_label.add_css_class("error")
        self.battery_label = text("", ("small", "dim"), hexpand=True, margin_start=6, chars=FEW)
        foot = row(self.battery_label, spacing=8)
        for symbol, tip, run in (("camera", "Screenshot (Print)", lambda: shell.screenshot("region")),
                                 ("record", "Record the screen", shell.start_recording),
                                 ("monitor", "Display settings", lambda: shell.open_settings("display")),
                                 ("gear-fine", "Mochi Settings (Super + I)", shell.open_settings)):
            foot.append(icon_button(symbol, tip, lambda r=run: (self.close(), r()), ("round",)))
        self.night_ok = services.night_light_available()
        return column(self.grid, sliders, self.error_label, foot, spacing=10)

    def _slider_row(self, symbol, name, on_change, on_mute=None, on_more=None, above=None):
        picture = symbol if isinstance(symbol, Gtk.Widget) else Symbol(self.shell, symbol, 18)
        if on_mute:
            mute = button(picture, f"{name}: mute or unmute", on_mute, ("bare",))
            mute.set_valign(Gtk.Align.CENTER)
        else:
            mute = row(picture, hexpand=False)       # said outright: the picture in its middle would stretch the whole row
            mute.set_size_request(26, 26)
            picture.set_hexpand(True)
        scale = mochi_hover.follow(Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 1))
        scale.set_hexpand(True)
        scale.set_draw_value(False)
        scale.update_property([Gtk.AccessibleProperty.LABEL], [name])
        more = icon_button("caret-right", f"Choose the {name.lower()} device", on_more, ("bare",), line=True) \
            if on_more else None
        info = {"box": row(mute, column(above, scale, hexpand=True) if above else scale, more, spacing=8), "scale": scale, "mute": mute, "icon": picture, "name": name,
                "updating": False, "source": 0, "sending": False, "wanted": False, "ordered": 0}

        def changed(_s):
            if symbol == "sun":
                picture.follow(scale.get_value() / 100)
            if not info["updating"]:
                info["wanted"] = True
                self._slider_send(info, on_change)
        scale.connect("value-changed", changed)
        return info

    def _slider_send(self, info, on_change):
        """The sound follows the hand: a new value every 40 ms, but only one on its way at a time, so that the last one wins."""
        def send():
            info.update(source=0, wanted=False, sending=True)
            on_change(round(info["scale"].get_value()), sent)
            return False

        def sent():
            """Is there another one?"""
            info.update(sending=False, ordered=time.monotonic())
            if info["wanted"]:
                self._slider_send(info, on_change)
            return info["wanted"]
        if not info["source"] and not info["sending"]:
            info["source"] = GLib.timeout_add(40, send)

    def _slider_show(self, info, value, label, sensitive=True, visible=True):
        info["box"].set_visible(visible)
        info["updating"] = True
        # An answer to a question from before the last order would pull the knob back for a moment. And one that says what the
        # knob shows already, but in whole percents, would take it from under the pointer by a pixel.
        older = self.shell.hub.began.get("brightness" if info is self.bright_row else "sound", 0) < info["ordered"]
        if value is not None and not (info["source"] or info["sending"] or older) and abs(value - info["scale"].get_value()) >= 1:
            info["scale"].set_value(value)
        info["updating"] = False
        info["scale"].set_sensitive(sensitive)
        info["scale"].set_tooltip_text(f"{info['name']}: {label}")

    def _list_page(self, name, title, extra_label, extra_cb, stays=False, more=None, above=None, below=None):
        """stays: the panel stays open after a click on the button under the list. more: (label, callback) of a second one."""
        back = icon_button("caret-left", "Back", self.back, ("round", "tiny"), line=True)
        head = row(back, text(title, ("title",), hexpand=True), spacing=10)
        status = Gtk.Label(wrap=True, xalign=0, wrap_mode=Pango.WrapMode.WORD_CHAR, max_width_chars=FEW)
        status.add_css_class("dim")
        status.add_css_class("body")
        lst, mouse = column(spacing=2), Gtk.EventControllerMotion()
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True)
        scroller.set_max_content_height(LIST)
        scroller.set_child(column(lst, below) if below else lst)
        scroller.add_controller(mouse)
        extra = button(extra_label, extra_label, extra_cb if stays else lambda: (self.close(), extra_cb()), ("chip",), tip=False)
        foot = row(extra, more and button(more[0], more[0], lambda: (self.close(), more[1]()), ("chip",), tip=False), spacing=8,
                   halign=Gtk.Align.START)
        self.stack.add_named(column(head, status, above, scroller, foot, spacing=10), name)
        self.lists[name] = {"list": lst, "status": status, "back": back, "mouse": mouse, "extra": extra}
        return self.lists[name]

    def _question(self):
        """What a Bluetooth device wants to know before it is paired."""
        self.ask_words = Gtk.Label(wrap=True, xalign=0, max_width_chars=FEW, hexpand=True)
        self.ask_words.add_css_class("body")
        self.ask_code = text("", ("title",))
        self.ask_code.set_selectable(True)
        self.ask_code.set_focusable(False)
        self.ask_entry = Gtk.Entry(input_purpose=Gtk.InputPurpose.DIGITS, placeholder_text="Code")
        self.ask_entry.add_css_class("field")
        self.ask_entry.connect("activate", lambda *_: self.answer(True))
        self.ask_yes = button("Pair", "Pair", lambda: self.answer(True), ("chip", "on"), tip=False)
        self.ask_no = button("Cancel", "Cancel", lambda: self.answer(False), ("chip",), tip=False)
        self.ask_buttons = row(self.ask_yes, self.ask_no, spacing=8)
        self.ask_box = column(self.ask_words, self.ask_code, self.ask_entry, self.ask_buttons, spacing=8, css=("card", "question"), visible=False)
        return self.ask_box

    # ---- open / pages
    def before_open(self):
        self.error_label.set_visible(False)
        # The first page is simply there; only going from page to page slides.
        self.stack.set_transition_duration(0)
        self.stack.set_visible_child_name("main")
        self._notes_shown()
        self.whole = self.natural()             # whoever starts on another page can still go back to this one
        if self.first != "main":
            self._show(self.first)
            self.notes.box.set_visible(False)
        self.first = "main"
        self.stack.set_transition_duration(self.shell.time(300, "panels"))
        # The glass glides to the other page's height only where there is power to spare; else it has it at once.
        self.stack.set_interpolate_size(self.shell.theme.performance == "premium")
        for read in (self.shell.sources.power, self.shell.sources.brightness, self.shell.sources.extra):
            read()

    def most(self):
        return self.whole[0], max(self.whole[1], PAGE + SHADOW[0] + SHADOW[2])

    def after_open(self):
        self.win.set_focus(None)

    def _notes_shown(self):
        """The notifications underneath, when there are any and there is room."""
        st = self.shell.hub.get("notes") or {}

        def high(widget):
            return widget.measure(Gtk.Orientation.VERTICAL, WIDE)[1]
        # With its first page the panel is this high, also while another page still slides out.
        main = high(self.panel) - high(self.stack) + high(self.stack.get_child_by_name("main"))
        room = self.screen()[1] - self.top - 10 - main - 90
        show = bool(st.get("items")) and room > 130 and self.stack.get_visible_child_name() == "main"
        self.notes.max_height(room)
        self.notes.box.set_visible(show)
        if show:
            self.notes.render(st)

    def open_page(self, name, monitor=None):
        if not self.visible:
            self.first = name
            self.open(monitor)
            return
        if monitor is not None and self.stack.get_visible_child_name() == name:
            self.close()                        # the same bar icon again
            return
        self._show(name)
        self.notes.box.set_visible(False)

    def _show(self, name):
        """Put one page on top, with what the services say now."""
        self.stack.set_visible_child_name(name)
        if name != "bt":
            self.leave_bluetooth()
        if name == "main":
            return
        page = self.lists[name]
        if is_inside(self.win.get_focus(), page["list"]):
            page["back"].grab_focus()        # GTK goes to where the keyboard was the last time. Every visit begins at the top
        if name == "wifi":
            self.let_go_of_networks()        # what was left open the last time
            self.opened = True
            services.run_bg(mochi_net.scan, done=lambda *_: None)
            self.render_wifi()
        elif name == "bt":
            self.bt_trouble = ""
            self.render_bt()
        elif name == "vpn":
            self.render_vpn()
        elif name == "power":
            self.render_power()
        else:
            self.render_sound_lists()

    def back(self):
        self.stack.set_visible_child_name("main")
        self.leave_bluetooth()
        self._notes_shown()

    def after_close(self):
        self.leave_bluetooth()
        super().after_close()

    def on_escape(self):
        if self.stack.get_visible_child_name() != "main":
            self.back()
            return True
        return False

    # ---- actions (each one: ask the service, then read how things are)
    def act(self, tile, fn, *args, then):
        """The tile waits until the services in `then` have said how things are now."""
        tile.working()
        left = list(then)

        def told():
            left.pop()
            if not left:
                tile.working(False)
                self.render_tiles()

        def done(_result, error):
            if error:
                self.show_error(str(error))
            for source in then:
                source.now(told)
        services.run_bg(fn, *args, done=done)

    def show_error(self, message):
        self.error_label.set_label(message)
        self.error_label.set_visible(True)

    def toggle_wifi(self):
        st = self.shell.hub.get("net") or {}
        self.act(self.t_wifi, mochi_net.set_wifi, not st.get("wifi_enabled"), then=[self.shell.sources.net])

    def toggle_bt(self):
        st = self.shell.hub.get("bt") or {}
        on = bool(st.get("adapters") and st["adapters"][0]["powered"])
        self.act(self.t_bt, mochi_bt.set_powered, not on, then=[self.shell.sources.bt])

    def toggle_dnd(self):
        st = self.shell.hub.get("notes") or {}
        self.act(self.t_dnd, mochi_notify.set_dnd, not st.get("dnd"), then=[self.shell.sources.notes])

    def toggle_vpn(self):
        vpns = (self.shell.hub.get("net") or {}).get("vpns") or []
        on = [v for v in vpns if v["active"]]
        if len(vpns) == 1 or on:
            v = (on or vpns)[0]
            self.act(self.t_vpn, mochi_net.set_vpn, v["path"], not on, then=[self.shell.sources.net])
        else:
            self.open_page("vpn")

    def toggle_night(self):
        def flip():
            on = services.set_night_light(not services.night_light_on())
            GLib.idle_add(lambda: self.shell.set_prefs(night_light=on) and False)       # and after the next login
        self.act(self.t_night, flip, then=[self.shell.sources.extra])

    def toggle_dark(self):
        self.shell.set_prefs(mode="light" if self.shell.dark else "dark")
        self.render_tiles()

    def toggle_airplane(self):
        net, bt = self.shell.hub.get("net") or {}, self.shell.hub.get("bt") or {}
        self.act(self.t_air, mochi_radio.airplane, any(mochi_radio.sending(net, bt).values()), net, bt,
                 then=[self.shell.sources.net, self.shell.sources.bt])

    def next_profile(self):
        p = (self.shell.hub.get("power") or {}).get("profiles") or {}
        choices = [c for c, _ in p.get("choices", [])]
        if not choices:
            return
        nxt = choices[(choices.index(p["active"]) + 1) % len(choices)] if p.get("active") in choices else choices[0]
        self.act(self.t_profile, mochi_power.set_profile, nxt, then=[self.shell.sources.power])

    def toggle_boost(self):
        self.act(self.t_boost, lambda: set_lowram(not lowram_state()), then=[self.shell.sources.extra])

    def _device(self, kind):
        return default_device((self.shell.hub.get("sound") or {}).get(kind, []))

    def _change(self, fn, *args, reads, sent=None):
        """One order for a slider or a mute button; then the service is asked how things are. (Not while a slider has its next
        order ready: asking takes longer than ordering, and the hand would have to wait.)"""
        def done(_result, error):
            if error:
                self.show_error(str(error))
            if not (sent and sent()):
                reads.now()
        services.run_bg(fn, *args, done=done)

    def set_volume(self, value, sent=None, kind="outputs"):
        dev = self._device(kind)
        if dev:
            self._change(mochi_sound.set_volume, dev["id"], value, reads=self.shell.sources.sound, sent=sent)
        elif sent:
            sent()

    def set_mic(self, value, sent=None):
        self.set_volume(value, sent, "inputs")

    def toggle_mute_out(self, kind="outputs"):
        dev = self._device(kind)
        if dev:
            self._change(mochi_sound.set_mute, dev["id"], "toggle", reads=self.shell.sources.sound)

    def toggle_mute_in(self):
        self.toggle_mute_out("inputs")

    def set_brightness(self, value, sent=None):
        self._change(mochi_power.set_brightness, value, reads=self.shell.sources.brightness, sent=sent)

    # ---- a new Bluetooth device
    def look_for_devices(self):
        """For half a minute. It ends earlier when one is chosen, when somebody goes elsewhere, or with the same button."""
        if self.finding:
            self.stop_looking()
            return
        self.bt_trouble, self.near = "", []
        self.finding = GLib.timeout_add_seconds(SEARCH, self.stop_looking)

        def done(_result, error):
            if error:
                self.bt_trouble = str(error)
                self.stop_looking()
        services.run_bg(mochi_bt.start_discovery, done=done)
        self.render_bt()

    def stop_looking(self):
        if self.finding:
            clock, self.finding = self.finding, 0
            if GLib.main_current_source().get_id() != clock:
                GLib.source_remove(clock)
            services.run_bg(mochi_bt.stop_discovery, done=lambda *_: None)
            self.render_bt()
        return False

    def leave_bluetooth(self):
        """Somebody went elsewhere: nobody searches any more, and a question without an answer means no."""
        self.stop_looking()
        self.answer(False)

    def pair(self, dev):
        """Pair a device, then connect it. BlueZ may have a question in between (ask_about)."""
        if self.agent:
            return                           # one after the other
        self.stop_looking()
        self.bt_trouble = ""
        sources, address = self.shell.sources, dev["address"]
        sources.under_way(address, "Pairing")

        def connected(error):
            self.bt_trouble = f"Paired. {error}" if error else ""

        def paired(error):
            self.answer(False)
            agent, self.agent = self.agent, None
            agent.unregister()
            if error:
                self.bt_trouble = str(error)
                sources.bt.now(lambda: sources.under_way(address))
            else:
                sources.reach(dict(dev, connected=False), connected)
        self.agent = mochi_bt.Agent(self.ask_about, names={address: dev["name"]})
        try:
            self.agent.register()
            mochi_bt.pair_async(address, paired)
        except mochi_bt.BtError as err:
            paired(err)

    def ask_about(self, kind, name, value, done):
        self.answer(False)                   # an older question is none any more
        self.asked = (kind, done)
        self.ask_words.set_label({
            "show": f"Type this code on {name}, then press Enter there:",
            "confirm": f"Does {name} show the same code?",
            "authorize": f"{name} wants to connect to this PC.",
        }.get(kind, f"Type the code of {name}. It is on the device or in its manual, often 0000 or 1234."))
        self.ask_code.set_label(value or "")
        self.ask_code.set_visible(bool(value))
        self.ask_entry.set_text("")
        self.ask_entry.set_visible(kind in ("pin", "passkey"))
        self.ask_buttons.set_visible(kind != "show")
        self.ask_yes.get_child().set_label("Allow" if kind == "authorize" else "Yes, pair" if kind == "confirm" else "Pair")
        self.ask_box.set_visible(True)
        (self.ask_entry if self.ask_entry.get_visible() else self.ask_yes).grab_focus()
        if not self._on_page("bt"):
            self.answer(False)

    def answer(self, yes):
        """What the person says to that question, if there is one."""
        (kind, done), self.asked = self.asked or (None, None), None
        if not kind:
            return
        typed = self.ask_entry.get_text().strip()
        self.ask_box.set_visible(False)
        if kind == "pin":
            done(typed if yes and typed else None)
        elif kind == "passkey":
            done(int(typed) if yes and typed.isdigit() else None)
        elif kind != "show":
            done(yes)

    # ---- rendering from the hub
    def _on_page(self, name):
        return self.visible and self.stack.get_visible_child_name() == name

    def on_net(self, _st):
        self.render_tiles()
        if self._on_page("wifi"):
            self.render_wifi()
        elif self._on_page("vpn"):
            self.render_vpn()

    def on_bt(self, _st):
        self.render_tiles()
        if self._on_page("bt"):
            self.render_bt()

    def on_notes(self, _st):
        self.render_tiles()
        if self._on_page("main"):
            self._notes_shown()

    def on_power(self, st):
        b = st.get("battery") or {}
        self.battery_label.set_label(mochi_power.battery_lines(b) if b.get("present") else "Plugged in")
        self.render_tiles()
        if self._on_page("power"):
            self.render_power()

    def on_brightness(self, st):
        self._slider_show(self.bright_row, st.get("percent"), f"{st['percent']}%" if st.get("available") else "",
                          visible=bool(st.get("available")))

    def on_sound(self, st):
        if not st.get("available"):
            self._slider_show(self.vol_row, None, st.get("hint") or "Sound isn't available", sensitive=False)
            self.vol_row["icon"].show(volume_icon(None))
            self.mic_row["box"].set_visible(False)
        else:
            out = default_device(st["outputs"])
            if out:
                self._slider_show(self.vol_row, min(out["volume"], 100),
                                  "muted" if out["muted"] else f"{out['volume']}%")
                self.vol_row["icon"].show(volume_icon(out))
                label_for(self.vol_row["mute"], f"{out['label']}: {'unmute' if out['muted'] else 'mute'}")
            else:
                self._slider_show(self.vol_row, None, "no speakers or headphones", sensitive=False)
                self.vol_row["icon"].show(volume_icon(None))
            mic = default_device(st["inputs"])
            if mic:
                self._slider_show(self.mic_row, min(mic["volume"], 100),
                                  "muted" if mic["muted"] else f"{mic['volume']}%")
                self.mic_row["icon"].show("microphone-slash" if mic["muted"] else "microphone")
                label_for(self.mic_row["mute"], f"{mic['label']}: {'unmute' if mic['muted'] else 'mute'}")
            else:
                self.mic_row["box"].set_visible(False)
        if self.visible and self.stack.get_visible_child_name().startswith("sound"):
            self.render_sound_lists()

    def render_tiles(self):
        if not hasattr(self, "t_vpn"):
            return
        net = self.shell.hub.get("net") or {}
        wifi_devs = [d for d in net.get("devices", []) if d["kind"] == "wifi"]
        if not net.get("available"):
            self.t_wifi.show(False, "Not available", False, net.get("hint") or net.get("error"), "wifi-slash")
        elif not wifi_devs:
            self.t_wifi.show(False, "No adapter", False, "No Wi-Fi adapter found", "wifi-slash")
        elif not net.get("wifi_hardware", True):
            self.t_wifi.show(False, "Hardware switch off", False, net["hint"], "wifi-slash")
        else:
            now = wifi_state(net)
            self.t_wifi.show(net["wifi_enabled"], now.tip, symbol=now.icon, busy=now.busy)

        bt = self.shell.hub.get("bt") or {}
        if not bt.get("available") or not bt.get("adapters"):
            self.t_bt.show(False, "No adapter" if not bt.get("kernel_adapters") else "Service stopped",
                           False, bt.get("hint"), "bluetooth-slash")
        else:
            a = bt["adapters"][0]
            now = [what + "…" for what in (bt.get("doing") or {}).values()] or [d["name"] for d in bt["devices"] if d["connected"]] or ["On"]
            self.t_bt.show(a["powered"], now[0] if a["powered"] else "Off",
                           symbol=bluetooth_icon(bt), busy=bool(bt.get("doing")))

        notes = self.shell.hub.get("notes") or {}
        if notes.get("available"):
            self.t_dnd.show(notes["dnd"], "On" if notes["dnd"] else "Off", symbol="bell-slash" if notes["dnd"] else "bell")
        else:
            self.t_dnd.show(False, "Not available", False, "The notification service isn't running", "bell-slash")

        extra = self.shell.hub.get("extra") or {}
        night, boost = extra.get("night"), extra.get("boost")
        if not self.night_ok:
            self.t_night.show(False, "Not available", False,
                              "Night Light needs the full desktop (not in safe graphics)")
        elif night is None:
            self.t_night.show(False, "Unknown", False, "Night Light's status couldn't be read")
        else:
            self.t_night.show(night, "Warm colours" if night else "Off")

        mode = self.shell.prefs["mode"]
        self.t_dark.show(mochi_prefs.dark_now(mode), {"light": "Off", "dark": "On", "auto": "Automatic"}[mode])

        radios = mochi_radio.sending(net, bt)
        if not radios:
            self.t_air.show(False, "No radios", False, "No Wi-Fi or Bluetooth adapter to switch off")
        else:
            self.t_air.show(not any(radios.values()), "Off" if any(radios.values()) else "Radios off")

        p = (self.shell.hub.get("power") or {}).get("profiles") or {}
        if p.get("available") and p.get("choices"):
            names = dict(p["choices"])
            self.t_profile.show(p["active"] != "balanced", names.get(p["active"], p["active"]),
                                symbol=profile_icon(p["active"]))
        else:
            self.t_profile.show(False, "Not available", False, "No power-profile service")

        if boost is None:
            self.t_boost.show(False, "Unknown", False, "AI Boost status couldn't be read")
        else:
            self.t_boost.show(boost, "Memory freed" if boost else "Off")

        vpns = net.get("vpns") or []
        self.t_vpn.box.set_visible(bool(vpns))
        on, busy = [v["name"] for v in vpns if v["on"]], any(v["busy"] for v in vpns)
        self.t_vpn.show(bool(on), on[0] if on else "Connecting…" if busy else "Off", symbol="shield-check" if on else "shield",
                        busy=busy and not on)

    # ---- the lists
    @staticmethod
    def _lines(page, lines, nothing=""):
        """lines: for each one its key, what a click does, and what it shows (Line.put)."""
        for w, (_key, act, *face) in zip(renew(page["list"], [key for key, *_ in lines], lambda _key: Line()), lines):
            w.act = act
            w.put(*face)
        if nothing and not lines:
            page["list"].append(text(nothing, ("dim",)))

    def render_wifi(self):
        st = self.shell.hub.get("net") or {}
        page = self.wifi_list
        self.looked = this = self.looked + 1
        page["status"].set_label(st.get("hint") or "")
        self.sign_in.set_visible(st.get("connectivity") == "portal")
        if not st.get("available") or not st.get("wifi_enabled") or \
                not any(d["kind"] == "wifi" for d in st.get("devices", [])):
            clear(page["list"])
            return

        def done(nets, error):
            rows = [w for w in children(page["list"]) if isinstance(w, WifiRow)]
            stays = any(w.stays for w in rows)
            if this != self.looked or error and stays:
                return
            if error:
                clear(page["list"])
                page["status"].set_label(str(error))
                return
            found, order = {n["ssid"]: n for n in nets}, [n["ssid"] for n in nets[:20]]
            # The strongest first. But never move a line that somebody is about to press, with the mouse or the keyboard: how strong
            # networks are changes all the time, and the next one may be anybody's, without a password. So new ones come below then.
            if stays or not self.opened and (page["mouse"].contains_pointer() or is_inside(self.win.get_focus(), page["list"])):
                there = [w.key for w in rows]
                order = there + [name for name in order if name not in there]
            self.opened = False
            for w in renew(page["list"], order, lambda _name: WifiRow(self)):
                w.put(found.get(w.key))
            if not order:
                page["list"].append(text("No networks found yet. Searching…", ("dim",)))
        services.run_bg(mochi_net.networks, done=done)

    def let_go_of_networks(self, but=None):
        for w in children(self.wifi_list["list"]):
            if isinstance(w, WifiRow) and w is not but:
                w.let_go()

    def render_bt(self):
        st = self.shell.hub.get("bt") or {}
        page = self.bt_list
        lines, doing = [], st.get("doing") or {}
        ready = bool(st.get("available") and st.get("adapters") and st["adapters"][0]["powered"])
        page["status"].set_label(self.bt_trouble or ("Searching. Put the new device in pairing mode." if self.finding else st.get("hint") or ""))
        page["extra"].set_sensitive(ready and not self.agent)
        page["extra"].get_child().set_label("Stop searching" if self.finding else "Pair a new device")
        for d in st.get("devices", []):
            if not d["paired"]:
                continue
            detail = f"{doing[d['address']]}…" if d["address"] in doing else ("Connected" if d["connected"] else "Not connected") + (
                f", battery {d['battery']}%" if d["battery"] is not None else "")

            def go(dev=d):
                if dev["address"] in doing:
                    return
                self.bt_trouble = ""

                def told(error):
                    self.bt_trouble = str(error or "")          # stays until something else is done here
                self.shell.sources.reach(dev, told)
            picture = device_icon(d["icon"])
            lines.append((d["address"], go, picture, d["name"], detail, d["connected"], picture == "bluetooth"))
        self._lines(page, lines, "No paired devices yet." if st.get("available") and st.get("adapters") else "")
        # New ones, in the order in which they were found: a list that sorts itself anew would jump under the pointer. (BlueZ knows how
        # strong they are only while it searches, so it is remembered who was there.) Those without a name are a sea of beacons.
        new = {d["address"]: d for d in st.get("devices", []) if not d["paired"] and d["name"].replace("-", ":").upper() != d["address"].upper()}
        self.near = [a for a in self.near if a in new] + [a for a, d in new.items() if d["rssi"] is not None and a not in self.near and self.finding]
        self.near_title.set_visible(bool(ready and (self.finding or self.near)))
        self._lines({"list": self.near_list}, [(
            a, lambda d=new[a]: self.pair(d), device_icon(new[a]["icon"]), new[a]["name"], f"{doing[a]}…" if a in doing else new[a]["kind"], False,
            device_icon(new[a]["icon"]) == "bluetooth") for a in self.near if ready], "Nothing found yet…" if ready and self.finding else "")

    def render_vpn(self):
        vpns = (self.shell.hub.get("net") or {}).get("vpns") or []
        self.vpn_list["status"].set_label("" if vpns else "No VPN is set up. Network settings can add a WireGuard file.")
        self._lines(self.vpn_list, [(
            v["path"], lambda v=v: self.act(self.t_vpn, mochi_net.set_vpn, v["path"], not v["active"], then=[self.shell.sources.net]),
            "shield-check" if v["on"] else "shield", v["name"], "On" if v["on"] else "Connecting…" if v["busy"] else "Off", v["on"]) for v in vpns])

    def render_power(self):
        p = (self.shell.hub.get("power") or {}).get("profiles") or {}
        self.power_list["status"].set_label("" if p.get("choices") else "This PC has no power modes to choose.")
        about = {"power-saver": "Quieter and cooler, slower", "balanced": "Best for most days",
                 "performance": "Fastest, uses more power"}
        self._lines(self.power_list, [(
            key, lambda k=key: self.act(self.t_profile, mochi_power.set_profile, k, then=[self.shell.sources.power]),
            profile_icon(key), name, about.get(key, ""), key == p.get("active")) for key, name in p.get("choices") or []])

    def render_sound_lists(self):
        st = self.shell.hub.get("sound") or {}
        for page, key, symbol in ((self.out_list, "outputs", "speaker-high"), (self.in_list, "inputs", "microphone")):
            page["status"].set_label((st.get("hint") or "") if key == "outputs" else "")
            self._lines(page, [(
                d["id"], lambda i=d["id"]: self._change(mochi_sound.set_default, i, reads=self.shell.sources.sound),
                "headphones" if "head" in d["label"].lower() else symbol, d["label"], "Virtual device" if d["virtual"] else "", d["default"])
                for d in st.get(key, [])], "No devices found.")
        self.render_apps({a["id"]: a for a in st.get("apps") or []})

    def _app_row(self, key, app):
        """An app that plays: its picture (a click mutes it), its name, and a volume of its own. Made once for each."""
        if key not in self.app_rows:
            known = mochi_apps.match_sound(self.shell.apps, mochi_sound.called(app))
            name = known["name"] if known else app["label"]
            said = text("", ("small", "dim"))
            info = self._slider_row(
                self._app_picture(known), name,
                lambda value, sent: self._change(mochi_sound.set_volume, key, value, reads=self.shell.sources.sound, sent=sent),
                lambda: self._change(mochi_sound.set_mute, key, "toggle", reads=self.shell.sources.sound),
                above=row(text(name, ("small", "strong"), hexpand=True), said))
            info.update(said=said, known=known, look=self._icon_look())
            self.app_rows[key] = info
        return self.app_rows[key]["box"]

    def _icon_look(self):
        return self.shell.theme.icons, str(self.shell.prefs["icon_custom"])

    def _app_picture(self, known):
        return tile(26, app=known, key=None if known else "sound", custom=self.shell.prefs["icon_custom"], own=self.shell.theme.icons == "theme")

    def left_apps(self, mouse, _what):
        if mouse.contains_pointer():
            return
        if is_inside(self.win.get_focus(), self.app_list):
            self.win.set_focus(None)         # it came with a click, and nobody goes on from there
        if self._on_page("sound-out"):
            self.render_sound_lists()

    def render_apps(self, apps):
        order, lst = list(apps), self.app_list
        if self.out_list["mouse"].contains_pointer() or is_inside(self.win.get_focus(), lst):
            # Never take a knob from under a hand: an app is gone for a moment between two songs.
            there = [w.key for w in children(lst) if hasattr(w, "key")]
            order = there + [key for key in order if key not in there]
        for w in renew(lst, order, lambda key: self._app_row(key, apps[key])):
            app, info = apps.get(w.key), self.app_rows[w.key]
            if info["look"] != self._icon_look():      # other icons were chosen meanwhile
                info.update(look=self._icon_look(), icon=self._app_picture(info["known"]))
                info["mute"].set_child(info["icon"])
            says = "Not playing" if not app else "Muted" if app["muted"] else f"{app['volume']}%"
            info["said"].set_label(says)
            (info["icon"].add_css_class if app and app["muted"] else info["icon"].remove_css_class)("hushed")
            self._slider_show(info, min(app["volume"], 100) if app else None, says, sensitive=bool(app))
            label_for(info["mute"], f"{info['name']}: {'unmute' if app and app['muted'] else 'mute'}")
        if not order:
            lst.append(text("No app plays anything right now.", ("small", "dim"), margin_start=10))
