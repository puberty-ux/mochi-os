"""Phase 5: the icons that move, before and after, in a virtual laptop.

With "overlay" in run.json the first half runs on the ISO as it is, the second with this checkout's files, in the same
virtual PC. Every switch is clicked with the mouse and filmed four times slower than it is; the pictures of each icon are
counted. Then: what it costs, that nothing goes on afterwards, Reduce motion, the switch in Mochi Settings, the four modes.
"SEEN" lines are measurements, "PASS" lines what has to be true of the new desktop."""
import json
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import part, seen, share, usage  # noqa: E402
from phase4_windows import keep  # noqa: E402
from phase5_truth import Meanwhile, appears, awake, cable, chosen, laptop, quick, ready, until  # noqa: E402

LAPTOP = True
M = {"old": {}, "new": {}}
TITLE = {"old": "Before", "new": "After"}
LOOKS = 'look_dark="custom", mode="dark", wallpaper="eclipse", motion_speed=1.0, motion_strength=100, motion_parts={}, reduced_motion=False, performance="auto"'
TILES = (("wifi", "Wi-Fi is", 2), ("bt", "Bluetooth is", 2), ("night", "Night Light is", 2), ("dnd", "Do Not Disturb is", 2), ("profile", "Power mode is", 3),
         ("air", "Airplane mode is", 2), ("dark", "Dark style is", 2), ("boost", "AI Boost is", 2), ("vpn", "VPN is", 2))
SAYS = {"old": "The picture stays, or another one is there at once", "new": "Slowed down while filming"}


def cut_out(path, x, y, size):
    """One place of a film, picture by picture, in grey."""
    raw = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", path, "-vf", f"crop={size}:{size}:{round(x - size / 2)}:{round(y - size / 2)}",
                          "-f", "rawvideo", "-pix_fmt", "gray", "-"], capture_output=True, check=False).stdout
    return [raw[i:i + size * size] for i in range(0, len(raw), size * size)]


def changes(path, x, y, size=24):
    """How often the picture of an icon changes, also when only a faint part of it does. For the top bar: its colours stay."""
    frames, last, count = cut_out(path, x, y, size), None, 0
    for frame in frames:
        if last is None or sum(abs(a - b) > 24 for a, b in zip(frame, last)) > 3:
            count, last = count + 1, frame
    return count - 1


def shapes(path, x, y, size=26):
    """How many different shapes an icon has in a film. Only the shape counts: a switch also changes its colours, gliding."""
    known = []
    for frame in cut_out(path, x, y, size):
        ground = sorted(frame[:size] + frame[-size:])[size]                  # the rows above and below the icon
        far = max(abs(p - ground) for p in frame)
        if far < 60:
            continue                                                         # the colours pass each other
        shape = [abs(p - ground) * 2 > far for p in frame]
        if all(sum(a != b for a, b in zip(shape, other)) > 2 for other in known):
            known.append(shape)
    return len(known)


def pictures(t, name, x, y, size=26):
    return shapes(os.path.join(t.out, f"frames-{name}.mkv"), x, y, size)


def hidden(t, name, x, y, size=16):
    """The longest time that something written can't be read in a film, in ms (it is made four times slower, with 12 pictures a second)."""
    longest = now = 0
    for frame in cut_out(os.path.join(t.out, f"frames-{name}.mkv"), x, y, size):
        now = now + 1 if max(frame) - min(frame) < 70 else 0
        longest = max(longest, now)
    return round(longest * 1000 / 48)


def icon_of(t, key, x, y):
    """Where the icon of a switch is, from the middle of the switch: the panel says how wide it is."""
    inner = t.state()["at"]["quick"][2] - 26
    wide = inner if key == "vpn" else (inner - 8) / 2
    return x - wide / 2 + 14 + 10, y - 42 + 12 + 10


def tiles(t, v):
    """One switch after the other, on and off."""
    t.prefs(LOOKS)
    laptop(t, "battery", 100, "full")            # the old panel is as wide as the battery's words are long
    t.guest("nmcli radio wifi on; bluetoothctl power on; makoctl mode -r do-not-disturb")
    time.sleep(3)
    for key, name, clicks in TILES:
        one_tile(t, v, key, name, clicks)
    t.shot(f"{v}-tiles")
    quick(t, False)


