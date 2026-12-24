"""Phase 4, laboratory: questions to the real Hyprland before anything is built on the answers.

Does windows.lua put real windows back into real tiles? Can nobody see a window that is on its way? What does an app
notice of being minimised? What do Alt + Tab, the launcher and apps themselves do with a minimised window today?
How long does everything take?"""
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, new_window, part, say, seen, share, window  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
LUA = os.path.join(HERE, "../../../rootfs/usr/share/mochi/hypr/windows.lua")


def lua(t, code):
    return t.guest("python3 - <<'PY'\nimport sys, time\nsys.path.insert(0, '/usr/share/mochi/python')\nimport mochi_hypr\n"
                   f"a = time.perf_counter()\nr = mochi_hypr.request({('repl ' + code)!r})\nprint(r, '|', round((time.perf_counter() - a) * 1000, 1), 'ms')\nPY").strip()


def boxes(t):
    return {c["address"]: (c["workspace"]["name"], *c["at"], *c["size"], c["floating"], c["fullscreen"]) for c in t.clients()}


def off(a, b):
    if set(a) != set(b) or any(a[k][0] != b[k][0] or a[k][5:] != b[k][5:] for k in a):
        return "another workspace or state"
    return max(abs(x - y) for k in a for x, y in zip(a[k][1:5], b[k][1:5])) if a else 0


def basics(t):
    shutil.copy(LUA, t.serve)
    t.guest(f"curl -s -o /tmp/windows.lua http://10.0.2.2:{t.share_port}/windows.lua")
    say(t, "an answer from Lua", "hyprctl repl 'return 1 + 1, \"two\"'; hyprctl eval 'return 1 + 1'; hyprctl repl 'mochi.away(\"0x1\")'; echo; "
        "hyprctl eval 'dofile(\"/tmp/windows.lua\")'; hyprctl repl 'mochi.away(\"0x1\")'; hyprctl repl 'return hl.get_active_workspace().addressable_name'; "
        "hyprctl repl 'return hl.get_active_monitor().reserved.top, hl.get_active_monitor().width, hl.get_active_monitor().scale, hl.get_active_monitor().transform'")


def tiles(t):
    """Real tiles, every window once, the pointer somewhere else each time."""
    for n in (1, 2, 3, 4):
        while len(t.clients()) < n:
            new_window(t, "ptyxis --new-window")
            time.sleep(.8)
        before = boxes(t)
        print("  boxes", before)
        for k, a in enumerate(list(before)):
            for flying in ("false", "true"):
                t.move((200, 1100, 640, 300)[k % 4], (200, 200, 600, 500)[k % 4], .3)
                one = lua(t, f"mochi.away('{a}', {flying})")
                time.sleep(.7)
                gone = boxes(t)[a]
                t.move((1100, 200, 300, 640)[k % 4], (600, 600, 200, 300)[k % 4], .3)
                two = lua(t, f"mochi.back('{a}', {flying})")
                time.sleep(.2)
                if flying == "true":
                    lua(t, f"mochi.landed('{a}')")
                time.sleep(.8)
                after = boxes(t)
                t.check(off(before, after) == 0, f"{n} tiled, number {k + 1} goes and comes back (flying: {flying})",
                        f"off by {off(before, after)}; away as {gone}; said {one} / {two}" + ("" if off(before, after) == 0 else f"; {before} -> {after}"))
    trio = list(boxes(t))
    before = boxes(t)
    for a in trio:
        lua(t, f"mochi.away('{a}', false)")
        time.sleep(.4)
    for a in (trio[2], trio[0], trio[3], trio[1]):
        lua(t, f"mochi.back('{a}', false)")
        time.sleep(.6)
    t.check(off(before, boxes(t)) == 0, "all four minimised, back in another order", f"{before} -> {boxes(t)}")
    say(t, "tags", "hyprctl clients -j | grep -A3 '\"tags\"'; hyprctl configerrors")


