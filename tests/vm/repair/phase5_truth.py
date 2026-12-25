"""Phase 5: do the icons and marks tell the truth, and do the switches switch? Before and after, in a virtual laptop.

With "overlay" in run.json the first half runs on the ISO as it is, the second with this checkout's files, in the same
virtual PC. Whatever the desktop shows is compared with what the service itself says when another program asks it: nmcli,
busctl, wpctl, makoctl, systemctl, hyprctl and the kernel's own files. "SEEN" lines say what happened, "PASS" lines what has
to be true of the new desktop. The Wi-Fi, the headphones, the battery and the screen's brightness are pretended below the
drivers (tests/vm/laptop), everything above them is real."""
import contextlib
import json
import os
import shlex
import shutil
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../laptop"))
from host import RUN, SUDO, buds, hand_over, laptop  # noqa: E402
from phase0 import new_window, part, pixels, say, seen, share  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
LAPTOP = True
M = {"old": {}, "new": {}}
TITLE = {"old": "Before", "new": "After"}
MODES = "org.freedesktop.UPower.PowerProfiles /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles ActiveProfile"
VPN = """[Interface]
PrivateKey = yAnz5TF+lXXJte14tji3zlMNq+hd2rYUIgJBgB3fBmk=
Address = 10.9.0.2/32
[Peer]
PublicKey = xTIBA5rboUvnH4htodjb6e697QjLERt1NAB4mZqp8Dg=
AllowedIPs = 10.9.0.0/24
Endpoint = 10.0.2.2:51820
"""
BRIGHT = "cat /sys/class/backlight/*/actual_brightness"
HOOK = "gdbus call --session --dest org.mochi.Shell --object-path /org/mochi/Shell --method org.gtk.Actions.Activate test \"[<'{}'>]\" '{{}}'"
VOLUME = "wpctl get-volume @DEFAULT_AUDIO_SINK@"


def ask(t, *words, seconds):
    """ask_shell.py in the virtual PC."""
    return json.loads(t.guest("python3 /tmp/ask_shell.py " + " ".join(shlex.quote(str(w)) for w in words), timeout=seconds + 45))


def until(t, expression, command="", seconds=12):
    """After how many ms does the desktop say so? Not a number: never."""
    return ask(t, "until", seconds, expression, *([command] if command else []), seconds=seconds)


class Meanwhile:
    """Something is written down in the virtual PC while the test's mouse and keyboard are busy."""

    def __init__(self, t, *words, seconds):
        self.t, self.seconds = t, seconds
        t.guest("rm -f /tmp/story.json; (python3 /tmp/ask_shell.py " + " ".join(shlex.quote(str(w)) for w in words)
                + " > /tmp/story.tmp 2>&1; mv /tmp/story.tmp /tmp/story.json) & sleep .6")

    def told(self):
        return json.loads(self.t.guest("for i in $(seq 600); do [ -s /tmp/story.json ] && break; sleep .1; done; cat /tmp/story.json", timeout=80))


@contextlib.contextmanager
def sign(t, title, command, wide=250):
    """In the film: a black sign with what the service itself says (truth_window.py), left of the panel."""
    share(t, "truth_window.py")
    t.guest(f"systemd-run --user --collect --quiet --unit=truth-sign python3 /tmp/truth_window.py 652 470 {wide} {shlex.quote(title)} {shlex.quote(command)}; sleep 2")
    try:
        yield
    finally:
        t.guest("systemctl --user stop truth-sign")


def quick(t, there=True):
    if t.state()["popups"]["quick"] != there:
        t.guest("mochi-shell-ctl quick-settings; sleep 1.2")


def awake(t):
    """How many ms Hyprland needs for an answer now. (After AI Boost it could stand still for more than ten seconds: B58, phase5_boost.py.)"""
    return int(t.guest("a=$(date +%s%3N); for i in $(seq 12); do timeout 10 hyprctl version > /dev/null && break; done; b=$(date +%s%3N); echo $((b - a))",
                       timeout=85).split()[-1])


def verdict(t, v, ok, what, detail=""):
    M[v][what] = bool(ok)
    if v == "new":
        t.check(ok, what, detail)
    else:
        seen(t, f"old: {what}: {'yes' if ok else 'NO'}", detail)


def radios(t):
    said = t.guest("nmcli radio wifi; nmcli radio wwan; busctl get-property org.bluez /org/bluez/hci0 org.bluez.Adapter1 Powered 2>&1").split("\n")
    return {"wifi": said[0] == "enabled", "wwan": said[1] == "enabled", "bluetooth": said[2] == "b true"}


# ---------------------------------------------------------------- somebody else changes something
def followed(t, v):
    """The panel is open, and a command, a key or another program changes how things are."""
    t.guest(f"{RUN} battery 64")
    quick(t)
    rows = [("Wi-Fi off", "nmcli radio wifi off", 'not q["wifi"]["on"] and q["wifi"]["subtitle"] == "Off"', 12),
            ("Wi-Fi on", "nmcli radio wifi on", 'q["wifi"]["on"]', 12),
            ("Bluetooth off", "bluetoothctl power off", 'not q["bt"]["on"] and q["bt"]["subtitle"] == "Off"', 12),
            ("Bluetooth on", "bluetoothctl power on", 'q["bt"]["on"]', 12),
            ("Do Not Disturb on, as Mochi Settings does it", "makoctl mode -a do-not-disturb", 'q["dnd"]["on"]', 40),
            ("Do Not Disturb off", "makoctl mode -r do-not-disturb", 'not q["dnd"]["on"]', 40),
            ("power mode", f"busctl set-property {MODES} s performance", 'q["profile"]["subtitle"] == "Performance"', 12),
            ("power mode back", f"busctl set-property {MODES} s balanced", 'q["profile"]["subtitle"] == "Balanced"', 12),
            ("battery at 7%", f"{RUN} battery 7", '"7%" in bar["battery"]["text"] and "64" not in bar["battery"]["text"]', 40),
            ("the charger", f"{RUN} battery 64 charging", '"64%" in bar["battery"]["text"] and " charging" in bar["battery"]["text"]', 40),
            ("volume", "wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.35", '"35%" in bar["sound"]["text"]', 12),
            ("sound off", "wpctl set-mute @DEFAULT_AUDIO_SINK@ 1", '"muted" in bar["sound"]["text"]', 12),
            ("sound on", "wpctl set-mute @DEFAULT_AUDIO_SINK@ 0", '"muted" not in bar["sound"]["text"]', 12),
            ("a VPN on", "nmcli con up Office", 'q["vpn"]["on"] and q["vpn"]["subtitle"] == "Office"', 12),
            ("a VPN off", "nmcli con down Office", 'q["vpn"]["shown"] and not q["vpn"]["on"]', 12)]
    if v == "new":
        rows += [("brightness", "brightnessctl -q -c backlight set 30%", 'q["bright"]["value"] == 30', 40)]
    out = M[v].setdefault("followed", {})
    for what, command, expression, seconds in rows:
        took = out[what] = until(t, expression, command, seconds)
        verdict(t, v, isinstance(took, int) and took < 2500, f"{what}: the desktop knows within 2.5 s", took)
    # AI Boost: the keyboard shortcut, with the panel open.
    for on in (True, False):
        what = f"AI Boost {'on' if on else 'off'} with Super + Shift + R"
        story = Meanwhile(t, "story", 20, '[q["boost"]["on"], sh("cat /run/mochi/lowram.state 2>/dev/null")]', seconds=20)
        t.key("meta_l-shift-r", 0)
        told = story.told()
        real = next((at for at, (_shown, state) in told if state == ("on" if on else "off")), None)
        shown = next((at for at, (shown, _state) in told if shown == on and at >= (real or 0)), None)
        out[what] = shown - real if real is not None and shown is not None else None
        verdict(t, v, out[what] is not None and out[what] < 1500, f"{what}: the switch follows", told)
    quick(t, False)


