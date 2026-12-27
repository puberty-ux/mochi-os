"""Mochi Share's window. On the left the three ways to this PC (the Wi-Fi that both are in, a network of its own, Bluetooth), on the right what
the others can get and what came from them.

Nothing here goes anywhere before somebody scans the code: the server (mochi_share.py) runs only while the window is open."""

import contextlib
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

import mochi_bt  # noqa: E402
import mochi_hypr  # noqa: E402
import mochi_net  # noqa: E402
import mochi_obex  # noqa: E402
import mochi_qr  # noqa: E402
import mochi_share  # noqa: E402
import mochi_theme  # noqa: E402
import mochi_ui as ui  # noqa: E402

DOOR = os.environ.get("MOCHI_SHARE_DOOR", "/usr/libexec/mochi/mochi-share-door")
CONFIG = os.path.join(GLib.get_user_config_dir(), "mochi", "share.json")
WAYS = [("wifi", "Same Wi-Fi"), ("own", "Own network"), ("bluetooth", "Bluetooth")]
CODE = 252                                                       # the square code is at most so big


def css(t):
    return f"""
.share-code {{ border-radius: {round(18 * t.round)}px; background-color: #ffffff; }}
.share-digits {{ font-family: "Adwaita Mono", monospace; font-size: 15px; font-weight: 600; }}
.mochi-app .share-drop {{ padding: 26px; border: 2px dashed var(--mochi-hair); border-radius: {round(16 * t.round)}px; }}
.mochi-app .share-drop.over, .mochi-app .grp.over {{ border: 2px dashed {t['acc']}; }}
.mochi-app .share-pic {{ border-radius: {round(9 * t.round)}px; background-color: var(--mochi-soft); -gtk-icon-size: 20px; }}
.mochi-app progressbar > trough, .mochi-app progressbar > trough > progress {{ min-height: 5px; border-radius: 9px; }}
.mochi-app progressbar > trough {{ background-color: var(--mochi-track); }}
.mochi-app progressbar > trough > progress {{ background-color: {t['acc']}; }}
"""


def colours(t):
    """The look of this PC for the page that the others see."""
    def solid(name, under):
        return mochi_theme.over(t[name][:3], t[name][3], under)
    paper = solid("sheet", t["wtint"])
    hair = t["hair"]
    return {"paper": mochi_theme.hexa(paper), "card": mochi_theme.hexa(solid("grp", paper)), "ink": mochi_theme.hexa(t["fg"]), "dim": mochi_theme.hexa(t["fg2"]),
            "acc": mochi_theme.hexa(t["acc"]), "onacc": mochi_theme.hexa(t["onacc"]), "hair": mochi_theme.css(hair[:3], hair[3]), "bad": "#b3364c"}


def pc_name():
    name = GLib.get_host_name().split(".")[0]
    return "Mochi" if not name or name.startswith("localhost") else name[:1].upper() + name[1:]


def size(count):
    return "" if count is None else GLib.format_size(count)


