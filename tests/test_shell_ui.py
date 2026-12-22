#!/usr/bin/python3
"""Phase 3 UI test: the real shell and apps on a real (headless) Wayland
compositor, with no system services running.

  tests/test_shell_ui.py [OUTDIR]      (run inside dbus-run-session)

Starts labwc headless (it speaks layer-shell like Hyprland), mako, then
mochi-shell. Opens every popup through the same D-Bus actions the keyboard
shortcuts use, reads back what the shell shows (its test hook), presses Quick
Settings tiles, and screenshots everything with grim. Then builds every page
of Mochi Settings, every tab of Task Manager, every Commands topic and every
welcome step. Fails on any Python traceback.
"""

import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="mochi-ui-")
os.makedirs(OUT, exist_ok=True)
failures = []


def check(cond, what):
    print(("  ok    " if cond else "  FAIL  ") + what)
    if not cond:
        failures.append(what)


def run(*argv, **kw):
    return subprocess.run(argv, capture_output=True, text=True, timeout=60, **kw)


rt = tempfile.mkdtemp(prefix="mochi-rt-")
os.chmod(rt, 0o700)
home = tempfile.mkdtemp(prefix="mochi-home-")
env = dict(os.environ, XDG_RUNTIME_DIR=rt, HOME=home, XDG_CONFIG_HOME=os.path.join(home, ".config"),
           XDG_CACHE_HOME=os.path.join(home, ".cache"), XDG_CURRENT_DESKTOP="Hyprland",
           MOCHI_PYDIR=os.path.join(ROOT, "rootfs/usr/share/mochi/python"),
           PATH=os.path.join(ROOT, "rootfs/usr/bin") + ":" + os.environ["PATH"],
           WLR_BACKENDS="headless", WLR_RENDERER="pixman", WLR_LIBINPUT_NO_DEVICES="1",
           GSK_RENDERER="cairo", GDK_BACKEND="wayland")
env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
env.pop("WAYLAND_DISPLAY", None)
procs = []


def start(argv, log):
    p = subprocess.Popen(argv, env=env, stdout=open(os.path.join(OUT, log), "w"), stderr=subprocess.STDOUT)
    procs.append(p)
    return p


labwc = start(["labwc"], "labwc.log")
for _ in range(50):
    socks = [f for f in os.listdir(rt) if f.startswith("wayland-") and not f.endswith(".lock")]
    if socks:
        break
    time.sleep(0.1)
env["WAYLAND_DISPLAY"] = socks[0]
mako = start(["mako", "-c", os.path.join(ROOT, "rootfs/etc/skel/.config/mako/config")], "mako.log")
for _ in range(50):
    # Ask the bus, not makoctl: makoctl would make D-Bus start a second mako.
    if "true" in run("gdbus", "call", "--session", "--dest", "org.freedesktop.DBus", "--object-path",
                     "/org/freedesktop/DBus", "--method", "org.freedesktop.DBus.NameHasOwner",
                     "org.freedesktop.Notifications", env=env).stdout:
        break
    time.sleep(0.2)
check(mako.poll() is None, "mako (the notification service) runs on the test screen")
shell = start([sys.executable, os.path.join(ROOT, "rootfs/usr/bin/mochi-shell")], "shell.log")


def action(name, param=None):
    args = ["gdbus", "call", "--session", "--dest", "org.mochi.Shell", "--object-path", "/org/mochi/Shell",
            "--method", "org.gtk.Actions.Activate", name, f"[<'{param}'>]" if param else "[]", "{}"]
    return run(*args, env=env).returncode == 0


def state():
    path = os.path.join(home, ".cache/mochi/shell-state.json")
    if os.path.exists(path):
        os.remove(path)
    action("test", "state")
    for _ in range(30):
        if os.path.exists(path):
            with open(path) as fh:
                return json.load(fh)
        time.sleep(0.1)
    return {}


def shot(name):
    run("grim", "-s", "1", os.path.join(OUT, name + ".png"), env=env)


