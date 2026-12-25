"""Phase 5, one more question: what does Night Light cost where Hyprland does it (the open NVIDIA driver, virtual PCs)?

Off and on in turn, in the owner's look (Balanced, Lens, 8 px). The processor plays the graphics card here, so one more pass
over the whole picture weighs far more than on a real one. "SEEN" lines are measurements."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, new_window, part, seen, share, usage  # noqa: E402
from phase3_speed import PLAIN, WORK  # noqa: E402

OWNER = 'performance="balanced", glass_style="lens", blur=8'
REST, SPEED = {False: [], True: []}, {False: {}, True: {}}
WORDS = {False: "off", True: "on"}


def switch(t, on):
    t.prefs(f"night_light={on}")
    for _ in range(40):
        warm = "night.frag" in t.guest("hyprctl getoption decoration:screen_shader")
        if warm == on and t.state()["quick"]["night"]["on"] == on:
            return
        time.sleep(.5)
    t.check(False, f"Night Light goes {WORDS[on]}", t.state()["quick"]["night"])


def rest(t, on):
    t.move(640, 400, .3)
    time.sleep(12)
    a, began = usage(t), time.time()
    time.sleep(30)
    b, took = usage(t), time.time() - began
    REST[on].append(round((b["Hyprland"][0] - a["Hyprland"][0]) / took, 2))
    seen(t, f"Night Light {WORDS[on]}, nothing happens for 30 s: Hyprland", f"{REST[on][-1]}% of a core")


def speed(t, on):
    for what, fn in WORK[1:]:
        a, began = usage(t), time.time()
        t.guest("rm -f /tmp/fps.json; GSK_RENDERER=cairo python3 /tmp/fps_probe.py 6 > /tmp/fps.json 2>/dev/null &")
        time.sleep(.6)
        fn(t)
        time.sleep(max(0, 7.5 - (time.time() - began)))
        b, took = usage(t), time.time() - began
        f = json.loads(t.guest("cat /tmp/fps.json") or "{}")
        SPEED[on].setdefault(what, []).append((f.get("fps") or 0, f.get("p95_ms") or 0, (b["Hyprland"][0] - a["Hyprland"][0]) / took))


def scene(t):
    t.share_port = type(t).share.rsplit(":", 1)[1]
    t.close_all()
    share(t, "fps_probe.py")
    t.prefs(f"{LOOK}, {PLAIN['new']}")
    t.prefs(OWNER)
    time.sleep(3)
    for on in (False, True, False, True):
        switch(t, on)
        part(t, f"at rest, {WORDS[on]}", lambda t_, on=on: rest(t_, on))
        new_window(t)
        part(t, f"speed, {WORDS[on]}", lambda t_, on=on: speed(t_, on))
        if on:
            t.shot("night-light")
    switch(t, False)
    for what in SPEED[False]:
        off, on = ([sum(v) / len(v) for v in zip(*SPEED[k][what])] for k in (False, True))
        seen(t, what, f"off {off[0]:.0f} pictures/s, slowest 5% {off[1]:.0f} ms, Hyprland {off[2]:.0f}%; on {on[0]:.0f}, {on[1]:.0f} ms, {on[2]:.0f}%")
    t.check(max(REST[True]) < max(REST[False]) + 1, "Night Light costs nothing while nothing moves", REST)