def own_words():
    """Name and password of the PC's own network. They stay the same, so that a phone that was here before joins by itself."""
    with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
        with open(CONFIG, encoding="utf-8") as f:
            kept = json.load(f)
        if len(kept["password"]) >= 8 and 0 < len(kept["network"].encode()) <= 32:
            return kept["network"], kept["password"]
    name, password = f"{pc_name()[:20]} Share", "".join(secrets.choice("abcdefghkmnprstuvwxyz23456789") for _ in range(10))
    with contextlib.suppress(OSError):
        os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
        with open(os.open(CONFIG, os.O_CREAT | os.O_WRONLY | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:
            json.dump({"network": name, "password": password}, f)
    return name, password


class Code(Gtk.DrawingArea):
    """The square code."""

    def __init__(self):
        super().__init__(content_width=CODE, content_height=CODE, halign=Gtk.Align.CENTER, overflow=Gtk.Overflow.HIDDEN)
        self.add_css_class("share-code")
        self.text, self.rows = None, []
        self.set_draw_func(lambda _w, cr, w, h: self.rows and mochi_qr.draw(cr, self.rows, min(w, h)))

    def show(self, text, name):
        if text != self.text:
            self.text, self.rows = text, mochi_qr.squares(text)
            wide = len(self.rows) + 2 * mochi_qr.QUIET
            self.set_content_width(CODE // wide * wide)
            self.set_content_height(CODE // wide * wide)
            ui.name_it(self, name)
            self.queue_draw()


class Line:
    """One row of a list: a picture, a name, what there is to say about it, a bar while it moves, and its buttons."""

    def __init__(self, title, symbol, *buttons, wrap=False):
        self.pic = ui.box(ui.icon(symbol, 20), css=("share-pic",), halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER, overflow=Gtk.Overflow.HIDDEN)
        self.pic.set_size_request(38, 38)
        self.pic.get_first_child().set_hexpand(True)
        self.pic.set_hexpand(False)
        self.title, self.sub, self.bar = ui.label(title, wrap=wrap), ui.label("", "small", "dim"), Gtk.ProgressBar(visible=False, margin_top=4)
        if wrap:
            self.title.set_lines(5)
            self.title.set_ellipsize(3)
            self.title.set_selectable(True)
        words = ui.box(self.title, self.sub, self.bar, vertical=True, hexpand=True, valign=Gtk.Align.CENTER)
        self.widget = ui.box(self.pic, words, *buttons, spacing=12, css=("row",))
        self.buttons = buttons

    def say(self, words, part=None):
        self.sub.set_label(words)
        self.sub.set_visible(bool(words))
        self.bar.set_visible(part is not None)
        if part is not None:
            self.bar.set_fraction(min(max(part, 0), 1))

    def picture(self, data):
        """The middle of a small picture instead of the symbol."""
        with contextlib.suppress(GLib.Error):
            pic = GdkPixbuf.Pixbuf.new_from_stream(Gio.MemoryInputStream.new_from_bytes(GLib.Bytes.new(data)), None)
            side = min(pic.get_width(), pic.get_height())
            pic = pic.new_subpixbuf((pic.get_width() - side) // 2, (pic.get_height() - side) // 2, side, side)
            image = Gtk.Image.new_from_paintable(Gdk.Texture.new_for_pixbuf(pic))
            image.set_pixel_size(38)
            ui.clear(self.pic)
            self.pic.append(image)


class MochiShare(Adw.Application):
    def __init__(self):
        super().__init__(application_id="org.mochi.Share", flags=Gio.ApplicationFlags.HANDLES_OPEN)
        self.win = self.share = self.own = self.receiver = self.agent = self.held = None
        self.way, self.step, self.due, self.door_open, self.waiting = "wifi", 1, False, 0.0, []
        self.net, self.where, self.lines, self.sending, self.trusted = None, None, {}, {}, {}
        # Bluetooth: a search, who it found, the list, a question, how often it sends now, and what listens to BlueZ
        self.looking, self.around, self.shown, self.asked, self.sends, self.stirred, self.deaf = False, set(), None, None, 0, 0, None
        self.connect("activate", lambda _a: self.show())
        self.connect("open", lambda _a, files, _n, _h: (self.show(), self.add([f.get_path() for f in files])))

    # ---- the window
    def show(self):
        if self.win:
            self.win.present()
            return
        self.win = Adw.ApplicationWindow(application=self, title="Mochi Share", default_width=980, default_height=660)
        folder = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOWNLOAD) or os.path.expanduser("~/Downloads")
        self.share = mochi_share.Share(pc_name(), os.path.join(folder, "Mochi Share"), changed=self.poke)
        self.dress = ui.Dress(self.win, extra=css, changed=self.follow)
        self.follow(self.dress.prefs, self.dress.theme)
        self.toasts = Adw.ToastOverlay()
        self.side = ui.box(vertical=True, spacing=14, margin_start=20, margin_end=20, margin_top=4, margin_bottom=18)
        self.ways = ui.segments(WAYS, self.way, self.go, "How")
        self.ways.set_halign(Gtk.Align.CENTER)
        self.code = Code()
        left = Gtk.ScrolledWindow(child=self.side, hscrollbar_policy=Gtk.PolicyType.NEVER, min_content_width=338, hexpand=False)
        view = Adw.ToolbarView(content=ui.box(left, self._right()))
        view.add_top_bar(ui.title_bar(self.win, "paper-plane-tilt", "Mochi Share"))
        self.toasts.set_child(view)
        self.win.set_content(self.toasts)
        drop = Gtk.DropTarget.new(Gdk.FileList, Gdk.DragAction.COPY)
        drop.connect("enter", lambda *_: (self.list.add_css_class("over"), Gdk.DragAction.COPY)[1])
        drop.connect("leave", lambda *_: self.list.remove_css_class("over"))
        drop.connect("drop", lambda _d, files, _x, _y: (self.list.remove_css_class("over"), self.add([f.get_path() for f in files.get_files()]), True)[2])
        self.win.add_controller(drop)
        self.win.connect("close-request", self.closing)
        try:
            self.share.start()
        except OSError as err:
            self.toast(f"Other programs use all of Mochi Share's places: {err.strerror}")
        self.knock()
        self.look()
        self.go("wifi")
        self.render()
        self.win.present()
        self.ticks = [GLib.timeout_add_seconds(2, self.tick), GLib.timeout_add_seconds(600, lambda: (self.knock(), True)[1])]

    def follow(self, _prefs, theme):
        self.share.colours = colours(theme)

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(str(text)), timeout=5))

    def _right(self):
        self.here = ui.label("", "dim", wrap=True)
        self.list, self.arrived = ui.box(vertical=True, css=("grp",)), ui.box(vertical=True, css=("grp",))
        self.words = Gtk.Entry(placeholder_text="A text or a link for the others", hexpand=True)
        ui.name_it(self.words, "A text or a link for the others")
        self.words.connect("activate", lambda _e: self.tell())
        self.folder = ui.chip("Open the folder", lambda: self.open(self.share.folder), "folder")
        head = ui.box(ui.label("For the others", "big", hexpand=True), ui.chip("Add files", self.pick, "plus"), ui.chip("Add a folder", lambda: self.pick(True), "folder"), spacing=8)
        came = ui.box(ui.label("Arrived", "big", hexpand=True), self.folder, spacing=8)
        together = ui.group(ui.row("Everybody gets what one of them sends", ui.switch(False, self.together), sub="Like a common table: what arrives here is offered to all the others, too"))
        page = ui.box(self.here, head, self.list, ui.box(self.words, ui.chip("Share it", self.tell), spacing=8), together, came, self.arrived, vertical=True, spacing=12,
                      margin_start=22, margin_end=22, margin_top=16, margin_bottom=22)
        page.add_css_class("sheet-page")
        scroll = Gtk.ScrolledWindow(child=page, hscrollbar_policy=Gtk.PolicyType.NEVER, hexpand=True, vexpand=True)
        scroll.add_css_class("sheet")
        return scroll

    # ---- the way to this PC
    def go(self, way):
        """Show one of the three ways."""
        self.way = way
        self.ways.show_value(way)
        ui.clear(self.side)
        self.side.append(self.ways)
        for w in getattr(self, "_" + way)():
            if w is not None:
                self.side.append(w)
        if way == "bluetooth":
            self.deaf = self.deaf or mochi_bt.listen(self.stir)
            self.near()
        self.who()

    def addresses(self):
        """[(address, the name of that network)], the most used network first."""
        net = self.net or {"devices": [], "primary": None}
        own = self.own.iface if self.own else None
        there = [d for d in net["devices"] if d["ip4"] and d["iface"] != own]
        there.sort(key=lambda d: (d["active"] != net["primary"], d["kind"] != "wifi"))
        return [(d["ip4"], d["ssid"] or ("the one of the cable" if d["kind"] == "ethernet" else d["label"])) for d in there]

    def _facts(self, ip):
        """For a device without a camera."""
        digits = self.digits(f"{self.share.code[:3]} {self.share.code[3:]}")
        ui.name_it(digits, "Code: " + self.share.code)
        again = ui.button(ui.icon("arrow-clockwise", 14), self.fresh, "New code: nobody gets in with the old one", ("plain",))
        return ui.group(ui.row("Address", self.digits(f"{ip}:{self.share.port}")), ui.row("Code", digits, again))

    @staticmethod
    def digits(text):
        """Something to type somewhere else: never cut off."""
        w = ui.label(text, "share-digits", selectable=True)
        w.set_ellipsize(0)
        return w

    def fresh(self):
        self.share.new_key()
        self.go(self.way)
        self.toast("The old code is worthless now.")

    def _shut(self):
        return ui.box(ui.label("The firewall keeps the others out.", wrap=True, hexpand=True), ui.chip("Let them in", self.knock), spacing=8, css=("note",)) if self.door_open < 0 else None

    def _wifi(self):
        there = self.addresses()
        if self.net is None:
            return [ui.label("Looking at the network…", "dim", margin_top=60, xalign=.5)]
        if not there:
            return [ui.icon("wifi-slash", 54), ui.label("This PC isn't in a network.", "big", wrap=True, xalign=.5, justify=Gtk.Justification.CENTER),
                    ui.label("It can make its own one for you, or use Bluetooth.", "dim", wrap=True, xalign=.5, justify=Gtk.Justification.CENTER),
                    ui.box(ui.chip("Own network", lambda: self.go("own")), ui.chip("Bluetooth", lambda: self.go("bluetooth")), spacing=8, halign=Gtk.Align.CENTER)]
        if self.where not in there:
            self.where = there[0]
        ip, name = self.where
        self.code.show(self.share.address(ip), "Code to scan: " + self.share.address(ip))
        pick = ui.drop_down([(w, w[1]) for w in there], self.where, self.other) if len(there) > 1 else None
        return [self._shut(), self.code, ui.label("Scan this with the phone's camera", "strong", wrap=True, xalign=.5, justify=Gtk.Justification.CENTER),
                ui.label(f"The phone has to be in the same network as this PC: {name}." if not pick else "Phone and PC have to be in the same network:", "dim", "small", wrap=True,
                         xalign=.5, justify=Gtk.Justification.CENTER), pick, ui.label("No camera? Open this in any browser:", "dim", "small", margin_top=6), self._facts(ip)]

    def other(self, where):
        self.where = where
        GLib.idle_add(lambda: self.go("wifi") and False)

    def _own(self):
        center = {"wrap": True, "xalign": .5, "justify": Gtk.Justification.CENTER}
        if self.own is None:
            maker = self.maker
            if maker is None:
                return [ui.icon("broadcast", 54), ui.label("Not with this PC", "big", **center),
                        ui.label("It has no Wi-Fi adapter that can make a network. A small one for the USB port is enough. Or use Bluetooth.", "dim", **center)]
            leaves = f" Meanwhile it leaves {maker['ssid']}, and goes back afterwards." if maker["ssid"] and maker["ssid"] != own_words()[0] else ""
            return [ui.icon("broadcast", 54), ui.label("No Wi-Fi around?", "big", **center),
                    ui.label("This PC makes a small network. The others join it with their camera, and nothing goes through the internet." + leaves, "dim", **center),
                    ui.box(ui.chip("Make the network", self.make, "wifi-high"), halign=Gtk.Align.CENTER)]
        if not self.own.address:
            return [Gtk.Spinner(spinning=True, width_request=40, height_request=40, margin_top=60), ui.label("Making the network…", "dim", **center)]
        steps = ui.segments([(1, "1  Join"), (2, "2  Open")], self.step, self.to_step, "Step")
        steps.set_halign(Gtk.Align.CENTER)
        stop = ui.box(ui.chip("End the network", self.unmake), halign=Gtk.Align.CENTER)
        if self.step == 1:
            self.code.show(self.own.ticket(), "Code to scan, to join the network " + self.own.ssid)
            return [self._shut(), steps, self.code, ui.label("Scan this first: it joins the network", "strong", **center),
                    ui.label("If the phone says that there is no internet: that is right. Stay connected.", "dim", "small", **center),
                    ui.group(ui.row("Network", self.digits(self.own.ssid)), ui.row("Password", self.digits(self.own.password))), stop]
        address = self.share.address(self.own.address)
        self.code.show(address, "Code to scan: " + address)
        return [self._shut(), steps, self.code, ui.label("Now this one: it opens the page", "strong", **center), self._facts(self.own.address), stop]

    def to_step(self, step):
        self.step = step
        self.go("own")

    def make(self):
        self.own, self.step = mochi_net.OwnNetwork(*own_words()), 1
        self.go("own")
        own = self.own

        def done(_result, error):
            if self.own is not own:                              # ended meanwhile
                return own.stop()
            if error:
                self.own = None
                self.toast(error)
            else:
                self.knock()
            return self.way == "own" and self.go("own")
        ui.background(own.start, done=done)

    def unmake(self):
        own, self.own = self.own, None
        ui.background(own.stop, done=lambda *_: self.look())
        self.go("own")

    # ---- Bluetooth
    def _bluetooth(self):
        self.devices, self.shown = ui.box(vertical=True, css=("grp",), visible=False), None
        self.bt_words = ui.label("", "dim", "small", wrap=True)
        self.take = ui.switch(self.receiver is not None, self.receive)
        return [ui.label("Slow, but it needs no network at all. iPhones can't do this: for them take one of the other two.", "dim", wrap=True),
                ui.group(ui.row("Receive over Bluetooth", self.take, sub=f"Others find this PC as “{pc_name()}” meanwhile")),
                ui.box(ui.label("Send to", "h", hexpand=True), ui.chip("Look around", lambda: self.near(True), "magnifying-glass", True), spacing=8, margin_top=4), self.bt_words, self.devices]

    def near(self, search=False):
        """Who is paired, and with `search` whoever else is around, as soon as they are found. Answers come within eleven seconds."""
        if self.looking:
            return

        def work():
            if search:                                           # show_near hears of each one that is found, see `stir`
                mochi_bt.start_discovery(classic=True)
                until = time.monotonic() + 12
                while time.monotonic() < until and self.way == "bluetooth" and self.win:
                    time.sleep(.5)
                mochi_bt.stop_discovery()
            return mochi_bt.state()

        def done(st, error):
            self.looking = False
            self.show_near(st, error)
        self.looking = search
        if search:
            self.around.clear()
            self.bt_words.set_label("Looking around…")
            self.bt_words.set_visible(True)
        ui.background(work, done=done)

    def stir(self):
        """BlueZ says that something has changed. It says so often: once in half a second is enough."""
        def look():
            self.stirred = 0
            ui.background(mochi_bt.state, done=self.show_near)
            return False
        if self.way == "bluetooth" and self.win and not self.stirred:
            self.stirred = GLib.timeout_add(500, look)

    def show_near(self, st, error=None):
        if self.way != "bluetooth" or not self.win:
            return False
        st = st or {"adapters": [], "devices": []}
        on = any(a["powered"] for a in st["adapters"])
        self.around |= {d["address"] for d in st["devices"] if d["rssi"] is not None}      # BlueZ forgets how near somebody is when the search ends
        there = [d for d in st["devices"] if (d["paired"] or d["address"] in self.around) and d["name"] != d["address"].replace(":", "-") and d["icon"] in ("phone", "computer", "")]
        now = [(d["address"], d["name"], d["paired"]) for d in there]
        if now != self.shown:                                    # else a click could fall between the old list and the new one
            self.shown = now
            ui.clear(self.devices)
            for d in there:
                go = ui.chip("Send", lambda d=d: self.send(d))
                ui.name_it(go, f"Send to {d['name']}")
                self.devices.append(ui.row(d["name"], go, sub="Paired" if d["paired"] else "Nearby"))
        self.devices.set_visible(bool(there))
        self.take.set_sensitive(on)
        self.bt_words.set_label(str(error) if error else "This PC has no Bluetooth." if not st["adapters"] else "Bluetooth is off. Switch it on in Quick Settings." if not on
                                else "Looking around…" if self.looking else "" if there else
                                "Nobody yet. Switch on Bluetooth on the other device, open its Bluetooth settings, and look around.")
        self.bt_words.set_visible(bool(self.bt_words.get_label()))
        return False

    def send(self, device):
        """Everything on the list, one after the other. The other device asks its owner."""
        items = list(self.share.items.values())
        if not items:
            return self.toast("Add a file first.")
        try:
            self.answers(True)
        except mochi_bt.BtError as err:
            return self.toast(err)
        self.sends += 1
        for item in items:
            move = mochi_share.Move(item.name, item.size, device["name"])
            self.sending.setdefault(device["address"], []).append((item, move))
        threading.Thread(target=self._send, args=(device["address"], self.sending.pop(device["address"])), daemon=True).start()
        return self.toast(f"{device['name']} is asked now. Look at its screen.")

    def _send(self, address, jobs):
        self._send_all(address, jobs)

        def over():
            self.sends -= 1
            self.answers(False)
        GLib.idle_add(over)

    def answers(self, needed):
        """While something is sent or taken, somebody has to answer when Bluetooth asks whether the two may pair: this window."""
        if needed and not self.agent:
            self.agent = mochi_bt.Agent(self.pairing, gone=self.never_mind).register()
        elif not needed and self.agent and not self.receiver and (not self.sends or not self.win):
            agent, self.agent = self.agent, None
            with contextlib.suppress(mochi_bt.BtError, GLib.Error):
                agent.unregister()

    def _send_all(self, address, jobs):
        for item, move in jobs:
            with self.share.lock:
                self.share.going[(address, item.key)] = move
        for item, move in jobs:
            with tempfile.TemporaryDirectory(prefix="mochi-share-") as box:
                try:
                    path = item.path
                    if item.folder:                              # Bluetooth knows files only
                        path = shutil.make_archive(os.path.join(box, item.name), "zip", os.path.dirname(item.path), item.name)

                    def moved(at, whole, move=move):
                        move.at, move.size = at, whole or move.size
                        self.poke()
                    mochi_obex.send(address, path, moved, lambda move=move: move.state == "stopped")
                    move.state = "done"
                    item.got += 1
                except (mochi_obex.ObexError, OSError) as err:
                    if move.state != "stopped":
                        GLib.idle_add(self.toast, f"{move.guest}: {err}")
                    for _item, rest in jobs:
                        rest.state = "stopped" if rest.state == "moving" else rest.state
                    self.poke()
                    return
            self.poke()

    def receive(self, on):
        if not on:
            return self.no_more()

        def work():
            mochi_bt.set_visible(True)

        def done(_r, error):
            if error:
                ui.set_switch(self.take, False)
                return self.toast(error)
            try:
                self.receiver = mochi_obex.Receiver(self.wants_to_send, self.follow_push).start()
                self.answers(True)
            except (mochi_obex.ObexError, mochi_bt.BtError) as err:
                self.no_more()
                ui.set_switch(self.take, False)
                self.toast(err)
        return ui.background(work, done=done)

    def no_more(self):
        if self.receiver:
            with contextlib.suppress(mochi_bt.BtError, mochi_obex.ObexError, GLib.Error):
                self.receiver.stop()
            with contextlib.suppress(mochi_bt.BtError):
                mochi_bt.set_visible(False)
        self.receiver = None
        self.answers(False)

    def question(self, heading, body, yes, answer):
        """answer(True or False), exactly once."""
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("no", "No")
        dialog.add_response("yes", yes)
        dialog.set_response_appearance("yes", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("yes")
        dialog.set_close_response("no")
        dialog.connect("response", lambda _d, what: answer(what == "yes"))
        dialog.present(self.win)
        self.win.present()
        return dialog

    def never_mind(self):
        """The other side has said no, or has waited too long: its question goes away."""
        if self.asked:
            self.asked.force_close()
            self.asked = None

    def pairing(self, kind, name, value, done):
        """A phone that was never here before: both have to show the same code."""
        if kind == "confirm":
            self.asked = self.question(f"Pair with {name}?", f"Does it show the same code?\n\n{value[:3]} {value[3:]}", "Yes, pair", done)
        elif kind == "authorize":
            self.asked = self.question(f"Pair with {name}?", "It asks to be paired with this PC.", "Pair", done)
        elif kind == "show":
            self.toast(f"Type this code on {name}: {value}")
        else:
            done(None)

    def wants_to_send(self, address, name, count, answer):
        """Somebody sends a file. Who was let in a moment ago may go on: ten photos would be ten questions."""
        try:
            guest = next((d["name"] for d in mochi_bt.state()["devices"] if d["address"] == address), "A device")
        except mochi_bt.BtError:
            guest = "A device"
        self.guest = guest

        def said(yes):
            if not yes:
                return answer(None)
            self.trusted[address] = time.time()
            return answer(mochi_obex.room(name))
        if time.time() - self.trusted.get(address, 0) < 120:
            return said(True)
        return self.question(f"{guest} wants to send something", f"{name}, {size(count)}" if count else name, "Take it", said)

    def follow_push(self, path, transfer):
        move = mochi_share.Move(os.path.basename(path), None, self.guest, path)
        with self.share.lock:
            self.share.coming[transfer] = move

        def work():
            def moved(at, whole):
                move.at, move.size = at, whole or move.size
                self.poke()
            good = mochi_obex.follow(transfer, moved)
            whole = good or good is None and move.size and os.path.exists(path) and os.path.getsize(path) >= move.size
            try:
                if whole:
                    move.path = mochi_share.place(self.share.folder, move.name)
                    shutil.move(path, move.path)
                    move.size = os.path.getsize(move.path)
            except OSError:                                      # no room there
                whole = False
            move.state = "done" if whole else "stopped"
            if whole and self.share.everybody:
                self.share.add(move.path, move.guest)
            mochi_obex.clear(path)
            self.poke()
        threading.Thread(target=work, daemon=True).start()

    # ---- what the others can get
    def pick(self, folder=False):
        dialog = Gtk.FileDialog(title="A folder for the others" if folder else "Files for the others")

        def picked(d, result):
            with contextlib.suppress(GLib.Error):
                got = [d.select_folder_finish(result)] if folder else list(d.open_multiple_finish(result))
                self.add([f.get_path() for f in got if f])
        dialog.select_folder(self.win, None, picked) if folder else dialog.open_multiple(self.win, None, picked)

    def add(self, paths):
        def work():
            missed = 0
            for path in paths:
                try:
                    self.share.add(path or "").weigh()
                except OSError:
                    missed += 1
            return missed
        ui.background(work, done=lambda missed, _e: (self.poke(), missed and self.toast("Not everything could be read."))[0])

    def tell(self):
        if self.words.get_text().strip():
            self.share.say(self.words.get_text().strip())
            self.words.set_text("")

    def together(self, on):
        self.share.everybody = on
        for move in self.share.moves()[0]:
            if on and move.state == "done" and os.path.exists(move.path):
                self.share.add(move.path, move.guest)
        self.share.news()

    # ---- what is shown of it
    def poke(self):
        """Something happened, on any thread. A file that runs would say so a hundred times in a second."""
        if not self.due:
            self.due = True
            GLib.timeout_add(80, self.render)

    def render(self):
        self.due = False
        if not self.win:
            return False
        coming, going = self.share.moves()
        self.awake(any(m.state == "moving" and time.time() - m.last < 60 for m in coming + going))
        rows = []
        for item in list(self.share.items.values()):
            line = self.line(("item", item.key), lambda i=item: self._item(i))
            on = [m for (_g, key), m in list(self.share.going.items()) if key in (item.key, "all") and m.state == "moving"]
            about = " · ".join(filter(None, [size(item.size), f"from {item.giver}" if item.giver else "", f"fetched {item.got} time{'s' * (item.got != 1)}" if item.got else ""]))
            line.say(", ".join(f"{m.guest}: {self.part(m)}" for m in on) or about, sum(m.at for m in on) / max(sum(m.size or 1 for m in on), 1) if on else None)
            rows.append(line)
        for text in reversed([t for t in self.share.texts if t["from"] is None]):
            rows.append(self.line(("text", text["id"]), lambda t=text: self._text(t)))
        self.fill(self.list, rows, self.empty)
        came = []
        for move in coming:
            line = self.line(("came", id(move)), lambda m=move: self._came(m))
            for b in line.buttons:
                b.set_visible((b is line.buttons[-1]) == (move.state == "moving") and move.state != "stopped")
            if move.state == "moving":
                line.say(f"{move.guest}: {self.part(move)}", move.at / move.size if move.size else 0)
            else:
                line.say(f"from {move.guest} · {size(move.size)}" if move.state == "done" else f"from {move.guest} · it broke off")
                if move.state == "done" and not hasattr(line, "seen"):
                    line.seen = True
                    self.has_come(line, move)
            came.append((move.began, line))
        came += [(t["when"], self.line(("said", t["id"]), lambda t=t: self._said(t))) for t in self.share.texts if t["from"]]
        self.fill(self.arrived, [line for _w, line in sorted(came, key=lambda c: -c[0])], lambda: ui.label("Nothing yet. It goes to Downloads, into the folder Mochi Share.", "dim", wrap=True, margin_start=16,
                                                                                                          margin_end=16, margin_top=12, margin_bottom=12))
        self.folder.set_visible(os.path.isdir(self.share.folder))
        self.who()
        return False

    @staticmethod
    def part(move):
        took = max(time.time() - move.began, .5)
        return f"{size(move.at)} of {size(move.size)}, {size(move.at / took)} a second" if move.size else size(move.at)

    def line(self, key, make):
        if key not in self.lines:
            self.lines[key] = make()
        return self.lines[key]

    def fill(self, sheet, lines, otherwise):
        """Only what changed is touched, so nothing loses the pointer or the keyboard."""
        want, there, child = [line.widget for line in lines], [], sheet.get_first_child()
        while child is not None:
            there.append(child)
            child = child.get_next_sibling()
        if want != there and (want or not there or there[0] in [line.widget for line in self.lines.values()]):
            ui.clear(sheet)
            for w in want or [otherwise()]:
                sheet.append(w)
        gone = {k for k, line in self.lines.items() if line.widget in there and line.widget not in want}
        for key in gone:
            del self.lines[key]

    def empty(self):
        return ui.box(ui.icon("tray", 34), ui.label("Drop files here, or add them.", xalign=.5, justify=Gtk.Justification.CENTER),
                      ui.label("Any kind, any size. Folders arrive as a ZIP.", "small", "dim", xalign=.5), vertical=True, spacing=6, css=("share-drop",), margin_start=10, margin_end=10, margin_top=10, margin_bottom=10)

    def _item(self, item):
        kind = "folder" if item.folder else self.symbol(item.kind)
        line = Line(item.name, kind, ui.button(ui.icon("x", 12), lambda: self.share.remove(item.key), f"Take {item.name} back", ("plain",)))
        if item.told()["picture"]:
            ui.background(self.share.picture, item, done=lambda data, _e: data and line.picture(data))
        return line

    def _text(self, text):
        line = Line(text["text"], "text-t", ui.button(ui.icon("x", 12), lambda: self.share.forget_text(text["id"]), "Take the text back", ("plain",)), wrap=True)
        line.say("A text for everybody here")
        return line

    def _came(self, move):
        return Line(move.name, self.symbol(mochi_share.kind_of(move.name)), ui.chip("Open", lambda: self.open(move.path)), ui.chip("Show", lambda: self.show_in_files(move.path)),
                    ui.button(ui.icon("x", 12), lambda: (self.share.drop(move), self.poke()), f"Stop {move.name}", ("plain",)))

    def _said(self, text):
        link = re.fullmatch(r"https?://\S+", text["text"])
        copy = ui.chip("Copy", lambda: (Gdk.Display.get_default().get_clipboard().set(text["text"]), self.toast("Copied")))
        line = Line(text["text"], "text-t", *([ui.chip("Open", lambda: self.open(uri=text["text"]))] if link else []), copy, wrap=True)
        line.say(f"from {text['from']}")
        return line

    @staticmethod
    def symbol(kind):
        for start, name in (("image/", "image"), ("video/", "film-strip"), ("audio/", "music-notes"), ("application/zip", "file-zip"), ("text/", "file-text")):
            if kind.startswith(start):
                return name
        return "file-text"

    def has_come(self, line, move):
        """It is here: a small picture of it, and a message when somebody looks elsewhere."""
        try:
            item = mochi_share.Item("came" + str(id(move)), move.path)
        except OSError:
            return
        if item.told()["picture"]:
            ui.background(self.share.picture, item, done=lambda data, _e: data and line.picture(data))
        if not self.win.is_active():
            self.news = getattr(self, "news", 0) + 1
            if self.news == 1:
                GLib.timeout_add_seconds(2, self.say_it)

    def say_it(self):
        count, self.news = self.news, 0
        if shutil.which("notify-send"):
            subprocess.Popen(["notify-send", "-a", "Mochi Share", "-i", "org.mochi.Share", f"{count} files arrived" if count > 1 else "A file arrived", "It is in Downloads, in Mochi Share."],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return False

    def who(self):
        names = [g["name"] for g in self.share.here()]
        self.here.set_label("Here now: " + ", ".join(names) if names else "Add files, then press Send beside the device. It asks its owner, and takes them one after the other."
                            if self.way == "bluetooth" else "Nobody is here yet. Whoever scans the code sees this list, in the browser. No app needed.")

    def open(self, path=None, uri=None):
        mochi_hypr.in_front()
        try:
            Gio.AppInfo.launch_default_for_uri(uri or Gio.File.new_for_path(path).get_uri(), None)
        except GLib.Error as err:
            self.toast(err.message)

    def show_in_files(self, path):
        mochi_hypr.in_front()
        Gio.bus_get_sync(Gio.BusType.SESSION).call("org.freedesktop.FileManager1", "/org/freedesktop/FileManager1", "org.freedesktop.FileManager1", "ShowItems",
                                                   GLib.Variant("(ass)", ([Gio.File.new_for_path(path).get_uri()], "")), None, 0, -1, None, None)

    # ---- what goes on by itself
    def knock(self):
        """Ask the firewall to let the others in. For a quarter of an hour: so it closes by itself if this program can't do it any more."""
        if not DOOR or not self.share.port:
            return

        def done(result, _error):
            was, self.door_open = self.door_open, 1.0 if result is not None and result.returncode == 0 else -1.0
            if was != self.door_open and self.door_open < 0 or was < 0:
                self.go(self.way)
        ui.background(lambda: subprocess.run(["pkexec", DOOR, "open", str(self.share.port)], capture_output=True, timeout=120), done=done)

    maker = None

    def look(self):
        """At the network. (It can change while the window is open.)"""
        def work():
            st = mochi_net.status()
            return st, mochi_net.network_maker() if st["available"] else None

        def done(result, _error):
            before = (self.addresses(), self.maker and self.maker["ssid"], self.net is None)
            self.net, self.maker = result or ({"devices": [], "primary": None}, None)
            if self.win and before != (self.addresses(), self.maker and self.maker["ssid"], False) and self.way in ("wifi", "own") and not (self.own and self.way == "own"):
                self.go(self.way)
        ui.background(work, done=done)

    count = 0

    def tick(self):
        self.count += 1
        self.who()
        if self.own and self.own.address and self.way == "own" and self.step == 1 and self.own.guests():
            self.to_step(2)                                      # somebody has joined: on to the second code
        if self.count % 3 == 0:
            self.look()
            if self.own and self.own.address and not self.own.alive():
                self.own = None
                self.toast("The network of this PC has ended.")
                self.go(self.way)
        return True

    def awake(self, on):
        """No sleep in the middle of a file."""
        if on and self.held is None:
            self.held = -1
            with contextlib.suppress(GLib.Error, TypeError):
                got, fds = Gio.bus_get_sync(Gio.BusType.SYSTEM).call_with_unix_fd_list_sync(
                    "org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager", "Inhibit",
                    GLib.Variant("(ssss)", ("sleep:idle", "Mochi Share", "Files are on their way", "block")), GLib.VariantType("(h)"), 0, 2000, None, None)
                self.held = fds.get(got.unpack()[0])
        elif not on and self.held is not None:
            if self.held >= 0:
                os.close(self.held)
            self.held = None

    # ---- the end
    def closing(self, _win):
        coming, going = self.share.moves()
        if any(m.state == "moving" and time.time() - m.last < 60 for m in coming + going):
            ui.ask(self.win, "Something is still on its way", "Without this window it can't arrive.", "Close anyway", self.end, danger=True)
            return True
        self.end()
        return False

    def end(self):
        win, self.win = self.win, None
        for source in self.ticks:
            GLib.source_remove(source)
        self.no_more()
        if self.deaf:
            self.deaf()
        if self.stirred:
            GLib.source_remove(self.stirred)
        self.awake(False)
        if self.own:
            self.own.stop()
        port = self.share.port
        self.share.stop()
        if DOOR and port and self.door_open > 0:                 # nobody sees the window any more; the program ends when the door is shut
            self.hold()
            ui.background(lambda: subprocess.run(["pkexec", DOOR, "close", str(port)], capture_output=True, timeout=20), done=lambda *_: self.quit())
            win.destroy()
        else:
            win.destroy()
            self.quit()


def main(argv):
    return MochiShare().run(argv)