def one_tile(t, v, key, name, clicks):
    quick(t)
    x, y = t.where(name)
    spot = icon_of(t, key, x, y)
    others = {name: icon_of(t, key, *t.where(name)) for key, name, _clicks in TILES[:4]} if key == "dark" else {}

    def go():
        t.move(x + 30, y + 14, .35)
        for _ in range(clicks):
            was = t.state()["quick"][key]
            t.button(True)
            time.sleep(.06)
            t.button(False)
            until(t, f'q["{key}"]["on"] is {not was["on"]} or q["{key}"]["subtitle"] not in ({was["subtitle"]!r}, "Working…")', seconds=14)
            t.pause(1.25)
    keep(t, f"{v}-{key}")
    t.step(f"{TITLE.get(v, 'With OpenGL')}: {name[:-3]}", SAYS.get(v, SAYS["new"]), go, slow=True)
    different = pictures(t, f"{v}-{key}", *spot)
    M.setdefault(v, {}).setdefault("tiles", {})[key] = {"at": spot, "different": different}
    if key == "dark":                        # the names of four other switches, while all colours around them glide (B59)
        names = {name[:-3]: hidden(t, f"{v}-{key}", at[0] + 6, at[1] + 24) for name, at in others.items()}
        M[v]["names hidden, ms"] = names
        if v == "old":
            seen(t, "old: dark and light change places, and the names of the switches can't be read for ms", names)
        else:
            t.check(max(names.values()) < 150, "dark and light change places: the names of the switches are gone only for a blink", names)
    if v == "old":
        seen(t, f"old: {name[:-3]}: different shapes in {clicks} clicks", different)
    else:
        # (Before, it was 1 to 3. How many a film catches depends on how busy the virtual PC is.)
        t.check(different >= 6, f"{'With OpenGL: ' if v == 'gl' else ''}{name[:-3]}: its picture moves", f"{different} different shapes in {clicks} clicks")


def opengl(t, v):
    """The same with the way of drawing that the owner's PC uses. (Here the processor computes OpenGL, too.)"""
    if v == "old":
        return
    before = t.guest("systemctl --user show-environment | grep '^GSK_RENDERER=' | cut -d= -f2")
    t.guest("systemctl --user set-environment GSK_RENDERER=gl; systemctl --user restart mochi-shell; sleep 7")
    try:
        with_gl = t.guest("tr '\\0' '\\n' < /proc/$(systemctl --user show -p MainPID --value mochi-shell)/environ | grep GSK_RENDERER; "
                          "grep -c 'libGLES\\|libEGL\\|libgallium' /proc/$(systemctl --user show -p MainPID --value mochi-shell)/maps")
        t.check("=gl" in with_gl and not with_gl.endswith("\n0"), "the desktop draws with OpenGL now", with_gl)
        for key, name, clicks in (("air", "Airplane mode is", 2), ("dnd", "Do Not Disturb is", 2), ("night", "Night Light is", 2)):
            one_tile(t, "gl", key, name, clicks)
    finally:
        t.guest(f"systemctl --user {'set-environment GSK_RENDERER=' + before if before else 'unset-environment GSK_RENDERER'}; systemctl --user restart mochi-shell; sleep 6")


def bar(t, v):
    """The icons in the top bar, moved by what happens and not by a click."""
    t.prefs(LOOKS)
    laptop(t, "battery", 100, "full")
    time.sleep(3)
    M[v]["bell"], M[v]["battery"] = t.where(t.state()["bars"][0]["bell"]["text"]), t.where("Battery: 100%")
    t.move(700, 500, .3)

    def ring():
        t.pause(.3)
        for n in range(2):
            t.guest(f"notify-send -a Test 'Message {n + 1}' 'Something happened'")
            t.pause(1.9)
    keep(t, v + "-bell")
    t.step(f"{TITLE[v]}: a message arrives", "Only its number changes" if v == "old" else "The bell rings", ring, slow=True)
    t.guest("makoctl dismiss --all")

    def charge():
        for state in ((64,), (30,), (7,), (7, "charging"), (64, "charging")):
            laptop(t, "battery", *state)
            until(t, f'"{state[0]}%" in bar["battery"]["text"] and (" charging" in bar["battery"]["text"]) is {len(state) > 1}', seconds=40)
            t.pause(1.0)
    story = Meanwhile(t, "story", 55, '[icons.get("battery", {}).get("icon"), icons.get("battery", {}).get("moves"), bar["battery"]["text"].split(" (")[0]]', seconds=55)
    keep(t, v + "-battery")
    t.step(f"{TITLE[v]}: the battery", "100, 64, 30 and 7 percent, then the charger", charge, slow=True)
    told = [row for _at, row in story.told()]
    if v == "new":
        names = [icon for n, (icon, _moves, _text) in enumerate(told) if not n or told[n - 1][0] != icon]
        t.check(names == ["battery-full", "battery-high", "battery-low", "battery-warning", "battery-charging"], "top bar: the battery's pictures, 100, 64, 30, 7 percent, then the charger", names)
        t.check(sum(moves is True for _icon, moves, _text in told) >= 4 and told[-1][1] is False, "each of them comes with a movement, and it rests afterwards", told)

    def sound():
        for value in ("0.8", "0.3", "0"):
            t.guest(f"wpctl set-volume @DEFAULT_AUDIO_SINK@ {value}")
            t.pause(.9)
        t.guest("wpctl set-volume @DEFAULT_AUDIO_SINK@ 0.6")
        t.pause(.9)
        for mute in (1, 0):
            t.guest(f"wpctl set-mute @DEFAULT_AUDIO_SINK@ {mute}")
            t.pause(.9)
    M[v]["sound"] = speaker = t.where(t.state()["bars"][0]["sound"]["text"])
    keep(t, v + "-sound")
    t.step(f"{TITLE[v]}: the sound", "80, 30, 0 and 60 percent, muted and not", sound, slow=True)
    for name, (x, y) in (("bell", M[v]["bell"]), ("sound", speaker)):
        different = changes(os.path.join(t.out, f"frames-{v}-{name}.mkv"), x, y)
        M[v][name + " changes"] = different
        if v == "new":
            t.check(different > 15, f"top bar: the {name} moves", f"its picture changes {different} times")
        else:
            seen(t, f"old: top bar: how often the picture of the {name} changes", different)


