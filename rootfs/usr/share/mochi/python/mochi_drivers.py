"""NVIDIA's own driver, for the windows of Settings and Mochi AI: what somebody should know before, how far it is, what is left to do.

The work itself is done by /usr/bin/mochi-drivers, as root and in the background: it goes on when the window is closed.
"""

import json
import os
import subprocess

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk  # noqa: E402

import mochi_ui as ui  # noqa: E402

TOOL = os.environ.get("MOCHI_DRIVERS", "/usr/bin/mochi-drivers")
PROGRESS = os.environ.get("MOCHI_DRIVERS_PROGRESS", "/run/mochi/drivers.json")
BLUE_SCREEN = ("At the next start a blue screen appears. Press any key within ten seconds, choose “Enroll MOK”, “Continue”, “Yes”, and type this number (nothing is shown "
               "while you type). Then “Reboot”. Write it down now.")
WHY = {"restart": ("NVIDIA's driver is installed", "It works after a restart."),
       "open": ("This start uses the open driver", "Somebody chose that line in the boot menu. NVIDIA's driver is there and comes back with the next normal start."),
       "kernel": ("NVIDIA's driver isn't ready for this kernel", "It is built anew after every update of the kernel, and that hasn't worked yet. Until then the open driver does the work."),
       "key": ("Secure Boot doesn't let NVIDIA's driver start", "The blue screen at the start was missed or said no, or Secure Boot was switched on later. Until then the open driver does the work."),
       "other": ("NVIDIA's driver is installed, but doesn't run", "The open driver does the work instead. Logs can tell why.")}


class DriverError(Exception):
    """Something the person should read."""


def ask(what, *more):
    return json.loads(_run([TOOL, what, "--json", *more], 60))


def _run(argv, timeout):
    try:
        res = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise DriverError(str(err)) from err
    if res.returncode in (126, 127) and "mochi-drivers:" not in res.stderr:
        raise DriverError("Nothing was changed: that needs your password.")
    if res.returncode:
        raise DriverError(res.stderr.strip().removeprefix("mochi-drivers: ") or "It didn't work.")
    return res.stdout


def as_root(*args, timeout=900):
    """polkit asks for the password. (Asking for the size needs none.)"""
    return _run([TOOL, *args] if "MOCHI_DRIVERS" in os.environ else ["pkexec", TOOL, *args], timeout)


def cost():
    """What the install would fetch, asked now. Takes a while the first time."""
    return json.loads(as_root("size", "--json"))


def start(doing, *more):
    as_root(doing, "--background", *more)


def going_on():
    """How far it is: {"doing", "says", "part": 0-1 or None, "done", "error", "restart", "mok"}, or {} when there was nothing since the start."""
    try:
        with open(PROGRESS, encoding="utf-8") as fh:
            now = json.load(fh)
    except (OSError, ValueError):
        return {}
    if not now.get("done") and not os.path.isdir(f"/proc/{now.get('pid')}"):
        now.update(done=True, error="It was interrupted. Try again.")
    return now


def _part(title, lines, symbol):
    points = []
    for line in lines:
        mark = ui.icon(symbol, 15)
        mark.set_valign(Gtk.Align.START)
        mark.set_margin_top(2)
        points.append(ui.box(mark, ui.label(line, wrap=True, hexpand=True), spacing=10))
    return ui.box(ui.label(title, "h"), *points, vertical=True, spacing=7)


def explain(win, e, card, run, cost=None, free=None, live=False, trouble=""):
    """What it brings, what happens, and the way back. run() after "Install".
    e: what `mochi-drivers explain` says; cost: what cost() says, or trouble: why it couldn't; free: bytes that are free on the disk."""
    steps = list(e["steps"])
    if cost:
        steps.insert(0, f"{cost['download']} are downloaded, {cost['disk']} on the disk." + (f" {free / 1e9:.0f} GB are free." if free else ""))
    room = not cost or not free or cost["need"] < free
    parts = [_part("What you get", e["good"], "check-circle"), _part("What happens", steps, "wrench"), _part("The way back", e["back"], "clock-counter-clockwise")]
    stop = None
    if live:
        stop = "Mochi runs from the USB stick now, and a driver needs a restart that it wouldn't survive. Install Mochi on the disk first."
    elif trouble:
        stop = trouble
    elif not room:
        stop = f"There isn't enough room: with the building it wants {cost['need'] / 1e9:.1f} GB."
    if stop:
        parts.insert(0, ui.box(ui.icon("warning", 18), ui.label(stop, wrap=True, hexpand=True), spacing=10, css=("note",)))
    version = f" {cost['version']}" if cost and cost.get("version") else ""
    dialog = Adw.Dialog(content_width=660)
    answers = [ui.chip("Close" if stop else "Not now", lambda: dialog.close())]
    if not stop:
        answers.append(ui.chip("Install", lambda: (dialog.close(), run())))
        answers[-1].add_css_class("on")
    head = ui.label(f"{e['driver'].removesuffix(version)}{version} for {card}", "big", wrap=True)
    page = ui.box(head, *parts, ui.box(*answers, spacing=8, halign=Gtk.Align.END), vertical=True, spacing=18, margin_top=22, margin_bottom=20, margin_start=24, margin_end=24)
    dialog.set_title(head.get_label())
    dialog.set_child(Gtk.ScrolledWindow(child=page, hscrollbar_policy=Gtk.PolicyType.NEVER, propagate_natural_height=True))
    dialog.set_default_widget(answers[-1])
    dialog.set_focus(answers[0])
    dialog.present(win)
    return dialog
