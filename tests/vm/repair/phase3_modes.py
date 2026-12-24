"""Phase 3: the four modes of Settings, Graphics, chosen with the mouse on real Hyprland.

What every mode shows is photographed and measured: how much of the text behind a panel can be read, whether the glass
follows the window behind it, and what Hyprland itself says it does. Colours, shapes and places may not change."""
import json
import os
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import LOOK, part, pixels, say, seen  # noqa: E402
from phase2_glass import dock_place, lines, piece, text_page  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
PLAIN = 'glass={}, blur=None, glass_style="frosted", reduce_transparency=False, blur_off=False, performance="auto"'
MODES = (("Premium", "premium"), ("Balanced", "balanced"), ("Low resource", "low"), ("Solid", "solid"))
OPTIONS = ("decoration:blur:enabled", "decoration:blur:size", "decoration:blur:passes", "decoration:blur:xray", "decoration:blur:popups",
           "decoration:shadow:enabled", "animations:enabled")
GOT = {}


def options(t):
    out = {}
    for name in OPTIONS:
        said = json.loads(t.guest(f"hyprctl getoption {name} -j"))
        out[name.split(":", 1)[1]] = int(said.get("bool", said.get("int", 0)))
    return out


def mean(values):
    return round(sum(values) / len(values), 1)


def settings_window(t):
    t.share_port = type(t).share.rsplit(":", 1)[1]
    shutil.copy(os.path.join(HERE, "../../drive_settings.py"), os.path.join(t.serve, "drive_settings.py"))
    t.guest(f"curl -s -o /tmp/drive_settings.py http://10.0.2.2:{t.share_port}/drive_settings.py; rm -f /tmp/settings-answer.json")
    before = {c["address"] for c in t.clients()}
    t.guest("systemd-run --user python3 /tmp/drive_settings.py /tmp/settings-answer.json graphics")
    t.wait_window(before, 40)
    time.sleep(6)


def modes(t):
    """Settings on the second workspace, a white page of text on the first; the modes are chosen there and looked at here."""
    t.close_all()
    t.prefs(f"{LOOK}, {PLAIN}")
    text_page(t)
    t.key("meta_l-2", 2)
    settings_window(t)
    says = t.settings_say("look:")["says"]
    t.check("Premium on this PC" in says, "Automatic says what it chose for this card", [s for s in says if "this PC" in s])
    t.check(t.state()["performance"] == "premium", "and the desktop agrees")
    t.shot("modes-page")
    for name, key in MODES:
        def choose(name=name):
            t.set(name, 1.5)
        t.step(f"Settings, Graphics: {name}", "Chosen with the mouse; the whole desktop follows at once", choose)
        s, opts = t.state(), options(t)
        GOT[key] = {"options": opts, "alpha": s["alpha"]}
        t.check(s["performance"] == key and s["prefs"]["performance"] == key, f"{name}: chosen with one click")
        seen(t, f"{name}: what Hyprland says it does", opts)
        if key == "low":
            t.shot("modes-page-low")
        t.key("meta_l-1", 2)

        def tour():
            t.key("meta_l-s", 2)
            t.key("esc", .8)
            t.key("meta_l-spc", 2)
            t.key("esc", .8)
            t.guest("mochi-shell-ctl overview")
            time.sleep(2)
            t.guest("mochi-shell-ctl overview")
            time.sleep(.8)
        t.step(f"{name}: Quick Settings, launcher, overview", {
            "premium": "Everything as designed: the glass softens what is behind it",
            "balanced": "The glass softens half as far, for half the work", "low": "The glass shows only the wallpaper, softened once",
            "solid": "Hardly see-through, nothing to soften"}[key], tour)
        look(t, key)
        t.key("meta_l-2", 2)
    t.set("Restore defaults", 2)
    s = t.state()
    t.check(s["prefs"]["performance"] == "auto" and s["performance"] == "premium", "Restore defaults: back to Automatic")
    verdict(t)


def look(t, key):
    """The panel's empty middle over the page of text, and the same over the bare wallpaper."""
    got = GOT[key]
    t.move(300, 640, .2)
    for panel, command, popup in (("quick", "quick-settings", "quick"), ("launcher", "launcher", "launcher")):
        for behind in ("text", "wallpaper"):
            if behind == "wallpaper":
                t.key("meta_l-3", 2)                       # an empty workspace
            t.guest(f"mochi-shell-ctl {command}")
            time.sleep(2.2)
            p = pixels(t)
            t.shot(f"mode-{key}-{panel}-{behind}")
            layer = next(s for levels in json.loads(t.guest("hyprctl layers -j")).values() for level in levels["levels"].values()
                         for s in level if s["namespace"] == f"mochi-{panel}")
            # Just inside the panel's left edge, half way down: nothing of its own is there.
            x, y = layer["x"], layer["y"]
            box = {"quick": (x + 48, x + 56, y + 120, y + 420), "launcher": (x + 52, x + 60, y + 160, y + 420)}[panel]
            got[panel, behind] = {"text": lines(p, *box), "light": mean(piece(p, *box))}
            t.guest(f"mochi-shell-ctl {command}")
            time.sleep(1)
        t.key("meta_l-1", 2)
        shine = round(got[panel, "text"]["light"] - got[panel, "wallpaper"]["light"], 1)
        seen(t, f"{key}, {panel}: steps of brightness from row to row that text behind it makes, and how much brighter a white window makes it",
             (got[panel, "text"]["text"], shine))
        got[panel] = got[panel, "text"]["text"], shine
    x, y, w, h = dock_place(t)
    p = pixels(t)
    got["bar"], got["dock"] = mean(piece(p, 300, 500, 6, 34)), mean(piece(p, x + 4, x + 14, y + 20, y + h - 20))
    t.guest("mochi-shell-ctl overview")
    time.sleep(2.2)
    t.shot(f"mode-{key}-overview")
    got["overview_frost"] = t.state()["overview_frost"]
    t.guest("mochi-shell-ctl overview")
    time.sleep(1)