def filmed(t, v):
    """Two of them for the film, with the panel open."""
    laptop(t, "battery", 100, "full")            # the old panel is as wide as the battery's words are long
    t.guest("brightnessctl -q -c backlight set 60%; makoctl mode -r do-not-disturb; sleep 1")
    quick(t, False)
    quick(t)

    def quiet():
        t.pause(1)
        t.guest("makoctl mode -a do-not-disturb")
        t.pause(4)
        t.guest("makoctl mode -r do-not-disturb")
        t.pause(4)
    with sign(t, "What mako says", "makoctl mode | grep -c do-not-disturb | sed 's/0/Do Not Disturb: off/; s/1/Do Not Disturb: on/'"):
        t.step(f"{TITLE[v]}: Do Not Disturb, switched in Mochi Settings", "The switch and the bell hear of it up to half a minute later" if v == "old" else "The switch and the bell know at once", quiet)

    def dim():
        t.pause(.6)
        for name in ("darker",) * 5 + ("brighter",) * 7:
            laptop(t, "key", name)
            t.pause(.35)
        t.pause(.6)
    with sign(t, "What the screen says", "brightnessctl -m -c backlight | cut -d, -f4"):
        t.step(f"{TITLE[v]}: the brightness keys of a laptop", "The slider doesn't move" if v == "old" else "The slider follows, and the sun's rays with it", dim)
        t.shot(f"{v}-brightness-keys")
    quick(t, False)


def brightness_seen(t, v):
    """The slider itself, read from the picture: does it move when another program changes the brightness?"""
    t.guest("brightnessctl -q -c backlight set 100%")
    quick(t, False)
    quick(t)
    time.sleep(1.5)
    where = [(round(spots(t, "brightness", percent)[0]), spots(t, "brightness", percent)[1]) for percent in range(101)]

    def line():
        w, _h, px = pixels(t)
        return [px[(yy * w + xx) * 3 + 1] for xx, yy in where]
    before = line()
    t.guest("brightnessctl -q -c backlight set 20%")
    began, took = time.time(), None
    while time.time() - began < 36 and took is None:
        now = line()
        if sum(abs(a - b) > 40 for a, b in zip(before, now)) > 40:
            took = round(time.time() - began, 1)
        time.sleep(.2)
    M[v]["brightness seen"] = took
    t.shot(f"{v}-brightness-slider")
    verdict(t, v, took is not None and took < 3, "the brightness changed by another program: the slider moves within 3 s", f"{took} s")
    quick(t, False)


# ---------------------------------------------------------------- the switches, with the mouse
def switches(t, v):
    def modes():
        return t.guest(f"busctl get-property {MODES}").split('"')[1]
    truth = {"wifi": lambda: radios(t)["wifi"], "bt": lambda: radios(t)["bluetooth"],
             "dnd": lambda: "do-not-disturb" in t.guest("makoctl mode"), "profile": lambda: modes() != "balanced",
             "boost": lambda: t.guest("cat /run/mochi/lowram.state") == "on",
             "dark": lambda: "prefer-dark" in t.guest("gsettings get org.gnome.desktop.interface color-scheme"),
             "vpn": lambda: "Office" in t.guest("nmcli -t -f NAME con show --active")}
    names = {"wifi": "Wi-Fi is", "bt": "Bluetooth is", "dnd": "Do Not Disturb is", "profile": "Power mode is", "boost": "AI Boost is", "dark": "Dark style is", "vpn": "VPN is"}
    quick(t)
    for key, name in names.items():
        for click in range(3 if key == "profile" else 2):
            was = t.state()["quick"][key]
            story = Meanwhile(t, "story", 6 if key != "boost" else 14, f'[q["{key}"]["on"], q["{key}"]["subtitle"]]', seconds=14)
            t.click(*t.where(name), .2)
            told = story.told()
            now, real = t.state()["quick"][key], truth[key]()
            # Between the click and the answer a switch may say "Working…", but not the old state again.
            words = [w for _at, (_on, w) in told]
            back = was["subtitle"] in words[1:] and now["subtitle"] != was["subtitle"]
            verdict(t, v, now["on"] == real and (now["on"], now["subtitle"]) != (was["on"], was["subtitle"]), f"{name[:-3]}, click {click + 1}: it switched, and the service says the same",
                    f"{was['subtitle']} -> {now['subtitle']}, really {real}; {told}")
            verdict(t, v, not back, f"{name[:-3]}, click {click + 1}: it never goes back to the old state meanwhile", told)
    t.shot(f"{v}-switches")
    # How long from the click to the answer: clicked from inside the virtual PC, so that nothing on the way counts.
    for key in names:
        for _ in range(3 if key == "profile" else 2):
            was = t.state()["quick"][key]
            took = until(t, f'q["{key}"]["subtitle"] not in ({was["subtitle"]!r}, "Working…", "Connecting…")', HOOK.format("click:" + key), 14)
            M[v].setdefault("switch ms", {}).setdefault(key, []).append(took)
            time.sleep(1)
    seen(t, f"{v}: ms from the click until the switch says how things are now", M[v]["switch ms"])
    quick(t, False)


