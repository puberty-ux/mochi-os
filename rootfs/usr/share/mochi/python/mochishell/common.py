"""Small building blocks shared by the shell's surfaces."""

import datetime
import os

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
import cairo  # noqa: E402
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402
from gi.repository import Gtk4LayerShell as LayerShell  # noqa: E402

import mochi_icons  # noqa: E402

Edge = LayerShell.Edge
Layer = LayerShell.Layer
Keyboard = LayerShell.KeyboardMode

# Room around a panel for its shadow (top, right, bottom, left).
SHADOW = (30, 48, 70, 48)


# ---------------------------------------------------------------- widgets
def label_for(widget, text, tip=True):
    """Accessible name + tooltip: every icon-only control says what it is."""
    if tip:
        widget.set_tooltip_text(text)
    widget.update_property([Gtk.AccessibleProperty.LABEL], [text])
    widget.called = text                     # GTK can't be asked for it again


def icon(name, size=None, line=False, css=()):
    """A Mochi symbol, painted in the text colour around it."""
    img = Gtk.Image.new_from_icon_name(mochi_icons.symbol(name, line))
    if size:
        img.set_pixel_size(size)
    for c in css:
        img.add_css_class(c)
    return img


def set_icon(img, name, line=False):
    img.set_from_icon_name(mochi_icons.symbol(name, line))


def text(label, css=(), xalign=0.0, lines=1, chars=None, **kw):
    """A label that shortens itself instead of pushing its neighbours."""
    w = Gtk.Label(label=label, xalign=xalign, ellipsize=Pango.EllipsizeMode.END, **kw)
    if lines > 1:
        w.set_wrap(True)
        w.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        w.set_lines(lines)
    if chars:
        w.set_max_width_chars(chars)
    for c in css:
        w.add_css_class(c)
    return w


def button(child, name, callback=None, css=(), tip=True):
    btn = Gtk.Button()
    btn.set_child(Gtk.Label(label=child) if isinstance(child, str) else child)
    label_for(btn, name, tip)
    if callback:
        btn.connect("clicked", lambda *_: callback())
    for c in css:
        btn.add_css_class(c)
    return btn


def icon_button(name, tip, callback=None, css=(), line=False, size=None):
    btn = button(icon(name, size, line), tip, callback, css)
    btn.set_valign(Gtk.Align.CENTER)          # round stays round in a taller row
    return btn


def column(*children, spacing=0, css=(), **kw):
    return _box(Gtk.Orientation.VERTICAL, children, spacing, css, kw)


def row(*children, spacing=0, css=(), **kw):
    return _box(Gtk.Orientation.HORIZONTAL, children, spacing, css, kw)


def _box(orientation, items, spacing, css, kw):
    box = Gtk.Box(orientation=orientation, spacing=spacing, **kw)
    for c in items:
        if c is not None:
            box.append(c)
    for c in css:
        box.add_css_class(c)
    return box


def line():
    w = Gtk.Box()
    w.add_css_class("line")
    return w


def children(box):
    child = box.get_first_child()
    while child is not None:
        following = child.get_next_sibling()
        yield child
        child = following


def clear(box):
    for child in children(box):
        box.remove(child)


def is_inside(widget, ancestor):
    while widget is not None:
        if widget is ancestor:
            return True
        widget = widget.get_parent()
    return False


def context_menu(widget, sections, x=None, y=None, side=Gtk.PositionType.TOP):
    """A right-click menu. sections: lists of (label, function or None, enabled), or
    (title, list) for a titled section."""
    menu, actions, n = Gio.Menu(), Gio.SimpleActionGroup(), 0
    for section in sections:
        title, items = section if isinstance(section, tuple) else (None, section)
        part = Gio.Menu()
        for item in items:
            label, fn = item[0], item[1]
            act = Gio.SimpleAction.new(f"a{n}", None)
            act.set_enabled(fn is not None and (len(item) < 3 or bool(item[2])))
            if fn is not None:
                act.connect("activate", lambda *_a, f=fn: f())
            actions.add_action(act)
            part.append(label, f"menu.a{n}")
            n += 1
        if part.get_n_items():
            menu.append_section(title, part)
    widget.insert_action_group("menu", actions)
    pop = Gtk.PopoverMenu.new_from_model(menu)
    pop.set_has_arrow(False)
    pop.set_parent(widget)
    pop.set_position(side)
    if x is not None:
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        pop.set_pointing_to(rect)
    # The bar, dock and desktop don't take the keyboard: lend it while the menu is
    # open, so arrows, Enter and Escape work in it. Hyprland gives menus the keyboard
    # by itself, and closes them when their panel asks for it.
    root = widget.get_root()
    lent = (not os.environ.get("HYPRLAND_INSTANCE_SIGNATURE") and LayerShell.is_layer_window(root)
            and LayerShell.get_keyboard_mode(root) == Keyboard.NONE)
    if lent:
        LayerShell.set_keyboard_mode(root, Keyboard.ON_DEMAND if LayerShell.get_layer(root) == Layer.BACKGROUND
                                     else Keyboard.EXCLUSIVE)

    def closed(p):
        if lent:
            LayerShell.set_keyboard_mode(root, Keyboard.NONE)
        GLib.idle_add(lambda: p.unparent() and False)
    pop.connect("closed", closed)
    pop.popup()
    return pop