try:
    up = False
    for _ in range(100):
        if action("test", "state"):
            up = True
            break
        time.sleep(0.2)
    check(up, "mochi-shell starts and owns org.mochi.Shell on the session bus")
    time.sleep(2)
    shot("shell-desktop")
    s = state()
    check(s.get("monitors") == 1 and len(s.get("bars", [])) == 1 and len(s.get("docks", [])) == 1,
          "one wallpaper, bar and dock per monitor")
    bar = (s.get("bars") or [{}])[0]
    check("NetworkManager is not running" in bar.get("network", {}).get("text", ""),
          "bar: network icon says NetworkManager isn't running (no fake 'connected')")
    check(not bar.get("bluetooth", {}).get("visible", True), "bar: no Bluetooth icon without an adapter")
    check(not bar.get("battery", {}).get("visible", True), "bar: no battery icon without a battery")
    quick = s.get("quick", {})
    check(not quick.get("wifi", {}).get("available", True) and not quick.get("wifi", {}).get("on", True),
          "Quick Settings: Wi-Fi tile disabled (no NetworkManager), not shown as on")
    check(quick.get("dnd", {}).get("available") and not quick.get("dnd", {}).get("on"),
          "Quick Settings: Do Not Disturb available and off")

    run("notify-send", "-a", "Tester", "Hello", "one", env=env)
    run("notify-send", "-a", "Tester", "Hello", "two", env=env)
    time.sleep(1.5)
    s = state()
    check(s["bars"][0]["badge"] == "2", f"bar: notification badge counts 2 new (got {s['bars'][0]['badge']!r})")

    for name, namespace in (("launcher", "mochi-launcher"), ("quick-settings", "mochi-quick"),
                            ("today", "mochi-today"), ("session", "mochi-session"),
                            ("shortcuts", "mochi-shortcuts")):
        action(name)
        time.sleep(1.2)
        shot("popup-" + name)
        s = state()
        check(s["popups"].get(namespace) is True, f"{name}: opens")
        others = [k for k, v in s["popups"].items() if v and k != namespace]
        check(not others, f"{name}: the other popups are closed")
        action(name)
        time.sleep(0.6)
        check(state()["popups"].get(namespace) is False, f"{name}: the same shortcut closes it again")

    action("today")
    time.sleep(1)
    check(state()["bars"][0]["badge"] == "", "badge clears once the notification centre was opened")
    action("today")

    # Real key presses: a search entry swallows Esc unless the launcher listens.
    action("launcher")
    time.sleep(1.2)
    run("wtype", "calc", env=env)
    time.sleep(0.8)
    run("wtype", "-k", "Escape", env=env)
    time.sleep(0.8)
    check(state()["popups"]["mochi-launcher"] is False, "launcher: Esc closes it, also with text typed")

    action("test", "click:dnd")
    time.sleep(1.5)
    modes = run("makoctl", "mode", env=env).stdout.split()
    check("do-not-disturb" in modes, "Do Not Disturb tile switches mako's do-not-disturb mode on")
    check(state()["quick"]["dnd"]["on"], "Do Not Disturb tile shows on after mako confirms")
    action("test", "click:dnd")
    time.sleep(1.5)
    check("do-not-disturb" not in run("makoctl", "mode", env=env).stdout.split(), "and off again")

    action("test", "click:dark")
    time.sleep(1.5)
    s = state()
    check(s["dark"] and s["prefs"]["theme"] == "dark", "Dark style tile switches the desktop to dark")
    check("dark" in run("makoctl", "mode", env=env).stdout.split(), "notifications turn dark too (mako mode)")
    with open(os.path.join(home, ".config/mochi/shell.json")) as fh:
        check(json.load(fh)["theme"] == "dark", "the choice is saved")
    shot("shell-dark")
    action("quick-settings")
    time.sleep(1)
    shot("popup-quick-settings-dark")
    action("quick-settings")

    # Mochi Settings writes the same file: the shell follows without a restart.
    with open(os.path.join(home, ".config/mochi/shell.json")) as fh:
        prefs = json.load(fh)
    prefs.update(theme="light", dock_autohide=True, dock_size=56, reduced_motion=True)
    with open(os.path.join(home, ".config/mochi/shell.json"), "w") as fh:
        json.dump(prefs, fh)
    time.sleep(1.5)
    s = state()
    check(not s["dark"] and s["prefs"]["dock_autohide"] and s["prefs"]["reduced_motion"],
          "a change saved by Mochi Settings reaches the running shell")
    shot("shell-autohide-reduced")
    check(s["dock_size"][0][1] < 20, f"Hide the dock: only a thin edge is left ({s['dock_size']})")
    prefs.update(dock_autohide=False)
    with open(os.path.join(home, ".config/mochi/shell.json"), "w") as fh:
        json.dump(prefs, fh)
    time.sleep(1.5)
    wide = state()["dock_size"][0]
    check(wide[1] > 60, f"the dock comes back ({wide})")
    prefs.update(dock_size=40)   # works with no apps installed (CI) too
    with open(os.path.join(home, ".config/mochi/shell.json"), "w") as fh:
        json.dump(prefs, fh)
    time.sleep(1.5)
    slim = state()["dock_size"][0]
    check(slim[0] < wide[0], f"the dock shrinks when its contents do ({wide} -> {slim})")
    check(shell.poll() is None, "the shell is still running after all of that")
finally:
    for p in procs:
        if p.poll() is None:
            p.terminate()
    time.sleep(0.5)

with open(os.path.join(OUT, "shell.log")) as fh:
    log = fh.read()
check("Traceback" not in log, "no Python errors in the shell's log")


# ---- the apps: every page/tab/step builds without errors (separate process each)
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
            for key, _t, _i in m.PAGES:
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
    except Exception:
        errors.append(traceback.format_exc())
    app.quit()
    return False
app.connect_after("activate", lambda a: GLib.timeout_add(2500, go))
app.run([path])
print("\n".join(errors) if errors else "OK")
sys.exit(1 if errors else 0)
'''

labwc = start(["labwc"], "labwc2.log")
time.sleep(1.5)
socks = [f for f in os.listdir(rt) if f.startswith("wayland-") and not f.endswith(".lock")]
env["WAYLAND_DISPLAY"] = sorted(socks)[-1]
for prog, kind in (("mochi-settings", "settings"), ("mochi-taskmanager", "taskmanager"),
                   ("mochi-commands", "commands"), ("mochi-welcome", "welcome")):
    res = subprocess.run([sys.executable, "-c", APP_CHECK, os.path.join(ROOT, "rootfs/usr/bin", prog), kind],
                         env=env, capture_output=True, text=True, timeout=180)
    ok = res.returncode == 0 and "Traceback" not in res.stderr
    check(ok, f"{prog}: every page builds with no services running")
    if not ok:
        print((res.stdout + res.stderr)[-3000:])
for p in procs:
    if p.poll() is None:
        p.terminate()

print(f"screenshots and logs: {OUT}")
sys.exit(1 if failures else 0)