def airplane(t, v):
    """On means that nothing sends any more. Off brings back what was on before, and nothing else."""
    for before in ({"wifi": True, "bluetooth": False}, {"wifi": False, "bluetooth": True}, {"wifi": True, "bluetooth": True}):
        t.guest(f"nmcli radio wifi {'on' if before['wifi'] else 'off'}; bluetoothctl power {'on' if before['bluetooth'] else 'off'}; sleep 2")
        was = radios(t)
        quick(t)
        told = {}

        def go(before=before, told=told):
            t.click(*t.where("Airplane mode is off"), 0)
            told["took"] = until(t, 'q["air"]["on"] and q["air"]["subtitle"] == "Radios off"')
            told["middle"] = radios(t)
            if before["bluetooth"] and before["wifi"]:
                t.shot(f"{v}-airplane")
                t.guest("systemctl --user restart mochi-shell; sleep 6")           # what was on must not be forgotten with it
                quick(t)
            t.pause(1)
            t.click(*t.where("Airplane mode is on"), 0)
            until(t, 'not q["air"]["on"] and q["air"]["subtitle"] == "Off"')
            time.sleep(1.5)
        what = "airplane mode with " + " and ".join(f"{k} {'on' if on else 'off'}" for k, on in before.items())
        if before == {"wifi": True, "bluetooth": False}:
            with sign(t, "What the services say", "echo Wi-Fi: $(nmcli radio wifi); echo Bluetooth: $(busctl get-property org.bluez /org/bluez/hci0 org.bluez.Adapter1 Powered | sed 's/b true/on/; s/b false/off/')"):
                t.step(f"{TITLE[v]}: airplane mode, on and off", "Bluetooth was off before", go)
        else:
            go()
        took, middle = told["took"], told["middle"]
        after = radios(t)
        verdict(t, v, not any(middle.values()), f"{what}: everything is off", f"{middle}, {took}")
        verdict(t, v, was == after, f"{what}: afterwards everything is as before", f"{was} -> {after}")
        quick(t, False)
    t.guest("nmcli radio wifi on; bluetoothctl power on")


def locked(t, v):
    """The kernel holds Bluetooth off, as after an airplane key or another system: can it be switched on?"""
    t.guest(f"{SUDO} sh -c 'for r in /sys/class/rfkill/*; do grep -q bluetooth $r/type && echo 1 > $r/soft; done'")
    quick(t)
    verdict(t, v, isinstance(until(t, 'not q["bt"]["on"]'), (int, str)), "Bluetooth locked by the kernel: its switch says off")
    t.click(*t.where("Bluetooth is off"), 3.5)
    now = t.state()["quick"]["bt"]
    t.shot(f"{v}-bluetooth-locked")
    verdict(t, v, now["on"] and radios(t)["bluetooth"], "and one click switches it on", now)
    t.guest(f"{SUDO} sh -c 'for r in /sys/class/rfkill/*; do echo 0 > $r/soft; done'; sleep 1; bluetoothctl power on")
    quick(t, False)


# ---------------------------------------------------------------- the network
def cable(t, there):
    """NetworkManager's cable. The test itself talks through it, so its address stays, or is waited for."""
    name = t.guest("ip -o route get 10.0.2.2 | sed 's/.* dev \\([^ ]*\\).*/\\1/'")
    if there:
        t.guest(f"{SUDO} nmcli dev set {name} managed yes; sleep 2; for i in $(seq 80); do ip -4 -o addr show {name} | grep -q 10.0.2.15 && "
                "curl -s -o /dev/null http://10.0.2.2 ; ip -4 -o addr show " + name + " | grep -q 10.0.2.15 && break; sleep .5; done; sleep 2", timeout=80)
    else:
        t.guest(f"{SUDO} sh -c 'nmcli dev set {name} managed no; ip addr add 10.0.2.15/24 dev {name} 2>/dev/null; ip link set {name} up'; sleep 2")


NET = '[icons.get("network", {}).get("icon"), icons.get("network", {}).get("busy"), bar["network"]["text"], q["wifi"]["subtitle"], q["wifi"]["on"]]'
WLAN = "nmcli -t -g GENERAL.STATE dev show wlan0"


def wireless(t, v):
    s = t.state()
    verdict(t, v, "Wired" in s["bars"][0]["network"]["text"] and s["quick"]["wifi"]["subtitle"] == "Not connected", "a cable is in use, Wi-Fi is on and not connected: said", s["quick"]["wifi"])
    quick(t)
    t.shot(f"{v}-wifi-tile-with-a-cable")
    quick(t, False)
    if v == "new":
        icons = t.state()["bars"][0]["icons"]
        t.check((icons["network"]["icon"], s["quick"]["wifi"]["icon"]) == ("network", "wifi-x"), "and shown: the cable in the bar, Wi-Fi with a cross on its switch", (icons["network"], s["quick"]["wifi"]))
    cable(t, False)
    try:
        over_the_air(t, v)
    finally:
        t.guest("nmcli con delete HomeNet 2>/dev/null; sleep 1")
        cable(t, True)
    s = t.state()
    verdict(t, v, "Wired" in s["bars"][0]["network"]["text"], "the cable is back: said", s["bars"][0]["network"]["text"])


def appears(t, words, seconds=25):
    """Something that the panel finds out first, like a network nearby."""
    end = time.time() + seconds
    while not t.has(words):
        if time.time() > end:
            raise RuntimeError(f"'{words}' never appears; the panel says {t.guest('nmcli dev wifi list --rescan no | cat')}")
        time.sleep(.5)


