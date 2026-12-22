"""The dock: pinned apps, then running apps that aren't pinned, then Trash.

Dots under an icon come from Hyprland's real window list (one dot = running,
a wide dot = the focused app). Click: focus the app (again: next window), or
start it. Right-click: new window, its windows, pin/unpin, quit, its own
desktop-file actions.
"""

from gi.repository import Gdk, Gio, GLib, Gtk

import mochi_hypr

from .common import Edge, Keyboard, Layer, LayerShell, clear, label_for, layer_window

TRASH = "trash:///"


class Dock:
    def __init__(self, shell, monitor):
        self.shell = shell
        self.monitor = monitor
        self.win = layer_window(shell.app, "mochi-dock", Layer.TOP, [Edge.BOTTOM], monitor=monitor,
                                exclusive="auto")
        self.revealer = Gtk.Revealer(transition_type=Gtk.RevealerTransitionType.SLIDE_UP,
                                     reveal_child=True)
        self.box = Gtk.Box(spacing=2)
        self.box.add_css_class("dock")
        self.revealer.set_child(self.box)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.hotspot = Gtk.Box(visible=False)
        self.hotspot.add_css_class("dock-hotspot")
        outer.append(self.revealer)
        outer.append(self.hotspot)
        self.win.set_child(outer)
        motion = Gtk.EventControllerMotion()
        motion.connect("enter", lambda *_: self._hover(True))
        motion.connect("leave", lambda *_: self._hover(False))
        self.win.add_controller(motion)
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._key)
        self.win.add_controller(keys)
        self.revealer.connect("notify::child-revealed", lambda *_: self.fit())
        self.hide_source = 0
        self.trash_monitor = None
        self.subs = [("windows", lambda _st: self.render())]
        for key, cb in self.subs:
            shell.hub.on(key, cb)
        self._watch_trash()
        self.apply_prefs()
        self.win.present()

    # ---- preferences: size and auto-hide
    def apply_prefs(self):
        prefs = self.shell.prefs
        if prefs["dock_autohide"]:
            LayerShell.set_exclusive_zone(self.win, 0)
            self.hotspot.set_visible(True)
            self._hover(False)
        else:
            LayerShell.auto_exclusive_zone_enable(self.win)
            self.hotspot.set_visible(False)
            self.revealer.set_reveal_child(True)
        self.revealer.set_transition_duration(0 if prefs["reduced_motion"] else 220)
        self.render()

    def fit(self):
        """GTK windows grow with their content but never shrink by themselves."""
        self.win.set_default_size(1, 1)
        self.win.queue_resize()

    def _hover(self, inside):
        if not self.shell.prefs["dock_autohide"]:
            return
        if self.hide_source:
            GLib.source_remove(self.hide_source)
            self.hide_source = 0
        if inside:
            self.revealer.set_reveal_child(True)
        else:
            def hide():
                self.hide_source = 0
                self.revealer.set_reveal_child(False)
                return False
            self.hide_source = GLib.timeout_add(600, hide)

    # ---- keyboard: Super + D moves focus into the dock
    def focus(self):
        LayerShell.set_keyboard_mode(self.win, Keyboard.EXCLUSIVE)
        self.revealer.set_reveal_child(True)
        first = self.box.get_first_child()
        if first:
            first.grab_focus()

    def release(self):
        LayerShell.set_keyboard_mode(self.win, Keyboard.NONE)
        self._hover(False)

    def _key(self, _ctrl, keyval, _code, _state):
        if keyval == Gdk.KEY_Escape:
            self.release()
            return True
        if keyval in (Gdk.KEY_Left, Gdk.KEY_Right):
            focus = self.win.get_focus()
            step = Gtk.DirectionType.LEFT if keyval == Gdk.KEY_Left else Gtk.DirectionType.RIGHT
            if focus is not None:
                self.box.child_focus(step)
            return True
        return False

    # ---- contents
    def _windows_by_app(self):
        st = self.shell.hub.get("windows") or {}
        groups = {}
        active = (st.get("active") or {}).get("address")
        for c in st.get("clients", []) if st.get("available") else []:
            app = self.shell.app_for_class(c["class"])
            key = app["id"] if app else "class:" + c["class"]
            groups.setdefault(key, {"app": app, "windows": [], "focused": False})
            groups[key]["windows"].append(c)
            if c["address"] == active:
                groups[key]["focused"] = True
        for g in groups.values():
            g["windows"].sort(key=lambda w: w["focus"])
        return groups

    def render(self):
        clear(self.box)
        size = self.shell.prefs["dock_size"]
        running = self._windows_by_app()
        pinned = [a for a in (self.shell.app_by_id(i) for i in self.shell.prefs["pinned"]) if a]
        for app in pinned:
            self.box.append(self._item(app, running.get(app["id"]), size, pinned=True))
        extra = [g for key, g in running.items()
                 if g["app"] is None or g["app"]["id"] not in {a["id"] for a in pinned}]
        if extra:
            self.box.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
            for g in extra:
                self.box.append(self._item(g["app"], g, size, pinned=False))
        self.box.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))
        self.box.append(self._trash_item(size))
        self.fit()

    def _item(self, app, group, size, pinned):
        btn = Gtk.Button()
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        if app and app["icon"]:
            img = Gtk.Image.new_from_gicon(app["icon"])
        else:
            img = Gtk.Image.new_from_icon_name("application-x-executable")
        img.set_pixel_size(size)
        col.append(img)
        dot = Gtk.Box(halign=Gtk.Align.CENTER)
        if group:
            dot.add_css_class("running-dot")
            if group["focused"]:
                dot.add_css_class("focused")
        else:
            dot.add_css_class("no-dot")
        col.append(dot)
        btn.set_child(col)
        name = app["name"] if app else group["windows"][0]["class"]
        state = ""
        if group:
            n = len(group["windows"])
            state = f" — running, {n} window{'s' if n != 1 else ''}" + (", focused" if group["focused"] else "")
        label_for(btn, name + state)
        btn.connect("clicked", lambda *_: self.activate(app, group, btn))
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", lambda *_: self.menu(btn, app, group, pinned))
        btn.add_controller(click)
        return btn

    def activate(self, app, group, btn):
        if LayerShell.get_keyboard_mode(self.win) != Keyboard.NONE:
            self.release()  # came here with Super + D: give the keyboard back
        if group and group["windows"]:
            wins = group["windows"]
            target = wins[1] if group["focused"] and len(wins) > 1 else wins[0]
            self.shell.safely(mochi_hypr.focus_window, target["address"])
        elif app:
            btn.add_css_class("launching")
            GLib.timeout_add(1200, lambda: btn.remove_css_class("launching") and False)
            self.shell.launch(app)

    def menu(self, btn, app, group, pinned):
        menu = Gio.Menu()
        actions = Gio.SimpleActionGroup()

        def add(section, label, name, fn):
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda *_: fn())
            actions.add_action(act)
            section.append(label, "dock." + name)

        top = Gio.Menu()
        if app:
            add(top, "New window", "new", lambda: self.shell.launch(app))
            info = app["info"]
            for i, action in enumerate(info.list_actions() or []):
                add(top, info.get_action_name(action), f"act{i}",
                    lambda a=action: self.shell.launch_action(app, a))
        menu.append_section(None, top)
        if group:
            wins = Gio.Menu()
            for i, w in enumerate(group["windows"][:10]):
                title = (w["title"] or w["class"])[:48]
                add(wins, title, f"win{i}", lambda a=w["address"]: self.shell.safely(mochi_hypr.focus_window, a))
            menu.append_section("Windows", wins)
        bottom = Gio.Menu()
        if app:
            if pinned:
                add(bottom, "Unpin from Dock", "unpin", lambda: self.shell.set_pinned(app["id"], False))
            else:
                add(bottom, "Pin to Dock", "pin", lambda: self.shell.set_pinned(app["id"], True))
        if group:
            count = len(group["windows"])
            add(bottom, "Quit" if count == 1 else f"Quit ({count} windows)", "quit",
                lambda: [self.shell.safely(mochi_hypr.close_window, w["address"]) for w in group["windows"]])
        menu.append_section(None, bottom)
        self._popup(btn, menu, actions)

    def _popup(self, btn, menu, actions):
        btn.insert_action_group("dock", actions)
        pop = Gtk.PopoverMenu.new_from_model(menu)
        pop.set_parent(btn)
        pop.set_position(Gtk.PositionType.TOP)
        pop.connect("closed", lambda p: GLib.idle_add(lambda: p.unparent() and False))
        pop.popup()

    # ---- Trash (Files' trash: same as Nautilus)
    def _watch_trash(self):
        try:
            self.trash_monitor = Gio.File.new_for_uri(TRASH).monitor_directory(Gio.FileMonitorFlags.NONE, None)
            self.trash_monitor.connect("changed", lambda *_: self.render())
        except GLib.Error:
            self.trash_monitor = None

    def _trash_count(self):
        try:
            info = Gio.File.new_for_uri(TRASH).query_info("trash::item-count", Gio.FileQueryInfoFlags.NONE, None)
            return info.get_attribute_uint32("trash::item-count")
        except GLib.Error:
            return None

    def _trash_item(self, size):
        count = self._trash_count()
        btn = Gtk.Button()
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        img = Gtk.Image.new_from_icon_name("user-trash-full" if count else "user-trash")
        img.set_pixel_size(size)
        col.append(img)
        spacer = Gtk.Box()
        spacer.add_css_class("no-dot")
        col.append(spacer)
        btn.set_child(col)
        if count is None:
            label_for(btn, "Trash (not available)")
        else:
            label_for(btn, f"Trash: {count} item{'s' if count != 1 else ''}" if count else "Trash: empty")
        btn.connect("clicked", lambda *_: self.shell.open_uri(TRASH))
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", lambda *_: self._trash_menu(btn, count))
        btn.add_controller(click)
        return btn

    def _trash_menu(self, btn, count):
        menu = Gio.Menu()
        actions = Gio.SimpleActionGroup()
        opener = Gio.SimpleAction.new("open", None)
        opener.connect("activate", lambda *_: self.shell.open_uri(TRASH))
        actions.add_action(opener)
        menu.append("Open Trash", "dock.open")
        empty = Gio.SimpleAction.new("empty", None)
        empty.set_enabled(bool(count))
        empty.connect("activate", lambda *_: self.shell.confirm_empty_trash(count))
        actions.add_action(empty)
        menu.append("Empty Trash…", "dock.empty")
        self._popup(btn, menu, actions)

    def destroy(self):
        for key, cb in self.subs:
            self.shell.hub.off(key, cb)
        if self.trash_monitor:
            self.trash_monitor.cancel()
        self.win.destroy()


def empty_trash():
    """Delete everything in the trash (the same thing Files' "Empty Trash" does)."""
    trash = Gio.File.new_for_uri(TRASH)
    removed = 0
    for info in trash.enumerate_children("standard::name", Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, None):
        child = trash.get_child(info.get_name())
        _delete_tree(child)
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

