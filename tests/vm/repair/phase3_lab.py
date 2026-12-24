"""Phase 3, laboratory: which kind of memory stays when a second screen goes away, on real Hyprland?

Hyprland doesn't run on the test bench, and there a screen that comes and goes leaves nothing behind."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, part, say, seen  # noqa: E402

KINDS = """python3 - <<'PY'
import json, subprocess
pid = subprocess.run(["systemctl", "--user", "show", "-p", "MainPID", "--value", "mochi-shell"], capture_output=True, text=True).stdout.strip()
kinds, name, pictures = {}, "", []
for line in open(f"/proc/{pid}/smaps"):
    f = line.split()
    if "-" in f[0] and ":" not in f[0]:
        what = " ".join(f[5:])
        name = "pictures (memfd)" if "memfd" in what else "heap" if what == "[heap]" else "other memory of its own" if not what else "files"
        if "memfd" in what:
            a, b = (int(x, 16) for x in f[0].split("-"))
            pictures.append((b - a) // 1024)
    elif f[0] == "Pss:":
        kinds[name] = kinds.get(name, 0) + int(f[1])
big = sorted((p for p in pictures if p > 3000), reverse=True)
print(json.dumps({"MiB": {k: round(v / 1024, 1) for k, v in kinds.items()}, "pictures": len(pictures), "bigger than 3 MB, in KB": big}))
PY"""


def kinds(t, when):
    got = json.loads(t.guest(KINDS))
    seen(t, when, got)
    return got


def plug(t, name="SECOND", wait=1.6):
    t.guest(f"hyprctl output create headless {name}; sleep {wait}; hyprctl output remove {name}; sleep {wait}")


def screens(t):
    t.prefs(LOOK)
    t.guest("systemctl --user restart mochi-shell; sleep 12")
    kinds(t, "at the start")
    for n in range(1, 6):
        plug(t)
        kinds(t, f"a second screen came and went {n} times")
    time.sleep(20)
    kinds(t, "20 seconds later")
    say(t, "surfaces", "hyprctl layers -j | python3 -c 'import json,sys; [print(m, l, [s[\"namespace\"] for s in ss]) for m, d in json.load(sys.stdin).items() for l, ss in d[\"levels\"].items() if ss]'")
    say(t, "Hyprland about it", "grep -a 'invalid monitor\\|removed?' $XDG_RUNTIME_DIR/hypr/*/hyprland.log | sort | uniq -c | head")
    # The same with GTK drawing through OpenGL, as on a PC with a graphics card.
    t.guest("mkdir -p ~/.config/systemd/user/mochi-shell.service.d; printf '[Service]\\nEnvironment=GSK_RENDERER=gl\\n' > ~/.config/systemd/user/mochi-shell.service.d/lab.conf; "
            "systemctl --user daemon-reload; systemctl --user restart mochi-shell; sleep 14")
    kinds(t, "drawn with OpenGL, at the start")
    for n in (3, 6):
        for _ in range(3):
            plug(t)
        kinds(t, f"drawn with OpenGL, a second screen came and went {n} times")
    t.guest("rm -r ~/.config/systemd/user/mochi-shell.service.d; systemctl --user daemon-reload; systemctl --user restart mochi-shell; sleep 6")


def scene(t):
    part(t, "a second screen comes and goes", screens)
