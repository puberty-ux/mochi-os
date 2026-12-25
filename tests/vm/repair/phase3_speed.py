"""Phase 3: how much work the desktop makes, how smooth it is, and how its memory grows.

With "overlay" in run.json the first half runs on the ISO as it is, the second with this
checkout's files, in the same virtual PC. Without it (a finished ISO) only one half runs; an ISO
from before the four modes is measured with the switches it had.

The processor plays the graphics card here, so Hyprland's share of the processor stands for the
work a real card would have. Only comparisons count. "SEEN" lines are measurements."""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, new_window, part, say, seen, share, usage  # noqa: E402

M = {"old": {}, "new": {}}
PLAIN = 'glass={}, blur=None, glass_style="frosted", reduce_transparency=False, blur_off=False'
PLAIN = {"old": PLAIN + ", low_resource=False", "new": PLAIN + ', performance="auto"'}
# name -> settings. The Lens style with light glass is what the owner's PC shows: there, Balanced softens with 8 px.
OLD = (("as delivered", ""), ("Lens", 'glass_style="lens"'), ("Lens, light", 'glass_style="lens", blur=8'),
       ("low resource", "low_resource=True"), ("solid", "reduce_transparency=True, blur_off=True"))
NEW = (("Premium", 'performance="premium"'), ("Premium, Lens", 'performance="premium", glass_style="lens"'),
       ("Balanced", 'performance="balanced"'), ("Balanced, Lens", 'performance="balanced", glass_style="lens"'),
       ("Balanced, Lens, 8 px", 'performance="balanced", glass_style="lens", blur=8'),
       ("Low resource", 'performance="low"'), ("Solid", 'performance="solid"'),
       # What the softening alone costs: the same as Premium, without it.
       ("Premium, no blur", 'performance="premium", blur_off=True'))
FEW = "Premium", "Balanced, Lens, 8 px", "Solid"            # with "parts": "compare" in run.json: enough to compare two versions
KNOWS = {"old": False, "new": True}                         # does this version have the four modes?
# (Hyprland's other way to time its pictures, render:new_render_scheduling, made no difference here: run 51560296728.)


# ---------------------------------------------------------------- pictures per second, and who works for them
def nothing(_t):
    time.sleep(6)


def launcher(t):
    for _ in range(3):
        t.guest("mochi-shell-ctl launcher")
        time.sleep(1.1)
        t.guest("mochi-shell-ctl launcher")
        time.sleep(.9)


def dock(t):
    spots = {k["key"]: k["at"] for k in t.state()["dock_spots"][0]}
    for _ in range(2):
        t.move(spots["launcher"], 745, .4)
        t.move(spots["trash"], 745, 1.6)
    t.move(640, 300, .4)


def spaces(t):
    for key in ("2", "1", "2", "1"):
        t.key("meta_l-" + key, 1.2)


def overview(t):
    for _ in range(2):
        t.guest("mochi-shell-ctl overview")
        time.sleep(1.6)
        t.guest("mochi-shell-ctl overview")
        time.sleep(.9)


def pages(t):
    """Quick Settings: into a page and back."""
    t.guest("mochi-shell-ctl quick-settings")
    time.sleep(1)
    for _ in range(3):
        t.hook("page:sound-out")
        time.sleep(.7)
        t.key("esc", .7)
    t.key("esc", .3)


WORK = (("nothing", nothing), ("launcher", launcher), ("dock", dock), ("workspaces", spaces), ("overview", overview), ("pages", pages))