# ---------------------------------------------------------------- layer surfaces
def layer_window(app, namespace, layer, anchors, monitor=None, exclusive=None,
                 keyboard=Keyboard.NONE, margins=None):
    win = Gtk.Window(application=app, decorated=False, title=namespace)
    win.add_css_class("mochi-layer")
    LayerShell.init_for_window(win)
    LayerShell.set_namespace(win, namespace)
    LayerShell.set_layer(win, layer)
    for edge in anchors:
        LayerShell.set_anchor(win, edge, True)
    if monitor is not None:
        LayerShell.set_monitor(win, monitor)
    if exclusive == "auto":
        LayerShell.auto_exclusive_zone_enable(win)
    elif exclusive is not None:
        LayerShell.set_exclusive_zone(win, exclusive)
    for edge, px in (margins or {}).items():
        LayerShell.set_margin(win, edge, px)
    LayerShell.set_keyboard_mode(win, keyboard)
    return win


def input_area(win, rects, without=()):
    """Only these (x, y, w, h) react to the pointer; the rest lets clicks through."""
    surface = win.get_surface()
    if surface is None:
        return
    region = cairo.Region([cairo.RectangleInt(*(int(v) for v in r)) for r in rects])
    for r in without:
        region.subtract(cairo.RectangleInt(*(int(v) for v in r)))
    surface.set_input_region(region)
    surface.queue_render()            # GTK tells the compositor with the next picture; ask for one


class Catcher:
    """While a panel is open: an invisible sheet that notices a click anywhere else.

    It lies over everything, full-screen windows too, right under the panel (which
    appears after it). The top bar, the dock and notification cards are holes in it,
    so they work with one click."""

    def __init__(self, shell, monitor):
        self.shell = shell
        self.monitor = monitor
        self.win = layer_window(shell.app, "mochi-catcher", Layer.OVERLAY,
                                [Edge.TOP, Edge.BOTTOM, Edge.LEFT, Edge.RIGHT], monitor=monitor, exclusive=-1)
        sheet = Gtk.Box(hexpand=True, vexpand=True)
        sheet.add_css_class("catcher")
        click = Gtk.GestureClick(button=0)
        click.connect("pressed", lambda *_: shell.close_popups())
        sheet.add_controller(click)
        self.win.set_child(sheet)
        self.win.connect("map", lambda *_: GLib.idle_add(self.fit))

    def fit(self):
        area = self.monitor.get_geometry()
        input_area(self.win, [(0, 0, area.width, area.height)], self.shell.free_spots(self.monitor))
        return False

    def show(self, on):
        self.win.set_visible(on)

    def destroy(self):
        self.win.destroy()


