"""Phase 5: AI Boost and the desktop (B57, B58). It makes room for a big app and squeezes everybody else's memory. Afterwards the desktop
must go on as if nothing had been, also when something new is opened. In 0.5-test4 it stood still for 10 to 25 seconds then: the
programs' own files had been thrown out of the memory, and were read from the ISO and unpacked again. And that looked like a shortage
of memory, so AI Boost switched itself on again, after somebody had switched it off.

The start matters: Mochi Settings and Quick Settings are opened for the first time after AI Boost. So the last version needs a run of its own."""
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import part, seen, usage  # noqa: E402
from phase5_icons import LOOKS, settings  # noqa: E402
from phase5_truth import quick  # noqa: E402

SUDO = "printf '\\n' | sudo -S -p ''"


def silences(t):
    return [float(s) for s in re.findall(r"SILENT for ([\d.]+) s", t.guest("cat /tmp/gaps.txt"))]


def memory(t):
    total, free = (int(n) for n in t.guest("free -m | awk 'NR == 2 {print $2, $7}'").split())
    return f"{total - free} of {total} MiB in use"


def squeezed(t):
    """On and off, four times, like somebody who tries a few models."""
    freed = []
    for _ in range(4):
        said = t.guest("mochi-lowram on 2>/dev/null; sleep 4; mochi-lowram off 2>/dev/null; sleep 6", timeout=85)
        freed.append(float((re.findall(r"Freed ([\d.]+) MiB", said) or [0])[0]))
    seen(t, "AI Boost, four times on and off: MiB that it says it freed", freed)
    seen(t, "memory now", memory(t))
    t.check(sum(freed) > 100, "AI Boost makes room", freed)


def opened(t):
    """What nobody has opened yet: Mochi Settings, then Quick Settings over it, and two clicks."""
    before, work = len(silences(t)), usage(t)["Hyprland"][0]
    began = time.time()
    t.guest("(MOCHI_DRIVE=1 setsid python3 /tmp/drive_settings.py /tmp/settings-answer.json motion > /tmp/drive.txt 2>&1 &)")
    settings(t)
    seen(t, "Mochi Settings were there after, s", round(time.time() - began, 1))
    time.sleep(6)
    quick(t)
    x, y = t.where("Do Not Disturb is")
    t.click(x + 30, y + 14, 1.6)
    t.click(x + 30, y + 14, 1.6)
    time.sleep(3)
    t.shot("after-ai-boost")
    found = silences(t)[before:]
    seen(t, "Hyprland's work for all of it, s", (usage(t)["Hyprland"][0] - work) / 100)
    t.check(max(found, default=0) < 1.5, "after AI Boost, something is opened for the first time: the desktop never stands still", found or "no silence of more than 0.3 s")
    quick(t, False)
    t.close_all()


def left_alone(t):
    """It was switched off by hand. For the next four minutes it stays off, whatever the memory looks like."""
    for _ in range(4):
        time.sleep(60)
    said = t.guest("journalctl --user -b -u mochi-aiboost-watch --no-pager -o cat | tail -6; cat /run/mochi/lowram.state")
    t.check("memory tight" not in said and said.split()[-1] == "off", "AI Boost was switched off by hand, and stays off", said)


def scene(t):
    if os.environ.get("OVERLAY") != "false":
        t.guest("systemctl --user restart mochi-aiboost-watch")          # the new one
    t.guest("rm -f /tmp/gaps.txt")
    here = os.path.dirname(os.path.abspath(__file__))
    for path in (os.path.join(here, "hypr_gaps.py"), os.path.join(here, "../../drive_settings.py")):
        subprocess.run(["cp", path, t.serve], check=True)
        t.guest(f"curl -s -o /tmp/{os.path.basename(path)} {t.share}/{os.path.basename(path)}")
    t.guest(f"{SUDO} setsid sh -c 'python3 /tmp/hypr_gaps.py > /tmp/gaps.txt 2>&1' > /dev/null 2>&1 & sleep 3")
    t.prefs(LOOKS)
    seen(t, "memory at the start", memory(t))
    for name, fn in (("AI Boost", squeezed), ("Opened for the first time", opened), ("Left alone", left_alone)):
        part(t, name, fn)
    said = t.guest("cat /tmp/gaps.txt")
    t.check("watching" in said, "and Hyprland was watched all the time", said)
