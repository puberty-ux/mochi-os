"""The menus of the top bar: Mochi, the current app, Window, Go, Help, you.

Linux apps keep their own File and Edit menus to themselves, so these hold
what works with every app: windows, places, help. Items that can't work right
now (no window, no password on the live USB) are greyed out with the reason.
"""

import os

from gi.repository import Gdk, GLib, Gtk

import mochi_person
import mochi_power

from .common import Popup, clear, column, icon, label_for, line, text

ORDER = ("mochi", "app", "window", "go", "help")
SEPARATOR = None


class Item:
    def __init__(self, label, symbol, run=None, hint="", enabled=True, why="", outline=False, more=None):
        self.label, self.symbol, self.run, self.hint = label, symbol, run, hint
        self.enabled, self.why, self.outline, self.more = enabled, why, outline, more


class Menus(Popup):
    name = "menu"
    namespace = "mochi-menu"
    across, side = "left", 10
    origin = (0.0, 0.0)

    def __init__(self, shell):
        super().__init__(shell)
        self.key = None
        self.bar = None
        self.stack = []

    def build(self):
        self.box = column(css=("glass", "menu"))
        self.box.set_size_request(228, -1)
        return self.box

    # ---- which menu
    def toggle_for(self, key, bar):
        if self.visible and self.key == key and self.bar is bar:
            self.close()
        else:
            self.open_for(key, bar)

    def hover(self, key, bar):
        if self.visible and self.key != key and self.bar is bar:
            self.open_for(key, bar)

    def open_for(self, key, bar):
        if self.visible:
            self.win.set_visible(False)       # straight from one menu to the next
            self.shell.catch(False)
        self.key, self.bar = key, bar
        self._ensure()
        self.stack = []
        self.fill(self.items(key))
        left, right = bar.spot(bar.menu_buttons[key])
        self.across = "left"
        width = bar.monitor.get_geometry().width
        self.side = max(8, min(int(left), width - self.size()[0] - 8)) if key != "user" else 0
        if key == "user":
            self.side = max(8, int(right) - self.size()[0])
        self.top = self.shell.prefs["bar_height"] + 8
        self.origin = (1.0 if key == "user" else 0.0, 0.0)
        self.open(bar.monitor)
        bar.mark(key)
        self.win.set_focus(None)

    def most(self):
        """As big as the biggest of the menus one can get to from here."""
        items = self.items(self.key)
        sizes = [self.natural()]
        for item in items:
            if isinstance(item, Item) and item.more is not None:
                self.fill(item.more(), item.label)
                sizes.append(self.natural())
        if len(sizes) > 1:
            self.fill(items)
        return max(w for w, _h in sizes), max(h for _w, h in sizes)

    def after_close(self):
        if self.bar is not None:
            self.bar.mark(None)

    # ---- drawing
    def fill(self, items, title=None):
        clear(self.box)
        if title:
            back = self._row(Item(title, "caret-left", None, outline=True))
            back.connect("clicked", lambda *_: self.back())
            self.box.append(back)
            self.box.append(line())
        for item in items:
            if item is SEPARATOR:
                self.box.append(line())
                continue
            if isinstance(item, str):
                head = text(item, ("strong",), margin_start=11, margin_top=8, margin_bottom=8)
                self.box.append(head)
                continue
            btn = self._row(item)
            if item.more is not None:
                btn.connect("clicked", lambda _b, i=item: self.deeper(i))
            else:
                btn.connect("clicked", lambda _b, i=item: self.choose(i))
            self.box.append(btn)

    def _row(self, item):
        inner = Gtk.Box(spacing=11)
        inner.append(icon(item.symbol, 16, item.outline))
        inner.append(text(item.label, hexpand=True))
        if item.more is not None:
            inner.append(icon("caret-right", 12, True))
        elif item.hint:
            hint = Gtk.Label(label=item.hint)
            hint.add_css_class("hint")
            inner.append(hint)
        btn = Gtk.Button(child=inner)
        btn.add_css_class("mi")
        btn.set_sensitive(item.enabled)
        label_for(btn, item.label + (f": {item.why}" if item.why and not item.enabled else ""),
                  tip=bool(item.why and not item.enabled))
        point = Gtk.EventControllerMotion()
        point.connect("enter", lambda c, *_: c.get_widget().grab_focus())
        point.connect("leave", lambda *_: self.win.set_focus(None))
        btn.add_controller(point)
        return btn

    def choose(self, item):
        self.close()
        if item.run:
            item.run()

    def deeper(self, item):
        self.stack.append(self.key)
        self.fill(item.more(), item.label)

    def back(self):
        if self.stack:
            self.stack.pop()
            self.fill(self.items(self.key))

    # ---- keyboard
    def on_escape(self):
        if self.stack:
            self.back()
            return True
        return False

    def on_key(self, keyval):
        if keyval in (Gdk.KEY_Down, Gdk.KEY_Up):
            forward = keyval == Gdk.KEY_Down
            if self.win.get_focus() is None:
                child = self.box.get_first_child() if forward else self.box.get_last_child()
                while child is not None and not (isinstance(child, Gtk.Button) and child.get_sensitive()):
                    child = child.get_next_sibling() if forward else child.get_prev_sibling()
                if child is not None:
                    child.grab_focus()
            else:
                self.box.child_focus(Gtk.DirectionType.TAB_FORWARD if forward else Gtk.DirectionType.TAB_BACKWARD)
            return True
        if keyval in (Gdk.KEY_Left, Gdk.KEY_Right) and self.key in ORDER:
            keys = [k for k in ORDER if k in self.bar.menu_buttons]
            step = 1 if keyval == Gdk.KEY_Right else -1
            nxt = keys[(keys.index(self.key) + step) % len(keys)]
            GLib.idle_add(lambda: self.open_for(nxt, self.bar) and False)
            return True
        return False

    # ---- contents
    def items(self, key):
        return getattr(self, "items_" + key)()

    def _settings(self, page=None):
        self.shell.open_settings(page)

    def _power(self, with_logout=False):
        shell, session = self.shell, self.shell.session
        live = mochi_power.is_live()

        def item(key, label, symbol, hint=""):
            ok, why = session.allowed(key, live)
            return Item(label, symbol, lambda: shell.session.ask(key), hint, ok, why)
        out = [item("lock", "Lock", "lock", "Super + L"), item("suspend", "Sleep", "moon")]
        if with_logout:
            out.append(item("logout", "Log out…", "sign-out"))
        return out + [item("reboot", "Restart…", "arrow-clockwise"), item("poweroff", "Shut down…", "power")]

    def items_mochi(self):
        shell = self.shell
        return [Item("About this PC", "info", lambda: self._settings("about")),
                Item("Settings", "gear-fine", self._settings, "Super + I"),
                Item("Software", "bag", lambda: shell.spawn(["gnome-software"])),
                Item("Task Manager", "chart-line-up", lambda: shell.spawn(["mochi-taskmanager"]), "Ctrl + Shift + Esc"),
                SEPARATOR, *self._power()]

    def items_user(self):
        return [mochi_person.name(), Item("Account", "user", lambda: self.shell.spawn(["mochi-gnome-settings", "users"])),
                Item("Settings", "gear-fine", self._settings, "Super + I"), SEPARATOR, *self._power(True)]

    def _active(self):
        st = self.shell.hub.get("windows") or {}
        return st.get("active") if st.get("available") else None

    def items_app(self):
        shell, win = self.shell, self._active()
        app = shell.app_for_class(win["class"]) if win else None
        extra = []
        if self.bar.narrow:
            extra = [SEPARATOR] + [Item(label, symbol, more=lambda k=k: self.items(k)) for k, label, symbol in
                                   (("window", "Window", "app-window"), ("go", "Go", "folder"),
                                    ("help", "Help", "question"))]
        if app is None:
            return [Item("Files", "folder", lambda: shell.desktop_action("files")),
                    Item("Terminal", "terminal", lambda: shell.desktop_action("terminal"), "Super + Enter"),
                    Item("All apps", "squares-four", lambda: shell.launcher.open(self.bar.monitor), "Super + Space"),
                    Item("Change wallpaper", "image", lambda: self._settings("wallpaper")), *extra]
        pinned = app["id"] in shell.prefs["pinned"]
        own = [Item(app["info"].get_action_name(a), "plus", lambda a=a: shell.launch_action(app, a), outline=True)
               for a in (app["info"].list_actions() or [])[:5]]
        windows = [c for c in (shell.hub.get("windows") or {}).get("clients", [])
                   if (shell.app_for_class(c["class"]) or {}).get("id") == app["id"]]
        count = len(windows)
        return [Item("New window", "app-window", lambda: shell.new_window(app)), *own, SEPARATOR,
                Item("Remove from dock" if pinned else "Keep in dock", "push-pin-slash" if pinned else "push-pin",
                     lambda: shell.set_pinned(app["id"], not pinned)),
                Item("App details", "info", lambda: shell.app_details(app)), SEPARATOR,
                Item("Quit" if count < 2 else f"Quit ({count} windows)", "x",
                     lambda: [shell.window("close_window", w["address"]) for w in windows],
                     "Super + Q" if count < 2 else "", outline=True), *extra]

    def items_window(self):
        shell, win = self.shell, self._active()
        address = win["address"] if win else ""

        def act(label, symbol, what, *args, hint=""):
            """One thing to do with the window in front, if there is one and it can be done."""
            ok = win is not None and shell.can(what)
            why = "no window is open here" if win is None else "not in safe graphics"
            run = (lambda: shell.minimise(address)) if what == "minimise" else (
                lambda: shell.window(what, address, *args))
            return Item(label, symbol, run, hint, ok, why)

        def spaces():
            st = shell.hub.get("windows") or {}
            names = shell.prefs["workspace_names"]
            top = max([4] + [w["id"] for w in st.get("workspaces", [])])
            return [Item(names.get(str(n)) or f"Workspace {n}", "stack",
                         lambda n=n: shell.window("send_to_workspace", address, n),
                         f"Super + Shift + {n % 10}", n != win["workspace"], "it is already there")
                    for n in range(1, min(top, 9) + 2)]
        move = act("Move to workspace", "stack", "send_to_workspace")
        move.more = spaces if move.enabled else None
        return [act("Tile left", "columns", "snap", "left"), act("Tile right", "columns", "snap", "right"),
                act("Tile again" if win and win["floating"] and shell.full else "Float", "app-window", "float_window",
                    hint="Super + V"),
                act("Leave full screen" if win and win["fullscreen"] else "Full screen", "corners-out", "fullscreen",
                    hint="Super + F"),
                act("Minimise", "minus", "minimise", hint="Super + M"),
                SEPARATOR, move,
                Item("Overview", "squares-four", lambda: shell.overview.open(self.bar.monitor), "Super + Tab",
                     shell.full, "not in safe graphics")]

    def items_go(self):
        shell = self.shell
        out = [Item("Home", "house", lambda: shell.open_folder(GLib.get_home_dir()))]
        for kind, label, symbol in ((GLib.UserDirectory.DIRECTORY_DOCUMENTS, "Documents", "file-text"),
                                    (GLib.UserDirectory.DIRECTORY_DOWNLOAD, "Downloads", "download-simple"),
                                    (GLib.UserDirectory.DIRECTORY_PICTURES, "Pictures", "image"),
                                    (GLib.UserDirectory.DIRECTORY_MUSIC, "Music", "music-notes"),
                                    (GLib.UserDirectory.DIRECTORY_VIDEOS, "Videos", "film-strip")):
            folder = GLib.get_user_special_dir(kind)
            if folder and os.path.isdir(folder) and folder != GLib.get_home_dir():
                out.append(Item(label, symbol, lambda f=folder: shell.open_folder(f)))
        return out + [SEPARATOR, Item("Trash", "trash", lambda: shell.open_uri("trash:///"))]

    def items_help(self):
        shell = self.shell
        return [Item("All shortcuts", "keyboard", lambda: shell.shortcuts.open(self.bar.monitor), "Super + /"),
                Item("Command tips", "lightbulb", lambda: shell.spawn(["mochi-commands"])),
                Item("Welcome guide", "hand-waving", lambda: shell.spawn(["mochi-welcome", "--force"]))]
