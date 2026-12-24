"""Phase 3: what happens to the desktop's surfaces while something moves, before and after.

Hyprland stretches the old picture of a surface that changes its size while it is shown: letters are
squashed for a moment. And a screen whose wallpaper, bar and dock are taken away is black. Both are
read from Hyprland itself (layer_watch.py) and filmed.

With "overlay" in run.json the first half runs on the ISO as it is, the second with this checkout's
files. "SEEN" lines are measurements, "PASS" lines what has to be true of the new desktop."""
import json
import os
import shlex
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, new_window, part, say, seen, share, usage  # noqa: E402

M = {"old": {}, "new": {}}
TITLE = {"old": "Before", "new": "After"}
HOOK = ("h() { gdbus call --session --dest org.mochi.Shell --object-path /org/mochi/Shell --method org.gtk.Actions.Activate test "
        "\"[<'$1'>]\" '{}' > /dev/null; }; ")
MAIN = ("mochi-desktop", "mochi-bar", "mochi-dock")


def watch(t, seconds, action):
    """What layer_watch.py says about the surfaces while `action` runs: a command in the virtual PC, or something the
    test does with its mouse and keyboard."""
    if callable(action):
        t.guest(f"rm -f /tmp/watch.json; python3 /tmp/layer_watch.py {seconds} > /tmp/watch.tmp 2>&1 && mv /tmp/watch.tmp /tmp/watch.json &")
        time.sleep(.5)
        action()
        said = json.loads(t.guest("for i in $(seq 300); do [ -s /tmp/watch.json ] && break; sleep .1; done; cat /tmp/watch.json"))
    else:
        with open(os.path.join(t.serve, "do.sh"), "w") as fh:
            fh.write(HOOK + action + "\n")
        t.guest(f"curl -s -o /tmp/do.sh http://10.0.2.2:{t.share_port}/do.sh")
        said = json.loads(t.guest(f"python3 /tmp/layer_watch.py {seconds} 'sh /tmp/do.sh'", seconds + 60))
    return said["seen"], said["samples"]


def sizes(stories, name):
    """How often a surface changed its size while it was shown, and the sizes."""
    changes, last, found = 0, None, []
    for entry in stories.get(name, []):
        size = tuple(entry[4:6]) if len(entry) > 2 else None
        if size and last and size != last:
            changes += 1
        if size and size not in found:
            found.append(size)
        last = size
    return changes, found


# ---------------------------------------------------------------- panels that change while they are open
ACTS = (("Quick Settings, into two pages and back", "mochi-quick", 6.5,
         "mochi-shell-ctl quick-settings; sleep 1; h page:sound-out; sleep 1; h press:Back; sleep 1; h page:power; sleep 1; h press:Back; sleep 1; mochi-shell-ctl quick-settings"),
        ("three notifications", "mochi-toasts", 6, "for i in 1 2 3; do notify-send -t 2500 -a Test \"Note $i\" \"Some words about it\"; sleep .7; done"),
        ("a menu and its submenu", "mochi-menu", 5, "h menu:window; sleep 1; h press:'Move to workspace'; sleep 1; h press:'Move to workspace'; sleep 1; h menu:window"),
        ("log out, asked and cancelled", "mochi-session", 5, "mochi-shell-ctl session; sleep 1; h press:Restart; sleep 1; h press:Cancel; sleep 1; mochi-shell-ctl session"),
        ("the calendar, other months", "mochi-calendar", 5, "mochi-shell-ctl calendar; sleep 1; h press:'Next month'; sleep .8; h press:'Next month'; sleep .8; mochi-shell-ctl calendar"))


def stretching(t, v):
    t.prefs(LOOK)
    new_window(t)
    out = M[v].setdefault("resized", {})
    for what, name, seconds, command in ACTS:
        stories, samples = watch(t, seconds, command)
        found = next((s for s in stories.values() if name in s), {})
        out[what] = sizes(found, name)
        seen(t, f"{v}: {what}: size changes while it is shown", f"{out[what][0]}, sizes {out[what][1]}, {samples} looks")

    def back():
        t.key("meta_l-s", 1)
        for _ in range(2):
            t.hook("page:sound-out")
            t.pause(1)
            t.key("esc", 1)
        t.key("esc", .6)
    t.step(f"{TITLE[v]}: from a page back to Quick Settings", "Slowed down: letters are squashed while the panel changes its height" if v == "old"
           else "Slowed down: only the glass changes its height", back, slow=True)
    t.close_all()


