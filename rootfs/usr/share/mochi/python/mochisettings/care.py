"""Pages that look after the PC: privacy (firewall, crash reports), updates, and More Features.

Whatever they switch belongs to the whole system: mochi-features does it as root, after polkit has asked for the password,
and the page then shows how things really are, whatever happened in between.
"""

import datetime
import os
import shutil

from gi.repository import Adw, Gio, GLib, Gtk

import mochi_apps
import mochi_backup
import mochi_care
import mochi_earlier
import mochi_features
import mochi_net
import mochi_power
import mochi_ui as ui
import mochi_update

from .drivers import ask_restart
from .system import link, start


def live_note():
    return "Live USB: it works, but it is gone after a restart. Install Mochi to keep it." if mochi_power.is_live() else None


def sub_of(row):
    """The small text of a row, to change it later."""
    return row.words.get_last_child()


def system_switch(app, name, title, sub):
    """A part of the system that is on or off. A row; row.look() reads its state again."""
    switch = ui.switch(False, lambda on: turn(on), sensitive=False)
    ui.name_it(switch, title)
    row = ui.row(title, switch, sub=sub)

    def told(on, _error):
        switch.set_sensitive(on is not None)
        ui.set_switch(switch, bool(on))

    def turn(on):
        switch.set_sensitive(False)
        ui.background(mochi_features.as_root, "switch", name, "on" if on else "off", done=lambda _r, error: (error and app.toast(error), row.look()))
    row.look = lambda: ui.background(mochi_care.is_on, name, done=told)
    row.look()
    return row


def day(when):
    """"Today, 14:05" or "3 December, 14:05"."""
    today = datetime.date.today()
    names = {today: "Today", today - datetime.timedelta(days=1): "Yesterday"}
    return f"{names.get(when.date()) or f'{when.day} {when:%B}'}, {when:%H:%M}"


# ---------------------------------------------------------------- Privacy
def page_privacy(app, page):
    wall = system_switch(app, "firewall", "Firewall", "Keeps other devices in the network out of this PC")
    again = wall.look

    def open_doors(doors, _error):
        sub_of(wall).set_label("Off: other devices in the network can reach whatever listens on this PC" if doors is None else
                               "Keeps other devices in the network out of this PC" + (f", except for: {', '.join(doors)}" if doors else ""))
    wall.look = lambda: (again(), ui.background(mochi_care.doors, done=open_doors))
    wall.look()
    page.append(ui.group(wall))

    portal = ui.switch(False, lambda on: ui.background(mochi_net.set_checks_portal, on, done=lambda _r, error: (error and app.toast(error), look())), sensitive=False)

    def look():
        ui.background(mochi_net.checks_portal, done=lambda on, _e: (portal.set_sensitive(on is not None), ui.set_switch(portal, bool(on))))
    look()
    ui.name_it(portal, "Look for sign-in pages")
    page.append(ui.group(ui.row("Look for sign-in pages", portal, sub="In hotels and cafés Mochi then tells you when the network wants a sign-in first. "
                                "For that, a small page of fedoraproject.org is asked for every five minutes.")))

    place = ui.box(vertical=True)
    page.append(place)

    def crashed(found, _error):
        installed = mochi_apps.installed()
        rows = []
        for c in found or []:
            name = os.path.basename(c["exe"])
            known = mochi_apps.match_window(installed, name)
            rows.append(ui.row(known["name"] if known else name, ui.label(mochi_care.FAULTS.get(c["why"], "Crashed"), "dim"), sub=f"{day(c['when'])} ({c['why']})"))
        place.append(ui.group(*(rows or [ui.row("Nothing has crashed")]), link("Logs", "What the system and its programs wrote down, for finding faults", ["gnome-logs"]),
                              title="Crash reports", sub="They stay on this PC, and the system deletes old ones by itself. Mochi sends nothing to anybody."))
    ui.background(mochi_care.crashes, done=crashed)


