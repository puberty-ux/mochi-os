#!/usr/bin/python3
"""UI test: the real shell and apps on a real (headless) Wayland compositor.

  tests/test_shell_ui.py [OUTDIR]      (run inside dbus-run-session)

Part 1, no system services at all: labwc headless (it speaks layer-shell like
Hyprland), mako, then mochi-shell. Opens every panel through the same D-Bus
actions the keyboard shortcuts use, reads back what the shell shows (its test
hook), presses tiles, changes looks and settings the way Mochi Settings does,
presses the controls of the real Settings window and watches the desktop follow,
opens real windows, and screenshots everything with grim.
Part 2, pretend services (python-dbusmock): Wi-Fi with a password, battery and
power modes, seen and used through the panels.
Part 3, a pretend Hyprland (tests/fake_hyprland.py): overview, minimise, window
menu and display settings, checked by what they ask Hyprland to do.
Part 4: every page of Mochi Settings, every tab of Task Manager, every
Commands topic and every welcome step builds. Fails on any Python traceback,
stylesheet error or GTK complaint.
"""

import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PYDIR = os.path.join(ROOT, "rootfs/usr/share/mochi/python")
sys.path.insert(0, PYDIR)
import mochi_pages  # noqa: E402
OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="mochi-ui-")
os.makedirs(OUT, exist_ok=True)
failures = []


def check(cond, what):
    print(("  ok    " if cond else "  FAIL  ") + what, flush=True)
    if not cond:
        failures.append(what)


def run(*argv, **kw):
    return subprocess.run(argv, capture_output=True, text=True, timeout=60, **kw)


rt = tempfile.mkdtemp(prefix="mochi-rt-")
os.chmod(rt, 0o700)
home = tempfile.mkdtemp(prefix="mochi-home-")
for folder in ("Desktop", "Documents", "Downloads", "Pictures"):
    os.makedirs(os.path.join(home, folder))
with open(os.path.join(home, "Documents", "Holiday plans.odt"), "w") as fh:
    fh.write("x")
os.makedirs(os.path.join(home, ".config/mochi"))
with open(os.path.join(home, ".config/user-dirs.dirs"), "w") as fh:
    fh.write('XDG_DESKTOP_DIR="$HOME/Desktop"\nXDG_DOCUMENTS_DIR="$HOME/Documents"\nXDG_PICTURES_DIR="$HOME/Pictures"\n')
subprocess.run(["cp", "-r", os.path.join(ROOT, "rootfs/etc/skel/.config") + "/.", os.path.join(home, ".config")], check=True)

# A few apps of our own, so the test means the same everywhere.
data = tempfile.mkdtemp(prefix="mochi-data-")
os.makedirs(os.path.join(data, "applications"))
APPS = {"org.mozilla.firefox": ("Firefox", "Network;WebBrowser;", "/bin/true"),
        "org.gnome.Nautilus": ("Files", "GNOME;Utility;FileManager;", "/bin/true"),
        "org.gnome.Ptyxis": ("Terminal", "System;TerminalEmulator;", "/bin/true"),
        "org.gnome.Calculator": ("Calculator", "GNOME;Utility;Calculator;", "/bin/true"),
        "libreoffice-writer": ("LibreOffice Writer", "Office;WordProcessor;", "/bin/true"),
        "org.mochi.AI": ("Mochi AI", "Utility;", "/bin/true")}
for aid, (name, cats, prog) in APPS.items():
    with open(os.path.join(data, "applications", aid + ".desktop"), "w") as fh:
        fh.write(f"[Desktop Entry]\nType=Application\nName={name}\nExec={prog}\nCategories={cats}\n")

with socket.socket() as probe:                # where the pretend AI engine comes up later
    probe.bind(("127.0.0.1", 0))
    engine_port = probe.getsockname()[1]
env = dict(os.environ, MOCHI_OLLAMA_URL=f"http://127.0.0.1:{engine_port}", XDG_RUNTIME_DIR=rt, HOME=home, XDG_CONFIG_HOME=os.path.join(home, ".config"),
           XDG_CACHE_HOME=os.path.join(home, ".cache"), XDG_DATA_HOME=os.path.join(home, ".local/share"),
           XDG_DATA_DIRS=data + ":/usr/share", XDG_CURRENT_DESKTOP="Hyprland", MOCHI_PYDIR=PYDIR,
           MOCHI_ICONS=os.path.join(ROOT, "rootfs/usr/share/mochi/icons"),
           MOCHI_WALLPAPERS=os.path.join(ROOT, "rootfs/usr/share/mochi/wallpapers"),
           PATH=os.path.join(ROOT, "rootfs/usr/bin") + ":" + os.environ["PATH"], LANG="C.UTF-8",
           WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_LIBINPUT_NO_DEVICES="1",
           GSK_RENDERER="cairo", GDK_BACKEND="wayland")
for name in ("HYPRLAND_INSTANCE_SIGNATURE", "WAYLAND_DISPLAY", "DBUS_SYSTEM_BUS_ADDRESS", "LC_ALL"):
    env.pop(name, None)
procs = []
fakes = None                                 # dbusmock's pretend system bus, while there is one


def start(argv, log, extra=None):
    p = subprocess.Popen(argv, env=dict(env, **(extra or {})), stdout=open(os.path.join(OUT, log), "w"),
                         stderr=subprocess.STDOUT)
    procs.append(p)
    return p


def wait_for(cond, seconds=10):
    end = time.time() + seconds
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.15)
    return False


def action(name, param=None):
    args = ["gdbus", "call", "--session", "--dest", "org.mochi.Shell", "--object-path", "/org/mochi/Shell",
            "--method", "org.gtk.Actions.Activate", name, f"[<'{param}'>]" if param else "[]", "{}"]
    return run(*args, env=env).returncode == 0


def state():
    path = os.path.join(home, ".cache/mochi/shell-state.json")
    if os.path.exists(path):
        os.remove(path)
    action("test", "state")
    for _ in range(40):
        if os.path.exists(path):
            with open(path) as fh:
                return json.load(fh)
        time.sleep(0.1)
    return {}


def when(cond, seconds=8):
    """Wait until the shell's state satisfies cond; returns the last state."""
    end, s = time.time() + seconds, state()
    while not cond(s) and time.time() < end:
        time.sleep(0.25)
        s = state()
    return s


def shot(name):
    run("grim", "-s", "1", os.path.join(OUT, name + ".png"), env=env)


def picture(name, x, y, w, h):
    """A piece of a picture shot() took: rows of brightness, 0 to 255."""
    import gi
    gi.require_version("GdkPixbuf", "2.0")
    from gi.repository import GdkPixbuf
    p = GdkPixbuf.Pixbuf.new_from_file(os.path.join(OUT, name + ".png"))
    data, n, line = p.get_pixels(), p.get_n_channels(), p.get_rowstride()
    return [[sum(data[r * line + c * n:r * line + c * n + 3]) / 3 for c in range(x, x + w)] for r in range(y, y + h)]


def sharpest(rows):
    """The biggest step between two pixels next to each other."""
    return max(abs(a - b) for row in rows for a, b in zip(row, row[1:]))


def differs(a, b, by=6):
    """How many pixels of two pieces are clearly not the same."""
    return sum(abs(p - q) > by for r, s in zip(a, b) for p, q in zip(r, s))


def modes():
    return run("makoctl", "mode", env=env).stdout.split()


def settings(code):
    """Change settings the way Mochi Settings does (from another program)."""
    res = run(sys.executable, "-c", "import sys; sys.path.insert(0, %r)\nimport mochi_prefs as P\nprefs = P.load()\nP.update(**(%s))"
              % (PYDIR, code), env=env)
    if res.returncode:
        print(res.stderr[-600:])


def text_of(*parts):
    with open(os.path.join(home, *parts), encoding="utf-8") as fh:
        return fh.read()


def log_is_clean(name, what):
    with open(os.path.join(OUT, name)) as fh:
        log = fh.read()
    check("Traceback" not in log, f"{what}: no Python errors in the log")
    check("mochi-shell: style" not in log, f"{what}: no stylesheet errors")
    harmless = re.compile("frame_timings|Locale not supported|portal|GVFS|gvfs|dconf|Glycin|accessibility bus|a11y|Unable to acquire")
    bad = [line for line in log.splitlines()
           if re.search("CRITICAL|WARNING", line) and not harmless.search(line)]
    check(not bad, f"{what}: GTK has nothing to complain about" + ("".join("\n          " + b for b in bad[:6]) if bad else ""))


labwc = start(["labwc", "-C", os.path.join(OUT, "no-config")], "labwc.log")
socks = []


def screen_up():
    socks[:] = [f for f in os.listdir(rt) if f.startswith("wayland-") and not f.endswith(".lock")]
    return bool(socks)


wait_for(screen_up)
env["WAYLAND_DISPLAY"] = socks[0]
run("wlr-randr", "--output", "HEADLESS-1", "--custom-mode", "1600x900", env=env)
# Services the bus starts (dconf, for the settings) must use this home folder too.
run("dbus-update-activation-environment", *(f"{k}={env[k]}" for k in ("HOME", "XDG_RUNTIME_DIR", "XDG_CONFIG_HOME", "XDG_CACHE_HOME",
                                                                      "XDG_DATA_HOME", "WAYLAND_DISPLAY")), env=env)
# A PC always has a keyboard; without one the first key typed would be lost.
start(["wtype", "-s", "900000"], "keyboard.log")
mako = start(["mako", "-c", os.path.join(home, ".config/mako/config")], "mako.log")
# Ask the bus, not makoctl: makoctl would make D-Bus start a second mako.
wait_for(lambda: "true" in run("gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path",
                               "/org/freedesktop/DBus", "--method", "org.freedesktop.DBus.NameHasOwner",
                               "org.freedesktop.Notifications", env=env).stdout)
check(mako.poll() is None, "mako (the notification service) runs on the test screen, with the shipped settings")

