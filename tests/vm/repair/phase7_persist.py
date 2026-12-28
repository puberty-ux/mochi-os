"""Phase 7: whatever can be set is set in Mochi Settings. Is it all still there after a restart? On a Mochi that was installed on a disk, in a virtual laptop.

  Set        page by page, by the names of its controls; then the system itself is asked for everything (everything.py: Hyprland, NetworkManager, BlueZ …)
  Restart    from the session menu. All of it is asked again and compared; and two pictures of the screen are, too
  Reset      switched off and on while settings have just been changed: nothing may be broken, and what was chosen a moment before has to be there
  Safe       the safe session has the same look
  Defaults   "Restore defaults" on every page, and another restart: as on the first day"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE, os.path.join(HERE, "..", "laptop")]
from host import build_in  # noqa: E402
from phase0 import part, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase5_truth import share  # noqa: E402
from phase6_nvidia import again, reboot, root  # noqa: E402

INSTALLED = LAPTOP = True
ASK = "@"                       # a password belongs to it
# What a person might like, on every page that has something to choose: (what it is called in the plan, page, what is done there)
CHOICES = (
    ("Theme", "appearance", ("press:Mode: Dark", "press:Accent colour: Green", "press:Glass tint: Graphite", "press:Icons: Colour",
                             "flip:Keep my wallpaper when I change the look")),
    ("Glass", "glass", ("press:Glass style: Lens", "press:Everything", "slide:Border=30", "slide:Highlight=55", "slide:Reflection=10", "slide:Shadow=20", "slide:Blur, whole desktop=14",
                        "press:Top bar", "slide:Opacity=35", "press:Dock", "slide:Opacity=70", "slide:Corner radius=12")),
    ("Wallpaper", "wallpaper", ("press:Silver Forms", "press:Fit: Crop", "slide:Zoom=160", "slide:Left, right=30", "slide:Up, down=70", "slide:Dim=20", "slide:Blur=8",
                                "press:Lock screen: Its own", "press:Eclipse", "flip:Icons", "flip:Clock widget", "flip:System monitor widget")),
    ("Top bar", "topbar", ("press:Clock: 24", "flip:Show seconds", "press:Date: numbers", "press:Workspaces: Names", "type:Name of workspace 1=Work", "slide:Bar height=48",
                           "press:Show Weather", "press:Show System monitor")),
    ("Dock", "dock", ("press:Position: Left", "slide:Icon size=60", "slide:Space between icons=16", "slide:Magnification=80", "flip:Show which apps are running",
                      "flip:Show on every screen", "press:Remove Calendar from the dock")),
    ("Motion", "motion", ("slide:Speed=1.5", "slide:Strength=60", "press:Minimise: Genie", "flip:Menus and panels")),
    ("Notifications", "notifications", ("flip:Do Not Disturb", "flip:Tester")),
    ("Accessibility", "access", ("press:Text size: 125%", "press:Bigger pointer: Large")),
    ("Keyboard", "keyboard", ("open:Add a layout…", "press:Persian")),
    ("Graphics", "graphics", ("mark:Balanced", "pick:Mouse pointer=The desktop", "pick:Apps and panels=OpenGL")),
    ("Sound", "sound", ("slide:OUT: volume=35", "flip:OUT: sound on")),
    ("Power", "power", ("mark:Power saver", "pick:Switch the screen off=30 minutes", "pick:Sleep=2 hours")),
    ("Privacy", "privacy", (ASK + "flip:Firewall", ASK + "flip:Look for sign-in pages")),
    ("Updates", "updates", (ASK + "flip:Install updates by themselves", ASK + "flip:Look by itself")),
    ("Bluetooth", "bluetooth", ("flip:Bluetooth",)),
    ("Display", "display", ("pick:Resolution and refresh rate=SMALLER", "press:Scale: 125%", "press:Apply", "press:Keep", "flip:Night Light")),
)
# Where the answers to each of them are, in what `now` collects.
WHERE = {
    "Theme": ("mochi/mode", "mochi/look_", "mochi/custom", "mochi/keep_wallpaper", "mochi/icons", "mochi/icon_custom", "gnome/org/gnome/desktop/interface/color-scheme", "gnome/org/gnome/desktop/interface/gtk-theme",
              "gnome/org/gnome/desktop/interface/icon-theme", "gnome/org/gnome/desktop/interface/accent-color", "shell/look", "shell/dark", "shell/accent", "shell/icons", "files/.config/gtk"),
    "Glass": ("mochi/glass", "mochi/blur", "mochi/reduce_transparency", "shell/alpha", "shell/blur", "desktop/options/decoration", "files/.config/mochi/look.lua"),
    "Wallpaper": ("mochi/wallpaper", "mochi/lock_wallpaper", "mochi/pictures", "mochi/desktop_", "mochi/widgets", "shell/wallpapers", "files/.config/mochi/hyprlock.conf"),
    "Top bar": ("mochi/bar_", "mochi/workspace_names", "gnome/org/gnome/desktop/interface/clock", "shell/bar"),
    "Dock": ("mochi/dock_", "mochi/pinned", "shell/dock"),
    "Motion": ("mochi/motion_", "mochi/reduced_motion", "mochi/minimise_effect", "shell/motion", "desktop/options/animations", "gnome/org/gnome/desktop/interface/enable-animations"),
    "Notifications": ("quiet", "mochi/quiet_apps"),
    "Accessibility": ("mochi/high_contrast", "mochi/magnifier", "gnome/org/gnome/desktop/interface/text-scaling-factor", "gnome/org/gnome/desktop/interface/cursor-size", "desktop/options/cursor:zoom_factor"),
    "Keyboard": ("desktop/options/input", "desktop/keyboards", "files/.config/mochi/input.lua"),
    "Graphics": ("mochi/performance", "mochi/pointer", "mochi/drawing", "shell/performance", "desktop/options/cursor:no_hardware_cursors", "drawing"),
    "Sound": ("sound",),
    "Power": ("power", "mochi/screen_off", "mochi/sleep_after", "mochi/ask_again", "files/.config/mochi/hypridle.conf"),
    "Privacy": ("services/firewalld.service", "portal"),
    "Updates": ("services/dnf5-automatic.timer", "services/fwupd-refresh.timer"),
    "Bluetooth": ("bluetooth",),
    "Wi-Fi": ("radio",),
    "Display": ("desktop/screens", "mochi/night_light", "shell/night", "files/.config/mochi/monitors.lua"),
    "Time zone": ("time",),
    "Everything else": ("mochi", "shell", "desktop/layers", "files", "services", "language"),
}
RESTLESS = ("mochi/recent", "mochi/version", "desktop/layers")            # how wide the bar is depends on what it says


def flat(value, path=""):
    if isinstance(value, dict):
        out = {}
        for key, inside in value.items():
            out.update(flat(inside, f"{path}/{key}" if path else str(key)))
        return out
    return {path: value}


def now(t):
    """What everybody says at this moment. The desktop says what it shows, the system what is really so."""
    s = t.state()
    q = s["quick"]
    shell = {k: s[k] for k in ("look", "dark", "accent", "icons", "blur", "performance", "alpha", "motion", "wallpapers", "dock_at", "docks")}
    shell["bar"] = {k: s["bars"][0][k] for k in ("modules", "workspaces") if k in s["bars"][0]}
    shell["bar"]["modules"] = sorted({*shell["bar"]["modules"], *s["bars"][0].get("gone", ())})                 # on a small screen some step aside
    shell["bar"]["clock"] = "".join("9" if c.isdigit() else c for c in s["bars"][0]["clock"])            # how it is written, not what time it is
    shell["night"] = {k: v.get("on") for k, v in q.items() if isinstance(v, dict) and "night" in k}
    return flat({**json.loads(t.guest("python3 /tmp/everything.py", 90)), "shell": shell})


def answers(t, command):
    """A command for the Settings window, with the names that only this PC knows filled in."""
    names = t.settings_say("look:")["names"]
    if command == "press:Clock: 24":                         # its two buttons say what time it is now
        return "press:" + next(n for n in names if n.startswith("Clock: ") and not n.upper().endswith("M"))
    if command == "press:Date: numbers":
        return "press:" + next(n for n in names if n.startswith("Date: ") and "/" in n)
    if ":OUT: " in command:
        return command.replace("OUT", next(n for n in names if n.endswith(": volume")).removesuffix(": volume"), 1)
    return command


def give_password(t):
    """Only when somebody asks for it."""
    for _ in range(12):
        if any("polkit" in c["class"].lower() for c in t.clients()):
            t.pause(.6)
            t.type(t.word, .3)
            t.key("ret", 2)
            return True
        time.sleep(.4)
    return False


def smaller(t):
    """The next smaller resolution that this screen has, and that is still whole at 125%."""
    modes = json.loads(t.guest("hyprctl -j monitors"))[0]["availableModes"]
    sizes = sorted({tuple(int(n) for n in m.split("@")[0].split("x")) for m in modes}, reverse=True)
    print("screen sizes:", sizes[:12], flush=True)
    wide, high = next(s for s in sizes if s[0] <= 1280 and s[1] < 800 and not s[0] % 5 and not s[1] % 5)
    hz = round(float(next(m for m in modes if m.startswith(f"{wide}x{high}@")).split("@")[1].rstrip("Hz")))
    return f"{wide} × {high} at {hz} Hz"


def choose(t, name, page, commands):
    """One page, as a person goes through it. Returns what could not be done."""
    t.settings_say("page:" + page)
    time.sleep(1.6)
    failed = []
    for command in commands:
        asks, command = command.startswith(ASK), command.lstrip(ASK)
        if "SMALLER" in command:
            command = command.replace("SMALLER", smaller(t))
        try:
            command = answers(t, command)
            said = t.settings_say(command)
        except Exception as err:  # noqa: BLE001 - told in the report
            failed.append(f"{command}: {err!r}")
            continue
        if not said["ok"]:
            failed.append(command + (f" ({said['error']})" if said["error"] else ""))
        if asks:
            give_password(t)
        time.sleep(.45)
    t.shot("set-" + page)
    return failed


def under(paths, key):
    return any(key == p or key.startswith(p) for p in paths)


LOOK = "files/.config/mochi/look.lua"


def shown(a, b):
    """The difference, not the whole of a long list."""
    if isinstance(a, list) and isinstance(b, list):
        return {"no more": [x for x in a if x not in b], "new": [x for x in b if x not in a]}
    return a, b


def compare(t, before, after, when, only=None, but=()):
    """One check for each thing in the plan; whatever differs is written down."""
    keys = {k for k in {*before, *after} if before.get(k) != after.get(k) and not under((*RESTLESS, *but), k)}
    print(f"--- {when}: different are {sorted(keys)}", flush=True)
    done = set()
    for name, paths in WHERE.items():
        mine = {k for k in keys if under(paths, k)} - done
        done |= {k for k in {*before, *after} if under(paths, k)}
        if when.startswith("Restore defaults"):                      # Night Light is on a page without that button, and still on
            before, after = ({**d, LOOK: [ln for ln in d.get(LOOK, []) if "night.frag" not in ln]} for d in (before, after))
            mine = {k for k in mine if before.get(k) != after.get(k)}
        if only is None or name in only:
            t.check(not mine, f"{when}: {name}", {k: shown(before.get(k), after.get(k)) for k in sorted(mine)[:4]})
    rest = sorted(keys - done)
    if rest:
        seen(t, f"{when}: also different", {k: shown(before.get(k), after.get(k)) for k in rest[:12]})


def picture(t, name):
    """The screen with nothing open: (width, height, its pixels)."""
    t.move(t.size[0] * .6, t.size[1] * .55)
    time.sleep(2.5)
    t.shot(name)
    path = os.path.join(t.work, name + ".ppm")
    t.vm.q.shot(path, fmt="ppm")
    with open(path, "rb") as fh:
        _kind, size, _most, data = fh.read().split(b"\n", 3)
    return (*map(int, size.split()), data)


def unlike(a, b, bar):
    """Which part of the screen looks different, in percent; the bar with its clock, and the widgets that count, are left out."""
    if a[:2] != b[:2]:
        return 100.0
    w, h = a[:2]
    spots = other = 0
    for y in range(bar, h - 8, 8):
        for x in range(0, w * 7 // 10, 8):                       # the widgets are at the right
            i = (y * w + x) * 3
            spots += 1
            other += max(abs(a[2][i + c] - b[2][i + c]) for c in range(3)) > 20
    return round(100 * other / spots, 2)


def prepare(t):
    share(t, "everything.py")
    build_in(t)
    root(t, "timedatectl set-timezone Asia/Kabul")                       # as Settings > Date and time does it
    t.guest("mkdir -p ~/Pictures")
    t.starts = 1
    t.check(reboot(t), "the PC starts again, now with Wi-Fi and Bluetooth built in")
    share(t, "everything.py")
    print(t.guest("systemctl status pretend-radio pretend-buds --no-pager -n 6; nmcli dev; bluetoothctl list; ls /sys/class/power_supply"), flush=True)
    t.guest("for i in $(seq 15); do nmcli dev wifi list --rescan yes 2>/dev/null | grep -q HomeNet && break; sleep 2; done", 80)
    t.guest("notify-send -a Tester 'One message' 'so that this app is on the list'")
    t.first = now(t)
    said = t.guest("nmcli dev wifi connect HomeNet password 'correct horse' 2>&1 | tail -1", 90)
    t.check("success" in said, "a network is joined", said)


def set_all(t):
    failed = {}
    tour(t, "open_settings")(t, "appearance")

    def some(choices):
        for name, page, commands in choices:
            bad = choose(t, name, page, commands)
            if bad:
                failed[name] = bad
    t.step("72 settings on 16 pages", "The first five pages", lambda: some(CHOICES[:5]), fast=5)
    some(CHOICES[5:])
    t.check(not failed, f"{sum(len(c) for _n, _p, c in CHOICES)} settings on {len(CHOICES)} pages can be changed", failed)
    m = json.loads(t.guest("hyprctl -j monitors"))[0]
    t.size = (m["width"] / m["scale"], m["height"] / m["scale"])
    t.close_all()
    time.sleep(3)
    t.before = now(t)
    changed = {k for k in t.before if t.before[k] != t.first.get(k)}
    still = [name for name, paths in WHERE.items() if name in {c[0] for c in CHOICES} and not any(under(paths, k) for k in changed)]
    t.check(not still, "and each of these pages has changed the system", still)
    seen(t, "changed", sorted(changed))
    t.pic = picture(t, "before-restart")


def restart(t):
    """With the session menu, like a person."""
    def go():
        t.key("meta_l-shift-e", 2)
        t.shot("session-menu")
        t.press("Restart", 1.5)
        t.press("Restart", .5)
        time.sleep(12)
        t.check(again(t), "Restart in the session menu: the PC starts again, and logs in")
        time.sleep(4)
    t.step("Restart", "The same desktop comes back: its look, the bar, the dock on the left, bigger letters", go, fast=10)
    share(t, "everything.py")
    t.guest("for i in $(seq 30); do nmcli -g GENERAL.STATE dev show 2>/dev/null | grep -q '^100' && break; sleep 1; done; sleep 4", 60)
    after = now(t)
    # Who draws the apps and the pointer is chosen for the next start: now it has to be so.
    own_pointer = after.get("desktop/options/cursor:no_hardware_cursors/int")
    t.check("GSK_RENDERER=gl" in after["drawing"] and own_pointer == 1, "what was chosen for the next start counts now: OpenGL, and the desktop draws the pointer", (after["drawing"], own_pointer))
    compare(t, t.before, after, "after a restart", but=("drawing", "desktop/options/cursor:no_hardware_cursors"))
    t.before = after
    pic = picture(t, "after-restart")
    away = unlike(t.pic, pic, 80)
    t.check(away < 1, "after a restart: the desktop looks the same, to the pixel", f"{away}% different")


def reset(t):
    """The reset button, two seconds after a change; and once more in the middle of many."""
    tour(t, "open_settings")(t, "appearance")
    for page, *commands in (("appearance", "press:Soft Silver"), ("wallpaper", "press:Drift, silver", "press:Change by itself: Daily"),
                            ("dock", "press:Position: Right", "flip:Hide the dock"), ("topbar", "press:Workspaces: Dots"), ("access", "flip:High contrast"), ("keyboard", "open:Add a layout…", "press:Dari")):
        bad = choose(t, page, page, commands)
        t.check(not bad, f"{page}: changed once more", bad)
    time.sleep(2)
    wanted = now(t)
    t.check(again(t, hard=True), "switched off two seconds after a change: the PC starts and logs in")
    share(t, "everything.py")
    after = now(t)
    odd = {k: (t.before.get(k), wanted[k], after.get(k)) for k in wanted if k.startswith("mochi/") and not under(RESTLESS, k) and after.get(k) not in (t.before.get(k), wanted[k])}
    t.check(not odd, "after the reset button: every setting is there, as it was or as it was just chosen", odd)
    lost = sorted(k for k in wanted if k.startswith("mochi/") and not under(RESTLESS, k) and after.get(k) != wanted[k])
    t.check(not lost, "nothing that was changed until two seconds before the reset button is gone", lost)
    compare(t, t.before, after, "after the reset button", ("Motion", "Display", "Notifications", "Bluetooth", "Sound", "Power", "Privacy", "Updates", "Time zone"))
    t.guest("cat > /tmp/many.py <<'PY'\nimport sys, time\nsys.path.insert(0, '/usr/share/mochi/python')\nimport mochi_prefs as P\nfor i in range(100000):\n    P.update(dock_size=40 + i % 30)\n    time.sleep(.01)\nPY\n"
            "systemd-run --user --collect --quiet python3 /tmp/many.py; sleep 4")
    t.check(again(t, hard=True), "switched off in the middle of a hundred changes a second: the PC starts and logs in")
    share(t, "everything.py")
    after = now(t)
    t.check("mochi/broken" not in after and after.get("mochi/look_light") == "silver", "and the settings are whole", after.get("mochi/broken") or after.get("mochi/look_light"))
    seen(t, "files left behind", t.guest("ls -la ~/.config/mochi | grep -v -E ' (shell.json|look.lua|input.lua|monitors.lua|.*conf|.*ini|[.]lock|[.]+)$'"))


def safe(t):
    """The same person in the safe session."""
    wanted = t.state()
    root(t, "sed -i 's/mochi.session=hyprland/mochi.session=safe/' /boot/loader/entries/*.conf; sync")
    t.guest("(sleep 1; systemctl reboot) > /dev/null 2>&1 &")
    time.sleep(15)
    t.starts += 1
    size, t.size = t.size, (1280, 800)
    ok = t.log_in()
    t.helper()
    time.sleep(3)
    s = t.state()
    t.check(ok and "labwc" in t.guest("pgrep -a labwc"), "the safe session starts, too")
    t.shot("safe-session")
    same = {k: (wanted[k], s[k]) for k in ("look", "dark", "accent", "icons", "wallpapers") if wanted[k] != s[k]}
    t.check(not same, "and it has the same look and wallpaper", same)
    t.check(s["prefs"] == wanted["prefs"], "and the same settings", {k: (v, s["prefs"].get(k)) for k, v in wanted["prefs"].items() if v != s["prefs"].get(k)})
    root(t, "sed -i 's/mochi.session=safe/mochi.session=hyprland/' /boot/loader/entries/*.conf; sync")
    ok = reboot(t)
    t.size = size
    t.check(ok, "and back in the full desktop")
    share(t, "everything.py")


def defaults(t):
    """Every page's own button."""
    tour(t, "open_settings")(t, "appearance")
    pages = ("appearance", "glass", "wallpaper", "icons", "topbar", "dock", "motion", "access", "graphics")
    for page in pages:
        t.settings_say("page:" + page)
        time.sleep(1.4)
        said = t.settings_say("press:Restore defaults")
        if not said["ok"]:                       # the button is only there when there is something to restore
            seen(t, f"nothing to restore on {page}", said["error"])
        time.sleep(1)
    t.close_all()
    t.check(reboot(t), "Restore defaults on every page, and a restart")
    share(t, "everything.py")
    after = now(t)
    # The apps in the dock have a button of their own ("Mochi's apps").
    compare(t, t.first, after, "Restore defaults, as on the first day", ("Theme", "Glass", "Wallpaper", "Top bar", "Dock", "Motion", "Accessibility", "Graphics"),
            # Night Light has its own switch; the screen is still the small one that was chosen, so the bar has less room.
            but=("mochi/pinned", "shell/docks", "shell/dock_at", "desktop/options/decoration:screen_shader", "shell/bar/clock", "shell/bar/modules"))
    t.shot("defaults-again")


def scene(t):
    part(t, "Before", prepare)
    part(t, "Set everything", set_all)
    part(t, "Restart", restart)
    part(t, "Reset button", reset)
    part(t, "Safe session", safe)
    part(t, "Defaults", defaults)