def over_the_air(t, v):
    # Airplane mode took the routers off the air, too: in this pretend air there is one kernel for all radios.
    for name in ("HomeNet", "Cafe", "Neighbours"):
        laptop(t, "router", name, "again")
    t.guest("nmcli con delete HomeNet 2>/dev/null; for i in $(seq 12); do nmcli dev wifi list --rescan yes 2>/dev/null | grep -q HomeNet && break; sleep 2; done; sleep 1", timeout=80)
    found = {}

    def go():
        t.press("Pick a Wi-Fi network", 1)
        appears(t, "HomeNet, signal")
        t.pause(1)
        t.press("HomeNet, signal", 1)
        t.type("correct horse", .3)
        found["story"] = Meanwhile(t, "story", 14, NET[:-1] + f", sh({WLAN!r})]", seconds=14)
        t.key("ret", 9)
        t.key("esc", .5)
        t.key("esc", .5)
    with sign(t, "What NetworkManager says about the Wi-Fi", WLAN, 330):
        t.step(f"{TITLE[v]}: joining a network, in the panel", "The top bar says 'Not connected' until it is over" if v == "old" else "The arcs go round until it is over, then they show how strong it is", go)
    told = found["story"].told()
    M[v]["joining"] = told
    # While NetworkManager is at it, what does the bar say? Half a second is what it may be behind.
    begins = next((at for at, row in told if row[-1][:2] in ("40", "50", "60", "70", "80", "90")), None)
    ends = next((at for at, row in told if row[-1].startswith("100")), None)
    said = [(at, row) for at, row in told if begins is not None and ends is not None and begins + 700 <= at <= ends]
    seen(t, f"{v}: joining took, ms", (ends or 0) - (begins or 0))
    verdict(t, v, said and all("Not connected" not in row[2] for _at, row in said), "while a network is joined, the bar doesn't say 'Not connected'", [row for _at, row in said][:4])
    if v == "new":
        t.check(any(row[1] for _at, row in told), "and its arcs go round", told)
    now = t.state()
    verdict(t, v, "HomeNet" in now["bars"][0]["network"]["text"] and now["quick"]["wifi"]["subtitle"] == "HomeNet", "joined: the bar and the switch name it", now["bars"][0]["network"])
    if v == "new":
        net = now["bars"][0]["icons"]["network"]
        t.check(net["icon"].startswith("wifi-") and not net["busy"], "and the arcs rest", net)
    levels(t, v)
    if v == "new":
        mistyped(t)
    # The router loses its power, and gets it back.
    laptop(t, "router", "HomeNet", "off")
    took = until(t, '"HomeNet" not in bar["network"]["text"] or "Connecting" in bar["network"]["text"]', seconds=40)
    verdict(t, v, isinstance(took, int), "the router is switched off: the bar notices", took)
    laptop(t, "router", "HomeNet", "on")
    t.guest("sleep 3; nmcli dev wifi rescan 2>/dev/null; sleep 4; nmcli con up HomeNet 2>&1 | tail -1; sleep 3")
    under_the_hand(t, v)


def under_the_hand(t, v):
    """Somebody points at a network, and meanwhile another one becomes the strongest: Cafe, which joins without any question.
    Which one gets the click?"""
    for name, dbm in (("HomeNet", -45), ("Neighbours", -55), ("Cafe", -65)):
        laptop(t, "signal", dbm, name)
    look = "nmcli dev wifi list --rescan yes > /dev/null; sleep 1; "
    t.guest("nmcli con delete HomeNet 2>/dev/null; sleep 2; " + look * 3)
    found = {}

    def go():
        t.hook("page:wifi")
        appears(t, "HomeNet, signal")
        found["before"] = first(t)
        spot = t.where("HomeNet, signal")
        t.move(*spot, .5)
        laptop(t, "signal", -38, "Cafe")
        t.guest(look * 2)
        found["after"] = first(t)
        t.click(*spot, 1)
        t.type("correct horse", .3)
        t.key("ret", 7)
        found["joined"] = t.guest("nmcli -g GENERAL.CONNECTION dev show wlan0")
        t.key("esc", .5)
        t.key("esc", .5)
    with sign(t, "The Wi-Fi is connected to", "nmcli -g GENERAL.CONNECTION dev show wlan0", 330):
        t.step(f"{TITLE[v]}: the list of networks, under the pointer", "Somebody points at HomeNet, then Cafe gets stronger. Then a click, and HomeNet's password", go)
    M[v]["under the hand"] = found
    verdict(t, v, found["joined"] == "HomeNet", "the list of networks changes under the pointer: the click goes to the network it was meant for", found)
    for name in ("HomeNet", "Neighbours", "Cafe"):
        laptop(t, "signal", -45, name)
    t.guest("nmcli con delete Cafe 2>/dev/null; nmcli -g NAME con show | grep -qx HomeNet || nmcli dev wifi connect HomeNet password 'correct horse' > /dev/null 2>&1; sleep 3", timeout=60)


def first(t):
    """The first network in the list."""
    return next((w.partition(", signal")[0] for w in t.state()["page_says"] if ", signal" in w), None)


def mistyped(t):
    """A password with a typing mistake, and a network whose router got another password: a click on it must not be a dead end."""
    t.guest("nmcli con delete HomeNet 2>/dev/null; sleep 3; nmcli dev wifi list --rescan yes > /dev/null; sleep 1")
    no, times = "Could not connect: wrong password, or the network refused.", []
    for what in ("a wrong password", "a network that is saved with an old password"):
        if times:
            t.check("HomeNet" not in t.guest("nmcli -g NAME con show"), "a password that is wrong isn't saved", t.guest("nmcli -g NAME,TYPE con show"))
            t.guest("nmcli con add type wifi con-name HomeNet ssid HomeNet autoconnect no wifi-sec.key-mgmt wpa-psk wifi-sec.psk 'old password' > /dev/null")
        t.hook("page:wifi")
        appears(t, "HomeNet, signal")
        if times:
            until(t, "'Saved' in s['page_says']")
        t.press("HomeNet, signal", 1)
        if not times:
            t.type("wrong horse", .3)
            t.key("ret", .2)
        took = until(t, f"{no!r} in s['page_says']", seconds=60)
        says = t.state()["page_says"]
        t.check(isinstance(took, int) and no in says and ("Saved" in says) == bool(times), f"{what}: the panel says that it is wrong", (took, says))
        times.append(took)
        t.shot(f"new-wrong-password{len(times)}")
        if len(times) == 1:
            t.key("esc", .5)
            t.key("esc", .5)
    t.type("correct horse", .3)
    t.key("ret", .2)
    took = until(t, "'Connected' in s['page_says'] and q['wifi']['subtitle'] == 'HomeNet'", seconds=60)
    says = t.state()["page_says"]
    t.check(isinstance(took, int) and no not in says, "and the right one can be typed at once: connected", (took, says))
    time.sleep(1)
    t.shot("new-right-password")
    t.key("esc", .5)
    t.key("esc", .5)
    # With WPA3 the router says no at once: sometimes the panel tells it before the test looks for the first time ("already").
    t.guest("nmcli con delete HomeNet 2>/dev/null; sleep 2")
    t.hook("page:wifi")
    appears(t, "Neighbours, signal")
    t.press("Neighbours, signal", 1)
    before = no in t.state()["page_says"]
    t.type("wrong horse", .3)
    t.key("ret", .2)
    took = until(t, f"{no!r} in s['page_says']", seconds=75)
    t.check(not before and (took == "already" or isinstance(took, int)), "a wrong password of a WPA3 network: the panel says so, too", (before, took))
    times.append(took)
    M["new"]["a wrong password, until it is said, ms"] = times
    seen(t, "new: a wrong password: ms until the panel says so, for a new, for a saved, and for a WPA3 network", times)
    t.key("esc", .5)
    t.key("esc", .5)
    t.guest("nmcli dev wifi connect HomeNet password 'correct horse' > /dev/null 2>&1; sleep 3")


