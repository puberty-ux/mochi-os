"""A short look around on the real desktop: a light goes from one place to the next, with a few words beside it.

The last page of the welcome guide opens it, and `mochi-shell-ctl tour`. It points at what is really there: a part that somebody took out of the top
bar, or a dock that hides, is left out. The rest of the desktop is dimmed and doesn't react meanwhile."""

from gi.repository import Gdk, GLib, Gtk

import mochi_theme

from .common import Edge, Keyboard, Layer, button, column, label_for, layer_window, row, text
from .ease import SETTLE, Tween

# (parts of the top bar, or "dock" or "" for the middle of the screen; title; words)
STOPS = (
    (("menu",), "The hand", "Everything about this PC: Settings, logging out, restart and shut down. The words beside it are the menus of the window in front."),
    (("workspaces",), "Four desktops", "For work, films, and everything else. Click a number, or press Super and the number. (Super is the Windows key.)"),
    (("search", "ai"), "Find, and ask", "The magnifier finds apps, files and settings. The spark is Mochi AI, which runs on this PC and tells nobody."),
    (("network", "bluetooth", "sound", "battery", "quick"), "Quick Settings", "Click one of them for Wi-Fi, Bluetooth, volume, Night Light and more. Or press Super and S."),
    (("notifications", "clock"), "News and dates", "The bell keeps what your apps said. The clock opens the calendar."),
    (("dock",), "Your apps", "The first one shows all of them, and so does Super with the space bar. Drag one here to keep it, right-click for more."),
    ((), "Lost a window?", "Super and Tab show all of them at once. And Super with / shows every shortcut there is."),
)
AROUND = 6                       # px of light around a thing


