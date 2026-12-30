"""Phase 6, first half: Settings in groups, a volume for each app, and new Bluetooth devices paired in the panel.

A real mouse; real programs that play (Firefox, Video Player, Music) into the real PipeWire; the real BlueZ, with pretend devices
below its driver (tests/vm/laptop). What the desktop shows is compared with what wpctl and bluetoothctl say."""
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../laptop"))
from host import SUDO, buds, hand_over  # noqa: E402
from phase0 import part, say, seen, share  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase5_truth import chosen, quick, sign  # noqa: E402

LAPTOP = True
MIX = """python3 - <<'PY'
import sys, json
sys.path.insert(0, "/usr/share/mochi/python")
import mochi_sound
print(json.dumps(mochi_sound.apps()))
PY"""
TUNE = """python3 - <<'PY'
import math, struct, wave
for name, tone in (("song", 330), ("film", 220)):
    with wave.open(f"/tmp/{name}.wav", "wb") as w:
        w.setparams((1, 2, 22050, 0, "NONE", ""))
        w.writeframes(b"".join(struct.pack("<h", int(3000 * math.sin(2 * math.pi * tone * i / 22050))) for i in range(22050 * 240)))
PY
mkdir -p /tmp/fox; echo 'user_pref("media.autoplay.default", 0); user_pref("datareporting.policy.dataSubmissionEnabled", false); user_pref("browser.aboutwelcome.enabled", false);' > /tmp/fox/user.js
echo '<title>Radio</title><h1>Radio</h1><audio src="song.wav" autoplay loop controls></audio>' > /tmp/radio.html"""


def waits(t, true, seconds=12, every=.6):
    """The desktop's own words, as soon as true(words) says yes."""
    end = time.time() + seconds
    while True:
        s = t.state()
        if true(s["page_says"]) or time.time() > end:
            return s["page_says"]
        time.sleep(every)


# ---------------------------------------------------------------- Settings
def groups(t):
    tour(t, "open_settings")(t, "home")
    seen(t, "the list on the left", t.settings_say("look:")["groups"])

    def walk():
        for name in ("Appearance", "Desktop", "Users & Privacy", "System"):
            t.set(name, 1.1)
            t.shot("group-" + name.split()[0].lower())
        t.set("System: Updates", 1.2)
        t.set("System: About", 1.2)
    t.step("Settings: eleven groups instead of 24 pages", "Every page is still there, as a tab of its group", walk)
    t.check(t.settings_say("look:")["page"] == "about", "the mouse walks through groups and tabs", t.settings_say("look:")["page"])

    def search():
        t.click(*t.control("Find a setting"), .4)
        t.type("firewall", 1)
        t.key("ret", 1.4)
    t.step("Search finds every page, whatever group it is in", "", search)
    got = t.settings_say("look:")
    t.check(got["page"] == "privacy", "searching for a word goes straight to its page", got["page"])
    t.close_all()
    t.guest("systemd-run --user --collect --quiet mochi-settings --page dock; sleep 4")
    t.shot("page-dock-as-before")


# ---------------------------------------------------------------- sound
def sounds(t):
    t.guest(TUNE)
    t.guest("systemd-run --user --collect --quiet showtime /tmp/film.wav; systemd-run --user --collect --quiet firefox --profile /tmp/fox /tmp/radio.html; sleep 14", timeout=60)
    both, end = {"Firefox", "Video Player"}, time.time() + 40  # a slow machine needs longer to start them
    playing = json.loads(t.guest(MIX))
    while not both <= {a["label"] for a in playing} and time.time() < end:
        t.pause(2)
        playing = json.loads(t.guest(MIX))
    seen(t, "what PipeWire has", playing)
    t.check(both <= {a["label"] for a in playing}, "two real programs play", [(a["name"], a["program"], a["icon"]) for a in playing])
    quick(t, False)
    t.hook("page:sound-out")
    words = waits(t, lambda w: both <= set(w))
    t.check(both <= set(words), "the panel names them as the launcher does", words)
    t.shot("sound-apps")

    def level(program):
        return next(((a["volume"], a["muted"]) for a in json.loads(t.guest(MIX)) if a["label"] == program), None)
    fox = level("Firefox")

    def slide():
        x, y = t.where("Firefox: mute")
        t.move(x + 30, y + 10)
        t.pause(.5)
        t.move(x + 255, y + 10)
        t.drag(x + 95, y + 10, 1.4, 1)
        t.press("Video Player: mute", 1.6)
        t.press("Video Player: unmute", 1.2)
        t.press("Video Player: mute", 1.2)
    with sign(t, "What wpctl says", "wpctl status | grep -oE '[0-9]+\\. (Firefox|Video Player)' | while IFS='. ' read -r n name; do echo \"$name  $(wpctl get-volume $n)\"; done", 330):
        t.step("Quick Settings: a volume for every app that plays", "Firefox gets quieter, the film is muted, the rest stays", slide)
    after, film = level("Firefox"), level("Video Player")
    t.check(fox and after and after[0] < 60 <= fox[0] and not after[1], "the mouse on Firefox' slider: PipeWire says Firefox is quieter", (fox, after))
    t.check(film and film[1] and film[0] == 100, "the click on the other's picture: that one is muted, not Firefox", film)
    whole = t.guest("wpctl get-volume @DEFAULT_AUDIO_SINK@")
    t.check("MUTED" not in whole, "the speakers themselves are as before", whole)
    t.shot("sound-apps-after")
    t.guest("pkill showtime; sleep 1")
    t.move(300, 500)
    words = waits(t, lambda w: "Video Player" not in w)
    t.check("Video Player" not in words and "Firefox" in words, "a program that ended is gone from the list", words)
    quick(t, False)

    t.guest("systemd-run --user --collect --quiet showtime /tmp/film.wav; sleep 7")
    open_settings_but_keep(t, "sound")
    t.set("Firefox: sound on", 1.5)
    t.check(level("Firefox")[1], "Settings > Sound has the same: its switch mutes Firefox", level("Firefox"))
    t.shot("settings-sound-apps")
    t.guest("pkill firefox; pkill showtime")