def levels(t, v):
    """How strong the signal is: the number that NetworkManager has, and the picture. (When a network that is in use gets very weak,
    NetworkManager itself doesn't say so here. The pictures for that are looked at with pretend numbers, in test_shell_ui.py.)"""
    out = []
    for dbm in (-45, -60, -72, -30):
        laptop(t, "signal", dbm, "HomeNet")
        time.sleep(11)
        real = int(t.guest("nmcli -g IN-USE,SIGNAL dev wifi list --rescan no | grep '^\\*' | cut -d: -f2") or -1)
        s = t.state()
        shown = s["bars"][0].get("icons", {}).get("network", {}).get("icon")
        should = "wifi-high" if real >= 70 else "wifi-medium" if real >= 40 else "wifi-low" if real >= 10 else "wifi-none"
        out.append((dbm, real, shown, s["bars"][0]["network"]["text"]))
        if v == "new":
            t.check(shown == should, f"signal {dbm} dBm, {real}% for NetworkManager: {should}", shown)
            t.shot(f"signal{dbm}")
    if v == "new":
        t.check(len({row[2] for row in out}) > 1, "weaker and stronger are different pictures", [row[1:3] for row in out])
    M[v]["levels"] = out
    seen(t, f"{v}: signal levels (dBm, NetworkManager's percent, picture, words)", out)


# ---------------------------------------------------------------- Bluetooth
def headphones(t, v):
    if "Mochi Buds" not in t.guest("bluetoothctl devices Paired"):
        say(t, "pairing", "(bluetoothctl --timeout 12 scan on > /dev/null; printf 'yes\\nyes\\n' | timeout 40 mochi-bt pair C0:98:E5:00:00:02) 2>&1 | tail -5; timeout 5 bluetoothctl info C0:98:E5:00:00:02 | head -20", 88)
    t.guest("timeout 20 mochi-bt disconnect C0:98:E5:00:00:02 2>/dev/null; sleep 2")
    told = {}

    def go():
        t.hook("page:bt")
        t.pause(1.6)
        for name in ("connected", "gone"):
            story = Meanwhile(t, "story", 7, '[icons.get("bluetooth", {}).get("icon"), icons.get("bluetooth", {}).get("busy"), bar["bluetooth"]["text"], q["bt"]["subtitle"], '
                              '[w for w in s.get("page_says", []) if w in ("Connecting…", "Disconnecting…")], sh("busctl get-property org.bluez /org/bluez/hci0/dev_C0_98_E5_00_00_02 org.bluez.Device1 Connected")]', seconds=7)
            t.press("Mochi Buds", 1)
            told[name] = story.told()
            if name == "connected":
                t.shot(f"{v}-headphones")
        t.key("esc", .5)
        t.key("esc", .5)
    with sign(t, "What BlueZ says: connected?", "busctl get-property org.bluez /org/bluez/hci0/dev_C0_98_E5_00_00_02 org.bluez.Device1 Connected"):
        t.step(f"{TITLE[v]}: headphones", "Connected and disconnected in the panel" if v == "old" else "The sign sends something out while they are being connected", go)
    M[v]["headphones"] = told
    seen(t, f"{v}: headphones, connected and disconnected", told)
    last = told["connected"][-1][1]
    verdict(t, v, last[-1] == "b true" and "Mochi Buds" in last[2] and last[3] == "Mochi Buds", "headphones connected: the bar and the switch name them", last)
    if v == "new":
        t.check(last[0] == "bluetooth-connected" and any(row[1] for _at, row in told["connected"]), "and the sign moved while it was done", told["connected"])
        t.check(any(row[4] == ["Connecting…"] and row[3] == "Connecting…" for _at, row in told["connected"]) and not last[4], "the list and the switch said 'Connecting…' meanwhile", told["connected"])
        t.check(told["gone"][-1][1][0] == "bluetooth" and told["gone"][-1][1][-1] == "b false", "disconnected: the plain sign", told["gone"][-1])
        for name, first, end in (("connected", "Connecting", "Connected: Mochi Buds."), ("gone", "Disconnecting", "Bluetooth is on. No device connected.")):
            words = [row[2] for _at, row in told[name]]
            later = words[next((n for n, w in enumerate(words) if w.startswith(first)), len(words)):]
            t.check(later and {w for w in later if not w.startswith(first)} == {end}, f"from '{first}…' it goes straight to '{end}'", words)


# ---------------------------------------------------------------- sliders
def spots(t, line, percent):
    """Where a slider's knob is. (Its line lies between the two small buttons; the brightness is the line above the volume.)"""
    left, _top, wide, _high = t.state()["at"]["quick"]
    _x, y = t.where("Choose the volume device")
    if line == "brightness":
        return left + 70 + (wide - 108) * percent / 100, y - 30
    return left + 70 + (wide - 142) * percent / 100, y


def drag(t, start, end, seconds, hold=0, wait=True):
    """The steady hand (hand.py) presses on one place, holds, and drags to the other."""
    t.guest("python3 /tmp/hand.py " + " ".join(str(round(n)) for n in (*start, *end)) + f" {seconds} {hold}" + ("" if wait else " &"))


def reading(t, line, truth):
    """The volume or the brightness as the service has it, in percent."""
    if line == "volume":
        return float(t.guest(truth).split()[1]) * 100
    return float(t.guest("brightnessctl -m -c backlight").split(",")[3].rstrip("%"))


