"""Notifications: the list (Super + N), and the cards that slide in.

mako stays the one notification service: it receives, times out, keeps the
history and holds Do Not Disturb. While this shell runs, mako's own popups are
switched off with a mako mode and the shell draws them instead, so they match
the glass, stack and slide. If the shell stops, mako draws them again.
Dismissing, actions and "Clear all" go back to mako.
"""

import datetime
import os
import re

from gi.repository import Gdk, Gio, GLib, Graphene, Gsk, Gtk, Pango

import mochi_notify
from mochi_tiles import tile

from . import services
from .common import (SHADOW, Edge, Layer, LayerShell, Popup, Room, ago, button, clear, column, context_menu, icon_button,
                     input_area, label_for, layer_window, row, text)
from .ease import LEAVE, SETTLE, Tween
from .symbol import Symbol

WIDE = 336
SHOWN = 4               # cards on screen at once
GAP = 10                # between two cards


# A message can name a picture from the common list of icon names, or come from one of Mochi's own commands.
ABOUT = (("battery", "battery"), ("bluetooth", "bluetooth"), ("printer", "printer"), ("lock", "lock"), ("clipboard", "clipboard"),
         ("record|recorder|recording", "recording"), ("audio|volume|sound", "sound"), ("network|wireless", "network"),
         ("drive|removable", "usb"), ("updates?", "updates"), ("ai boost", "boost"), ("warning|error", "warning"), ("information", "info"))


def about(note):
    """What a message is about, as the name of a tile: "battery" for one that names "battery-low", or None. Whole words count:
    an alarm clock isn't a lock."""
    name = f"{note['icon']} {note['app']} {note['summary'] if note['app'].lower().startswith('mochi') else ''}".lower()
    return next((tile for words, tile in ABOUT if re.search(rf"\b({words})\b", name)), None)


def picture(shell, note, size=38):
    """The tile of the app that sent it, the picture it came with, or a tile for what it is about."""
    app = shell.app_for_note(note)
    custom, name = shell.prefs["icon_custom"], note["icon"] or ""
    if name.startswith("file:"):
        name = Gio.File.new_for_uri(name).get_path() or ""
    if app:
        return tile(size, app=app, custom=custom, own=shell.theme.icons == "theme")
    if "screenshot" in name.lower() or note["summary"].startswith("Screenshot"):
        return tile(size, key="screenshot", custom=custom)
    if os.path.isfile(name) and Gio.content_type_guess(name, None)[0].startswith("image/"):
        img = Gtk.Image.new_from_gicon(Gio.FileIcon.new(Gio.File.new_for_path(name)))
        img.set_pixel_size(size)
        return img
    key = about(note)
    if key:
        return tile(size, key=key, custom=custom)
    if name and not name.startswith("/"):
        sender = next((a for a in shell.apps if a["icon"] and a["icon"].to_string() == name), None)
        if sender:
            return tile(size, app=sender, custom=custom, own=shell.theme.icons == "theme")
        if Gtk.IconTheme.get_for_display(Gdk.Display.get_default()).has_icon(name) and not name.endswith("-symbolic"):
            return tile(size, app={"id": "", "icon": Gio.ThemedIcon.new(name)})
    return tile(size, key="hand" if note["app"].lower().startswith("mochi") else "bell", custom=custom)


