"""Scene: the new desktop on real Hyprland, part by part, with pictures and checks."""
import json
import time


def look(t, name, wait=1.0):
    time.sleep(wait)
    t.shot(name)


def popup(t, key):
    return t.state()["popups"][key]


def act(t, name):
    t.guest("mochi-shell-ctl " + name)


def gone(t, key, seconds=6):
    """Wait until a panel is closed; how long that took, or None."""
    began = time.time()
    while time.time() - began < seconds:
        if not popup(t, key):
            return round(time.time() - began, 1)
        time.sleep(.2)
    return None


def escape_closes(t, name, key):
    t.key("esc", .3)
    took = gone(t, key)
    t.check(took is not None, f"{name}: Escape closes it", f"seen after {took} s")


APP_VIEW = """python3 - <<'PY' 2>/dev/null
import gi
gi.require_version("Gtk", "4.0")
from gi.repository import Gdk, Gtk
Gtk.init()
theme = Gtk.IconTheme.get_for_display(Gdk.Display.get_default())
print(theme.get_theme_name(), theme.lookup_icon("user-desktop", None, 64, 1, Gtk.TextDirection.LTR, 0).get_file().get_path())
PY"""


VIDEO = """python3 - "$(ls -t ~/Videos/Recordings/*.mp4 | head -1)" <<'PY' 2>&1
import sys
import gi
gi.require_version("Gst", "1.0")
gi.require_version("GstPbutils", "1.0")
from gi.repository import Gst, GstPbutils
Gst.init(None)
info = GstPbutils.Discoverer.new(10 * Gst.SECOND).discover_uri(Gst.filename_to_uri(sys.argv[1]))
picture = info.get_video_streams()[0]
print(round(info.get_duration() / Gst.SECOND, 1), "seconds,", picture.get_width(), "x", picture.get_height())
PY"""


def panels(t):
    """What went wrong on Hyprland before: tooltips took the keyboard, clicks elsewhere did nothing."""
    first = t.state()["dock_spots"][0]
    t.move(500, 420)                                      # over an app in the launcher: its tooltip appears
    act(t, "launcher")
    look(t, "launcher-tooltip", 2.5)
    t.type("calc", .8)
    t.check(t.state()["launcher"]["query"] == "calc", "launcher: typing works with the pointer on an app", t.state()["launcher"])
    escape_closes(t, "launcher with the pointer on an app", "launcher")
    act(t, "launcher")
    time.sleep(1.5)
    t.click(500, 420, 1.5, "right")
    look(t, "launcher-menu", .3)
    t.key("esc", 1)
    t.check(popup(t, "launcher"), "launcher: Escape in an app's menu closes only the menu")
    t.type("cal", .8)
    t.check(t.state()["launcher"]["query"] == "cal", "launcher: and typing goes on", t.state()["launcher"])
    escape_closes(t, "launcher after a menu", "launcher")
    t.key("meta_l-ret", 2.5)
    for name, key, x, y in (("launcher", "launcher", 1100, 500), ("quick-settings", "quick", 300, 500)):
        act(t, name)
        time.sleep(1.5)
        t.click(x, y, .5)
        t.check(gone(t, key) is not None, f"{name}: a click elsewhere closes it, also over a window")
    t.close_all()
    act(t, "launcher")
    time.sleep(2.5)
    ticks = "awk '{print $14 + $15}' /proc/$(systemctl --user show -p MainPID --value mochi-shell)/stat"
    a = int(t.guest(ticks))
    time.sleep(5)
    b = int(t.guest(ticks))
    t.check(b - a < 40, "an open panel costs almost nothing", f"{(b - a) / 5:.0f}% of one processor core")
    t.key("esc", 1)
    t.check(len(first) == len(t.state()["dock_spots"][0]), "the dock is as before")


def at_rest(t):
    """Nobody touches anything for a while: the PC may sleep. (Sound was once looked up six times a second, all day.)"""
    ticks = ("for n in mochi-shell Hyprland pipewire wireplumber mako; do p=$(pgrep -f \"(^|/)$n( |$)\" | head -1); "
             "echo $n $(awk '{print $14 + $15}' /proc/$p/stat); done")
    time.sleep(8)
    a = dict(line.split() for line in t.guest(ticks).splitlines() if len(line.split()) == 2)
    time.sleep(30)
    b = dict(line.split() for line in t.guest(ticks).splitlines() if len(line.split()) == 2)
    used = {n: round((int(b[n]) - int(a[n])) / 30, 2) for n in a if n in b}       # 100 ticks a second: percent of a core
    t.check("mochi-shell" in used and all(v <= 1.5 for v in used.values()), "at rest the desktop needs next to nothing (percent of one core)", used)