print("== 1. no system services")
shell = start([sys.executable, os.path.join(ROOT, "rootfs/usr/bin/mochi-shell")], "shell.log")
try:
    check(wait_for(lambda: action("test", "state"), 25), "mochi-shell starts and owns org.mochi.Shell on the session bus")
    s = when(lambda s: s.get("wallpapers") == [os.path.join(env["MOCHI_WALLPAPERS"], "first-light.jpg")]
             and s["bars"][0]["network"]["visible"] and s["quick"]["dnd"]["available"], 15)
    shot("desktop")
    check(s.get("monitors") == 1 and len(s.get("bars", [])) == 1 and len(s.get("docks", [])) == 1,
          "one wallpaper, bar and dock per screen")
    check(s["look"] == "pure" and s["icons"] == "mono" and s["wallpapers"][0].endswith("first-light.jpg"),
          "starts in Pure Monochrome on First Light")
    check(all(.3 < s["alpha"][k] < .9 for k in ("bar", "dock", "launcher", "quick")), f"the panels are see-through ({s['alpha']})")
    bar = s["bars"][0]
    check("NetworkManager is not running" in bar["network"]["text"],
          "bar: network icon says NetworkManager isn't running (no fake 'connected')")
    check(not bar["bluetooth"]["visible"], "bar: no Bluetooth icon without an adapter")
    check(not bar["battery"]["visible"], "bar: no battery icon without a battery")
    quick = s["quick"]
    check(not quick["wifi"]["available"] and not quick["wifi"]["on"], "Quick Settings: Wi-Fi tile disabled (no NetworkManager), not shown as on")
    check(quick["dnd"]["available"] and not quick["dnd"]["on"], "Quick Settings: Do Not Disturb available and off")
    s = when(lambda s: s["quick"]["vol"]["icon"] == "speaker-none", 6)
    check((s["quick"]["vol"]["icon"], s["bars"][0]["icons"]["sound"]["icon"]) == ("speaker-none", "speaker-none"),
          f"no sound service: a silent speaker, in the bar and beside the slider ({s['quick']['vol']})")
    check(not quick["vpn"]["shown"], "Quick Settings: no VPN tile when no VPN is set up")
    check(wait_for(lambda: "mochi-shell" in modes()), "mako leaves drawing notifications to the shell")
    check([k["key"] for k in s["dock_spots"][0]][:3] == ["launcher", "org.mozilla.firefox", "org.gnome.Nautilus"],
          "dock: launcher first, then the pinned apps that are installed")

    run("notify-send", "-a", "Tester", "Hello", "one", env=env)
    run("notify-send", "-a", "Tester", "Hello", "two", env=env)
    s = when(lambda s: s["toasts"] == 2)
    check(s["toasts"] == 2, f"two notifications slide in as cards ({s['toasts']})")
    check(s["bars"][0]["badge"] == "2", f"bar: the bell counts 2 new (got {s['bars'][0]['badge']!r})")
    shot("notifications-arrive")

    for name, key in (("launcher", "launcher"), ("quick-settings", "quick"), ("notifications", "notifications"),
                      ("calendar", "calendar"), ("assistant", "assistant"), ("session", "session"),
                      ("shortcuts", "shortcuts")):
        action(name)
        s = when(lambda s: s["popups"][key])
        time.sleep(.5)
        shot("panel-" + name)
        check(s["popups"][key] is True, f"{name}: opens")
        x, y, w, h = s["at"][key]
        check(x >= 0 and y >= 40 and x + w <= 1600 and y + h <= 900, f"{name}: all of it is on the screen, under the bar ({s['at'][key]})")
        check([k for k, v in s["popups"].items() if v] == [key], f"{name}: every other panel is closed")
        action(name)
        s = when(lambda s: not s["popups"][key])
        check(s["popups"][key] is False, f"{name}: the same shortcut closes it again")
    check(s["bars"][0]["badge"] == "", "the bell's number clears once the list was opened")
    check(s["toasts"] == 0, "cards leave when a panel opens in their corner")
    action("today")
    check(when(lambda s: s["popups"]["notifications"])["popups"]["notifications"], "the old shortcut name 'today' still works")

    for key in ("mochi", "app", "window", "go", "help", "user"):
        action("test", "menu:" + key)
        s = when(lambda s: s["popups"]["menu"])
        time.sleep(.7)
        shot("menu-" + key)
        check(s["popups"]["menu"], f"menu {key}: opens")
        run("wtype", "-k", "Escape", env=env)
        check(not when(lambda s: not s["popups"]["menu"])["popups"]["menu"], f"menu {key}: Escape closes it")

    # The tour: a light on every thing that is there, and a card that is never off the screen.
    action("tour")
    s = when(lambda s: s["tour"])
    seen, words = [], set()
    while s["tour"] and s["tour"]["title"] not in words and len(seen) < 12:
        seen.append(s["tour"])
        words.add(s["tour"]["title"])
        time.sleep(.6)
        shot(f"tour-{len(seen)}")
        run("wtype", "-k", "Right", env=env)
        s = when(lambda s: not s["tour"] or s["tour"]["title"] not in words, 4)
    check([t["title"] for t in seen] == ["The hand", "Four desktops", "Find, and ask", "Quick Settings", "News and dates", "Your apps", "Lost a window?"] and not s["tour"],
          f"tour: seven stops with the arrow key, then it is over ({[t['title'] for t in seen]})")
    lights = [t["light"] for t in seen]
    check(all(x >= -8 and y >= -8 and x + w <= 1610 and y + h <= 910 for x, y, w, h in lights) and lights[0][0] < 40 and lights[3][0] > 800 and lights[5][1] > 700,
          f"tour: the light is where these things are ({lights})")
    x, y, w, h = s["dock_at"][0]
    check(abs(lights[5][0] - (x - 6)) <= 1 and abs(lights[5][2] - (w + 12)) <= 1, f"tour: around the whole dock ({lights[5]}, {s['dock_at'][0]})")
    action("tour")
    when(lambda s: s["tour"])
    run("wtype", "-k", "Escape", env=env)
    check(not when(lambda s: not s["tour"])["tour"], "tour: Escape ends it at any time")

    # Real key presses: a search entry swallows Esc unless the launcher listens.
    action("launcher")
    when(lambda s: s["popups"]["launcher"])
    time.sleep(.6)
    run("wtype", "calc", env=env)
    s = when(lambda s: s["launcher"]["hits"] > 0 and s["launcher"]["query"] == "calc")
    check(s["launcher"]["first"] == "Calculator", f"launcher: typing 'calc' finds Calculator first ({s['launcher']})")
    shot("search")
    run("wtype", "-k", "Escape", env=env)
    check(not when(lambda s: not s["popups"]["launcher"])["popups"]["launcher"], "launcher: Esc closes it, also with text typed")
    action("launcher")
    when(lambda s: s["popups"]["launcher"])
    action("test", "search:holiday")
    s = when(lambda s: "Holiday plans.odt" in s["launcher"]["titles"])
    check("Holiday plans.odt" in s["launcher"]["titles"], "launcher: finds files by name")
    action("test", "search:wallpaper")
    s = when(lambda s: "Wallpaper" in s["launcher"]["titles"])
    check("Wallpaper" in s["launcher"]["titles"], "launcher: finds Settings pages")
    action("launcher")
    # Installed while the desktop runs: it is there at once, and gone when it is removed.
    entry = os.path.join(env["XDG_DATA_HOME"], "applications/zither.desktop")
    os.makedirs(os.path.dirname(entry), exist_ok=True)
    with open(entry, "w") as fh:
        fh.write("[Desktop Entry]\nType=Application\nName=Zither\nExec=env true\n")
    time.sleep(1.5)
    action("launcher")
    when(lambda s: s["popups"]["launcher"])
    action("test", "search:zither")
    s = when(lambda s: "Zither" in s["launcher"]["titles"])
    check(s["launcher"]["first"] == "Zither", f"launcher: a new app is there without logging in again ({s['launcher']})")
    os.unlink(entry)
    time.sleep(1.5)
    action("test", "search:zithe")
    s = when(lambda s: s["launcher"]["query"] == "zithe" and "Zither" not in s["launcher"]["titles"])
    check("Zither" not in s["launcher"]["titles"], "launcher: and gone when it is removed")
    action("launcher")

    # A real mouse. A click anywhere else closes a panel, also when a window is there;
    # the top bar needs only one click while a panel is open.
    import mouse
    hand = mouse.on_screen(env, 1600, 900)

    def click(x, y, which="left"):
        hand.click(x, y, mouse.RIGHT if which == "right" else mouse.LEFT)
    hand.move(1, 1)
    below = start(["foot", "-F", "-T", "Below", "sleep", "60"], "foot0.log")
    time.sleep(1.5)
    for name, key, spot in (("launcher", "launcher", (1300, 500)), ("quick-settings", "quick", (300, 500))):
        action(name)
        when(lambda s: s["popups"][key])
        time.sleep(.5)
        click(*spot)
        check(not when(lambda s: not s["popups"][key], 4)["popups"][key], f"{name}: a click elsewhere closes it, also over a window")
    below.terminate()
    action("launcher")
    when(lambda s: s["popups"]["launcher"])
    time.sleep(.5)
    action("test", "where:Calculator")
    spot = state()["spot"]
    click(*(spot or (0, 0)), "right")
    time.sleep(.8)
    shot("launcher-menu")
    run("wtype", "-k", "Escape", env=env)
    time.sleep(.4)
    check(state()["popups"]["launcher"], "launcher: Escape in an app's menu closes only the menu")
    run("wtype", "cal", env=env)
    check(when(lambda s: s["launcher"]["query"] == "cal", 4)["launcher"]["query"] == "cal", "launcher: and typing goes on")
    # A panel that grew after it opened: its new part takes clicks too.
    action("assistant")
    when(lambda s: s["assistant"]["state"] == "The engine is off")
    time.sleep(.5)
    action("test", "where:Start the engine")
    click(*(state()["spot"] or (0, 0)))
    s = when(lambda s: s["assistant"]["state"] != "The engine is off", 4)
    check(s["popups"]["assistant"] and s["assistant"]["state"] != "The engine is off",
          f"assistant: its button takes the click, the panel stays ({s['assistant']['state']!r})")
    # A pretend engine whose model never stops talking: ask, read along, press Stop.
    import test_ai
    test_ai.FakeOllama.models = {"talker": 1}
    engine = http.server.ThreadingHTTPServer(("127.0.0.1", engine_port), test_ai.FakeOllama)
    threading.Thread(target=engine.serve_forever, daemon=True).start()
    action("assistant")
    when(lambda s: not s["popups"]["assistant"])
    action("assistant")
    s = when(lambda s: s["assistant"]["state"] == "talker, ready")
    check(s["assistant"]["state"] == "talker, ready", f"assistant: finds the engine and its model ({s['assistant']['state']!r})")
    run("wtype", "Hello", "-k", "Return", env=env)
    s = when(lambda s: s["assistant"]["busy"])
    time.sleep(1.2)
    shot("assistant-talking")

    def stop_button():
        action("test", "where:Stop")
        return state()["spot"]
    spot = None
    for _ in range(40):                    # the panel grows with the answer, up to a point: wait until the button stays
        before, spot = spot, stop_button()
        if spot and spot == before:
            break
        time.sleep(.3)
    click(*(spot or (0, 0)))
    s = when(lambda s: not s["assistant"]["busy"], 5)
    if s["assistant"]["busy"]:
        shot("assistant-not-stopped")
    check(not s["assistant"]["busy"] and "bla bla" in s["assistant"]["last"],
          f"assistant: Stop ends the answer and keeps what was said (button at {spot}, {len(s['assistant']['last'])} letters)")
    check(wait_for(lambda: any(c[0] == "hung up" for c in test_ai.FakeOllama.calls), 5), "assistant: the engine stops too")
    engine.shutdown()
    action("launcher")
    when(lambda s: s["popups"]["launcher"])
    action("test", "where:Notifications")
    spot = state()["spot"]
    check(bool(spot), "the bell can be found in the top bar")
    click(*(spot or (0, 0)))
    s = when(lambda s: s["popups"]["notifications"])
    check(s["popups"]["notifications"] and not s["popups"]["launcher"], "one click on the bell: the launcher goes, the notifications come")
    click(300, 500)
    check(not when(lambda s: not s["popups"]["notifications"], 4)["popups"]["notifications"], "and a click on the desktop closes them")

    # The mouse lies on the dock: the icons grow under it, and then the dock rests as well. (GTK says after every layout where the pointer is. The dock took
    # that for a movement, laid itself out again, and so on: it was drawn all the time.)
    s = state()
    middle = next(k["at"] for k in s["dock_spots"][0] if k["key"] == "org.gnome.Nautilus")
    hand.move(middle, s["dock_at"][0][1] + 30)
    grown = when(lambda s: max(k["scale"] for k in s["dock_spots"][0]) > 1.2)
    check(max(k["scale"] for k in grown["dock_spots"][0]) > 1.2, "the icons grow under the pointer")
    time.sleep(1.5)
    before = state()["dock_ticks"][0]
    time.sleep(1.5)
    after = state()["dock_ticks"][0]
    check(after - before <= 1, f"and then the dock rests, although the pointer is still there ({after - before} layouts in 1.5 s)")
    hand.move(700, 420)
    time.sleep(1)
    before = state()["dock_ticks"][0]
    time.sleep(1)
    check(state()["dock_ticks"][0] == before, "it rests as well when the pointer has gone")

    def bell(s):
        return s["bars"][0]["icons"]["notifications"]
    action("test", "click:dnd")
    s = when(lambda s: s["quick"]["dnd"]["on"])
    check("do-not-disturb" in modes(), "Do Not Disturb tile switches mako's do-not-disturb mode on")
    check(s["quick"]["dnd"]["on"], "Do Not Disturb tile shows on after mako confirms")
    check(when(lambda s: s["prefs"]["do_not_disturb"], 4)["prefs"]["do_not_disturb"], "and it is written down for the next login, which mako doesn't do")
    s = when(lambda s: bell(s)["icon"] == "bell-slash" and not bell(s)["moves"])
    check((bell(s)["icon"], s["quick"]["dnd"]["icon"]) == ("bell-slash", "bell-slash"), f"the bell is crossed out, in the bar and on the tile ({bell(s)})")
    run("notify-send", "-a", "Tester", "Quiet", "please", env=env)
    rang = [bell(state())["moves"] for _ in range(8) if not time.sleep(.12)]
    check(state()["toasts"] == 0 and not any(rang), f"Do Not Disturb: no card slides in, and the bell doesn't move ({rang})")
    action("test", "click:dnd")
    when(lambda s: not s["quick"]["dnd"]["on"])
    check("do-not-disturb" not in modes(), "and off again")
    check(not when(lambda s: not s["prefs"]["do_not_disturb"], 4)["prefs"]["do_not_disturb"], "written down, too")
    s = when(lambda s: bell(s)["icon"] == "bell" and not bell(s)["moves"])
    check((bell(s)["icon"], s["quick"]["dnd"]["icon"]) == ("bell", "bell"), "and the bell is a bell again")
    for way, icon in (("-a", "bell-slash"), ("-r", "bell")):
        run("makoctl", "mode", way, "do-not-disturb", env=env)     # as Mochi Settings does it, or a script
        s = when(lambda s: bell(s)["icon"] == icon, 3)
        check((bell(s)["icon"], s["quick"]["dnd"]["on"]) == (icon, way == "-a"), f"switched by somebody else: the bell knows, too ({icon})")
    run("notify-send", "-a", "Tester", "Hello", "again", env=env)
    s = when(lambda s: bell(s)["moves"], 3)
    check(bell(s)["moves"], "a new message: the bell rings")
    s = when(lambda s: not bell(s)["moves"], 3)
    check(not bell(s)["moves"] and s["toasts"] == 1, "once, and then it hangs still")
    settings("{'motion_parts': {'icons': False}}")
    when(lambda s: s["prefs"]["motion_parts"].get("icons") is False)
    run("notify-send", "-a", "Tester", "Hello", "a third time", env=env)
    rang = [bell(state())["moves"] for _ in range(8) if not time.sleep(.12)]
    check(state()["toasts"] == 2 and not any(rang), f"with moving icons switched off in Settings it doesn't ({rang})")
    settings("{'motion_parts': {}}")
    when(lambda s: s["prefs"]["motion_parts"].get("icons", True))
    run("makoctl", "dismiss", "--all", env=env)
    when(lambda s: not s["toasts"])

    # A button on a card feels the mouse, however slowly the card unfolds (a slow PC, slow animations).
    for speed in (.25, 1.0):
        settings("{'motion_speed': %s}" % speed)
        asked = subprocess.Popen(["notify-send", "-u", "critical", "-a", "Tester", "-A", "yes=Say yes", "A question", f"at speed {speed}"],
                                 stdout=subprocess.PIPE, text=True, env=env)
        when(lambda s: s["toasts"])
        time.sleep(3.5 if speed < 1 else 1.2)
        action("test", "where:Say yes")
        click(*(state()["spot"] or (0, 0)))
        try:
            heard = asked.communicate(timeout=5)[0].strip()
        except subprocess.TimeoutExpired:
            asked.kill()
            heard = "nothing"
            run("makoctl", "dismiss", "--all", env=env)
        check(heard == "yes", f"a card's button works at animation speed {speed} ({heard})")
        when(lambda s: not s["toasts"])

    action("test", "click:dark")
    s = when(lambda s: s["dark"])
    check(s["dark"] and s["look"] == "graphite" and s["prefs"]["mode"] == "dark", "Dark style tile: the desktop turns to Dark Graphite")
    check(json.loads(text_of(".config/mochi/shell.json"))["mode"] == "dark", "the choice is saved")
    check(wait_for(lambda: "background-color=#18191c" in text_of(".config/mochi/mako.conf")), "mako's own look follows")
    check("--accent-bg-color: #eceef0" in text_of(".config/gtk-4.0/mochi.css"), "other apps' accent follows")
    check(os.path.exists(os.path.join(home, ".config/mochi/look.lua")), "Hyprland's look file is written")
    time.sleep(1)
    shot("look-graphite")

    # Mochi Settings writes the same file: the shell follows without a restart.
    for look, wallpaper in (("silver", "silver-forms"), ("colour", "first-light-dusk"), ("custom", "drift-mono"), ("pure", "first-light")):
        settings(f"P.choose_look(dict(prefs, keep_wallpaper=False), '{look}')")
        s = when(lambda s: s["look"] == look and s["wallpapers"] == [os.path.join(env["MOCHI_WALLPAPERS"], wallpaper + ".jpg")])
        check(s["look"] == look and s["wallpapers"][0].endswith(wallpaper + ".jpg"), f"look {look}: colours and wallpaper change live")
        time.sleep(1)
        shot("look-" + look)
    check(s["dark"] is False, "back to light")

    wide = s["dock_bounds"][0]
    settings("{'dock_size': 40}")
    slim = when(lambda s: s["dock_bounds"][0][2] < wide[2] - 20)["dock_bounds"][0]
    check(slim[2] < wide[2] and slim[3] < wide[3], f"dock size: smaller icons, smaller dock ({wide} -> {slim})")
    settings("{'dock_position': 'left'}")
    side = when(lambda s: s["dock_bounds"][0][3] > s["dock_bounds"][0][2])["dock_bounds"][0]
    time.sleep(.5)
    shot("dock-left")
    check(side[3] > side[2] and side[0] < 30, f"dock position: stands at the left edge ({side})")
    settings("{'dock_position': 'bottom', 'dock_autohide': True}")
    check(when(lambda s: s["dock_hidden"][0] == 1)["dock_hidden"][0] == 1, "hide the dock: it slides away")
    settings("{'dock_autohide': False, 'dock_size': 52}")
    check(when(lambda s: s["dock_hidden"][0] == 0)["dock_hidden"][0] == 0, "and comes back")

    # The glass of the bar and the dock, as thin as it gets, on a wallpaper full of small stars. There is no
    # compositor here that softens anything: the shell shows the soft wallpaper itself.
    check(s["frost"] == [[True, True]], f"the bar and the dock soften the wallpaper themselves ({s['frost']})")
    settings("{'dock_autohide': True}")
    check(when(lambda s: s["frost"] == [[True, False]])["frost"] == [[True, False]], "a dock that hides comes out over windows: not there")
    settings("{'dock_autohide': False, 'blur_off': True, 'wallpaper': 'eclipse', 'glass': {'all': {'opacity': -100}}}")
    s = when(lambda s: s["frost"] == [[False, False]] and s["wallpapers"][0].endswith("eclipse.jpg"))
    check(s["frost"] == [[False, False]], "blur off: nothing is softened")
    settings("{'blur_off': False}")
    when(lambda s: s["frost"] == [[True, True]] and s["dock_hidden"][0] == 0)
    time.sleep(1.5)
    shot("glass-thin")
    s = state()                             # asked now, when the dock has stopped sliding
    dx, dy, dw, _dh = s["dock_at"][0]
    pieces = {"bar": (330, 4, 300, 30), "dock": (dx + 26, dy + 3, dw - 52, 4), "bare": (330, 60, 300, 400)}
    seen = {k: round(sharpest(picture("glass-thin", *place)), 1) for k, place in pieces.items()}
    check(seen["bare"] > 25 and seen["bar"] < 4 and seen["dock"] < 4, f"0%: thin, but frosted; no star is sharp behind the glass ({seen})")
    check(abs(s["alpha"]["dock"] - .15) < .001 and s["alpha"]["bar"] >= .15, f"0% is the thinnest glass, not none ({s['alpha']})")
    action("test", "menu:mochi")
    s = when(lambda s: s["popups"]["menu"])
    time.sleep(.6)
    shot("menu-over-icons")
    check(s["on"]["menu"] == ["over"], f"where nobody says what is behind a menu (no Hyprland here), it takes the more solid glass ({s['on']})")
    action("test", "menu:mochi")
    when(lambda s: not s["popups"]["menu"])
    settings("{'wallpaper': 'first-light', 'glass': {}}")
    when(lambda s: s["wallpapers"][0].endswith("first-light.jpg") and s["alpha"]["dock"] > .2)

    # A page of Quick Settings opened from the bar is simply there; it doesn't slide in over the main page.
    for page in ("sound-out", "wifi"):
        action("test", "page:" + page)
        s = state()
        check(s["popups"]["quick"] and s["page"] == [page, False], f"bar: opens the {page} page directly ({s['page']})")
        time.sleep(.4)
        action("quick-settings")
        when(lambda s: not s["popups"]["quick"])
    action("quick-settings")
    check(when(lambda s: s["popups"]["quick"])["page"] == ["main", False], "Quick Settings: opens with its main page again")
    action("quick-settings")
    when(lambda s: not s["popups"]["quick"])

    # A bar icon's hint goes away when a panel opens: it would lie on the panel's title.
    def title(name):
        return picture(name, 1240, 44, 340, 60)

    action("test", "where:Notifications")
    bell = state()["spot"]
    hand.move(800, 600)
    time.sleep(1)
    shot("hint-none")
    action("notifications")
    when(lambda s: s["popups"]["notifications"])
    time.sleep(1)
    shot("hint-panel")
    action("notifications")
    when(lambda s: not s["popups"]["notifications"])
    hand.move(*bell)
    time.sleep(1.6)
    shot("hint-shown")
    action("notifications")
    when(lambda s: s["popups"]["notifications"])
    time.sleep(1.2)
    shot("hint-gone")
    there, left = differs(title("hint-none"), title("hint-shown")), differs(title("hint-panel"), title("hint-gone"))
    check(there > 300 and left < 20, f"a bar icon's hint shows, and makes way for a panel ({there} pixels, then {left})")
    action("notifications")
    when(lambda s: not s["popups"]["notifications"])
    hand.move(800, 600)

    settings("{'bar_right': ['clock', 'search', 'quick'], 'bar_left': ['menu', 'app'], 'bar_height': 48}")
    s = when(lambda s: "quick" in s["bars"][0]["modules"])
    time.sleep(.4)
    shot("bar-changed")
    check(s["bars"][0]["modules"] == ["menu", "app", "workspaces", "clock", "search", "quick"], f"top bar: modules move and go ({s['bars'][0]['modules']})")
    run(sys.executable, "-c", "import sys; sys.path.insert(0, %r)\nimport mochi_prefs as P\nP.restore('topbar')" % PYDIR, env=env)
    check("user" in when(lambda s: "user" in s["bars"][0]["modules"])["bars"][0]["modules"], "Restore defaults brings the top bar back")

    settings("{'high_contrast': True, 'reduced_motion': True}")
    s = when(lambda s: s["alpha"]["quick"] >= .97)
    check(s["alpha"]["quick"] >= .97 and not s["motion"]["on"], "high contrast makes panels solid; reduce motion stops movement")
    action("quick-settings")
    when(lambda s: s["popups"]["quick"])
    time.sleep(.4)
    shot("high-contrast")
    action("quick-settings")
    settings("{'high_contrast': False, 'reduced_motion': False, 'widgets': {'monitor': True, 'clock': True}}")
    when(lambda s: s["alpha"]["quick"] < .9)
    time.sleep(2.5)
    shot("widgets")

    print("== 1b. Mochi Settings changes the running desktop")
    answer = os.path.join(OUT, "settings-answer.json")
    said = {"count": 0}
    # A pretend system behind the pages that change the real one; its tools say what the real ones said.
    from test_features import TOOLS
    machine = tempfile.mkdtemp(prefix="mochi-machine-")
    for name in ("bin", "have", "on", "unknown", "flatpaks"):
        os.mkdir(os.path.join(machine, name))
    for name, does in {**TOOLS, "nautilus": "", "pkexec": f'shift; exec {sys.executable} {ROOT}/rootfs/usr/bin/mochi-features "$@"'}.items():
        with open(os.path.join(machine, "bin", name), "w") as fh:
            fh.write(f'#!/bin/bash\necho "{name} $*" >> "$W/log"\n{does}\n')
        os.chmod(fh.name, 0o755)
    window = start([sys.executable, os.path.join(HERE, "drive_settings.py"), answer], "settings.log", {
        "W": machine, "PATH": os.path.join(machine, "bin") + ":" + env["PATH"], "FIXTURES": os.path.join(HERE, "fixtures"), "MOCHI_PYTHON": PYDIR, "MOCHI_FEATURES_TEST": "1",
        "MOCHI_FEATURES_STATE": machine + "/run/state.json", "MOCHI_FEATURES_ADDED": machine + "/added.json", "MOCHI_FEATURES_LOG": machine + "/log.txt",
        "MOCHI_FLATPAKS": machine + "/flatpaks", "CRASHED": '[{"time": 1766800000000000, "pid": 5, "sig": 11, "exe": "/usr/bin/showtime"}]'})

    def do(command, wait=.25):
        """Press something in Settings; returns what the window shows afterwards."""
        run("gdbus", "call", "--session", "--dest", "org.mochi.Settings", "--object-path", "/org/mochi/Settings",
            "--method", "org.gtk.Actions.Activate", "test", f"[<{json.dumps(command)}>]", "{}", env=env)

        def answered():
            try:
                with open(answer) as fh:
                    new = json.load(fh)
            except (OSError, ValueError):
                return False
            if new["count"] <= said["count"]:
                return False
            said.update(new)
            return True
        wait_for(answered, 6)
        if not said.get("ok") or said.get("error"):
            check(False, f"Settings: {command} ({said.get('error') or 'no such control'})")
        time.sleep(wait)
        return dict(said)

    def works(command, cond, what):
        """A control does what it says, on the desktop that is running."""
        do(command)
        check(cond(when(cond)), f"Settings: {what}")

    wait_for(lambda: run("gdbus", "call", "--session", "--dest", "org.mochi.Settings", "--object-path", "/org/mochi/Settings",
                         "--method", "org.gtk.Actions.Activate", "test", "[<'look:'>]", "{}", env=env).returncode == 0, 20)
    time.sleep(1)
    do("page:appearance", 1)
    works("press:Dark Graphite", lambda s: s["look"] == "graphite", "Appearance: a look")
    works("press:Mode: Light", lambda s: not s["dark"], "Appearance: light and dark")
    black = state()["accent"]
    works("press:Accent colour: Green", lambda s: s["look"] == "custom" and s["prefs"]["custom"]["accent"] == "green" and s["accent"] != black,
          "Appearance: accent colour")
    works("press:Glass tint: Purple", lambda s: s["prefs"]["custom"]["tint"] == "purple", "Appearance: glass tint")
    works("press:Icons: Colour", lambda s: s["icons"] == "colour", "Appearance: icon style")
    shot("settings-appearance")
    works("press:Restore defaults", lambda s: s["look"] == "pure", "Appearance: Restore defaults")
    works("press:Undo", lambda s: s["look"] == "custom", "Undo brings one's own choice back")
    works("press:Restore defaults", lambda s: s["look"] == "pure", "and away again")
    do("page:glass", 1)
    before = state()
    works("slide:Opacity=90", lambda s: s["alpha"]["quick"] > before["alpha"]["quick"] + .1, "Glass: opacity of everything")
    do("press:Dock")
    works("slide:Opacity=20", lambda s: s["alpha"]["dock"] < before["alpha"]["dock"] and s["alpha"]["quick"] > before["alpha"]["quick"] + .1,
          "Glass: opacity of one part")
    works("flip:Reduce transparency", lambda s: s["alpha"]["quick"] >= .95, "Glass: reduce transparency")
    shot("settings-glass")
    works("press:Restore defaults", lambda s: s["alpha"] == before["alpha"], "Glass: Restore defaults")
    do("page:wallpaper", 1.5)
    works("press:Eclipse", lambda s: s["wallpapers"][0].endswith("eclipse.jpg"), "Wallpaper: choosing a picture")
    works("press:Fit: Crop", lambda s: s["prefs"]["wallpaper_fit"] == "crop", "Wallpaper: fit")
    works("slide:Zoom=200", lambda s: s["prefs"]["wallpaper_zoom"] == 200, "Wallpaper: zoom of the crop")
    works("slide:Dim=30", lambda s: s["prefs"]["wallpaper_dim"] == 30, "Wallpaper: dim")
    works("press:Lock screen: Its own", lambda s: s["prefs"]["lock_wallpaper"] == "eclipse", "Wallpaper: the lock screen gets its own")
    works("press:Silver Forms", lambda s: s["prefs"]["lock_wallpaper"] == "silver-forms" and s["prefs"]["wallpaper"] == "eclipse",
          "Wallpaper: and then a picture for it")
    check(wait_for(lambda: "silver-forms" in text_of(".config/mochi/hyprlock.conf")), "the lock screen's file has that picture")
    shot("settings-wallpaper")
    works("press:Restore defaults", lambda s: s["wallpapers"][0].endswith("first-light.jpg") and s["prefs"]["lock_wallpaper"] == "",
          "Wallpaper: Restore defaults")
    do("page:topbar", 1)
    works("press:Show Weather", lambda s: "weather" in s["bars"][0]["modules"], "Top bar: a hidden module comes out")
    works("flip:Show seconds", lambda s: s["bars"][0]["clock"].count(":") == 2, "Top bar: seconds")
    clocks = [state()["bars"][0]["clock"] for _ in range(4) if not time.sleep(.7)]
    check(len(set(clocks)) >= 3, f"and they count at once ({clocks})")
    # Many parts, big letters, a small screen: the least important ones step aside, and nothing is beyond the edge.
    settings("dict(bar_right=['monitor', 'weather', 'search', 'ai', 'network', 'bluetooth', 'sound', 'battery', 'notifications', 'clock', 'user'], bar_workspaces='names', "
             "workspace_names={'1': 'Work', '2': 'Music', '3': 'Photos', '4': 'Games'})")
    run("gsettings", "set", "org.gnome.desktop.interface", "text-scaling-factor", "1.5", env=env)
    run("wlr-randr", "--output", "HEADLESS-1", "--custom-mode", "960x540", env=env)
    b = when(lambda s: "weather" in s["bars"][0]["gone"] and s["bars"][0]["wants"] <= 960, 12)["bars"][0]
    check(b["wants"] <= 960 and "weather" in b["gone"] and not {"clock", "user", "network", "sound", "notifications"} & set(b["gone"]),
          f"a small screen and big letters: the bar fits, and the clock and the power button are there (it wants {b['wants']} px; gone: {b['gone']})")
    shot("bar-small")
    run("gsettings", "set", "org.gnome.desktop.interface", "text-scaling-factor", "1.0", env=env)
    run("wlr-randr", "--output", "HEADLESS-1", "--custom-mode", "1600x900", env=env)
    b = when(lambda s: not s["bars"][0]["gone"], 12)["bars"][0]
    check(not b["gone"], f"and with room again everything is back ({b['gone']})")
    works("press:Date: Hidden", lambda s: s["bars"][0]["clock"][:1].isdigit() and " Dec" not in s["bars"][0]["clock"], "Top bar: no date")
    works("press:Workspaces: Dots", lambda s: s["prefs"]["bar_workspaces"] == "dots", "Top bar: workspaces as dots")
    works("slide:Bar height=52", lambda s: s["prefs"]["bar_height"] == 52, "Top bar: height")
    shot("settings-topbar")
    works("press:Restore defaults", lambda s: "weather" not in s["bars"][0]["modules"], "Top bar: Restore defaults")
    do("page:dock", 1)
    size = state()["dock_bounds"][0]
    works("slide:Icon size=64", lambda s: s["dock_bounds"][0][3] > size[3] + 8, "Dock: icon size")
    works("press:Position: Right", lambda s: s["prefs"]["dock_position"] == "right" and s["dock_bounds"][0][3] > s["dock_bounds"][0][2],
          "Dock: position")
    works("press:Remove Files from the dock", lambda s: "org.gnome.Nautilus" not in [k["key"] for k in s["dock_spots"][0]],
          "Dock: taking an app out")
    shot("settings-dock")
    works("press:Mochi's apps", lambda s: "org.gnome.Nautilus" in [k["key"] for k in s["dock_spots"][0]], "Dock: Mochi's own apps again")
    works("press:Restore defaults", lambda s: s["dock_bounds"][0] == size, "Dock: Restore defaults")
    do("page:motion", 1)
    works("flip:Reduce motion", lambda s: not s["motion"]["on"], "Motion: reduce motion")
    works("flip:Reduce motion", lambda s: s["motion"]["on"], "Motion: and back")
    works("slide:Speed=2", lambda s: s["motion"]["speed"] == 2, "Motion: speed")
    works("flip:Dock", lambda s: s["motion"]["parts"]["dock"] is False, "Motion: one kind of movement off")
    works("flip:Icons", lambda s: s["motion"]["parts"]["icons"] is False and not s["motion"]["parts"]["dock"], "Motion: the icons that move, off")
    works("flip:Icons", lambda s: s["motion"]["parts"]["icons"], "Motion: and on again")
    do("press:Restore defaults")
    do("page:access", 1)
    works("flip:High contrast", lambda s: s["alpha"]["quick"] >= .97, "Accessibility: high contrast")
    do("press:Text size: 125%")
    check(wait_for(lambda: "1.25" in run("gsettings", "get", "org.gnome.desktop.interface", "text-scaling-factor", env=env).stdout),
          "Settings: Accessibility: bigger text, for every GTK app")
    do("press:Bigger pointer: Large")
    check(wait_for(lambda: "32" in run("gsettings", "get", "org.gnome.desktop.interface", "cursor-size", env=env).stdout
                   or "36" in run("gsettings", "get", "org.gnome.desktop.interface", "cursor-size", env=env).stdout),
          "Settings: Accessibility: bigger pointer")
    works("flip:Low-resource mode", lambda s: s["prefs"]["performance"] == "low" and s["motion"]["speed"] > 1 and s["blur"], "Accessibility: low-resource mode")
    shot("settings-access")
    works("press:Restore defaults", lambda s: s["alpha"]["quick"] < .9 and s["prefs"]["performance"] == "auto", "Accessibility: Restore defaults")
    check(wait_for(lambda: "1.0" in run("gsettings", "get", "org.gnome.desktop.interface", "text-scaling-factor", env=env).stdout),
          "Settings: Accessibility: normal text again")
    text_size = lambda: run("gsettings", "get", "org.gnome.desktop.interface", "text-scaling-factor", env=env).stdout
    do("press:Text size: 125%")
    check(wait_for(lambda: "1.25" in text_size()) and do("press:Restore defaults")["ok"] and wait_for(lambda: "1.0" in text_size()), "it is offered, too, when nothing but the size of the text was changed")
    check(do("press:Undo")["ok"] and wait_for(lambda: "1.25" in text_size()), "and Undo makes it big again")
    do("press:Restore defaults")
    check(wait_for(lambda: "1.0" in text_size()), "and back")
    found = do("find:wifi")
    check(found["pages"] == ["network"] and not found["groups"], f"Settings: typing 'wifi' leaves the Network page ({found['pages']})")
    found = do("find:")
    check(len(found["groups"]) == 12 and not found["pages"], f"Settings: the list shows Home and eleven groups ({found['groups']})")
    lost, wide = [], set()
    for key, title, _symbol, tabs in mochi_pages.GROUPS:
        seen = [do("group:" + key, .4)]
        for tab in tabs[1:]:
            seen.append(do(f"press:{title}: {mochi_pages.TABS.get(tab, mochi_pages.TITLES[tab])}", .4))
        opened = [s["page"] for s in seen]
        lost += [f"{title}: {opened}"] if opened != list(tabs) else []
        wide |= {s["side"] for s in seen}
        if key in ("look", "system"):
            shot("settings-group-" + key)
    check(not lost, f"Settings: every page is a tab of its group ({'; '.join(lost) or 'all 24'})")
    check(len(wide) == 1, f"Settings: the list on the left stays as wide as it is ({wide})")
    # The pages about the whole system: what they show is what its services say, before and after.
    def tells(what, *words, seconds=15):
        """The open page says all this, soon."""
        got = {}

        def there():
            got.update(do("chosen:", .2))
            return all(any(w in line for line in got["says"]) for w in words)
        check(bool(wait_for(there, seconds)), f"{what} ({[w for w in words if not any(w in line for line in got['says'])] or 'all there'})")
        return got
    page = do("page:power", 1)
    check("Switch the screen off" in page["resting"] and "Not in safe graphics" in page["says"], "Settings: Power says what the safe session can't do, and doesn't offer it")
    works("pick:Sleep=30 minutes", lambda s: s["prefs"]["sleep_after"] == 30, "Power: sleeps by itself")
    works("flip:Ask for the password afterwards", lambda s: s["prefs"]["ask_again"] is False, "Power: no password afterwards")
    check(wait_for(lambda: "systemctl suspend" in text_of(".config/mochi/hypridle.conf")), "the desktop has written it down for hypridle")
    shot("settings-power")
    works("press:Restore defaults", lambda s: s["prefs"]["sleep_after"] == 0 and s["prefs"]["ask_again"], "Power: Restore defaults")
    check(wait_for(lambda: not os.path.exists(os.path.join(home, ".config/mochi/hypridle.conf"))), "and with nothing to wait for that file is gone")
    do("page:privacy", .8)
    tells("Settings: Privacy: the firewall is off and says what that means; what crashed", "Off: other devices in the network", "Memory fault", "SIGSEGV")
    do("flip:Firewall", 1)
    tells("Settings: Privacy: switched on, it says what it lets through", "except for: finding it by its name")
    check(os.path.exists(machine + "/on/firewalld.service"), "Settings: Privacy: the switch turns the real service on")
    shot("settings-privacy")
    do("page:updates", .8)
    do("flip:Install updates by themselves", 1)
    check(os.path.exists(machine + "/on/dnf5-automatic.timer"), "Settings: Updates: and this one the timer that installs them")
    tells("Settings: Updates: says that there is no newer firmware", "No newer firmware for this PC")
    shot("settings-updates")
    do("page:features", .8)
    tells("Settings: More Features: everything with its size", "Printers of the last ten years", "About 11 MB to download, 38 MB on the disk.")
    shot("settings-features")
    do("press:Install Scanning", 1.2)
    asked = do("chosen:", .3)["dialog"]
    check("Install Scanning?" in asked and any("11 MB to download, 38 MB on the disk" in w for w in asked), f"Settings: More Features: first the real numbers, then the question ({asked})")
    shot("settings-features-question")
    do("press:Install", .6)
    tells("Settings: More Features: it is installed, and can be opened", "with drivers for scanners by cable or in your network. Installed.")
    check(do("chosen:")["ok"] and os.path.exists(machine + "/have/simple-scan"), "the real package is there")
    do("press:Remove Scanning", 1.2)
    check("Remove Scanning?" in do("chosen:", .3)["dialog"], "Settings: More Features: removing asks, too")
    do("press:Remove", .6)
    tells("Settings: More Features: and it is gone again", "scanners by cable or in your network. About 11 MB")
    check(not os.path.exists(machine + "/have/simple-scan"), "so is the package")
    do("page:network", .6)
    do("type:Open a shared folder=\\\\PC\\My Music", .8)
    with open(machine + "/log") as fh:
        check("nautilus --new-window smb://PC/My%20Music" in fh.read(), "Settings: Network: \\\\PC\\Folder, as Windows writes it, opens in Files")
    shot("settings-network")
    for page in ("home", "icons", "network", "bluetooth", "sound", "display", "notifications", "power", "keyboard", "storage", "apps",
                 "users", "datetime", "ai", "aiboost", "graphics", "about"):
        got = do("page:" + page, .4)
        check(got["page"] == page and len(got["says"]) > 1, f"Settings: the {page} page opens and says something")
        if page in ("home", "about", "keyboard"):
            shot("settings-" + page)
    # On a small screen the window shrinks after it has opened: the open page (now the last one) stays in sight.
    do("size:420=560", 1)
    shot("settings-narrow")
    do("size:900=480", 1)
    top, foot, high = do("chosen:")["value"]
    check(top >= 0 and foot <= high < 480, f"Settings: a smaller window doesn't cut the open page off in the list ({top}-{foot} of {high})")
    do("done:")
    check(wait_for(lambda: window.poll() is not None), "Settings: closes")
    log_is_clean("settings.log", "Settings")

    # Real windows: the dock and the bar show what labwc says.
    a = start(["foot", "-T", "First", "-a", "org.gnome.Ptyxis", "sleep", "90"], "foot1.log")
    when(lambda s: any("Terminal — running" in d for d in s["docks"][0]))
    b = start(["foot", "-T", "Second", "-a", "org.gnome.Ptyxis", "sleep", "90"], "foot2.log")
    s = when(lambda s: any("2 windows" in d for d in s["docks"][0]))
    check("Terminal — running, 2 windows, focused" in s["docks"][0], f"dock: two real windows of one app ({[d for d in s['docks'][0] if 'running' in d]})")
    check(s["bars"][0]["app_name"] == "Terminal", "top bar: the name of the app in front")
    time.sleep(.6)
    shot("windows")
    action("minimise")
    s = when(lambda s: any("1 minimised" in d for d in s["docks"][0]))
    check(any("1 minimised" in d for d in s["docks"][0]), "minimise: the window goes into the dock")
    action("minimise")
    when(lambda s: any("2 minimised" in d for d in s["docks"][0]))
    action("test", "dock:org.gnome.Ptyxis")
    s = when(lambda s: any("1 minimised" in d and "focused" in d for d in s["docks"][0]))
    check(any("1 minimised" in d and "focused" in d for d in s["docks"][0]), "clicking its icon brings one back")

    # Icons that grow move apart, and a hand doesn't always meet one. Between two of them a click means the one that is named.
    def beside(key):
        """In the gap at the right of an icon, nearer to it than to the next: the icons move under the mouse, so look again."""
        s = state()
        size, (top, high) = s["prefs"]["dock_size"], s["dock_at"][0][1::2]
        y = top + high // 2
        x = next(i["at"] for i in s["dock_spots"][0] if i["key"] == key)
        for _ in range(12):
            hand.move(x, y)
            time.sleep(.3)
            row = state()["dock_spots"][0]
            n = [i["key"] for i in row].index(key)
            ends, begins = (row[n]["at"] + size * row[n]["scale"] / 2, row[n + 1]["at"] - size * row[n + 1]["scale"] / 2)
            if ends + 1 < x < (ends + begins) / 2:
                return x, y, round(begins - ends, 1), row[n]["scale"]
            x = round(ends + 2)
        return None
    spot = beside("org.gnome.Ptyxis")
    check(bool(spot) and spot[3] > 1.1, f"dock: there is a gap beside a big icon ({spot})")
    if spot:
        click(*spot[:2])
        s = when(lambda s: not any("minimised" in d for d in s["docks"][0] if d.startswith("Terminal")), 4)
        check(not any("minimised" in d for d in s["docks"][0] if d.startswith("Terminal")), "dock: a click in it counts for the icon whose name is shown")
    hand.move(800, 300)
    for p in (a, b):
        p.terminate()
    check(not any("running" in d for d in when(lambda s: not any("running" in d for d in s["docks"][0]))["docks"][0]),
          "closed windows leave the dock")

    # A picture of one's own, and the desktop folder.
    run("grim", os.path.join(home, "Pictures", "mine.png"), env=env)
    settings("{'wallpaper': '%s'}" % os.path.join(home, "Pictures", "mine.png"))
    s = when(lambda s: s["wallpapers"][0].endswith("mine.png"))
    check(s["wallpapers"][0].endswith("mine.png"), "a picture of your own as wallpaper")
    os.remove(os.path.join(home, "Pictures", "mine.png"))
    action("reload")
    s = when(lambda s: s["wallpapers"][0].endswith("first-light.jpg"))
    check(s["wallpapers"][0].endswith("first-light.jpg"), "when that picture is gone, Mochi's own shows instead of nothing")
    check(shell.poll() is None, "the shell is still running after all of that")
    shell.terminate()
    check(wait_for(lambda: shell.poll() is not None), "the shell stops when asked")
    log_is_clean("shell.log", "shell")

    print("== 2. pretend network, battery and power modes")
    try:
        import dbus
        import dbusmock
        from dbusmock.templates.networkmanager import DeviceState, InfrastructureMode, NM80211ApSecurityFlags
    except ImportError:
        print("  skip  python3-dbusmock is not installed")
    else:
        fakes = dbusmock.DBusTestCase
        fakes.setUpClass()
        fakes.start_system_bus()
        nm_log = open(os.path.join(OUT, "nm.log"), "w")
        nm, nm_obj = fakes.spawn_server_template("networkmanager", {}, stdout=nm_log)
        up, up_obj = fakes.spawn_server_template("upower", {"OnBattery": True}, stdout=subprocess.DEVNULL)
        pp, _pp_obj = fakes.spawn_server_template("power_profiles_daemon", {}, stdout=subprocess.DEVNULL)
        login_log = open(os.path.join(OUT, "logind.log"), "w")
        login, _login_obj = fakes.spawn_server_template("logind", {}, stdout=login_log)
        bz, bz_obj = fakes.spawn_server_template("bluez5", {}, stdout=subprocess.DEVNULL)
        fake_bz = dbus.Interface(bz_obj, "org.bluez.Mock")
        fake_bz.AddAdapter("hci0", "test-pc")
        buds = "AA:BB:CC:DD:EE:01"
        fake_bz.AddDevice("hci0", buds, "Mochi Buds")
        fake_bz.PairDevice("hci0", buds)
        procs += [nm, up, pp, login, bz]
        fake_nm = dbus.Interface(nm_obj, dbusmock.MOCK_IFACE)
        wifi = fake_nm.AddWiFiDevice("wifi0", "wlan0", DeviceState.DISCONNECTED)
        for ap, ssid, strength, sec in (("ap1", "HomeNet", 82, "NM_802_11_AP_SEC_KEY_MGMT_PSK"),
                                        ("ap2", "Cafe", 40, "NM_802_11_AP_SEC_NONE")):
            fake_nm.AddAccessPoint(wifi, ap, ssid, "00:11:22:33:44:" + ap[-1] * 2, InfrastructureMode.NM_802_11_MODE_INFRA,
                                   5180, 54000, strength, getattr(NM80211ApSecurityFlags, sec))
        dbus.Interface(up_obj, dbusmock.MOCK_IFACE).SetupDisplayDevice(2, 2, 78.0, 0.0, 0.0, 0.0, 14400, 0, True, "x", 0)
        env["DBUS_SYSTEM_BUS_ADDRESS"] = os.environ["DBUS_SYSTEM_BUS_ADDRESS"]
        shell = start([sys.executable, os.path.join(ROOT, "rootfs/usr/bin/mochi-shell")], "shell2.log")
        wait_for(lambda: action("test", "state"), 25)
        s = when(lambda s: s["bars"] and s["bars"][0]["battery"]["visible"] and s["quick"]["wifi"]["available"], 12)
        check("78%" in s["bars"][0]["battery"]["text"], f"bar: the battery's real charge ({s['bars'][0]['battery']['text']})")
        check(s["quick"]["wifi"]["available"] and s["quick"]["wifi"]["on"] and s["quick"]["wifi"]["subtitle"] == "Not connected",
              f"Wi-Fi tile: on, not connected ({s['quick']['wifi']})")
        check(s["quick"]["profile"]["subtitle"] == "Balanced", "power mode tile: the service's own mode")
        action("test", "click:profile")
        s = when(lambda s: s["quick"]["profile"]["subtitle"] not in ("Balanced", "Working…"))
        check(s["quick"]["profile"]["subtitle"] in ("Performance", "Power saver"), f"one click: the next mode ({s['quick']['profile']})")

        # Every state of the services, and the icon that goes with it.
        def shows(part, icon, what, busy=False, tile=None, says=None):
            """The icon in the top bar (or on a switch), at rest or moving for as long as something is under way."""
            def there(s):
                seen = s["quick"][tile] if tile else s["bars"][0]["icons"][part]
                return seen["icon"] == icon and seen["busy"] == busy and seen["moves"] == busy and (says is None or s["quick"][tile]["subtitle"] == says)
            s = when(there)
            check(there(s), f"{what} ({s['quick'][tile] if tile else s['bars'][0]['icons'][part]})")
        nm_props = dbus.Interface(nm_obj, dbusmock.MOCK_IFACE)

        def device(path, **changes):
            for name, value in changes.items():
                nm_props.SetProperty(path, "org.freedesktop.NetworkManager.Device" + (".Wireless" if name == "ActiveAccessPoint" else ""), name, value)
        shows("network", "wifi-x", "Wi-Fi on, but not connected: the bar says so")
        shows(None, "wifi-x", "and the switch, too", tile="wifi", says="Not connected")
        device(wifi, State=dbus.UInt32(50))
        shows("network", "wifi-none", "joining a network: the arcs go round", busy=True)
        action("quick-settings")
        shows(None, "wifi-none", "on the switch, too, when the panel opens", busy=True, tile="wifi", says="Connecting…")
        shot("icons-joining")
        action("quick-settings")
        shows(None, "wifi-none", "and with the panel closed nothing moves there", tile="wifi", says="Connecting…")
        ap = "/org/freedesktop/NetworkManager/AccessPoint/ap1"
        dbus.Interface(fakes.get_dbus(system_bus=True).get_object("org.freedesktop.NetworkManager", wifi), dbusmock.MOCK_IFACE).AddProperty(
            "org.freedesktop.NetworkManager.Device.Wireless", "ActiveAccessPoint", dbus.ObjectPath("/"))
        device(wifi, ActiveAccessPoint=dbus.ObjectPath(ap), State=dbus.UInt32(100))
        shows("network", "wifi-high", "joined: they stop, and show how strong it is")
        shows(None, "wifi-high", "the switch says which network", tile="wifi", says="HomeNet")

        # A hotel's network: connected, but it wants a sign-in before anything works.
        def messages():
            return run("makoctl", "list", env=env).stdout

        def internet(how):
            nm_props.SetProperty("/org/freedesktop/NetworkManager", "org.freedesktop.NetworkManager", "Connectivity", dbus.UInt32(how))
        internet(2)
        check(wait_for(lambda: "HomeNet wants you to sign in" in messages() and "Open the page" in messages(), 6), f"a network that wants a sign-in: a message with a button ({messages()[-160:]})")
        action("test", "page:wifi")
        s = when(lambda s: "Sign in to this network" in s["page_says"])
        check("Sign in to this network" in s["page_says"] and "HomeNet wants you to sign in first." in s["page_says"], f"the panel says it, too ({s['page_says'][:6]})")
        shot("wifi-sign-in")
        internet(4)
        check(wait_for(lambda: "wants you to sign in" not in messages(), 6), "signed in: the message goes away by itself")
        s = when(lambda s: "Sign in to this network" not in s["page_says"])
        check("Sign in to this network" not in s["page_says"], "and so does the button")
        action("quick-settings")
        when(lambda s: not s["popups"]["quick"])
        nm_props.SetProperty(ap, "org.freedesktop.NetworkManager.AccessPoint", "Strength", dbus.Byte(30))
        device(wifi, State=dbus.UInt32(100))
        shows("network", "wifi-low", "a weak signal: only the smallest arc is full")
        shot("icons-wifi-low")
        action("test", "click:wifi")
        shows(None, "wifi-slash", "Wi-Fi switched off with its switch: crossed out", tile="wifi", says="Off")
        action("test", "click:wifi")
        shows(None, "wifi-low", "and on again", tile="wifi", says="HomeNet")
        device(wifi, State=dbus.UInt32(30), ActiveAccessPoint=dbus.ObjectPath("/"))
        for percent, state_, icon in ((55, 2, "battery-medium"), (30, 2, "battery-low"), (7, 2, "battery-warning"), (7, 1, "battery-charging"), (100, 4, "battery-full"), (78, 2, "battery-high")):
            dbus.Interface(up_obj, dbusmock.MOCK_IFACE).SetupDisplayDevice(2, state_, float(percent), 0.0, 0.0, 0.0, 14400, 0, True, "x", 0)
            shows("battery", icon, f"battery at {percent}%{', charging' if state_ == 1 else ''}")
        wide = set()
        for percent, state_, seconds in ((100, 4, 0), (42, 2, 7560), (64, 1, 38700), (7, 2, 540)):
            dbus.Interface(up_obj, dbusmock.MOCK_IFACE).SetupDisplayDevice(2, state_, float(percent), 0.0, 0.0, 0.0, seconds if state_ == 2 else 0,
                                                                           seconds if state_ == 1 else 0, True, "x", 0)
            when(lambda s: f"{percent}%" in s["bars"][0]["battery"]["text"])
            action("quick-settings")
            when(lambda s: s["popups"]["quick"])
            time.sleep(.6)
            wide.add(state()["at"]["quick"][2])
            shot(f"battery-{percent}")
            action("quick-settings")
            when(lambda s: not s["popups"]["quick"])
        check(wide == {336}, f"Quick Settings are as wide with a battery as without one, whatever it says ({wide})")
        dbus.Interface(up_obj, dbusmock.MOCK_IFACE).SetupDisplayDevice(2, 2, 78.0, 0.0, 0.0, 0.0, 14400, 0, True, "x", 0)
        shows("bluetooth", "bluetooth", "Bluetooth is on")
        # Headphones that take their time, and then can't be reached; and again, and then they can.
        dev = dbus.Interface(fakes.get_dbus(system_bus=True).get_object("org.bluez", "/org/bluez/hci0/dev_" + buds.replace(":", "_")), dbusmock.MOCK_IFACE)
        action("test", "page:bt")
        for end, says in (("raise dbus.exceptions.DBusException('br-connection-page-timeout', name='org.bluez.Error.Failed')", "Couldn't reach the device. Is it on and close by?"),
                          ("self.UpdateProperties('org.bluez.Device1', {'Connected': True})", "Connected: Mochi Buds.")):
            dev.AddMethod("org.bluez.Device1", "Connect", "", "", "import time; time.sleep(3); " + end)
            when(lambda s: "Not connected" in s["page_says"])
            action("test", "press:Mochi Buds")
            s = when(lambda s: "Connecting…" in s["page_says"] and s["bars"][0]["icons"]["bluetooth"]["moves"], 3)
            check("Connecting…" in s["page_says"] and "Connecting Mochi Buds…" in s["page_says"], f"headphones are being connected: the list says so ({s['page_says']})")
            sign = s["bars"][0]["icons"]["bluetooth"]
            check(sign == {"icon": "bluetooth", "moves": True, "busy": True}, f"and the sign in the bar sends something out ({sign})")
            shot("bluetooth-connecting")
            when(lambda s, says=says: says in s["page_says"], 8)
            time.sleep(1.5)
            s = state()
            check(says in s["page_says"] and "Connecting…" not in s["page_says"], f"then it says how that ended, and goes on saying it ({s['page_says']})")
            check(s["at"]["quick"][2] == 336, f"the panel is as wide as before ({s['at']['quick']})")
            shot("bluetooth-ended")
        # New devices are found and paired in the same place. This BlueZ asks its questions like the real one: from inside "Pair".
        speaker, keys, beacon = "AA:BB:CC:DD:EE:02", "AA:BB:CC:DD:EE:03", "AA:BB:CC:DD:EE:04"
        system = fakes.get_dbus(system_bus=True)
        owners = [n for n in system.list_names() if n.startswith(":") and system.get_object("org.freedesktop.DBus", "/", introspect=False).GetConnectionUnixProcessID(
            n, dbus_interface="org.freedesktop.DBus") == shell.pid]

        def comes(address, name, question):
            """A new device appears, and asks this when it is being paired."""
            fake_bz.AddDevice("hci0", address, name)
            path = "/org/bluez/hci0/dev_" + address.replace(":", "_")
            dbus.Interface(system.get_object("org.bluez", path), dbusmock.MOCK_IFACE).AddMethod("org.bluez.Device1", "Pair", "", "", f"""import dbus
for name in {[str(n) for n in owners]}:
    agent = dbus.Interface(dbus.SystemBus(private=True).get_object(name, '/org/mochi/bluetooth/agent', introspect=False), 'org.bluez.Agent1')
    try:
        said = agent.{question}
        break
    except dbus.exceptions.DBusException as err:
        if 'Unknown' not in err.get_dbus_name():
            raise dbus.exceptions.DBusException('Authentication Canceled', name='org.bluez.Error.AuthenticationCanceled')
else:
    raise dbus.exceptions.DBusException('nobody answers', name='org.bluez.Error.Failed')
if said in (None, '0000'):
    self.PairDevice('hci0', '{address}')
else:
    raise dbus.exceptions.DBusException('Authentication Failed', name='org.bluez.Error.AuthenticationFailed')""")
            return path

        def paired(address):
            path = "/org/bluez/hci0/dev_" + address.replace(":", "_")
            return bool(system.get_object("org.bluez", path).Get("org.bluez.Device1", "Paired", dbus_interface=dbus.PROPERTIES_IFACE))
        action("test", "press:Pair a new device")
        s = when(lambda s: "Stop searching" in s["page_says"])
        check("Searching. Put the new device in pairing mode." in s["page_says"] and "Nothing found yet…" in s["page_says"],
              f"Bluetooth: new devices are looked for in the panel itself ({s['page_says']})")
        comes(speaker, "Mochi Speaker", "RequestConfirmation(dbus.ObjectPath(self.path), dbus.UInt32(42), timeout=20)")
        comes(beacon, beacon.replace(":", "-"), "RequestAuthorization(dbus.ObjectPath(self.path), timeout=20)")
        s = when(lambda s: "Mochi Speaker" in s["page_says"])
        time.sleep(1)
        shot("bluetooth-searching")
        s = state()
        check("Mochi Speaker" in s["page_says"] and not any("CC-DD" in w for w in s["page_says"]), f"one is found; a beacon without a name isn't shown ({s['page_says']})")
        action("test", "press:Mochi Speaker")
        s = when(lambda s: "000042" in s["page_says"])
        check("Does Mochi Speaker show the same code?" in s["page_says"] and "000042" in s["page_says"] and "Pairing…" in s["page_says"],
              f"Bluetooth: its question is asked right there ({s['page_says']})")
        check(s["at"]["quick"][2] == 336, f"and the panel is as wide as before ({s['at']['quick']})")
        shot("bluetooth-question")
        action("test", "press:Yes, pair")
        s = when(lambda s: "Mochi Speaker" in s["page_says"] and "Connected" in s["page_says"] and "000042" not in s["page_says"], 6)
        check(paired(speaker) and "Connected" in s["page_says"] and "Yes, pair" not in s["page_says"], f"Yes: it is paired and connected ({s['page_says']})")
        shot("bluetooth-paired")
        action("test", "press:Pair a new device")
        comes(keys, "Mochi Keys", "RequestPinCode(dbus.ObjectPath(self.path), timeout=20)")
        for typed, works in (("77", False), ("0000", True)):
            when(lambda s: "Mochi Keys" in s["page_says"] and "Pairing…" not in s["page_says"])
            action("test", "press:Mochi Keys")
            when(lambda s: any("0000 or 1234" in w for w in s["page_says"]))
            time.sleep(.3)
            shot("bluetooth-pin")
            run("wtype", typed, env=env)
            run("wtype", "-k", "Return", env=env)
            wait_for(lambda: paired(keys), 3)
            time.sleep(.5)
            check(paired(keys) == works, f"Bluetooth: the code {typed}: {'paired' if works else 'refused'} ({state()['page_says'][:6]})")
        for address in (keys, beacon):
            system.get_object("org.bluez", "/org/bluez/hci0").RemoveDevice("/org/bluez/hci0/dev_" + address.replace(":", "_"), dbus_interface="org.bluez.Adapter1")
        comes(keys, "Mochi Keys", "RequestConfirmation(dbus.ObjectPath(self.path), dbus.UInt32(7), timeout=20)")
        action("test", "press:Pair a new device")
        when(lambda s: "Mochi Keys" in s["page_says"])
        action("test", "press:Mochi Keys")
        when(lambda s: "000007" in s["page_says"])
        action("quick-settings")
        when(lambda s: not s["popups"]["quick"])
        time.sleep(1)
        check(not paired(keys) and not system.get_object("org.bluez", "/org/bluez/hci0").Get("org.bluez.Adapter1", "Discovering", dbus_interface=dbus.PROPERTIES_IFACE),
              "Bluetooth: whoever closes the panel instead of answering has said no, and nobody searches any more")
        for address in (keys, speaker):
            system.get_object("org.bluez", "/org/bluez/hci0").RemoveDevice("/org/bluez/hci0/dev_" + address.replace(":", "_"), dbus_interface="org.bluez.Adapter1")
        fake_bz.DisconnectDevice("hci0", buds)
        shows("bluetooth", "bluetooth", "gone again")
        fake_bz.ConnectDevice("hci0", buds)
        shows("bluetooth", "bluetooth-connected", "headphones connected: the sign has its two dots")
        shows(None, "bluetooth-connected", "on the switch, too, with their name", tile="bt", says="Mochi Buds")
        fake_bz.DisconnectDevice("hci0", buds)
        action("test", "click:bt")
        shows(None, "bluetooth-slash", "Bluetooth switched off with its switch", tile="bt", says="Off")
        action("test", "click:air")
        shows(None, "wifi-slash", "airplane mode: Wi-Fi is off", tile="wifi", says="Off")
        s = when(lambda s: s["quick"]["air"]["on"])
        check(s["quick"]["air"]["on"], f"and its switch is on ({s['quick']['air']})")
        action("test", "click:air")
        shows(None, "wifi-x", "airplane mode off: Wi-Fi is back", tile="wifi", says="Not connected")
        time.sleep(1)
        s = state()
        check(not s["quick"]["air"]["on"] and s["quick"]["bt"]["icon"] == "bluetooth-slash", f"Bluetooth was off before, and still is ({s['quick']['bt']})")
        action("test", "click:bt")
        shows(None, "bluetooth", "until somebody switches it on", tile="bt", says="On")
        # A real PipeWire, and real programs that play: each has a volume of its own.
        if not shutil.which("pacat") or not shutil.which("wireplumber"):
            print("  skip  no PipeWire here")
        else:
            from test_sound import play_silence, start_pipewire
            procs += start_pipewire(env, open(os.path.join(OUT, "pipewire.log"), "w"))
            shows("sound", "speaker-high", "sound is there now: the sign in the bar says so")
            music = play_silence(env, "Radio Mochi", "application.process.binary=radio")
            film = play_silence(env, "Film", "application.process.binary=film")
            procs += [music, film]
            action("test", "page:sound-out")
            s = when(lambda s: "Film" in s["page_says"] and "Radio Mochi" in s["page_says"], 8)
            check(s["page_says"].count("100%") == 2 and "Speakers" in s["page_says"], f"Sound: the apps that play stand under the speakers ({s['page_says']})")
            action("test", "press:Film: mute")
            s = when(lambda s: "Muted" in s["page_says"])

            def level(name):
                import mochi_sound
                os.environ["XDG_RUNTIME_DIR"], old = env["XDG_RUNTIME_DIR"], os.environ.get("XDG_RUNTIME_DIR", "")
                try:
                    return next(((a["volume"], a["muted"]) for a in mochi_sound.apps() if a["label"] == name), None)
                finally:
                    os.environ["XDG_RUNTIME_DIR"] = old
            check(level("Film") == (100, True) and level("Radio Mochi") == (100, False), f"a click on its picture: only that app is silent ({level('Film')}, {level('Radio Mochi')})")
            shot("sound-apps")
            action("test", "where:Radio Mochi: mute")
            x, y = state()["spot"]
            hand.click(x + 100, y + 10)
            quiet = wait_for(lambda: (level("Radio Mochi") or (100,))[0] < 60, 4)
            check(quiet and level("Film") == (100, True), f"its slider, with the mouse: only that app gets quieter ({level('Radio Mochi')}, {level('Film')})")
            music.kill()
            s = when(lambda s: "Not playing" in s["page_says"])
            check("Radio Mochi" in s["page_says"], f"it stops, and stays where it is as long as the mouse is there ({s['page_says']})")
            shot("sound-app-stopped")
            hand.move(300, 500)
            s = when(lambda s: "Radio Mochi" not in s["page_says"])
            check("Radio Mochi" not in s["page_says"] and "Film" in s["page_says"], f"then it is gone ({s['page_says']})")
            film.kill()
            s = when(lambda s: "No app plays anything right now." in s["page_says"])
            check("No app plays anything right now." in s["page_says"], f"and when nothing plays, that is said ({s['page_says']})")
            action("quick-settings")
            when(lambda s: not s["popups"]["quick"])
        # This pretend NetworkManager has joined a network the moment it is asked to; a real one has to try first.
        manager = dbus.Interface(fakes.get_dbus(system_bus=True).get_object("org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager"), dbusmock.MOCK_IFACE)
        for name, takes, gives, does in (("AddAndActivateConnection", "a{sa{sv}}oo", "oo", "add_and_activate_connection"), ("ActivateConnection", "ooo", "o", "activate_connection")):
            manager.AddMethod("org.freedesktop.NetworkManager", name, takes, gives, f"""import dbusmock
ret = self.{does}(self, *args)
dbusmock.get_object(ret if isinstance(ret, str) else ret[1]).UpdateProperties('org.freedesktop.NetworkManager.Connection.Active', {{'State': dbus.UInt32(1)}})
dbusmock.get_object(args[1]).UpdateProperties('org.freedesktop.NetworkManager.Device', {{'State': dbus.UInt32(50)}})""")
        now = dbus.Interface(fakes.get_dbus(system_bus=True).get_object("org.freedesktop.NetworkManager", wifi), dbus.PROPERTIES_IFACE)

        def attempt():
            return now.Get("org.freedesktop.NetworkManager.Device", "ActiveConnection")

        def given_up():
            if attempt() != "/":
                fake_nm.RemoveActiveConnection(wifi, attempt())

        def joined(point):
            """… and then it is."""
            nm_props.SetProperty(attempt(), "org.freedesktop.NetworkManager.Connection.Active", "State", dbus.UInt32(2))
            device(wifi, ActiveAccessPoint=dbus.ObjectPath(point), State=dbus.UInt32(100))
        action("test", "page:wifi")
        time.sleep(1.5)
        shot("wifi-list")
        action("test", "press:HomeNet")
        time.sleep(.6)

        def asked(word):
            """How often NetworkManager heard it."""
            nm_log.flush()
            with open(os.path.join(OUT, "nm.log")) as fh:
                return fh.read().count(word)
        run("wtype", "short", env=env)
        run("wtype", "-k", "Return", env=env)
        time.sleep(.8)
        check(not asked("AddAndActivateConnection"), "Wi-Fi: a password that can't be right is refused before asking the network")
        shot("wifi-password-short")
        run("wtype", "-M", "ctrl", "a", "-m", "ctrl", env=env)
        run("wtype", "correct horse", env=env)
        run("wtype", "-k", "Return", env=env)
        check(wait_for(lambda: asked("AddAndActivateConnection") or asked("AddConnection"), 6),
              "Wi-Fi: a good password is sent to NetworkManager")
        time.sleep(1)
        shot("wifi-connecting")
        # A network that says no. A saved one, too (its router has another password now): whoever clicks it must be told, and
        # get a chance to type another one.
        no = "Could not connect: wrong password, or the network refused."

        def refused(what):
            given_up()
            when(lambda s: no in s["page_says"], 4)
            time.sleep(1.5)                      # meanwhile the list would have been renewed
            says = state()["page_says"]
            check(no in says, f"{what}: the reason is there, and stays ({says})")

        def closed():
            run("wtype", "-k", "Escape", env=env)
            run("wtype", "-k", "Escape", env=env)
            when(lambda s: not s["popups"]["quick"])
        refused("Wi-Fi: a wrong password")
        closed()
        action("test", "page:wifi")
        s = when(lambda s: "WPA2" in s["page_says"] and no not in s["page_says"], 4)
        check("WPA2" in s["page_says"] and "Saved" not in s["page_says"], f"Wi-Fi: a password that is wrong isn't saved ({s['page_says']})")
        fake_nm.AddWiFiConnection(wifi, "mochiold", "HomeNet", "wpa-psk")
        fake_nm.AddAccessPoint(wifi, "ap2b", "Neighbours", "00:11:22:33:44:23", InfrastructureMode.NM_802_11_MODE_INFRA, 5180, 54000, 20, NM80211ApSecurityFlags.NM_802_11_AP_SEC_NONE)
        check("Saved" in when(lambda s: "Saved" in s["page_says"], 6)["page_says"], "Wi-Fi: the same network, saved with an old password")
        action("test", "press:HomeNet")
        wait_for(lambda: attempt() != "/", 6)
        refused("Wi-Fi: a saved network with a wrong password")
        shot("wifi-saved-and-refused")
        before = asked("AddAndActivateConnection")
        run("wtype", "battery staple", env=env)
        run("wtype", "-k", "Return", env=env)
        check(wait_for(lambda: asked("AddAndActivateConnection") > before, 6), "and a new password can be typed at once")
        joined(ap)
        when(lambda s: "Connected" in s["page_says"], 6)
        time.sleep(1)
        says = state()["page_says"]
        check("Connected" in says and no not in says and "Saved" not in says, f"which is right: the list says so ({says})")
        given_up()
        # A password that nobody typed to its end must not keep the list as it was.
        fake_nm.AddAccessPoint(wifi, "ap3", "Library", "00:11:22:33:44:03", InfrastructureMode.NM_802_11_MODE_INFRA, 5180, 54000, 60,
                               NM80211ApSecurityFlags.NM_802_11_AP_SEC_KEY_MGMT_PSK)
        when(lambda s: "Library" in s["page_says"], 6)
        action("test", "press:Library")
        time.sleep(.5)
        closed()
        fake_nm.AddAccessPoint(wifi, "ap4", "Station", "00:11:22:33:44:04", InfrastructureMode.NM_802_11_MODE_INFRA, 5180, 54000, 50, NM80211ApSecurityFlags.NM_802_11_AP_SEC_NONE)
        action("test", "page:wifi")
        check("Station" in when(lambda s: "Station" in s["page_says"], 5)["page_says"], "Wi-Fi: a password field that was left open doesn't keep the list as it was")
        action("test", "press:Library")
        time.sleep(.5)
        action("test", "press:Station")
        wait_for(lambda: attempt() != "/", 6)
        joined("/org/freedesktop/NetworkManager/AccessPoint/ap4")
        check("Connected" in when(lambda s: "Connected" in s["page_says"], 6)["page_says"], "nor does one when another network is clicked instead")
        shot("wifi-another-one")
        given_up()
        closed()
        action("session")
        when(lambda s: s["popups"]["session"])
        time.sleep(.6)
        for words in ("Shut down", "Cancel", "Shut down", "Shut down"):      # look, change your mind, then do it
            action("test", "where:" + words)
            x, y = state()["spot"] or (0, 0)
            if words == "Cancel":            # just under the button, still on the glass: nothing happens
                click(x, y + 28)
                time.sleep(.5)
                check(state()["popups"]["session"], "a click near the lower edge of a panel stays in the panel")
            click(x, y)
            time.sleep(.8)
            if words == "Cancel":
                with open(os.path.join(OUT, "logind.log")) as fh:
                    check("PowerOff True" not in fh.read() and state()["popups"]["session"], "Shut down: Cancel goes back, nothing happened")
                shot("session")

        def powered_off():
            login_log.flush()
            with open(os.path.join(OUT, "logind.log")) as fh:
                return "PowerOff True" in fh.read()
        check(wait_for(powered_off, 5), "Shut down, confirmed with the mouse: logind is asked to power off")
        check(shell.poll() is None, "the shell is still running")
        shell.terminate()
        wait_for(lambda: shell.poll() is not None)
        log_is_clean("shell2.log", "shell with services")
        env.pop("DBUS_SYSTEM_BUS_ADDRESS")

    print("== 3. pretend Hyprland: the parts of the desktop only it has")
    asked_log = os.path.join(OUT, "hyprland-asked.txt")
    open(asked_log, "w").close()
    start([sys.executable, os.path.join(HERE, "fake_hyprland.py"), rt, "fake", "1600", "900", "HEADLESS-1", asked_log], "hyprland.log")
    wait_for(lambda: os.path.exists(os.path.join(rt, "hypr/fake/.socket.sock")))
    env["HYPRLAND_INSTANCE_SIGNATURE"] = "fake"

    def hypr_asked(*words):
        """A request with all these words reached (the pretend) Hyprland."""
        def there():
            with open(asked_log) as fh:
                return any(all(w in line for w in words) for line in fh)
        return wait_for(there, 6)
    os.makedirs(os.path.join(home, ".local/state/mochi"), exist_ok=True)
    with open(os.path.join(home, ".local/state/mochi/graphics.json"), "w") as fh:         # as after two crashes
        json.dump({"tell": "The desktop crashed twice while drawing with Vulkan. Now it is drawn with OpenGL."}, fh)
    old_card = {"MOCHI_GLASS": "light"}                    # as on a card that its driver can't run at full speed
    shell = start([sys.executable, os.path.join(ROOT, "rootfs/usr/bin/mochi-shell")], "shell3.log", old_card)
    wait_for(lambda: action("test", "state"), 25)
    s = when(lambda s: s["bars"] and s["bars"][0]["app_name"] == "Terminal", 12)
    check([w.split(" (")[0] for w in s["bars"][0]["workspaces"][:2]] == ["Workspace 1, current, 2 windows", "Workspace 2, 1 window"],
          f"top bar: Hyprland's workspaces ({s['bars'][0]['workspaces'][:2]})")
    check(any(d.startswith("Files — running") for d in s["docks"][0]), "dock: marks the apps that run")
    settings("{'motion_speed': 1.5}")
    check(hypr_asked("eval dofile", "look.lua"), "a change of the look is handed to Hyprland without a restart")
    check("size = 5, passes = 2" in text_of(".config/mochi/look.lua") and s["frost"] == [[True, True]],
          "an old card: Hyprland softens less, the bar and the dock are frosted by the shell as before")

    def behind_the_menu(workspace):
        with socket.socket(socket.AF_UNIX) as wire:
            wire.connect(os.path.join(rt, "hypr/fake/.socket.sock"))
            wire.sendall(f"dispatch hl.dsp.focus({{ workspace = {workspace} }})".encode())
            wire.recv(100)
        when(lambda s: any(w.startswith(f"Workspace {workspace}, current") for w in s["bars"][0]["workspaces"]))
        action("test", "menu:mochi")
        found = when(lambda s: s["popups"]["menu"])["on"].get("menu")
        action("test", "menu:mochi")
        when(lambda s: not s["popups"]["menu"])
        return found
    found = behind_the_menu(3), behind_the_menu(1)
    check(found == (["icons"], ["over"]), f"a menu knows what it covers: the desktop's icons, or a window ({found})")
    action("overview")
    s = when(lambda s: s["popups"]["overview"])
    time.sleep(.8)
    shot("overview")
    check(s["popups"]["overview"] and s["overview_frost"] and "size = 5, passes = 2" in text_of(".config/mochi/look.lua"),
          "overview: opens, on an old card over the wallpaper that the shell softened, not over a live blur of the whole screen")
    run("wtype", "holi", env=env)
    time.sleep(.6)
    shot("overview-search")
    run("wtype", "-k", "Return", env=env)
    check(hypr_asked("mochi.front(", "0x200"), "overview: typing finds a window, Enter goes to it")
    check(not when(lambda s: not s["popups"]["overview"])["popups"]["overview"], "overview: closes after a choice")
    action("minimise")
    check(hypr_asked("mochi.away(", "0x200"), "minimise: Hyprland is asked to put the window away")
    s = when(lambda s: any("1 minimised" in d for d in s["docks"][0]))
    check(any("Writer" in d and "1 minimised" in d for d in s["docks"][0]), f"dock: shows it as minimised ({s['docks'][0]})")
    action("test", "dock:libreoffice-writer")
    check(not any("minimised" in d for d in when(lambda s: not any("minimised" in d for d in s["docks"][0]))["docks"][0]),
          "dock: a click brings it back")
    check(hypr_asked("mochi.back(", "0x200"), "to where Hyprland knows it was")
    for name, words in (("Full screen", ("window.fullscreen",)), ("Float", ("window.float",)), ("Tile left", ("window.move",))):
        action("test", "menu:window")
        when(lambda s: s["popups"]["menu"])
        action("test", "press:" + name)
        check(hypr_asked(*words), f"Window menu: {name}")
    said["count"] = 0
    os.remove(answer)
    pretend = os.path.join(home, "pretend")                # a systemd that remembers one variable
    os.makedirs(pretend)
    for name, script in (("systemctl", 'case "$*" in *show-environment) cat "$HOME/drawing" ;; *) echo "systemctl $*" >> "$HOME/asked" ;; esac'),
                         ("dbus-update-activation-environment", 'echo "$2" > "$HOME/drawing"')):
        with open(os.path.join(pretend, name), "w") as fh:
            fh.write("#!/bin/sh\n" + script + "\n")
        os.chmod(os.path.join(pretend, name), 0o755)
    with open(os.path.join(home, "drawing"), "w") as fh:
        fh.write("GSK_RENDERER=cairo\n")
    window = start([sys.executable, os.path.join(HERE, "drive_settings.py"), answer, "display"], "settings2.log",
                   {"PATH": pretend + ":" + env["PATH"], **old_card})
    wait_for(lambda: run("gdbus", "call", "--session", "--dest", "org.mochi.Settings", "--object-path", "/org/mochi/Settings",
                         "--method", "org.gtk.Actions.Activate", "test", "[<'look:'>]", "{}", env=env).returncode == 0, 20)
    time.sleep(1.5)
    got = do("look:")
    check("Test screen" in got["says"], "Settings: Display names the screen")
    do("pick:Resolution and refresh rate=1280 × 720 at 60 Hz")
    do("press:Apply", 1)
    check(hypr_asked("eval hl.monitor", "1280x720@60"), "Settings: Display: a new resolution is tried at once")
    shot("settings-display")
    do("press:Keep", .6)
    check("1280x720@60" in text_of(".config/mochi/monitors.lua"), "Settings: Display: and kept after a yes")

    def reads(*words):
        """The open page says all of this (it may have to ask first)."""
        return wait_for(lambda: all(any(w in line for line in do("look:", 0)["says"]) for w in words), 12)
    news = json.loads(run("makoctl", "list", "-j", env=env).stdout or "[]")
    check(any(n["summary"] == "Graphics" and "crashed twice" in n["body"] and "Open Graphics" in n["actions"].values() for n in news),
          f"a changed way of drawing is announced, with a button ({[n['summary'] for n in news]})")
    run("makoctl", "dismiss", "-a", env=env)
    do("page:graphics", 1)
    check(reads("Drawn by the graphics card: the usual way."), "Settings: Graphics: says who draws the pointer, asked from Hyprland")
    open(asked_log, "w").close()
    do("pick:Mouse pointer=The desktop")
    check(reads("Drawn by the desktop: you chose this."), "Settings: Graphics: the pointer changes hands at once")
    with open(asked_log) as fh:
        asked = fh.read()
    check(0 <= asked.find("eval dofile") < asked.find("setcursor Adwaita 24"),
          "the pointer is loaded anew after the setting: only then Hyprland looks at it")
    check("no_hardware_cursors = 1 }" in text_of(".config/mochi/look.lua"), "and it is kept for the next start")
    check(reads("Drawn by the processor: there is no 3D graphics driver here."), "Settings: Graphics: says how apps are drawn")
    do("pick:Apps and panels=OpenGL")
    check(reads("Drawn by the processor now, and with OpenGL from the next login on.", "Switch now"),
          "Settings: Graphics: another way of drawing counts from the next login on, and it says so")
    do("press:Switch now")
    check(reads("Drawn with OpenGL: you chose this. This window follows when you open it again.") and hypr_asked("eval", 'hl.env("GSK_RENDERER", "gl")')
          and "restart mochi-shell.service" in text_of("asked"), "Settings: Graphics: or at once, without a new login")
    check("Switch now" not in do("look:")["says"], "and then there is nothing left to switch")
    do("press:Draw it")
    check(wait_for(lambda: "Draw it again" in do("look:", .3)["says"], 60) and reads("Vulkan", "The processor", "Correct", "Picture test:"),
          "Settings: Graphics: the picture test draws and compares")
    shot("settings-graphics")
    do("press:Draw apps by the processor")
    check(when(lambda s: s["prefs"]["drawing"] == "cairo")["prefs"]["drawing"] == "cairo" and reads("Chosen"),
          "Settings: Graphics: one click takes the way that looks right")
    do("press:Restore defaults")
    s = when(lambda s: s["prefs"]["drawing"] == "auto")
    check((s["prefs"]["drawing"], s["prefs"]["pointer"]) == ("auto", "auto") and reads("Drawn by the graphics card: the usual way."),
          f"Settings: Graphics: one click back ({s['prefs']['drawing'], s['prefs']['pointer'], [w for w in do('look:')['says'] if w.startswith('Drawn')]})")
    # The four modes: each one asks less of the card, and the shell, Hyprland's rules and the pages all agree on it.
    check(reads("Balanced on this PC: its graphics card can't run at full speed"), "Settings: Graphics: Automatic says what it chose, and why")
    live = '"^(mochi-overview)$" }, blur = '
    for name, key, tells, frost, solid in (
            ("Premium", "premium", ("size = 8, passes = 3", "xray = false", "shadow = { enabled = true", live + "true"), False, False),
            ("Low resource", "low", ("blur = { enabled = true", "xray = true", "shadow = { enabled = false", "dim_around = false", live + "false"), True, False),
            ("Solid", "solid", ("blur = { enabled = false", live + "false"), False, True),
            ("Balanced", "balanced", ("size = 5, passes = 2", "xray = false", "shadow = { enabled = true", live + "false"), True, False)):
        do("mark:" + name, .3)
        s = when(lambda s: s["performance"] == key)
        check(s["performance"] == key and wait_for(lambda: all(w in text_of(".config/mochi/look.lua") for w in tells))
              and (s["alpha"]["quick"] > .9) == solid and (s["motion"]["speed"] >= 1.6) == (key == "low"),
              f"Settings: Graphics: {name}: the panels, their movement and Hyprland's part follow ({s['alpha']['quick']}, {s['motion']['speed']})")
        action("overview")
        s = when(lambda s: s["popups"]["overview"])
        time.sleep(.5)
        check(state()["overview_frost"] == frost, f"{name}: the overview lies over " + ("the soft wallpaper" if frost else "what Hyprland shows"))
        shot("overview-" + key)
        action("overview")
        when(lambda s: not s["popups"]["overview"])
        if key in ("low", "solid"):
            page = do("page:glass", .8)
            words = "Low resource mode (see Graphics):\nthe glass shows only the wallpaper" if key == "low" else "Solid mode (see Graphics): no blur"
            check(words in page["says"], f"Settings: Glass: says what {name} mode does to it")
            check(("Turn blur off" in page["resting"], "Reduce transparency" in page["resting"]) == (solid, solid),
                  "and its switches " + ("rest while everything is solid" if solid else "still work"))
            if key == "low":
                do("flip:Turn blur off")
                check(not when(lambda s: not s["blur"])["blur"], "Low resource: blur can be off, too")
                do("press:Restore defaults")
                s = when(lambda s: s["blur"])
                check(s["blur"] and s["performance"] == key, "Restore defaults of the Glass page leaves the mode alone")
            do("page:graphics", .8)
    shot("settings-graphics-modes")
    do("press:Restore defaults")
    s = when(lambda s: s["prefs"]["performance"] == "auto")
    check(s["prefs"]["performance"] == "auto" and s["performance"] == "balanced", "Settings: Graphics: Restore defaults goes back to Automatic")
    less = "Balanced mode (see Graphics):\nless than designed"
    says = do("page:glass", .8)["says"]
    check(less in says and "8 px" in says, "Settings: Glass: an old card gets a lighter blur, and the page says why")
    shot("settings-glass")
    do("slide:Blur, whole desktop=30", .8)
    says = do("look:")["says"]
    check(less not in says and "30 px" in says and wait_for(lambda: "size = 9, passes = 3" in text_of(".config/mochi/look.lua")),
          "Settings: Glass: a blur chosen by hand counts on every card")
    do("press:Restore defaults")
    check(wait_for(lambda: "size = 5, passes = 2" in text_of(".config/mochi/look.lua")) and reads("8 px"), "Settings: Glass: and one click goes back")
    do("page:access", .8)
    do("flip:Magnifier")
    check(hypr_asked("eval") and when(lambda s: s["prefs"]["magnifier"])["prefs"]["magnifier"], "Settings: Accessibility: magnifier")
    do("done:")
    wait_for(lambda: window.poll() is not None)
    log_is_clean("settings2.log", "Settings on Hyprland")
    check(shell.poll() is None, "the shell is still running")
    shell.terminate()
    wait_for(lambda: shell.poll() is not None)
    log_is_clean("shell3.log", "shell on Hyprland")