def card(shell, note, when, on_dismiss, on_action, lines=3):
    """One notification: icon, title, text, time, close, and the app's own buttons."""
    name = text(note["summary"] or note["app"] or "Notification", ("name",), hexpand=True, lines=2)
    top = row(name, spacing=6)
    if note.get("count", 1) > 1:
        many = Gtk.Label(label=str(note["count"]), valign=Gtk.Align.CENTER)
        many.add_css_class("count")
        label_for(many, f"{note['count']} like this")
        top.append(many)
    if when:
        at = text(when, ("small", "dim"), valign=Gtk.Align.START, margin_top=1)
        at.set_ellipsize(Pango.EllipsizeMode.NONE)       # in a long list the title took its room, and "now" became "n…"
        top.append(at)
    close = icon_button("x", f"Dismiss: {note['summary']}", on_dismiss, ("bare",))
    close.set_valign(Gtk.Align.START)
    words = column(top, hexpand=True, spacing=1, valign=Gtk.Align.CENTER)
    if note["body"]:
        body = Gtk.Label(label=note["body"], xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR, lines=lines,
                         ellipsize=Pango.EllipsizeMode.END, max_width_chars=30)
        body.add_css_class("body")
        body.add_css_class("dim")
        words.append(body)
    buttons = [(k, v) for k, v in note["actions"].items() if k != "default"]
    if buttons and note["on_screen"]:
        line = row(spacing=6, margin_top=8)
        for key, title in buttons[:3]:
            b = Gtk.Button(child=text(title, chars=14))
            b.add_css_class("chip")
            b.connect("clicked", lambda *_a, k=key: on_action(k))
            line.append(b)
        words.append(line)
    img = picture(shell, note)
    img.set_valign(Gtk.Align.START)
    box = row(row(img, words, spacing=12), close, spacing=8, css=("note", "card"))
    if note["urgency"] == "critical":
        name.set_label("Important: " + name.get_label())
    tip = f"{note['app']}: {note['summary']}" if note["app"] else note["summary"]
    box.update_property([Gtk.AccessibleProperty.LABEL], [tip])
    if "default" in note["actions"] and note["on_screen"]:
        click = Gtk.GestureClick()
        click.connect("released", lambda *_: on_action("default"))
        box.add_controller(click)
    more = Gtk.GestureClick(button=3)
    more.connect("pressed", lambda g, _n, x, y: _menu(shell, g.get_widget(), note, x, y))
    box.add_controller(more)
    return box


def _menu(shell, box, note, x, y):
    app = note["app"]
    quiet = app in shell.prefs["quiet_apps"]
    others = [a for a in shell.prefs["quiet_apps"] if a != app]
    context_menu(box, [[(f"Show popups from {app}" if quiet else f"Keep {app} quiet",
                         (lambda: shell.set_prefs(quiet_apps=others if quiet else others + [app])) if app else None)],
                       [("Notification settings…", lambda: (shell.close_popups(),
                                                            shell.open_settings("notifications")))]],
                 x, y, Gtk.PositionType.BOTTOM)


class NotesPanel:
    """The list of notifications; used on its own and under Quick Settings."""

    def __init__(self, shell, popup, limit=None):
        self.shell, self.popup, self.limit = shell, popup, limit
        self.bell = Symbol(shell, "bell")
        self.quiet = button(self.bell, "Do Not Disturb", self.toggle_quiet, ("round", "tiny"))
        self.quiet.set_valign(Gtk.Align.CENTER)
        self.clear_btn = Gtk.Button(child=Gtk.Label(label="Clear all"))
        self.clear_btn.add_css_class("chip")
        self.clear_btn.connect("clicked", lambda *_: self.clear_all())
        head = row(text("Notifications", ("title",), hexpand=True, margin_start=6), self.quiet, self.clear_btn, spacing=8)
        self.list = column(spacing=8)
        self.scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True)
        self.scroller.set_child(self.list)
        self.box = column(head, self.scroller, spacing=12, css=("glass", "notes"))
        self.box.set_size_request(WIDE, -1)

    def max_height(self, px):
        self.scroller.set_max_content_height(max(60, int(px)))

    def render(self, st):
        clear(self.list)
        available = st.get("available")
        self.quiet.set_sensitive(bool(available))
        self.bell.show("bell-slash" if st.get("dnd") or not available else "bell")
        (self.quiet.add_css_class if st.get("dnd") else self.quiet.remove_css_class)("on")
        label_for(self.quiet, "Do Not Disturb is on" if st.get("dnd") else "Do Not Disturb")
        if not available:
            note = Gtk.Label(label=st.get("error") or "The notification service (mako) isn't running.", wrap=True, xalign=0, max_width_chars=10)
            note.add_css_class("error")
            self.list.append(note)
            self.clear_btn.set_sensitive(False)
            return
        groups = mochi_notify.group(st.get("items", []))
        self.clear_btn.set_sensitive(bool(groups))
        if not groups:
            self.list.append(column(text("Nothing new", ("strong",), xalign=.5),
                                    text("Notifications you get show up here.", ("small", "dim"), xalign=.5),
                                    spacing=2, margin_top=14, margin_bottom=18))
        now = datetime.datetime.now()
        for g in groups[:self.limit or 40]:
            self.list.append(card(self.shell, g, ago(g.get("time"), now),
                                  lambda g=g: self.dismiss(g), lambda key, g=g: self.invoke(g["id"], key)))
        rest = len(groups) - (self.limit or 40)
        if rest > 0:
            more = Gtk.Button(child=Gtk.Label(label=f"{rest} more"), halign=Gtk.Align.CENTER)
            more.add_css_class("chip")
            more.connect("clicked", lambda *_: self.shell.notes.open(self.popup.monitor))
            self.list.append(more)

    def toggle_quiet(self):
        on = not (self.shell.hub.get("notes") or {}).get("dnd")
        services.run_bg(mochi_notify.set_dnd, on, done=lambda *_: self.shell.sources.notes())

    def dismiss(self, g):
        self.shell.dismiss_notes(g["ids"], g["on_screen"])

    def invoke(self, nid, key):
        services.run_bg(mochi_notify.invoke, nid, key, done=lambda *_: self.shell.sources.notes())
        self.popup.close()

    def clear_all(self):
        items = (self.shell.hub.get("notes") or {}).get("items", [])
        ids = [n["id"] for n in items]

        def work():
            if any(n["on_screen"] for n in items):
                mochi_notify.dismiss_all()
        services.run_bg(work, done=lambda *_: self.shell.sources.hide_notifications(ids))