def session_menu(t):
    """Shut down by mouse: the question, its Cancel, and the glass around the buttons."""
    act(t, "session")
    time.sleep(1.5)
    t.press("Shut down", 1.5)
    look(t, "session-question", .3)
    x, y = t.where("Cancel")
    t.click(x, y + 26, 1)
    t.check(popup(t, "session"), "a click on a panel's lower edge stays in the panel")
    t.click(x, y + 8, 1.5)
    t.check(popup(t, "session") and t.has("Restart"), "Shut down: Cancel, clicked on its lower half, goes back")
    escape_closes(t, "session", "session")


def recording(t):
    """Started in a terminal: the red light has to show it all the same."""
    light = lambda: t.state()["bars"][0]["recording"]
    t.guest("mochi-record start")
    end = time.time() + 8
    while not light() and time.time() < end:
        time.sleep(.5)
    t.check(light(), "recording: the red light in the top bar comes on")
    look(t, "recording", .5)
    t.press("Recording the screen", 4)                    # it is also the stop button
    end = time.time() + 15
    while light() and time.time() < end:
        time.sleep(.5)
    t.check(not light() and t.guest("mochi-record status") == "idle", "a click on the red light stops the recording")
    film = t.guest(VIDEO)
    t.check(film.endswith("1280 x 800") and float(film.split()[0]) > 2, "the recording is a video of the whole screen", film)


def movement(t):
    """Settings' speed, parts and Reduce motion reach Hyprland itself."""
    def now():
        leaves = {a["name"]: a for a in json.loads(t.guest("hyprctl animations -j"))[0]}
        return round(leaves["windowsIn"]["speed"], 2), bool(leaves["workspaces"]["enabled"])
    on = lambda: json.loads(t.guest("hyprctl getoption animations:enabled -j"))
    normal = now()
    t.prefs("motion_speed=0.5")
    time.sleep(2.5)
    slow = now()
    t.check(normal[0] > 0 and abs(slow[0] / normal[0] - 2) < .1, "half speed: windows take twice as long", (normal, slow))
    t.prefs('motion_speed=1.0, motion_parts={"workspaces": False}')
    time.sleep(2.5)
    t.check(now() == (normal[0], False), "workspaces without movement, windows with", now())
    t.prefs("motion_parts={}, reduced_motion=True")
    time.sleep(2.5)
    still = on()
    t.prefs("reduced_motion=False")
    time.sleep(2.5)
    t.check(still.get("bool", still.get("int")) in (False, 0) and on().get("bool", on().get("int")) in (True, 1) and now() == normal,
            "Reduce motion stops all of it, and it comes back", (still, on(), now()))


def icons_and_spaces(t):
    """Icon styles for the shell and other apps, an own symbol for one app, a wallpaper for one workspace."""
    theme = lambda: t.guest("gsettings get org.gnome.desktop.interface icon-theme")
    first = theme()
    t.prefs('icons="colour", icon_custom={"org.gnome.Ptyxis": "star"}')
    look(t, "icons-colour", 3)
    t.check(theme() != first, "coloured icons, in other apps too", (first, theme()))
    t.prefs('icons="auto", icon_custom={}')
    time.sleep(2.5)
    t.check(theme() == first, "and back to the look's own", theme())
    t.prefs('wallpaper_spaces={"2": "eclipse"}')
    time.sleep(1.5)
    t.key("meta_l-2", 2.5)
    two = t.state()["wallpapers"]
    look(t, "workspace-wallpaper", .3)
    t.key("meta_l-1", 2.5)
    one = t.state()["wallpapers"]
    t.check(two[0].endswith("eclipse.jpg") and one[0].endswith("first-light.jpg"), "workspace 2 has its own wallpaper", (two, one))
    t.prefs("wallpaper_spaces={}")


LISTEN = """rm -f /tmp/voice.wav
timeout -s INT 9 pw-record -P '{ stream.capture.sink = true }' /tmp/voice.wav > /tmp/voice.txt 2>&1 &
sleep 1
setsid mochi-settings --page sound > /dev/null 2>&1 &
sleep 9
python3 - <<'PY'
import array, wave
with wave.open("/tmp/voice.wav") as w:
    data = array.array("h", w.readframes(w.getnframes()))
    step = w.getframerate() * w.getnchannels() // 10
loud = [max(map(abs, data[i:i + step]), default=0) for i in range(0, len(data), step)]
print(max(loud), sum(v > 600 for v in loud), len(loud))
PY"""


