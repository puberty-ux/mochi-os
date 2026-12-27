"""B63: a window opens under a mouse that rests, and then somebody clicks without having moved it (a tap on a touchpad does that).

Does the click reach the new window? Before and after, on the same virtual PC: normal windows, and one that floats like Mochi Settings."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import seen, share  # noqa: E402

LAPTOP = True                                     # its mouse sends nothing while it rests
M = {}


def tries(t, floating, times=5):
    got = 0
    for _ in range(times):
        t.close_all()
        t.guest("rm -f /tmp/pressed; pkill -f press_here.py; sleep .5")
        t.move(200, 700)
        t.move(640, 380)
        before = {c["address"] for c in t.clients()}
        t.guest("systemd-run --user --collect --quiet python3 /tmp/press_here.py " + ("org.mochi.Settings" if floating else ""))
        t.wait_window(before, 30)
        time.sleep(2)
        t.button(True)
        time.sleep(.08)
        t.button(False)
        time.sleep(.7)
        got += t.guest("cat /tmp/pressed 2>/dev/null | wc -l") == "1"
    return got


def half(t, v):
    t.share_port = int(t.share.rpartition(":")[2])
    share(t, "press_here.py")
    M[v] = {"normal": tries(t, False), "floating": tries(t, True)}
    seen(t, f"{v}: clicks that reached the new window, of 5", M[v])


def BEFORE(t):
    if os.environ.get("OVERLAY") != "false":
        half(t, "old")


def scene(t):
    half(t, "new")
    t.check(M["new"] == {"normal": 5, "floating": 5}, "a click without a movement reaches the window that has just opened", M)
