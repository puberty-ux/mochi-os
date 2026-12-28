"""The Settings window: a few groups on the left, on the right the open one, with a tab for each of its pages.

Every control changes the real thing at once, through the same modules the
desktop uses; the desktop follows while you drag. Each page about Mochi's own
look has "Restore defaults". Pages for things a PC doesn't have say so.
"""

import copy
import sys

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gdk, Gio, GLib, Gtk  # noqa: E402

import mochi_pages  # noqa: E402
import mochi_prefs  # noqa: E402
import mochi_theme  # noqa: E402
import mochi_ui as ui  # noqa: E402
from mochi_tiles import tiles  # noqa: E402

from . import care, desk, drawing, language, look, system  # noqa: E402

PAGES = mochi_pages.PAGES
# Pages whose settings can go back to Mochi's own, and the settings they hold.
RESTORES = {"appearance": ("appearance",), "glass": ("glass",), "wallpaper": ("wallpaper", "desktop"),
            "icons": ("icons",), "topbar": ("topbar",), "dock": ("dock",), "motion": ("motion",), "access": ("access",), "graphics": ("graphics",),
            "power": ("power",)}
ALSO = {"appearance": ("icons",)}            # settings of another page that this one shows too
OPACITY = {"dock": "dock", "topbar": "bar"}  # pages that show how see-through one part is


