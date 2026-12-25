"""The magnifier, when the mouse rests: is the picture on the screen whole?

In the tour's picture of it a strip of an older picture is left, in every version. The tour takes it in the moment when the mouse
stops, so it may be nothing but that. Or something really stays behind. So here the same is looked at again after the mouse
has rested, and compared with a screen that was drawn anew from top to bottom."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import pixels, seen  # noqa: E402

SPOTS = (300, 300), (900, 500), (640, 200), (200, 700)


def differs(a, b):
    """How many dots of the screen."""
    return sum(max(abs(p - q) for p, q in zip(a[2][i:i + 3], b[2][i:i + 3])) > 16 for i in range(0, len(a[2]), 3))


def scene(t):
    t.close_all()
    t.guest("systemd-run --user --quiet mochi-settings")
    time.sleep(7)
    t.prefs("magnifier=True")
    time.sleep(2)
    for n, (x, y) in enumerate(SPOTS):
        t.move(x, y, 1)
        at_once = pixels(t)
        t.shot(f"{n}-at-once")
        time.sleep(1.5)
        rested = pixels(t)
        t.shot(f"{n}-rested")
        t.prefs("magnifier=False")
        time.sleep(2)
        t.prefs("magnifier=True")            # it gets small and big again: everything is drawn anew
        time.sleep(2.5)
        anew = pixels(t)
        t.shot(f"{n}-anew")
        seen(t, f"the mouse stops at {x}, {y}: dots that are still another picture at once", differs(at_once, anew))
        left = differs(rested, anew)
        t.check(left < 4000, f"the mouse rests at {x}, {y}: the magnified picture is whole", f"{left} dots are different")
    t.prefs("magnifier=False")
    t.close_all()
