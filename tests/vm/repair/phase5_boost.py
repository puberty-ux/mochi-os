"""Phase 5: AI Boost and the desktop (B57, B58). It makes room for a big app and squeezes everybody else's memory. Afterwards the desktop
must go on as if nothing had been, also when something new is opened. In 0.5-test4 it stood still for seconds then, in the icon test for more than ten: the
programs' own files had been thrown out of the memory, and were read from the ISO and unpacked again. And that looked like a shortage
of memory, so AI Boost switched itself on again, after somebody had switched it off.

The start matters: Mochi Settings and Quick Settings are opened for the first time after AI Boost. So the last version needs a run of its own."""
import math
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import part, seen, usage  # noqa: E402
from phase5_icons import LOOKS  # noqa: E402
from phase5_truth import quick  # noqa: E402

SUDO = "printf '\\n' | sudo -S -p ''"


def verdict(t, ok, what, detail=""):
    """The last version doesn't have to pass: what it did is written down."""
    if t.new:
        t.check(ok, what, detail)
    else:
        seen(t, f"old: {what}: {'yes' if ok else 'NO'}", detail)


def silences(t):
    return [float(s) for s in re.findall(r"SILENT for ([\d.]+) s", t.guest("cat /tmp/gaps.txt"))]


def memory(t):
    total, free = (int(n) for n in t.guest("free -m | awk 'NR == 2 {print $2, $7}'").split())
    return f"{total - free} of {total} MiB in use"


def squeezed(t):
    """On and off, three times, like somebody who tries a few models."""
    freed = []
    for _ in range(3):
        said = t.guest("mochi-lowram on 2>/dev/null; sleep 4; mochi-lowram off 2>/dev/null; sleep 6", timeout=85)
        freed.append(float((re.findall(r"Freed ([\d.]+) MiB", said) or [0])[0]))
    seen(t, "AI Boost, three times on and off: MiB that it says it freed", freed)
    seen(t, "memory now", memory(t))
    t.check(sum(freed) > 100, "AI Boost makes room", freed)


def circles(t, seconds):
    """A hand that can't keep still: in the film the pointer shows when nothing moves any more."""
    began = time.time()
    while time.time() - began < seconds:
        angle = (time.time() - began) * 4
        t.move(330 + 90 * math.cos(angle), 560 + 60 * math.sin(angle), .1)


def opened(t):
    """The fourth time with its switch, and then something that nobody has opened yet: Mochi Settings."""
    work = usage(t)["Hyprland"][0]
    quick(t)
    x, y = t.where("AI Boost is")

    def go():
        t.click(x + 30, y + 14, .1)
        circles(t, 5)
        t.click(x + 30, y + 14, .1)
        circles(t, 10)
        t.guest("rm -f /tmp/opened; (a=$(date +%s%3N); until hyprctl clients | grep -q org.mochi.Settings; do sleep .1; done; echo $(($(date +%s%3N) - a)) > /tmp/opened) > /dev/null 2>&1 &")
        t.key("meta_l-i", .1)
        circles(t, 22)                       # (in 0.5-test4 it took up to 17 seconds)
    t.step(f"{'After' if t.new else 'Before'}: AI Boost on, off, then Mochi Settings", "The mouse goes round in circles all the time", go)
    time.sleep(6)
    t.shot("after-ai-boost")
    seen(t, "until Mochi Settings were open, ms", t.guest("cat /tmp/opened") or "more than 28,000")
    found = silences(t)
    seen(t, "Hyprland's work for all of it, s", (usage(t)["Hyprland"][0] - work) / 100)
    verdict(t, max(found, default=0) < 1.5, "AI Boost on and off, then something new is opened: the desktop never stands still", found or "no silence of more than 0.3 s")
    t.key("esc", 1)
    t.close_all()


def left_alone(t):
    """It was switched off by hand. For the next four minutes it stays off, whatever the memory looks like."""
    for _ in range(4):
        time.sleep(60)
    said = t.guest("journalctl --user -b -u mochi-aiboost-watch --no-pager -o cat | tail -6; cat /run/mochi/lowram.state")
    verdict(t, "memory tight" not in said and said.split()[-1] == "off", "AI Boost was switched off by hand, and stays off", said)


def scene(t):
    if os.environ.get("OVERLAY") != "false":
        t.guest("systemctl --user restart mochi-aiboost-watch")          # the new one
    t.new = "max" in t.guest("grep -o swappiness=max /usr/libexec/mochi/mochi-lowram-helper")
    t.guest("rm -f /tmp/gaps.txt")
    subprocess.run(["cp", os.path.join(os.path.dirname(os.path.abspath(__file__)), "hypr_gaps.py"), t.serve], check=True)
    t.guest(f"curl -s -o /tmp/hypr_gaps.py {t.share}/hypr_gaps.py")
    t.guest(f"{SUDO} setsid sh -c 'python3 /tmp/hypr_gaps.py > /tmp/gaps.txt 2>&1' > /dev/null 2>&1 & sleep 3")
    t.prefs(LOOKS)
    seen(t, "memory at the start", memory(t))
    for name, fn in (("AI Boost", squeezed), ("Opened for the first time", opened), ("Left alone", left_alone)):
        part(t, name, fn)
    said = t.guest("cat /tmp/gaps.txt")
    t.check("watching" in said, "and Hyprland was watched all the time", said)