class Settings(Adw.Application):
    def __init__(self, page=None, command_line=False):
        flags = Gio.ApplicationFlags.HANDLES_COMMAND_LINE if command_line else Gio.ApplicationFlags.DEFAULT_FLAGS
        super().__init__(application_id="org.mochi.Settings", flags=flags)
        self.first_page = page
        self.for_app = None                  # --app ID: whose icon to change
        self.way_back = None                 # the last message with "Undo"
        self.connect("activate", lambda *_: self.present_window(self.first_page))
        if command_line:
            # A second `mochi-settings --page x` lands here in the running copy.
            self.connect("command-line", self.on_command_line)

    def on_command_line(self, _app, cmdline):
        page, self.for_app = arguments(cmdline.get_arguments()[1:])
        self.present_window(page or self.first_page)
        return 0

    def present_window(self, page):
        if self.get_active_window() is None:
            self.build()
        if page and page in mochi_pages.KEYS and page != self.current or self.for_app:
            self.show_page(page or self.current)
        self.win.present()

    # ---- the window
    def build(self):
        self.win = Adw.ApplicationWindow(application=self, title="Settings", default_width=1140, default_height=712)
        self.win.set_size_request(360, 320)
        self.current = None
        self.live = []                       # what the open page wants to know: fn(prefs, theme)
        self.leave = []                      # what to stop when it closes
        self.dress = ui.Dress(self.win, extra=self.more_css, changed=self.follow)
        self.nav, self.groups = {}, {}       # the names in the list: every page (when somebody searches), and the groups
        self.find = Gtk.Entry(placeholder_text="Find a setting", primary_icon_name="mochi-magnifying-glass-line-symbolic")
        self.find.add_css_class("find")
        ui.name_it(self.find, "Find a setting")
        self.find.connect("changed", lambda *_: self.filter())
        self.find.connect("activate", lambda *_: self.open_first())
        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self.find_key)
        self.find.add_controller(keys)
        self.list = ui.box(vertical=True, spacing=1)
        for key, title, symbol, pages in mochi_pages.GROUPS:
            self.groups[key] = self.name_in_list(title, symbol, pages[0])
        for key, title, symbol, _words in PAGES:
            where = mochi_pages.GROUP_OF[key][1]
            self.nav[key] = self.name_in_list(title, symbol, key, where if where != title else "")
            self.nav[key].set_visible(False)
        self.groups["net"].set_margin_top(12)
        self.nothing = ui.label("Nothing here is called that.", "dim", "small", wrap=True, margin_start=12, margin_top=8)
        self.nothing.set_visible(False)
        pages = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
        pages.set_child(ui.box(self.list, self.nothing, vertical=True))
        self.pages = pages
        # The window gets its real size after it has opened (smaller on a small screen): look again then.
        pages.get_vadjustment().connect("notify::page-size", lambda *_: GLib.idle_add(self.show_chosen))
        side = ui.box(self.find, pages, vertical=True, spacing=8, css=("side",))
        side.set_size_request(224, -1)
        side.set_hexpand(False)              # whatever the names in it would like
        self.side = side

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.SLIDE_LEFT, hexpand=True, vexpand=True)
        self.stack.add_css_class("sheet")
        self.toasts = Adw.ToastOverlay(child=self.stack, hexpand=True, vexpand=True)
        self.menu_btn = ui.button(ui.icon("list", 15), self.toggle_side, "Pages", ("wb",))
        self.menu_btn.set_visible(False)
        body = ui.box(side, self.toasts, vexpand=True)
        bar = ui.title_bar(self.win, "gear-fine", "Settings", self.menu_btn)
        self.win.set_content(ui.box(bar, body, vertical=True))
        narrow = Adw.Breakpoint.new(Adw.BreakpointCondition.parse("max-width: 720sp"))
        narrow.add_setter(side, "visible", False)
        narrow.add_setter(self.menu_btn, "visible", True)
        self.win.add_breakpoint(narrow)
        self.serial, self.tabs = 0, None
        shortcut = Gtk.ShortcutController()
        shortcut.add_shortcut(Gtk.Shortcut.new(Gtk.ShortcutTrigger.parse_string("<Control>f"),
                                               Gtk.CallbackAction.new(lambda *_: self.find.grab_focus())))
        self.win.add_controller(shortcut)
        self.show_page(self.first_page or "home")

    def more_css(self, t):
        """Icon tiles in this window, and the pages' own small styles."""
        out = [tiles(t, (28, 38, 44, 52)), look.css(t), desk.css(t), drawing.css(t)]
        for style in ("mono", "colour", "accent"):
            out.append(tiles(t, (44,), style, f".try-{style} "))
        return "\n".join(out)

    def name_in_list(self, title, symbol, page, where=""):
        inside = ui.box(ui.icon(symbol, 18, line=symbol == "bluetooth"), ui.label(title, hexpand=True), spacing=11)
        if where:
            inside.append(ui.label(where, "dim", "small"))
        btn = ui.button(inside, lambda: self.show_page(page), title, ("nav",), tip=False)
        btn.set_valign(Gtk.Align.FILL)
        self.list.append(btn)
        return btn

    def toggle_side(self):
        self.side.set_visible(not self.side.get_visible())

    def toast(self, text):
        self.toasts.add_toast(Adw.Toast(title=GLib.markup_escape_text(str(text)), timeout=4))

    # ---- finding a page
    def filter(self):
        query = self.find.get_text().strip()
        hits = [p[0] for p in mochi_pages.find(query)] if query else []
        for key, btn in self.nav.items():
            btn.set_visible(key in hits)
        for btn in self.groups.values():
            btn.set_visible(not query)
        self.nothing.set_visible(bool(query and not hits))
        self.hits = hits

    def open_first(self):
        if self.find.get_text().strip() and self.hits:
            self.show_page(self.hits[0])

    def find_key(self, _c, keyval, _code, _state):
        if keyval == Gdk.KEY_Escape and self.find.get_text():
            self.find.set_text("")
            return True
        return False

    # ---- pages
    def show_page(self, key):
        """Build a page fresh, so it always shows how things are now."""
        old = self.stack.get_visible_child()
        for stop in self.leave:
            stop()
        self.live, self.leave = [], []
        order = mochi_pages.KEYS
        forward = self.current is None or order.index(key) >= order.index(self.current)
        same, self.current = key == self.current, key
        group, title, _symbol, tabs = mochi_pages.GROUP_OF[key]
        for k, btn in (*self.nav.items(), *self.groups.items()):
            (btn.add_css_class if k in (key, group) else btn.remove_css_class)("on")
        GLib.idle_add(self.show_chosen)
        head = ui.box(ui.label("Settings" if key == "home" else title, "page-title", hexpand=True))
        head.set_size_request(-1, 34)
        if key in RESTORES:
            self.reset = ui.chip("Restore defaults", self.restore, "arrow-clockwise")
            head.append(self.reset)

            def offer(*_):
                prefs = self.prefs
                self.reset.set_visible(any(prefs[k] != v for k, v in own_values(key, prefs).items()) or bool(desk.shared_values(key)))
            self.leave.append(desk.shared_watch(key, offer))
            self.on_change(offer)
        page = ui.box(head, vertical=True, spacing=20, css=("page",))
        focus = self.win.get_focus()
        from_tab = self.tabs is not None and focus is not None and focus.is_ancestor(self.tabs)
        self.tabs = None
        if len(tabs) > 1:
            self.tabs = ui.segments([(k, mochi_pages.TABS.get(k, mochi_pages.TITLES[k])) for k in tabs], key, self.show_page, title)
            # On a narrow window they can be pushed sideways.
            row = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.EXTERNAL, vscrollbar_policy=Gtk.PolicyType.NEVER,
                                     propagate_natural_width=True, halign=Gtk.Align.START)
            row.set_child(self.tabs)
            page.append(row)
        module = next(m for m in (look, desk, system, care, language) if hasattr(m, "page_" + key))
        getattr(module, "page_" + key)(self, page)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        scroller.set_child(page)
        self.serial += 1
        self.stack.add_named(scroller, str(self.serial))
        self.stack.set_transition_duration(0 if same or old is None else mochi_theme.ms(self.theme, 260))
        self.stack.set_visible_child_full(str(self.serial), Gtk.StackTransitionType.SLIDE_LEFT if forward
                                          else Gtk.StackTransitionType.SLIDE_RIGHT)
        if old is not None:
            GLib.timeout_add(400, lambda: self.stack.remove(old) or ui.let_go(old))
        if same and old is not None:         # rebuilt in place: stay where the person was reading
            at = old.get_vadjustment().get_value()
            GLib.idle_add(lambda: scroller.get_vadjustment().set_value(at) and False)
        self.scroller = scroller
        if from_tab and self.tabs is not None:               # with the keyboard, too, one goes on from the same tab
            self.tabs.buttons[key].grab_focus()

    def chosen(self):
        """The open page's name in the list: its group, or itself when somebody searches."""
        btn = self.nav[self.current]
        return btn if btn.get_visible() else self.groups[mochi_pages.GROUP_OF[self.current][0]]

    def show_chosen(self):
        """That name is never cut off at the end of the list."""
        if self.current in self.nav:
            self.pages.get_child().scroll_to(self.chosen(), None)
        return False

    def refresh(self):
        self.show_page(self.current)

    def restore(self):
        """Mochi's own values for this page, with a way back."""
        page, own = self.current, own_values(self.current, self.prefs)
        before, shared = {k: self.prefs[k] for k in own}, desk.shared_values(page)
        self.save(**own)
        desk.shared_restore(page)
        if page == "access":
            desk.reader_off()
        toast = Adw.Toast(title="Mochi's own settings are back", button_label="Undo", timeout=8)
        toast.connect("button-clicked", lambda *_: (self.save(**before), desk.shared_restore(page, shared), self.refresh()))
        if self.way_back is not None:        # messages wait for each other: its "Undo" would be about the page before
            self.way_back.dismiss()
        self.way_back = toast
        self.toasts.add_toast(toast)
        self.refresh()

    # ---- settings
    @property
    def prefs(self):
        return self.dress.prefs

    @property
    def theme(self):
        return self.dress.theme

    def save(self, **changes):
        """Save; the desktop (and this window) follow the file."""
        self.dress.follow(mochi_prefs.update(**changes))

    def on_change(self, fn):
        """fn(prefs, theme) now, and after every change while this page is open."""
        self.live.append(fn)
        fn(self.prefs, self.theme)

    def follow(self, prefs, theme):
        for fn in list(getattr(self, "live", ())):
            fn(prefs, theme)


def own_values(page, prefs):
    """{setting: Mochi's own value} for everything a page shows."""
    own = {k: copy.deepcopy(d) for k, (d, _check, on) in mochi_prefs.SCHEMA.items() if on in RESTORES[page] or k in ALSO.get(page, ())}
    if page in OPACITY:
        glass = {part: {k: v for k, v in values.items() if (part, k) != (OPACITY[page], "opacity")}
                 for part, values in prefs["glass"].items()}
        own["glass"] = {part: values for part, values in glass.items() if values}
    if page == "access" and prefs["performance"] == "low":       # its switch for the mode that the Graphics page has, too
        own["performance"] = "auto"
    return own


def arguments(args):
    """(page, app) from the command line."""
    def after(name):
        return args[args.index(name) + 1] if name in args and args.index(name) + 1 < len(args) else None
    page = after("--page")
    return mochi_pages.RENAMED.get(page, page), after("--app")


def main(argv):
    page, _app = arguments(argv)
    if page and page not in mochi_pages.KEYS:
        print(f"mochi-settings: unknown page '{page}'. Pages: " + ", ".join(mochi_pages.KEYS), file=sys.stderr)
        return 2
    return Settings(page, command_line=True).run([sys.argv[0], *argv])
