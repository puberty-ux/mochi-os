"""The launcher (Super + Space): search, favourites, categories, recent apps.

Typing searches apps, Settings pages, files by name and command tips at once.
The text field always keeps the keyboard: arrows move the highlight, Enter
opens it, Escape closes. An empty result offers Software.
"""

import os

from gi.repository import Gdk, GLib, Gtk

import mochi_apps
import mochi_files
import mochi_pages
import mochi_person
import mochi_power
import mochi_tips
from mochi_tiles import tile

from .bar import avatar
from .common import Popup, clear, column, context_menu, icon, icon_button, label_for, row, text

FAVOURITES, ALL = "Favourites", "All apps"
SYMBOLS = {FAVOURITES: "star", ALL: "squares-four", "Internet": "globe", "Graphics": "image",
           "Multimedia": "play-circle", "Productivity": "file-text", "Utilities": "wrench",
           "System": "gear-fine", "Development": "code", "AI": "sparkle"}
COLUMNS = 5


class Launcher(Popup):
    name = "launcher"
    namespace = "mochi-launcher"
    across, side = "left", 126
    down, top = "bottom", 104
    origin = (0.1, 1.0)
    grow, rise = 0.94, 18
    motion = "launcher"

    def __init__(self, shell):
        super().__init__(shell)
        self.files = mochi_files.Index()
        self.category = FAVOURITES
        self.hits = []          # what can be chosen now: (widget, function), in order
        self.chosen = -1
        self.stale = True

    def build(self):
        self.entry = Gtk.Entry(hexpand=True, placeholder_text="Search apps, files and settings")
        self.entry.add_css_class("search")
        self.entry.update_property([Gtk.AccessibleProperty.LABEL], ["Search apps, files and settings"])
        self.entry.connect("changed", lambda *_: self.render())
        self.entry.connect("activate", lambda *_: self.open_chosen())
        keys = Gtk.EventControllerKey()
        keys.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        keys.connect("key-pressed", self._entry_key)
        self.entry.add_controller(keys)
        hint = Gtk.Label(label="Super + Space", valign=Gtk.Align.CENTER)
        hint.add_css_class("key")
        head = row(icon("magnifying-glass", 18, True), self.entry, hint, spacing=12, css=("card", "search-box"))

        self.cats = column(spacing=2, hexpand=False)
        self.cats.set_size_request(164, -1)
        self.cat_buttons = {}
        for name in (FAVOURITES, ALL, *mochi_apps.CATEGORIES):
            inner = row(icon(SYMBOLS[name], 18), text(name, hexpand=True), spacing=11)
            btn = Gtk.Button(child=inner)
            btn.add_css_class("cat")
            btn.connect("clicked", lambda _b, n=name: self.pick_category(n))
            self.cat_buttons[name] = btn
            self.cats.append(btn)

        self.body = column(spacing=6)
        self.scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True, hexpand=True)
        self.scroller.set_child(self.body)
        middle = row(self.cats, self.scroller, spacing=12, margin_top=12, vexpand=True)

        foot = row(avatar(34, 18), text(mochi_person.name(), ("strong",), hexpand=True, margin_start=12), spacing=8,
                   margin_top=8, margin_start=6)
        self.power = {}
        for key, symbol, tip in (("settings", "gear-fine", "Mochi Settings"), ("lock", "lock", "Lock (Super + L)"),
                                 ("reboot", "arrow-clockwise", "Restart…"), ("poweroff", "power", "Shut down…")):
            btn = icon_button(symbol, tip, lambda k=key: self._foot(k), ("round",))
            self.power[key] = btn
            foot.append(btn)
        panel = column(head, middle, foot, css=("glass", "launcher"))
        self.panel = panel
        return panel

    def _foot(self, key):
        self.close()
        if key == "settings":
            self.shell.open_settings()
        else:
            self.shell.session.ask(key)

    # ---- place: beside the desktop icons, above the dock, smaller on small screens
    def fit(self):
        wide, high = self.screen()
        prefs = self.shell.prefs
        dock = self.shell.dock_on(self.monitor)
        side = prefs["dock_position"]
        room = round(dock.depth()) + 12 if dock else 0
        self.across = "right" if side == "right" else "left"
        self.top = room + 12 if side == "bottom" and room else 24
        self.side = room + 14 if side != "bottom" and room else min(126, max(14, (wide - 720) // 2))
        self.origin = {"bottom": (0.1, 1.0), "left": (0.0, 0.5), "right": (1.0, 0.5)}[side]
        width = min(720, wide - 28)
        height = min(636 if high > 800 else 560, high - self.top - prefs["bar_height"] - 14)
        self.panel.set_size_request(width, height)

    def before_open(self):
        self.fit()
        self.files.refresh(lambda: GLib.idle_add(lambda: self.visible and self.query and self.render() and False))
        self.category = FAVOURITES
        self.stale = True
        if self.query:
            self.entry.set_text("")       # renders
        else:
            self.render()
        live = mochi_power.is_live()
        for key in ("lock", "reboot", "poweroff"):
            ok, why = self.shell.session.allowed(key, live)
            self.power[key].set_sensitive(ok)
            if not ok:
                label_for(self.power[key], f"{key.capitalize()}: {why}")

    def after_open(self):
        self.entry.grab_focus()

    @property
    def query(self):
        return self.entry.get_text().strip()

    def pick_category(self, name):
        self.category = name
        if self.query:
            self.entry.set_text("")
        else:
            self.render()
        self.entry.grab_focus()

    # ---- contents
    def render(self):
        if self.win is None:
            return
        query = self.query
        for name, btn in self.cat_buttons.items():
            (btn.add_css_class if name == self.category and not query else btn.remove_css_class)("on")
        clear(self.body)
        self.hits, self.chosen, self.grids = [], -1, []
        if query:
            self._results(query)
        else:
            self._browse()
        self.scroller.get_vadjustment().set_value(0)
        if query and self.hits:
            self.choose(0)

    def _browse(self):
        apps, by_id = self.shell.apps, self.shell.apps_by_id
        prefs = self.shell.prefs
        if self.category == FAVOURITES:
            favourites = [by_id[i] for i in prefs["favourites"] if i in by_id]
            recent = [by_id[i] for i in prefs["recent"] if i in by_id and i not in prefs["favourites"]][:COLUMNS]
            if favourites:
                self._grid(favourites)
            else:
                self._message("No favourites yet", "Right-click any app and choose Add to favourites.")
            if recent:
                self._heading("Recent")
                self._grid(recent)
        elif self.category == ALL:
            self._grid(apps)
        else:
            some = [a for a in apps if a["category"] == self.category]
            if some:
                self._grid(some)
            else:
                self._message(f"No {self.category} apps", "Software has thousands more.")

    def _results(self, query):
        apps = mochi_apps.search(self.shell.apps, query)
        pages = mochi_pages.find(query)[:3]
        files = self.files.search(query)
        tips = mochi_tips.search(query, limit=3) if len(query) >= 2 else []
        if apps:
            self._heading(f"{len(apps)} app{'s' if len(apps) != 1 else ''}")
            self._grid(apps[:15])
        if pages:
            self._heading("Settings")
            for key, title, symbol, _w in pages:
                self._row(icon(symbol, 18), title, "Mochi Settings",
                          lambda k=key: (self.close(), self.shell.open_settings(k)))
        if files:
            self._heading("Files")
            home = os.path.expanduser("~")
            for path, is_dir in files:
                where = os.path.dirname(path).replace(home, "Home", 1)
                self._row(tile(26, key="folder" if is_dir else "file"), os.path.basename(path), where,
                          lambda p=path: (self.close(), self.shell.open_folder(p)))
        if tips:
            self._heading("Command tips")
            for t in tips:
                self._row(icon("terminal", 18), t["title"], t["command"],
                          lambda q=t["title"]: (self.close(), self.shell.spawn(["mochi-commands", "--search", q])),
                          mono=True)
        if not (apps or pages or files):
            self._message(f"Nothing here matches “{query}”", "Software can find and install new apps.")
            btn = Gtk.Button(child=Gtk.Label(label=f"Search Software for “{query}”"), halign=Gtk.Align.CENTER)
            btn.add_css_class("chip")
            run = self._software(query)
            btn.connect("clicked", lambda *_: run())
            self.body.append(btn)
            self.hits.append((btn, run))

    def _software(self, query):
        return lambda: (self.close(), self.shell.spawn(["gnome-software", f"--search={query}"]))

    def _heading(self, title):
        self.body.append(text(title, ("section",), margin_start=8, margin_top=6, margin_bottom=2))

    def _message(self, title, more):
        self.body.append(column(text(title, ("title",), xalign=.5), text(more, ("dim",), xalign=.5, lines=2),
                                spacing=6, margin_top=70, margin_bottom=12))

    def _grid(self, apps):
        grid = Gtk.Grid(column_homogeneous=True, column_spacing=0, row_spacing=6)
        first = len(self.hits)
        for n, app in enumerate(apps):
            btn = self._app(app)
            grid.attach(btn, n % COLUMNS, n // COLUMNS, 1, 1)
            self.hits.append((btn, lambda a=app: self.start(a)))
        for n in range(len(apps), COLUMNS):          # keep the columns narrow with few apps
            grid.attach(Gtk.Box(), n, 0, 1, 1)
        self.grids.append((first, len(self.hits)))
        self.body.append(grid)

    def _app(self, app):
        shell = self.shell
        picture = tile(56, app=app, custom=shell.prefs["icon_custom"], own=shell.theme.icons == "theme")
        name = text(app["short"], xalign=.5, chars=16)
        btn = Gtk.Button(child=column(picture, name, spacing=8), focus_on_click=False)
        btn.add_css_class("app")
        btn.said = app["name"]
        label_for(btn, app["name"] + (f": {app['comment']}" if app["comment"] else ""),
                  tip=bool(app["comment"]) or app["short"] != app["name"])       # the name alone is under the icon already
        btn.connect("clicked", lambda *_: self.start(app))
        click = Gtk.GestureClick(button=3)
        click.connect("pressed", lambda g, *_: self.menu(g.get_widget(), app))
        btn.add_controller(click)
        return btn

    def _row(self, picture, title, more, run, mono=False):
        names = column(text(title, ("strong",)), text(more, ("dim", "mono" if mono else "small")), hexpand=True)
        picture.set_size_request(26, 26)
        btn = Gtk.Button(child=row(picture, names, spacing=12), focus_on_click=False)
        btn.add_css_class("result")
        btn.said = title
        label_for(btn, f"{title}, {more}", tip=False)
        btn.connect("clicked", lambda *_: run())
        self.body.append(btn)
        self.hits.append((btn, run))

    # ---- the highlight
    def choose(self, index):
        if 0 <= self.chosen < len(self.hits):
            self._mark(self.hits[self.chosen][0], False)
        self.chosen = index
        if 0 <= index < len(self.hits):
            widget = self.hits[index][0]
            self._mark(widget, True)
            # For screen readers. (GTK doesn't tell them about an "active descendant", and PyGObject 3.58 keeps every
            # widget that it hands on that way: 20 KiB for each letter typed.)
            self.entry.announce(getattr(widget, "said", "Search Software"), Gtk.AccessibleAnnouncementPriority.MEDIUM)
            ok, box = widget.compute_bounds(self.body)
            if ok:
                view = self.scroller.get_vadjustment()
                top, bottom = box.get_y(), box.get_y() + box.get_height()
                if top < view.get_value():
                    view.set_value(max(0, top - 30))
                elif bottom > view.get_value() + view.get_page_size():
                    view.set_value(bottom - view.get_page_size() + 6)

    @staticmethod
    def _mark(widget, on):
        if on:
            widget.set_state_flags(Gtk.StateFlags.SELECTED, False)
            widget.add_css_class("on")
        else:
            widget.unset_state_flags(Gtk.StateFlags.SELECTED)
            widget.remove_css_class("on")

    def _entry_key(self, _ctrl, keyval, _code, state):
        if keyval == Gdk.KEY_Escape:
            self.close()
            return True
        grid = next((g for g in self.grids if g[0] <= self.chosen < g[1]), None)
        if keyval in (Gdk.KEY_Down, Gdk.KEY_Tab) and not state & Gdk.ModifierType.SHIFT_MASK:
            if self.chosen < 0:
                self.choose(0)
            elif grid and keyval == Gdk.KEY_Down:
                self.choose(min(self.chosen + COLUMNS, max(grid[1] - 1, self.chosen)) if self.chosen + COLUMNS < grid[1]
                            else min(grid[1], len(self.hits) - 1))
            else:
                self.choose(min(self.chosen + 1, len(self.hits) - 1))
            return True
        if keyval in (Gdk.KEY_Up, Gdk.KEY_ISO_Left_Tab):
            self.choose(max(self.chosen - (COLUMNS if grid and keyval == Gdk.KEY_Up and
                                           self.chosen - COLUMNS >= grid[0] else 1), 0))
            return True
        if keyval in (Gdk.KEY_Left, Gdk.KEY_Right) and grid and not self.query:
            self.choose(max(0, min(len(self.hits) - 1, self.chosen + (1 if keyval == Gdk.KEY_Right else -1))))
            return True
        if keyval in (Gdk.KEY_Page_Down, Gdk.KEY_Page_Up) and not self.query:
            names = list(self.cat_buttons)
            step = 1 if keyval == Gdk.KEY_Page_Down else -1
            self.pick_category(names[(names.index(self.category) + step) % len(names)])
            return True
        return False

    def open_chosen(self):
        if 0 <= self.chosen < len(self.hits):
            self.hits[self.chosen][1]()

    def start(self, app):
        self.close()
        self.shell.launch(app)

    def describe(self):
        """What the tests read: the query and the titles found, in order."""
        titles = [btn.said for btn, _run in self.hits if hasattr(btn, "said")]
        return {"category": self.category, "query": self.query if self.win else "", "hits": len(self.hits),
                "titles": titles, "first": titles[0] if titles else ""}

    # ---- right-click
    def menu(self, btn, app):
        shell, aid = self.shell, app["id"]
        fav, pinned = aid in shell.prefs["favourites"], aid in shell.prefs["pinned"]
        info = app["info"]
        pop = context_menu(btn, [
            [("Open", lambda: self.start(app))]
            + [(info.get_action_name(a), lambda a=a: (self.close(), shell.launch_action(app, a)))
               for a in (info.list_actions() or [])[:5]],
            [("Remove from favourites" if fav else "Add to favourites",
              lambda: (shell.set_favourite(aid, not fav), self.render())),
             ("Remove from dock" if pinned else "Keep in dock", lambda: shell.set_pinned(aid, not pinned))],
            [("Change icon…", lambda: (self.close(), shell.open_settings("icons", app=aid))),
             ("App details", lambda: (self.close(), shell.app_details(app)))],
        ], side=Gtk.PositionType.BOTTOM)
        pop.connect("closed", lambda *_: GLib.idle_add(lambda: self.visible and self.entry.grab_focus() and False))