class Notes(Popup):
    """Super + N, or the bell."""

    name = "notifications"
    namespace = "mochi-notes"
    origin = (0.9, 0.0)

    def build(self):
        self.panel = NotesPanel(self.shell, self)
        self.shell.hub.on("notes", self.on_notes)
        return self.panel.box

    def before_open(self):
        _, high = self.screen()
        self.panel.max_height(high - self.top - 150)
        self.panel.render(self.shell.hub.get("notes") or {})
        self.shell.sources.notes()

    def most(self):
        wide, high = self.natural()
        return wide, high + 110

    def after_open(self):
        self.win.set_focus(None)
        # Everything in the list now counts as seen: the bar's badge clears.
        items = (self.shell.hub.get("notes") or {}).get("items", [])
        if items:
            self.shell.notes_seen_upto = max(self.shell.notes_seen_upto, max(n["id"] for n in items))
            self.shell.hub.set("notes", self.shell.hub.get("notes"))

    def on_notes(self, st):
        if self.visible:
            self.panel.render(st)


class Place(Gtk.Widget):
    """A card's place in the stack, and its way there: the place opens, the cards below glide aside, and the card comes in
    from the right, whole all the time. (A Gtk.Revealer cuts what it shows while it moves: a card without its round corners,
    its shadow with hard edges. And a movement from the stylesheet begins again whenever something about the card's style
    changes: every card that was there blinked when another one came.)"""

    __gtype_name__ = "MochiPlace"

    def __init__(self, card, far):
        super().__init__()
        self.card, self.far = card, far
        self.open, self.here = Tween(0.0), Tween(0.0)       # how much of the place there is, how much the card is there
        self.size = 0.0
        self.waiting = {}             # movements that begin with the next picture: a busy PC would skip their first part
        self.ticking = 0
        card.set_parent(self)

    def go(self, **ways):
        """open or here = (to, milliseconds, curve); 0 milliseconds: at once."""
        for name, (to, millis, _curve) in list(ways.items()):
            if not millis:
                getattr(self, name).set(to)
                del ways[name]
        self.waiting.update(ways)
        self._show(GLib.get_monotonic_time())
        if self.waiting and not self.ticking:
            self.ticking = self.add_tick_callback(self._tick)

    def _show(self, now):
        self.card.set_opacity(self.here.at(now))
        size = self.open.at(now)
        if size != self.size:
            self.size = size
            self.queue_resize()
        else:
            self.queue_allocate()

    def _tick(self, *_):
        now = GLib.get_monotonic_time()
        for name, (to, millis, curve) in self.waiting.items():
            getattr(self, name).go(to, millis, now, curve)
        self.waiting = {}
        self._show(now)
        if self.open.busy(now) or self.here.busy(now):
            return GLib.SOURCE_CONTINUE
        self.ticking = 0
        return GLib.SOURCE_REMOVE

    def do_measure(self, orientation, for_size):
        least, wish, _, _ = self.card.measure(orientation, for_size)
        if orientation == Gtk.Orientation.VERTICAL:
            least = wish = round(wish * self.size)
        return least, wish, -1, -1

    def do_size_allocate(self, width, _height, _baseline):
        high, way = self.card.measure(Gtk.Orientation.VERTICAL, width)[1], None
        away = 1 - self.here.at(GLib.get_monotonic_time())
        if away > 0:
            smaller = .03 * away                  # around its middle
            at = Graphene.Point().init(self.far * away + width * smaller / 2, high * smaller / 2)
            way = Gsk.Transform.new().translate(at).scale(1 - smaller, 1 - smaller)
        self.card.allocate(width, high, -1, way)

    def let_go(self):
        """The card is gone, perhaps before its movement ended (the clock can start late): what still waits for the next
        picture would wait forever, and hold the card."""
        if self.ticking:
            self.remove_tick_callback(self.ticking)
            self.ticking = 0
        self.card.unparent()