finally:
    for p in procs:
        if p.poll() is None:
            p.terminate()
    if fakes:
        fakes.tearDownClass()                # stops the pretend system bus too
    time.sleep(0.5)

print("== 4. every page of every Mochi app")
env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
APP_CHECK = r'''
import importlib.machinery, importlib.util, os, sys, traceback
path, kind = sys.argv[1], sys.argv[2]
loader = importlib.machinery.SourceFileLoader("app_under_test", path)
spec = importlib.util.spec_from_loader("app_under_test", loader)
m = importlib.util.module_from_spec(spec); loader.exec_module(m)
from gi.repository import GLib
app = m.App()
errors = []
def go():
    try:
        if kind == "settings":
            for key, *_rest in m.PAGES:
                app.show_page(key)
        elif kind == "taskmanager":
            for name in ("processes", "performance", "startup", "specs"):
                app.stack.set_visible_child_name(name)
                app.refresh()
                app.refresh()
        elif kind == "commands":
            for q in ("update", "ip", "install", "zzzz", ""):
                app.search.set_text(q); app.render()
        elif kind == "welcome":
            for _ in range(len(m.STEPS) - 1):
                app.go(1)
        elif app.get_active_window() is None:
            errors.append("no window")
    except Exception:
        errors.append(traceback.format_exc())
    app.quit()
    return False
app.connect_after("activate", lambda a: GLib.timeout_add(2500, go))
app.run([path])
print("\n".join(errors) if errors else "OK")
sys.exit(1 if errors else 0)
'''

