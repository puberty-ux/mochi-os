"""Settings > Display > Graphics: the driver of the graphics card. Offer it, watch it, go back.

mochi_drivers has the words, and /usr/bin/mochi-drivers does the work in the background: it goes on when Settings is closed, and
this page shows how far it is when it is opened again."""

import shutil

from gi.repository import Gio, GLib, Gtk

import mochi_drivers
import mochi_power
import mochi_ui as ui

DOING = {"install": "Installing", "remove": "Taking NVIDIA's driver away", "trust": "Preparing the key"}
DONE = {"install": "The driver is installed", "remove": "The open driver comes back with the next start", "trust": "The blue screen comes with the next start"}


def ask_restart(app, why=""):
    """The question, and then logind does it: whoever must not be cut off can still say so."""
    def go():
        ui.background(lambda: mochi_power.do("reboot"), done=lambda _r, error: error and app.toast(error))
    ui.ask(app.win, "Restart now?", (why + " " if why else "") + "Open apps close, and unsaved work in them is lost.", "Restart", go)


class DriverPart:
    """One sheet that always says how it stands now."""

    def __init__(self, app, answer, look):
        """answer: {"detect", "plan", "explain", "names"}; look() asks for all of it anew, and is called back with told()."""
        self.app, self.look = app, look
        self.box = ui.box(vertical=True, spacing=12)
        self.busy, self.clock, self.bar, self.says = False, 0, None, None
        self.monitor = Gio.File.new_for_path(mochi_drivers.PROGRESS).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
        self.monitor.connect("changed", lambda *_: self.draw())
        app.leave.append(self.leave)
        self.told(answer)

    def leave(self):
        self.monitor.cancel()
        if self.clock:
            GLib.source_remove(self.clock)
            self.clock = 0

    def told(self, answer):
        self.info, self.plan, self.e = answer["detect"], answer["plan"], answer["explain"]
        nvidia = [i for i, g in enumerate(self.info["gpus"]) if g["vendor"] == "NVIDIA"]
        names = answer["names"]
        self.card = names[nvidia[0]] if nvidia and nvidia[0] < len(names) else "this card"
        self.draw(True)

    # ---- what there is to see
    def draw(self, anew=False):
        now = mochi_drivers.going_on()
        busy = bool(now) and not now["done"]
        if busy and self.busy:                                   # only further, not another thing
            self.further(now)
            return
        ended, self.busy = self.busy and not busy, busy
        if ended and not anew:
            self.look()                                          # what is there now? told() draws
            return
        ui.clear(self.box)
        for part in self.working(now) if busy else self.resting(now):
            self.box.append(part)

    def working(self, now):
        self.bar = Gtk.ProgressBar(valign=Gtk.Align.CENTER)
        self.bar.set_size_request(150, -1)
        row = ui.row(DOING[now["doing"]] + "…", self.bar, sub=" ")
        self.says = row.words.get_last_child()
        self.further(now)
        if not self.clock:                                       # a bar without a number moves by itself; and a job that was killed says nothing more
            self.clock = GLib.timeout_add(400, self.tick)
        return [ui.group(row, title="Drivers", sub="It goes on when this window is closed. Leave the PC switched on.")]

    def tick(self):
        self.draw()
        if not self.busy:
            self.clock = 0
        return self.busy

    def further(self, now):
        self.says.set_label(now["says"] + "…")
        if now.get("part") is None:
            self.bar.pulse()
        else:
            self.bar.set_fraction(min(1, now["part"]))

    def resting(self, now):
        there, rows, more = self.info["nvidia"], [], []
        if now.get("error"):
            rows.append(ui.row("It didn't work", sub=now["error"]))
        elif now.get("restart"):
            done = "The driver is signed now" if now["doing"] == "trust" and not now.get("mok") else DONE[now["doing"]]
            rows.append(ui.row(done, ui.chip("Restart…", self.restart, "arrow-clockwise"), sub="The PC has to restart for it."))
            if now.get("mok"):
                number = ui.label(now["mok"], "big", selectable=True)
                number.set_ellipsize(0)                          # never cut off
                ui.name_it(number, "Number for the blue screen: " + now["mok"])
                rows.append(ui.row("For Secure Boot", number, sub=mochi_drivers.BLUE_SCREEN))
            return [ui.group(*rows, title="Drivers")]
        back = ui.chip("Back to the open driver…", self.back)
        if there["runs"]:
            rows.append(ui.row(f"NVIDIA's own driver {there['version']} runs".replace("  ", " "), back if there["installed"] else None, sub="The maker's driver, for the full speed of the card."))
        elif there["installed"]:
            title, sub = mochi_drivers.WHY[there["why"]]
            first = {"restart": ("Restart…", self.restart), "kernel": ("Build it now", lambda: self.start("install")), "key": ("Ask again…", lambda: self.start("trust"))}.get(there["why"])
            rows += [ui.row(title, ui.chip(*first) if first else None, sub=sub), ui.row("Rather the open driver, for good?", back, sub="Nothing else of yours changes.")]
        elif self.plan["steps"] and self.e:
            self.closer = ui.chip("Look closer…", self.offer)
            self.closer.add_css_class("on")
            rows.append(ui.row(f"{self.e['driver']} fits {self.card}", self.closer,
                               sub="The maker's own driver: games, films and Mochi AI run much faster. With the download it takes about a quarter of an hour, then a restart. There is a way back."))
        elif self.plan["steps"]:
            go = ui.chip("Install…", lambda: self.start("install"))
            go.add_css_class("on")
            rows.append(ui.row("Something is missing for this card", go, sub="; ".join(s["what"] for s in self.plan["steps"])))
        else:
            rows.append(ui.row("Nothing to install", sub="Everything this card needs is in place."))
        rows += [ui.row(note) for note in self.plan.get("notes", [])]
        return [ui.group(*rows, title="Drivers"), *more]

    # ---- what can be done
    def start(self, doing):
        if self.info["live"]:
            self.app.toast("Install Mochi first: drivers can't be added to the live USB.")
            return
        ui.background(lambda: mochi_drivers.start(doing), done=lambda _r, error: self.app.toast(error) if error else self.draw())

    def offer(self):
        """The real numbers first, then everything that somebody should know."""
        self.closer.set_sensitive(False)
        self.closer.get_child().set_label("Looking…")

        def told(cost, error):
            self.closer.get_child().set_label("Look closer…")
            self.closer.set_sensitive(True)
            mochi_drivers.explain(self.app.win, self.e, self.card, lambda: self.start("install"), cost, shutil.disk_usage("/").free, self.info["live"], str(error or ""))
        if self.info["live"]:
            told(None, None)
        else:
            ui.background(mochi_drivers.cost, done=told)

    def back(self):
        ui.ask(self.app.win, "Back to the open driver?", "NVIDIA's driver goes. After a restart this PC works as it did before: slower in games, but nothing has to be built after updates. "
               "You can install it again whenever you like.", "Take it away", lambda: self.start("remove"), danger=True)

    def restart(self):
        ask_restart(self.app)
