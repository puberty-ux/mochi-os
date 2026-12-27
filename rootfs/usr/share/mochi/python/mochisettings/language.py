"""Settings > Keyboard & Language > Language: which language the apps speak. mochi_language keeps it, mochi-session reads it at the next login."""

from gi.repository import Gtk

import mochi_features
import mochi_hypr
import mochi_language as lang
import mochi_power
import mochi_ui as ui

from . import care

SAYS = "Files, LibreOffice, Firefox and the others follow it, as far as they are translated. Mochi's own menus are in English."


def log_out(app):
    """The same as in the menu, asked in the same words."""
    def go():
        ui.background(mochi_hypr.exit_session if mochi_hypr.available() else mochi_power.log_out, done=lambda _r, error: error and app.toast(error))
    ui.ask(app.win, "Log out now?", "Open apps close, and unsaved work in them is lost.", "Log out", go, danger=True)


def chooser(changed):
    """The languages: a few to press, the rest in a list. changed() after a choice. Returns the sheet."""
    now, rows, first = lang.chosen() or lang.session(), [], None
    there = lang.installed()

    def pick(code):
        if code and code != (lang.chosen() or lang.session()):
            lang.choose(code)
            changed()
    for code, own, english in [c for c in there if c[0] in (*lang.HERE, now)]:
        check = Gtk.CheckButton(active=code == now, valign=Gtk.Align.CENTER)
        ui.name_it(check, lang.words(code))
        if first:
            check.set_group(first)
        first = first or check
        check.connect("toggled", lambda c, x=code: c.get_active() and pick(x))
        rows.append(ui.row(own, picture=check, sub=english, run=lambda c=check: c.set_active(True)))
    more = [(c[0], lang.words(c[0])) for c in there if c[0] not in (*lang.HERE, now)]
    if more:
        choose = ui.drop_down([("", "Choose…"), *more], "", pick)
        ui.name_it(choose, "Another language")
        rows.append(ui.row("Another language", choose))
    return ui.group(*rows)


def later(log_out_now):
    """What a new choice still waits for, or None."""
    mine = lang.chosen()
    if not mine or mine == lang.session():
        return None
    return ui.box(ui.icon("translate", 18), ui.label(f"The apps speak {lang.words(mine)} from your next login on.", wrap=True, hexpand=True), ui.chip("Log out…", log_out_now),
                  spacing=10, css=("note",))


def page_language(app, page):
    waits = later(lambda: log_out(app))
    if waits:
        page.append(waits)
    page.append(ui.box(ui.label("Language of the apps", "h", margin_start=4), ui.label(SAYS, "small", "dim", wrap=True, margin_start=4), chooser(lambda: app.show_page("language")), vertical=True, spacing=8))
    now = "language-" + (lang.chosen() or lang.session())
    if mochi_features.language(now):
        page.append(care.features(app, [now]))
    page.append(ui.group(ui.row("Typing in it", ui.chip("Keyboard", lambda: app.show_page("keyboard")), sub="Persian, Dari, Pashto and all other layouts. Alt + Shift switches between them")))