labwc = start(["labwc", "-C", os.path.join(OUT, "no-config")], "labwc2.log")
time.sleep(1.5)
screen_up()
env["WAYLAND_DISPLAY"] = sorted(socks)[-1]
for prog, kind in (("mochi-settings", "settings"), ("mochi-taskmanager", "taskmanager"),
                   ("mochi-commands", "commands"), ("mochi-welcome", "welcome"),
                   ("mochi-connections", "connections"), ("mochi-ai-panel", "ai")):
    res = subprocess.run([sys.executable, "-c", APP_CHECK, os.path.join(ROOT, "rootfs/usr/bin", prog), kind],
                         env=env, capture_output=True, text=True, timeout=180)
    ok = res.returncode == 0 and "Traceback" not in res.stderr and "style:" not in res.stdout + res.stderr
    check(ok, f"{prog}: every page builds with no services running")
    if not ok:
        print((res.stdout + res.stderr)[-3000:])
res = subprocess.run([sys.executable, os.path.join(HERE, "late_wallpaper.py")], env=env, capture_output=True, text=True, timeout=60)
said = res.stdout.split("\n")
check(said[:2] == ["width of the picture until now: 0", "the glass shows 255 0 0"],
      f"a slow start: glass that was there before the wallpaper fills itself ({said or res.stderr[-300:]})")
for p in procs:
    if p.poll() is None:
        p.terminate()

print(f"screenshots and logs: {OUT}")
print("all good" if not failures else f"{len(failures)} failed")
sys.exit(1 if failures else 0)