def verdict(t):
    o = {k: g["options"] for k, g in GOT.items()}
    t.check([(o[k]["blur:enabled"], o[k]["blur:passes"], o[k]["blur:xray"], o[k]["shadow:enabled"]) for k in ("premium", "balanced", "low", "solid")]
            == [(1, 3, 0, 1), (1, 2, 0, 1), (1, 3, 1, 0), (0, 3, 0, 1)], "Hyprland does what each mode says", o)
    for panel in ("quick", "launcher"):
        text = {k: g[panel][0] for k, g in GOT.items()}
        light = {k: g[panel][1] for k, g in GOT.items()}
        t.check(max(text.values()) < 1.2, f"{panel}: text behind it can't be read in any mode", text)
        t.check(light["premium"] > 6 and light["balanced"] > 6, f"{panel}: Premium and Balanced: the glass takes on the light behind it", light)
        t.check(abs(light["low"]) < 1.5, f"{panel}: Low resource: it shows only the wallpaper, whatever is behind it", light)
        t.check(abs(light["solid"]) < 9, f"{panel}: Solid: hardly anything shines through", light)
    t.check([GOT[k]["overview_frost"] for k in ("premium", "balanced", "low", "solid")] == [False, True, True, False],
            "the overview lies over the shell's own soft wallpaper in Balanced and Low resource", {k: g["overview_frost"] for k, g in GOT.items()})
    for what in ("bar", "dock"):
        shade = {k: g[what] for k, g in GOT.items()}
        t.check(max(abs(shade[k] - shade["premium"]) for k in ("balanced", "low")) < 1.5, f"the {what} looks the same in Premium, Balanced and Low resource", shade)


def stays(t):
    """A mode is kept: the desktop's program starts anew, Hyprland reads its files again."""
    t.close_all()
    t.prefs(f'{LOOK}, {PLAIN.replace("auto", "low")}')
    time.sleep(2)
    before = options(t)
    t.guest("systemctl --user restart mochi-shell; hyprctl reload; sleep 8")
    s = t.state()
    t.check(s["performance"] == "low" and options(t) == before and before["blur:xray"] == 1, "a mode is still there after the desktop's program and Hyprland "
            "start again", (s["performance"], options(t)))
    t.prefs(f"{LOOK}, {PLAIN}")
    time.sleep(2)
    # A settings file from before there were modes.
    t.guest("python3 - <<'PY'\nimport json, os\np = os.path.expanduser('~/.config/mochi/shell.json')\nd = json.load(open(p))\n"
            "d.pop('performance', None)\nd['low_resource'] = True\njson.dump(d, open(p, 'w'))\nPY\nsystemctl --user restart mochi-shell; sleep 8")
    t.check(t.state()["performance"] == "low", "someone who had the old Low-resource switch on gets the Low resource mode")
    t.prefs(f"{LOOK}, {PLAIN}")


LISTEN = """import sys
import gi
gi.require_version("Atspi", "2.0")
from gi.repository import Atspi, GLib
Atspi.init()
def heard(event):
    print("HEARD", event.any_data, flush=True)
listener = Atspi.EventListener.new(heard)
print("listening", listener.register("object:announcement"), flush=True)
GLib.timeout_add_seconds(14, Atspi.event_quit)
Atspi.event_main()
"""


def heard(t):
    """What a screen reader is told while someone types in the launcher and moves on with the arrow keys."""
    t.guest("gsettings set org.gnome.desktop.interface toolkit-accessibility true; systemctl --user restart mochi-shell; sleep 7")
    with open(os.path.join(t.serve, "listen.py"), "w") as fh:
        fh.write(LISTEN)
    t.guest(f"curl -s -o /tmp/listen.py http://10.0.2.2:{t.share_port}/listen.py; python3 /tmp/listen.py > /tmp/heard.txt 2>&1 &")
    time.sleep(3)
    t.key("meta_l-spc", 2)
    t.type("cal", 1.5)
    t.key("down", 1.5)
    chosen = t.state()["launcher"]
    t.key("esc", .8)
    time.sleep(8)
    words = t.guest("cat /tmp/heard.txt").splitlines()
    seen(t, "what a screen reader hears while typing 'cal' and pressing the down arrow", words)
    t.check(any("Calculator" in w for w in words) and len([w for w in words if w.startswith("HEARD")]) >= 2,
            "the launcher tells a screen reader which result is chosen", (words, chosen.get("titles", [])[:4]))
    t.guest("gsettings reset org.gnome.desktop.interface toolkit-accessibility; systemctl --user restart mochi-shell; sleep 6")


def scene(t):
    part(t, "the four modes", modes)
    part(t, "a mode stays", stays)
    part(t, "a screen reader hears the chosen result", heard)
    say(t, "complaints", "hyprctl configerrors; journalctl --user -b --no-pager -u mochi-shell | grep -v 'Started\\|Stopp' | tail -20")
