#!/usr/bin/python3
"""Mochi Settings with a remote control, for the tests: python3 drive_settings.py ANSWER.json [page]

Runs the real window and adds one D-Bus action, `test`, that presses its
controls by the names a screen reader reads out:

  page:glass          open a page              press:Soft Silver   click a button
  group:look          click a name in the list on the left
  flip:Turn blur off  move a switch            slide:Opacity=20    set a slider
  pick:Fit=Crop       choose from a drop-down  find:wifi           type in the search
  mark:Balanced       one of several round buttons        open:Add a layout…    the list behind a button
  type:Address=text   write into a field and press Enter
  done:               close the window     where:Dark             its place in the window
  value:Opacity       a slider's place, 0 to 100
  size:900=480        the window's size        chosen:                where the open page is in the list

After every command it writes what it found to ANSWER.json.
"""

import json
import os
import sys

sys.path.insert(0, os.environ.get("MOCHI_PYDIR", "/usr/share/mochi/python"))
from mochisettings.app import Settings  # noqa: E402  (sets the GTK versions)
from gi.repository import Gio, GLib, Gtk  # noqa: E402

ANSWER = sys.argv[1]


def everything(widget):
    yield widget
    child = widget.get_first_child()
    while child is not None:
        yield from everything(child)
        child = child.get_next_sibling()


def says(widget, name):
    return getattr(widget, "called", None) == name or isinstance(widget, (Gtk.Button, Gtk.MenuButton)) and widget.get_label() == name


def named(app, name, kind):
    """The control with that name: on the open page first, then anywhere (sidebar, messages)."""
    for root in (app.stack.get_visible_child(), app.win):
        for w in everything(root):
            if isinstance(w, kind) and w.get_mapped() and says(w, name):
                return w
    return None


class Driven(Settings):
    def __init__(self, page=None):
        super().__init__(page)
        act = Gio.SimpleAction.new("test", GLib.VariantType.new("s"))
        act.connect("activate", lambda _a, v: self.obey(v.get_string()))
        self.add_action(act)
        self.count = 0
        self.spot = self.value = None

    def obey(self, command):
        what, _, rest = command.partition(":")
        name, _, value = rest.partition("=")
        ok, error = False, ""
        try:
            ok = getattr(self, "do_the_" + what)(name, value)
        except Exception as err:  # noqa: BLE001 - reported to the test
            error = f"{type(err).__name__}: {err}"
        self.count += 1
        if what == "done":
            return
        page = self.stack.get_visible_child() if getattr(self, "stack", None) else None
        with open(ANSWER + ".new", "w") as fh:
            json.dump({"count": self.count, "command": command, "ok": bool(ok), "error": error, "page": self.current, "spot": self.spot,
                       "side": self.side.get_width(),
                       "dialog": [w.get_label() for w in everything(self.win.get_visible_dialog()) if isinstance(w, Gtk.Label) and w.get_mapped()]
                       if self.win.get_visible_dialog() else [],
                       "value": self.value,
                       "pages": [k for k, b in self.nav.items() if b.get_visible()],
                       "groups": [k for k, b in self.groups.items() if b.get_visible()],
                       "names": sorted({w.called for w in everything(page) if getattr(w, "called", None) and w.get_mapped()}) if page else [],
                       "resting": sorted({w.called for w in everything(page) if getattr(w, "called", None) and not w.get_sensitive()}) if page else [],
                       "says": [w.get_label() for w in everything(page) if isinstance(w, Gtk.Label) and w.get_mapped()] if page else []}, fh)
        os.replace(ANSWER + ".new", ANSWER)

    def do_the_page(self, key, _value):
        self.show_page(key)
        return True

    def do_the_group(self, key, _value):
        self.groups[key].emit("clicked")
        return self.groups[key].get_mapped()

    def do_the_press(self, name, _value):
        w = named(self, name, Gtk.Button)
        if w is None or not w.get_sensitive():
            return False
        w.emit("clicked")
        return True

    def do_the_flip(self, name, _value):
        w = named(self, name, Gtk.Switch)
        if w is None or not w.get_sensitive():
            return False
        w.set_active(not w.get_active())
        return True

    def do_the_type(self, name, value):
        w = named(self, name, Gtk.Entry)
        if w is None:
            return False
        w.set_text(value)
        w.emit("activate")
        return True

    def do_the_mark(self, name, _value):
        w = named(self, name, Gtk.CheckButton)
        if w is None or not w.get_sensitive():
            return False
        w.set_active(True)
        return True

    def do_the_open(self, name, _value):
        w = named(self, name, Gtk.MenuButton)
        if w is None or not w.get_sensitive():
            return False
        w.popup()
        return True

    def do_the_slide(self, name, value):
        w = named(self, name, Gtk.Scale)
        if w is None or not w.get_sensitive():
            return False
        w.set_value(float(value))
        return True

    def do_the_pick(self, name, value):
        w = named(self, name, Gtk.DropDown)
        if w is None:
            return False
        model = w.get_model()
        for i in range(model.get_n_items()):
            if model.get_item(i).get_string() == value:
                w.set_selected(i)
                return True
        return False

    def do_the_find(self, text, _value):
        self.find.set_text(text)
        return True

    def do_the_look(self, _name, _value):
        return True

    def do_the_where(self, name, value):
        """For a real mouse: the middle of a control, or VALUE percent along a slider.
        The page scrolls until the control is in view."""
        w = named(self, name, Gtk.Widget)
        if w is None:
            return False
        view = self.scroller.get_child()
        if w.is_ancestor(view) and hasattr(view, "scroll_to"):
            view.scroll_to(w, None)
        ok, box = w.compute_bounds(self.win)
        x, wide = box.get_x(), box.get_width()
        if isinstance(w, Gtk.Scale):          # the knob is 22 px wide and stays inside
            x, wide = x + 11, wide - 22
        self.spot = [round(x + wide * (float(value) / 100 if value else .5)), round(box.get_y() + box.get_height() / 2)]
        return ok

    def do_the_value(self, name, _value):
        w = named(self, name, Gtk.Scale)
        if w is None:
            return False
        a = w.get_adjustment()
        self.value = round(100 * (a.get_value() - a.get_lower()) / (a.get_upper() - a.get_lower()), 1)
        return True

    def do_the_is(self, name, _value):
        w = named(self, name, Gtk.Switch)
        self.value = w is not None and w.get_active()
        return w is not None

    def do_the_size(self, wide, high):
        self.win.set_default_size(int(wide), int(high))
        return True

    def do_the_chosen(self, _name, _value):
        """[top, bottom] of the open page's name in the list, and how high the list is."""
        ok, box = self.chosen().compute_bounds(self.pages)
        self.value = [round(box.get_y()), round(box.get_y() + box.get_height()), self.pages.get_height()]
        return ok

    def do_the_done(self, _name, _value):
        self.win.close()
        return True


if __name__ == "__main__":
    app = Driven(sys.argv[2] if len(sys.argv) > 2 else None)
    app.run([sys.argv[0]])
