"""Session menu (Super + Shift + E) and the keyboard-shortcuts sheet (Super + /).

Lock uses hyprlock (through mochi-lock, which refuses on the live USB where
there is no password). Log out, restart, shut down and suspend go through
logind, which asks polkit; anything that ends the session needs a second,
explicit confirmation.
"""

from gi.repository import Gdk, Gtk

import mochi_hypr
import mochi_power

from . import services
from .common import Popup, clear, label_for

ITEMS = [
    ("lock", "Lock", "system-lock-screen-symbolic"),
    ("suspend", "Sleep", "weather-clear-night-symbolic"),
    ("logout", "Log out", "system-log-out-symbolic"),
    ("reboot", "Restart", "system-reboot-symbolic"),
    ("poweroff", "Shut down", "system-shutdown-symbolic"),
]
ENDS_SESSION = {"logout", "reboot", "poweroff"}


class SessionMenu(Popup):
    namespace = "mochi-session"
    halign = Gtk.Align.CENTER
    valign = Gtk.Align.CENTER
    dim = True

    def build(self):
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        panel.add_css_class("panel")
        panel.add_css_class("session-card")
        self.title = Gtk.Label(label="Session")
        self.title.add_css_class("title")
        panel.append(self.title)
        self.row = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER)
        panel.append(self.row)
        self.note = Gtk.Label(wrap=True, max_width_chars=56, justify=Gtk.Justification.CENTER)
        self.note.add_css_class("dim")
        panel.append(self.note)
        self.confirm_box = Gtk.Box(spacing=10, halign=Gtk.Align.CENTER, visible=False)
        self.confirm_label = Gtk.Label(wrap=True)
        self.confirm_label.add_css_class("heading")
        self.cancel = Gtk.Button(label="Cancel")
        self.cancel.connect("clicked", lambda *_: self.unconfirm())
        self.go = Gtk.Button()
        self.go.add_css_class("danger")
        self.go.connect("clicked", lambda *_: self.run(self.pending))
        self.confirm_box.append(self.confirm_label)
        self.confirm_box.append(self.cancel)
        self.confirm_box.append(self.go)
        panel.append(self.confirm_box)
        self.error = Gtk.Label(wrap=True, visible=False, max_width_chars=56)
        self.error.add_css_class("error")
        panel.append(self.error)
        self.pending = None
        return panel

    def before_open(self):
        self.unconfirm()
        self.error.set_visible(False)
        clear(self.row)
        live = mochi_power.is_live()
        self.buttons = {}
        for key, text, icon in ITEMS:
            allowed, why = self.allowed(key, live)
            btn = Gtk.Button()
            btn.add_css_class("session-button")
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, valign=Gtk.Align.CENTER)
            box.append(Gtk.Image.new_from_icon_name(icon))
            box.append(Gtk.Label(label=text))
            btn.set_child(box)
            btn.set_sensitive(allowed)
            label_for(btn, text if allowed else f"{text}: {why}")
            btn.connect("clicked", lambda _b, k=key: self.choose(k))
            self.buttons[key] = btn
            self.row.append(btn)
        self.note.set_label("Live USB: nothing you do here is saved, and the live user has no password, "
                            "so locking is off." if live else "Esc closes this menu.")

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
        if answer in ("yes", "challenge"):
            return True, ""
        return False, "not supported on this PC" if answer == "na" else "not allowed"

    def on_key(self, keyval):
        if keyval in (Gdk.KEY_Left, Gdk.KEY_Right) and not self.confirm_box.get_visible():
            self.row.child_focus(Gtk.DirectionType.LEFT if keyval == Gdk.KEY_Left else Gtk.DirectionType.RIGHT)
            return True
        return False

    def on_escape(self):
        if self.confirm_box.get_visible():
            self.unconfirm()
            return True
        return False

    def choose(self, key):
        if key in ENDS_SESSION:
            text = dict((k, t) for k, t, _ in ITEMS)[key]
            self.pending = key
            warn = " Open apps close, and unsaved work in them is lost."
            if mochi_power.is_live() and key in ("reboot", "poweroff"):
                warn += " Everything on the live USB resets."
            self.confirm_label.set_label(f"{text} now?{warn}")
            self.go.set_label(text)
            self.row.set_visible(False)
            self.confirm_box.set_visible(True)
            self.cancel.grab_focus()
        else:
            self.run(key)

    def unconfirm(self):
        self.pending = None
        self.confirm_box.set_visible(False)
        self.row.set_visible(True)

    def run(self, key):
        def done(_r, error):
            if error:
                self.unconfirm()
                self.error.set_label(str(error))
                self.error.set_visible(True)
                self.win.present()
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


SHORTCUTS = [
    ("Apps and search", "Super + Space"), ("Terminal", "Super + Enter"),
    ("Quick Settings", "Super + S"), ("Calendar and notifications", "Super + N"),
    ("Move into the dock", "Super + D"), ("Lock the screen", "Super + L"),
    ("Log out, restart, shut down", "Super + Shift + E"), ("Close the window", "Super + Q"),
    ("Float / tile the window", "Super + V"), ("Switch workspace", "Super + 1 … 0"),
    ("Move window to workspace", "Super + Shift + 1 … 0"), ("Move focus", "Super + arrow keys"),
    ("Clipboard history", "Super + Shift + V"), ("Screenshot of an area", "Print  or  Super + Shift + S"),
    ("Screenshot of the screen", "Shift + Print"), ("Mochi AI", "Super + A"),
    ("AI Boost on/off", "Super + Shift + R"), ("Task Manager", "Ctrl + Shift + Esc"),
    ("This list", "Super + /"),
]


class Shortcuts(Popup):
    namespace = "mochi-shortcuts"
    halign = Gtk.Align.CENTER
    valign = Gtk.Align.CENTER
    dim = True

    def build(self):
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        panel.add_css_class("panel")
        title = Gtk.Label(label="Keyboard shortcuts")
        title.add_css_class("title")
        panel.append(title)
        grid = Gtk.Grid(column_spacing=18, row_spacing=6)
        half = (len(SHORTCUTS) + 1) // 2
        for i, (what, keys) in enumerate(SHORTCUTS):
            col = 0 if i < half else 2
            row = i if i < half else i - half
            grid.attach(Gtk.Label(label=what, xalign=0), col, row, 1, 1)
            key = Gtk.Label(label=keys, xalign=0)
            key.add_css_class("key")
            key.set_halign(Gtk.Align.START)
            grid.attach(key, col + 1, row, 1, 1)
        panel.append(grid)
        hint = Gtk.Label(label="Super is the Windows key. Esc closes this list.")
        hint.add_css_class("caption")
        panel.append(hint)
        return panel
