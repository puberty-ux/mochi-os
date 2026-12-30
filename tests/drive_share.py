#!/usr/bin/python3
"""Mochi Share with a remote control, for the tests: python3 drive_share.py ANSWER.json [FILE...]

Runs the real window and adds one D-Bus action, `test`:
  where:Add files      where a control is in the window, for a real mouse (the page scrolls to it)
  press:Add files      click it without a mouse        flip:Receive over Bluetooth    move a switch
  type:NAME=text       write into a field and press Enter
  pick:HomeNet         choose from the list of networks
  look:                only say what there is

After every command it writes what it found to ANSWER.json."""

import json
import os
import sys

sys.path.insert(0, os.environ.get("MOCHI_PYDIR", "/usr/share/mochi/python"))
from mochi_share_window import MochiShare  # noqa: E402  (sets the GTK versions)
from gi.repository import Gio, GLib, Gtk  # noqa: E402

ANSWER = sys.argv[1]


def everything(widget):
    yield widget
    child = widget.get_first_child()
    while child is not None:
        yield from everything(child)
        child = child.get_next_sibling()


def words(root, kind=Gtk.Label):
    return [w.get_label() for w in everything(root) if isinstance(w, kind) and w.get_mapped()] if root else []


class Driven(MochiShare):
    def __init__(self):
        super().__init__()
        act = Gio.SimpleAction.new("test", GLib.VariantType.new("s"))
        act.connect("activate", lambda _a, v: self.obey(v.get_string()))
        self.add_action(act)
        self.told = 0

    def named(self, name, kind=Gtk.Widget):
        roots = [self.win.get_visible_dialog(), self.win]
        for w in (w for root in roots if root for w in everything(root)):
            face = [x.get_label() for x in everything(w) if isinstance(x, Gtk.Label)] if isinstance(w, Gtk.Button) else []
            if isinstance(w, kind) and w.get_mapped() and name in (getattr(w, "called", None), *face):
                return w
        raise LookupError(name)

    def obey(self, command):
        what, _, rest = command.partition(":")
        name, _, value = rest.partition("=")
        spot, error = None, ""
        try:
            if what in ("where", "press", "flip", "type", "pick"):
                w = self.named(name) if what != "pick" else self.named("", Gtk.DropDown)
                view = w.get_ancestor(Gtk.Viewport)
                if view:
                    view.scroll_to(w, None)
                if what == "where":
                    _ok, box = w.compute_bounds(self.win)
                    spot = [round(box.get_x() + box.get_width() / 2), round(box.get_y() + box.get_height() / 2)]
                elif what == "press":
                    w.emit("clicked")
                elif what == "flip":
                    w.set_active(not w.get_active())
                elif what == "type":
                    w.set_text(value)
                    w.emit("activate")
        except Exception as err:  # noqa: BLE001 - reported to the test
            error = f"{type(err).__name__}: {err}"
        self.told += 1
        s, coming, going = self.share, *self.share.moves()
        with open(ANSWER + ".new", "w", encoding="utf-8") as fh:
            json.dump({"count": self.told, "error": error, "spot": spot, "way": self.way, "step": self.step, "port": s.port, "key": s.key, "digits": s.code, "code": self.code.text,
                       "door": self.door_open, "says": words(self.win), "dialog": words(self.win.get_visible_dialog()), "side": words(self.side), "folder": s.folder,
                       "items": [i.name for i in s.items.values()], "texts": [(t["text"], t["from"]) for t in s.texts], "here": [g["name"] for g in s.here()],
                       "coming": [(m.name, m.at, m.size, m.state, m.guest) for m in coming], "going": [(m.name, m.at, m.size, m.state, m.guest) for m in going],
                       "own": [self.own.ssid, self.own.password, self.own.address] if self.own else None, "awake": self.held is not None}, fh)
        os.replace(ANSWER + ".new", ANSWER)


if __name__ == "__main__":
    sys.exit(Driven().run([sys.argv[0], *sys.argv[2:]]))
