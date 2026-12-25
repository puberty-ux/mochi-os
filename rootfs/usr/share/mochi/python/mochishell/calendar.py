"""The calendar under the clock: big clock, a month, and what is planned.

Events are the ones in the Calendar app (see mochi_calendar). Days with an
event have a dot; clicking a day shows its events below.
"""

import calendar
import datetime

from gi.repository import Gdk, GLib, Gtk

import mochi_calendar

from . import services
from .bar import Clock
from .common import Popup, clear, column, icon, icon_button, label_for, row, text


def first_weekday():
    """0 = Monday … 6 = Sunday, from the system's language and region."""
    try:
        import ctypes
        libc = ctypes.CDLL("libc.so.6")
        libc.nl_langinfo.restype = ctypes.c_void_p
        # glibc's _NL_TIME_FIRST_WEEKDAY (one byte) counts from _NL_TIME_WEEK_1STDAY
        # (a date as a number: 30 November 1997 was a Sunday, the day after a Monday).
        first = ctypes.cast(libc.nl_langinfo(0x20068), ctypes.POINTER(ctypes.c_ubyte))[0]
        sunday = libc.nl_langinfo(0x20066) != 19971201
        return ((first - 1) + (6 if sunday else 0)) % 7
    except (OSError, ValueError, AttributeError):
        return 0


