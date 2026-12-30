"""Live system state for the shell.

Each source is read on a worker thread (D-Bus calls and tools can be slow)
and refreshed when the service itself says something changed:

  network        NetworkManager signals (system bus)
  bluetooth      BlueZ signals (system bus)
  battery/power  UPower and power-profiles signals (system bus)
  brightness     the kernel wakes whoever waits on /sys/class/backlight/*/actual_brightness
  sound          `pw-dump --monitor` output (PipeWire has no D-Bus API)
  extra          Night Light and AI Boost: each of them leaves a file, which is watched
  notifications  Notify calls seen through a session-bus monitor, and mako's
                 own signal: its list or its modes (Do Not Disturb) changed
  windows        Hyprland's event socket

Results land in `Hub` on the main loop; widgets subscribe with hub.on().
"""

import contextlib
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
import mochi_graphics
import mochi_hypr
import mochi_look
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

    def stop(self):
        """Whoever asked for it is gone."""
        if self.source:
            GLib.source_remove(self.source)
            self.source = 0

    def now(self, then=None):
        """Without waiting: whoever just changed something wants to see it. then() runs when it has been read."""
        if self.source:
            GLib.source_remove(self.source)
            self.source = 0
        self.fn(then)


LITTLE = 2_000_000_000                      # bytes. Less than this on a disk (or 8% of a small one) is little room


def room_left(paths=("/", os.path.expanduser("~")), stat=os.statvfs):
    """(how much of "little room" there still is, the free bytes), of the fuller disk: below 1 somebody should know."""
    disks = []
    for path in paths:
        with contextlib.suppress(OSError, ZeroDivisionError):
            st = stat(path)
            free = st.f_bavail * st.f_frsize
            disks.append((free / min(LITTLE, st.f_blocks * st.f_frsize * .08), free))
    return min(disks, default=(9, 0))


class Hub:
    def __init__(self):
        self.state = {}
        self.listeners = {}
        self.busy = set()
        self.again = set()
        self.waiting = {}            # key -> who wants to know when it has been read
        self.began = {}              # key -> when the question was asked whose answer came last
        self.complete = {}           # key -> adds to an answer what only the desktop knows, and it does so when the answer arrives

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

    def refresh(self, key, fn, *args, then=None):
        """Read fn(*args) in the background; one read per key at a time. then() runs after one that began from now on."""
        if then:
            self.waiting.setdefault(key, []).append(then)
        if key in self.busy:
            self.again.add(key)
            return
        told, began = self.waiting.pop(key, []), time.monotonic()

        def done(result, error):
            self.busy.discard(key)
            self.began[key] = began
            if error is None:
                self.set(key, self.complete[key](result) if key in self.complete else result)
            else:
                self.set(key, {"available": False, "error": str(error)})
            for tell in told:
                tell()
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
    return {"battery": mochi_power.battery(), "profiles": mochi_power.profiles()}


LOWRAM = os.environ.get("MOCHI_LOWRAM_STATE", "/run/mochi/lowram.state")


def lowram_state():
    """Is AI Boost on? Its helper writes that down; asking the command would start another Python each time."""
    try:
        with open(LOWRAM, encoding="ascii") as f:
            return f.read().strip() == "on"
    except FileNotFoundError:
        return False                         # never switched on since the PC started


def set_lowram(on):
    res = subprocess.run(["mochi-lowram", "on" if on else "off"], capture_output=True, text=True, timeout=120)
    if res.returncode != 0:
        raise RuntimeError((res.stderr or res.stdout).strip().splitlines()[-1] if (res.stderr or res.stdout)
                           else "AI Boost couldn't change.")
    return on


def _extra_state():
    """None: it couldn't be asked."""
    boost = night = None
    with contextlib.suppress(OSError, ValueError):
        boost = lowram_state()
    with contextlib.suppress(mochi_hypr.HyprError):
        night = night_light_available() and night_light_on()
    return {"boost": boost, "night": night}


def _notify_state(hidden):
    try:
        return {"available": True, "dnd": mochi_notify.dnd(), "items": mochi_notify.everything(hidden)}
    except mochi_notify.NotifyError as err:
        return {"available": False, "items": [], "dnd": False, "error": str(err)}