def speed(t, v):
    share(t, "fps_probe.py")
    out = M[v].setdefault("speed", {})
    plain = PLAIN["new" if KNOWS[v] else "old"]
    for name, prefs in [(n, p) for n, p in NEW if "compare" not in wanted() or n in FEW] if KNOWS[v] else OLD:
        t.prefs(f"{LOOK}, {plain}")
        if prefs:
            t.prefs(prefs)
        time.sleep(3)
        if not t.clients():
            new_window(t)
        for what, fn in WORK:
            got = []
            for _ in range(2):
                a, began = usage(t), time.time()
                t.guest("rm -f /tmp/fps.json; GSK_RENDERER=cairo python3 /tmp/fps_probe.py 6 > /tmp/fps.json 2>/dev/null &")
                time.sleep(.6)
                fn(t)
                time.sleep(max(0, 7.5 - (time.time() - began)))
                b, took = usage(t), time.time() - began
                f = json.loads(t.guest("cat /tmp/fps.json") or "{}")
                got.append(((b["Hyprland"][0] - a["Hyprland"][0]) / took, (b["mochi-shell"][0] - a["mochi-shell"][0]) / took,
                            f.get("fps") or 0, f.get("p95_ms") or 0, f.get("worst_ms") or 0))
            hypr, shell, fps, slow, worst = (round(sum(g[i] for g in got) / len(got), 1) for i in range(5))
            out.setdefault(name, {})[what] = {"fps": fps, "slowest_5_percent_ms": slow, "worst_ms": worst, "hyprland": hypr, "shell": shell}
            seen(t, f"{v}, {name}, {what}", f"{fps:.1f} pictures/s, slowest 5% {slow:.0f} ms, worst {worst:.0f} ms, Hyprland {hypr:.0f}% of a core, shell {shell:.0f}%")
    t.prefs(f"{LOOK}, {plain}")
    t.close_all()


# ---------------------------------------------------------------- at rest
def rest(t, v):
    t.close_all()
    t.move(640, 400, .3)
    time.sleep(12)
    a, began = usage(t), time.time()
    time.sleep(30)
    b, took = usage(t), time.time() - began
    out = {n: {"percent": round((b[n][0] - a[n][0]) / took, 2), "mib": round(b[n][1] / 1024)} for n in b}
    M[v].setdefault("rest", []).append(out)
    seen(t, f"{v}: at rest for 30 s", {n: f"{o['percent']}% of a core, {o['mib']} MiB" for n, o in out.items()})


# ---------------------------------------------------------------- memory
HOOK = ("h() { gdbus call --session --dest org.mochi.Shell --object-path /org/mochi/Shell --method org.gtk.Actions.Activate test "
        "\"[<'$1'>]\" '{}' > /dev/null; }; ")
SAVE = ("python3 -c 'import sys, time; sys.path.insert(0, \"/usr/share/mochi/python\"); import mochi_prefs as P\n"
        "for i in range(%d):\n    P.update(%s); time.sleep(%s)'")
GROW = (("the launcher opened 40 times", "for i in $(seq 40); do mochi-shell-ctl launcher; sleep .3; mochi-shell-ctl launcher; sleep .25; done"),
        ("60 letters typed into it", HOOK + "mochi-shell-ctl launcher; sleep .5; for i in $(seq 20); do h search:s; sleep .1; h search:se; sleep .1; h search:set; sleep .1; done; mochi-shell-ctl launcher"),
        ("40 menus of the bar", HOOK + "for i in $(seq 20); do h menu:mochi; sleep .25; h menu:go; sleep .25; done; h menu:go"),
        ("40 settings steps", SAVE % (40, "glass={\"all\": {\"opacity\": -(i % 20)}}", ".2")),
        ("30 changes of the look", SAVE % (30, "look_dark=(\"graphite\", \"custom\")[i % 2]", ".4")),
        ("16 wallpapers", SAVE % (16, "wallpaper=(\"first-light\", \"eclipse\", \"silver-forms\", \"drift-mono\")[i % 4]", "1.2")),
        ("20 notifications", "for i in $(seq 20); do notify-send -t 500 -a Test \"Note $i\" \"Some words\"; sleep .5; done; sleep 2; makoctl dismiss -a"),
        ("the overview 12 times", "for i in $(seq 12); do mochi-shell-ctl overview; sleep .8; mochi-shell-ctl overview; sleep .4; done"),
        ("a second screen, 5 times", "for i in $(seq 5); do hyprctl output create headless SECOND; sleep 1.6; hyprctl output remove SECOND; sleep 1.6; done"))