class Popup:
    """One glass panel on its own small surface.

    Clicking anywhere else or pressing Escape closes it, like a menu. It grows
    out of `origin` (0-1 across and down the panel): Hyprland scales and fades
    the surface around its middle, and a small slide on top of that moves the
    fixed point to the corner the panel belongs to."""

    name = "panel"                 # how shortcuts and tests call it
    namespace = "mochi-panel"
    across, side = "right", 14     # left, right or middle, and the distance
    down, top = "top", 50          # top, bottom or middle, and the distance
    origin = (0.8, 0.0)
    grow, rise = 0.96, -8          # starts at 96% size, 8 px higher
    motion = "panels"
    keyboard = Keyboard.EXCLUSIVE

    def __init__(self, shell):
        self.shell = shell
        self.win = None
        self.content = None
        self.monitor = None
        self.settle = 0

    def build(self):
        raise NotImplementedError

    def _ensure(self):
        if self.win is not None:
            return
        edges = [e for e in ({"left": Edge.LEFT, "right": Edge.RIGHT}.get(self.across),
                             {"top": Edge.TOP, "bottom": Edge.BOTTOM}.get(self.down)) if e is not None]
        self.win = layer_window(self.shell.app, self.namespace, Layer.OVERLAY, edges, exclusive=-1,
                                keyboard=self.keyboard)
        self.win.set_resizable(False)
        self.content = self.build()
        for edge, px in zip(("top", "end", "bottom", "start"), SHADOW):
            getattr(self.content, f"set_margin_{edge}")(px)
        self.win.set_child(self.content)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.win.add_controller(keys)
        # Clicks on the shadow belong to whatever is under it. The panel's own place
        # changes with every new size of its contents.
        self.win.connect("realize", lambda w: w.get_surface().connect(
            "layout", lambda *_: GLib.idle_add(self._fit_input)))
        self.content.connect("map", lambda *_: GLib.idle_add(self._fit_input))

    def _fit_input(self):
        if self.win is not None and self.win.get_visible():
            input_area(self.win, self.input_rects())
        return False

    def input_rects(self):
        # The whole panel. (get_width() and get_height() leave out its padding: with those,
        # a click near its lower or right edge went through it and closed it.)
        ok, box = self.content.compute_bounds(self.win)
        if not ok:
            return [(0, 0, 1, 1)]
        return [(box.get_x(), box.get_y(), max(1, box.get_width()), max(1, box.get_height()))]

    def _wrap(self):
        """The window as big as its contents want: GTK windows never shrink by themselves."""
        _, wide, _, _ = self.content.measure(Gtk.Orientation.HORIZONTAL, -1)
        _, high, _, _ = self.content.measure(Gtk.Orientation.VERTICAL, wide)
        self.win.set_default_size(wide, high)

    def resized(self):
        """Call after the contents changed size."""
        if self.win is not None and self.win.get_visible():
            self._wrap()
            self.win.queue_resize()

    def _key(self, _ctrl, keyval, _code, _state):
        if keyval == Gdk.KEY_Escape:
            if not self.on_escape():
                self.close()
            return True
        return self.on_key(keyval)

    def on_escape(self):
        """Return True when Escape was used up inside the panel (e.g. back a page)."""
        return False

    def on_key(self, _keyval):
        return False

    @property
    def visible(self):
        return self.win is not None and self.win.get_visible()

    # ---- placing
    def screen(self):
        area = (self.monitor or self.shell.monitor_now()).get_geometry()
        return area.width, area.height

    def place(self, dx=0, dy=0):
        """Put the surface where the panel belongs, dx/dy px away from it."""
        t, r, b, le = SHADOW
        if self.across == "right":
            LayerShell.set_margin(self.win, Edge.RIGHT, int(self.side - r - dx))
        elif self.across == "left":
            LayerShell.set_margin(self.win, Edge.LEFT, int(self.side - le + dx))
        if self.down == "top":
            LayerShell.set_margin(self.win, Edge.TOP, int(self.top - t + dy))
        elif self.down == "bottom":
            LayerShell.set_margin(self.win, Edge.BOTTOM, int(self.top - b - dy))

    def size(self):
        _, w, _, _ = self.content.measure(Gtk.Orientation.HORIZONTAL, -1)
        _, h, _, _ = self.content.measure(Gtk.Orientation.VERTICAL, w)
        return w - SHADOW[1] - SHADOW[3], h - SHADOW[0] - SHADOW[2]

    def rect(self):
        """Where the panel sits on its screen (x, y, w, h)."""
        sw, sh = self.screen()
        w, h = self.size()
        t, r, b, le = SHADOW              # in the middle: the window is, with a shadow longer below than above
        x = {"right": sw - self.side - w, "left": self.side}.get(self.across, (sw - w + le - r) / 2)
        y = {"top": self.top, "bottom": sh - self.top - h}.get(self.down, (sh - h + t - b) / 2)
        return x, y, w, h

    def origin_px(self):
        """Where the window (panel and shadow) starts on its screen."""
        x, y, _w, _h = self.rect()
        return x - SHADOW[3], y - SHADOW[0]

    # ---- open and close
    def open(self, monitor=None):
        self._ensure()
        self.shell.close_popups(except_=self)
        self.monitor = monitor or self.shell.monitor_now()
        LayerShell.set_monitor(self.win, self.monitor)
        self.before_open()
        below = self.shell.below(self.monitor, self.rect())
        for pane in self.panes():
            for what in ("icons", "over"):
                (pane.add_css_class if what == below else pane.remove_css_class)(what)
        moving = self.shell.moves(self.motion)
        if moving:
            w, h = self.size()
            strength = self.shell.theme.motion["strength"]
            shrink = (1 - self.grow) * strength
            self.place((self.origin[0] - .5) * w * shrink, (self.origin[1] - .5) * h * shrink + self.rise * strength)
        else:
            self.place()
        self.shell.catch(True)
        if self.across == "right":
            self.shell.toasts.put_away()      # they would sit on top of each other
        self._wrap()
        self.win.present()
        self.shell.hush()
        if moving:
            if self.settle:
                GLib.source_remove(self.settle)
            self.settle = GLib.timeout_add(24, self._settle)
        self.after_open()

    def _settle(self):
        self.settle = 0
        if self.visible:
            self.place()
        return False

    def panes(self):
        """The glass surfaces inside (usually just the panel itself)."""
        return [self.content]

    def close(self):
        if self.win is not None and self.win.get_visible():
            self.win.set_visible(False)
            self.shell.catch(False)
            self.after_close()

    def toggle(self, monitor=None):
        if self.visible:
            self.close()
        else:
            self.open(monitor)

    def before_open(self):
        pass

    def after_open(self):
        pass

    def after_close(self):
        pass


def ago(when, now=None):
    if when is None:
        return "earlier"
    seconds = int(((now or datetime.datetime.now()) - when).total_seconds())
    if seconds < 60:
        return "now"
    if seconds < 3600:
        return f"{seconds // 60} min"
    if seconds < 86400:
        return when.strftime("%H:%M")
    return when.strftime("%d %b")
