"""Glass laboratory for Phase 2: measure first, choose afterwards.

Runs on a finished ISO as it is. Every candidate is handed to the running Hyprland only, and
measured in the picture of the virtual screen: the strip at the foot of the bar, the frosting
limits, how strong the blur has to be, the values of the Lens style, and what each one costs."""
import json
import os
import shlex
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, WHITE, new_window, part, pixels, rows, say, seen, share, usage  # noqa: E402

OVERLAY = False
PANELS = "mochi-(menu|quick|notes|calendar|assistant)"
BLURS = ((9, 3), (6, 3), (5, 3), (4, 3), (8, 2), (6, 2), (4, 2), (5, 1), (3, 1))
LENS = 'variant = "acrylic", acrylic = {{ refraction = {0}, bulb = {1}, clarity = {2}, aberration = 0.02 }}'


def lua(t, code):
    said = t.guest("hyprctl eval " + shlex.quote(code)).strip()
    if said != "ok":
        print("  Hyprland says:", said, "to", code, flush=True)


def as_delivered(t):
    """Mochi's own values again, and nothing of the laboratory left."""
    rule(t, "bar", "mochi-bar", xray="false")
    rule(t, "dock", "mochi-dock", xray="false")
    t.guest("python3 -c 'import sys, os; sys.path.insert(0, \"/usr/share/mochi/python\"); import mochi_hypr as H; "
            "H.run_file(os.path.expanduser(\"~/.config/mochi/look.lua\"))'")
    time.sleep(.6)


def rule(t, name, namespace, **effects):
    lua(t, f'hl.layer_rule({{ name = "mochi-{name}", match = {{ namespace = "^({namespace})$" }}, '
        + ", ".join(f"{k} = {v}" for k, v in effects.items()) + " })")


def blur(t, size=None, passes=None, more=""):
    inside = ", ".join(x for x in (f"size = {size}" if size else "", f"passes = {passes}" if passes else "", more) if x)
    lua(t, f"hl.config({{ decoration = {{ blur = {{ {inside} }} }} }})")


def page(t):
    """A white page full of text under everything."""
    t.guest("for i in $(seq 60); do echo \"Line $i of a long text that lies behind the glass, to see how much of it can be read. "
            "Line $i goes on to the right.\"; done > /tmp/long.txt")
    t.guest(f"{WHITE} /tmp/long.txt > /dev/null 2>&1 &")
    w = t.wait_window(set(), 40)
    time.sleep(3)
    return w


# ---------------------------------------------------------------- the strip
def strip(t):
    t.prefs(LOOK)
    t.prefs('glass={"bar": {"opacity": -73}, "dock": {"opacity": -71}}')          # both at 15%
    t.guest(f"{WHITE} > /dev/null 2>&1 &")
    t.wait_window(set(), 40)
    time.sleep(3)
    print("opacity:", {k: v for k, v in t.state()["alpha"].items() if k in ("bar", "dock")}, flush=True)
    x, y, w, h = t.state()["dock_bounds"][0]
    surface = next(s for s in json.loads(t.guest("hyprctl layers -j")).popitem()[1]["levels"]["2"] if s["namespace"] == "mochi-dock")
    top = surface["y"] + y

    def look_at(name):
        time.sleep(1.2)
        p = pixels(t)
        bar = rows(p, 300, 480, 0, 60)
        dock = [round((a + b) / 2, 1) for a, b in zip(rows(p, x + 6, x + 16, top - 6, top + h + 2),
                                                      rows(p, x + w - 16, x + w - 6, top - 6, top + h + 2))]
        t.shot("strip-" + name)
        seen(t, f"strip {name}", f"bar middle {sum(bar[6:24]) / 18:.0f}, last 7 rows {sum(bar[32:39]) / 7:.0f}; "
             f"dock first 8 rows {sum(dock[8:16]) / 8:.0f}, middle {sum(dock[30:54]) / 24:.0f}, last 8 {sum(dock[h - 4:h + 4]) / 8:.0f}")
        print("  bar rows 0-59:", bar, "\n  dock rows from 6 above the glass:", dock, flush=True)

    def candidates():
        look_at("frosted")
        rule(t, "bar", "mochi-bar", xray="true")
        look_at("frosted-xray-bar")
        rule(t, "dock", "mochi-dock", xray="true")
        look_at("frosted-xray-both")
        as_delivered(t)
        for size, passes in BLURS[1:]:
            blur(t, size, passes)
            look_at(f"blur-{size}x{passes}")
        as_delivered(t)
        for name, values in (("delivered", (18, 30, .35)), ("clear-0", (18, 30, 0)), ("no-bend", (0, 30, 0)), ("bend-6", (6, 10, 0))):
            blur(t, more=LENS.format(*values))
            look_at("lens-" + name)
        rule(t, "bar", "mochi-bar", xray="true")
        look_at("lens-xray-bar")
        as_delivered(t)
        look_at("frosted-again")
    t.step("Lab  The strip", "Bar and dock at 15 percent, a white window between them", candidates)
    t.close_all()
    time.sleep(2)
    look_at("frosted-no-window")
    blur(t, more=LENS.format(18, 30, .35))
    look_at("lens-no-window")
    as_delivered(t)
    t.prefs("glass={}")


