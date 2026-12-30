#!/usr/bin/python3
"""Phase 3 tests: the modules behind the Mochi shell, Settings, Task Manager
and Commands, each against fakes of the real services:

  apps        fake desktop entries (XDG_DATA_DIRS): visibility, categories, search
  prefs       a temporary config folder
  hypr        a fake Hyprland IPC server (both Unix sockets)
  notify      a fake makoctl
  power       python-dbusmock UPower, power profiles and logind on a private bus
  sysinfo     real child processes, fake autostart folders
  keyboard    a fake xkeyboard-config rules file
  tips        the shipped tips file matches the tips module

(The look itself, its settings and wallpapers: tests/test_look.py.)
"""

import contextlib
import io
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PY = os.path.join(ROOT, "rootfs/usr/share/mochi/python")
sys.path.insert(0, PY)

# Fake app folder and config before Gio reads them.
TMP = tempfile.mkdtemp(prefix="mochi-shell-test-")
APPS_DIR = os.path.join(TMP, "data", "applications")
os.makedirs(APPS_DIR)
os.environ["XDG_DATA_DIRS"] = os.path.join(TMP, "data")
os.environ["XDG_DATA_HOME"] = os.path.join(TMP, "home-data")
os.environ["XDG_CONFIG_HOME"] = os.path.join(TMP, "config")
os.environ["XDG_CURRENT_DESKTOP"] = "Hyprland"
# GLib hides entries whose program isn't installed: give them stand-in programs.
BIN = os.path.join(TMP, "bin")
os.makedirs(BIN)
for prog in ("firefox", "nautilus", "ptyxis", "libreoffice", "mochi-ai-panel", "gnome-calculator"):
    with open(os.path.join(BIN, prog), "w") as fh:
        fh.write("#!/bin/sh\n")
    os.chmod(os.path.join(BIN, prog), 0o755)
os.environ["PATH"] = BIN + ":" + os.environ["PATH"]
for name, body in {
    "firefox.desktop": "Name=Firefox\nExec=firefox %u\nIcon=firefox\nCategories=Network;WebBrowser;\n"
                       "Keywords=web;internet;browser;\nStartupWMClass=firefox\n",
    "org.gnome.Nautilus.desktop": "Name=Files\nExec=nautilus --new-window %U\nIcon=x\n"
                                  "Categories=GNOME;GTK;Utility;Core;FileManager;\nKeywords=folder;manager;\n",
    "org.gnome.Ptyxis.desktop": "Name=Terminal\nExec=ptyxis\nCategories=System;TerminalEmulator;\n",
    "libreoffice-writer.desktop": "Name=LibreOffice Writer\nExec=libreoffice --writer %U\n"
                                  "Categories=Office;WordProcessor;\nStartupWMClass=libreoffice-writer\n",
    "org.mochi.AI.desktop": "Name=Mochi AI\nExec=mochi-ai-panel\nCategories=Utility;\n",
    "gnome-only.desktop": "Name=GNOME Only\nExec=true\nOnlyShowIn=GNOME;\n",
    "hidden.desktop": "Name=Hidden\nExec=true\nNoDisplay=true\n",
    "missing-program.desktop": "Name=Gone\nExec=no-such-program-here\n",
    "hypr-only.desktop": "Name=Hypr Thing\nExec=true\nOnlyShowIn=Hyprland;\nCategories=Development;\n",
    "org.gnome.Calculator.desktop": "Name=Calculator\nExec=gnome-calculator\nCategories=GNOME;GTK;Utility;Calculator;\n"
                                    "Comment=Perform arithmetic\n",
}.items():
    with open(os.path.join(APPS_DIR, name), "w") as fh:
        fh.write("[Desktop Entry]\nType=Application\n" + body)

import mochi_apps  # noqa: E402
import mochi_hypr  # noqa: E402
import mochi_keyboard  # noqa: E402
import mochi_notify  # noqa: E402
import mochi_prefs  # noqa: E402
import mochi_sysinfo as si  # noqa: E402
import mochi_tips  # noqa: E402


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as fh:
        fh.write(text)
    os.chmod(path, mode)


class AppsTests(unittest.TestCase):
    def setUp(self):
        self.apps = mochi_apps.installed()
        self.ids = [a["id"] for a in self.apps]

    def test_only_visible_apps_for_this_desktop(self):
        self.assertIn("firefox", self.ids)
        self.assertNotIn("missing-program", self.ids, "apps whose program isn't installed are not shown")
        self.assertIn("hypr-only", self.ids)
        self.assertNotIn("gnome-only", self.ids, "OnlyShowIn=GNOME must not show in Hyprland")
        self.assertNotIn("hidden", self.ids, "NoDisplay apps are not listed")

    def test_categories(self):
        cats = {a["id"]: a["category"] for a in self.apps}
        self.assertEqual(cats["firefox"], "Internet")
        self.assertEqual(cats["org.gnome.Nautilus"], "System")
        self.assertEqual(cats["libreoffice-writer"], "Productivity")
        self.assertEqual(cats["org.mochi.AI"], "AI")
        self.assertEqual(cats["org.gnome.Ptyxis"], "Utilities")
        self.assertEqual(cats["hypr-only"], "Development")
        self.assertEqual(cats["org.gnome.Calculator"], "Utilities")
        for c in cats.values():
            self.assertIn(c, mochi_apps.CATEGORIES)

    def test_short_names(self):
        self.assertEqual(mochi_apps.short_name("LibreOffice Writer"), "Writer")
        self.assertEqual(mochi_apps.short_name("Mochi Settings"), "Settings")
        self.assertEqual(mochi_apps.short_name("Mochi AI"), "Mochi AI")
        self.assertEqual(mochi_apps.short_name("LibreOffice"), "LibreOffice")
        self.assertEqual(mochi_apps.short_name("Firefox"), "Firefox")

    def test_search_ranks_names_first(self):
        self.assertEqual(mochi_apps.search(self.apps, "fire")[0]["id"], "firefox")
        self.assertEqual(mochi_apps.search(self.apps, "browser")[0]["id"], "firefox")   # keyword
        self.assertEqual(mochi_apps.search(self.apps, "writer")[0]["id"], "libreoffice-writer")
        self.assertEqual(mochi_apps.search(self.apps, "arithmetic")[0]["id"], "org.gnome.Calculator")
        self.assertEqual(mochi_apps.search(self.apps, "FIREFOX")[0]["id"], "firefox")
        self.assertEqual(mochi_apps.search(self.apps, "zzzqqq"), [])
        self.assertEqual(len(mochi_apps.search(self.apps, "")), len(self.apps))

    def test_windows_match_their_app(self):
        self.assertEqual(mochi_apps.match_window(self.apps, "firefox")["id"], "firefox")
        self.assertEqual(mochi_apps.match_window(self.apps, "libreoffice-writer")["id"], "libreoffice-writer")
        self.assertEqual(mochi_apps.match_window(self.apps, "org.gnome.Nautilus")["id"], "org.gnome.Nautilus")
        self.assertEqual(mochi_apps.match_window(self.apps, "org.gnome.Calculator")["id"], "org.gnome.Calculator")
        self.assertIsNone(mochi_apps.match_window(self.apps, "something-else"))
        self.assertIsNone(mochi_apps.match_window(self.apps, ""))

    def test_scope_names_map_back_to_apps(self):
        self.assertEqual(mochi_apps.from_unit_name(self.apps, "libreoffice_writer")["id"], "libreoffice-writer")
        self.assertEqual(mochi_apps.from_unit_name(self.apps, "org.gnome.Calculator")["id"], "org.gnome.Calculator")
        self.assertIsNone(mochi_apps.from_unit_name(self.apps, "nope"))

    def test_dbus_apps_start_from_this_process(self):
        for dbus_app in (True, False):
            info = mock.Mock()
            info.get_boolean.return_value = dbus_app
            info.get_filename.return_value = "/x/a.desktop"
            with mock.patch.object(mochi_apps, "start_scoped") as scoped, \
                    mock.patch("shutil.which", return_value="/usr/bin/gio"):
                mochi_apps.start({"id": "a", "info": info})
            self.assertEqual(info.launch.called, dbus_app)
            self.assertEqual(scoped.called, not dbus_app)

    def test_start_scoped_names_the_scope_after_the_app(self):
        with mock.patch("subprocess.Popen") as popen, mock.patch("shutil.which", return_value="/usr/bin/x"):
            mochi_apps.start_scoped(["gio", "launch", "/x/libreoffice-writer.desktop"], name="libreoffice-writer")
        argv = popen.call_args[0][0]
        self.assertEqual(argv[:4], ["systemd-run", "--user", "--scope", "--collect"])
        unit = next(a for a in argv if a.startswith("--unit="))[7:]
        self.assertTrue(unit.startswith("app-mochi-libreoffice_writer-") and unit.endswith(".scope"), unit)
        self.assertEqual(si.app_from_unit(unit), "libreoffice_writer")
        self.assertNotIn("LD_PRELOAD", popen.call_args[1]["env"])


