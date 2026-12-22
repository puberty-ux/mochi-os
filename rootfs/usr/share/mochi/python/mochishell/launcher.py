"""The launcher (Super + Space): search, categories, favourites, recent apps.

Typing filters installed apps at once; Enter starts the first match, the
arrow keys walk the grid, Escape closes. Searches also show matching
command tips (e.g. "update", "ip"), and an empty result offers Software.
"""

from gi.repository import Gdk, Gio, GLib, Gtk

import mochi_apps
import mochi_tips

from .common import Popup, clear, label_for

ALL = "All"


class Launcher(Popup):
    namespace = "mochi-launcher"
    halign = Gtk.Align.CENTER
    valign = Gtk.Align.CENTER
    dim = True

    def build(self):
        self.category = ALL
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        panel.add_css_class("panel")
        panel.add_css_class("launcher")
        panel.set_size_request(640, -1)

        self.entry = Gtk.SearchEntry(placeholder_text="Search apps and commands")
        self.entry.add_css_class("search")
        self.entry.update_property([Gtk.AccessibleProperty.LABEL], ["Search apps"])
        self.entry.connect("search-changed", lambda *_: self.render())
        self.entry.connect("activate", lambda *_: self.launch_first())
        # The search entry keeps Esc for itself and reports it as stop-search.
        self.entry.connect("stop-search", lambda *_: self.close())
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._entry_key)
        self.entry.add_controller(keys)
        panel.append(self.entry)

        self.chips = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, max_children_per_line=9,
                                 column_spacing=6, row_spacing=6, homogeneous=False)
        panel.append(self.chips)

        self.scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True)
        self.scroller.set_max_content_height(420)
        self.scroller.set_min_content_height(260)
        self.body = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        self.scroller.set_child(self.body)
        panel.append(self.scroller)

        foot = Gtk.Box(spacing=8)
        hint = Gtk.Label(label="Enter starts · arrows move · right-click for favourites and the dock",
                         xalign=0, hexpand=True, wrap=True)
        hint.add_css_class("caption")
        foot.append(hint)
        more = Gtk.Button(label="Find more apps in Software")
        more.connect("clicked", lambda *_: self.open_software(""))
        foot.append(more)
        panel.append(foot)
        self.grids = []
        return panel

    def before_open(self):
        self.apps = self.shell.apps
        self.entry.set_text("")
        self.category = ALL
        self._chips()
        self.render()

    def after_open(self):
        self.entry.grab_focus()

    # ---- categories
    def _chips(self):
        clear(self.chips)
        present = {a["category"] for a in self.apps}
        group = None
        for name in [ALL] + [c for c in mochi_apps.CATEGORIES if c in present]:
            chip = Gtk.ToggleButton(label=name, active=name == self.category)
            chip.add_css_class("category")
            if group is not None:
                chip.set_group(group)
            group = group or chip
            chip.connect("toggled", self._chip_toggled, name)
            self.chips.append(chip)

    def _chip_toggled(self, chip, name):
        if chip.get_active():
            self.category = name
            self.render()

    # ---- results
    def _grid(self):
        grid = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.SINGLE, max_children_per_line=6,
                           min_children_per_line=4, homogeneous=True, column_spacing=4, row_spacing=4,
                           activate_on_single_click=True)
        grid.connect("child-activated", lambda _g, child: self.start(child.app))
        self.grids.append(grid)
        return grid

    def _tile(self, app):
        child = Gtk.FlowBoxChild()
        child.app = app
        child.add_css_class("launcher-tile")
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        img = Gtk.Image.new_from_gicon(app["icon"]) if app["icon"] else \
            Gtk.Image.new_from_icon_name("application-x-executable")
        img.set_pixel_size(48)
        box.append(img)
        name = Gtk.Label(label=app["name"], ellipsize=3, max_width_chars=14, lines=2, wrap=True,
                         justify=Gtk.Justification.CENTER)
        box.append(name)
        child.set_child(box)
        label_for(child, app["name"] + (f" — {app['comment']}" if app["comment"] else ""))
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", lambda *_: self.menu(child, app))
        child.add_controller(click)
        return child

    def _section(self, title, apps):
        if not apps:
            return
        label = Gtk.Label(label=title, xalign=0)
        label.add_css_class("section")
        self.body.append(label)
        grid = self._grid()
        for a in apps:
            grid.append(self._tile(a))
        self.body.append(grid)

    def results(self):
        query = self.entry.get_text().strip()
        apps = self.apps if self.category == ALL else [a for a in self.apps if a["category"] == self.category]
        return mochi_apps.search(apps, query) if query else apps

    def render(self):
        clear(self.body)
        self.grids = []
        query = self.entry.get_text().strip()
        found = self.results()
        if not query and self.category == ALL:
            by_id = {a["id"]: a for a in self.apps}
            self._section("Favourites", [by_id[i] for i in self.shell.prefs["favourites"] if i in by_id])
            self._section("Recently used", [by_id[i] for i in self.shell.prefs["recent"] if i in by_id][:6])
            self._section("All apps", found)
        else:
            self._section(f"{len(found)} app{'s' if len(found) != 1 else ''}" if query else self.category, found)
        tips = mochi_tips.search(query, limit=3) if len(query) >= 2 else []
        if tips:
            label = Gtk.Label(label="Command tips", xalign=0)
            label.add_css_class("section")
            self.body.append(label)
            for t in tips:
                row = Gtk.Button()
                row.add_css_class("flat")
                box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
                box.append(Gtk.Label(label=t["title"], xalign=0, css_classes=["heading"]))
                cmd = Gtk.Label(label=t["command"], xalign=0, selectable=False, ellipsize=3)
                cmd.add_css_class("monospace")
                box.append(cmd)
                row.set_child(box)
                label_for(row, f"Command tip: {t['title']}. Opens Mochi Commands.")
                row.connect("clicked", lambda *_, q=t["title"]: self.open_commands(q))
                self.body.append(row)
        if query and not found:
            empty = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin_top=16)
            msg = Gtk.Label(label=f"No installed app matches “{query}”.", wrap=True)
            msg.add_css_class("heading")
            empty.append(msg)
            sub = Gtk.Label(label="Software can find and install new apps (Fedora and, if you turn it on, Flathub).",
                            wrap=True, justify=Gtk.Justification.CENTER)
            sub.add_css_class("dim")
            empty.append(sub)
            btn = Gtk.Button(label=f"Search Software for “{query}”", halign=Gtk.Align.CENTER)
            btn.add_css_class("primary")
            btn.connect("clicked", lambda *_: self.open_software(query))
            empty.append(btn)
            self.body.append(empty)
        if query and self.grids:
            first = self.grids[0].get_child_at_index(0)
            if first:
                self.grids[0].select_child(first)  # Enter starts this one

    # ---- keyboard
    def _entry_key(self, _ctrl, keyval, _code, _state):
        if keyval in (Gdk.KEY_Down, Gdk.KEY_Tab) and self.grids:
            first = self.grids[0].get_child_at_index(0)
            if first:
                first.grab_focus()
                return True
        return False

    def launch_first(self):
        if not self.grids:
            return
        selected = self.grids[0].get_selected_children()
        child = selected[0] if selected else self.grids[0].get_child_at_index(0)
        if child is not None:
            self.start(child.app)

    def start(self, app):
        self.close()
        self.shell.launch(app)

    def open_software(self, query):
        self.close()
        args = ["gnome-software"] + ([f"--search={query}"] if query else [])
        self.shell.spawn(args)

    def open_commands(self, query):
        self.close()
        self.shell.spawn(["mochi-commands", "--search", query])

    # ---- right-click: favourites and dock
    def menu(self, child, app):
        menu = Gio.Menu()
        actions = Gio.SimpleActionGroup()
        fav = app["id"] in self.shell.prefs["favourites"]
        pinned = app["id"] in self.shell.prefs["pinned"]
        items = [("open", "Open", lambda: self.start(app)),
                 ("fav", "Remove from Favourites" if fav else "Add to Favourites",
                  lambda: (self.shell.set_favourite(app["id"], not fav), self.render())),
                 ("pin", "Unpin from Dock" if pinned else "Pin to Dock",
                  lambda: self.shell.set_pinned(app["id"], not pinned))]
        for name, label, fn in items:
            act = Gio.SimpleAction.new(name, None)
            act.connect("activate", lambda *_a, f=fn: f())
            actions.add_action(act)
            menu.append(label, "tile." + name)
        child.insert_action_group("tile", actions)
        pop = Gtk.PopoverMenu.new_from_model(menu)
        pop.set_parent(child)
        pop.connect("closed", lambda p: GLib.idle_add(lambda: p.unparent() and False))
        pop.popup()