# ---------------------------------------------------------------- Updates
class MochiItself:
    """New versions of Mochi's own parts. mochi-update does the same in the terminal."""

    def __init__(self, app):
        self.app, self.box = app, ui.box(vertical=True)
        self.daily = ui.switch(False, self.set_daily, sensitive=False)
        ui.name_it(self.daily, "Tell me about a new version")
        self.look()
        self.see_daily()

    def show(self, sub, *controls, news=()):
        ui.clear(self.box)
        rows = [ui.row(f"Mochi OS {mochi_update.here()}", *controls, sub=sub, picture=ui.icon("sparkle" if news else "check-circle", 20))]
        rows += [ui.row(f"New in {v['version']}", sub="\n".join("•  " + line for line in v["news"])) for v in news]
        if not mochi_update.is_live():
            if self.daily.get_parent():
                self.daily.get_parent().remove(self.daily)
            rows.append(ui.row("Tell me about a new version", self.daily, sub="Once a day Mochi reads a small page of its project at GitHub. It says nothing about you there."))
        self.box.append(ui.group(*rows, title="Mochi", sub="Bar, dock, Settings and the helpers: small updates, signed with Mochi's own key. Your settings stay."))

    def look(self):
        if mochi_update.is_live():
            self.show("From the USB stick. Installed on a PC, Mochi gets its new versions here.")
            return
        self.show("Looking for a newer one…")
        ui.background(mochi_update.look, done=self.told)

    def told(self, said, error):
        if error:
            self.show(str(error), ui.chip("Look again", self.look, "arrow-clockwise"))
        elif said["newer"]:
            self.show(f"{said['newest']} is there: a few megabytes, about a minute", ui.chip(f"Install {said['newest']}", lambda: self.install(said), "download-simple"), news=said["news"])
        else:
            self.show("The newest there is", ui.chip("Look again", self.look, "arrow-clockwise"))

    def install(self, said):
        self.show(f"Bringing in {said['newest']}… Leave the PC on.", news=said["news"])
        ui.background(mochi_update.install, done=lambda now, error: self.installed(now, error, said))

    def installed(self, now, error, said):
        if error:
            self.show(str(error), ui.chip("Try again", lambda: self.install(said), "arrow-clockwise"), news=said["news"])
        elif now == said["here"]:
            self.show("Nothing was installed: the update source has no newer package yet. Try again in some minutes.", ui.chip("Look again", self.look, "arrow-clockwise"))
        else:
            self.show("It is installed. Bar and dock are the new ones already; log out and in once, and everything is.")

    def see_daily(self):
        ui.background(mochi_update.tells, done=lambda on, _error: (self.daily.set_sensitive(on is not None), ui.set_switch(self.daily, bool(on))))

    def set_daily(self, on):
        ui.background(mochi_update.set_tells, on, done=lambda _r, error: (error and self.app.toast(error), self.see_daily()))


def page_updates(app, page):
    page.append(MochiItself(app).box)
    auto = system_switch(app, "updates", "Install updates by themselves", "Every morning, or soon after the next start. A new kernel counts after a restart.")

    def last(said, _error):
        if said:
            when, well = said
            sub_of(auto).set_label(f"Last time: {day(when)}" + (", all went well." if well else ". It didn't work: Logs can tell why."))
    ui.background(mochi_care.last_update, done=last)
    page.append(ui.group(link("Software", "Shows what is new, and installs it when you say so", ["gnome-software", "--mode=updates"]), auto,
                         title="Apps and system", sub=live_note()))

    now = ui.chip("Look now", lambda: ask(True), "arrow-clockwise")
    state = ui.row("Looking…", now, sub="The software inside the PC's own parts: mainboard, SSD, dock…")
    found = ui.box(vertical=True, css=("grp",))
    found.set_visible(False)

    def ask(look):
        now.set_sensitive(False)
        state.words.get_first_child().set_label("Asking the makers…" if look else "Looking…")
        ui.background(mochi_care.firmware, look, done=told)

    def told(said, error):
        now.set_sensitive(True)
        said = said or {"devices": [], "error": str(error)}
        ui.clear(found)
        for d in said["devices"]:
            found.append(ui.row(d["name"], sub=f"{d['version']} → {d['new']}"))
        if said["devices"]:
            found.append(link("Install them", "Software does it. Keep the PC plugged in, and never switch it off meanwhile.", ["gnome-software", "--mode=updates"]))
        found.set_visible(bool(said["devices"]))
        n = len(said["devices"])
        state.words.get_first_child().set_label(said["error"] or (f"{n} {'part has' if n == 1 else 'parts have'} newer firmware" if n else "No newer firmware for this PC"))
    ask(False)
    page.append(EarlierStates(app).box)
    page.append(own_files(app))
    page.append(ui.group(state, system_switch(app, "firmware", "Look by itself", "Fetches the makers' lists every few hours. It installs nothing."), title="Firmware"))
    page.append(found)


