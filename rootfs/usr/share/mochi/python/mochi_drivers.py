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
BLUE_SCREEN = "At the next start a blue screen appears. Choose “Enroll MOK”, “Continue”, “Yes”, type this number, and then “Reboot”. Write it down now."
WHY = {"restart": ("NVIDIA's driver is installed", "It works after a restart."),
       "open": ("This start uses the open driver", "Somebody chose that line in the boot menu. NVIDIA's driver is there and comes back with the next normal start."),
       "kernel": ("NVIDIA's driver isn't ready for this kernel", "It is built anew after every update of the kernel, and that hasn't worked yet. Until then the open driver does the work."),
       "key": ("Secure Boot doesn't let NVIDIA's driver start", "The blue screen at the start was missed, or said no. Until then the open driver does the work."),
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
    points = [ui.box(ui.icon(symbol, 15, valign=Gtk.Align.START, margin_top=2), ui.label(line, wrap=True, hexpand=True), spacing=10) for line in lines]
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
    page = Gtk.ScrolledWindow(child=ui.box(*parts, vertical=True, spacing=18, margin_top=4, margin_end=8), hscrollbar_policy=Gtk.PolicyType.NEVER,
                              propagate_natural_height=True, max_content_height=430, min_content_width=420)
    version = f" {cost['version']}" if cost and cost.get("version") else ""
    dialog = Adw.AlertDialog(heading=f"{e['driver']}{version} for {card}", extra_child=page)
    dialog.set_prefer_wide_layout(True)
    dialog.add_response("no", "Close" if stop else "Not now")
    if not stop:
        dialog.add_response("yes", "Install")
        dialog.set_response_appearance("yes", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_close_response("no")
    dialog.connect("response", lambda _d, what: what == "yes" and run())
    dialog.present(win)
    return dialog
