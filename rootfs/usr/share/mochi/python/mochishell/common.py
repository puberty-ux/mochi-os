"""Small building blocks shared by the shell's surfaces."""

import datetime

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gtk4LayerShell", "1.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402
from gi.repository import Gtk4LayerShell as LayerShell  # noqa: E402

Edge = LayerShell.Edge
Layer = LayerShell.Layer
Keyboard = LayerShell.KeyboardMode


def label_for(widget, text):
    """Accessible name + tooltip: every icon-only control says what it is."""
    widget.set_tooltip_text(text)
    widget.update_property([Gtk.AccessibleProperty.LABEL], [text])


def icon_button(icon, text, callback=None, css=None):
    btn = Gtk.Button()
    btn.set_child(Gtk.Image.new_from_icon_name(icon))
    label_for(btn, text)
    if callback:
        btn.connect("clicked", lambda *_: callback())
    for c in (css or []):
        btn.add_css_class(c)
    return btn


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


def clear(box):
    child = box.get_first_child()
    while child is not None:
        nxt = child.get_next_sibling()
        box.remove(child)
        child = nxt


def is_inside(widget, ancestor):
    while widget is not None:
        if widget is ancestor:
            return True
        widget = widget.get_parent()
    return False


class Popup:
    """A full-screen see-through overlay holding one panel.

    Clicking outside the panel or pressing Escape closes it, like a menu.
    The keyboard belongs to the popup while it's open."""

    namespace = "mochi-panel"
    halign = Gtk.Align.END
    valign = Gtk.Align.START
    margin_top = 48
    margin_side = 10
    dim = False

    def __init__(self, shell):
        self.shell = shell
        self.win = None
        self.content = None

    def build(self):
        raise NotImplementedError

    def _ensure(self):
        if self.win is not None:
            return
        self.win = layer_window(self.shell.app, self.namespace, Layer.OVERLAY,
                                [Edge.TOP, Edge.BOTTOM, Edge.LEFT, Edge.RIGHT],
                                exclusive=-1, keyboard=Keyboard.EXCLUSIVE)
        catcher = Gtk.Box(hexpand=True, vexpand=True)
        catcher.add_css_class("catcher")
        if self.dim:
            catcher.add_css_class("dim")
        self.content = self.build()
        self.content.set_halign(self.halign)
        self.content.set_valign(self.valign)
        self.content.set_hexpand(True)
        self.content.set_vexpand(True)
        if self.valign == Gtk.Align.START:
            self.content.set_margin_top(self.margin_top)
        if self.halign == Gtk.Align.END:
            self.content.set_margin_end(self.margin_side)
        elif self.halign == Gtk.Align.START:
            self.content.set_margin_start(self.margin_side)
        catcher.append(self.content)
        click = Gtk.GestureClick(button=0)
        click.connect("pressed", self._outside_click, catcher)
        catcher.add_controller(click)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.win.add_controller(keys)
        self.win.set_child(catcher)

    def _outside_click(self, gesture, _n, x, y, catcher):
        picked = catcher.pick(x, y, Gtk.PickFlags.DEFAULT)
        if not is_inside(picked, self.content):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            self.close()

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

    def open(self, monitor=None):
        self._ensure()
        self.shell.close_popups(except_=self)
        LayerShell.set_monitor(self.win, monitor)
        self.before_open()
        self.content.remove_css_class("pop")
        self.win.present()
        if not self.shell.prefs["reduced_motion"]:
            GLib.idle_add(lambda: self.content.add_css_class("pop") and False)
        self.after_open()

    def close(self):
        if self.win is not None and self.win.get_visible():
            self.win.set_visible(False)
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
        return f"{seconds // 60} min ago"
    if seconds < 86400:
        return when.strftime("%H:%M")
    return when.strftime("%d %b")