# ---------------------------------------------------------------- when frosting is left out
def limits(t):
    page(t)
    for name, amount in (("thin", -76), ("normal", 0)):
        t.prefs(f'glass={{"all": {{"opacity": {amount}}}}}')
        time.sleep(2)
        print("opacity:", t.state()["alpha"], flush=True)
        for limit in (.45, .12, .05, 0):
            rule(t, "panels", PANELS, ignore_alpha=limit)

            def opening():
                t.guest("mochi-shell-ctl quick-settings")
                time.sleep(3.4)
                t.shot(f"limit-{name}-{limit}")
                t.key("esc", .3)
                time.sleep(1.2)
            t.step(f"Lab  {name} glass, no frosting below {limit}", "Quick Settings opens over a page of text, slowed down", opening, slow=True)
            as_delivered(t)
    t.close_all()
    for limit in (.45, .05):
        rule(t, "panels", PANELS, ignore_alpha=limit)

        def opening():
            t.guest("mochi-shell-ctl quick-settings")
            time.sleep(3.4)
            t.shot(f"limit-desktop-{limit}")
            t.key("esc", .3)
            time.sleep(1.2)
        t.step(f"Lab  normal glass over the wallpaper, no frosting below {limit}", "Slowed down", opening, slow=True)
        as_delivered(t)
    t.prefs("glass={}")


# ---------------------------------------------------------------- how strong
def strength(t):
    page(t)
    for size, passes in BLURS:
        blur(t, size, passes)
        for what in ("quick-settings", "launcher"):
            t.guest("mochi-shell-ctl " + what)
            time.sleep(2.2)
            t.shot(f"look-{size}x{passes}-{what}")
            t.key("esc", .3)
            time.sleep(1)
    as_delivered(t)
    before = {c["address"] for c in t.clients()}
    t.guest("setsid mochi-settings --page power > /dev/null 2>&1 &")
    t.wait_window(before, 40)
    time.sleep(4)
    for size, passes in BLURS:
        blur(t, size, passes)
        time.sleep(1)
        t.shot(f"look-{size}x{passes}-settings")
    as_delivered(t)
    for clear in (.35, .2, .1, .05, 0):
        blur(t, more=LENS.format(18, 30, clear))
        time.sleep(1)
        t.shot(f"lens-clear-{clear}-settings")
    as_delivered(t)