class Toasts:
    """Cards that slide in from the right, wait, and slide out."""

    def __init__(self, shell):
        self.shell = shell
        self.win = None
        self.cards = {}              # id -> {"box", "note", "source", "leaving"}
        self.upto = None             # newest id already handled
        shell.hub.on("notes", self.on_notes)

    def _ensure(self):
        if self.win is not None:
            return
        self.win = layer_window(self.shell.app, "mochi-toasts", Layer.TOP, [Edge.TOP, Edge.RIGHT], exclusive=-1)
        self.win.set_resizable(False)
        self.stack = column(spacing=0)
        for edge, px in zip(("top", "end", "bottom", "start"), SHADOW):
            getattr(self.stack, f"set_margin_{edge}")(px)
        self.stack.set_size_request(WIDE, -1)
        self.fitting = 0
        self.room = Room(self.stack, self._moved)
        self.win.set_child(self.room)

    def on_notes(self, st):
        if not st.get("available"):
            return
        live = {n["id"]: n for n in st.get("items", []) if n["on_screen"]}
        if self.upto is None:                 # what was there before the shell started isn't news
            self.upto = max(live, default=0)
        new = sorted(i for i in live if i > self.upto)
        self.upto = max([self.upto, *live])
        for nid in list(self.cards):
            if nid not in live:
                self.leave(nid)
        for nid in new:
            note = live[nid]
            critical = note["urgency"] == "critical"
            quiet = st.get("dnd") or note["app"] in self.shell.prefs["quiet_apps"]
            if not critical and (quiet or self.shell.right_side_busy()):
                continue                      # it waits in the list, and the bell counts it
            self.show(note)

    def show(self, note):
        self._ensure()
        nid = note["id"]
        critical = note["urgency"] == "critical"
        inner = card(self.shell, note, None, lambda: self.shell.dismiss_notes([nid], True),
                     lambda key: self.invoke(nid, key))
        inner.remove_css_class("card")
        inner.add_css_class("toast")
        inner.add_css_class("glass")
        inner.add_css_class("notes")
        monitor = self.shell.monitor_now()
        below = self.shell.below(monitor, (monitor.get_geometry().width - 14 - WIDE, self.shell.prefs["bar_height"] + 10, WIDE, 120))
        if below:
            inner.add_css_class(below)
        inner.set_margin_bottom(GAP)
        time = self.shell.time if self.shell.moves("notifications") else lambda *_: 0
        room = Place(inner, 60 * self.shell.theme.motion["strength"])
        room.go(open=(1.0, time(260, "notifications"), SETTLE), here=(1.0, time(380, "notifications"), SETTLE))
        self.stack.prepend(room)
        hover = Gtk.EventControllerMotion()
        hover.connect("enter", lambda *_: self.wait(nid, None))
        hover.connect("leave", lambda *_: self.wait(nid, 2500))
        inner.add_controller(hover)
        self.cards[nid] = {"room": room, "box": inner, "note": note, "source": 0, "leaving": False}
        self._make_room()
        LayerShell.set_layer(self.win, Layer.OVERLAY if critical else Layer.TOP)
        LayerShell.set_monitor(self.win, monitor)
        LayerShell.set_margin(self.win, Edge.TOP, self.shell.prefs["bar_height"] + 10 - SHADOW[0])
        LayerShell.set_margin(self.win, Edge.RIGHT, 14 - SHADOW[1])
        self.win.present()
        if not critical:
            self.wait(nid, 5000)
        waiting = [i for i in sorted(self.cards) if not self.cards[i]["leaving"]]
        for extra in waiting[:-SHOWN]:
            self.leave(extra)

    def put_away(self):
        """A panel opens in the same corner."""
        for nid in list(self.cards):
            self.leave(nid)

    def wait(self, nid, millis):
        """Leave after a while; None: stay (the pointer is on it)."""
        c = self.cards.get(nid)
        if c is None:
            return
        if c["source"]:
            GLib.source_remove(c["source"])
            c["source"] = 0
        if millis and c["note"]["urgency"] != "critical":
            def fire():
                c["source"] = 0
                self.leave(nid)
                return False
            c["source"] = GLib.timeout_add(millis, fire)

    def leave(self, nid):
        c = self.cards.get(nid)
        if c is None or c["leaving"]:
            return
        c["leaving"] = True
        if c["source"]:
            GLib.source_remove(c["source"])
            c["source"] = 0
        out, close = self.shell.time(220, "notifications"), self.shell.time(260, "notifications")
        c["room"].go(here=(0.0, out, LEAVE))

        def fold():
            c["room"].go(open=(0.0, close, SETTLE))
            GLib.timeout_add(close + 20, gone)
            return False

        def gone():
            self.cards.pop(nid, None)
            self.stack.remove(c["room"])
            c["room"].let_go()
            if not self.cards:
                self.win.set_visible(False)
                self.shell.tidy()
            else:
                self._make_room()
            return False
        GLib.timeout_add(max(1, out - 40), fold)

    def invoke(self, nid, key):
        services.run_bg(mochi_notify.invoke, nid, key, done=lambda *_: self.shell.sources.notes())
        self.leave(nid)

    def _make_room(self):
        """The surface is as high as all cards together, folded or not: a new size for every picture of the
        unfolding would mean new picture memory each time."""
        high = SHADOW[0] + SHADOW[2] + sum(c["box"].measure(Gtk.Orientation.VERTICAL, WIDE)[1] for c in self.cards.values())
        self.room.set(WIDE + SHADOW[1] + SHADOW[3], high, (1, 0))
        self.win.set_default_size(*self.room.size)

    def _moved(self):
        """The cards' places change while they unfold, however long that takes on this PC."""
        if not self.fitting:
            self.fitting = GLib.idle_add(self._input)

    def _rects(self):
        """The cards' places. Their room is measured: the card itself still slides into it."""
        rects = []
        for c in self.cards.values():
            ok, room = c["room"].compute_bounds(self.win)
            if ok and room.get_height() > GAP:
                rects.append((room.get_x(), room.get_y(), room.get_width(), room.get_height() - GAP))
        return rects

    def spots(self, monitor):
        """Where the cards are on this screen (x, y, w, h)."""
        if self.win is None or not self.win.get_visible() or LayerShell.get_monitor(self.win) not in (None, monitor):
            return []
        left, top = self.origin_px(monitor)
        return [(left + x, top + y, w, h) for x, y, w, h in self._rects()]

    def origin_px(self, monitor):
        """Where the window (cards and shadow) starts on its screen."""
        return monitor.get_geometry().width - self.win.get_width() - (14 - SHADOW[1]), self.shell.prefs["bar_height"] + 10 - SHADOW[0]

    def _input(self):
        """Only the cards take clicks; the space around them doesn't."""
        self.fitting = 0
        rects = self._rects()
        if rects:
            input_area(self.win, rects)
        return False