def kinds(t):
    a = new_window(t)
    b = new_window(t)
    t.guest(f"hyprctl dispatch 'hl.dsp.window.float({{ window = \"address:{b}\", action = \"enable\" }})'; "
            f"hyprctl dispatch 'hl.dsp.window.resize({{ window = \"address:{b}\", x = 620, y = 380 }})'; hyprctl dispatch 'hl.dsp.window.move({{ window = \"address:{b}\", x = 90, y = 120 }})'")
    time.sleep(1)
    for what, before_it in (("floating", None), ("floating and maximised", "maximized"), ("floating and full screen", "fullscreen")):
        if before_it:
            t.guest(f"hyprctl dispatch 'hl.dsp.window.fullscreen({{ window = \"address:{b}\", mode = \"{before_it}\", action = \"set\" }})'")
            time.sleep(1)
        before = boxes(t)
        lua(t, f"mochi.away('{b}', true)")
        time.sleep(.8)
        gone = boxes(t)[b]
        t.key("meta_l-2", 1)
        said = lua(t, f"mochi.back('{b}', true)")
        lua(t, f"mochi.landed('{b}')")
        time.sleep(1)
        t.check(off(before, boxes(t)) == 0, f"{what}: goes, and comes back from workspace 2", f"{before[b]}, away {gone}, back {boxes(t)[b]}, said {said}")
        if before_it:
            t.guest(f"hyprctl dispatch 'hl.dsp.window.fullscreen({{ window = \"address:{b}\", mode = \"{before_it}\", action = \"unset\" }})'")
            time.sleep(1)
    t.guest(f"hyprctl dispatch 'hl.dsp.window.fullscreen({{ window = \"address:{a}\", mode = \"maximized\", action = \"set\" }})'")
    time.sleep(1)
    before = boxes(t)
    lua(t, f"mochi.away('{a}', true)")
    time.sleep(.8)
    lua(t, f"mochi.back('{a}', true)")
    lua(t, f"mochi.landed('{a}')")
    time.sleep(1)
    t.check(off(before, boxes(t)) == 0, "tiled and maximised: goes and comes back", f"{before[a]} -> {boxes(t)[a]}")


