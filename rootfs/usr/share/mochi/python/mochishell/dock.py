"""The dock: launcher, pinned apps, other running apps, Trash, on one piece of glass.

Icons grow under the pointer (the one you point at stays where it is, its
neighbours make room), lift once when an app starts, and can be dragged into
another order or off the dock. The marks under them come from Hyprland's real
window list: a dot for running, a bar for the app you are using.

Click: start the app; go to it; bring its minimised window back; go to its next
window; or minimise its only one. Right-click: its windows, its own actions, keep
or remove, quit.
"""

import math

from gi.repository import Gdk, Gio, GLib, Graphene, Gsk, Gtk

import mochi_apps
from mochi_theme import ms
from mochi_tiles import tile

from .common import Edge, Keyboard, Layer, LayerShell, context_menu, forget, input_area, label_for, layer_window
from .desktop import Frost
from .ease import GLIDE, LEAVE, SETTLE, Tween

TRASH = "trash:///"
REACH = 2.4                    # how many icons the magnifying reaches
OUTSIDE = 12                   # from the screen's edge
PAD_END, PAD_TOP, PAD_FOOT = 19, 11, 9
MARK, ACTIVE = 4, 16           # the dot under an app that runs, and how long it gets under the one in use
LINE = 25                      # room the separator takes
SMALLEST = 36
SMALL_SCREEN = 800             # px high: icons are a size smaller than chosen
AGAIN = 400                    # ms: the second half of a double click


class Item:
    """One icon: its button, its running mark, and how it moves."""

    def __init__(self, key, app=None, group=None, pinned=False):
        self.key, self.app, self.group, self.pinned = key, app, group, pinned
        self.button = None
        self.mark = None
        self.shift = Tween(0.0)       # on its way to a new place
        self.grown = Tween(1.0)       # 0 while it appears
        self.long = Tween(0.0)        # its dot: 1 when it is long
        self.lift = 0                 # when it was started (microseconds)
        self.centre = 0.0
        self.scale = 1.0


class Row(Gtk.Widget):
    """Places everything by hand, every frame while something moves."""

    __gtype_name__ = "MochiDockRow"

    def __init__(self, dock):
        super().__init__()
        self.dock = dock
        self.frost = Frost(dock.picture, "dock")
        self.glass = Gtk.Box()
        self.glass.add_css_class("dock-glass")
        self.parts = []
        self.add(self.frost)
        self.add(self.glass)

    def add(self, widget):
        widget.set_parent(self)
        self.parts.append(widget)

    def drop(self, widget):
        if widget in self.parts:
            self.parts.remove(widget)
            widget.unparent()

    def do_get_request_mode(self):
        return Gtk.SizeRequestMode.CONSTANT_SIZE

    def do_measure(self, orientation, _for_size):
        want = self.dock.thickness() if (orientation == Gtk.Orientation.VERTICAL) != self.dock.upright else 100
        return (want, want, -1, -1)

    def do_size_allocate(self, width, height, _baseline):
        self.dock.arrange(width, height)

    def place(self, widget, x, y, w, h, scale=1.0):
        widget.measure(Gtk.Orientation.HORIZONTAL, -1)
        move = Gsk.Transform.new().translate(Graphene.Point().init(x, y))
        if scale != 1.0:
            move = move.scale(scale, scale)
        widget.allocate(max(1, round(w)), max(1, round(h)), -1, move)

    def finish(self):
        for w in self.parts:
            w.unparent()
        self.parts = []