class PrefsTests(unittest.TestCase):
    def setUp(self):
        if os.path.exists(mochi_prefs.path()):
            os.remove(mochi_prefs.path())

    def test_defaults_and_roundtrip(self):
        p = mochi_prefs.load()
        self.assertEqual(p["mode"], "light")
        self.assertIn("org.mozilla.firefox", p["pinned"])
        p = mochi_prefs.update(mode="dark", dock_size=56)
        self.assertEqual(mochi_prefs.load()["mode"], "dark")
        self.assertEqual(mochi_prefs.load()["dock_size"], 56)

    def test_written_to_the_disk(self):
        asked = []
        with mock.patch.object(os, "fsync", lambda handle: asked.append(os.readlink(f"/proc/self/fd/{handle}"))):
            mochi_prefs.update(dock_size=61)
            mochi_prefs.to_disk()
            self.assertEqual(asked, [mochi_prefs.path(), os.path.dirname(mochi_prefs.path())], "the file, and that it has this name")
            with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": "/nowhere"}):
                mochi_prefs.to_disk()                            # nothing there: nothing to do

    def test_recent_apps(self):
        p = mochi_prefs.load()
        for a in ["a", "b", "c", "a"] + [f"x{i}" for i in range(10)]:
            mochi_prefs.add_recent(p, a)
        self.assertEqual(len(p["recent"]), mochi_prefs.RECENT_MAX)
        self.assertEqual(len(set(p["recent"])), len(p["recent"]))
        self.assertEqual(p["recent"][0], "x9")

    def test_automatic_dark(self):
        import datetime
        at = lambda h: datetime.datetime(2026, 12, 22, h, 0)  # noqa: E731
        self.assertTrue(mochi_prefs.dark_now("auto", at(21)))
        self.assertTrue(mochi_prefs.dark_now("auto", at(3)))
        self.assertFalse(mochi_prefs.dark_now("auto", at(12)))
        self.assertTrue(mochi_prefs.dark_now("dark", at(12)))
        self.assertFalse(mochi_prefs.dark_now("light", at(23)))


class FakeHyprland:
    """Both Hyprland sockets: answers requests, records them, sends events."""

    def __init__(self):
        self.runtime = tempfile.mkdtemp(prefix="mochi-hypr-")
        self.dir = os.path.join(self.runtime, "hypr", "SIG")
        os.makedirs(self.dir)
        self.requests = []
        self.lua = {}                 # what the functions of windows.lua answer (nothing: they aren't there)
        self.answers = {
            "j/clients": json.dumps([
                {"address": "0x1", "class": "firefox", "title": "Mochi", "pid": 11, "mapped": True,
                 "workspace": {"id": 1}, "focusHistoryID": 0, "at": [14, 54], "size": [900, 700], "monitor": 0,
                 "stableId": "abc", "floating": False, "fullscreen": 0},
                {"address": "0x2", "class": "", "initialClass": "org.gnome.Nautilus", "title": "Home", "pid": 12,
                 "mapped": True, "workspace": {"id": 2}, "focusHistoryID": 1},
                {"address": "0x4", "class": "foot", "title": "Away", "pid": 14, "mapped": True, "focusHistoryID": 2,
                 "workspace": {"address": "special:mochi-minimised", "name": "mochi-minimised"}},
                {"address": "0x3", "class": "ghost", "mapped": False, "workspace": {"id": 1}}]),
            "j/workspaces": json.dumps([{"id": 2, "name": "2", "windows": 1}, {"id": 1, "name": "1", "windows": 1},
                                        {"id": -98, "name": "special:x", "windows": 0}]),
            "j/monitors": json.dumps([{"id": 0, "name": "DP-1", "width": 2560, "height": 1440, "scale": 1.6, "x": 0, "y": 0,
                                       "focused": True, "reserved": [0, 40, 0, 90], "activeWorkspace": {"id": 1}}]),
            "j/activeworkspace": json.dumps({"id": 1}),
            "j/activewindow": json.dumps({"address": "0x1", "class": "firefox", "title": "Mochi", "pid": 11}),
        }
        self.s1 = socket.socket(socket.AF_UNIX)
        self.s1.bind(os.path.join(self.dir, ".socket.sock"))
        self.s1.listen()
        self.s2 = socket.socket(socket.AF_UNIX)
        self.s2.bind(os.path.join(self.dir, ".socket2.sock"))
        self.s2.listen()
        self.event_conns = []
        threading.Thread(target=self._serve, daemon=True).start()
        threading.Thread(target=self._events, daemon=True).start()

    def _serve(self):
        while True:
            conn, _ = self.s1.accept()
            req = conn.recv(65536).decode()
            self.requests.append(req)
            if req in self.answers:
                ans = self.answers[req]
            elif req.startswith(("dispatch ", "eval ")):
                ans = "bad dispatcher" if "explode" in req else "ok"
            elif req.startswith("repl mochi and "):
                ans = self.lua.get(re.search(r"mochi\.(\w+)\(", req)[1], "none")
            else:
                ans = "unknown request"
            conn.sendall(ans.encode())
            conn.close()

    def _events(self):
        while True:
            conn, _ = self.s2.accept()
            self.event_conns.append(conn)

    def send_event(self, line):
        for c in self.event_conns:
            c.sendall((line + "\n").encode())


class HyprTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fake = FakeHyprland()

    def env(self):
        return mock.patch.dict(os.environ, {"XDG_RUNTIME_DIR": self.fake.runtime,
                                            "HYPRLAND_INSTANCE_SIGNATURE": "SIG"})

    def test_not_running(self):
        with mock.patch.dict(os.environ, {"HYPRLAND_INSTANCE_SIGNATURE": ""}):
            self.assertFalse(mochi_hypr.available())
            with self.assertRaises(mochi_hypr.HyprError):
                mochi_hypr.clients()

    def test_queries(self):
        with self.env():
            self.assertTrue(mochi_hypr.available())
            clients = mochi_hypr.clients()
            self.assertEqual([c["class"] for c in clients], ["firefox", "org.gnome.Nautilus", "foot"])
            self.assertEqual([c["minimised"] for c in clients], [False, False, True])
            self.assertEqual((clients[0]["rect"], clients[0]["id"]), ((14, 54, 900, 700), "abc"))
            screen = mochi_hypr.monitors()[0]
            self.assertEqual((screen["width"], screen["height"], screen["workspace"]), (1600, 900, 1))
            self.assertEqual([w["id"] for w in mochi_hypr.workspaces()], [1, 2])
            self.assertEqual(mochi_hypr.active_workspace(), 1)
            self.assertEqual(mochi_hypr.active_window()["address"], "0x1")

    def test_hints_and_menus_of_x11_apps_are_no_windows(self):
        """Hyprland's list has them, the one for docks doesn't: that one is asked, once for each that could be one."""
        import mochi_still
        plain = self.fake.answers["j/clients"]

        def client(address, number, x11=True, floating=True):
            return {"address": address, "class": "xapp", "title": "X", "pid": 9, "mapped": True, "workspace": {"id": 1}, "focusHistoryID": 5,
                    "stableId": number, "xwayland": x11, "floating": floating}
        try:
            self.fake.answers["j/clients"] = json.dumps([client("0xa", "a1"), client("0xb", "b1"), client("0xc", "c1", floating=False), client("0xd", "d1", x11=False)])
            with self.env(), mock.patch.dict(mochi_hypr._real, clear=True), mock.patch.object(mochi_still, "windows", return_value={"a1", "c1", "d1"}) as asked:
                for _ in range(3):
                    self.assertEqual([c["address"] for c in mochi_hypr.clients()], ["0xa", "0xc", "0xd"])
                self.assertEqual(asked.call_count, 1, "a window stays what it is")
                self.fake.answers["j/clients"] = json.dumps([client("0xa", "a1"), client("0xe", "e1")])
                self.assertEqual([c["address"] for c in mochi_hypr.clients()], ["0xa"])
                self.assertEqual(asked.call_count, 2)
            with self.env(), mock.patch.dict(mochi_hypr._real, clear=True), mock.patch.object(mochi_still, "windows", side_effect=OSError("no")), \
                    contextlib.redirect_stderr(io.StringIO()) as said:
                self.assertEqual(len(mochi_hypr.clients()), 2, "not answered: all of them count, as before")
            self.assertIn("X11", said.getvalue())
        finally:
            self.fake.answers["j/clients"] = plain
        with self.env(), mock.patch.object(mochi_still, "windows") as asked:
            mochi_hypr.clients()
            asked.assert_not_called()

    def test_dispatchers_are_lua(self):
        with self.env():
            mochi_hypr.focus_window("0xabc")
            mochi_hypr.focus_workspace(3)
            mochi_hypr.close_window("0xabc")
            mochi_hypr.set_animations(False)
            mochi_hypr.exit_session()
        reqs = self.fake.requests[-5:]
        self.assertEqual(reqs[0], 'dispatch hl.dsp.focus({ window = "address:0xabc" })')
        self.assertEqual(reqs[1], "dispatch hl.dsp.focus({ workspace = 3 })")
        self.assertEqual(reqs[2], 'dispatch hl.dsp.window.close({ window = "address:0xabc" })')
        self.assertEqual(reqs[3], "eval hl.config({ animations = { enabled = false } })")
        self.assertEqual(reqs[4], "dispatch hl.dsp.exit()")

    def test_window_actions(self):
        def sent(fn, *args):
            with self.env():
                self.fake.requests.clear()
                fn(*args)
                return [r[9:] for r in self.fake.requests if r.startswith("dispatch ")]
        # Somebody's own setup, without Mochi's windows.lua: the simple way.
        self.assertEqual(sent(mochi_hypr.minimise, "0x1"), [
            'hl.dsp.window.move({ window = "address:0x1", workspace = "special:mochi-minimised", follow = false })'])
        self.assertEqual(sent(mochi_hypr.restore, "0x4"), [
            'hl.dsp.window.move({ window = "address:0x4", workspace = 1, follow = false })',
            'hl.dsp.focus({ window = "address:0x4" })'])
        self.assertEqual(sent(mochi_hypr.fullscreen, "0x1"), [
            'hl.dsp.window.fullscreen({ window = "address:0x1", mode = "fullscreen", action = "toggle" })'])
        self.assertEqual(sent(mochi_hypr.step_workspace, 1), ['hl.dsp.focus({ workspace = "e+1" })'])
        self.assertEqual(sent(mochi_hypr.step_workspace, -1), ['hl.dsp.focus({ workspace = "e-1" })'])
        # Alone on its workspace: floats over exactly half of the free part of a 1600 x 900 screen.
        self.assertEqual(sent(mochi_hypr.snap, "0x1", "right"), [
            'hl.dsp.window.float({ window = "address:0x1", action = "enable" })',
            'hl.dsp.window.resize({ window = "address:0x1", x = 779, y = 742, relative = false })',
            'hl.dsp.window.move({ window = "address:0x1", x = 807, y = 54, relative = false })'])

    def test_minimise_with_windows_lua(self):
        def asked(fn, *args):
            with self.env(), contextlib.redirect_stderr(io.StringIO()) as said:
                self.fake.requests.clear()
                answer = fn(*args)
                return answer, [r.removeprefix("repl mochi and mochi.away and ").removesuffix(" or 'none'") for r in self.fake.requests], said.getvalue()
        self.fake.lua = {"away": "ok", "unseen": "ok", "back": "-3 54 900 700 DP-1 of the left", "landed": "ok", "hold": "ok", "front": "ok"}
        try:
            self.assertEqual(asked(mochi_hypr.minimise, "0x1"), (None, ['mochi.away("0x1", false)'], ""))
            self.assertEqual(asked(mochi_hypr.minimise, "0x1", True), (None, ['mochi.away("0x1", true)'], ""))
            self.assertEqual(asked(mochi_hypr.restore, "0x4"), ((-3, 54, 900, 700, "DP-1 of the left"), ['mochi.back("0x4")'], ""))
            self.assertEqual(asked(mochi_hypr.restore, "0x4", 1500)[:2],
                             ((-3, 54, 900, 700, "DP-1 of the left"), ['mochi.unseen("0x4", 1500)', 'mochi.back("0x4", true, 1500)']))
            self.assertEqual(asked(mochi_hypr.landed, "0x4"), (None, ['mochi.landed("0x4")'], ""))
            self.assertEqual(asked(mochi_hypr.hold, "0x4"), (None, ['mochi.hold("0x4")'], ""))
            self.assertEqual(asked(mochi_hypr.focus_window, "0x4")[1:], (['mochi.front("0x4")'], ""))
            # A fault in it, or a Hyprland that doesn't know it: said, and done the simple way.
            for fault in ("error: [string]:1: oh", "unknown request", ""):
                self.fake.lua = {"away": fault, "unseen": fault, "back": fault}
                for fn, args, last in ((mochi_hypr.minimise, ("0x1", True), "dispatch hl.dsp.window.move"), (mochi_hypr.restore, ("0x4", 900), "dispatch hl.dsp.focus")):
                    answer, requests, said = asked(fn, *args)
                    self.assertIsNone(answer)
                    self.assertTrue(requests[-1].startswith(last), requests)
                    self.assertIn(fault or "no answer", said)
            self.fake.lua = {"away": "gone", "unseen": "gone", "back": "gone"}
            for fn, args in ((mochi_hypr.minimise, ("0x1",)), (mochi_hypr.restore, ("0x4", 900))):
                with self.env(), self.assertRaises(mochi_hypr.HyprError):
                    fn(*args)
        finally:
            self.fake.lua = {}

    def test_errors_are_reported(self):
        with self.env(), self.assertRaises(mochi_hypr.HyprError):
            mochi_hypr.dispatch("explode()")

    def test_lua_strings_cannot_escape(self):
        self.assertEqual(mochi_hypr.lua_string('a"b'), '"a\\"b"')
        self.assertEqual(mochi_hypr.lua_string("a\\b"), '"a\\\\b"')
        self.assertEqual(mochi_hypr.lua_string("a\nb"), '"a\\nb"')
        self.assertEqual(mochi_hypr.lua_string("\x01"), '"\\001"')
        with self.assertRaises(ValueError):
            mochi_hypr.focus_workspace("1); os.exit(")

    def test_events_arrive(self):
        got = []
        with self.env():
            ev = mochi_hypr.Events(lambda n, p: got.append((n, p)), lambda cb, *a: cb(*a)).start()
            deadline = time.time() + 5
            while not self.fake.event_conns and time.time() < deadline:
                time.sleep(0.05)
            self.fake.send_event("openwindow>>0x9,1,firefox,Hi")
            self.fake.send_event("workspacev2>>2,2")
            deadline = time.time() + 5
            while len(got) < 2 and time.time() < deadline:
                time.sleep(0.05)
            ev.stop.set()
        self.assertEqual(got[:2], [("openwindow", "0x9,1,firefox,Hi"), ("workspacev2", "2,2")])