def unseen(t):
    """Is a window really invisible until its picture has landed? And does it vanish at once?"""
    t.prefs(LOOK)
    a = new_window(t, "env ADW_DEBUG_COLOR_SCHEME=prefer-light gnome-text-editor --new-window")
    time.sleep(2)
    x, y, w, h = boxes(t)[a][1:5]

    def light(name):
        path = os.path.join(t.vm.dir, name + ".ppm")
        t.vm.q.shot(path, fmt="ppm")
        wide, _high, px = t.vm.stats.__func__.__globals__["read_ppm"](path)
        at = ((y + h // 2) * wide + x + w // 2) * 3
        return round(sum(px[at:at + 3]) / 3)
    values = [("there", light("a0"))]
    t.guest(f"(hyprctl eval \"mochi.away('{a}', true)\"; sleep .8) > /dev/null 2>&1")
    values.append(("away", light("a1")))
    t.guest(f"hyprctl eval \"mochi.back('{a}', true)\" > /dev/null")
    for n in range(4):
        values.append((f"on its way {n}", light(f"b{n}")))
        time.sleep(.2)
    t.shot("lab-invisible")
    t.guest(f"hyprctl eval \"mochi.landed('{a}')\" > /dev/null")
    for n in range(3):
        values.append((f"landed {n}", light(f"c{n}")))
    t.check(values[0][1] > 200 and all(v < 150 for k, v in values if "way" in k or k == "away") and values[-1][1] > 200,
            "a window can't be seen until its picture has landed", values)
    t.guest(f"hyprctl eval \"mochi.away('{a}', true)\" > /dev/null; sleep .5; hyprctl eval \"mochi.back('{a}', true)\" > /dev/null; sleep 2")
    t.check(light("d") > 200, "nobody says that it has landed: it is shown all the same")


def notices(t):
    """What an app notices of being minimised: every change of its size makes a terminal wrap its text anew."""
    with open(os.path.join(t.serve, "winch.sh"), "w") as fh:
        fh.write("trap 'echo \"$1 $(stty size)\" >> /tmp/winch' WINCH\necho \"$1 $(stty size)\" >> /tmp/winch\nwhile :; do sleep .1; done\n")
    t.guest(f"curl -s -o /tmp/winch.sh http://10.0.2.2:{t.share_port}/winch.sh; rm -f /tmp/winch")
    one = new_window(t, "ptyxis --standalone -- bash /tmp/winch.sh one")
    two = new_window(t, "ptyxis --standalone -- bash /tmp/winch.sh two")
    time.sleep(1)
    t.guest("echo -- old >> /tmp/winch")
    for a in (one, two):
        t.guest(f"hyprctl dispatch 'hl.dsp.window.move({{ window = \"address:{a}\", workspace = \"special:mochi-minimised\", follow = false }})'")
        time.sleep(1)
    for a in (two, one):
        t.guest(f"hyprctl dispatch 'hl.dsp.window.move({{ window = \"address:{a}\", workspace = 1, follow = false }})'; hyprctl dispatch 'hl.dsp.focus({{ window = \"address:{a}\" }})'")
        time.sleep(1)
    t.guest("echo -- new >> /tmp/winch")
    for a in (one, two):
        lua(t, f"mochi.away('{a}', false)")
        time.sleep(1)
    for a in (two, one):
        lua(t, f"mochi.back('{a}', false)")
        time.sleep(1)
    said = t.guest("cat /tmp/winch")
    old, new = said.split("-- new")[0].split("-- old")[1], said.split("-- new")[1]
    seen(t, "changes of size that two minimised terminals notice", f"today {len(old.split(chr(10))) - 2}, with windows.lua {len(new.split(chr(10))) - 2}")
    print(said)


def today(t):
    """What Mochi 0.5-test3 does with a minimised window, apart from the dock."""
    a = new_window(t)
    b = new_window(t, "gnome-calculator")
    t.guest(f"mochi-shell-ctl minimise {b}")
    time.sleep(1.5)
    t.guest("hyprctl dispatch 'hl.dsp.focus({ last = true })'")
    time.sleep(1.2)
    seen(t, "today: Alt + Tab after minimising the Calculator opens the hidden workspace", t.guest("hyprctl monitors -j | grep -A4 specialWorkspace; hyprctl activewindow | head -8"))
    t.shot("lab-alt-tab-today")
    t.guest("hyprctl dispatch 'hl.dsp.workspace.toggle_special(\"mochi-minimised\")'")
    time.sleep(1)
    seen(t, "it is still minimised", window(t, b))
    t.hook("launch:org.gnome.Calculator")
    time.sleep(3)
    seen(t, "today: the Calculator is minimised and opened again from the launcher", f"{window(t, b)}, {len(t.clients())} windows, in front: "
         + t.guest("hyprctl activewindow -j | grep '\"class\"'"))
    t.shot("lab-opened-again-today")
    t.key("meta_l-2", 1)
    t.guest(f"hyprctl eval \"mochi.back('{b}', false)\"")
    time.sleep(1)
    t.key("meta_l-3", 1)
    t.hook("launch:org.gnome.Calculator")
    time.sleep(3)
    seen(t, "today: the Calculator is open on another workspace and opened again from the launcher", f"{window(t, b)}, here: " + t.guest("hyprctl activeworkspace | head -1"))
    say(t, "events", "true")
    del a


def guard(t):
    a = new_window(t)
    b = new_window(t, "gnome-calculator")
    lua(t, f"mochi.away('{b}', false)")
    time.sleep(1)
    t.guest(f"hyprctl dispatch 'hl.dsp.focus({{ window = \"address:{b}\" }})'")
    time.sleep(2.5)
    t.check((window(t, b) or {}).get("space") == 1 and "mochi-minimised" not in t.guest("hyprctl monitors -j | grep -A4 specialWorkspace"),
            "something goes to a minimised window: it comes back, the hidden workspace stays closed", window(t, b))
    lua(t, "mochi.last()")
    time.sleep(.6)
    t.check(a in t.guest("hyprctl activewindow -j | grep address"), "Alt + Tab goes to the window before", t.guest("hyprctl activewindow -j | grep address"))


STILL = r'''
import subprocess, sys, time
sys.path.insert(0, "/usr/share/mochi/python")
import mochi_hypr, gi
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib
c = max(mochi_hypr.clients(), key=lambda c: c["rect"][2])
for scale in ("1.000", "0.700"):
    took, read, size = [], [], 0
    for _ in range(12):
        a = time.perf_counter()
        data = subprocess.run(["grim", "-T", c["id"], "-s", scale, "-l", "0", "-"], capture_output=True).stdout
        b = time.perf_counter()
        Gdk.Texture.new_from_bytes(GLib.Bytes.new(data))
        took.append((b - a) * 1000); read.append((time.perf_counter() - b) * 1000); size = len(data)
    took.sort(); read.sort()
    print(c["rect"], "scale", scale, "grim", round(took[6]), "ms, unpack", round(read[6], 1), "ms,", size // 1024, "KiB")
'''


def stills(t):
    new_window(t)
    with open(os.path.join(t.serve, "still.py"), "w") as fh:
        fh.write(STILL)
    t.guest(f"curl -s -o /tmp/still.py http://10.0.2.2:{t.share_port}/still.py")
    seen(t, "how long a picture of a window takes", t.guest("python3 /tmp/still.py", 90))
    say(t, "what can take pictures", "WAYLAND_DEBUG=1 timeout 2 grim -T 1 /dev/null 2>&1 | grep -o 'global([^)]*)' | grep -iE 'capture|toplevel|screencopy|export|viewport|alpha' ; "
        "python3 -c 'import pywayland.protocol as p, os; print(sorted(os.listdir(os.path.dirname(p.__file__))))' | tr ',' '\\n' | grep -iE 'capture|toplevel|export|dmabuf'")


def corners(t):
    """B29: an app told by Mochi's own stylesheet to have round corners, even where Hyprland cuts them."""
    a = new_window(t)
    for name, css in (("today", None), ("only when it floats", "s/:root {/window.csd:not(.maximized):not(.fullscreen):not(.tiled):not(.tiled-top) {/")):
        if css:
            say(t, "gtk.css", f"sed -i 's/--window-radius: 18px;//' ~/.config/gtk-4.0/mochi.css; cat ~/.config/gtk-4.0/mochi.css; pkill ptyxis; sleep 1")
            a = new_window(t)

        def go():
            for _ in range(2):
                t.key("meta_l-f", .9)
                t.key("meta_l-f", 1.2)
        t.step(f"Corners, {name}", "Full screen and back, slowed down", go, slow=True)
        path = os.path.join(t.vm.dir, "corner.ppm")
        t.vm.q.shot(path, fmt="ppm")
        t.shot("lab-corner-" + ("today" if not css else "new"))
    del a


def scene(t):
    t.share_port = type(t).share.rsplit(":", 1)[1]
    t.close_all()
    only = os.environ.get("PARTS", "").split()
    for name, fn in (("basics", basics), ("tiles", tiles), ("kinds", kinds), ("unseen", unseen), ("notices", notices), ("guard", guard), ("stills", stills), ("today", today),
                     ("corners", corners)):
        if not only or name in only:
            part(t, name, fn)
    say(t, "complaints", "hyprctl configerrors; journalctl --user -b --no-pager -u mochi-shell | tail -20; "
        "grep -aiE 'lua|error' /run/user/$(id -u)/hypr/*/hyprland.log | grep -v 'DEBUG' | tail -30")
    share(t, "phase4_lab.py")
    print("RESULT " + json.dumps(boxes(t)), flush=True)