def sliders(t, v):
    share(t, "hand.py")
    shutil.copy(os.path.join(HERE, "../../mouse.py"), t.serve)
    t.guest(f"curl -s -o /tmp/mouse.py {t.share}/mouse.py")
    for line, truth, start in (("volume", VOLUME, "wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.2"), ("brightness", BRIGHT, "brightnessctl -q -c backlight set 20%")):
        t.guest(start)
        quick(t, False)
        t.guest("sleep 1")
        quick(t)
        time.sleep(1.5)
        out, name, here, there = {}, "wpctl get-volume" if line == "volume" else "the kernel", spots(t, line, 20), spots(t, line, 80)

        def go(truth=truth, out=out, here=here, there=there):
            story = Meanwhile(t, "truth", 4, truth, seconds=4)
            drag(t, here, there, 2.0)
            out["way"] = story.told()
        with sign(t, f"What {name} says", truth):
            t.step(f"{TITLE[v]}: the {line} follows the hand", "Only when the hand rests" if v == "old" else "All the way", go)
        # From the first change to the last one that the hand made: the time on the way, and how long it stood still in it.
        way = [at for at, _said in out["way"]][1:]
        steps, longest = len(way), max([b - a for a, b in zip(way, way[1:])], default=9999)
        M[v][f"{line} while dragging"] = (steps, longest)
        verdict(t, v, steps >= 8 and longest < 400, f"{line}: the knob is dragged for 2 s, and it follows all the way", f"{steps} steps, longest wait {longest} ms: {out['way'][:12]}")
        t.shot(f"{v}-{line}-80")
        got = reading(t, line, truth)
        M[v][f"{line} after the drag to 80"] = got
        verdict(t, v, abs(got - 80) <= 2, f"{line}: the hand ends at 80, and so does the knob", got)
        # Again, without the film's sign and watched by something light: asking a program again and again slows this PC down.
        t.guest(start + "; sleep 1")
        story = Meanwhile(t, "light", 4, "volume" if line == "volume" else t.guest("ls /sys/class/backlight/*/actual_brightness"), seconds=4)
        drag(t, here, there, 2.0)
        way = [at for at, _said in story.told() if at > 600]
        steps, longest = len(way), max([b - a for a, b in zip(way, way[1:])], default=9999)
        M[v][f"{line} while dragging, measured lightly"] = (steps, longest, (way or [0])[-1] - (way or [0])[0])
        verdict(t, v, steps >= 15 and longest < 300, f"{line}: the same, not slowed down by the measuring", f"{steps} steps in {(way or [0])[-1] - (way or [0])[0]} ms, longest wait {longest} ms")
        # A quick flick: an answer from before its end must not pull the knob back.
        if v == "new":
            t.guest(start + "; sleep 1")
            story = Meanwhile(t, "story", 3, f'q["{"vol" if line == "volume" else "bright"}"]["value"]', seconds=3)
            drag(t, here, there, .25)
            values = [value for _at, value in story.told()]
            M[v][f"{line}, a quick flick"] = values
            t.check(abs(values[0] - 20) <= 1 and abs(values[-1] - 80) <= 2 and values == sorted(values), f"{line}: a quick flick, and the knob stays where the hand left it", values)
        # A hand that rests on the knob for more than a second first (B23).
        t.guest(start.replace("0.2", "0.8").replace("20%", "80%"))
        time.sleep(1)
        drag(t, there, here, 1.0, hold=1.5)
        time.sleep(1.2)
        got = reading(t, line, truth)
        M[v][f"{line} held first"] = got
        verdict(t, v, abs(got - 20) <= 2, f"{line}: held for 1.5 s, then dragged from 80 to 20", got)
        quick(t, False)
    # The same in Mochi Settings: the opacity of the glass.
    shutil.copy(os.path.join(HERE, "../../drive_settings.py"), t.serve)
    t.guest(f"curl -s -o /tmp/drive_settings.py {t.share}/drive_settings.py; (setsid python3 /tmp/drive_settings.py /tmp/settings-answer.json glass > /tmp/drive.txt 2>&1 &); sleep 8")
    try:
        now = round(t.settings_say("value:Opacity")["value"])
        start, end = t.control(f"Opacity={now}"), t.control("Opacity=10")
        drag(t, start, end, 1.0, hold=1.5)
        time.sleep(1)
        got = round(t.settings_say("value:Opacity")["value"])
        M[v]["Settings, held first"] = (now, got)
        verdict(t, v, abs(got - 10) <= 2, "Mochi Settings: the opacity is held for 1.5 s, then dragged to 10", f"{now} -> {got}")
        t.settings_say("press:Restore defaults")
    finally:
        t.close_all()


def mutes(t, v):
    """The speaker and the microphone beside the sliders are buttons: off, and on again."""
    for name, line, device, key, off in (("sound", "Choose the volume device", "@DEFAULT_AUDIO_SINK@", "vol", "speaker-x"),
                                         ("microphone", "Choose the microphone device", "@DEFAULT_AUDIO_SOURCE@", "mic", "microphone-slash")):
        quick(t)
        spot = t.state()["at"]["quick"][0] + 40, t.where(line)[1]
        for want in (True, False):
            t.click(*spot, 1.2)
            real = "MUTED" in t.guest(f"wpctl get-volume {device}")
            verdict(t, v, real == want, f"{name}: a click on its picture switches it {'off' if want else 'on'}", f"muted: {real}")
            if v == "new":
                shown = t.state()["quick"][key]["icon"]
                t.check((shown == off) == want, f"{name}: and its picture shows that", shown)
            if key == "mic":
                verdict(t, v, t.has("Microphone muted") == want, "the top bar has a crossed-out microphone just as long as it is off")
    quick(t, False)


def keys(t, v):
    """The laptop's own brightness keys, with a screen that has a brightness and on a PC that has none."""
    lights = "cat /sys/class/leds/*numlock/brightness /sys/class/leds/*capslock/brightness 2>/dev/null | tr '\\n' ' '"
    laptop(t, "screen", "off")
    before = t.guest(lights)
    laptop(t, "key", "darker")
    laptop(t, "key", "brighter")
    time.sleep(1)
    after = t.guest(lights)
    verdict(t, v, before == after, "brightness keys on a PC without a screen to dim: no other light changes", f"{before} -> {after}")
    t.guest("for l in /sys/class/leds/*numlock /sys/class/leds/*capslock; do echo; done")
    laptop(t, "screen")
    t.guest("brightnessctl -q -c backlight set 50%; sleep 1")
    was = int(t.guest(BRIGHT))
    for _ in range(3):
        laptop(t, "key", "brighter")
        time.sleep(.3)
    now = int(t.guest(BRIGHT))
    verdict(t, v, now > was, "with one: the keys work", f"{was} -> {now}")