def shell_part(case, name):
    """A module of the shell itself, where GTK and its layer shell are installed."""
    try:
        import gi
        gi.require_version("Gtk4LayerShell", "1.0")
        return __import__("mochishell." + name, fromlist=[name])
    except (ImportError, ValueError):
        case.skipTest("GTK layer shell not installed")


class StatusTests(unittest.TestCase):
    """What the icons in the top bar say, for every state that the services can be in."""

    def net(self, *devices, primary="/", **more):
        base = {"available": True, "wifi_enabled": True, "wifi_hardware": True, "wwan_enabled": True, "networking": True,
                "primary": primary, "connectivity": "full", "vpns": [], "hint": "words"}
        return dict(base, devices=[dict({"iface": d["kind"], "ssid": None, "strength": None, "active": "/" + d["kind"] if d["state"] > 30 else None,
                                         "connected": d["state"] == 100}, **d) for d in devices], **more)

    def test_network(self):
        bar = shell_part(self, "bar")
        cable, wifi, modem, phone = ({"kind": kind, "state": 100} for kind in ("ethernet", "wifi", "modem", "phone"))
        wifi.update(ssid="HomeNet", strength=70)
        for st, icon, busy, why in (
                (self.net(cable), "network", False, "a cable"),
                (self.net(wifi), "wifi-high", False, "Wi-Fi"),
                (self.net(dict(wifi, strength=40)), "wifi-medium", False, "weaker"),
                (self.net(dict(wifi, strength=0)), "wifi-none", False, "hardly there"),
                (self.net(phone), "network", False, "a phone's internet over USB"),
                (self.net(modem), "cell-signal-full", False, "mobile broadband"),
                (self.net(wifi, cable, primary="/ethernet"), "network", False, "both: what NetworkManager uses"),
                (self.net(wifi, cable, primary="/wifi"), "wifi-high", False, "both, the other way round"),
                (self.net(dict(wifi, state=50, connected=False)), "wifi-none", True, "joining"),
                (self.net(dict(wifi, state=70, connected=False), dict(cable, state=20, connected=False)), "wifi-none", True, "joining, no cable"),
                (self.net(dict(wifi, state=50, connected=False), cable, primary="/ethernet"), "network", False, "joining, but the cable is in use"),
                (self.net(dict(wifi, state=30)), "wifi-x", False, "not connected"),
                (self.net(dict(wifi, state=120)), "wifi-x", False, "failed"),
                (self.net(dict(wifi, state=20), wifi_enabled=False), "wifi-slash", False, "off"),
                (self.net(dict(wifi, state=20), wifi_hardware=False), "wifi-slash", False, "off by a switch on the laptop"),
                (self.net(wifi, wifi_enabled=False), "wifi-slash", False, "just switched off, NetworkManager still takes it down"),
                (self.net(dict(cable, state=20)), "network-slash", False, "no cable, no Wi-Fi"),
                (self.net(), "network-slash", False, "no adapter at all")):
            got = bar.network_icon(st)
            self.assertEqual((got.icon, got.busy, got.problem), (icon, busy, False), why)
        for st in (None, {"available": False}, {"available": False, "hint": "NetworkManager is not running."}):
            self.assertEqual(bar.network_icon(st)[0], "network-slash")
            self.assertTrue(bar.network_icon(st).problem)
        # The Wi-Fi switch tells about Wi-Fi, also with a cable plugged in.
        self.assertEqual(bar.wifi_state(self.net(cable, dict(wifi, state=30), primary="/ethernet")), bar.Net("wifi-x", "Not connected"))
        self.assertEqual(bar.wifi_state(self.net(cable, wifi, primary="/ethernet")), bar.Net("wifi-high", "HomeNet"))
        self.assertEqual(bar.wifi_state(self.net(dict(wifi, state=60, connected=False))), bar.Net("wifi-none", "Connecting…", busy=True))

    def test_bluetooth(self):
        bar = shell_part(self, "bar")
        for powered, connected, icon in ((True, True, "bluetooth-connected"), (True, False, "bluetooth"), (False, False, "bluetooth-slash"), (False, True, "bluetooth-slash")):
            st = {"adapters": [{"powered": powered}], "devices": [{"connected": False}, {"connected": connected}]}
            self.assertEqual(bar.bluetooth_icon(st), icon)
        self.assertEqual(bar.bluetooth_icon({"adapters": [], "devices": []}), "bluetooth-slash")

    def test_what_a_message_is_about(self):
        notes = shell_part(self, "notes")
        import mochi_icons
        for icon, app, summary, tile in (("battery-low", "UPower", "10% left", "battery"), ("printer-symbolic", "cups", "Paper", "printer"),
                                         ("", "Mochi", "Battery is low", "battery"), ("", "Mochi", "AI Boost is on", "boost"),
                                         ("dialog-warning", "x", "Hello", "warning"), ("dialog-information", "x", "Hello", "info"),
                                         ("audio-volume-high", "x", "Hello", "sound"), ("network-wireless", "x", "Hello", "network"),
                                         ("drive-removable-media", "udiskie", "USB stick", "usb"), ("", "Firefox", "Battery is low", None), ("", "x", "Hi", None),
                                         ("software-update-available", "x", "Hello", "updates"), ("", "Mochi", "3 updates are ready", "updates"),
                                         ("media-record", "Screen recorder", "Recording saved", "recording"), ("system-lock-screen", "Mochi", "Off", "lock"),
                                         ("alarm-clock", "Clocks", "Tea is ready", None), ("", "uBlock", "Hello", None)):
            got = notes.about({"icon": icon, "app": app, "summary": summary})
            self.assertEqual(got, tile, (icon, app, summary))
            self.assertTrue(got is None or got in mochi_icons.EXTRA)


