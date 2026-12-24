"""Overview (Super + Tab): every window of this workspace, and all workspaces.

Pictures are fresh stills, taken with grim when the overview opens (live video
would be heavy). Click a window to go to it, drag it onto a workspace to move
it there, type to find one, middle-click or the cross closes it.
"""

import concurrent.futures
import shutil
import subprocess

from gi.repository import Gdk, GLib, GObject, Graphene, Gtk

import mochi_look
from mochi_tiles import tile

from .common import (Edge, Keyboard, Layer, LayerShell, Popup, clear, column, icon_button, label_for, layer_window,
                     row, text)
from .desktop import Frost

THUMB = (200, 124)


def still(window_id, scale):
    """A picture of one window (PNG bytes), or None."""
    if not window_id or not shutil.which("grim"):
        return None
    try:
        res = subprocess.run(["grim", "-T", str(window_id), "-s", f"{scale:.3f}", "-l", "0", "-"],
                             capture_output=True, timeout=4)
    except (OSError, subprocess.SubprocessError):
        return None
    return res.stdout if res.returncode == 0 and res.stdout else None


class Still(Gtk.Widget):
    """A picture in a frame of a fixed size. What doesn't fit is cut at the right and
    the bottom, so the start of a window's text stays visible (centred: on all sides)."""

    __gtype_name__ = "MochiStill"

    def __init__(self, wide, high, centred=False):
        super().__init__(overflow=Gtk.Overflow.HIDDEN)
        self.wide, self.high, self.centred = wide, high, centred
        self.picture = None

    def do_measure(self, orientation, _for_size):
        n = self.wide if orientation == Gtk.Orientation.HORIZONTAL else self.high
        return n, n, -1, -1

    def set_paintable(self, picture):
        self.picture = picture
        self.queue_draw()

    def do_snapshot(self, s):
        p, w, h = self.picture, self.get_width(), self.get_height()
        if p is None or not p.get_intrinsic_width() or not p.get_intrinsic_height():
            return
        f = max(w / p.get_intrinsic_width(), h / p.get_intrinsic_height())
        pw, ph = p.get_intrinsic_width() * f, p.get_intrinsic_height() * f
        if self.centred:
            s.translate(Graphene.Point().init((w - pw) / 2, (h - ph) / 2))
        p.snapshot(s, pw, ph)