class CalendarPanel(Popup):
    name = "calendar"
    namespace = "mochi-calendar"
    origin = (0.7, 0.0)

    def build(self):
        self.clock = Clock(lambda: self.visible and self._clock())
        self.time_label = Gtk.Label(xalign=0)
        self.time_label.add_css_class("huge")
        self.date_label = text("", ("dim",))
        self.month_label = text("", ("strong",), hexpand=True, margin_start=8)
        nav = row(self.month_label,
                  icon_button("caret-left", "Previous month", lambda: self.move(-1), ("round", "tiny"), line=True),
                  icon_button("caret-right", "Next month", lambda: self.move(1), ("round", "tiny"), line=True), spacing=6)
        self.grid = Gtk.Grid(column_homogeneous=True, row_spacing=2)
        self.plan_title = text("", ("strong",))
        self.plan_text = Gtk.Label(xalign=0, wrap=True, max_width_chars=32)
        self.plan_text.add_css_class("small")
        self.plan_text.add_css_class("dim")
        inner = row(icon("calendar-blank", 18), column(self.plan_title, self.plan_text, hexpand=True, spacing=2),
                    spacing=14)
        plan = Gtk.Button(child=inner)
        plan.add_css_class("note")
        plan.add_css_class("card")
        label_for(plan, "Open Calendar")
        plan.connect("clicked", lambda *_: (self.close(), self.shell.launch_id("org.gnome.Calendar")))
        box = column(column(self.time_label, self.date_label, margin_start=4), nav, self.grid, plan, spacing=10,
                     css=("glass", "quick"))
        box.set_size_request(322, -1)
        self.shown = self.picked = datetime.date.today()
        self.events = {}
        self.ticker = 0
        return box

    def toggle_at(self, bar):
        """Under the clock in the bar, right edges in line."""
        if "clock" in bar.parts:
            _, right = bar.spot(bar.parts["clock"])
            self.side = max(14, bar.monitor.get_geometry().width - int(right))
        self.top = self.shell.prefs["bar_height"] + 10
        self.toggle(bar.monitor)

    def before_open(self):
        self.shown = self.picked = datetime.date.today()
        self._clock()
        self.render()
        self.load()
        if not self.ticker:
            self.ticker = GLib.timeout_add_seconds(1, self._tick)

    def most(self):
        wide, high = self.natural()
        return wide, high + 8 * 17           # a day with four events and long names

    def after_open(self):
        self.win.set_focus(None)

    def after_close(self):
        if self.ticker:
            GLib.source_remove(self.ticker)
            self.ticker = 0

    def _tick(self):
        self._clock()
        return GLib.SOURCE_CONTINUE

    def _clock(self):
        now = GLib.DateTime.new_now_local()
        self.time_label.set_label(self.clock.time(now))
        self.date_label.set_label(" ".join(now.format("%A %e %B %Y").split()))

    def on_key(self, keyval):
        step = {Gdk.KEY_Left: -1, Gdk.KEY_Right: 1, Gdk.KEY_Up: -7, Gdk.KEY_Down: 7}.get(keyval)
        if step:
            self.pick(self.picked + datetime.timedelta(days=step))
            return True
        if keyval in (Gdk.KEY_Page_Up, Gdk.KEY_Page_Down):
            self.move(-1 if keyval == Gdk.KEY_Page_Up else 1)
            return True
        return False

    # ---- month
    def move(self, months):
        month = self.shown.month - 1 + months
        self.shown = datetime.date(self.shown.year + month // 12, month % 12 + 1, 1)
        self.render()
        self.load()

    def pick(self, day):
        self.picked = day
        if (day.year, day.month) != (self.shown.year, self.shown.month):
            self.shown = day.replace(day=1)
            self.load()
        self.render()

    def days(self):
        weeks = calendar.Calendar(first_weekday()).monthdatescalendar(self.shown.year, self.shown.month)
        while len(weeks) < 6:              # always six rows, so the panel keeps its size
            last = weeks[-1][-1]
            weeks.append([last + datetime.timedelta(days=i) for i in range(1, 8)])
        return weeks

    def load(self):
        weeks, month = self.days(), self.shown

        def done(events, _error):
            if month == self.shown:          # else somebody has gone on to another one meanwhile
                self.events = events or {}
                self.render()
        services.run_bg(mochi_calendar.between, weeks[0][0], weeks[-1][-1], done=done)

    def render(self):
        clear(self.grid)
        today = datetime.date.today()
        self.month_label.set_label(self.shown.strftime("%B" if self.shown.year == today.year else "%B %Y"))
        weeks = self.days()
        for x, day in enumerate(weeks[0]):
            name = text(day.strftime("%a")[:2], ("day", "name"), xalign=.5)
            name.set_tooltip_text(day.strftime("%A"))
            self.grid.attach(name, x, 0, 1, 1)
        for y, week in enumerate(weeks):
            for x, day in enumerate(week):
                over = Gtk.Overlay(child=Gtk.Label(label=str(day.day)))
                planned = self.events.get(day, [])
                if planned:
                    dot = Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.END, margin_bottom=3)
                    dot.add_css_class("day-dot")
                    over.add_overlay(dot)
                btn = Gtk.Button(child=over, halign=Gtk.Align.CENTER)
                btn.add_css_class("day")
                for css, on in (("other", day.month != self.shown.month), ("today", day == today),
                                ("picked", day == self.picked and day != today)):
                    if on:
                        btn.add_css_class(css)
                label_for(btn, day.strftime("%A %d %B") + (f", {len(planned)} planned" if planned else ""), tip=False)
                btn.connect("clicked", lambda _b, d=day: self.pick(d))
                self.grid.attach(btn, x, y + 1, 1, 1)
        planned = self.events.get(self.picked, [])
        when = "today" if self.picked == today else self.picked.strftime("on %d %B").replace(" 0", " ")
        if not planned:
            self.plan_title.set_label(f"Nothing planned {when}")
            self.plan_text.set_label("Events come from Calendar")
        else:
            self.plan_title.set_label(f"{len(planned)} event{'s' if len(planned) != 1 else ''} {when}")
            lines = []
            for e in planned[:4]:
                at = "All day" if e["all_day"] else self.clock.time(GLib.DateTime.new_local(
                    2026, 1, 1, e["time"].hour, e["time"].minute, 0), seconds=False)
                lines.append(f"{at}  {e['title']}")
            self.plan_text.set_label("\n".join(lines) + (f"\n{len(planned) - 4} more" if len(planned) > 4 else ""))
