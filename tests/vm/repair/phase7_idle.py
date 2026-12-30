"""Phase 7: "idle GPU usage". While nothing moves, nothing may be drawn, whatever is open and wherever the mouse rests.

The kernel counts how many pictures a second reach the screen: that is the work of a graphics card, whatever draws them. (The processor's time says less: it
plays the card here, and one big picture a second with frosted glass costs it more than sixty small ones.) Every situation is left alone for a while, then
watched for six seconds.

  The mouse    in the middle, at each edge, on the dock, on the bar, on a button
  Panels       each of the desktop's own
  Mochi's apps and the welcome guide, that somebody new sees first
  Other apps   the everyday ones
  Glass        the same in all four modes, with a window that lies behind glass"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "laptop")]
from host import SUDO  # noqa: E402
from phase0 import part, seen, share, usage  # noqa: E402

REST = 2.6                      # pictures a second: a clock with seconds, a text mark that blinks, Task Manager's numbers
M, LOUD = {}, {}
COUNT = SUDO + (" sh -c 'cd /sys/kernel/tracing; e=events/drm/drm_vblank_event_delivered/enable; echo 1 > $e; echo > trace; sleep %d; "
                "grep -c drm_vblank_event_delivered trace; echo 0 > $e' 2>/dev/null | tail -1")


def pictures(t, seconds=6):
    said = t.guest(COUNT % seconds)
    return round(int(said) / seconds, 1) if said.isdigit() else None


def rests(t, what, wait=3):
    time.sleep(wait)
    a, began = usage(t), time.time()
    many = pictures(t)
    b, took = usage(t), time.time() - began
    M[what] = {"pictures a second": many, **{n: f"{(b[n][0] - a[n][0]) / took:.1f}% of a core" for n in b if n in a}}
    if many is None or many > REST:
        LOUD[what] = M[what]
        t.shot("busy-" + "".join(c if c.isalnum() else "-" for c in what))
    print(f"  {what}: {M[what]}", flush=True)


def verdict(t, what):
    loud = dict(LOUD)
    LOUD.clear()
    t.check(not loud, f"{what}: nothing is drawn while nothing moves", loud or {k: m["pictures a second"] for k, m in M.items()})
    M.clear()


def control(t):
    """Does the counter count? A dot that asks for a new picture all the time."""
    t.close_all()
    share(t, "fps_probe.py")
    t.guest("(GSK_RENDERER=cairo python3 /tmp/fps_probe.py 9 > /tmp/fps.json 2>/dev/null &) ; sleep 1")
    many = pictures(t)
    t.guest("sleep 3")
    t.check(many and many > 20, "the counter of pictures works: it sees a dot that moves all the time", many)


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
        if name == "Task Manager":
            time.sleep(3)
            t.step("Task Manager, and a mouse that lies still", "Look at the line under the mouse, and at the scroll bar", lambda: time.sleep(9))
        rests(t, name, wait=16)                  # GTK's text mark fades in and out for ten seconds after the last key, then it stays
    t.close_all()


def own(t):
    windows(t, (("the welcome guide", "mochi-welcome"), ("Settings", "mochi-settings"), ("Settings, Glass", "mochi-settings --page glass"), ("Settings, Wallpaper", "mochi-settings --page wallpaper"),
                ("Settings, Motion", "mochi-settings --page motion"), ("Settings, Network", "mochi-settings --page network"), ("Settings, Sound", "mochi-settings --page sound"),
                ("Task Manager", "mochi-taskmanager"), ("Mochi Share", "mochi-share"), ("Mochi AI", "mochi-ai-panel"), ("Commands", "mochi-commands"), ("Connections", "mochi-connections")))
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
        rests(t, mode + ", a window", wait=12)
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
    t.share_port = type(t).share.rsplit(":", 1)[1]
    for name, fn in (("The counter", control), ("The mouse", mouse), ("Panels", panels), ("Mochi's own windows", own), ("Other apps", others), ("Modes", modes)):
        part(t, name, fn)