def patiently(ask, seconds=8.0):
    """Hyprland answers and draws on one thread. While a heavy picture keeps it busy its answer is late, and that is no "no":
    ask again. (Only in the background.)"""
    until = time.monotonic() + seconds
    while True:
        try:
            return ask()
        except mochi_hypr.HyprError:
            if time.monotonic() > until or not mochi_hypr.available():
                raise
            time.sleep(.2)


def _windows_state():
    if not mochi_hypr.available():
        return {"available": False, "clients": [], "workspaces": [], "active": None, "active_ws": 1, "monitors": []}
    return patiently(_windows_now)


def _windows_now():
    screens = mochi_hypr.monitors()
    return {"available": True, "clients": mochi_hypr.clients(), "workspaces": mochi_hypr.workspaces(),
            "active": mochi_hypr.active_window(), "monitors": screens,
            "active_ws": next((m["workspace"] for m in screens if m["focused"]), 1)}


def _keymap_state():
    """The layout in use now, short enough for the top bar."""
    boards = patiently(lambda: mochi_hypr.query("devices")).get("keyboards", [])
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


NIGHT_UNIT = "mochi-night-light.service"
NIGHT_TEMPERATURE = "4500"


def night_light_available():
    return shutil.which("hyprsunset") is not None and mochi_hypr.available()


def night_light_on():
    """Warm colours have two ways to the screen, see set_night_light()."""
    if subprocess.run(["systemctl", "--user", "is-active", "--quiet", NIGHT_UNIT], check=False).returncode == 0:
        return True
    return mochi_hypr.available() and patiently(lambda: mochi_hypr.query("getoption decoration:screen_shader")).get("str") == mochi_look.NIGHT