class WhoseWindowTests(unittest.TestCase):
    """Which icon in the dock a window belongs to."""

    def desktop(self, *clients):
        app = shell_part(self, "app")
        apps = {"libreoffice-calc": {"id": "libreoffice-calc", "name": "LibreOffice Calc"}, "firefox": {"id": "firefox", "name": "Firefox"},
                "xdg-desktop-portal-gtk": {"id": "xdg-desktop-portal-gtk", "name": "Portal"}}
        stub = mock.Mock(hub={"windows": {"available": True, "clients": list(clients)}}, app_for_class=apps.get)
        return lambda win: (app.Shell.app_for(stub, win) or {}).get("name")

    def test_dialogs_that_have_no_name(self):
        """LibreOffice's first dialog is called "soffice", and no app is. It belongs to the program that opened it."""
        calc, dialog = ({"class": c, "pid": 7, "focus": n} for n, c in enumerate(("libreoffice-calc", "soffice")))
        other, lost = {"class": "firefox", "pid": 8, "focus": 2}, {"class": "xterm", "pid": 9, "focus": 3}
        name = self.desktop(dialog, calc, other, lost)
        self.assertEqual([name(w) for w in (calc, dialog, other, lost)], ["LibreOffice Calc", "LibreOffice Calc", "Firefox", None])
        self.assertIsNone(self.desktop({"class": "soffice", "pid": 0, "focus": 0}, dict(calc, pid=0))({"class": "soffice", "pid": 0}), "nobody knows whose it is")
        self.assertIsNone(self.desktop({"class": "soffice", "focus": 0})({"class": "soffice"}), "labwc doesn't tell")

    def test_questions_are_no_apps(self):
        name = self.desktop({"class": "firefox", "pid": 8, "focus": 0})
        for question in ("xdg-desktop-portal-gtk", "polkit-mate-authentication-agent-1", "gcr-prompter"):
            self.assertTrue(mochi_apps.asks(question))
            self.assertIsNone(name({"class": question, "pid": 8}))
        for app in ("firefox", "org.gnome.Nautilus", "", None):
            self.assertFalse(mochi_apps.asks(app))