def voice(t):
    """The screen reader is heard: record what goes to the speakers while a window opens."""
    t.close_all()
    t.guest("mochi-screen-reader on")
    time.sleep(12)
    heard = t.guest(LISTEN)
    numbers = heard.split()
    t.check(len(numbers) == 3 and int(numbers[0]) > 1500 and int(numbers[1]) >= 5, "the screen reader speaks when a window opens",
            f"loudest {heard} (of 32767; tenths of a second with sound; of all)")
    t.guest("mochi-screen-reader off")
    t.check(t.guest("pgrep -c orca") == "0", "and is quiet when it is switched off")
    t.close_all()


def installer(t):
    before = {c["address"] for c in t.clients()}
    t.guest("systemd-run --user liveinst")
    w = t.wait_window(before, 90)
    t.check(w and w["size"][0] > 1000 and w["size"][1] > 600, "the installer opens in a window you can work in", w and (w["class"], w["size"]))
    look(t, "installer", 25)
    t.close_all()


def apps(t):
    """The other Mochi apps, the welcome guide and Files, as they look here."""
    for name, cmd, wait in (("welcome", "mochi-welcome --force", 6), ("taskmanager", "mochi-taskmanager", 5),
                            ("performance", "mochi-taskmanager --performance", 8), ("commands", "mochi-commands --search update", 5),
                            ("connections", "mochi-connections", 5), ("ai", "mochi-ai-panel", 6), ("files", "nautilus", 7),
                            ("text-editor", "gnome-text-editor", 7), ("calculator", "gnome-calculator", 5)):
        t.guest(f"systemd-run --user --scope {cmd} > /tmp/app-{name}.txt 2>&1 &")
        look(t, "app-" + name, wait)
        t.check(len(t.clients()) >= 1, f"{name} opens a window", [(c["class"], c["size"]) for c in t.clients()])
        t.close_all()
    print("--- app logs\n" + t.guest("tail -n 4 /tmp/app-*.txt | grep -vE 'Running as unit|Running scope'"), flush=True)


def settings(t):
    """Mochi Settings on the real desktop: every page, and the controls only Hyprland has."""
    for page in ("home", "appearance", "glass", "wallpaper", "icons", "topbar", "dock", "motion", "access", "network", "sound",
                 "display", "notifications", "power", "keyboard", "users", "graphics", "about"):
        t.guest(f"setsid mochi-settings --page {page} > /tmp/settings.txt 2>&1 &")
        look(t, "settings-" + page, 5 if page == "home" else 2.2)
    print("--- settings log\n" + t.guest("cat /tmp/settings.txt | tail -30; systemctl --user status mochi-shell --no-pager | tail -5"), flush=True)
    t.check([c["class"] for c in t.clients()] == ["org.mochi.Settings"], "Settings is one window, whatever page is asked for",
            [c["class"] for c in t.clients()])
    win = t.clients()[0]
    print("settings window", win["at"], win["size"])
    x, y, w = win["at"][0], win["at"][1], win["size"][0]
    t.click(x + w - 30 - 68, y + 23, 2.5)                 # minimise, maximise, close: 28 px each, 6 apart
    s = t.state()
    t.check(any("minimised" in d for d in s["docks"][0]), "Settings' own minimise button puts it into the dock", s["docks"][0])
    look(t, "settings-minimised", .5)
    t.hook("dock:org.mochi.Settings")
    look(t, "settings-back", 2)
    t.click(x + w - 30 - 34, y + 23, 2.5)
    look(t, "settings-maximised", .5)
    win = t.clients()[0]
    print("maximised", win["at"], win["size"])
    t.click(win["at"][0] + win["size"][0] - 30, win["at"][1] + 23, 2)
    t.check(not t.clients(), "Settings' close button closes it")


