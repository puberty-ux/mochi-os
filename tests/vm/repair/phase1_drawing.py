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
from phase0_pointer import SUDO, new_login  # noqa: E402
import phase1_pointer  # noqa: E402
from phase1_pointer import keep_helper  # noqa: E402

GRAPHICS = "virtio"
BEFORE = phase1_pointer.BEFORE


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


BROKEN = """

# ---- only in this virtual PC, for a test: OpenGL loses the first quarter of every ring
def _broken(scale):
    from gi.repository import Gdk, Graphene, Gsk, Gtk
    s = Gtk.Snapshot()
    s.append_node(scene(scale))
    s.scale(scale, scale)
    dark = Gdk.RGBA()
    dark.parse("#1b2523")
    for i, paint in enumerate(("#7fe3c0", "#8fb8ff", "#c7b6ff", "#ffb7a8", "#e8d08a")):
        s.append_color(dark, Graphene.Rect().init(13 + 42 * i, 13, 19, 19))
        dot, colour = Gsk.RoundedRect(), Gdk.RGBA()
        colour.parse(paint)
        dot.init_from_rect(Graphene.Rect().init(18 + 42 * i, 18, 28, 28), 14)
        s.push_rounded_clip(dot)
        s.append_color(colour, dot.bounds)
        s.pop()
    return s.to_node()
"""


def broken_on_purpose(t):
    """The page and the message when a way of drawing really is wrong. The fault is put in by this test."""
    with open(os.path.join(t.serve, "broken.py"), "w") as fh:
        fh.write(BROKEN)
    t.guest(f"curl -s -o /tmp/broken.py http://10.0.2.2:8765/broken.py; {SUDO} sh -c 'cp /usr/share/mochi/python/mochi_graphics.py /tmp/right.py; "
            "cat /tmp/broken.py >> /usr/share/mochi/python/mochi_graphics.py; "
            "sed -i \"s/render_texture(scene(scale), area)/render_texture(_broken(scale) if kind == \\\"gl\\\" else scene(scale), area)/\" "
            "/usr/share/mochi/python/mochi_graphics.py'; grep -c '_broken(scale) if' /usr/share/mochi/python/mochi_graphics.py")
    settings(t)

    def look():
        t.set("Draw it", 9)
        t.move(*t.control("Draw apps by the processor"))
        time.sleep(2)
        t.shot("broken-on-purpose")
        t.click(*t.mouse, 3)
        t.set("Switch now", 8)
        t.shot("broken-on-purpose-switched")
    t.step("A fault put in on purpose, for this test", "OpenGL loses a quarter of every ring. The comparison sees it; one click takes a way that is right", look)
    state = memory(t)
    t.check(state["tests"].get("gl") == "rings are incomplete" and state["tests"].get("cairo") == "", "the picture test recognises broken rings", state["tests"])
    after = drawn_with(t)
    t.check(after[:2] == ("cairo", "cairo"), "and one click takes the desktop to a way that is right", after)
    t.close_all()
    t.guest(f"{SUDO} cp /tmp/right.py /usr/share/mochi/python/mochi_graphics.py")


def crash(t):
    """The desktop's program dies twice, the way a broken driver would take it down. Then its message
    has to come by itself, and the button on it has to open the right page."""
    t.move(640, 300)
    for n in (1, 2):
        t.guest("kill -SEGV $(systemctl --user show -p MainPID --value mochi-shell)")
        if n == 1:
            time.sleep(6)
    came = False
    for _ in range(40):
        time.sleep(.5)
        if t.state()["toasts"]:
            came = True
            break
    time.sleep(.6)
    t.shot("after-two-crashes")
    t.check(came, "a message comes by itself")
    time.sleep(18)                         # ordinary messages leave after 5 seconds, the service forgets them after 15
    t.check(t.state()["toasts"] == 1 and "crashed twice" in t.guest("makoctl list -j"), "and it stays until the person reacts")
    t.move(1049, 158, .8)                  # "Open Graphics"
    time.sleep(.6)
    t.shot("message")
    t.click(1049, 158, 5)
    opened = t.guest("pgrep -af 'mochi-settings.*graphics' | head -1")
    t.shot("message-opened-graphics")
    t.check("graphics" in opened and any(c["class"] == "org.mochi.Settings" for c in t.clients()), "and its button opens Settings, Graphics", opened[:120])
    t.close_all()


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
    t.prefs('drawing="gl"')
    time.sleep(2)
    t.guest("mochi-graphics switch")
    time.sleep(6)
    broken_on_purpose(t)
    t.prefs('drawing="auto"')
    time.sleep(2)
    new_login(t)
    log = say(t, "automatic again", "grep -E 'drawn|changes' ~/.local/state/mochi/session.log; mochi-graphics")
    t.check("gl" not in drawn_with(t)[:2], "Automatic: OpenGL is no longer asked for", drawn_with(t))
    t.check("OpenGL is left out" not in log or drawn_with(t)[0] == "cairo", "and what crashed stays left out")