class ServiceTests(unittest.TestCase):
    """How the shell reads what the services say."""

    def loop(self, until, seconds=5):
        from gi.repository import GLib
        end = time.time() + seconds
        while not until() and time.time() < end:
            GLib.MainContext.default().iteration(False)
            time.sleep(.005)
        return until()

    def test_whoever_asked_hears_of_a_reading_that_began_afterwards(self):
        services = shell_part(self, "services")
        hub, real, told, gate = services.Hub(), {"value": 1}, [], threading.Event()

        def read():
            seen = real["value"]
            gate.wait(5)
            return seen
        hub.refresh("x", read)                       # one is under way …
        time.sleep(.05)
        real["value"] = 2                            # … and then something changes
        hub.refresh("x", read, then=lambda: told.append(hub.get("x")))
        hub.refresh("x", read)
        self.assertEqual(told, [])
        gate.set()
        self.assertTrue(self.loop(lambda: told))
        self.assertEqual(told, [2], "not the reading from before the change")
        self.loop(lambda: False, .1)
        self.assertEqual(told, [2], "and only once")

        def broken():
            raise OSError("gone")
        hub.refresh("x", broken, then=lambda: told.append(hub.get("x")["error"]))
        self.assertTrue(self.loop(lambda: len(told) > 1))
        self.assertEqual(told[1], "gone", "an error is an answer, too")

    def test_an_older_answer_does_not_wipe_away_that_headphones_are_being_connected(self):
        """BlueZ doesn't say that it tries to reach a device: only the desktop knows. An answer can be on its way when somebody clicks."""
        services = shell_part(self, "services")
        asked = threading.Event()

        def says():
            asked.set()
            return {"available": True, "adapters": [{"powered": True}], "hint": "",
                    "devices": [{"address": "AA:01", "name": "Buds", "connected": False}]}
        with mock.patch.object(services, "_bt_state", says):
            hub = services.Hub()
            here = services.Sources(hub)
            here.bt.now()
            self.assertTrue(self.loop(lambda: "bt" in hub.state))
            self.assertEqual((hub.get("bt")["doing"], hub.get("bt")["hint"]), ({}, "Bluetooth is on. No device connected."))
            asked.clear()
            here.bt.now()                            # BlueZ is asked, and has answered …
            self.assertTrue(asked.wait(5))
            time.sleep(.1)
            here.under_way("AA:01", "Connecting")    # … but the click comes first
            for _ in range(2):                       # this answer, and the next one
                self.assertTrue(self.loop(lambda: "bt" not in hub.busy))
                self.assertEqual((hub.get("bt")["doing"], hub.get("bt")["hint"]), ({"AA:01": "Connecting"}, "Connecting Buds…"))
                here.bt.now()
            self.assertTrue(self.loop(lambda: "bt" not in hub.busy))
            here.under_way("AA:01")
            self.assertEqual((hub.get("bt")["doing"], hub.get("bt")["hint"]), ({}, "Bluetooth is on. No device connected."))

    def test_headphones_go_straight_from_connecting_to_connected(self):
        """And back, and when it fails: nothing in between that was true before."""
        services = shell_part(self, "services")
        real, seen, told = {"connected": False}, [], []

        def says():
            now = real["connected"]
            time.sleep(.05)
            return {"available": True, "adapters": [{"powered": True}], "hint": "",
                    "devices": [{"address": "AA:01", "name": "Buds", "connected": now}]}

        def connect(_address):
            time.sleep(.1)
            if real.get("broken"):
                raise services.mochi_bt.BtError("Too far away.")
            real["connected"] = not real["connected"]
        with mock.patch.object(services, "_bt_state", says), mock.patch.object(services.mochi_bt, "join", connect), \
                mock.patch.object(services.mochi_bt, "disconnect", connect):
            hub = services.Hub()
            here = services.Sources(hub)

            def look(st):                            # one for all that is set before the next picture is drawn
                from gi.repository import GLib
                GLib.idle_add(lambda: seen.append(hub.get("bt")["hint"]) and False)
            here.bt.now()
            self.assertTrue(self.loop(lambda: "bt" in hub.state))
            hub.on("bt", look)
            for broken in (False, False, True):
                real["broken"] = broken
                here.reach(hub.get("bt")["devices"][0], lambda error: told.append(str(error or "")))
                here.bt()                            # BlueZ says that something changes, too
                self.assertTrue(self.loop(lambda: len(told) and not here.reaching and "bt" not in hub.busy))
                self.loop(lambda: False, .3)
        self.assertEqual([h for n, h in enumerate(seen) if n == 0 or h != seen[n - 1]],
                         ["Connecting Buds…", "Connected: Buds.", "Disconnecting Buds…", "Bluetooth is on. No device connected.",
                          "Connecting Buds…", "Bluetooth is on. No device connected."])
        self.assertEqual(told, ["", "", "Too far away."])

    def test_asking_at_once(self):
        services = shell_part(self, "services")
        seen = []
        later = services.Debounce(60, lambda then=None: seen.append(then))
        later()
        later("a", "signal's", "arguments")
        later.now("told")
        self.assertEqual(seen, ["told"])
        self.loop(lambda: False, .15)
        self.assertEqual(seen, ["told"], "what was waiting has been read with it")
        later()
        self.assertTrue(self.loop(lambda: len(seen) > 1))
        self.assertEqual(seen, ["told", None])

    def test_a_disk_that_gets_full(self):
        from types import SimpleNamespace as Bag
        from mochishell import app, services
        gb = 1_000_000_000

        def disk(total, free):
            return Bag(f_blocks=int(total * gb) // 4096, f_bavail=int(free * gb) // 4096, f_frsize=4096)
        for total, free, little in ((1000, 500, False), (1000, 2.2, False), (1000, 1.9, True), (16, 1.4, False), (16, 1.2, True), (.8, .1, False), (.8, .05, True)):
            part, left = services.room_left(("/",), lambda _path, st=disk(total, free): st)
            self.assertEqual(part < 1, little, (total, free, part))
            self.assertAlmostEqual(left / gb, free, 4)
        disks = {"/": disk(100, 50), "/home": disk(1000, 1)}
        self.assertAlmostEqual(services.room_left(("/", "/home"), disks.__getitem__)[1] / gb, 1, 3, "the fuller one counts")
        self.assertEqual(services.room_left(("/nowhere",)), (9, 0), "and one that can't be asked doesn't")

        said, shell = [], Bag(room=None, open_settings=lambda _page: None)
        shell.say = lambda title, body, _button, _run: said.append(body.split(".")[0] + body.split("left")[0][-3:])
        for free in (90, 1.9, 1.8, 2.1, 1.9, .6, .45, .4, 90, 1.5, 1.4):
            with mock.patch.object(services, "room_left", lambda f=free: (f / 2, f * gb)):
                app.Shell.disk_news(shell)
        self.assertEqual(len(said), 3, f"at 1.9, again at 0.45 GB, and anew after there was room: {said}")

    def test_ai_boost_is_read_from_its_file(self):
        services = shell_part(self, "services")
        folder = tempfile.mkdtemp()
        with mock.patch.object(services, "LOWRAM", os.path.join(folder, "lowram.state")):
            self.assertFalse(services.lowram_state(), "never switched on")
            for text, on in (("on\n", True), ("off\n", False), ("", False)):
                write(services.LOWRAM, text)
                self.assertIs(services.lowram_state(), on)
        with mock.patch.object(services, "LOWRAM", folder), mock.patch.object(services, "night_light_available", return_value=False):
            self.assertEqual(services._extra_state(), {"boost": None, "night": False}, "can't be read: unknown, not off")

    def test_night_light_two_ways(self):
        services = shell_part(self, "services")
        asked, shader = [], [""]

        def query(what):
            self.assertEqual(what, "getoption decoration:screen_shader")
            return {"str": shader[0]}

        def evaluate(code):
            asked.append(code)
            shader[0] = re.search(r'screen_shader = "(.*?)"', code)[1]
        off = mock.Mock(returncode=3)
        with mock.patch.object(services.mochi_graphics, "tints", return_value=False), mock.patch.object(services.subprocess, "run", return_value=off) as run, \
                mock.patch.object(services.mochi_hypr, "available", return_value=True), \
                mock.patch.object(services.mochi_hypr, "query", query), mock.patch.object(services.mochi_hypr, "evaluate", evaluate):
            self.assertTrue(services.set_night_light(True))
            self.assertTrue(services.set_night_light(True))
            self.assertEqual(asked, ['hl.config({ decoration = { screen_shader = "/usr/share/mochi/hypr/night.frag" } })'], "once is enough")
            self.assertTrue(services.night_light_on())
            self.assertFalse(services.set_night_light(False))
            self.assertFalse(services.night_light_on())
            self.assertFalse(any("systemd-run" in c.args[0] for c in run.call_args_list), "no program for what it can't do")
            shader[0] = "/home/me/my.frag"
            self.assertFalse(services.night_light_on(), "a filter of the person's own isn't Night Light")
            with mock.patch.object(services.mochi_hypr, "evaluate"), self.assertRaisesRegex(RuntimeError, "isn't supported"):
                services.set_night_light(True)       # Hyprland took no notice: say so

    def test_hyprland_is_busy(self):
        """It answers late, or not at all: that is no "no"."""
        services = shell_part(self, "services")
        hypr, silent, shader = services.mochi_hypr, [0], [""]

        def query(_what):
            if silent[0]:
                silent[0] -= 1
                raise hypr.HyprError("Hyprland didn't answer: timed out")
            return {"str": shader[0]}

        def done_but_silent(code):
            shader[0] = re.search(r'screen_shader = "(.*?)"', code)[1]
            silent[0] = 3
            raise hypr.HyprError("Hyprland didn't answer: timed out")
        with mock.patch.object(services.mochi_graphics, "tints", return_value=False), mock.patch.object(services.subprocess, "run", return_value=mock.Mock(returncode=3)), \
                mock.patch.object(services.time, "sleep"), mock.patch.object(services.shutil, "which", return_value="/usr/bin/hyprsunset"), \
                mock.patch.object(hypr, "available", return_value=True) as there, mock.patch.object(hypr, "query", query):
            with mock.patch.object(hypr, "evaluate", done_but_silent):
                self.assertTrue(services.set_night_light(True), "it has done it, and that is what counts")
            silent[0] = 2
            self.assertIs(services._extra_state()["night"], True)
            shader[0] = ""
            with mock.patch.object(hypr, "evaluate", side_effect=hypr.HyprError("no such setting")), self.assertRaisesRegex(hypr.HyprError, "no such setting"):
                services.set_night_light(True)
            silent[0] = 10 ** 9
            with mock.patch.object(services.time, "monotonic", side_effect=range(100)):
                self.assertIsNone(services._extra_state()["night"], "never an answer: unknown, not off")
            there.side_effect = [True, True, False]
            self.assertIsNone(services._extra_state()["night"], "Hyprland is gone: nobody waits for it")


class NotifyTests(unittest.TestCase):
    """A fake makoctl keeping its state in files, like mako would."""

    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="mochi-mako-")
        self.log = os.path.join(self.dir, "log")
        write(os.path.join(self.dir, "modes"), "default\n")
        write(os.path.join(self.dir, "list.json"), json.dumps([
            {"id": 5, "app_name": "Firefox", "app_icon": "firefox", "summary": "Done", "body": "a.pdf",
             "urgency": "normal", "actions": {"default": "Open", "show": "Show"}},
            {"id": 4, "app_name": "Firefox", "app_icon": "firefox", "summary": "Done", "body": "b.pdf",
             "urgency": "normal", "actions": {}}]))
        write(os.path.join(self.dir, "history.json"), json.dumps([
            {"id": 2, "app_name": "Mochi", "summary": "Battery low", "body": "5%", "urgency": "critical",
             "actions": {}}]))
        write(os.path.join(self.dir, "makoctl"), f"""#!/bin/sh
D={self.dir}
echo "$*" >> $D/log
case "$1" in
  list) cat $D/list.json ;;
  history) cat $D/history.json ;;
  mode)
    if [ "$2" = -a ]; then grep -qx "$3" $D/modes || echo "$3" >> $D/modes; fi
    if [ "$2" = -r ]; then grep -vx "$3" $D/modes > $D/m2; mv $D/m2 $D/modes; fi
    cat $D/modes ;;
  dismiss|invoke) ;;
  *) exit 1 ;;
esac
""", 0o755)
        self.path = mock.patch.dict(os.environ, {"PATH": self.dir + ":" + os.environ["PATH"]})
        self.path.start()

    def tearDown(self):
        self.path.stop()

    def test_everything_newest_first_and_hidden(self):
        items = mochi_notify.everything()
        self.assertEqual([n["id"] for n in items], [5, 4, 2])
        self.assertTrue(items[0]["on_screen"])
        self.assertFalse(items[2]["on_screen"])
        self.assertEqual([n["id"] for n in mochi_notify.everything(hidden={4})], [5, 2])

    def test_grouping(self):
        groups = mochi_notify.group(mochi_notify.everything())
        self.assertEqual(len(groups), 2)
        self.assertEqual(groups[0]["count"], 2)
        self.assertEqual(groups[0]["ids"], [5, 4])

    def test_do_not_disturb_is_mako_mode(self):
        self.assertFalse(mochi_notify.dnd())
        self.assertTrue(mochi_notify.set_dnd(True))
        self.assertTrue(mochi_notify.dnd())
        self.assertFalse(mochi_notify.set_dnd(False))
        with open(self.log) as fh:
            self.assertIn("mode -a do-not-disturb", fh.read())

    def test_dismiss_and_invoke(self):
        mochi_notify.dismiss(5)
        mochi_notify.dismiss_all()
        mochi_notify.invoke(5, "show")
        with open(self.log) as fh:
            log = fh.read()
        self.assertIn("dismiss -n 5", log)
        self.assertIn("dismiss --all", log)
        self.assertIn("invoke -n 5 show", log)

    def test_no_mako(self):
        with mock.patch.dict(os.environ, {"PATH": "/nonexistent"}):
            self.assertFalse(mochi_notify.available())
            with self.assertRaises(mochi_notify.NotifyError):
                mochi_notify.current()


