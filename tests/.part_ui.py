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
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PYDIR = os.path.join(ROOT, "rootfs/usr/share/mochi/python")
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
finally:
    for p in procs:
        if p.poll() is None:
            p.terminate()
    if fakes:
        fakes.tearDownClass()                # stops the pretend system bus too
    time.sleep(0.5)

print("all good" if not failures else f"{len(failures)} failed")
