"""Live system state for the shell.

Each source is read on a worker thread (D-Bus calls and tools can be slow)
and refreshed when the service itself says something changed:

  network        NetworkManager signals (system bus)
  bluetooth      BlueZ signals (system bus)
  battery/power  UPower and power-profiles signals (system bus)
  sound          `pw-dump --monitor` output (PipeWire has no D-Bus API)
  notifications  Notify calls seen through a session-bus monitor (mako has
                 no change signal); a slow poll covers buses that refuse
  windows        Hyprland's event socket

Results land in `Hub` on the main loop; widgets subscribe with hub.on().
"""

import ctypes
import datetime
import json
import os
import signal
import shutil
import subprocess
import threading
import time

from gi.repository import Gio, GLib

import mochi_bt
import mochi_hypr
import mochi_net
import mochi_notify
import mochi_power
import mochi_sound


def die_with_parent():
    """preexec_fn: helper processes end when the shell does (no stray pw-dump)."""
    try:
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, signal.SIGTERM)  # PR_SET_PDEATHSIG
    except OSError:
        pass


def run_bg(fn, *args, done=None):
    """Run fn(*args) on a thread; done(result, error) runs on the main loop."""
    def work():
        try:
            result, error = fn(*args), None
        except Exception as err:  # noqa: BLE001 - shown to the user, never swallowed
            result, error = None, err
        if done:
            GLib.idle_add(lambda: done(result, error) and False)
    threading.Thread(target=work, daemon=True).start()


class Debounce:
    """Collapse bursts of change signals into one refresh."""

    def __init__(self, ms, fn):
        self.ms, self.fn, self.source = ms, fn, 0

    def __call__(self, *_args):
        if not self.source:
            self.source = GLib.timeout_add(self.ms, self._fire)

    def _fire(self):
        self.source = 0
        self.fn()
        return False


class Hub:
    def __init__(self):
        self.state = {}
        self.listeners = {}
        self.busy = set()
        self.again = set()

    def on(self, key, callback):
        self.listeners.setdefault(key, []).append(callback)
        if key in self.state:
            callback(self.state[key])

    def off(self, key, callback):
        if callback in self.listeners.get(key, []):
            self.listeners[key].remove(callback)

    def set(self, key, value):
        self.state[key] = value
        for cb in self.listeners.get(key, []):
            cb(value)

    def get(self, key, default=None):
        return self.state.get(key, default)

    def refresh(self, key, fn, *args):
        """Read fn(*args) in the background; one read per key at a time."""
        if key in self.busy:
            self.again.add(key)
            return

        def done(result, error):
            self.busy.discard(key)
            if error is None:
                self.set(key, result)
            else:
                self.set(key, {"available": False, "error": str(error)})
            if key in self.again:
                self.again.discard(key)
                self.refresh(key, fn, *args)
        self.busy.add(key)
        run_bg(fn, *args, done=done)


def _net_state():
    st = mochi_net.status()
    st["hint"] = mochi_net.hint(st)
    return st


def _bt_state():
    st = mochi_bt.state()
    st["hint"] = mochi_bt.hint(st)
    st["kernel_adapters"] = mochi_bt.adapters_in_kernel()
    return st


def _sound_state():
    st = mochi_sound.status()
    st["hint"] = mochi_sound.hint(st) if st["available"] else st.get("error", "")
    return st


def _power_state():
    return {"battery": mochi_power.battery(), "profiles": mochi_power.profiles(),
            "brightness": mochi_power.brightness()}


def _notify_state(hidden):
    if not mochi_notify.available():
        return {"available": False, "items": [], "dnd": False}
    return {"available": True, "items": mochi_notify.everything(hidden), "dnd": mochi_notify.dnd()}


def _windows_state():
    if not mochi_hypr.available():
        return {"available": False, "clients": [], "workspaces": [], "active": None, "active_ws": 1, "monitors": []}
    screens = mochi_hypr.monitors()
    return {"available": True, "clients": mochi_hypr.clients(), "workspaces": mochi_hypr.workspaces(),
            "active": mochi_hypr.active_window(), "monitors": screens,
            "active_ws": next((m["workspace"] for m in screens if m["focused"]), 1)}


def _keymap_state():
    """The layout in use now, short enough for the top bar."""
    boards = mochi_hypr.query("devices").get("keyboards", [])
    main = next((k for k in boards if k.get("main")), boards[0] if boards else None)
    if main is None:
        return {}
    codes = [c for c in (main.get("layout") or "us").split(",") if c]
    index = main.get("active_layout_index", 0)
    code = codes[index] if isinstance(index, int) and 0 <= index < len(codes) else codes[0]
    return {"count": len(codes), "name": main.get("active_keymap") or code, "short": code[:3].upper(),
            "device": main.get("name", "")}