def set_night_light(on):
    """hyprsunset warms the screen's colours while it runs: it asks Hyprland, and Hyprland asks the graphics card. Where the
    card can't, or its driver isn't asked, nothing at all would happen: there Hyprland warms the picture while it draws it."""
    if not mochi_graphics.tints():
        problem = None
        if night_light_on() != on:
            path = mochi_look.NIGHT if on else ""
            try:
                mochi_hypr.evaluate(f'hl.config({{ decoration = {{ screen_shader = "{path}" }} }})')
            except mochi_hypr.HyprError as err:
                problem = err                # too busy to say yes, perhaps, but it has done it
        if night_light_on() != on:
            raise problem or RuntimeError("Night Light isn't supported by this screen or graphics driver.")
        return on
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
        self.reaching = {}           # Bluetooth address -> "Connecting" or "Disconnecting", as asked for from here
        hub.complete["bt"] = self._with_reaching
        self.light = 0               # the watch on the screen's brightness
        self.net = Debounce(200, lambda then=None: hub.refresh("net", _net_state, then=then))
        self.bt = Debounce(200, lambda then=None: hub.refresh("bt", _bt_state, then=then))
        self.power = Debounce(300, lambda then=None: hub.refresh("power", _power_state, then=then))
        self.brightness = Debounce(30, self._read_brightness)
        self.extra = Debounce(100, lambda then=None: hub.refresh("extra", _extra_state, then=then))
        self.sound = Debounce(150, lambda then=None: hub.refresh("sound", _sound_state, then=then))
        self.notes = Debounce(250, lambda then=None: hub.refresh("notes", self._read_notes, then=then))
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
        self._watch_extras()
        if mochi_hypr.available():
            mochi_hypr.Events(self._hypr_event, lambda cb, *a: GLib.idle_add(lambda: cb(*a) and False)).start()
        # Slow safety net: catches anything a signal didn't announce.
        GLib.timeout_add_seconds(30, self._slow_poll)
        for d in (self.net, self.bt, self.power, self.brightness, self.sound, self.extra, self.notes, self.windows):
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

    def weather_again(self):
        """The PC has slept: what is shown may be hours old."""
        if self.weather_source:
            self.watch_weather(False)
            self.watch_weather(True)

    def _slow_poll(self):
        self.power()
        self.brightness()
        self.notes()
        if (self.hub.get("windows") or {}).get("error"):
            self.windows()                   # Hyprland didn't answer last time
        return True

    # ---- Bluetooth: BlueZ doesn't say that it is trying to reach a device; whoever asked it to does
    def _with_reaching(self, st):
        doing = {d["address"]: (self.reaching[d["address"]], d["name"]) for d in st["devices"] if d["address"] in self.reaching}
        return dict(st, doing={address: what for address, (what, _name) in doing.items()},
                    hint=" ".join(f"{what} {name}…" for what, name in doing.values()) or mochi_bt.hint(st))

    def under_way(self, address, what=None):
        """what: "Pairing", "Connecting" or "Disconnecting". None: that is over."""
        self.reaching = {a: w for a, w in {**self.reaching, address: what}.items() if w}
        if (self.hub.get("bt") or {}).get("available"):
            self.hub.set("bt", self._with_reaching(self.hub.get("bt")))

    def reach(self, device, told):
        """Connect a device, or disconnect it; told(error) runs when that is over. It counts as under way until an answer is
        there that knows how it ended: the one from before says the opposite, and would be seen for a moment."""
        address, on = device["address"], device["connected"]
        self.under_way(address, "Disconnecting" if on else "Connecting")

        def done(_result, error):
            told(error)
            self.bt.now(lambda: self.under_way(address))
        run_bg(mochi_bt.disconnect if on else mochi_bt.join, address, done=done)

    # ---- brightness: the keys, other programs and this desktop all go through the kernel, and it says so
    def _read_brightness(self, then=None):
        self._watch_brightness()             # perhaps the screen came later
        self.hub.refresh("brightness", mochi_power.brightness, then=then)

    def _watch_brightness(self):
        lights = [] if self.light else mochi_power.backlights()
        if not lights:
            return
        try:
            fd = os.open(os.path.join(lights[0]["path"], "actual_brightness"), os.O_RDONLY | os.O_CLOEXEC)
            os.read(fd, 32)
        except OSError:
            return                           # the slow poll will do

        def changed(fd, _condition):
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                os.read(fd, 32)              # only then it can wake again
            except OSError:
                os.close(fd)                 # the screen is gone
                self.light = 0
                return False
            self.brightness()
            return True
        self.light = GLib.io_add_watch(fd, GLib.PRIORITY_DEFAULT, GLib.IOCondition.PRI | GLib.IOCondition.ERR, changed)

    # ---- Night Light and AI Boost: a keyboard shortcut, a watcher or Mochi Settings can switch them, too
    def _watch_extras(self):
        """AI Boost writes down its state. Night Light is a unit made on the spot, and systemd keeps a file as long as there
        is one. (Not systemd's own signals: every question about a unit causes one, so asking never ends.)"""
        units = os.path.join(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}", "systemd/transient")
        with contextlib.suppress(OSError):
            os.makedirs(units, exist_ok=True)
        self.watched = []
        for path in (LOWRAM, os.path.join(units, NIGHT_UNIT)):
            with contextlib.suppress(GLib.Error):
                watch = Gio.File.new_for_path(path).monitor_file(Gio.FileMonitorFlags.NONE, None)
                watch.connect("changed", self.extra)
                self.watched.append(watch)

    # ---- sound: pw-dump prints JSON whenever anything in PipeWire changes
    def _watch_sound(self):
        if not shutil.which("pw-dump"):
            GLib.timeout_add_seconds(5, lambda: self.sound() or True)
            return
        mochi_sound.watch(lambda: GLib.idle_add(lambda: self.sound() and False), first=die_with_parent)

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
        # Whoever switches Do Not Disturb (Mochi Settings, makoctl): the bell must know.
        with contextlib.suppress(GLib.Error):
            self.session = Gio.bus_get_sync(Gio.BusType.SESSION, None)
            self.subs.append(self.session.signal_subscribe(None, "org.freedesktop.DBus.Properties", "PropertiesChanged", "/fr/emersion/Mako",
                                                           None, Gio.DBusSignalFlags.NONE, lambda *_: self.notes()))

    def _monitor_filter(self, _conn, message, incoming, *_rest):
        if not incoming or message.get_message_type() in (Gio.DBusMessageType.METHOD_RETURN,
                                                          Gio.DBusMessageType.ERROR):
            return message  # our own BecomeMonitor call and its answer
        GLib.idle_add(lambda: self.notes() and False)
        return None  # watched traffic: noted, never answered (monitors can't send)

    def _read_notes(self):
        st, now = _notify_state(set(self.hidden)), datetime.datetime.now()
        for n in st["items"]:
            n["time"] = self.first_seen.setdefault(n["id"], now if n["on_screen"] else None)
        return st

    def hide_notifications(self, ids):
        self.hidden.update(ids)
        self.notes.now()