try:
    import dbus
    import dbusmock
    HAVE_DBUSMOCK = True
except ImportError:
    HAVE_DBUSMOCK = False


@unittest.skipUnless(HAVE_DBUSMOCK, "python3-dbusmock not installed")
class PowerTests(dbusmock.DBusTestCase if HAVE_DBUSMOCK else unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.start_system_bus()
        cls.dbus_con = cls.get_dbus(system_bus=True)
        import mochi_power
        cls.mp = mochi_power

    def setUp(self):
        self.procs = []

    def tearDown(self):
        for p in self.procs:
            p.terminate()
            p.wait()

    def spawn(self, template, params=None):
        proc, obj = self.spawn_server_template(template, params or {})
        self.procs.append(proc)
        return obj

    def test_no_upower(self):
        self.assertFalse(self.mp.battery()["present"])
        self.assertFalse(self.mp.profiles()["available"])

    def test_battery(self):
        up = self.spawn("upower", {"OnBattery": True})
        mockif = dbus.Interface(up, dbusmock.MOCK_IFACE)
        mockif.SetupDisplayDevice(2, 2, 42.0, 0.0, 0.0, 0.0, 3600, 0, True, "battery-level-40-symbolic", 0)
        b = self.mp.battery()
        self.assertTrue(b["present"])
        self.assertEqual(b["percent"], 42)
        self.assertEqual(b["state"], "discharging")
        self.assertEqual(b["minutes"], 60)
        self.assertEqual(self.mp.battery_text(b), "42%, discharging (1 h 0 min left)")
        for state, minutes, lines in (("discharging", 126, "2 h 6 min left"), ("charging", 70, "full in 1 h 10 min"), ("charging", None, "charging"),
                                      ("full", 0, "full"), ("discharging", 9, "9 min left")):
            self.assertEqual(self.mp.battery_lines({"percent": 42, "state": state, "minutes": minutes}), "Battery 42%\n" + lines)

    def test_power_profiles(self):
        self.spawn("power_profiles_daemon")
        p = self.mp.profiles()
        self.assertTrue(p["available"])
        self.assertEqual(p["active"], "balanced")
        self.assertIn(("power-saver", "Power saver"), p["choices"])
        self.mp.set_profile("power-saver")
        self.assertEqual(self.mp.profiles()["active"], "power-saver")
        with self.assertRaises(self.mp.PowerError):
            self.mp.set_profile("turbo-ludicrous")

    def test_session_actions_go_to_logind(self):
        login = self.spawn("logind", {"CanSuspend": "na"})
        self.assertEqual(self.mp.can("poweroff"), "yes")
        self.assertEqual(self.mp.can("suspend"), "na")
        self.mp.do("reboot")
        calls = dbus.Interface(login, dbusmock.MOCK_IFACE).GetMethodCalls("Reboot")
        self.assertEqual(len(calls), 1)
        with self.assertRaises(self.mp.PowerError):
            self.mp.do("format-disk")

    def test_all_the_same(self):
        """While something holds the PC, logind says "challenge-inhibitor-blocked" and refuses the usual way. Who still wants it is asked for the password."""
        for said in ("challenge-inhibitor-blocked", "inhibitor-blocked"):
            login = dbus.Interface(self.spawn("logind", {"CanPowerOff": said}), dbusmock.MOCK_IFACE)
            login.AddMethod("org.freedesktop.login1.Manager", "PowerOffWithFlags", "t", "", "")
            self.assertEqual((self.mp.can("poweroff"), self.mp.can("reboot")), ("held", "yes"))
            self.mp.do("poweroff")
            self.assertEqual([[int(a) for a in args] for _when, args in login.GetMethodCalls("PowerOffWithFlags")], [[17]])
            self.assertEqual(len(login.GetMethodCalls("PowerOff")), 0)
            self.tearDown()
            self.setUp()

    def test_what_must_not_be_cut_off(self):
        login = dbus.Interface(self.spawn("logind"), dbusmock.MOCK_IFACE)
        self.assertEqual(self.mp.busy(), [])
        login.AddMethod("org.freedesktop.login1.Manager", "ListInhibitors", "", "a(ssssuu)", """ret = [
            ("shutdown:sleep", "Mochi OS", "The graphics driver is being installed", "block", 0, 77),
            ("shutdown", "dnf", "The graphics driver is being installed", "block-weak", 0, 78),
            ("sleep", "NetworkManager", "Turns the networks off", "delay", 0, 5),
            ("shutdown", "Mochi", "Says goodbye", "delay", 0, 6),
            ("handle-lid-switch", "Hyprland", "Has a second screen", "block", 1000, 9)]""")
        self.assertEqual(self.mp.busy(), ["The graphics driver is being installed"])

    def test_brightness_through_logind(self):
        sysroot = tempfile.mkdtemp()
        for name, kind, top, now in (("acpi_video0", "firmware", 15, 15), ("intel_backlight", "raw", 1000, 500)):
            d = os.path.join(sysroot, "sys/class/backlight", name)
            write(os.path.join(d, "max_brightness"), str(top))
            write(os.path.join(d, "brightness"), str(now))
            write(os.path.join(d, "type"), kind)
        login = self.spawn("logind")
        mockif = dbus.Interface(login, dbusmock.MOCK_IFACE)
        mockif.AddObject("/org/freedesktop/login1/session/auto", "org.freedesktop.login1.Session", {}, [
            ("SetBrightness", "ssu", "", "")])
        session = dbus.Interface(self.dbus_con.get_object("org.freedesktop.login1",
                                                          "/org/freedesktop/login1/session/auto"),
                                 dbusmock.MOCK_IFACE)
        with mock.patch.object(self.mp, "SYSROOT", sysroot):
            self.assertEqual(self.mp.backlights()[0]["name"], "acpi_video0", "firmware interface first")
            self.assertEqual(self.mp.brightness()["percent"], 100)
            self.mp.set_brightness(40)
            self.mp.set_brightness(0)    # never fully black
        calls = session.GetMethodCalls("SetBrightness")
        self.assertEqual([list(c[1]) for c in calls], [["backlight", "acpi_video0", 6], ["backlight", "acpi_video0", 1]])
        with mock.patch.object(self.mp, "SYSROOT", tempfile.mkdtemp()):
            self.assertFalse(self.mp.brightness()["available"])
            with self.assertRaises(self.mp.PowerError):
                self.mp.set_brightness(50)


class SysinfoTests(unittest.TestCase):
    def test_app_scopes(self):
        cases = {"app-mochi-firefox-123-4567.scope": "firefox",
                 "app-mochi-org.gnome.Calculator-55-1.scope": "org.gnome.Calculator",
                 "app-gnome-org.gnome.Nautilus-1234.scope": "org.gnome.Nautilus",
                 "app-flatpak-io.mpv.Mpv-98765.scope": "io.mpv.Mpv",
                 "app-geoclue\\x2ddemo\\x2dagent@autostart.service": "geoclue-demo-agent",
                 "mochi-shell.service": None, "session-2.scope": None, "": None}
        for unit, want in cases.items():
            self.assertEqual(si.app_from_unit(unit), want, unit)

    def test_grouping(self):
        def p(pid, ppid, name, unit="", mine=True, kernel=False):
            return {"pid": pid, "ppid": ppid, "name": name, "unit": unit, "mine": mine, "kernel": kernel,
                    "cpu": 1.0, "memory": 100, "user": "me" if mine else "root"}
        procs = [p(10, 1, "firefox", "app-mochi-firefox-1-2.scope"), p(11, 10, "Isolated Web Co", ""),
                 p(20, 1, "gnome-calculator", "session-2.scope"), p(30, 1, "pipewire", "pipewire.service"),
                 p(40, 1, "sshd", mine=False), p(2, 0, "kthreadd", kernel=True)]
        apps, background, other = si.group_apps(procs, windows={20: "org.gnome.Calculator"})
        by = {a["id"]: a for a in apps}
        self.assertEqual(sorted(by), ["firefox", "org.gnome.Calculator"])
        self.assertEqual(sorted(x["pid"] for x in by["firefox"]["procs"]), [10, 11], "children belong to their app")
        self.assertEqual(by["firefox"]["memory"], 200)
        self.assertEqual([x["pid"] for x in background], [30])
        self.assertEqual([x["pid"] for x in other], [40])

    def test_end_and_restart_rules(self):
        child = subprocess.Popen(["sleep", "60"])
        try:
            with mock.patch("os.getuid", return_value=os.getuid() + 4242):
                with self.assertRaises(PermissionError):
                    si.end(child.pid)
            self.assertTrue(si._alive(child.pid))
            si.end(child.pid)
            child.wait(5)
            self.assertTrue(si.wait_gone([child.pid], 2))
        finally:
            child.kill()
        stubborn = subprocess.Popen(["sh", "-c", "trap '' TERM; sleep 60"])
        time.sleep(0.3)
        si.end(stubborn.pid)
        self.assertFalse(si.wait_gone([stubborn.pid], 0.8), "ignores SIGTERM: needs Force quit")
        si.end(stubborn.pid, force=True)
        stubborn.wait(5)

    def test_process_table_and_usage(self):
        rows = si.ProcessTable().snapshot()
        me = [r for r in rows if r["pid"] == os.getpid()]
        self.assertEqual(len(me), 1)
        self.assertGreater(me[0]["memory"], 0)
        u = si.Usage()
        time.sleep(0.2)
        s = u.sample()
        for key in ("cpu", "mem_used", "mem_total", "disk_read", "net_down", "gpus", "uptime"):
            self.assertIn(key, s)
        self.assertLessEqual(s["mem_used"], s["mem_total"])

    def test_startup_apps(self):
        home = tempfile.mkdtemp()
        sysdir = tempfile.mkdtemp()
        write(os.path.join(sysdir, "autostart/geoclue-demo-agent.desktop"),
              "[Desktop Entry]\nType=Application\nName=Geoclue Agent\nExec=/x/agent\nNotShowIn=GNOME;\n")
        write(os.path.join(sysdir, "autostart/gnome-thing.desktop"),
              "[Desktop Entry]\nType=Application\nName=GNOME thing\nExec=x\nOnlyShowIn=GNOME;\n")
        write(os.path.join(sysdir, "autostart/skipped.desktop"),
              "[Desktop Entry]\nType=Application\nName=Skipped\nExec=x\nX-systemd-skip=true\n")
        env = {"XDG_CONFIG_HOME": home, "XDG_CONFIG_DIRS": sysdir}
        with mock.patch.dict(os.environ, env):
            entries = si.startup_entries(["Hyprland"])
            self.assertEqual([e["name"] for e in entries], ["Geoclue Agent"])
            self.assertTrue(entries[0]["enabled"])
            si.set_startup("geoclue-demo-agent.desktop", False)
            self.assertFalse(si.startup_entries(["Hyprland"])[0]["enabled"])
            with open(os.path.join(home, "autostart/geoclue-demo-agent.desktop")) as fh:
                self.assertIn("Hidden=true", fh.read())
            with open(os.path.join(sysdir, "autostart/geoclue-demo-agent.desktop")) as fh:
                self.assertNotIn("Hidden", fh.read(), "the system's file is never changed")
            si.set_startup("geoclue-demo-agent.desktop", True)
            self.assertTrue(si.startup_entries(["Hyprland"])[0]["enabled"])
            self.assertFalse(os.path.exists(os.path.join(home, "autostart/geoclue-demo-agent.desktop")))
            with self.assertRaises(PermissionError):
                si.remove_startup("geoclue-demo-agent.desktop")
            si.add_startup(os.path.join(APPS_DIR, "org.gnome.Calculator.desktop"))
            names = [e["name"] for e in si.startup_entries(["Hyprland"])]
            self.assertIn("Calculator", names)
            si.remove_startup("org.gnome.Calculator.desktop")
            self.assertNotIn("Calculator", [e["name"] for e in si.startup_entries(["Hyprland"])])

    def test_human_sizes(self):
        self.assertEqual(si.human(1500), "2 KB")
        self.assertEqual(si.human(2_500_000, True), "2.5 MB/s")
        self.assertEqual(si.human_bin(3 * 2**30), "3.0 GiB")


class KeyboardTests(unittest.TestCase):
    def setUp(self):
        self.rules = os.path.join(TMP, "evdev.lst")
        write(self.rules, "! model\n  pc105  Generic 105-key PC\n\n! layout\n  us              English (US)\n"
                          "  af              Dari\n  de              German\n  ir              Persian\n\n"
                          "! variant\n  ps af  Pashto\n")
        self.patch = mock.patch.object(mochi_keyboard, "RULES", self.rules)
        self.patch.start()
        if os.path.exists(mochi_keyboard.config_path()):
            os.remove(mochi_keyboard.config_path())

    def tearDown(self):
        self.patch.stop()

    def test_layouts_and_apply(self):
        self.assertEqual(mochi_keyboard.layouts(), [("us", "English (US)"), ("af", "Dari"), ("de", "German"),
                                                    ("ir", "Persian")])
        self.assertEqual(mochi_keyboard.saved(), ["us"])
        with mock.patch.object(mochi_hypr, "available", return_value=False):
            used = mochi_keyboard.apply(["us", "af", "nonsense", "af"])
        self.assertEqual(used, ["us", "af"])
        self.assertEqual(mochi_keyboard.saved(), ["us", "af"])
        with open(mochi_keyboard.config_path()) as fh:
            text = fh.read()
        self.assertIn('kb_layout = "us,af"', text)
        self.assertIn('kb_options = "grp:alt_shift_toggle"', text)
        with mock.patch.object(mochi_hypr, "available", return_value=True), \
                mock.patch.object(mochi_hypr, "evaluate") as ev:
            mochi_keyboard.apply(["de"])
        ev.assert_called_once_with('hl.config({ input = { kb_layout = "de", kb_options = "" } })')


class TipsTests(unittest.TestCase):
    def test_shipped_tips_file_matches(self):
        with open(os.path.join(ROOT, "rootfs/usr/share/mochi/tips.txt")) as fh:
            shipped = fh.read().splitlines()
        self.assertEqual(shipped, [f"{t['title']}|{t['command']}" for t in mochi_tips.all_tips()],
                         "run: mochi-commands --export-tips > rootfs/usr/share/mochi/tips.txt")

    def test_search_and_safety_labels(self):
        self.assertEqual(mochi_tips.search("update")[0]["title"], "Update everything")
        self.assertEqual(mochi_tips.search("ip")[0]["topic"], "Network")
        self.assertEqual(mochi_tips.search("zzzz"), [])
        for t in mochi_tips.all_tips():
            self.assertTrue(t["title"] and t["command"] and t["about"])
            if t["command"].startswith("sudo"):
                self.assertTrue(t["admin"], t["title"])
        self.assertTrue(mochi_tips.needs_editing("sudo dnf install NAME"))
        self.assertTrue(mochi_tips.needs_editing("flatpak install flathub APP.ID"))
        self.assertFalse(mochi_tips.needs_editing("ip -brief address"))
        self.assertFalse(mochi_tips.needs_editing("lspci -k | grep -A3 -E 'VGA|3D'"))


if __name__ == "__main__":
    unittest.main()
