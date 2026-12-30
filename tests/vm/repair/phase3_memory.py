"""Phase 3: what the desktop's program keeps when it draws with OpenGL, as it does on a PC with a graphics card.

phase3_speed measures the same long day with the processor drawing, which is what a PC without a card gets.
Here three days follow one another: what a panel needs once (its surface, its shaders) comes on the first,
what is never given back comes on every one of them. The virtual PC has no graphics card: its OpenGL is
computed by the processor, and everything that would lie in a card's own memory counts as the program's.
So only the difference between the days says something, not the sum.

With "overlay" in run.json the ISO as it is comes first, then this checkout's files."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, new_window, part, say, seen, usage  # noqa: E402
from phase3_lab import kinds  # noqa: E402
from phase3_speed import GROW, PLAIN, SAVE  # noqa: E402

M = {"old": {}, "new": {}}
DAYS = 3
DROP = "~/.config/systemd/user/mochi-shell.service.d"


def panels(t):
    for name in ("quick-settings", "notifications", "calendar", "assistant", "session", "shortcuts"):
        t.guest(f"for i in 1 2 3 4; do mochi-shell-ctl {name}; sleep .8; mochi-shell-ctl {name}; sleep .4; done")


def into_the_dock(t):
    """A window flies into the dock and back: the shell gets a picture of it for that."""
    if not t.clients():
        new_window(t)
    for _ in range(5):
        w = next(iter(t.clients()))["address"]
        t.guest(f"mochi-shell-ctl minimise {w}; sleep 1.3; mochi-shell-ctl restore {w}; sleep 1.3")
    t.close_all()


def along_the_dock(t):
    for _ in range(3):
        t.move(330, 745, .3)
        t.move(950, 745, 1.2)
    t.move(640, 300, .4)


MORE = (("every other panel, 4 times", panels), ("a window into the dock and back, 5 times", into_the_dock), ("the pointer along the dock, 3 times", along_the_dock),
        ("the dock to the side and back, 4 times", SAVE % (8, "dock_position=(\"left\", \"bottom\")[i % 2]", "1.2")))


def days(t, v):
    t.share_port = type(t).share.rsplit(":", 1)[1]
    t.close_all()
    t.prefs(f"{LOOK}, {PLAIN[v]}")
    t.guest(f"mkdir -p {DROP}; printf '[Service]\\nEnvironment=GSK_RENDERER=gl\\n' > {DROP}/test.conf; systemctl --user daemon-reload; systemctl --user restart mochi-shell; sleep 16")
    kinds(t, f"{v}: at the start")
    last = began = usage(t)["mochi-shell"][1] / 1024
    out = {"at the start": round(began)}
    for day in range(1, DAYS + 1):
        for what, do in (*GROW, *MORE):
            do(t) if callable(do) else t.guest(do, 100)
            time.sleep(6)                      # 4 seconds after the last panel closed, what is free goes back
            now = usage(t)["mochi-shell"][1] / 1024
            out.setdefault(what, []).append(round(now - last, 1))
            last = now
        out[f"after day {day}"] = round(last)
        seen(t, f"{v}: after day {day}, MiB", round(last))
    M[v] = out
    seen(t, f"{v}: with OpenGL, MiB, day by day", out)
    kinds(t, f"{v}: at the end")
    say(t, f"{v}: which program is how big (the way the film tour counts)", "ps -eo rss,comm --sort=-rss | head -4")
    t.guest(f"rm -r {DROP}; systemctl --user daemon-reload; systemctl --user restart mochi-shell; sleep 6")


def BEFORE(t):
    if os.environ.get("OVERLAY") != "false":
        part(t, "old: three days with OpenGL", lambda t_: days(t_, "old"))


def scene(t):
    part(t, "new: three days with OpenGL", lambda t_: days(t_, "new"))
    print("RESULT " + json.dumps(M), flush=True)
    new = M["new"]
    more = [new[f"after day {day + 1}"] - new[f"after day {day}"] for day in range(1, DAYS)]
    # 0.5-test2: 294 and 161. Without giving back what is free (0.5-test3's first try): 85 and 29. 0.5-test3, twice: 19 and 7,
    # -3 and 22. One day more or less differs by that much, so the check looks at both together.
    t.check(sum(more) < 50, "with OpenGL, too: the second and the third day add little", f"{more} MiB; {new}")