def open_settings_but_keep(t, page):
    """Settings, without closing the programs that play."""
    close, t.close_all = t.close_all, lambda: None
    try:
        tour(t, "open_settings")(t, page)
    finally:
        t.close_all = close


# ---------------------------------------------------------------- Bluetooth
def pairing(t):
    if not getattr(t, "laptop", False):
        t.laptop = True
        t.share_port = int(t.share.rpartition(":")[2])
        say(t, "handed over", "true " + hand_over(t).replace("\n", " "))
        buds(t, more=True)
    paired = "bluetoothctl devices Paired; echo -- ; bluetoothctl devices Connected"
    seen(t, "before", t.guest(paired))
    quick(t, False)
    t.hook("page:bt")
    time.sleep(1)
    told = {}

    def speaker():
        t.press("Pair a new device", .5)
        told["found"] = waits(t, lambda w: "Mochi Speaker" in w and "Mochi Keys" in w, 25)
        t.shot("bluetooth-found")
        t.press("Mochi Speaker", .5)
        told["asked"] = waits(t, lambda w: "Yes, pair" in w, 25)
        t.shot("bluetooth-question")
        t.pause(1.5)
        t.press("Yes, pair", .5)
        told["after"] = waits(t, lambda w: "Connected" in w or any("Paired." in x for x in w), 25)
        t.pause(1)
    with sign(t, "Paired, says BlueZ", "bluetoothctl devices Paired | cut -d' ' -f3-", 260):
        t.step("A new speaker is paired in the panel itself", "Search, click, compare the code, done. No window opens", speaker)
    t.shot("bluetooth-paired")
    device = t.guest(f"{SUDO} journalctl -u mochi-buds --no-pager -o cat | grep '^code' | tail -1").split()[-1:]
    shown = next((w for w in told["asked"] if re.fullmatch(r"\d{6}", w)), None)
    t.check(shown and [shown] == device, "the panel shows the code that the speaker itself shows", (shown, device))
    now = t.guest(paired).split("--")
    t.check("Mochi Speaker" in now[0], "BlueZ: paired", now)
    seen(t, "connected?", (now[1], told["after"]))

    def keys():
        t.press("Pair a new device", .5)
        waits(t, lambda w: "Mochi Keys" in w, 25)
        t.press("Mochi Keys", .5)
        told["code"] = waits(t, lambda w: any("Type this code" in x for x in w), 25)
        t.shot("bluetooth-type-this")
        code = next((w for w in told["code"] if re.fullmatch(r"\d{6}", w)), "0")
        t.guest(f"echo {code} > /tmp/laptop/typed")
        told["keys"] = waits(t, lambda w: not any("Type this code" in x for x in w), 25)
    t.step("A keyboard: the panel shows the code to type on it", "", keys)
    t.check(any("Type this code on Mochi Keys" in w for w in told["code"]), "a keyboard: it says what to type, and where", told["code"])
    t.check("Mochi Keys" in t.guest(paired).split("--")[0], "and BlueZ has it paired after that", told["keys"])

    def headphones():
        t.press("Pair a new device", .5)
        waits(t, lambda w: "Mochi Buds" in w, 25)
        t.press("Mochi Buds", .5)
        told["buds"] = waits(t, lambda w: "Pairing…" not in w and "Connecting…" not in w, 30)
    t.step("Headphones have no code: one click is enough", "", headphones)
    now = t.guest(paired).split("--")
    t.check(all("Mochi Buds" in n for n in now), "headphones: paired and connected", (now, told["buds"]))
    t.shot("bluetooth-all")
    quick(t, False)
    quiet = t.guest("busctl get-property org.bluez /org/bluez/hci0 org.bluez.Adapter1 Discovering")
    t.check(quiet == "b false", "nobody searches any more", quiet)


PARTS = (("Settings in groups", groups), ("A volume for each app", sounds), ("Pairing in the panel", pairing))


def scene(t):
    t.share_port = int(t.share.rpartition(":")[2])
    share(t, "ask_shell.py")
    t.close_all()
    t.prefs('look_dark="custom", mode="dark", wallpaper="eclipse"')
    for name, fn in chosen(PARTS):
        part(t, name, fn)
    said = t.guest("journalctl --user -b -u mochi-shell --no-pager -o cat | grep -E 'Traceback|Error|CRITICAL|Gtk-WARNING|mochi-shell: ' | sort | uniq -c | tail -12")
    t.check(not said, "nothing in the desktop's log", said)