class Overview(Popup):
    name = "overview"
    namespace = "mochi-overview"

    def __init__(self, shell):
        super().__init__(shell)
        self.cards = []
        self.pictures = {}
        self.pool = None

    def _ensure(self):
        if self.win is not None:
            return
        self.win = layer_window(self.shell.app, self.namespace, Layer.OVERLAY,
                                [Edge.TOP, Edge.BOTTOM, Edge.LEFT, Edge.RIGHT], exclusive=-1, keyboard=Keyboard.EXCLUSIVE)
        self.spaces = row(spacing=18, halign=Gtk.Align.CENTER, margin_top=34)
        self.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=False, halign=Gtk.Align.CENTER,
                                valign=Gtk.Align.CENTER, column_spacing=30, row_spacing=26, vexpand=True)
        self.hint = text("", ("overview-text",), xalign=.5, margin_bottom=56)
        self.search = Gtk.Label()
        self.search.add_css_class("overview-search")
        self.search.set_visible(False)
        self.content = column(self.spaces, self.search, self.flow, self.hint, css=("overview",), spacing=16)
        # Behind it all: the soft wallpaper, where Hyprland isn't asked to soften the whole screen.
        self.frost = Frost(None)
        layers = Gtk.Overlay(child=self.frost)
        layers.add_overlay(self.content)
        click = Gtk.GestureClick()
        click.connect("released", lambda *_: self.close())
        self.content.add_controller(click)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.win.add_controller(keys)
        self.win.set_child(layers)

    def open(self, monitor=None):
        if not self.shell.full:
            self.shell.say("The overview needs the full desktop", "Safe graphics shows windows one at a time.")
            return
        self._ensure()
        self.shell.close_popups(except_=self)
        self.monitor = monitor or self.shell.monitor_now()
        LayerShell.set_monitor(self.win, self.monitor)
        self.query = ""
        t, desk = self.shell.theme, self.shell.desk_on(self.monitor)
        self.frost.show(desk.picture if desk and t.blur_on and not mochi_look.live_overview(t) else None)
        self.fill(self.shell.hub.get("windows") or {})
        self.win.present()

    def origin_px(self):
        return 0, 0                     # it covers the screen

    def close(self):
        if self.visible:
            self.win.set_visible(False)
            self.frost.show(None)
            self.pictures = {}
            clear(self.flow)
            clear(self.spaces)
            self.cards = []
            self.shell.tidy()

    # ---- contents
    def fill(self, st):
        clear(self.flow)
        clear(self.spaces)
        self.cards = []
        self.search.set_visible(bool(self.query))
        self.search.set_label(self.query)
        name = self.monitor.get_connector() or ""
        screens = st.get("monitors") or []
        self.active = next((m["workspace"] for m in screens if m["name"] == name), st.get("active_ws", 1))
        clients = st.get("clients", [])
        here = [c for c in clients if (c["workspace"] == self.active or c["minimised"])]
        if self.query:
            words = self.query.casefold()
            here = [c for c in clients if words in (c["title"] + " " + self._name(c)).casefold()]
        here.sort(key=lambda c: (c["minimised"], c["focus"]))
        wide, high = self.screen()
        cols, w, h = self._layout(len(here), wide, high)
        self.flow.set_max_children_per_line(cols)
        self.flow.set_min_children_per_line(max(1, min(cols, len(here))))
        for c in here:
            self.flow.append(self._card(c, w, h))
        top = max([4, self.active] + [s["id"] for s in st.get("workspaces", [])])
        for n in range(1, min(top, 9) + 1):
            self.spaces.append(self._space(n, [c for c in clients if c["workspace"] == n]))
        if top < 10:
            plus = icon_button("plus", "New workspace", lambda: self.go(top + 1), ("space-new",), line=True, size=18)
            self.drop_target(plus, top + 1)
            self.spaces.append(plus)
        self.hint.set_label("Drag a window onto a workspace to move it. Type to find a window." if here else
                            ("No window matches." if self.query else "No windows here yet. Super + Space opens apps."))
        self.shoot(clients, w)
        if self.cards:
            self.cards[0]["box"].grab_focus()

    def _name(self, c):
        app = self.shell.app_for_class(c["class"])
        return app["name"] if app else c["class"]

    @staticmethod
    def _layout(count, wide, high):
        """(columns, card width, card height) that fill the space without crowding."""
        room_w, room_h = wide - 220, high - 34 - THUMB[1] - 190
        best = (1, 300, 200)
        for cols in range(1, max(2, count + 1)):
            rows = -(-count // cols) if count else 1
            w = min(560, (room_w - 30 * (cols - 1)) / cols)
            h = min(w * .685, (room_h - 26 * (rows - 1)) / rows)
            w = min(w, h / .685)
            if w > best[1] or cols == 1:
                best = (cols, w, h)
        return best[0], max(180, round(best[1])), max(124, round(best[2]))

    def _card(self, c, w, h):
        app = self.shell.app_for_class(c["class"])
        custom = self.shell.prefs["icon_custom"]
        small = tile(22, app=app or {"id": "", "icon": None}, custom=custom, own=self.shell.theme.icons == "theme")
        title = text(c["title"] or self._name(c), ("strong",), hexpand=True)
        cross = icon_button("x", f"Close {c['title'] or self._name(c)}",
                            lambda: self.shut(c["address"]), ("bare",), line=True)
        away = text("Minimised", ("small", "dim")) if c["minimised"] else None
        head = row(*(x for x in (small, title, away, cross) if x), spacing=9, margin_start=14, margin_end=8)
        head.set_size_request(-1, 38)
        picture = Still(w, h - 38)
        stack = Gtk.Overlay(child=picture)
        big = tile(64, app=app or {"id": "", "icon": None}, custom=custom, own=self.shell.theme.icons == "theme")
        stack.add_overlay(big)
        box = column(head, stack, css=("glass", "menu", "window-card", "focus-ring"), focusable=True,
                     overflow=Gtk.Overflow.HIDDEN)
        box.set_size_request(w, h)
        label_for(box, f"{self._name(c)}: {c['title']}" + (", minimised" if c["minimised"] else ""), tip=False)
        click = Gtk.GestureClick()

        def pressed(gesture, *_):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.pick(c)
        click.connect("released", pressed)
        box.add_controller(click)
        middle = Gtk.GestureClick(button=2)
        middle.connect("pressed", lambda *_: self.shut(c["address"]))
        box.add_controller(middle)
        drag = Gtk.DragSource(actions=Gdk.DragAction.MOVE)
        drag.connect("prepare", lambda *_: Gdk.ContentProvider.new_for_value(c["address"]))
        drag.connect("drag-begin", lambda d, _drag: d.set_icon(Gtk.WidgetPaintable.new(big), 32, 32))
        box.add_controller(drag)
        self.cards.append({"box": box, "client": c, "picture": picture, "big": big})
        return box

    def _space(self, n, clients):
        prefs = self.shell.prefs
        name = prefs["workspace_names"].get(str(n)) or (f"{self._name(clients[0])}" if len(clients) == 1 else
                                                        f"Workspace {n}" if clients or n == self.active else "Empty")
        area = self.monitor.get_geometry()
        scale = THUMB[0] / area.width
        desk = self.shell.desk_on(self.monitor)
        back = Still(*THUMB, centred=True)
        if desk and desk.picture.now:
            back.set_paintable(desk.picture.now[0])
        fixed = Gtk.Fixed(overflow=Gtk.Overflow.HIDDEN)
        fixed.set_size_request(*THUMB)
        origin = next((m for m in (self.shell.hub.get("windows") or {}).get("monitors", [])
                       if m["name"] == (self.monitor.get_connector() or "")), {"x": 0, "y": 0})
        spots = {}
        for c in sorted(clients, key=lambda c: -c["focus"]):
            x, y, w, h = c["rect"]
            mini = Still(max(8, round(w * scale)), max(8, round(h * scale)))
            mini.add_css_class("mini-window")
            fixed.put(mini, (x - origin["x"]) * scale, (y - origin["y"]) * scale)
            spots[c["address"]] = mini
        self.pictures.setdefault("mini", {}).update(spots)
        over = Gtk.Overlay(child=back, overflow=Gtk.Overflow.HIDDEN)
        over.add_overlay(fixed)
        over.add_css_class("space")
        if n == self.active:
            over.add_css_class("on")
        btn = Gtk.Button(child=column(over, text(name, ("overview-text", "strong"), xalign=.5), spacing=8))
        label_for(btn, f"Workspace {n}, {len(clients)} window{'s' if len(clients) != 1 else ''}", tip=False)
        btn.connect("clicked", lambda *_: self.go(n))
        self.drop_target(btn, n)
        return btn

    def drop_target(self, widget, n):
        target = Gtk.DropTarget.new(GObject.TYPE_STRING, Gdk.DragAction.MOVE)
        target.connect("enter", lambda t, *_: t.get_widget().add_css_class("drop") or Gdk.DragAction.MOVE)
        target.connect("leave", lambda t: t.get_widget().remove_css_class("drop"))

        def dropped(t, address, _x, _y):
            t.get_widget().remove_css_class("drop")
            self.shell.window("send_to_workspace", address, n)
            GLib.timeout_add(260, self.refresh)
            return True
        target.connect("drop", dropped)
        widget.add_controller(target)

    # ---- pictures
    def shoot(self, clients, wide):
        """Fresh stills, a few at a time, shown as they arrive."""
        scale = self.monitor.get_scale()
        if self.pool is None:
            self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=3, thread_name_prefix="stills")
        for c in clients:
            factor = min(1.0, max(.15, wide * scale / max(1, c["rect"][2])))
            self.pool.submit(self._shoot_one, c, factor)

    def _shoot_one(self, c, factor):
        data = still(c["id"], factor)
        if data:
            GLib.idle_add(lambda: self._show_still(c["address"], data) and False)

    def _show_still(self, address, data):
        if not self.visible:
            return
        try:
            texture = Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
        except GLib.Error:
            return
        for card in self.cards:
            if card["client"]["address"] == address:
                card["picture"].set_paintable(texture)
                card["big"].set_visible(False)
        mini = self.pictures.get("mini", {}).get(address)
        if mini is not None:
            mini.set_paintable(texture)

    # ---- doing things
    def refresh(self):
        if self.visible:
            self.shell.sources.windows()

    def on_windows(self, st):
        """The shell passes every change on while the overview is open."""
        if self.visible:
            self.fill(st)

    def pick(self, client):
        self.close()
        self.shell.show_window(client)

    def go(self, n):
        self.close()
        self.shell.go_workspace(n)

    def shut(self, address):
        self.shell.window("close_window", address)

    def on_key(self, keyval):
        focus = self.win.get_focus()
        index = next((i for i, c in enumerate(self.cards) if c["box"] is focus), -1)
        cols = max(1, self.flow.get_max_children_per_line())
        step = {Gdk.KEY_Left: -1, Gdk.KEY_Right: 1, Gdk.KEY_Up: -cols, Gdk.KEY_Down: cols}.get(keyval)
        if step and self.cards:
            self.cards[max(0, min(len(self.cards) - 1, index + step))]["box"].grab_focus()
            return True
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter, Gdk.KEY_space) and index >= 0 and \
                (keyval != Gdk.KEY_space or not self.query):
            self.pick(self.cards[index]["client"])
            return True
        if keyval == Gdk.KEY_Delete and index >= 0:
            self.shut(self.cards[index]["client"]["address"])
            return True
        if keyval == Gdk.KEY_BackSpace:
            self.query = self.query[:-1]
        else:
            char = Gdk.keyval_to_unicode(keyval)
            if not char or not chr(char).isprintable():
                return False
            self.query += chr(char)
        self.fill(self.shell.hub.get("windows") or {})
        return True

    def on_escape(self):
        if self.query:
            self.query = ""
            self.fill(self.shell.hub.get("windows") or {})
            return True
        return False
