"""Today (clock, Super + N): big clock, calendar, and the notification centre.

Notifications come from mako (see mochi_notify). Cards on screen can be
dismissed for real; earlier ones are hidden from this list ("Clear all"
hides them all). Repeats from the same app with the same title are grouped.
Actions the app offered are buttons on the card.
"""

import datetime

from gi.repository import Gio, GLib, Gtk, Pango

import mochi_notify

from . import services
from .common import Popup, ago, clear, icon_button, label_for


class Today(Popup):
    namespace = "mochi-today"
    halign = Gtk.Align.CENTER

    def build(self):
        panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        panel.add_css_class("panel")
        panel.set_size_request(400, -1)
        self.time_label = Gtk.Label(xalign=0)
        self.time_label.add_css_class("big-clock")
        self.date_label = Gtk.Label(xalign=0)
        self.date_label.add_css_class("dim")
        panel.append(self.time_label)
        panel.append(self.date_label)
        self.calendar = Gtk.Calendar()
        panel.append(self.calendar)

        head = Gtk.Box(spacing=8, margin_top=4)
        title = Gtk.Label(label="Notifications", xalign=0, hexpand=True)
        title.add_css_class("title")
        head.append(title)
        dnd_label = Gtk.Label(label="Do Not Disturb")
        dnd_label.add_css_class("caption")
        head.append(dnd_label)
        self.dnd = Gtk.Switch(valign=Gtk.Align.CENTER)
        self.dnd.update_property([Gtk.AccessibleProperty.LABEL], ["Do Not Disturb"])
        self.dnd_handler = self.dnd.connect("state-set", self._dnd_set)
        head.append(self.dnd)
        self.clear_btn = Gtk.Button(label="Clear all")
        self.clear_btn.connect("clicked", lambda *_: self.clear_all())
        head.append(self.clear_btn)
        panel.append(head)

        self.scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True)
        self.scroller.set_max_content_height(320)
        self.list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.scroller.set_child(self.list)
        panel.append(self.scroller)
        self.subs = [("notes", self.on_notes)]
        for key, cb in self.subs:
            self.shell.hub.on(key, cb)
        return panel

    def before_open(self):
        # Fit small screens: the list gets whatever height the calendar leaves.
        monitors = self.win.get_display().get_monitors()
        if monitors.get_n_items():
            height = min(monitors.get_item(i).get_geometry().height for i in range(monitors.get_n_items()))
            self.scroller.set_max_content_height(max(120, min(320, height - 48 - 470)))
        now = GLib.DateTime.new_now_local()
        fmt = self.shell.per_monitor[0]["bar"].time_format() if self.shell.per_monitor else "%H:%M"
        self.time_label.set_label(" ".join(now.format(fmt).split()))
        self.date_label.set_label(now.format("%A %e %B %Y").replace("  ", " "))
        self.calendar.select_day(now)
        self.shell.sources.notes()

    def after_open(self):
        # Everything now in the list counts as seen: the bar's badge clears.
        items = (self.shell.hub.get("notes") or {}).get("items", [])
        if items:
            self.shell.notes_seen_upto = max(self.shell.notes_seen_upto, max(n["id"] for n in items))
            self.shell.hub.set("notes", self.shell.hub.get("notes"))
        self.calendar.grab_focus()

    def _dnd_set(self, _switch, state):
        def done(_r, error):
            if error:
                self.list.prepend(self._error(str(error)))
            self.shell.sources.notes()
        services.run_bg(mochi_notify.set_dnd, state, done=done)
        return False

    def on_notes(self, st):
        if self.win is None:
            return
        self.dnd.handler_block(self.dnd_handler)
        self.dnd.set_active(bool(st.get("dnd")))
        self.dnd.handler_unblock(self.dnd_handler)
        self.dnd.set_sensitive(bool(st.get("available")))
        clear(self.list)
        if not st.get("available"):
            self.list.append(self._error(st.get("error") or "The notification service (mako) isn't running."))
            self.clear_btn.set_sensitive(False)
            return
        groups = mochi_notify.group(st.get("items", []))
        self.clear_btn.set_sensitive(bool(groups))
        if not groups:
            empty = Gtk.Label(label="No notifications", margin_top=12, margin_bottom=12)
            empty.add_css_class("dim")
            self.list.append(empty)
            return
        now = datetime.datetime.now()
        for g in groups[:30]:
            self.list.append(self._card(g, now))

    def _error(self, text):
        label = Gtk.Label(label=text, wrap=True, xalign=0)
        label.add_css_class("error")
        return label

    def _card(self, n, now):
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        card.add_css_class("note-card")
        if n["urgency"] == "critical":
            card.add_css_class("critical")
        top = Gtk.Box(spacing=6)
        icon = Gtk.Image.new_from_icon_name(n["icon"] or "preferences-system-notifications-symbolic") \
            if not (n["icon"] or "").startswith("/") else Gtk.Image.new_from_gicon(
                Gio.FileIcon.new(Gio.File.new_for_path(n["icon"])))
        icon.set_pixel_size(16)
        top.append(icon)
        app = Gtk.Label(label=n["app"] or "Notification", xalign=0, hexpand=True, ellipsize=Pango.EllipsizeMode.END)
        app.add_css_class("app")
        top.append(app)
        if n["count"] > 1:
            pill = Gtk.Label(label=f"×{n['count']}")
            pill.add_css_class("count-pill")
            label_for(pill, f"{n['count']} notifications like this")
            top.append(pill)
        when = Gtk.Label(label=ago(n.get("time"), now))
        when.add_css_class("caption")
        top.append(when)
        if n["urgency"] == "critical":
            crit = Gtk.Label(label="Important")
            crit.add_css_class("caption")
            top.append(crit)
        top.append(icon_button("window-close-symbolic", f"Dismiss: {n['summary']}",
                               lambda ids=n["ids"], live=n["on_screen"]: self.dismiss(ids, live), ["flat"]))
        card.append(top)
        summary = Gtk.Label(label=n["summary"], xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR)
        summary.add_css_class("summary")
        card.append(summary)
        if n["body"]:
            body = Gtk.Label(label=n["body"], xalign=0, wrap=True, wrap_mode=Pango.WrapMode.WORD_CHAR,
                             lines=4, ellipsize=Pango.EllipsizeMode.END, use_markup=False)
            card.append(body)
        actions = [(k, v) for k, v in n["actions"].items() if k != "default"]
        if actions and n["on_screen"]:
            row = Gtk.Box(spacing=6)
            for key, text in actions[:3]:
                b = Gtk.Button(label=text)
                b.connect("clicked", lambda *_a, k=key, i=n["id"]: self.invoke(i, k))
                row.append(b)
            card.append(row)
        return card

    def dismiss(self, ids, live):
        def work():
            if live:
                for i in ids:
                    try:
                        mochi_notify.dismiss(i)
                    except mochi_notify.NotifyError:
                        pass
        services.run_bg(work, done=lambda *_: self.shell.sources.hide_notifications(ids))

    def invoke(self, nid, action):
        services.run_bg(mochi_notify.invoke, nid, action, done=lambda *_: self.shell.sources.notes())
        self.close()

    def clear_all(self):
        items = (self.shell.hub.get("notes") or {}).get("items", [])
        ids = [n["id"] for n in items]

        def work():
            if any(n["on_screen"] for n in items):
                mochi_notify.dismiss_all()
        services.run_bg(work, done=lambda *_: self.shell.sources.hide_notifications(ids))
