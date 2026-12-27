"""Session sheet (Super + Shift + E), confirmations, and the list of shortcuts.

Lock uses hyprlock (through mochi-lock, which refuses on the live USB where
there is no password). Log out, restart, shut down and sleep go through
logind, which asks polkit; anything that ends the session needs a second,
explicit confirmation.
"""

from gi.repository import Gdk, Gtk

import mochi_hypr
import mochi_power

from . import services
from .common import Popup, clear, column, icon, label_for, row, text

ITEMS = [
    ("lock", "Lock", "lock"), ("suspend", "Sleep", "moon"), ("logout", "Log out", "sign-out"),
    ("reboot", "Restart", "arrow-clockwise"), ("poweroff", "Shut down", "power"),
]
NAMES = {key: name for key, name, _ in ITEMS}
ENDS_SESSION = {"logout", "reboot", "poweroff"}


def _wrapped(css, chars=52):
    label = Gtk.Label(wrap=True, max_width_chars=chars, justify=Gtk.Justification.CENTER)
    for c in css:
        label.add_css_class(c)
    return label


class Sheet(Popup):
    """A panel in the middle; the screen behind it dims (a Hyprland layer rule)."""

    across = down = "middle"
    origin = (0.5, 0.5)
    rise = 0


class SessionMenu(Sheet):
    name = "session"
    namespace = "mochi-session"

    def build(self):
        self.buttons = {}
        self.row = row(spacing=10, halign=Gtk.Align.CENTER)
        self.note = _wrapped(("dim", "body"))
        self.question = _wrapped(("title",), 40)
        self.warning = _wrapped(("dim", "body"), 40)
        self.cancel = Gtk.Button(child=Gtk.Label(label="Cancel"))
        self.cancel.add_css_class("chip")
        self.cancel.connect("clicked", lambda *_: self.unconfirm())
        self.go = Gtk.Button(child=Gtk.Label())
        self.go.add_css_class("chip")
        self.go.add_css_class("danger")
        self.go.connect("clicked", lambda *_: self.run(self.pending))
        self.confirm_box = column(self.question, self.warning,
                                  row(self.cancel, self.go, spacing=10, halign=Gtk.Align.CENTER, margin_top=6),
                                  spacing=8, visible=False)
        self.error = _wrapped(("error",))
        self.error.set_visible(False)
        self.pending, self.direct = None, False
        return column(self.row, self.confirm_box, self.note, self.error, spacing=14, css=("glass", "menu", "sheet-panel"))

    def ask(self, key):
        """From a menu: do it, or go straight to the question."""
        if key not in ENDS_SESSION:
            self.run(key)
            return
        self.open()
        self.direct = True
        self.choose(key)

    def before_open(self):
        self.direct = False
        self.unconfirm()
        self.error.set_visible(False)
        clear(self.row)
        live = mochi_power.is_live()
        self.buttons = {}
        for key, name, symbol in ITEMS:
            allowed, why = self.allowed(key, live)
            btn = Gtk.Button(child=column(icon(symbol, 26), Gtk.Label(label=name), spacing=8, valign=Gtk.Align.CENTER))
            btn.add_css_class("power")
            btn.set_sensitive(allowed)
            label_for(btn, name if allowed else f"{name}: {why}", tip=not allowed)
            btn.connect("clicked", lambda _b, k=key: self.choose(k))
            self.buttons[key] = btn
            self.row.append(btn)
        self.note.set_label("Live USB: nothing you do here is saved, and the live user has no password, so locking is "
                            "off." if live else "")
        self.note.set_visible(live)             # (the question hides it)

    def most(self):
        """Room for the buttons and for any of the questions they lead to."""
        sizes = [self.natural()]
        for key in ENDS_SESSION:
            self.wonder(key)
            self.warning.set_label("Better wait: The graphics driver is being installed.\n" + self.warning.get_label())       # it may say so in a moment
            sizes.append(self.natural())
        self.unconfirm()
        return max(w for w, _h in sizes), max(h for _w, h in sizes)

    def after_open(self):
        first = next((b for b in self.buttons.values() if b.get_sensitive()), None)
        if first:
            first.grab_focus()

    @staticmethod
    def allowed(key, live):
        if key == "lock":
            return (not live), "no password on the live USB"
        if key == "logout":
            return True, ""
        answer = mochi_power.can(key)
        if answer in ("yes", "challenge") or answer == "held" and key in ENDS_SESSION:      # the question then says what it would cut off
            return True, ""
        if answer == "held":
            return False, "not now. " + ". ".join(mochi_power.busy())
        return False, "not supported on this PC" if answer == "na" else "not allowed"

    def on_key(self, keyval):
        if keyval in (Gdk.KEY_Left, Gdk.KEY_Right) and not self.confirm_box.get_visible():
            self.row.child_focus(Gtk.DirectionType.LEFT if keyval == Gdk.KEY_Left else Gtk.DirectionType.RIGHT)
            return True
        return False

    def on_escape(self):
        if self.confirm_box.get_visible() and not self.direct:
            self.unconfirm()
            return True
        return False

    def choose(self, key):
        if key not in ENDS_SESSION:
            self.run(key)
            return
        self.wonder(key)
        self.cancel.grab_focus()

    def wonder(self, key):
        """Show the question instead of the buttons."""
        self.pending = key
        self.question.set_label(f"{NAMES[key]} now?")
        warn = "Open apps close, and unsaved work in them is lost."
        if mochi_power.is_live() and key in ("reboot", "poweroff"):
            warn += " Everything on the live USB resets."
        self.warning.set_label(warn)
        if key != "logout":
            services.run_bg(mochi_power.busy, done=lambda why, _error: why and self.pending == key and self.warning.set_label(f"Better wait: {'. '.join(why)}.\n{warn}"))
        self.go.get_child().set_label(NAMES[key])
        self.row.set_visible(False)
        self.note.set_visible(False)
        self.confirm_box.set_visible(True)

    def unconfirm(self):
        self.pending = None
        if self.direct and self.visible:
            self.close()
            return
        self.confirm_box.set_visible(False)
        self.row.set_visible(True)
        self.note.set_visible(bool(self.note.get_label()))

    def run(self, key):
        def done(_r, error):
            if error:
                self.open()
                self.error.set_label(str(error))
                self.error.set_visible(True)
        self.direct = False
        self.close()
        if key == "lock":
            self.shell.spawn(["mochi-lock"])
        elif key == "logout":
            services.run_bg(self._log_out, done=done)
        else:
            services.run_bg(mochi_power.do, key, done=done)

    @staticmethod
    def _log_out():
        if mochi_hypr.available():
            return mochi_hypr.exit_session()
        return mochi_power.log_out()