def own_files(app):
    """Earlier states are no backup. What is one, and when the last was made."""
    box = ui.box(vertical=True)

    def told(said, error):
        ui.clear(box)
        if error or not said["there"]:
            rows = [ui.row("No backup yet", ui.chip("More Features", lambda: app.show_page("features")),
                           sub="If this disk breaks, your files go with it, and the earlier states, too. A backup keeps a copy somewhere else.")]
        else:
            go = ui.chip("Open", lambda: start(["deja-dup"]))
            ui.name_it(go, "Open Backup")
            rows = [ui.row("Backup", go, sub=f"The last one: {day(said['last'])}" if said["last"] else "None yet. The first one asks where to, and for a password")]
            if said["last"]:
                clock = ui.switch(said["itself"], turn)
                ui.name_it(clock, "Backup by itself")
                often = {1: "Every day", 7: "Every week"}.get(said["days"], f"Every {said['days']} days")
                rows.append(ui.row("By itself", clock, sub=f"{often}, when its disk or its server is there"))
        box.append(ui.group(*rows, title="Your own files"))

    def look():
        ui.background(mochi_backup.told, done=told)

    def turn(on):
        ui.background(mochi_backup.by_itself, on, done=lambda _r, error: (error and app.toast(str(error)), look()))
    look()
    return box


class EarlierStates:
    """How the system was before each change, and the way back. mochi-earlier does it."""

    def __init__(self, app):
        self.app, self.box, self.busy = app, ui.box(vertical=True, spacing=12), False
        self.show([ui.row("Looking…")])
        self.look()

    def look(self):
        ui.background(mochi_earlier.told, done=lambda said, error: self.told(said or {"possible": False, "why": str(error)}))

    def show(self, rows):
        ui.clear(self.box)
        self.box.append(ui.group(*rows, title="Earlier states of the system", sub="Before every installation and update Mochi remembers how the system is. If something is wrong afterwards, go back. "
                                 "Your own files stay as they are."))

    def told(self, said):
        self.busy = False
        if not said["possible"]:
            self.show([ui.row("Not on this PC", sub=said["why"])])
            return
        if said["restart"]:
            self.show([ui.row("The earlier state comes with the next start", ui.chip("Restart…", lambda: ask_restart(self.app), "arrow-clockwise"), sub="Until then this is still the present one.")])
            return
        by_itself = ui.switch(said["on"], lambda on: self.do("switch", "on" if on else "off"))
        ui.name_it(by_itself, "Remember by itself")
        rows = [ui.row("Remember by itself", by_itself, sub="It takes a second, and only as much room as is changed afterwards. The last six are kept."),
                ui.row("Now", ui.chip("Remember it", lambda: self.do("make")), sub="Before you try something out. What you remember by hand stays until you delete it.")]
        for s in said["states"]:
            when = day(datetime.datetime.fromtimestamp(s["when"]))
            gone = ui.button(ui.icon("trash", 15), lambda s=s, when=when: self.forget(s, when), f"Forget {when}: {s['says']}", ("plain",))
            back = ui.chip("Go back…", lambda s=s, when=when: self.back(s, when))
            ui.name_it(back, f"Go back to {when}: {s['says']}")      # two of them can be of the same minute
            rows.append(ui.row(when, back, gone, sub=s["says"], picture=ui.icon("clock-counter-clockwise", 20)))
        self.show(rows)

    def do(self, *args, done=lambda: None):
        """As root; afterwards the sheet shows how things are."""
        if self.busy:
            return
        self.busy = True

        def told(_said, error):
            if error:
                self.app.toast(error)
            else:
                done()
            self.look()
        ui.background(lambda: mochi_earlier.as_root(*args), done=told)

    def forget(self, s, when):
        ui.ask(self.app.win, f"Forget {when}?", "Then you can't go back to it any more. The present system stays as it is.", "Forget it", lambda: self.do("forget", s["name"]), danger=True)

    def back(self, s, when):
        ui.ask(self.app.win, f"Go back to {when}?", "Whatever was installed, updated, removed or set for the whole system since then is undone. Your own files and your own settings stay.\n\n"
               "The present state is kept, too: you can come back to it. It takes up to a minute, and counts after a restart.", "Go back",
               lambda: (self.app.toast("Going back. This takes up to a minute…"), self.do("back", s["name"], done=lambda: ask_restart(self.app, "The earlier state is ready."))), danger=True)