# ---------------------------------------------------------------- Night Light: the colours that reach the screen
def night(t, v):
    t.prefs('wallpaper="silver-forms", mode="light"')
    t.guest("mochi-shell-ctl close 2>/dev/null; sleep 2")

    def colour():
        w, h, px = pixels(t)
        area = range((h // 2 * w + 200) * 3, (h // 2 * w + 1000) * 3, 3)
        return [sum(px[i + c] for i in area) / len(area) for c in range(3)]

    def copied():
        """The same place in a picture that a program takes of the screen."""
        said = t.guest("grim -t ppm /tmp/night.ppm; python3 -c \"import sys; d=open('/tmp/night.ppm','rb').read(); w,h=map(int,d.split(b'\\n')[1].split()); "
                       "p=d[-w*h*3:]; a=range((h//2*w+200)*3,(h//2*w+1000)*3,3); print(*(sum(p[i+c] for i in a)/len(a) for c in range(3)))\"")
        return [float(x) for x in said.split()]
    plain, plain_copy = colour(), copied()
    quick(t)
    t.click(*t.where("Night Light"), .2)
    until(t, 'q["night"]["on"]', seconds=15)
    says = t.state()["quick"]["night"]
    t.shot(f"{v}-night-light")
    quick(t, False)
    warm, warm_copy = colour(), copied()
    ratio = [round(b / a, 3) for a, b in zip(plain, warm)]
    M[v]["night"] = ratio
    verdict(t, v, says["on"] and abs(ratio[0] - 1) < .02 and .82 < ratio[1] < .9 and .7 < ratio[2] < .78, "Night Light says it is on, and the screen's colours are warm (red, green, blue)", f"{says['subtitle']}: {ratio}")
    if v == "new":
        t.check(max(abs(a - b) for a, b in zip(plain_copy, warm_copy)) < 2, "a picture of the screen has the real colours", f"{plain_copy} {warm_copy}")
        t.guest("systemctl --user restart mochi-shell; sleep 5")
        t.check(t.state()["quick"]["night"]["on"], "the desktop starts anew: still on, still known")
        # Mochi Settings has the same switch.
        t.guest("python3 -c 'import sys; sys.path.insert(0, \"/usr/share/mochi/python\"); import gi; gi.require_version(\"Gtk\", \"4.0\"); from mochishell import services; services.set_night_light(False); "
                "import mochi_prefs as P; P.update(night_light=False)'")
        t.check(isinstance(until(t, 'not q["night"]["on"]'), (int, str)), "switched off in Mochi Settings: Quick Settings knows")
        back = [round(b / a, 3) for a, b in zip(plain, colour())]
        t.check(max(abs(r - 1) for r in back) < .02, "and the colours are as before", back)
        # A filter of one's own isn't touched.
        t.guest("mkdir -p ~/f; sed 's/0.853, 0.735/0.5, 0.5/' /usr/share/mochi/hypr/night.frag > ~/f/mine.frag; hyprctl eval 'hl.config({ decoration = { screen_shader = \"'$HOME'/f/mine.frag\" } })'")
        t.prefs("motion_speed=1.1")
        time.sleep(3)
        mine = json.loads(t.guest("hyprctl getoption decoration:screen_shader -j"))["str"]
        t.check(mine.endswith("mine.frag") and not t.state()["quick"]["night"]["on"], "a person's own colour filter stays, and isn't taken for Night Light", mine)
        t.guest("hyprctl eval 'hl.config({ decoration = { screen_shader = \"\" } })'")
        t.prefs("motion_speed=1.0")
    else:
        t.guest("systemctl --user stop mochi-night-light")
        t.prefs("night_light=False")


# ---------------------------------------------------------------- the dock's marks
def marks(t, v):
    def running():
        """{app: windows} as the dock says it."""
        out = {}
        for words in t.state()["docks"][0]:
            name, _, how = words.partition(" — ")
            if "running" in how:
                out[name] = next((int(p.split()[0]) for p in how.split(", ") if p.endswith("windows")), 1)
        return out

    def really():
        out = {}
        for c in t.clients():
            if c["mapped"] and c["title"] not in ("a menu", "a hint"):
                out[c["class"]] = out.get(c["class"], 0) + 1
        return out
    names = {"org.gnome.Nautilus": "Files", "org.gnome.Ptyxis": "Terminal", "org.gnome.TextEditor": "Text Editor", "old-program": "Old-program", "Old-program": "Old-program"}

    def same(what):
        time.sleep(1.2)
        dock, real = running(), {names.get(k, k): n for k, n in really().items()}
        verdict(t, v, {k.lower(): n for k, n in dock.items()} == {k.lower(): n for k, n in real.items()}, f"dock: {what}", f"dock {dock}, really {real}")
    same("nothing runs, no marks")
    t.key("meta_l-ret", 5)
    same("Terminal by Super + Enter")
    new_window(t, "nautilus --new-window")
    same("Files from a script")
    new_window(t, "env ADW_DEBUG_COLOR_SCHEME=prefer-light gnome-text-editor --new-window")
    new_window(t, "env ADW_DEBUG_COLOR_SCHEME=prefer-light gnome-text-editor --new-window")
    same("two windows of the text editor")
    t.key("meta_l-2", 1)
    same("on another workspace the marks stay")
    t.key("meta_l-1", 1)
    t.guest("pkill -9 nautilus; sleep 1")
    same("Files was killed")
    share(t, "x11_app.py")
    t.guest("[ -n \"$DISPLAY\" ] || export DISPLAY=:0; setsid python3 /tmp/x11_app.py 60 > /tmp/x11.txt 2>&1 &")
    time.sleep(6)
    seen(t, f"{v}: an old X11 program with one window, a menu and a hint, as Hyprland lists it", [(c["title"], c["class"], c["floating"], c["xwayland"]) for c in t.clients() if "rogram" in c["class"]])
    same("an old X11 program: its menu and its hint are no windows")
    t.guest("mochi-shell-ctl overview; sleep 2")
    t.shot(f"{v}-overview-x11")
    t.guest("mochi-shell-ctl overview; pkill -f x11_app; sleep 1")
    same("and gone")
    t.close_all()
    time.sleep(1)
    same("everything closed")
    # A question of the system is no app: here for a password. (The live user has none, and is never asked: it gets one.)
    t.guest(f"{SUDO} sh -c 'echo liveuser:mochi | chpasswd'; (setsid pkexec true > /dev/null 2>&1 &); sleep 5")
    asks = [c["class"] for c in t.clients()]
    dock = [words for words in t.state()["docks"][0] if "running" in words]
    verdict(t, v, asks and not dock, f"dock: a window that asks for the password ({', '.join(asks)}) gets no icon", dock)
    t.shot(f"{v}-password")
    t.key("esc", 1)
    t.close_all()
    t.guest("printf 'mochi\\n' | sudo -S passwd -d liveuser")


def every_app(t, v):
    """Every app of the launcher is started once. Does the dock mark that very app, and not something without a name?"""
    if v == "old":
        return
    apps = json.loads(t.guest("cd /usr/share/mochi/python; python3 -c 'import json, mochi_apps; print(json.dumps([(a[\"id\"], a[\"name\"]) for a in mochi_apps.installed()]))'"))
    seen(t, "new: apps in the launcher", len(apps))
    M[v]["apps"] = out = {}
    for aid, name in apps:
        before = {c["address"] for c in t.clients()}
        t.hook("launch:" + aid)
        window = t.wait_window(before, 25)
        if window is None:
            out[name] = "no window"
            continue
        time.sleep(1.5)
        new = [c for c in t.clients() if c["address"] not in before]
        marked = [words.partition(" — ")[0] for words in t.state()["docks"][0] if "running" in words]
        out[name] = {"class": [c["class"] for c in new], "marked": marked}
        for c in new:
            t.guest(f"hyprctl dispatch 'hl.dsp.window.close({{ window = \"address:{c['address']}\" }})'")
        time.sleep(1)
        for c in t.clients():
            if c["address"] not in before:
                t.guest(f"kill {int(c['pid'])}; sleep .5")
        with open(os.path.join(t.out, "truth.json"), "w") as fh:
            json.dump(M, fh, indent=1, default=str)
    # Some entries of the launcher open a page of another app: its icon is the right one.
    pages = {"org.mochi.Settings": "Mochi Settings", "org.gnome.Settings": "Settings"}
    wrong = {n: o for n, o in out.items() if o != "no window" and o["marked"] not in ([n], [pages.get(o["class"][0])])}
    t.check(not wrong, "every app that opened a window has its mark on its own icon", wrong or f"{sum(o != 'no window' for o in out.values())} apps")
    seen(t, "new: apps without a window of their own within 25 s", [n for n, o in out.items() if o == "no window"])


def between(t, v):
    """The icons grow and move apart: what does a click in the gap between two of them do?"""
    t.move(640, 300, .3)
    new_window(t)
    t.guest("mochi-shell-ctl minimise; sleep 1.5")
    s, key = t.state(), "org.gnome.Ptyxis"
    row = s["dock_spots"][0]
    x, size = next(k["at"] for k in row if k["key"] == key), row[1]["at"] - row[0]["at"] - s["prefs"]["dock_gap"]
    found = None
    for _ in range(14):
        t.move(x, 745, .3)
        time.sleep(.35)
        row = t.state()["dock_spots"][0]
        n = [k["key"] for k in row].index(key)
        ends, begins = row[n]["at"] + size * row[n]["scale"] / 2, row[n + 1]["at"] - size * row[n + 1]["scale"] / 2
        if ends + 1 < x < (ends + begins) / 2:
            found = round(begins - ends, 1)
            break
        x = round(ends + 2)
    t.shot(f"{v}-dock-gap")
    t.step(f"{TITLE[v]}: a click between two icons", "Nothing happens" if v == "old" else "It counts for the icon whose name is shown", lambda: t.click(x, 745, 2))
    after = [c["workspace"]["name"] for c in t.clients() if c["class"] == key]
    verdict(t, v, bool(found) and after == ["1"], "dock: a click in the gap beside the icon whose name is shown brings its window back", f"gap {found} px, window on {after}")
    t.close_all()


# ---------------------------------------------------------------- notifications
NOTES = (("org.gnome.TextEditor", "", "Text Editor", "Saved", "an app"), ("UPower", "battery-caution", "", "10% left", "battery-low"),
         ("cups", "printer", "", "Page 1 of 3", "printer"), ("NetworkManager", "network-wireless", "", "Connected to HomeNet", "wifi-high"),
         ("Bluetooth", "bluetooth", "", "Mochi Buds connected", "bluetooth"), ("Mochi", "computer", "", "AI Boost is on", "rocket-launch"),
         ("A script", "dialog-warning", "", "The disk is nearly full", "warning"), ("Another script", "", "", "No picture at all", "bell"),
         ("Photos", "file:///tmp/a%20picture.png", "", "One that is a file", "a picture.png"))


def notifications(t, v):
    t.guest("makoctl dismiss --all; grim -g '0,0 200x200' '/tmp/a picture.png'")
    t.hook("page:main")
    t.key("esc", 1)
    for app, icon, name, words, _tile in NOTES:
        t.guest(f"notify-send -a {shlex.quote(name or app)} {'-i ' + icon if icon else ''} {shlex.quote(words)} 'What it is about'")
    time.sleep(2)
    t.shot(f"{v}-notification-cards")
    t.guest("mochi-shell-ctl notifications; sleep 1.5")
    t.shot(f"{v}-notifications")
    if v == "new":
        found = t.state()["note_pictures"]
        for (app, _icon, _name, words, tile), got in zip(reversed(NOTES), found):
            t.check((tile == "an app" and "bell" not in got and "hand" not in got) or tile in got, f"a message of '{app}' ('{words}') has the picture of {tile}", got)
        t.check(len(found) >= len(NOTES) and all(found), "every message has one", found)
    t.guest("mochi-shell-ctl notifications; makoctl dismiss --all")


PARTS = (("Brightness keys", keys), ("Somebody else changes something", followed), ("On film", filmed), ("Brightness, seen", brightness_seen), ("Switches with the mouse", switches),
         ("Airplane mode", airplane), ("Bluetooth, locked", locked), ("Wi-Fi", wireless), ("Headphones", headphones), ("Sliders", sliders), ("Mute", mutes), ("Night Light", night),
         ("The dock's marks", marks), ("Between two icons", between), ("Notifications", notifications), ("Every app", every_app))


def ready(t):
    """The laptop, once for both halves."""
    t.share_port = int(t.share.rpartition(":")[2])
    share(t, "ask_shell.py")
    if getattr(t, "laptop", False):
        return
    t.laptop = True
    say(t, "handed over", "true " + shlex.quote(hand_over(t)))
    laptop(t, "screen")
    laptop(t, "battery", 64)
    laptop(t, "wifi", "/tmp/laptop/mac80211_hwsim.ko.xz")
    buds(t)
    t.guest(f"printf %s {shlex.quote(VPN)} > /tmp/Office.conf; nmcli con import type wireguard file /tmp/Office.conf; nmcli con modify Office connection.autoconnect no; nmcli con down Office; sleep 4")


def chosen(parts):
    """Those that run.json names ("parts": "Wi-Fi; Headphones"), or all of them."""
    with open(os.path.join(HERE, "run.json"), encoding="utf-8") as fh:
        only = [name.strip() for name in json.load(fh).get("parts", "").split(";") if name.strip()]
    return [(name, fn) for name, fn in parts if not only or name in only]


def half(t, v):
    ready(t)
    t.close_all()
    t.prefs('look_dark="custom", mode="dark", wallpaper="eclipse"')
    for name, fn in chosen(PARTS):
        part(t, f"{v}: {name}", lambda t, fn=fn: fn(t, v))
        with open(os.path.join(t.out, "truth.json"), "w") as fh:
            json.dump(M, fh, indent=1, default=str)
    said = t.guest("journalctl --user -b -u mochi-shell --no-pager -o cat | grep -E 'Traceback|Error|CRITICAL|Gtk-WARNING|mochi-shell: ' | sort | uniq -c | tail -12")
    verdict(t, v, not said, "nothing in the desktop's log", said)


def BEFORE(t):
    if os.environ.get("OVERLAY") != "false":
        half(t, "old")


def scene(t):
    half(t, "new")
