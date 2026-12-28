"""Phase 7: many windows at once. Real programs, one, four and nine of them, on two workspaces.

  Smoothness   pictures per second and the slowest ones: at rest, changing the workspace, the overview, minimising and bringing back; in the mode that Mochi
               chooses for a middling card (Balanced), and in Low resource. The processor draws here, so what counts is how it changes with the number of windows.
  Work at rest the desktop does nothing while nothing moves, however many windows are open: that is what a graphics card has to do then, too
  Memory       what each window costs the desktop itself"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import part, seen, share, usage  # noqa: E402
from phase3_speed import nothing, overview, spaces  # noqa: E402

APPS = ("org.gnome.TextEditor", "org.gnome.Calculator", "org.gnome.Nautilus", "org.gnome.clocks", "org.gnome.Weather", "org.gnome.Calendar", "org.gnome.Papers", "org.gnome.Logs", "org.gnome.Characters")
M = {}


def minimise(t):
    for _ in range(3):
        t.key("meta_l-m", 1)
        s = t.state()
        n = next((i for i, d in enumerate(s["docks"][0]) if "minimised" in d), None)
        if n is not None:
            t.click(s["dock_spots"][0][n]["at"], 748, .8)


WORK = (("nothing moves", nothing), ("workspaces", spaces), ("overview", overview), ("minimise and back", minimise))


def open_until(t, number):
    """So many windows; every other one goes to workspace 2."""
    while len(t.clients()) < number:
        have = {c["address"] for c in t.clients()}
        t.key(f"meta_l-{1 + len(have) % 2}", .8)
        t.guest(f"systemd-run --user --collect --quiet gtk-launch {APPS[len(have) % len(APPS)]} || systemd-run --user --collect --quiet ptyxis --new-window")
        if not t.wait_window(have, 25):
            t.key("meta_l-ret", 4)
        time.sleep(1.2)
        if len(t.clients()) <= len(have):
            break
    t.key("meta_l-1", 2)
    return len(t.clients())


def measure(t, number, mode):
    out = M.setdefault(mode, {}).setdefault(number, {})
    for what, fn in WORK:
        a, began = usage(t), time.time()
        t.guest("rm -f /tmp/fps.json; GSK_RENDERER=cairo python3 /tmp/fps_probe.py 7 > /tmp/fps.json 2>/dev/null &")
        time.sleep(.6)
        fn(t)
        time.sleep(max(0, 8.5 - (time.time() - began)))
        b, took = usage(t), time.time() - began
        f = json.loads(t.guest("cat /tmp/fps.json") or "{}")
        out[what] = f.get("fps") or 0
        seen(t, f"{mode}, {number} windows, {what}", f"{f.get('fps') or 0:.1f} pictures/s, slowest 5% {f.get('p95_ms') or 0:.0f} ms, worst {f.get('worst_ms') or 0:.0f} ms, "
             f"Hyprland {(b['Hyprland'][0] - a['Hyprland'][0]) / took:.0f}% of a core")


def rest(t, number):
    t.move(640, 300, .3)
    time.sleep(10)
    a, began = usage(t), time.time()
    time.sleep(20)
    b, took = usage(t), time.time() - began
    share_of = {n: round((b[n][0] - a[n][0]) / took, 2) for n in b}
    size = {n: round(b[n][1] / 1024) for n in b}
    t.check(share_of["Hyprland"] < 3 and share_of["mochi-shell"] < 1, f"{number} windows, nothing moves: the desktop does nothing", f"{share_of} % of a core, {size} MiB")
    return size


def scene(t):
    t.share_port = type(t).share.rsplit(":", 1)[1]
    share(t, "fps_probe.py")
    t.close_all()                        # the welcome guide
    sizes = {}

    def all_of_it(t):
        for number in (1, 4, 9):
            there = open_until(t, number)
            t.check(there >= number, f"{number} windows are open", there)
            t.shot(f"windows-{number}")
            sizes[number] = rest(t, number)
            for mode in ("balanced", "low"):
                t.prefs(f'performance="{mode}"')
                time.sleep(3)
                measure(t, number, mode)
            t.prefs('performance="auto"')
            time.sleep(2)
    t.step("One, four and nine windows", "Workspaces, the overview, minimising; measured in two modes", lambda: part(t, "Many windows", all_of_it), fast=8)
    seen(t, "memory with 1, 4, 9 windows, MiB", sizes)
    if 9 in sizes and 1 in sizes:
        t.check(sizes[9]["mochi-shell"] - sizes[1]["mochi-shell"] < 12, "eight more windows cost the desktop's program little", sizes)
    for mode, by in M.items():
        if 9 in by and 1 in by:
            t.check(by[9]["workspaces"] > by[1]["workspaces"] * .5, f"{mode}: with nine windows it is not half as smooth as with one", {n: v["workspaces"] for n, v in by.items()})
