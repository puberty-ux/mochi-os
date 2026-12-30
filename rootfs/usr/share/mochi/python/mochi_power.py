"""Power, battery, brightness and session actions through system services.

  battery      UPower (org.freedesktop.UPower, the "display device")
  profiles     power-profiles API (tuned-ppd on Fedora; same D-Bus API as
               power-profiles-daemon)
  brightness   read from /sys/class/backlight, set through logind's
               Session.SetBrightness (no root, no helper)
  session      logind: power off, restart, suspend (polkit decides), log out
  sleeping     logind waits until the screen is locked (Guard)

Everything reports "not available" rather than guessing.
"""

import glob
import os
import subprocess
import threading

import gi

gi.require_version("Gio", "2.0")
from gi.repository import Gio, GLib  # noqa: E402

UPOWER = "org.freedesktop.UPower"
DISPLAY_DEVICE = "/org/freedesktop/UPower/devices/DisplayDevice"
PROFILES_NAMES = (("org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles"),
                  ("net.hadess.PowerProfiles", "/net/hadess/PowerProfiles"))
LOGIN = "org.freedesktop.login1"
LOGIN_PATH = "/org/freedesktop/login1"
SESSION_AUTO = "/org/freedesktop/login1/session/auto"
LIVE_MARKER = os.environ.get("MOCHI_LIVE_MARKER", "/run/mochi/live-no-password")
SYSROOT = os.environ.get("MOCHI_SYSROOT", "/")

BATTERY_STATES = {1: "charging", 2: "discharging", 3: "empty", 4: "full",
                  5: "not charging", 6: "discharging"}
PROFILE_LABELS = {"power-saver": "Power saver", "balanced": "Balanced", "performance": "Performance"}


class PowerError(Exception):
    pass


def _bus():
    try:
        return Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    except GLib.Error as err:
        raise PowerError("The system bus isn't available.") from err


def _call(name, path, iface, method, args=None, reply=None, timeout=10000, bus=None):
    try:
        res = (bus or _bus()).call_sync(name, path, iface, method, args,
                                        GLib.VariantType(reply) if reply else None,
                                        Gio.DBusCallFlags.ALLOW_INTERACTIVE_AUTHORIZATION, timeout, None)
    except GLib.Error as err:
        msg = err.message
        if "NotAuthorized" in msg or "AccessDenied" in msg or "Interactive authentication" in msg:
            raise PowerError("Not allowed: the password prompt was cancelled or refused.") from err
        if "ServiceUnknown" in msg or "NameHasNoOwner" in msg:
            raise PowerError("The service isn't running.") from err
        raise PowerError(msg) from err
    return res.unpack() if res is not None else None


def _props(name, path, iface, bus=None):
    return _call(name, path, "org.freedesktop.DBus.Properties", "GetAll",
                 GLib.Variant("(s)", (iface,)), "(a{sv})", bus=bus)[0]


def is_live():
    return os.path.exists(LIVE_MARKER)


# ---- battery -------------------------------------------------------------

