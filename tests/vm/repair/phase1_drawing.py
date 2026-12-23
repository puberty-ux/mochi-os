"""Repair plan, Phase 1: how windows are drawn, the picture test and the way back.

The virtual PC has no NVIDIA card, so the fault itself can't be shown here. What can be
shown: Settings, Graphics works on the full desktop, "Switch now" changes the running
desktop, a choice survives a new login, and a desktop that crashes twice while drawing
comes back another way and says why.
"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import say, seen  # noqa: E402
from phase0_pointer import new_login  # noqa: E402
from phase1_pointer import BEFORE, keep_helper  # noqa: E402,F401  (preview-vm.py calls BEFORE)

GRAPHICS = "virtio"


def drawn_with(t):
    """How the desktop's own program is drawn, from what it has loaded, and what new programs are told."""
    told = t.guest("systemctl --user show-environment | grep '^GSK_RENDERER=' | cut -d= -f2")
    pid = t.guest("systemctl --user show -p MainPID --value mochi-shell")
    here = t.guest(f"tr '\\0' '\\n' < /proc/{pid}/environ | grep '^GSK_RENDERER=' | cut -d= -f2")
    gl = t.guest(f"grep -c 'libEGL\\|libgallium' /proc/{pid}/maps").split()
    return told, here, gl[:1] not in ([], ["0"])


def memory(t):
    return json.loads(t.guest("cat ~/.local/state/mochi/graphics.json"))


def settings(t):
    """The normal Settings window on this page, with the tests' remote control (it only says where things are)."""
    tour(t, "open_settings")(t, "graphics")
    time.sleep(3)


def tour(t, name):
    return type(t).control.__globals__[name]


def page(t):
    """The page as a person meets it."""
    t.move(640, 400)
    time.sleep(1.5)
    t.shot("graphics-page")
    t.set("Draw it", 9)
    t.shot("graphics-pictures")
    t.move(*t.control("Draw apps by the processor"))
    time.sleep(1.5)
    t.shot("graphics-pictures-end")


def crash(t):
    """The desktop's program dies twice, the way a broken driver would take it down."""
    t.move(640, 300)
    for n in (1, 2):
        t.guest("kill -SEGV $(systemctl --user show -p MainPID --value mochi-shell)")
        time.sleep(6 if n == 1 else 9)
    t.shot("after-two-crashes")
    time.sleep(3)


def scene(t):
    keep_helper(t)
    t.close_all()
    say(t, "before", "mochi-graphics; cat ~/.local/state/mochi/session.log | head -8")
    settings(t)
    t.step("Settings, Graphics", "Who draws the pointer and the windows, and why. The picture test draws the same picture three ways", lambda: page(t))
    state = memory(t)
    t.check(state["tests"].get("gl") == "" and state["tests"].get("cairo") == "", "the picture test ran on the full desktop", state["tests"])
    seen(t, "what Mochi noticed", state["history"][-1])

    def switch():
        t.prefs('drawing="gl"')
        time.sleep(3)
        t.shot("graphics-switch-offered")
        t.set("Switch now", 9)
        t.shot("graphics-switched")
    before = drawn_with(t)
    t.step("Another way of drawing, without a new login", "\"Switch now\": the bar and the dock start again and are drawn with OpenGL", switch)
    after = drawn_with(t)
    t.check(before[0] != "gl" and after == ("gl", "gl", True), "Switch now: the desktop is really drawn with OpenGL", f"{before} -> {after}")
    t.close_all()
    settings(t)
    t.shot("graphics-opened-again")
    t.close_all()
    t.key("meta_l-ret", 4)                          # started by Hyprland, not by the dock
    env = t.guest("for p in $(pidof ptyxis); do tr '\\0' '\\n' < /proc/$p/environ | grep '^GSK_RENDERER='; done | sort | uniq -c")
    t.check("GSK_RENDERER=gl" in env, "a program opened with a shortcut follows too", env)
    t.close_all()

    new_login(t)
    t.check(drawn_with(t)[0] == "gl", "the choice is still there after a new login", drawn_with(t))
    log = say(t, "the log of this start", "grep -E 'drawn|changes' ~/.local/state/mochi/session.log")
    t.check("Apps and panels drawn with OpenGL: you chose this." in log, "and the log says why")

    t.step("The desktop crashes twice while drawing", "It comes back by itself, drawn by the processor, and says so", lambda: crash(t))
    now = drawn_with(t)
    t.check(now[:2] == ("cairo", "cairo"), "after two crashes the processor draws the desktop", now)
    t.check(t.guest("systemctl --user is-active mochi-shell") == "active", "the desktop is back")
    notes = t.guest("makoctl list -j; makoctl history -j")
    t.check("crashed twice while drawing with OpenGL" in notes and "Open Graphics" in notes, "it says what happened, with a button to Graphics")
    say(t, "written down", "mochi-graphics; journalctl --user -b --no-pager -u mochi-shell.service | tail -12")
    t.prefs('drawing="auto"')
    time.sleep(2)
    new_login(t)
    said = drawn_with(t)
    t.check(said[0] == "cairo", "Automatic again: this virtual PC has no 3D driver, so the processor draws", said)