# Without Night Light and Dark style: they change the whole screen, and before Night Light did nothing at all here.
CYCLE = ("h() { gdbus call --session --dest org.mochi.Shell --object-path /org/mochi/Shell --method org.gtk.Actions.Activate test \"[<'$1'>]\" '{}' > /dev/null; }; "
         "for i in $(seq %d); do for k in dnd air profile dnd; do h click:$k; sleep .45; done; done")


def costs(t, v):
    """Eight switches in four seconds, again and again; then nothing; then a network that never answers."""
    balanced = LOOKS.replace('performance="auto"', 'performance="balanced"')
    t.prefs(balanced)
    share(t, "fps_probe.py")
    out = M[v].setdefault("costs", {})

    def during(name, seconds, start):
        a, began = usage(t), time.time()
        t.guest(f"rm -f /tmp/fps.json; GSK_RENDERER=cairo python3 /tmp/fps_probe.py {seconds - 2} > /tmp/fps.json 2>/dev/null &")
        if start:
            t.guest(start + " &")
        time.sleep(max(0, seconds - (time.time() - began)))
        b, took = usage(t), time.time() - began
        f = json.loads(t.guest("cat /tmp/fps.json") or "{}")
        out[name] = {n: round((b[n][0] - a[n][0]) / took, 1) for n in ("Hyprland", "mochi-shell")} | {k: round(f.get(k) or 0, 1) for k in ("fps", "p95_ms", "worst_ms")}
        seen(t, f"{v}: {name}: percent of a core, and how smooth", out[name])
    quick(t)
    time.sleep(2)
    during("the panel is open, nothing happens", 14, "")
    for n in range(2):
        during(f"switches all the time, {n + 1}", 14, "sh -c '" + (CYCLE % 7).replace("'", "'\\''") + "'")
        t.guest("sleep 3")
    t.guest("nmcli radio wifi on; bluetoothctl power on; makoctl mode -r do-not-disturb; systemctl --user stop mochi-night-light 2>/dev/null; sleep 2")
    t.prefs(balanced + ", night_light=False")
    time.sleep(3)
    during("the panel is open again, nothing happens", 14, "")
    quick(t, False)
    if v == "new":
        cable(t, False)
        laptop(t, "router", "HomeNet", "off")
        t.guest("nmcli con delete HomeNet 2>/dev/null; nmcli con add type wifi ifname wlan0 con-name HomeNet ssid HomeNet wifi.hidden yes wifi-sec.key-mgmt wpa-psk wifi-sec.psk 'correct horse' > /dev/null; "
                "(nmcli con up HomeNet > /dev/null 2>&1 &); sleep 3")
        busy = t.state()["bars"][0]["icons"]["network"]
        t.check(busy["busy"], "a network that doesn't answer: the arcs go round", busy)
        during("a network is being joined, the panel is closed", 10, "")
        t.guest("nmcli con down HomeNet 2>/dev/null; nmcli con delete HomeNet; sleep 2")
        laptop(t, "router", "HomeNet", "on")
        cable(t, True)
        rest = out["the panel is open again, nothing happens"]
        t.check(rest["mochi-shell"] < 1.5, "afterwards the shell rests", rest)


def grows(t, v):
    """Memory: 60 rounds of switching, twice. What stays behind?"""
    t.prefs(LOOKS)
    quick(t)
    found = []
    for _ in range(3):
        time.sleep(4)
        found.append(round(usage(t)["mochi-shell"][1] / 1024, 1))
        if len(found) < 3:
            t.guest("for i in $(seq 60); do makoctl mode -a do-not-disturb > /dev/null; sleep .3; makoctl mode -r do-not-disturb > /dev/null; sleep .3; done", timeout=85)
    quick(t, False)
    M[v]["memory"] = found
    if v == "new":
        t.check(found[2] - found[1] < 1.5, "120 changes of an icon more: the shell's memory stays", f"{found} MiB")
    else:
        seen(t, "old: the shell's memory over 120 changes, MiB", found)