# ---------------------------------------------------------------- what it costs
def cost(t):
    t.share_port = type(t).share.rsplit(":", 1)[1]
    share(t, "fps_probe.py")

    def launcher():
        for _ in range(3):
            t.guest("mochi-shell-ctl launcher")
            time.sleep(1.1)
            t.guest("mochi-shell-ctl launcher")
            time.sleep(.9)

    def dock():
        spots = {k["key"]: k["at"] for k in t.state()["dock_spots"][0]}
        for _ in range(2):
            t.move(spots["launcher"], 745, .4)
            t.move(spots["trash"], 745, 1.6)
        t.move(640, 300, .4)

    def icons():                    # over the icons of the desktop: with "xray" each change of them blurs the whole screen again
        for _ in range(3):
            t.move(60, 90, .3)
            t.move(60, 420, 1.2)
        t.move(640, 300, .3)

    def measure(name, scenes):
        for scene, fn in scenes:
            a, began = usage(t), time.time()
            t.guest("rm -f /tmp/fps.json; GSK_RENDERER=cairo python3 /tmp/fps_probe.py 6 > /tmp/fps.json 2>/dev/null &")
            time.sleep(.6)
            fn()
            time.sleep(max(0, 7.5 - (time.time() - began)))
            b, took = usage(t), time.time() - began
            f = json.loads(t.guest("cat /tmp/fps.json") or "{}")
            seen(t, f"cost {name}, {scene}", f"Hyprland {(b['Hyprland'][0] - a['Hyprland'][0]) / took:.0f}% of a core, shell "
                 f"{(b['mochi-shell'][0] - a['mochi-shell'][0]) / took:.0f}%, {f.get('fps')} pictures/s, slowest 5% {f.get('p95_ms')} ms, "
                 f"worst {f.get('worst_ms')} ms")
    new_window(t)
    work = (("nothing", lambda: time.sleep(6)), ("launcher", launcher), ("dock", dock))
    for size, passes in BLURS:
        blur(t, size, passes)
        time.sleep(1.5)
        measure(f"{size}x{passes}", work)
    as_delivered(t)
    rule(t, "bar", "mochi-bar", xray="true")
    measure("9x3, bar with xray", work)
    rule(t, "dock", "mochi-dock", xray="true")
    measure("9x3, bar and dock with xray", work)
    as_delivered(t)
    t.close_all()
    measure("9x3, desktop icons", (("icons", icons),))
    rule(t, "bar", "mochi-bar", xray="true")
    measure("9x3, bar with xray", (("desktop icons", icons),))
    as_delivered(t)


# ---------------------------------------------------------------- over the desktop's icons
def icons(t):
    """The Mochi menu over the icons, with the thinnest glass and the look's own, at several strengths of blur."""
    for name, prefs in (("dark", LOOK), ("light", 'mode="light", look_light="pure", wallpaper="first-light"')):
        t.prefs(prefs)
        for thin in (0, -76):
            t.prefs(f'glass={{"all": {{"opacity": {thin}}}}}')
            time.sleep(2.5)
            print("opacity:", t.state()["alpha"], flush=True)
            for size, passes in ((9, 3), (4, 3), (6, 2), (4, 2), (3, 1)):
                blur(t, size, passes)
                rule(t, "panels", PANELS, ignore_alpha=.1)
                t.press("Mochi menu", 1.4)
                t.shot(f"icons-{name}-{'thin' if thin else 'normal'}-{size}x{passes}")
                t.key("esc", .7)
    t.prefs("glass={}")
    as_delivered(t)


def scene(t):
    t.close_all()
    say(t, "blur in use", "for o in size passes variant new_optimizations xray vibrancy contrast noise; do echo \"$o: $(hyprctl getoption decoration:blur:$o | tr '\\n' ' ')\"; done; "
        "cat ~/.config/mochi/look.lua | head -20")
    want = os.environ.get("LAB", "icons cost").split()
    for name, fn in (("strip", strip), ("limits", limits), ("strength", strength), ("icons", icons), ("cost", cost)):
        if name not in want:
            continue
        part(t, name, fn)
    say(t, "complaints", "hyprctl configerrors; journalctl --user -b --no-pager -u mochi-shell | tail -20")