class Usage:
    """Processor and memory use since the last look (from /proc, no extra process)."""

    def __init__(self):
        self.last = None

    @staticmethod
    def _cpu():
        with open("/proc/stat", encoding="ascii") as fh:
            v = [int(x) for x in fh.readline().split()[1:]]
        return sum(v[:8]), v[3] + v[4]

    def read(self):
        total, idle = self._cpu()
        cpu = 0.0
        if self.last and total > self.last[0]:
            cpu = 100 * (1 - (idle - self.last[1]) / (total - self.last[0]))
        self.last = (total, idle)
        mem = {}
        with open("/proc/meminfo", encoding="ascii") as fh:
            for line in fh:
                key, value = line.split(":", 1)
                if key in ("MemTotal", "MemAvailable"):
                    mem[key] = int(value.split()[0])
        used = mem["MemTotal"] - mem["MemAvailable"]
        return {"cpu": max(0.0, min(100.0, cpu)), "ram": 100 * used / mem["MemTotal"], "ram_used": used * 1024,
                "ram_total": mem["MemTotal"] * 1024}


def weather():
    """Today's weather from the helper (its own process: it loads a big library and leaves)."""
    try:
        res = subprocess.run(["/usr/libexec/mochi/mochi-weather"], capture_output=True, text=True, timeout=90)
        return json.loads(res.stdout)
    except (OSError, ValueError, subprocess.SubprocessError):
        raise RuntimeError("No weather right now") from None


def night_light_on():
    res = subprocess.run(["systemctl", "--user", "is-active", "--quiet", NIGHT_UNIT], check=False)
    return res.returncode == 0


NIGHT_UNIT = "mochi-night-light.service"
NIGHT_TEMPERATURE = "4500"


def night_light_available():
    return shutil.which("hyprsunset") is not None and mochi_hypr.available()