class Dock:
    win = None                            # none yet, and none any more when its screen is gone

    def __init__(self, shell, monitor, picture):
        self.shell = shell
        self.monitor = monitor
        self.picture = picture            # the wallpaper behind the glass
        self.items = []
        self.size = 52
        self.upright = False
        self.pointer = None               # along the dock, while the pointer is over it
        self.level = Tween(0.0)           # how much of the magnifying is on (0-1)
        self.hidden = Tween(0.0)          # 1 = slid away
        self.smooth = None
        self.ticking = 0
        self.ticks = 0                    # how often it has moved something so far: at rest this number stands still
        self.last = 0
        self.hide_source = 0
        self.hovered = None
        self.dragged = None
        self.drag_at = 0.0
        self.menu_open = False
        self.bounds = (0, 0, 1, 1)
        self.trash_monitor = None
        self.trash = None                 # how many things are in it (None: not known)
        self.drawn = None                 # what render() showed the last time
        self.clicked = None, 0, None                     # which icon last, when, and the window that this minimised
        self.tapped = 0                                  # when the button went down, says the mouse (ms)
        self.subs = [("windows", lambda _st: self.render())]
        self._watch_trash()
        self.apply_prefs()
        for key, cb in self.subs:
            shell.hub.on(key, cb)

    # ---- preferences
    @property
    def prefs(self):
        return self.shell.prefs

    @property
    def shown_here(self):
        return self.prefs["dock_every_screen"] or self.shell.is_main(self.monitor)

    def apply_prefs(self):
        position = self.prefs["dock_position"]
        if self.win is None or position != self.position:
            self.position = position
            self.upright = position != "bottom"
            self._make_window()
        self.win.set_visible(self.shown_here)
        self.row.frost.set_visible(self.shell.theme.parts["dock"]["own"])
        self.render()
        self._reserve()
        if self.prefs["dock_autohide"]:
            self._leave()
        else:
            self._slide(0)
        self._input()

    def _make_window(self):
        for item in self.items:
            item.button = item.mark = None
        self.items = []
        if self.win is not None:
            self.row.finish()
            self.win.destroy()
        edges = {"bottom": [Edge.BOTTOM, Edge.LEFT, Edge.RIGHT], "left": [Edge.LEFT, Edge.TOP, Edge.BOTTOM],
                 "right": [Edge.RIGHT, Edge.TOP, Edge.BOTTOM]}[self.position]
        self.win = layer_window(self.shell.app, "mochi-dock", Layer.TOP, edges, monitor=self.monitor)
        self.row = Row(self)
        self.line = Gtk.Box()
        self.line.add_css_class("dock-line")
        self.row.add(self.line)
        self.tip = Gtk.Label()
        self.tip.add_css_class("tip")
        self.tip.set_opacity(0)
        self.tip.set_can_target(False)
        self.row.add(self.tip)
        self.win.set_child(self.row)
        motion = Gtk.EventControllerMotion()
        motion.connect("enter", lambda _c, x, y: self._move(x, y))
        motion.connect("motion", lambda _c, x, y: self._move(x, y))
        motion.connect("leave", lambda *_: self._leave())
        self.row.add_controller(motion)
        beside = Gtk.GestureClick(button=0)
        beside.connect("released", self._beside)
        self.row.add_controller(beside)
        drag = Gtk.GestureDrag()
        drag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        drag.connect("drag-begin", self._drag_begin)
        drag.connect("drag-update", self._drag_update)
        drag.connect("drag-end", self._drag_end)
        self.row.add_controller(drag)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.win.add_controller(keys)
        self.win.connect("map", lambda *_: GLib.idle_add(lambda: self._input() and False))

    # ---- sizes
    def depth(self):
        """From one side of the glass to the other, across the dock."""
        return self.size + PAD_TOP + PAD_FOOT + MARK + 4

    def thickness(self):
        """How thick the surface is: the glass, icons sticking out, the name above."""
        return round(self.depth() + OUTSIDE + self.size * self.magnify() + 60)

    def magnify(self):
        return self.shell.theme.magnify / 100 if not self.upright else 0

    def gap(self):
        return self.prefs["dock_gap"]

    def length(self, size, icons):
        return icons * size + max(0, icons - 1) * self.gap() + LINE + 2 * PAD_END

    def room(self):
        area = self.monitor.get_geometry()
        return (area.height - self.prefs["bar_height"] if self.upright else area.width) - 48

    def _reserve(self):
        """Windows stay clear of the dock, unless it hides."""
        LayerShell.set_exclusive_zone(self.win, 0 if self.prefs["dock_autohide"] or not self.shown_here
                                      else round(self.depth() + OUTSIDE - 2))

    # ---- contents
    def windows_by_app(self):
        st = self.shell.hub.get("windows") or {}
        groups = {}
        active = (st.get("active") or {}).get("address")
        for c in st.get("clients", []) if st.get("available") else []:
            if mochi_apps.asks(c["class"]) and not c["minimised"]:
                continue                     # no app, no icon. (But whoever put it away needs a way back.)
            app = self.shell.app_for(c)
            key = app["id"] if app else "class:" + c["class"]
            group = groups.setdefault(key, {"app": app, "windows": [], "focused": False})
            group["windows"].append(c)
            if c["address"] == active:
                group["focused"] = True
        for g in groups.values():
            g["windows"].sort(key=lambda w: w["focus"])
        return groups

    def wanted(self):
        """(key, app, group, pinned) for every icon, in order."""
        running = self.windows_by_app()
        pinned = [a for a in (self.shell.app_by_id(i) for i in self.prefs["pinned"]) if a]
        ids = {a["id"] for a in pinned}
        out = [("launcher", None, None, False)]
        out += [(a["id"], a, running.get(a["id"]), True) for a in pinned]
        out += [(key, g["app"], g, False) for key, g in running.items()
                if g["app"] is None or g["app"]["id"] not in ids]
        self.over = []
        size = self.prefs["dock_size"]
        if self.monitor.get_geometry().height <= SMALL_SCREEN:
            size = max(SMALLEST, round(size * 44 / 52))      # e.g. 1366 x 768 laptops
        while size > SMALLEST and self.length(size, len(out) + 1) > self.room():
            size -= 1
        while len(out) > 3 and self.length(size, len(out) + 2) > self.room():
            self.over.insert(0, out.pop())
        if self.over:
            out.append(("more", None, None, False))
        out.append(("trash", None, None, False))
        return out, size

    def render(self):
        if self.win is None:
            return
        wanted, size = self.wanted()
        # Windows report every new title: nothing to do unless an icon or a mark changes.
        shows = size, self.trash, self.shell.theme.icons, self.prefs["icon_custom"], self.prefs["dock_dots"], len(self.over), [
            (key, pinned, app and app["name"], self.state(group)) for key, app, group, pinned in wanted]
        if shows == self.drawn and self.items:
            now = {key: (app, group) for key, app, group, _pinned in wanted}
            for item in self.items:                    # their menus name the windows as they are called now
                item.app, item.group = now[item.key]
            return
        self.drawn = shows
        now = GLib.get_monotonic_time()
        old = {i.key: i for i in self.items}
        places = {i.key: i.centre for i in self.items}
        fresh_size, style = size != self.size, (self.shell.theme.icons, repr(self.prefs["icon_custom"]))
        self.size = size
        first = not self.items
        items = []
        for key, app, group, pinned in wanted:
            item = old.pop(key, None)
            if item is None:
                item = Item(key)
                if not first and self.shell.moves("dock"):
                    item.grown.set(0.0)
                    item.grown.go(1.0, ms(self.shell.theme, 300), now, SETTLE)
            item.app, item.group, item.pinned = app, group, pinned
            if item.button is None or fresh_size or getattr(item, "style", None) != style:
                self._draw(item)
                item.style = style
            self._mark(item)
            items.append(item)
        for gone in old.values():
            self._discard(gone)
        self.items = items
        self._centres()
        if self.shell.moves("dock"):
            for item in items:
                if item.key in places and abs(places[item.key] - item.centre) > .5 and item is not self.dragged:
                    item.shift.set(places[item.key] - item.centre)
                    item.shift.go(0.0, ms(self.shell.theme, 300), now, SETTLE)
        if fresh_size:
            self._reserve()
            self.row.queue_resize()
        self._wake()
        GLib.idle_add(lambda: self._input() and False)

    def _draw(self, item):
        self._discard(item)
        custom = self.prefs["icon_custom"]
        if item.key == "trash":
            picture = tile(self.size, key="trash", custom=custom)
        elif item.key in ("launcher", "more"):
            picture = tile(self.size, key=item.key, custom=custom)
        else:
            picture = tile(self.size, app=item.app, custom=custom, own=self.shell.theme.icons == "theme")
        btn = Gtk.Button(child=picture)
        btn.add_css_class("dock-item")
        btn.connect("clicked", lambda *_: self.activate(item))
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", lambda *_: self.menu(item))
        btn.add_controller(click)
        middle = Gtk.GestureClick(button=2)
        middle.connect("pressed", lambda *_: item.app and self.start(item, new=True))
        btn.add_controller(middle)
        item.button = btn
        item.mark = Gtk.Box()
        item.mark.add_css_class("dock-dot")
        self.row.add(btn)
        self.row.add(item.mark)

    def _discard(self, item):
        for w in (item.button, item.mark):
            if w is not None:
                self.row.drop(w)
        item.button = item.mark = None

    def _mark(self, item):
        runs = bool(item.group) and self.prefs["dock_dots"]
        (item.mark.add_css_class if runs else item.mark.remove_css_class)("run")
        long = 1.0 if runs and item.group["focused"] else 0.0
        if long != item.long.end:
            item.long.go(long, ms(self.shell.theme, 260, "dock"), GLib.get_monotonic_time(), SETTLE)
        item.title = self.title(item)
        label_for(item.button, item.title + self.state(item.group), tip=False)

    def title(self, item):
        if item.key == "launcher":
            return "Apps and search"
        if item.key == "more":
            return f"{len(self.over)} more"
        if item.key == "trash":
            count = self.trash
            return "Trash" if count is None else ("Trash, empty" if not count else
                                                  f"Trash, {count} item{'s' if count != 1 else ''}")
        return item.app["name"] if item.app else item.group["windows"][0]["class"]

    @staticmethod
    def state(group):
        if not group:
            return ""
        n = len(group["windows"])
        away = sum(w["minimised"] for w in group["windows"])
        return (f" — running, {n} window{'s' if n != 1 else ''}" + (f", {away} minimised" if away else "")
                + (", focused" if group["focused"] else ""))

    # ---- geometry
    def _centres(self):
        """Every icon's middle along the dock, at rest, from the glass's start."""
        at = PAD_END
        for item in self.items:
            if item.key == "trash":
                at += LINE
                self.line_at = at - self.gap() / 2 - LINE / 2
            item.centre = at + self.size / 2
            at += self.size + self.gap()
        self.rest = at - self.gap() + PAD_END

    def _scales(self, now, start):
        """Icon sizes under the pointer. Returns the pointer along the glass, or None."""
        level = self.level.at(now) * self.magnify()
        at = self.smooth - start if self.smooth is not None else None
        for item in self.items:
            item.scale = item.grown.at(now)
            if level > 0.001 and at is not None and self.dragged is None:
                d = abs(at - item.centre) / (self.size + self.gap())
                if d < REACH:
                    item.scale *= 1 + level * math.cos(d / REACH * math.pi / 2) ** 2
        return at

    def arrange(self, width, height):
        now = GLib.get_monotonic_time()
        along, across = (height, width) if self.upright else (width, height)
        start = (along - self.rest) / 2
        if self.upright:
            start += self.prefs["bar_height"] / 2
        at = self._scales(now, start)
        # Positions with today's sizes, keeping the point under the pointer still.
        spot, places, held = PAD_END, [], None
        for item in self.items:
            if item.key == "trash":
                spot += LINE
            size = self.size * item.scale
            if held is None and at is not None and at <= item.centre + (self.size + self.gap()) / 2:
                held = spot + size / 2 + (at - item.centre) * item.scale - at
            places.append((item, spot, size))
            spot += size + self.gap() * min(1.0, item.grown.at(now))
        total = spot - self.gap() + PAD_END
        if at is None or self.level.at(now) < .001:
            held = (total - self.rest) / 2
        elif held is None:
            held = total - self.rest
        origin = start - held
        away = self.hidden.at(now) * (self.depth() + OUTSIDE + 16)
        base = across - OUTSIDE + away if self.position != "left" else OUTSIDE - away    # outer side of the glass
        depth = self.depth()
        if not self.upright:
            box = (origin, base - depth, total, depth)
        elif self.position == "left":
            box = (base, origin, depth, total)
        else:
            box = (base - depth, origin, depth, total)
        self.bounds = box
        self.row.place(self.row.glass, *box)
        self.row.place(self.row.frost, *box)
        ox, oy = self.origin(width, height)
        self.row.frost.put(ox + box[0], oy + box[1])
        self.line_shift = 0
        for item, spot, size in places:
            along_at = origin + spot + item.shift.at(now)
            if item is self.dragged:
                along_at = self.drag_at - size / 2
            rise = self._lift(item, now)
            long = MARK + (ACTIVE - MARK) * item.long.at(now)
            if not self.upright:
                y = base - PAD_FOOT - MARK - 4 - size - rise
                self.row.place(item.button, along_at, y, self.size, self.size, max(.01, item.scale))
                self.row.place(item.mark, along_at + size / 2 - long / 2, base - PAD_FOOT - MARK + 2, long, MARK)
                item.top = y
            else:
                inside = base + (PAD_FOOT + MARK + 4 if self.position == "left" else -(PAD_FOOT + MARK + 4) - self.size)
                self.row.place(item.button, inside + (rise if self.position == "left" else -rise), along_at,
                               self.size, self.size, max(.01, item.scale))
                x = base + PAD_FOOT - 2 if self.position == "left" else base - PAD_FOOT - 2
                self.row.place(item.mark, x, along_at + size / 2 - long / 2, MARK, long)
                item.top = inside
            item.now = along_at + size / 2
        trash = places[-1] if places else None
        if trash:
            x = origin + trash[1] - LINE / 2 - self.gap() / 2
            if not self.upright:
                self.row.place(self.line, x, base - depth + 20, 1, depth - 40)
            else:
                self.row.place(self.line, base + (18 if self.position == "left" else -depth + 18), x, depth - 36, 1)
        self._place_tip(base, depth)

    def _place_tip(self, base, depth):
        item = self.hovered
        _, w, _, _ = self.tip.measure(Gtk.Orientation.HORIZONTAL, -1)
        _, h, _, _ = self.tip.measure(Gtk.Orientation.VERTICAL, w)
        if item is None or item not in self.items or not hasattr(item, "now"):
            self.row.place(self.tip, 0, 0, w, h)
        elif not self.upright:
            self.row.place(self.tip, item.now - w / 2, item.top - h - 12, w, h)
        else:
            self.row.place(self.tip, base + depth + 10 if self.position == "left" else base - depth - w - 10,
                           item.now - h / 2, w, h)

    def origin(self, width, height):
        """Where this surface starts on its screen: it reaches the lower edge, and the right one unless it is on the left."""
        area = self.monitor.get_geometry()
        return (area.width - width if self.position == "right" else 0), area.height - height

    def _lift(self, item, now):
        """An app that starts: its icon hops 13 px, once."""
        if not item.lift:
            return 0
        length = ms(self.shell.theme, 520, "dock") * 1000
        t = (now - item.lift) / length if length else 1
        if t >= 1:
            item.lift = 0
            return 0
        peak = 13 * self.shell.theme.motion["strength"]
        return peak * (GLIDE(t / .38) if t < .38 else 1 - GLIDE((t - .38) / .62))

    # ---- the frame clock runs only while something moves
    def _wake(self):
        self.row.queue_allocate()
        if not self.ticking:
            self.last = 0
            self.ticking = self.row.add_tick_callback(self._tick)

    def _tick(self, _widget, clock):
        now = GLib.get_monotonic_time()
        step = min(.05, (now - self.last) / 1e6) if self.last else .016
        self.last = now
        self.ticks += 1
        busy = self.level.busy(now) or self.hidden.busy(now) or self.dragged is not None
        if self.pointer is not None and self.smooth is not None:
            # Follow the pointer in about 90 ms: smooth even with a coarse mouse.
            gap = self.pointer - self.smooth
            self.smooth += gap * (1 - math.exp(-step / .028))
            busy = busy or abs(gap) > .3
        busy = busy or any(i.shift.busy(now) or i.grown.busy(now) or i.long.busy(now) or i.lift for i in self.items)
        self.row.queue_allocate()
        if self.pointer is not None or self.hidden.busy(now):
            self._input()
        if busy:
            return GLib.SOURCE_CONTINUE
        self.ticking = 0
        GLib.idle_add(lambda: self._input() and False)
        return GLib.SOURCE_REMOVE

    # ---- the pointer
    def _move(self, x, y):
        at = y if self.upright else x
        now = GLib.get_monotonic_time()
        if self.pointer is None:
            self.smooth = at
            speed = ms(self.shell.theme, 130, "dock")
            self.level.go(1.0, speed, now)
            if self.hide_source:
                GLib.source_remove(self.hide_source)
                self.hide_source = 0
            self._slide(0)
        moved, self.pointer = at != self.pointer, at
        hovered = min(self.items, key=lambda i: abs(getattr(i, "now", 1e9) - at), default=None)
        if hovered is not None and abs(hovered.now - at) > (self.size * hovered.scale + self.gap()) / 2 + 1:
            hovered = None
        if hovered is not self.hovered:
            self.hovered, moved = hovered, True
            if hovered is not None:
                self.tip.set_label(hovered.title)
        self.tip.set_opacity(1 if self.hovered is not None and self.dragged is None and not self.menu_open else 0)
        # GTK says where the pointer is after every layout, also when it rests. Each of these messages used to be a reason for another layout:
        # the dock was drawn all the time while the mouse lay on it.
        if moved:
            self._wake()

    def _beside(self, click, _n, x, y):
        """A click on the glass, not on an icon. Between two big icons it means the one whose name is shown."""
        item, (left, top, wide, high) = self.hovered, self.bounds
        inside = left <= x <= left + wide and top <= y <= top + high
        button = click.get_current_button()
        if item is None or not inside or self.dragged is not None or button not in (1, 3):
            self.shell.close_popups()
        elif button == 1:
            self.activate(item)
        else:
            self.menu(item)

    def _leave(self):
        self.pointer = None
        self.hovered = None
        self.tip.set_opacity(0)
        now = GLib.get_monotonic_time()
        self.level.go(0.0, ms(self.shell.theme, 180, "dock"), now)
        if self.prefs["dock_autohide"] and not self.hide_source:
            def hide():
                self.hide_source = 0
                if self.pointer is None and not self.menu_open and self.dragged is None \
                        and LayerShell.get_keyboard_mode(self.win) == Keyboard.NONE:
                    self._slide(1)
                return False
            self.hide_source = GLib.timeout_add(600, hide)
        self._wake()

    def _slide(self, away):
        if self.hidden.end != away:
            self.hidden.go(away, ms(self.shell.theme, 300, "dock"), GLib.get_monotonic_time(),
                           SETTLE if not away else LEAVE)
            self._wake()

    def _input(self):
        """Clicks land on the glass (and the icons sticking out of it) only."""
        if self.win is None or not self.win.get_visible():
            return False
        x, y, w, h = self.bounds
        area = self.monitor.get_geometry()
        if self.hidden.end:
            edge = {"bottom": (0, self.row.get_height() - 3, area.width, 3), "left": (0, 0, 3, area.height),
                    "right": (self.row.get_width() - 3, 0, 3, area.height)}[self.position]
            input_area(self.win, [edge])
            return False
        out = self.size * self.magnify() if self.pointer is not None else 0
        if not self.upright:
            input_area(self.win, [(x, y - out, w, h + out + OUTSIDE)])
        elif self.position == "left":
            input_area(self.win, [(0, y, x + w, h)])
        else:
            input_area(self.win, [(x, y, w + OUTSIDE, h)])
        return False

    def spot(self):
        """The dock's place on its screen, for the click catcher and for minimising."""
        if self.win is None or not self.shown_here or self.hidden.end:
            return None
        x, y, w, h = self.bounds
        ox, oy = self.origin(self.row.get_width(), self.row.get_height())
        return x + ox, y + oy, w, h

    def landing(self, key):
        """Where a minimised window flies to: the middle of its icon on this screen, how big that is, and the dock's
        side. While the dock is hidden: to the edge of the screen, where the icon would be."""
        known = [i for i in self.items if hasattr(i, "now")]
        item = next((i for i in known if i.key == key), None) or next((i for i in known if i.key == "more"), None)
        ox, oy = self.origin(self.row.get_width(), self.row.get_height())
        x, y, w, h = self.bounds
        size = self.size * (item.scale if item else 1)
        along = item.now if item else (y + h / 2 if self.upright else x + w / 2)
        across = item.top + size / 2 if item else (x + w / 2 if self.upright else y + h / 2)
        area = self.monitor.get_geometry()
        if self.upright:
            return max(0, min(area.width, across + ox)), along + oy, size, self.position
        return along + ox, min(area.height, across + oy), size, self.position

    # ---- dragging: another order, or off the dock
    def _drag_begin(self, gesture, x, y):
        self.tapped = gesture.get_current_event_time()
        at = y if self.upright else x
        item = next((i for i in self.items if abs(getattr(i, "now", 1e9) - at) < self.size * i.scale / 2), None)
        self.grabbed = item if item is not None and item.app and (item.pinned or item.group) else None
        self.grab_from = at

    def _drag_update(self, gesture, dx, dy):
        along, across = (dy, dx) if self.upright else (dx, dy)
        if self.grabbed is None:
            return
        if self.dragged is None:
            if abs(along) < 10 and abs(across) < 14:
                return
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.dragged = self.grabbed
            self.tip.set_opacity(0)
        self.drag_at = self.grab_from + along
        self.off = {"bottom": -across, "left": across, "right": -across}[self.position] > self.size * 1.6
        self.dragged.button.set_opacity(.45 if self.off else 1)
        if not self.off:
            self._reorder()
        self._wake()

    def _reorder(self):
        """Neighbours step aside as soon as the dragged icon passes their middle."""
        pinned = [i for i in self.items if i.pinned and i is not self.dragged]
        spot = sum(1 for i in pinned if getattr(i, "now", 0) < self.drag_at)
        order = [i for i in self.items if i.key == "launcher"] + pinned[:spot] + [self.dragged] + pinned[spot:]
        order += [i for i in self.items if i not in order]
        if order != self.items:
            was = {i.key: i.centre for i in self.items}
            self.items = order
            self._centres()
            now = GLib.get_monotonic_time()
            for i in order:
                if i is not self.dragged and abs(was[i.key] - i.centre) > .5:
                    i.shift.set(was[i.key] - i.centre + i.shift.at(now))
                    i.shift.go(0.0, ms(self.shell.theme, 220, "dock"), now, SETTLE)

    def _drag_end(self, *_):
        item, self.dragged, self.grabbed = self.dragged, None, None
        if item is None:
            return
        item.button.set_opacity(1)
        now = GLib.get_monotonic_time()
        if self.off:
            self.shell.set_pinned(item.app["id"], False)
        else:
            self.drawn = None                          # in whatever order they are now
            item.shift.set(self.drag_at - getattr(item, "now", self.drag_at))
            item.shift.go(0.0, ms(self.shell.theme, 220, "dock"), now, SETTLE)
            order = [i.app["id"] for i in self.items if i.app and (i.pinned or i is item)]
            missing = [a for a in self.prefs["pinned"] if a not in order]     # not installed right now: kept
            self.shell.set_prefs(pinned=order + missing)
        self._wake()

    # ---- keyboard: Super + D moves focus into the dock
    def focus(self):
        LayerShell.set_keyboard_mode(self.win, Keyboard.EXCLUSIVE)
        self._slide(0)
        self._select(self.items[0])

    def _select(self, item):
        item.button.grab_focus()
        self.hovered = item
        self.tip.set_label(item.title)
        self.tip.set_opacity(1)
        self._wake()

    def release(self):
        LayerShell.set_keyboard_mode(self.win, Keyboard.NONE)
        self._leave()

    def _key(self, _ctrl, keyval, _code, _state):
        if keyval == Gdk.KEY_Escape:
            self.release()
            return True
        step = {Gdk.KEY_Left: -1, Gdk.KEY_Up: -1, Gdk.KEY_Right: 1, Gdk.KEY_Down: 1}.get(keyval)
        if step:
            focus = self.win.get_focus()
            index = next((n for n, i in enumerate(self.items) if i.button is focus), 0)
            self._select(self.items[(index + step) % len(self.items)])
            return True
        if keyval == Gdk.KEY_Menu:
            focus = self.win.get_focus()
            item = next((i for i in self.items if i.button is focus), None)
            if item:
                self.menu(item)
            return True
        return False

    # ---- what icons do
    def activate(self, item):
        if self.dragged is not None:
            return
        if LayerShell.get_keyboard_mode(self.win) != Keyboard.NONE:
            self.release()       # came here with Super + D: give the keyboard back
        now = GLib.get_monotonic_time() // 1000
        if 0 <= now - self.tapped < 3000:
            now = self.tapped    # by the mouse's own clock: this program may have been busy
        (key, at, gone), self.clicked = self.clicked, (item.key, now, None)
        if key == item.key and 0 <= now - at < AGAIN:
            # The second half of a double click. It starts nothing twice, and afterwards the app is there.
            window = gone and self.shell.client(gone)
            if window:
                self.shell.ghost.back(window)
            return
        if item.key == "launcher":
            self.shell.launcher.toggle(self.monitor)
            return
        self.shell.close_popups()
        if item.key == "trash":
            self.shell.open_uri(TRASH)
        elif item.key == "more":
            self.menu(item)
        elif item.group:
            wins = item.group["windows"]
            if item.group["focused"]:
                away = [w for w in wins if w["minimised"]]
                ready = [w for w in wins[1:] if not w["minimised"]]
                if away:
                    self.shell.show_window(away[0])
                elif ready:
                    self.shell.show_window(ready[-1])
                else:
                    self.clicked = item.key, now, wins[0]["address"]
                    self.shell.minimise(wins[0]["address"])
            else:
                self.shell.show_window(next((w for w in wins if not w["minimised"]), wins[0]))
        elif item.app:
            self.start(item)

    def start(self, item, new=False):
        if self.shell.moves("dock"):
            item.lift = GLib.get_monotonic_time()
            self._wake()
        (self.shell.new_window if new else self.shell.launch)(item.app)

    def menu(self, item):
        shell = self.shell
        if item.key == "launcher":
            sections = [[("All apps", lambda: shell.launcher.open(self.monitor))],
                        [("Dock settings…", lambda: shell.open_settings("dock"))]]
        elif item.key == "trash":
            count = self.trash
            sections = [[("Open Trash", lambda: shell.open_uri(TRASH)),
                         ("Empty Trash…", lambda: shell.confirm_empty_trash(count), bool(count))]]
        elif item.key == "more":
            sections = [[(app["name"] if app else group["windows"][0]["class"],
                          lambda g=group: shell.show_window(g["windows"][0])) for _k, app, group, _p in self.over]]
        else:
            sections = self._app_menu(item)
        self.menu_open = True
        self.tip.set_opacity(0)
        side = {"bottom": Gtk.PositionType.TOP, "left": Gtk.PositionType.RIGHT, "right": Gtk.PositionType.LEFT}
        pop = context_menu(item.button, sections, side=side[self.position])

        def closed(*_):
            if self.win is None:
                return
            self.menu_open = False
            if LayerShell.get_keyboard_mode(self.win) == Keyboard.NONE:
                self.win.set_focus(None)
            if self.pointer is None:
                self._leave()
        pop.connect("closed", closed)

    def _app_menu(self, item):
        shell, app, group = self.shell, item.app, item.group
        sections = []
        if app:
            info = app["info"]
            sections.append([("New window" if group else "Open", lambda: self.start(item, new=bool(group)))]
                            + [(info.get_action_name(a), lambda a=a: shell.launch_action(app, a))
                               for a in (info.list_actions() or [])])
        if group:
            sections.append(("Windows", [((w["title"] or w["class"])[:48] + ("  (minimised)" if w["minimised"] else ""),
                                          lambda w=w: shell.show_window(w)) for w in group["windows"][:10]]))
        end = []
        if app:
            end.append(("Remove from dock", lambda: shell.set_pinned(app["id"], False)) if item.pinned
                       else ("Keep in dock", lambda: shell.set_pinned(app["id"], True)))
        if group:
            n = len(group["windows"])
            front = next((w for w in group["windows"] if not w["minimised"]), None)
            if front:
                end.append(("Minimise", lambda: shell.minimise(front["address"])))
            end.append(("Quit" if n == 1 else f"Quit ({n} windows)",
                        lambda: [shell.window("close_window", w["address"]) for w in group["windows"]]))
        return sections + [end]

    # ---- Trash (Files' trash: same as Nautilus)
    def _watch_trash(self):
        try:
            self.trash_monitor = Gio.File.new_for_uri(TRASH).monitor_directory(Gio.FileMonitorFlags.NONE, None)
            self.trash_monitor.connect("changed", lambda *_: self._count_trash())
        except GLib.Error:
            self.trash_monitor = None
        self._count_trash()

    def _count_trash(self):
        """Asked in the background when the Trash says that it changed: it is another program that knows."""
        def told(trash, result):
            try:
                count = trash.query_info_finish(result).get_attribute_uint32("trash::item-count")
            except GLib.Error:
                count = None
            if self.win is not None and count != self.trash:
                self.trash = count
                self.render()
        Gio.File.new_for_uri(TRASH).query_info_async("trash::item-count", Gio.FileQueryInfoFlags.NONE, GLib.PRIORITY_DEFAULT, None, told)

    def destroy(self):
        for key, cb in self.subs:
            self.shell.hub.off(key, cb)
        if self.trash_monitor:
            self.trash_monitor.cancel()
        if self.hide_source:
            GLib.source_remove(self.hide_source)
        for item in self.items:
            self._discard(item)               # an icon's gestures know the icon, and the icon its button
        self.row.finish()
        self.win.destroy()
        forget(self)


def empty_trash():
    """Delete everything in the trash (the same thing Files' "Empty Trash" does)."""
    trash = Gio.File.new_for_uri(TRASH)
    removed = 0
    for info in trash.enumerate_children("standard::name", Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, None):
        _delete_tree(trash.get_child(info.get_name()))
        removed += 1
    return removed


def _delete_tree(gfile):
    try:
        gfile.delete(None)
        return
    except GLib.Error as err:
        if not err.matches(Gio.io_error_quark(), Gio.IOErrorEnum.NOT_EMPTY):
            raise
    for info in gfile.enumerate_children("standard::name", Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, None):
        _delete_tree(gfile.get_child(info.get_name()))
    gfile.delete(None)
