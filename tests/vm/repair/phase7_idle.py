"""Phase 7: "idle GPU usage". While nothing moves, nothing may be drawn, whatever is open and wherever the mouse rests.

The virtual PC has no graphics card: its processor does the card's work, so whatever Hyprland uses at rest is what the card would have to do for nothing.
Every situation is left alone for three seconds, then watched for six.

  The mouse    in the middle, at each edge, on the dock, on the bar, on a button
  Panels       each of the desktop's own
  Mochi's apps and the welcome guide, that somebody new sees first
  Other apps   the everyday ones
  Glass        the same in all four modes, with a window that lies behind glass"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import part, seen, usage  # noqa: E402

REST = 6                        # % of a core. A clock with seconds or a blinking text mark needs about 1 to 3.
M, LOUD = {}, {}


def rests(t, what, wait=3, watch=6, shot=True):
    time.sleep(wait)
    a, began = usage(t), time.time()
    time.sleep(watch)
    b, took = usage(t), time.time() - began
    load = {n: round((b[n][0] - a[n][0]) / took, 1) for n in b if n in a}
    M[what] = load
    if load.get("Hyprland", 0) > REST or load.get("mochi-shell", 0) > REST:
        LOUD[what] = load
        if shot:
            t.shot("busy-" + "".join(c if c.isalnum() else "-" for c in what))
    print(f"  {what}: {load}", flush=True)
    return load


def verdict(t, what):
    loud = dict(LOUD)
    LOUD.clear()
    t.check(not loud, f"{what}: nothing is drawn while nothing moves", loud or f"at most {max(m.get('Hyprland', 0) for m in M.values())}% of a core")
    M.clear()


def mouse(t):
    t.close_all()
    time.sleep(4)
    for name, x, y in (("the middle", 640, 400), ("the bottom edge, below the dock", 640, 799), ("the bottom edge, beside the dock", 60, 799), ("the last line above the edge", 640, 795),
                       ("a dock icon", 560, 748), ("between two icons", 587, 748), ("the dock's upper edge", 640, 717), ("the top edge", 640, 0), ("the clock", 1150, 19), ("a sign in the bar", 1016, 19),
                       ("the left edge", 0, 400), ("the right edge", 1279, 400), ("an icon on the desktop", 64, 90)):
        t.move(x, y, .4)
        rests(t, name)
    verdict(t, "the mouse, wherever it rests")


def panels(t):
    t.move(640, 300, .3)
    for name in ("launcher", "quick-settings", "notifications", "calendar", "assistant", "overview", "session", "shortcuts"):
        t.guest(f"mochi-shell-ctl {name}")
        rests(t, name)
        t.key("esc", 1)
        if any(t.state()["popups"].values()):
            t.guest(f"mochi-shell-ctl {name}")
            time.sleep(.8)
    verdict(t, "every panel")


def windows(t, commands, spot=(640, 300)):
    for name, command in commands:
        t.close_all()
        before = {c["address"] for c in t.clients()}
        t.guest(f"systemd-run --user --collect --quiet {command}")
        if not t.wait_window(before, 40):
            seen(t, "didn't open", name)
            continue
        t.move(*spot, .3)
        rests(t, name, wait=8)
    t.close_all()


def own(t):
    windows(t, (("the welcome guide", "mochi-welcome"), ("Settings", "mochi-settings"), ("Settings, Glass", "mochi-settings --page glass"), ("Settings, Wallpaper", "mochi-settings --page wallpaper"),
                ("Settings, Motion", "mochi-settings --page motion"), ("Settings, Network", "mochi-settings --page network"), ("Settings, Sound", "mochi-settings --page sound"),
                ("Task Manager", "mochi-taskmanager"), ("Mochi Share", "mochi-share"), ("Mochi AI", "mochi-ai"), ("Commands", "mochi-commands"), ("Connections", "mochi-connections")))
    verdict(t, "Mochi's own windows")


def others(t):
    windows(t, (("Files", "nautilus --new-window"), ("Text Editor", "gnome-text-editor"), ("Terminal", "ptyxis --new-window"), ("Firefox", "firefox about:blank"), ("Calculator", "gnome-calculator"),
                ("Calendar", "gnome-calendar"), ("Weather", "gnome-weather"), ("Clocks", "gnome-clocks"), ("Writer", "libreoffice --writer"), ("Software", "gnome-software"), ("Music", "rhythmbox")))
    verdict(t, "the everyday apps")


def modes(t):
    t.close_all()
    for mode in ("premium", "balanced", "low", "solid"):
        t.prefs(f'performance="{mode}", glass_style="lens"')
        t.guest("systemd-run --user --collect --quiet gnome-text-editor --new-window")
        time.sleep(4)
        t.move(640, 300, .3)
        rests(t, mode + ", a window")
        t.guest("mochi-shell-ctl quick-settings")
        rests(t, mode + ", a panel over it")
        t.key("esc", .8)
    t.prefs('performance="auto", glass_style="frosted", widgets={"monitor": False, "clock": True, "weather": True}')
    t.close_all()
    rests(t, "the clock and the weather on the desktop")
    t.prefs('widgets={"monitor": True}')
    rests(t, "the system monitor on the desktop")
    t.prefs('widgets={"monitor": False}')
    verdict(t, "every mode of the glass, and the widgets")


def scene(t):
    for name, fn in (("The mouse", mouse), ("Panels", panels), ("Mochi's own windows", own), ("Other apps", others), ("Modes", modes)):
        part(t, name, fn)