def settings(t):
    """The window of Mochi Settings, as soon as it is there. (A window that comes closes an open panel.)"""
    for _ in range(80):
        win = next((c for c in t.clients() if c["class"] == "org.mochi.Settings"), None)
        if win:
            return win
        time.sleep(.5)
    raise RuntimeError("Mochi Settings never came: " + t.guest("tail -3 /tmp/drive.txt"))


def still(t, v):
    """Reduce motion, the switch for icons, and the four modes."""
    if v == "old":
        return
    t.guest("(MOCHI_DRIVE=1 setsid python3 /tmp/drive_settings.py /tmp/settings-answer.json motion > /tmp/drive.txt 2>&1 &); sleep 3")
    settings(t)
    time.sleep(3)

    def one(name, changes, moves, by=None):
        t.prefs(LOOKS)
        if by:
            by()
        elif changes:
            t.prefs(changes)
        time.sleep(1.5)
        t.guest("makoctl mode -r do-not-disturb; sleep 1")
        quick(t)
        took = awake(t)
        if M["old"]:                     # the last version's AI Boost was here before, in the same virtual PC, and that is still felt (B58)
            seen(t, f"{name}: ms until Hyprland answers", took)
        else:
            t.check(took < 1500, f"{name}: Hyprland answers at once", f"{took} ms")
        x, y = t.where("Do Not Disturb is")
        spot = icon_of(t, "dnd", x, y)

        def go():
            t.click(x + 30, y + 14, 1.6)
            t.click(x + 30, y + 14, 1.6)
        # Not with step(slow=True): that would change the settings under test.
        keep(t, "new-" + name.replace(" ", "-"))
        t.step(name, "Do Not Disturb, on and off, at real speed", go)
        different = pictures(t, "new-" + name.replace(" ", "-"), *spot)
        M[v].setdefault("still", {})[name] = different
        t.check((different > 3) == moves, f"{name}: the bell on the switch {'moves' if moves else 'is there at once'}", f"{different} different shapes")
        quick(t, False)

    def flip():
        t.guest(f"hyprctl dispatch 'hl.dsp.focus({{ window = \"address:{settings(t)['address']}\" }})'")
        time.sleep(1)
        t.set("Icons")
        t.shot("settings-motion-icons")
        t.check(t.state()["prefs"]["motion_parts"].get("icons") is False, "Mochi Settings: a click on the switch 'Icons'", t.state()["prefs"]["motion_parts"])
    one("As usual", "", True)
    one("Icons switched off in Settings", "", False, flip)
    one("Reduce motion", "reduced_motion=True", False)
    for mode in ("premium", "balanced", "low", "solid"):
        one(f"{mode.capitalize()} mode", f'performance="{mode}"', True)
    t.prefs(LOOKS)
    t.close_all()


def everything(t, v):
    """All of them at real speed, one after the other: what a person sees."""
    t.prefs(LOOKS)
    t.close_all()
    time.sleep(2)

    def go():
        t.key("meta_l-s", 1.2)
        appears(t, "Wi-Fi is", 6)
        for key, name, _clicks in TILES:
            t.click(*t.where(name), 1.1)
        for key, name, _clicks in TILES:
            if key not in ("profile",):
                t.click(*t.where(name), .9)
        t.key("esc", .8)
    t.step(f"{TITLE[v]}: every switch, at real speed", "In a virtual PC, whose processor has to draw everything", go)
    t.guest("nmcli radio wifi on; bluetoothctl power on; makoctl mode -r do-not-disturb")


PARTS = (("The switches", tiles), ("The top bar", bar), ("Everything once", everything), ("What it costs", costs), ("Memory", grows), ("When nothing may move", still), ("With OpenGL", opengl))


def half(t, v):
    ready(t)
    t.close_all()
    subprocess.run(["cp", os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../drive_settings.py"), t.serve], check=True)
    t.guest(f"curl -s -o /tmp/drive_settings.py {t.share}/drive_settings.py")
    for name, fn in chosen(PARTS):
        part(t, f"{v}: {name}", lambda t, fn=fn: fn(t, v))
        with open(os.path.join(t.out, "icons.json"), "w") as fh:
            json.dump(M, fh, indent=1, default=str)
    said = t.guest("journalctl --user -b -u mochi-shell --no-pager -o cat | grep -E 'Traceback|Error|CRITICAL|Gtk-WARNING|mochi-shell: ' | sort | uniq -c | tail -12")
    if v == "new":
        t.check(not said, "nothing in the desktop's log", said)
    else:
        seen(t, "old: the desktop's log", said)


def BEFORE(t):
    if os.environ.get("OVERLAY") != "false":
        half(t, "old")


def scene(t):
    half(t, "new")