# ---------------------------------------------------------------- the assistant's Stop button
def stop_button(t, v):
    share(t, "slow_engine.py")
    t.guest("systemd-run --user --collect --unit=slow-engine python3 /tmp/slow_engine.py 11999; systemctl --user set-environment "
            "MOCHI_OLLAMA_URL=http://127.0.0.1:11999; systemctl --user restart mochi-shell; sleep 6")
    t.prefs(LOOK)
    t.key("meta_l-a", 2)
    for _ in range(20):
        if t.state()["assistant"]["state"].endswith(("ready", "in memory")):
            break
        time.sleep(1)
    spots = []

    def ask():
        t.type("Why is the sky blue?", 1)
        t.key("ret", .5)
        for _ in range(20):                     # typing on a busy virtual PC arrives late
            if t.has("Stop"):
                break
            time.sleep(.2)
        for _ in range(9):
            spots.append(t.where("Stop")[1])
            time.sleep(.25)
        t.click(*t.where("Stop"), 1.5)
    t.step(f"{TITLE[v]}: an answer comes in", "The Stop button " + ("runs away from the pointer" if v == "old" else "stays where it is"), ask)
    M[v]["stop"] = {"at": spots, "stopped": not t.state()["assistant"]["busy"]}
    seen(t, f"{v}: the Stop button's height on the screen while an answer comes, and whether a click stopped it", M[v]["stop"])
    t.shot(f"{v}-assistant")
    t.key("esc", 1)

    def chat():
        t.key("meta_l-a", 1.5)
        t.type("And at night?", .5)
        t.key("ret", 6)
        t.key("esc", 1)
    stories, _n = watch(t, 13, chat)
    found = next((s for s in stories.values() if "mochi-assistant" in s), {})
    seen(t, f"{v}: the assistant's size changes in a chat", sizes(found, "mochi-assistant"))
    M[v].setdefault("resized", {})["an answer of the assistant"] = sizes(found, "mochi-assistant")
    t.guest("systemctl --user unset-environment MOCHI_OLLAMA_URL; systemctl --user stop slow-engine; systemctl --user restart mochi-shell; sleep 6")


# ---------------------------------------------------------------- a second screen
def second(t, v):
    """Plug it in, take it away: the first screen must not notice."""
    t.prefs(LOOK)
    new_window(t)
    time.sleep(3)
    first = json.loads(t.guest("hyprctl monitors -j"))[0]["name"]
    out = M[v].setdefault("screens", {})
    for what, command in (("plugged in", "hyprctl output create headless SECOND"), ("taken away", "hyprctl output remove SECOND")):
        film = {}

        def go(command=command, film=film):
            film["said"] = watch(t, 9, command)
        t.step(f"{TITLE[v]}: a second screen is {what}", "This is the first screen", go)
        stories, samples = film["said"]
        gone = {}
        for name in MAIN:
            story, away, since = stories[first].get(name, []), 0, None
            for entry in story:
                if len(entry) == 1:
                    since = entry[0]
                elif since is not None:
                    away, since = away + entry[0] - since, None
            gone[name] = {"away_ms": away if since is None else 9000, "surfaces": len({e[1] for e in story if len(e) > 1})}
        out[what] = gone
        seen(t, f"{v}: a second screen is {what}: how long the first one was without…", f"{gone}, {samples} looks")
        s = t.state()
        out[what + ", screens"] = (s["monitors"], len(stories.get("SECOND", {})))
    t.close_all()


# ---------------------------------------------------------------- windows move, the wallpaper keeps still
def spaces(t, v):
    """To an empty workspace and back: when does the wallpaper's surface get new pictures? With each of them Hyprland
    softens all of it again for the glass over it."""
    t.prefs(LOOK)
    new_window(t)

    def go():
        for key in ("2", "1", "2", "1"):
            t.key("meta_l-" + key, 1.1)
    t.step(f"{TITLE[v]}: to an empty workspace and back", "Mochi's mark fades while the window moves" if v == "old"
           else "The window first, then Mochi's mark", go, slow=True)
    t.close_all()


# ---------------------------------------------------------------- a notification while another one is there
def cards(t, v):
    """Filmed slowed down: what does a card that is there do when another one comes, and is it whole on its way? (A card
    stays for 5 seconds, however slowly everything moves: the second one has to come before that.)"""
    t.prefs(LOOK)
    t.guest("makoctl dismiss -a; sleep 1")

    def go():
        for turn in range(2):
            t.guest("notify-send -a Test 'The first one' 'Some words about it'")
            t.pause(.42)
            t.guest("notify-send -a Test 'The second one' 'It comes a moment later'")
            t.pause(1.9)
    t.step(f"{TITLE[v]}: one notification after the other", "The one that is there blinks, the new one is cut off on its way" if v == "old"
           else "The one that is there glides aside, the new one is whole", go, slow=True)
    t.guest("makoctl dismiss -a; sleep 1")