# ---------------------------------------------------------------- More Features
class Feature:
    """One line: what it is, and a button that installs it, opens it, or says how far it is."""

    def __init__(self, app, key, renew, look):
        self.app, self.key, self.f, self.renew, self.look = app, key, mochi_features.feature(key), renew, look
        self.bar = Gtk.ProgressBar(valign=Gtk.Align.CENTER, visible=False)
        self.bar.set_size_request(110, -1)
        self.go = ui.chip("Install…", self.pressed)
        self.off = ui.chip("Remove…", lambda: self.ask("remove"))
        self.row = ui.row(self.f["name"], self.bar, self.off, self.go, picture=ui.icon(self.f["symbol"], 22), sub=" ")
        self.there, self.asking, self.trouble = None, False, ""
        ui.name_it(self.off, f"Remove {self.f['name']}")

    def size(self):
        if not self.f["size"]:
            return "Small. You see the exact size first"
        load, disk = map(mochi_features.words, mochi_features.about(self.key))
        return f"About {load} to download, {disk} on the disk"

    def show(self, there, now):
        """there: installed or not, None while nobody knows. now: what the installer is doing."""
        self.there = there
        mine, busy = now.get("feature") == self.key, bool(now) and not now.get("done")
        if mine and now.get("done") and now.get("error"):
            self.trouble = now["error"]
        working = mine and busy
        if working:
            self.trouble = ""
            self.bar.set_visible(True)
            if now.get("part") is None:
                self.bar.pulse()
            else:
                self.bar.set_fraction(now["part"])
            says = f"{'Installing' if now['doing'] == 'install' else 'Removing'}. {now['says']}…"
        else:
            self.bar.set_visible(False)
            says = f"{self.f['about']}. " + (f"It didn't work: {self.trouble}" if self.trouble else "Installed." if there else self.size() + ".")
        sub_of(self.row).set_label(says)
        self.go.set_visible(not working and not (there and not self.f["opens"]))
        self.off.set_visible(bool(there) and not working)
        self.go.get_child().set_label("Looking…" if self.asking else "Open" if there else "Install…")
        ui.name_it(self.go, f"{'Open' if there else 'Install'} {self.f['name']}")
        for chip in (self.go, self.off):
            chip.set_sensitive(there is not None and not self.asking and (not busy or chip is self.go and bool(there)))
        return working

    def pressed(self):
        if self.there:
            start(list(self.f["opens"]))
        else:
            self.ask("install")

    def ask(self, doing):
        """The real numbers first, then the question."""
        self.asking, self.trouble = True, ""
        self.renew()

        def told(cost, error):
            self.asking = False
            self.renew()
            if error:
                self.app.toast(error)
                return
            name = self.f["name"]
            if doing == "remove":
                body = f"This gives {cost['disk']} back" + (f" and takes {cost['packages']} packages away." if cost["packages"] > 1 else ".") + " Your own files stay."
                ui.ask(self.app.win, f"Remove {name}?", body, "Remove", lambda: self.start(doing), danger=True)
                return
            free = shutil.disk_usage(mochi_features.place(self.key)).free
            size = f"{cost['download']} to download, {cost['disk']} on the disk" + (" (most of it is a base system that other apps from Flathub share)" if cost.get("base") else "")
            if cost["need"] + 200e6 > free:
                ui.ask(self.app.win, f"There isn't enough room for {name}", f"{size}. Only {free / 1e9:.1f} GB are free" + (" in the live USB's memory." if mochi_power.is_live() else "."))
                return
            body = [f"{size}. {free / 1e9:.0f} GB are free.", self.f.get("note"), live_note()]
            ui.ask(self.app.win, f"Install {name}?", "\n\n".join(filter(None, body)), "Install", lambda: self.start(doing))
        ui.background(mochi_features.look_up, self.key, doing, done=told)

    def start(self, doing):
        ui.background(mochi_features.as_root, doing, self.key, done=lambda _r, error: (error and self.app.toast(error), self.look()))