def set_night_light(on):
    """hyprsunset warms the screen colours while it runs; stopping it restores them."""
    if on:
        if night_light_on():
            return True
        res = subprocess.run(["systemd-run", "--user", "--quiet", "--collect", f"--unit={NIGHT_UNIT}",
                              "hyprsunset", "--temperature", NIGHT_TEMPERATURE],
                             capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(res.stderr.strip() or "Night Light couldn't start.")
        time.sleep(0.6)  # it exits at once if the compositor refuses colour changes
        if not night_light_on():
            raise RuntimeError("Night Light isn't supported by this screen or graphics driver.")
        return True
    subprocess.run(["systemctl", "--user", "stop", NIGHT_UNIT], capture_output=True, check=False)
    return False


class Sources:
    """Wires change signals to hub refreshes."""

    def __init__(self, hub, wm=None):
        """wm: who knows the windows (mochi_hypr, or mochi_labwc.Windows, or None)."""
        self.hub = hub
        self.wm = wm
        self.hidden = set()          # notification ids cleared in the centre
        self.first_seen = {}         # id -> datetime (mako keeps no times)
        self.subs = []
        self.net = Debounce(400, lambda: hub.refresh("net", _net_state))
        self.bt = Debounce(400, lambda: hub.refresh("bt", _bt_state))
        self.power = Debounce(300, lambda: hub.refresh("power", _power_state))
        self.sound = Debounce(150, lambda: hub.refresh("sound", _sound_state))
        self.notes = Debounce(250, self.refresh_notifications)
        self.windows = Debounce(40, self._read_windows)
        self.keymap = Debounce(100, lambda: hub.refresh("keymap", _keymap_state))
        self.usage = Usage()
        self.usage_source = 0
        self.weather_source = 0

    def start(self):
        try:
            system = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
            for sender, cb in (("org.freedesktop.NetworkManager", self.net), ("org.bluez", self.bt),
                               ("org.freedesktop.UPower", self.power),
                               ("org.freedesktop.UPower.PowerProfiles", self.power),
                               ("net.hadess.PowerProfiles", self.power)):
                self.subs.append(system.signal_subscribe(sender, None, None, None, None,
                                                         Gio.DBusSignalFlags.NONE,
                                                         lambda *a, c=cb: c()))
            # bluetoothd appearing later (adapter plugged in) is a NameOwnerChanged.
            self.subs.append(system.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus",
                                                     "NameOwnerChanged", None, None,
                                                     Gio.DBusSignalFlags.NONE, self._owner_changed))
            self.system = system
        except GLib.Error:
            self.system = None
        self._watch_sound()
        self._watch_notifications()
        if mochi_hypr.available():
            mochi_hypr.Events(self._hypr_event, lambda cb, *a: GLib.idle_add(lambda: cb(*a) and False)).start()
        # Slow safety net: catches anything a signal didn't announce.
        GLib.timeout_add_seconds(30, self._slow_poll)
        for d in (self.net, self.bt, self.power, self.sound, self.notes, self.windows):
            d()
        if mochi_hypr.available():
            self.keymap()

    def _read_windows(self):
        if self.wm is None or self.wm is mochi_hypr:
            self.hub.refresh("windows", _windows_state)
        else:                                 # labwc: the list is already here, and lives on this loop
            self.hub.set("windows", self.wm.state())

    def _owner_changed(self, _conn, _sender, _path, _iface, _signal, params):
        name = params.unpack()[0]
        if name == "org.bluez":
            self.bt()
        elif name == "org.freedesktop.NetworkManager":
            self.net()
        elif name.startswith("org.freedesktop.UPower") or name == "net.hadess.PowerProfiles":
            self.power()

    def _hypr_event(self, name, payload):
        if name in ("openwindow", "closewindow", "activewindowv2", "workspacev2", "createworkspacev2",
                    "destroyworkspacev2", "movewindowv2", "windowtitlev2", "focusedmonv2",
                    "monitoraddedv2", "monitorremoved", "changefloatingmode", "fullscreen", "activespecialv2"):
            self.windows()
        elif name == "activelayout":
            self.keymap()
        elif name == "urgent":
            self.hub.set("urgent", "0x" + payload)

    def watch_usage(self, on):
        """Sample processor and memory every 2 s, only while something shows it."""
        def sample():
            try:
                self.hub.set("usage", self.usage.read())
            except (OSError, ValueError, KeyError):
                self.usage_source = 0
                return False
            return True
        if on and not self.usage_source:
            sample()
            self.usage_source = GLib.timeout_add_seconds(2, sample)
        elif not on and self.usage_source:
            GLib.source_remove(self.usage_source)
            self.usage_source = 0

    def watch_weather(self, on):
        """Ask the weather helper now and every half hour, only while it is shown."""
        def ask():
            run_bg(weather, done=lambda st, err: self.hub.set("weather", st if not err else {
                "text": str(err), "icon": "cloud", "temperature": ""}))
            return True
        if on and not self.weather_source:
            ask()
            self.weather_source = GLib.timeout_add_seconds(1800, ask)
        elif not on and self.weather_source:
            GLib.source_remove(self.weather_source)
            self.weather_source = 0

    def _slow_poll(self):
        self.power()
        self.notes()
        return True

    # ---- sound: pw-dump prints JSON whenever anything in PipeWire changes
    def _watch_sound(self):
        if not shutil.which("pw-dump"):
            GLib.timeout_add_seconds(5, lambda: self.sound() or True)
            return
        threading.Thread(target=self._sound_thread, daemon=True).start()

    def _sound_thread(self):
        while True:
            try:
                proc = subprocess.Popen(["pw-dump", "--monitor", "--no-colors"], stdout=subprocess.PIPE,
                                        stderr=subprocess.DEVNULL, text=True, preexec_fn=die_with_parent)
            except OSError:
                return
            changes = mochi_sound.Changes()
            for line in proc.stdout:
                if changes.feed(line):
                    GLib.idle_add(lambda: self.sound() and False)
            proc.wait()
            GLib.idle_add(lambda: self.sound() and False)
            time.sleep(3)  # PipeWire restarted: reconnect

    # ---- notifications
    def _watch_notifications(self):
        address = os.environ.get("DBUS_SESSION_BUS_ADDRESS") or Gio.dbus_address_get_for_bus_sync(
            Gio.BusType.SESSION, None)
        try:
            conn = Gio.DBusConnection.new_for_address_sync(
                address, Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT |
                Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
            conn.add_filter(self._monitor_filter)
            conn.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus.Monitoring",
                           "BecomeMonitor", GLib.Variant("(asu)", ([
                               "type='method_call',interface='org.freedesktop.Notifications',member='Notify'",
                               "type='signal',interface='org.freedesktop.Notifications'"], 0)),
                           None, Gio.DBusCallFlags.NONE, 3000, None)
            self.monitor = conn
        except GLib.Error:
            self.monitor = None
            GLib.timeout_add_seconds(5, lambda: self.notes() or True)

    def _monitor_filter(self, _conn, message, incoming, *_rest):
        if not incoming or message.get_message_type() in (Gio.DBusMessageType.METHOD_RETURN,
                                                          Gio.DBusMessageType.ERROR):
            return message  # our own BecomeMonitor call and its answer
        GLib.idle_add(lambda: self.notes() and False)
        return None  # watched traffic: noted, never answered (monitors can't send)

    def refresh_notifications(self):
        def done(result, error):
            if error is None:
                now = datetime.datetime.now()
                for n in result["items"]:
                    n["time"] = self.first_seen.setdefault(n["id"], now if n["on_screen"] else None)
                self.hub.set("notes", result)
            else:
                self.hub.set("notes", {"available": False, "items": [], "dnd": False, "error": str(error)})
        run_bg(_notify_state, set(self.hidden), done=done)

    def hide_notifications(self, ids):
        self.hidden.update(ids)
        self.refresh_notifications()
