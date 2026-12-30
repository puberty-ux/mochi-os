"""Repair plan, Phase 0, second half: what the first run left open (see phase0.py)."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, WHITE, part, restoring, rows, pixels, say, seen, two_screens  # noqa: E402

OVERLAY = False


def lens(t):
    """The photos show a bright strip in the bar and sharp text behind Settings. Is that the Lens style?"""
    t.guest("for i in $(seq 60); do echo \"Line $i of a long text that lies behind the window, to see whether the glass is frosted.\"; done > /tmp/long.txt")
    t.guest(f"{WHITE} /tmp/long.txt > /dev/null 2>&1 &")
    t.wait_window(set(), 40)
    time.sleep(2)
    before = {c["address"] for c in t.clients()}
    t.guest("setsid mochi-settings --page power > /dev/null 2>&1 &")
    w = t.wait_window(before, 40)
    time.sleep(4)

    def both():
        for style in ("frosted", "lens"):
            t.prefs(LOOK + f', glass_style="{style}"')
            time.sleep(3.5)
            t.shot("settings-over-text-" + style)
            x, y = w["at"]
            picture = pixels(t)
            r = rows(picture, x + 330, x + 900, y + 470, y + 610)          # the empty lower part of the page
            seen(t, f"{style}: brightness of 140 rows of the empty part of Settings, over text", f"from {min(r)} to {max(r)}")
    t.step("B04 and B11  Frosted and Lens", "The same windows with both glass styles: Lens lets sharp text through and bends light into the bar", both)
    t.prefs(LOOK + ', glass_style="frosted"')


def pointer_line(t):
    """Is what a person would type on the running system correct? (Its effect is tested in phase0_pointer.py.)"""
    say(t, "one line to type", "hyprctl eval 'hl.config({cursor={no_hardware_cursors=1}})'; hyprctl setcursor Adwaita 24; hyprctl getoption cursor:no_hardware_cursors")
    before = {c["address"] for c in t.clients()}
    for engine in ("gl", "cairo"):
        t.guest(f"GSK_RENDERER={engine} GSK_DEBUG=renderer setsid mochi-settings --page sound > /tmp/set-{engine}.txt 2>&1 &")
        t.wait_window(before, 40)
        time.sleep(4)
        t.shot("settings-drawn-by-" + engine)
        say(t, f"drawn by {engine}", f"grep -m2 -i renderer /tmp/set-{engine}.txt")
        t.close_all()


def scene(t):
    t.share_port = 8765
    part(t, "B04 B11 lens", lens)
    part(t, "B07 B08 minimise and restore", restoring)
    part(t, "B08 two screens", two_screens)
    part(t, "commands for the real PC", pointer_line)