def scene(t):
    say = lambda what, cmd: print(f"--- {what}\n{t.guest(cmd)}", flush=True)
    say("errors in the Hyprland setup", "hyprctl configerrors; ls -la ~/.config/mochi ~/.config/hypr; head -5 ~/.config/hypr/hyprland.lua")
    say("services", "systemctl --user status mochi-shell --no-pager | head -20; makoctl mode; rpm -q python3-cairo vercel-geist-vf-fonts python3-pywayland; "
        "rpmkeys --list; fc-match Geist; gsettings get org.gnome.desktop.interface icon-theme")
    t.close_all()
    look(t, "desktop", 3)
    s = t.state()
    t.check(s["look"] == "pure" and s["wallpapers"][0].endswith("first-light.jpg"), "starts in Pure Monochrome on First Light")
    print(json.dumps({k: s[k] for k in ("alpha", "blur", "motion", "docks", "bars", "dock_bounds")}, indent=1)[:3000])
    say("layers", "hyprctl layers | head -40")
    seen = t.guest(APP_VIEW)
    t.check(seen.startswith("Mochi ") and "/icons/Mochi/" in seen, "other apps see Mochi's folder pictures", seen)

    for name, key in (("launcher", "launcher"), ("quick-settings", "quick"), ("notifications", "notifications"),
                      ("calendar", "calendar"), ("assistant", "assistant"), ("session", "session"), ("shortcuts", "shortcuts")):
        act(t, name)
        look(t, "panel-" + name, 2.2)
        t.check(popup(t, key), f"{name} opens")
        escape_closes(t, name, key)

    panels(t)
    session_menu(t)
    movement(t)
    icons_and_spaces(t)
    at_rest(t)
    recording(t)

    # windows
    for _ in range(3):
        t.key("meta_l-ret", 2.5)
    look(t, "windows-tiled", 2)
    t.check(len(t.clients()) == 3, "three terminals tile", [c["class"] for c in t.clients()])
    act(t, "quick-settings")
    look(t, "quick-over-windows", 2)
    t.key("esc", 1)
    act(t, "launcher")
    look(t, "launcher-over-windows", 2)
    t.key("esc", 1)
    t.hook("menu:window")
    look(t, "menu-window", 1.5)
    t.key("esc", 1)

    t.key("meta_l-m", 2)
    s = t.state()
    look(t, "minimised")
    t.check(any("1 minimised" in d for d in s["docks"][0]), "Super + M puts a window into the dock", s["docks"][0])
    t.hook("dock:org.gnome.Ptyxis")
    time.sleep(2)
    say("clients after the dock click", "hyprctl clients -j | grep -E '\"(address|name|focusHistoryID|stableId)\"'")
    t.key("meta_l-shift-2", 1.5)
    t.key("meta_l-tab", 4)
    look(t, "overview", 1)
    t.check(popup(t, "overview"), "Super + Tab opens the overview")
    t.type("ter", 1.5)
    look(t, "overview-search")
    t.key("esc", 1)
    escape_closes(t, "overview", "overview")
    t.key("meta_l-2", 1.5)
    s = t.state()
    t.check("current" in s["bars"][0]["workspaces"][1], "the bar shows workspace 2 as current", s["bars"][0]["workspaces"])
    look(t, "workspace-2")
    t.key("meta_l-1", 1)
    t.key("meta_l-f", 1.5)
    look(t, "fullscreen")
    t.key("meta_l-f", 1)
    t.close_all()

    # the dock under the pointer
    s = t.state()
    spot = next(k for k in s["dock_spots"][0] if k["key"] == "libreoffice-writer")
    t.move(spot["at"], 745)
    look(t, "dock-hover", 1.5)
    s = t.state()
    t.check(max(k["scale"] for k in s["dock_spots"][0]) > 1.3, "icons grow under the pointer", s["dock_spots"][0][:6])
    t.click(spot["at"], 745, 1.5, "right")
    look(t, "dock-menu")
    t.key("esc", 1)
    t.click(640, 300, 1.5, "right")
    look(t, "desktop-menu")
    t.key("esc", 1)

    apps(t)
    settings(t)
    voice(t)
    installer(t)

    # looks
    for name in ("silver", "graphite", "colour", "custom"):
        t.guest("python3 -c \"import sys; sys.path.insert(0, '/usr/share/mochi/python'); import mochi_prefs as P; p = P.load(); "
                f"P.update(**P.choose_look(dict(p, keep_wallpaper=False), '{name}'))\"")
        time.sleep(3)
        act(t, "quick-settings")
        look(t, "look-" + name, 2)
        t.key("esc", 1)
        t.check(t.state()["look"] == name, f"look {name}")
    say("look.lua", "head -30 ~/.config/mochi/look.lua; hyprctl configerrors")
    t.guest("rm ~/.config/mochi/shell.json; mochi-shell-ctl reload")
    time.sleep(3)

    # lock screen (the live user has no password: give it one, just here)
    t.guest("echo 'liveuser:mochi' | sudo -S -p '' chpasswd < /dev/null; printf '\\n' | sudo -S sh -c 'echo liveuser:mochi | chpasswd; rm -f /run/mochi/live-no-password'")
    t.guest("setsid mochi-lock > /tmp/lock.txt 2>&1 &")
    look(t, "lock", 5)
    t.type("wrong", .5)
    look(t, "lock-typing", .5)
    t.key("ret", 4)
    look(t, "lock-wrong")
    t.type("mochi", .5)
    t.key("ret", 4)
    look(t, "unlocked")
    say("lock", "cat /tmp/lock.txt | tail -20; pidof hyprlock || echo not locked any more")
    say("memory", "ps -eo rss,comm --sort=-rss | head -14; systemctl --user show mochi-shell -p MemoryCurrent; free -m")
