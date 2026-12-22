"""The desktop itself: the Mochi wallpaper and its right-click menu."""

import os

from gi.repository import Gdk, Gio, GLib, Gtk

from .common import Edge, Layer, layer_window

WALLPAPERS = {False: "/usr/share/mochi/wallpapers/mochi-light.png",
              True: "/usr/share/mochi/wallpapers/mochi-dark.png"}

MENU = [
    ("terminal", "Open Terminal"),
    ("files", "Open Files"),
    ("wallpaper", "Change wallpaper…"),
    ("display", "Display settings…"),
    ("shortcuts", "Keyboard shortcuts"),
    ("reload", "Reload the desktop"),
]


def wallpaper_path(prefs, dark):
    custom = prefs.get("wallpaper") or ""
    if custom and os.path.isfile(custom):
        return custom
    return WALLPAPERS[dark]


class Desktop:
    def __init__(self, shell, monitor):
        self.shell = shell
        self.win = layer_window(shell.app, "mochi-desktop", Layer.BACKGROUND,
                                [Edge.TOP, Edge.BOTTOM, Edge.LEFT, Edge.RIGHT], monitor=monitor, exclusive=-1)
        self.picture = Gtk.Picture(content_fit=Gtk.ContentFit.COVER, can_shrink=True, hexpand=True, vexpand=True)
        self.picture.set_alternative_text("Desktop wallpaper")
        self.win.set_child(self.picture)
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", self.menu)
        self.picture.add_controller(click)
        actions = Gio.SimpleActionGroup()
        for name, _label in MENU:
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda _a, _p, n=name: shell.desktop_action(n))
            actions.add_action(act)
        self.win.insert_action_group("desk", actions)
        self.current = None
        self.show_wallpaper()
        self.win.present()

    def show_wallpaper(self):
        path = wallpaper_path(self.shell.prefs, self.shell.dark)
        if path != self.current:
            self.current = path
            self.picture.set_filename(path)

    def menu(self, _gesture, _n, x, y):
        model = Gio.Menu()
        for name, label in MENU:
            model.append(label, "desk." + name)
        pop = Gtk.PopoverMenu.new_from_model(model)
        pop.set_parent(self.picture)
        pop.set_has_arrow(False)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        pop.set_pointing_to(rect)
        pop.set_position(Gtk.PositionType.BOTTOM)
        pop.connect("closed", lambda p: GLib.idle_add(lambda: p.unparent() and False))
        pop.popup()

    def destroy(self):
        self.win.destroy()
