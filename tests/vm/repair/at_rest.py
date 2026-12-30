"""Memory and work at rest, of an ISO exactly as it is: run it on two ISOs to compare them.

Memory hardly depends on how fast the virtual PC happens to be, unlike pictures per second,
so two separate runs can be compared."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import say, seen, usage  # noqa: E402

OVERLAY = False
QUIET = 20


def measure(t, when):
    a, began = usage(t), time.time()
    time.sleep(QUIET)
    b, took = usage(t), time.time() - began
    seen(t, f"{when}: whole system, MiB", t.guest("free -m | awk '/^Mem:/{print $2 - $7}'").strip())
    for name, (ticks, pss) in sorted(b.items()):
        seen(t, f"{when}: {name}", f"{pss / 1024:.0f} MiB, {(ticks - a[name][0]) / took:.2f}% of a core")


def scene(t):
    t.close_all()
    t.move(640, 400, .3)
    time.sleep(60)
    measure(t, "a minute after the start")
    for what in ("launcher", "quick-settings", "calendar"):
        t.guest(f"mochi-shell-ctl {what}")
        time.sleep(3)
        t.key("esc", 1)
    t.guest("systemd-run --user --quiet mochi-settings")
    time.sleep(8)
    t.close_all()
    time.sleep(30)
    measure(t, "after opening the launcher, Quick Settings, the calendar and Settings once")
    say(t, "the biggest programs", "ps -eo rss,comm --sort=-rss | head -14; free -m")
    t.check(True, "measured")