# ---------------------------------------------------------------- opened again while it closes
def again(t, v):
    t.prefs(LOOK)
    result = {}
    for gap in (.02, .06, .1, .14, .2):
        for name in ("launcher", "quick-settings"):
            key = {"launcher": "launcher", "quick-settings": "quick"}[name]
            t.guest(f"mochi-shell-ctl {name}; sleep .9; mochi-shell-ctl {name}; sleep {gap}; mochi-shell-ctl {name}; sleep 1.2")
            result[f"{name} after {gap * 1000:.0f} ms"] = t.state()["popups"][key]
            t.key("esc", .7)
    M[v]["again"] = result
    seen(t, f"{v}: a panel opened again while it closes is open afterwards", result)

    def film():
        for name in ("launcher", "quick-settings"):
            t.guest(f"mochi-shell-ctl {name}")
            t.pause(.8)
            t.guest(f"mochi-shell-ctl {name}; sleep .28; mochi-shell-ctl {name}")
            t.pause(1)
            t.key("esc", .8)
    t.step(f"{TITLE[v]}: opened again while it closes", "The launcher, then Quick Settings, slowed down", film, slow=True)


# ---------------------------------------------------------------- how long until a panel is there
def latency(t, v):
    out = {}
    for name, surface in (("launcher", "mochi-launcher"), ("quick-settings", "mochi-quick"), ("notifications", "mochi-notes"), ("calendar", "mochi-calendar")):
        took = []
        for _ in range(4):
            stories, _n = watch(t, 1.6, f"mochi-shell-ctl {name}")
            at = next((s[surface][0][0] for s in stories.values() if surface in s), None)
            if at is not None:
                took.append(at - 250)
            t.key("esc", .6)
        out[name] = sorted(took)[len(took) // 2] if took else None
    M[v]["until_there_ms"] = out
    seen(t, f"{v}: from the command until the panel is there, ms", out)


def round_of(t, v):
    t.share_port = type(t).share.rsplit(":", 1)[1]
    share(t, "layer_watch.py")
    t.close_all()
    only = os.environ.get("PARTS", "").split()
    for name, fn in (("panels", stretching), ("second screen", second), ("workspaces", spaces), ("cards", cards), ("again", again), ("latency", latency), ("stop button", stop_button)):
        if not only or name in only:
            part(t, f"{v}: {name}", lambda t_, fn=fn: fn(t_, v))


def BEFORE(t):
    if os.environ.get("OVERLAY") != "false":
        round_of(t, "old")


def scene(t):
    modes = "performance" in t.guest("grep -o '\"performance\"' /usr/share/mochi/python/mochi_prefs.py")
    round_of(t, "new" if modes else "old")
    print("RESULT " + json.dumps(M), flush=True)
    if modes:
        part(t, "verdict", verdict)
    seen(t, "memory at the end", usage(t))
    say(t, "complaints", "hyprctl configerrors; journalctl --user -b --no-pager -u mochi-shell | grep -v 'Started\\|Stopp' | tail -20")
    t.guest("true " + shlex.quote("end"))


def verdict(t):
    new, old = M["new"], M["old"]
    for what, (changes, found) in new["resized"].items():
        cards = "notifications" in what               # one size for each card that comes or goes, not one per picture
        t.check(found and changes <= (6 if cards else 0), f"{what}: the surface " + ("gets one size per card" if cards else "keeps its size"),
                f"{changes} changes, {found}; before: {old.get('resized', {}).get(what)}")
    for what in ("plugged in", "taken away"):
        gone = new["screens"][what]
        t.check(all(g == {"away_ms": 0, "surfaces": 1} for g in gone.values()), f"a second screen is {what}: the first one doesn't notice",
                f"{gone}; before: {old.get('screens', {}).get(what)}")
    t.check(new["screens"]["plugged in, screens"] == (2, 3) and new["screens"]["taken away, screens"][0] == 1, "the second screen has its own wallpaper, bar and dock, and they go with it",
            new["screens"])
    t.check(all(new["again"].values()), "a panel opened again while it closes is open afterwards", new["again"])
    stop = new["stop"]
    t.check(len(set(stop["at"])) == 1 and stop["stopped"], "the Stop button stays where it is, and stops", f"{stop}; before: {old.get('stop')}")