def features(app, keys, changed=lambda there: None):
    """The lines of these features on one sheet. changed(names of those that are there): at the start, and when something was installed
    or removed. The window has `win`, `toast` and `leave`, a list of what to do when the page goes."""
    known, clock = {"there": None, "busy": False}, []

    def look():
        ui.background(lambda: (mochi_features.installed(keys), mochi_features.going_on()), done=told)

    def told(answer, _error):
        if answer:
            known["there"] = answer[0]
            draw(answer[1])
            changed(answer[0])

    def draw(now=None):
        now = mochi_features.going_on() if now is None else now
        busy = any([line.show(None if known["there"] is None else line.key in known["there"], now) for line in lines])
        if known["busy"] and not busy:
            look()                           # just finished: what is there now?
        known["busy"] = busy
        if busy and not clock:               # a bar without a number moves by itself
            clock.append(GLib.timeout_add(400, tick))

    def tick():
        draw()
        if not known["busy"]:
            clock.clear()
        return known["busy"]
    lines = [Feature(app, key, draw, look) for key in keys]
    monitor = Gio.File.new_for_path(mochi_features.STATE).monitor_file(Gio.FileMonitorFlags.WATCH_MOVES, None)
    monitor.connect("changed", lambda *_: draw())
    app.leave.append(lambda: (monitor.cancel(), clock and GLib.source_remove(clock.pop())))
    draw({})
    look()
    return ui.group(*[line.row for line in lines])


def page_features(app, page):
    page.append(ui.label("Things that not everybody needs, so Mochi comes without them. They are checked and signed, and can be removed again.", "dim", wrap=True, margin_start=4))
    page.append(features(app, mochi_features.FEATURES))
    if live_note():
        page.append(ui.label(live_note(), "dim", "small", wrap=True, margin_start=4))


def ask_login(app, name, done):
    """User name and password for a VPN: done(user, password)."""
    user, secret = Gtk.Entry(placeholder_text="User name"), Gtk.PasswordEntry(placeholder_text="Password", show_peek_icon=True)
    ui.name_it(user, "User name")
    ui.name_it(secret, "Password")
    dialog = Adw.AlertDialog(heading=f"Sign in to {name}", body="Your VPN provider gave you these. They are kept where only the system can read them.",
                             extra_child=ui.box(user, secret, vertical=True, spacing=8))
    dialog.add_response("no", "Later")
    dialog.add_response("yes", "Save")
    dialog.set_response_appearance("yes", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_default_response("yes")
    dialog.set_close_response("no")
    for entry in (user, secret.get_delegate()):
        entry.set_activates_default(True)
    dialog.connect("response", lambda _d, what: what == "yes" and done(user.get_text().strip(), secret.get_text()))
    dialog.set_focus(user)
    dialog.present(app.win)