def growth(t, v):
    t.prefs(f"{LOOK}, {PLAIN['new' if KNOWS[v] else 'old']}")
    t.guest("systemctl --user restart mochi-shell")
    time.sleep(15)
    last = usage(t)["mochi-shell"][1] / 1024
    out = {"at the start": round(last)}
    for what, command in GROW:
        t.guest(command, 100)
        time.sleep(4)
        now = usage(t)["mochi-shell"][1] / 1024
        out[what] = round(now - last, 1)
        last = now
    out["at the end"] = round(last)
    if v == "new":                       # what is kept for the next time comes once, what is forgotten comes again
        for _what, command in GROW:
            t.guest(command, 100)
            time.sleep(2)
        time.sleep(4)
        out["after all of it again"] = round(usage(t)["mochi-shell"][1] / 1024)
    t.guest("makoctl dismiss -a")
    M[v]["memory"] = out
    seen(t, f"{v}: memory of the desktop's program, MiB", out)


def wanted():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "run.json"), encoding="utf-8") as fh:
        return (os.environ.get("PARTS") or json.load(fh).get("parts", "")).split()


def round_of(t, v):
    KNOWS[v] = "performance" in t.guest("grep -o '\"performance\"' /usr/share/mochi/python/mochi_prefs.py")
    t.share_port = type(t).share.rsplit(":", 1)[1]
    t.close_all()
    only = [w.replace("compare", "speed") for w in wanted()]
    for name, fn in (("rest", rest), ("growth", growth), ("speed", speed)):
        if not only or name in only:
            part(t, f"{v}: {name}", lambda t_, fn=fn: fn(t_, v))


def BEFORE(t):
    if os.environ.get("OVERLAY") != "false":
        round_of(t, "old")


def scene(t):
    modes = "performance" in t.guest("grep -o '\"performance\"' /usr/share/mochi/python/mochi_prefs.py")
    round_of(t, "new" if modes else "old")
    print("RESULT " + json.dumps(M), flush=True)
    if modes and "compare" not in wanted():
        part(t, "verdict", verdict)
    say(t, "complaints", "hyprctl configerrors; journalctl --user -b --no-pager -u mochi-shell | grep -v 'Started\\|Stopp' | tail -20")


def verdict(t):
    got = M["new"]
    grown = got["memory"]
    t.check(grown["at the end"] - grown["at the start"] < 60, "a long day at the desktop makes it a little bigger, not four times", grown)
    t.check(grown["after all of it again"] - grown["at the end"] < 25, "and the next day hardly any more",
            (grown["at the end"], grown["after all of it again"]))
    s, before = got["speed"], M["old"].get("speed", {}).get("low resource")
    moving = ("launcher", "workspaces", "overview", "pages")          # where glass has something to do
    work = {n: round(sum(w[what]["hyprland"] for what in moving)) for n, w in s.items()}
    slow = {n: round(sum(w[what]["slowest_5_percent_ms"] for what in moving) / len(moving)) for n, w in s.items()}
    t.check(work["Low resource"] < work["Balanced"] < work["Premium"] and work["Solid"] < work["Balanced"],
            "each mode asks for less work than the one above it", work)
    t.check(slow["Low resource"] < slow["Premium"] and slow["Balanced"] < slow["Premium"] and slow["Solid"] < slow["Premium"],
            "and moves more smoothly", slow)
    if before:
        t.check(slow["Low resource"] <= sum(before[what]["slowest_5_percent_ms"] for what in moving) / len(moving) + 5,
                "Low resource with its glass is as smooth as it was without", (slow["Low resource"], before))