class Tour:
    def __init__(self, shell):
        self.shell, self.win = shell, None
        self.at, self.stops, self.ticking = 0, [], 0
        self.way = [Tween(), Tween(), Tween(), Tween()]          # x, y, width, height of the light

    @property
    def visible(self):
        return self.win is not None

    # ---- what there is to see
    def place(self, names):
        """Where these parts are on the screen: (x, y, w, h), or None when there are none."""
        if names == ("dock",):
            dock = self.shell.dock_on(self.monitor)
            return dock.spot() if dock else None
        bar = self.shell._parts(self.monitor)["bar"]
        boxes = []
        for name in names:
            part = bar.parts.get(name)
            if part is not None and part.get_mapped():
                ok, box = part.compute_bounds(bar.win)
                if ok and box.get_width() > 1:
                    boxes.append((box.get_x(), box.get_y(), box.get_x() + box.get_width(), box.get_y() + box.get_height()))
        if not boxes:
            return None
        left, top, right, low = min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes), max(b[3] for b in boxes)
        return left, top, right - left, low - top

    # ---- open and close
    def open(self):
        if self.win or not self.shell.per_monitor:
            return
        self.shell.close_popups()
        self.monitor = self.shell.monitor_now()
        area = self.monitor.get_geometry()
        self.wide, self.high = area.width, area.height
        self.stops = [(names, title, words) for names, title, words in STOPS if not names or self.place(names)]
        self.win = layer_window(self.shell.app, "mochi-tour", Layer.OVERLAY, [Edge.TOP, Edge.BOTTOM, Edge.LEFT, Edge.RIGHT], self.monitor, exclusive=-1, keyboard=Keyboard.EXCLUSIVE)
        self.light = Gtk.Box(css_classes=["tour-light"], can_target=False)
        self.title, self.words = text("", ("title",)), text("", ("body",), lines=6)
        self.words.set_wrap(True)
        self.words.set_max_width_chars(38)
        self.words.set_width_chars(30)
        self.dots = row(*(Gtk.Box(valign=Gtk.Align.CENTER) for _ in self.stops), spacing=6, css=("tour-dots",), hexpand=True, valign=Gtk.Align.CENTER)
        self.skip = button(Gtk.Label(label="Close"), "Close the tour", self.close, ("chip",), tip=False)
        self.next_words = Gtk.Label(label="Next")
        self.next = button(self.next_words, "Next", lambda: self.go(1), ("chip", "on"), tip=False)
        self.card = column(self.title, self.words, row(self.dots, self.skip, self.next, spacing=8, margin_top=10), spacing=6, css=("tour-card",))
        self.card.set_size_request(360, -1)
        self.field = Gtk.Fixed()
        self.field.put(self.light, 0, 0)
        self.field.put(self.card, 0, 0)
        self.win.set_child(self.field)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.win.add_controller(keys)
        self.at = 0
        self.show(True)
        self.win.present()

    def close(self):
        if self.win:
            win, self.win = self.win, None
            if self.ticking:
                self.field.remove_tick_callback(self.ticking)
                self.ticking = 0
            win.destroy()

    toggle = property(lambda self: self.close if self.win else self.open)

    def _key(self, _c, key, _code, _state):
        if key == Gdk.KEY_Escape:
            self.close()
        elif key in (Gdk.KEY_Right, Gdk.KEY_space, Gdk.KEY_Return, Gdk.KEY_KP_Enter) and not (self.skip.has_focus() and key != Gdk.KEY_Right):
            self.go(1)
        elif key == Gdk.KEY_Left:
            self.go(-1)
        else:
            return False
        return True

    def go(self, by):
        if self.at + by >= len(self.stops):
            self.close()
            return
        self.at = max(0, self.at + by)
        self.show()

    # ---- one stop
    def show(self, at_once=False):
        names, title, words = self.stops[self.at]
        self.title.set_label(title)
        self.words.set_label(words)
        last = self.at == len(self.stops) - 1
        self.next_words.set_label("Done" if last else "Next")
        label_for(self.next, "Done" if last else "Next", tip=False)
        dot = self.dots.get_first_child()
        for i in range(len(self.stops)):
            (dot.add_css_class if i == self.at else dot.remove_css_class)("on")
            dot = dot.get_next_sibling()
        x, y, w, h = (names and self.place(names)) or (self.wide / 2, self.high / 2, 0, 0)
        (self.light.add_css_class if names == ("dock",) else self.light.remove_css_class)("dock")
        around = AROUND if w else 0
        goal = (x - around, y - around, w + 2 * around, h + 2 * around)
        now, ms = GLib.get_monotonic_time(), 0 if at_once else mochi_theme.ms(self.shell.theme, 420)
        for way, to in zip(self.way, goal):
            way.go(to, ms, now, SETTLE) if ms else way.set(to)
        self._beside(goal, bool(w))
        self._draw(now)
        if ms and not self.ticking:
            self.ticking = self.field.add_tick_callback(self._tick)
        self.next.grab_focus()

    def _beside(self, goal, something):
        """The card: under the light, or over it, and never off the screen."""
        _, wide, _, _ = self.card.measure(Gtk.Orientation.HORIZONTAL, -1)
        _, high, _, _ = self.card.measure(Gtk.Orientation.VERTICAL, wide)
        x, y, w, h = goal
        if something:
            left = min(max(14, x + w / 2 - wide / 2), self.wide - wide - 14)
            top = y + h + 14 if y + h + 14 + high < self.high else y - 14 - high
        else:
            left, top = (self.wide - wide) / 2, (self.high - high) / 2
        self.field.move(self.card, round(left), round(top))

    def _tick(self, _field, clock):
        now = clock.get_frame_time()
        self._draw(now)
        if any(way.busy(now) for way in self.way):
            return GLib.SOURCE_CONTINUE
        self.ticking = 0
        return GLib.SOURCE_REMOVE

    def _draw(self, now):
        x, y, w, h = (way.at(now) for way in self.way)
        self.light.set_size_request(max(1, round(w)), max(1, round(h)))         # the dark around it is its shadow: it is never nothing
        self.field.move(self.light, round(x), round(y))

    # ---- for the tests
    def told(self):
        if not self.win:
            return None
        return {"stop": self.at + 1, "of": len(self.stops), "title": self.title.get_label(), "light": [round(w.end) for w in self.way]}