def battery():
    """{'present', 'percent', 'state', 'minutes', 'on_battery'} or present=False."""
    try:
        bus = _bus()
        dev = _props(UPOWER, DISPLAY_DEVICE, "org.freedesktop.UPower.Device", bus)
        main = _props(UPOWER, "/org/freedesktop/UPower", UPOWER, bus)
    except PowerError:
        return {"present": False, "available": False}
    present = bool(dev.get("IsPresent")) and dev.get("Type") == 2
    state = BATTERY_STATES.get(dev.get("State", 0), "unknown")
    seconds = dev.get("TimeToEmpty", 0) if state == "discharging" else dev.get("TimeToFull", 0)
    return {"available": True, "present": present, "percent": round(dev.get("Percentage", 0)),
            "state": state, "minutes": int(seconds // 60) if seconds else None,
            "on_battery": bool(main.get("OnBattery", False)),
            "icon": dev.get("IconName") or "battery-missing-symbolic"}


def _time_left(b):
    h, m = divmod(b.get("minutes") or 0, 60)
    return f"{h} h {m} min" if h else f"{m} min" if m else ""


def battery_text(b):
    if not b.get("present"):
        return "No battery"
    text, left = f"{b['percent']}%, {b['state']}", _time_left(b)
    if left:
        text += f" ({left} {'until full' if b['state'] == 'charging' else 'left'})"
    return text


def battery_lines(b):
    """The same in two short lines, for a narrow place."""
    left = _time_left(b)
    return f"Battery {b['percent']}%\n" + (b["state"] if not left else f"full in {left}" if b["state"] == "charging" else f"{left} left")


# ---- power profiles ------------------------------------------------------

def _profiles_service(bus):
    for name, path in PROFILES_NAMES:
        try:
            props = _props(name, path, name, bus)
            return name, path, props
        except PowerError:
            continue
    return None, None, None


def profiles():
    """{'available', 'active', 'choices': [(id, label)]}"""
    try:
        bus = _bus()
    except PowerError:
        return {"available": False}
    name, _, props = _profiles_service(bus)
    if not name:
        return {"available": False}
    choices = [p.get("Profile") for p in props.get("Profiles", []) if p.get("Profile")]
    return {"available": True, "active": props.get("ActiveProfile", ""),
            "choices": [(c, PROFILE_LABELS.get(c, c.title())) for c in choices]}


def set_profile(profile):
    bus = _bus()
    name, path, props = _profiles_service(bus)
    if not name:
        raise PowerError("Power profiles aren't available on this PC.")
    if profile not in [p.get("Profile") for p in props.get("Profiles", [])]:
        raise PowerError(f"Unknown power profile: {profile}")
    _call(name, path, "org.freedesktop.DBus.Properties", "Set",
          GLib.Variant("(ssv)", (name, "ActiveProfile", GLib.Variant("s", profile))), bus=bus)
    return profile


# ---- brightness ----------------------------------------------------------

def backlights():
    out = []
    for dev in sorted(glob.glob(os.path.join(SYSROOT, "sys/class/backlight/*"))):
        try:
            with open(os.path.join(dev, "max_brightness"), encoding="ascii") as f:
                top = int(f.read().strip())
            with open(os.path.join(dev, "brightness"), encoding="ascii") as f:
                now = int(f.read().strip())
            with open(os.path.join(dev, "type"), encoding="ascii") as f:
                kind = f.read().strip()
        except (OSError, ValueError):
            continue
        if top > 0:
            out.append({"name": os.path.basename(dev), "path": dev, "max": top, "value": now, "type": kind,
                        "percent": round(100 * now / top)})
    # Firmware/platform interfaces are the ones that really drive laptop panels.
    rank = {"firmware": 0, "platform": 1, "raw": 2}
    return sorted(out, key=lambda b: rank.get(b["type"], 3))


def brightness():
    lights = backlights()
    return {"available": bool(lights), "percent": lights[0]["percent"] if lights else None}


def set_brightness(percent):
    lights = backlights()
    if not lights:
        raise PowerError("This screen's brightness can't be changed from the PC (no backlight control).")
    light = lights[0]
    percent = max(1, min(100, int(percent)))  # never fully black
    value = max(1, round(light["max"] * percent / 100))
    _call(LOGIN, SESSION_AUTO, "org.freedesktop.login1.Session", "SetBrightness",
          GLib.Variant("(ssu)", ("backlight", light["name"], value)))
    return percent


# ---- session -------------------------------------------------------------

ACTIONS = {"poweroff": ("CanPowerOff", "PowerOff"), "reboot": ("CanReboot", "Reboot"),
           "suspend": ("CanSuspend", "Suspend")}


def can(action):
    """'yes', 'challenge' (asks for a password), 'held' (something must not be cut off now, see `busy`; doing it all the same asks for a password),
    'no' or 'na' (not supported)."""
    check, _ = ACTIONS[action]
    try:
        said = _call(LOGIN, LOGIN_PATH, "org.freedesktop.login1.Manager", check, reply="(s)")[0]
    except PowerError:
        return "na"
    return "held" if "inhibit" in said else said                 # "inhibitor-blocked", "challenge-inhibitor-blocked"


def busy():
    """What must not be cut off now, in the words of whoever does it: ["The graphics driver is being installed"]. An update of the
    system says it this way, too."""
    try:
        locks = _call(LOGIN, LOGIN_PATH, "org.freedesktop.login1.Manager", "ListInhibitors", reply="(a(ssssuu))")[0]
    except PowerError:
        return []
    return list(dict.fromkeys(why for what, _who, why, mode, _uid, _pid in locks if mode.startswith("block") and "shutdown" in what.split(":")))


INTERACTIVE, SKIP_INHIBITORS = 1, 1 << 4                          # logind's own numbers (sd-login)


def do(action):
    """Whoever calls this has asked the person before, and has said what `busy` says."""
    if action not in ACTIONS:
        raise PowerError(f"Unknown action: {action}")
    _, method = ACTIONS[action]
    if can(action) == "held":
        _call(LOGIN, LOGIN_PATH, "org.freedesktop.login1.Manager", method + "WithFlags", GLib.Variant("(t)", (INTERACTIVE | SKIP_INHIBITORS,)), timeout=120000)
    else:
        _call(LOGIN, LOGIN_PATH, "org.freedesktop.login1.Manager", method, GLib.Variant("(b)", (True,)))


class Guard:
    """Before the PC sleeps, whatever makes it sleep (the menu, the lid, the battery), something has to be done first: the screen is locked. logind waits
    for that, five seconds at most, as long as somebody holds one of its "delay" locks. before() runs on a thread of its own; back() on the main
    loop, when the PC is awake again."""

    def __init__(self, before, back=lambda: None):
        self.before, self.back, self.lock = before, back, None
        try:
            self.bus = _bus()
        except PowerError:
            self.bus = None
            return
        self.ear = self.bus.signal_subscribe(LOGIN, LOGIN + ".Manager", "PrepareForSleep", LOGIN_PATH, None, Gio.DBusSignalFlags.NONE,
                                             lambda *a: self.told(a[5].unpack()[0]))
        self.hold()

    def hold(self):
        """Again after every sleep: a lock is good for one."""
        if self.lock is not None:
            return
        try:
            said, files = self.bus.call_with_unix_fd_list_sync(
                LOGIN, LOGIN_PATH, "org.freedesktop.login1.Manager", "Inhibit", GLib.Variant("(ssss)", ("sleep", "Mochi", "The screen is locked first", "delay")),
                GLib.VariantType("(h)"), Gio.DBusCallFlags.NONE, 5000, None, None)
            self.lock = files.get(said.unpack()[0])
        except GLib.Error:
            self.lock = None                     # then it sleeps without waiting

    def told(self, going):
        if not going:
            self.hold()
            self.back()
            return
        lock, self.lock = self.lock, None

        def work():
            try:
                self.before()
            finally:
                if lock is not None:
                    os.close(lock)
        threading.Thread(target=work, daemon=True).start()

    def end(self):
        if self.bus is not None:
            self.bus.signal_unsubscribe(self.ear)
        if self.lock is not None:
            os.close(self.lock)
            self.lock = None


def lock_screen(seconds=4.5):
    """Locks it, and comes back when it is locked. (In a scope of its own: the lock screen must not end with the desktop's program.)"""
    try:
        return subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "--collect", "mochi-lock", "--wait"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              timeout=seconds, check=False).returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def log_out():
    """End this login session (every app in it closes)."""
    _call(LOGIN, SESSION_AUTO, "org.freedesktop.login1.Session", "Terminate")