class Confirm(Sheet):
    """One question, one button that does it."""

    name = "confirm"
    namespace = "mochi-confirm"

    def build(self):
        self.question = _wrapped(("title",), 40)
        self.more = _wrapped(("dim", "body"), 40)
        self.cancel = Gtk.Button(child=Gtk.Label(label="Cancel"))
        self.cancel.add_css_class("chip")
        self.cancel.connect("clicked", lambda *_: self.close())
        self.ok = Gtk.Button(child=Gtk.Label())
        self.ok.add_css_class("chip")
        self.ok.add_css_class("danger")
        self.ok.connect("clicked", lambda *_: (self.close(), self.action()))
        return column(self.question, self.more, row(self.cancel, self.ok, spacing=10, halign=Gtk.Align.CENTER,
                                                    margin_top=6), spacing=8, css=("glass", "menu", "sheet-panel"))

    def ask(self, question, more, button, action):
        self._ensure()
        self.question.set_label(question)
        self.more.set_label(more)
        self.ok.get_child().set_label(button)
        self.action = action
        self.open()
        self.cancel.grab_focus()


SHORTCUTS = [
    ("Apps and search", "Super + Space"), ("Overview of all windows", "Super + Tab"),
    ("Terminal", "Super + Enter"), ("Mochi Settings", "Super + I"),
    ("Quick Settings", "Super + S"), ("Notifications", "Super + N"),
    ("Mochi AI", "Super + A"), ("Move into the dock", "Super + D"),
    ("Lock the screen", "Super + L"), ("Log out, restart, shut down", "Super + Shift + E"),
    ("Close the window", "Super + Q"), ("Minimise the window", "Super + M"),
    ("Full screen", "Super + F"), ("Float / tile the window", "Super + V"),
    ("Move focus", "Super + arrows"), ("Move the window", "Super + Shift + arrows"),
    ("Switch workspace", "Super + 1 … 0"), ("Move window to workspace", "Super + Shift + 1 … 0"),
    ("Clipboard history", "Super + Shift + V"), ("Screenshot of an area", "Print"),
    ("Screenshot of the screen", "Shift + Print"), ("Record the screen", "Super + Shift + P"),
    ("Magnifier", "Super + plus / minus"), ("Screen reader", "Super + Alt + S"),
    ("AI Boost on/off", "Super + Shift + R"),
    ("Task Manager", "Ctrl + Shift + Esc"), ("This list", "Super + /"),
]


class Shortcuts(Sheet):
    name = "shortcuts"
    namespace = "mochi-shortcuts"

    def build(self):
        grid = Gtk.Grid(column_spacing=22, row_spacing=9)
        half = (len(SHORTCUTS) + 1) // 2
        for i, (what, keys) in enumerate(SHORTCUTS):
            col, line = (0, i) if i < half else (2, i - half)
            grid.attach(text(what), col, line, 1, 1)
            key = Gtk.Label(label=keys, halign=Gtk.Align.START)
            key.add_css_class("key")
            grid.attach(key, col + 1, line, 1, 1)
        return column(text("Keyboard shortcuts", ("page-title",)), grid,
                      text("Super is the Windows key. Esc closes this list.", ("small", "dim")), spacing=16,
                      css=("glass", "menu", "sheet-panel"))
