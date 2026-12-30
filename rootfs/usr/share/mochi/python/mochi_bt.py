"""Mochi Bluetooth: adapters and devices through BlueZ (D-Bus, system bus).

Every state comes from BlueZ's object tree; every change is a BlueZ call.
BlueZ's D-Bus policy decides who may use it (local users of the active
session), so nothing here runs as root.

Pairing needs an "agent" that answers BlueZ's questions (confirm a code, type
a PIN). `Agent` answers through a callback, so the command line can ask in the
terminal and a window can show a dialog.

Shared by the `mochi-bt` command and the Mochi Connections window.
"""

import glob
import os
import struct
import time

from gi.repository import Gio, GLib

BLUEZ = "org.bluez"
ADAPTER = "org.bluez.Adapter1"
DEVICE = "org.bluez.Device1"
BATTERY = "org.bluez.Battery1"
AGENT_MANAGER = "org.bluez.AgentManager1"
PROPS = "org.freedesktop.DBus.Properties"
OBJMGR = "org.freedesktop.DBus.ObjectManager"
AGENT_PATH = "/org/mochi/bluetooth/agent"

ICONS = {"audio-headset": "Headset", "audio-headphones": "Headphones", "audio-card": "Speaker",
         "input-keyboard": "Keyboard", "input-mouse": "Mouse", "input-gaming": "Game controller",
         "input-tablet": "Drawing tablet", "phone": "Phone", "computer": "Computer",
         "camera-video": "Camera", "printer": "Printer", "watch": "Watch"}


AWAY = "Couldn't reach the device. Is it on and close by?"
BUSY = "The device said no. It may be in use with a phone or another PC."


class BtError(Exception):
    """A Bluetooth action failed; the message is meant for people."""


def _bus():
    try:
        return Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    except GLib.Error as err:
        raise BtError("The system message bus is not reachable.") from err


def _friendly(err):
    msg = err.message if isinstance(err, GLib.Error) else str(err)
    table = [("org.bluez.Error.NotReady", "Bluetooth is off. Turn it on first."),
             ("org.bluez.Error.Blocked", "Bluetooth is blocked (airplane mode or a hardware switch)."),
             ("rfkill", "Bluetooth is blocked (airplane mode or a hardware switch)."),
             ("org.bluez.Error.AuthenticationFailed", "Pairing failed: the codes didn't match or the device refused."),
             ("org.bluez.Error.AuthenticationCanceled", "Pairing was cancelled."),
             ("org.bluez.Error.AuthenticationRejected", "Pairing was rejected."),
             ("org.bluez.Error.AuthenticationTimeout", "The device didn't answer in time. Put it in pairing mode and try again."),
             ("org.bluez.Error.ConnectionAttemptFailed", AWAY),
             ("org.bluez.Error.AlreadyExists", "Already paired."),
             ("org.bluez.Error.AlreadyConnected", "Already connected."),
             ("org.bluez.Error.NotConnected", "Not connected."),
             ("org.bluez.Error.InProgress", "Already busy with this device. Wait a moment."),
             ("org.bluez.Error.DoesNotExist", "That device is gone. Search again."),
             # What BlueZ says when connecting fails: "br-connection-page-timeout", "le-connection-refused" …
             ("connection-canceled", "Stopped."), ("aborted-by-local", "Stopped."),
             ("connection-page-timeout", AWAY), ("connection-timeout", AWAY), ("connection-create-socket", AWAY),
             ("connection-refused", BUSY), ("aborted-by-remote", BUSY),
             ("connection-key-missing", "The device doesn't know this PC any more. Remove it here and pair it again."),
             ("connection-profile-unavailable", "This PC can't use what the device offers."),
             ("connection-not-supported", "This PC can't use what the device offers."),
             ("connection-adapter-not-powered", "Bluetooth is off. Turn it on first."),
             ("connection-already-connected", "Already connected."),
             ("connection-busy", "Already busy with this device. Wait a moment."),
             ("br-connection-", "Couldn't connect. Try again."), ("le-connection-", "Couldn't connect. Try again."),
             ("AccessDenied", "Not allowed: Bluetooth is only for the person at this computer."),
             ("ServiceUnknown", "The Bluetooth service is not running."),
             ("was not provided by any", "The Bluetooth service is not running.")]
    for key, text in table:
        if key in msg:
            return text
    return msg.split(":", 2)[-1].strip() or "The Bluetooth action failed."


def _call(path, iface, method, args=None, reply=None, timeout=30000, bus=None):
    try:
        res = (bus or _bus()).call_sync(BLUEZ, path, iface, method, args,
                                        GLib.VariantType(reply) if reply else None,
                                        Gio.DBusCallFlags.NONE, timeout, None)
    except GLib.Error as err:
        raise BtError(_friendly(err)) from err
    return res.unpack() if res is not None else None


def available():
    """Is the Bluetooth service (bluetoothd) running?"""
    try:
        res = _bus().call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                               "NameHasOwner", GLib.Variant("(s)", (BLUEZ,)), GLib.VariantType("(b)"),
                               Gio.DBusCallFlags.NONE, 3000, None)
        return res.unpack()[0]
    except (GLib.Error, BtError):
        return False


def _objects(bus=None):
    return _call("/", OBJMGR, "GetManagedObjects", reply="(a{oa{sa{sv}}})", bus=bus)[0]


def _set(path, iface, name, value, bus=None):
    _call(path, PROPS, "Set", GLib.Variant("(ssv)", (iface, name, value)), bus=bus)


def listen(changed):
    """changed() on the main loop when a device comes, goes, is paired or connected. Returns what ends it."""
    try:
        bus = _bus()
    except BtError:
        return lambda: None
    ears = [bus.signal_subscribe(BLUEZ, iface, None, None, None, Gio.DBusSignalFlags.NONE, lambda *_: changed()) for iface in (OBJMGR, PROPS)]
    return lambda: [bus.signal_unsubscribe(e) for e in ears] and None


def state():
    """Adapters and devices as BlueZ sees them right now."""
    if not available():
        return {"available": False, "adapters": [], "devices": []}
    objs = _objects()
    adapters, devices = [], []
    for path, ifaces in sorted(objs.items()):
        if ADAPTER in ifaces:
            a = ifaces[ADAPTER]
            adapters.append({"path": path, "name": a.get("Alias") or a.get("Name", path.rsplit("/", 1)[-1]),
                             "address": a.get("Address", ""), "powered": bool(a.get("Powered")),
                             "discovering": bool(a.get("Discovering")),
                             "discoverable": bool(a.get("Discoverable"))})
        if DEVICE in ifaces:
            d = ifaces[DEVICE]
            icon = d.get("Icon", "")
            battery = ifaces.get(BATTERY, {}).get("Percentage")
            devices.append({"path": path, "address": d.get("Address", ""),
                            "name": d.get("Alias") or d.get("Name") or d.get("Address", "?"),
                            "kind": ICONS.get(icon, "Device"), "icon": icon,
                            "paired": bool(d.get("Paired")), "connected": bool(d.get("Connected")),
                            "trusted": bool(d.get("Trusted")), "blocked": bool(d.get("Blocked")),
                            "rssi": d.get("RSSI"), "battery": int(battery) if battery is not None else None,
                            "adapter": d.get("Adapter", "")})
    adapters.sort(key=lambda a: not a["powered"])                # everybody goes by the first one: "off" means that none of them is on
    devices.sort(key=lambda d: (not d["connected"], not d["paired"], d["name"].lower()))
    return {"available": True, "adapters": adapters, "devices": devices}


def _adapter(st=None):
    st = st or state()
    if not st["available"]:
        raise BtError("The Bluetooth service is not running.")
    if not st["adapters"]:
        raise BtError("No Bluetooth adapter found. Plug in a USB Bluetooth dongle, or check it isn't disabled in the firmware settings.")
    return st["adapters"][0]


def _device(address, st=None):
    st = st or state()
    for d in st["devices"]:
        if d["address"].lower() == address.lower() or d["name"] == address:
            return d
    raise BtError(f"No Bluetooth device '{address}'. Search first, and put the device in pairing mode.")


def locks():
    """What keeps Bluetooth off below BlueZ: {"soft": airplane keys and earlier sessions, "hard": a real switch}."""
    found = {"soft": False, "hard": False}
    for lock in glob.glob(os.path.join(os.environ.get("MOCHI_SYSFS", "/sys"), "class/rfkill/*")):
        try:
            with open(os.path.join(lock, "type"), encoding="ascii") as f:
                if f.read().strip() != "bluetooth":
                    continue
            for kind in found:
                with open(os.path.join(lock, kind), encoding="ascii") as f:
                    found[kind] = found[kind] or f.read().strip() == "1"
        except OSError:
            continue                         # unplugged meanwhile
    return found


def _order(which, order, soft):
    """The person at the PC may write to this file; it takes one small order (struct rfkill_event: which switch, kind 2 is Bluetooth,
    order 2 is "change this one", 3 "change all of the kind", then soft, hard)."""
    fd = os.open(os.environ.get("MOCHI_RFKILL", "/dev/rfkill"), os.O_WRONLY)
    try:
        os.write(fd, struct.pack("=IBBBB", which, 2, order, soft, 0))
    finally:
        os.close(fd)


def unlock():
    """Take the soft lock away."""
    try:
        _order(0, 3, 0)
    except OSError as err:
        raise BtError("Bluetooth is blocked (airplane mode or a hardware switch).") from err


def stay_off(path):
    """BlueZ switches every adapter on when the PC starts, whatever was chosen. What the kernel holds off stays off: systemd remembers its soft locks
    over a restart. Only the adapter's own lock ("hci0"), not the one that some laptops have for the whole part: with that one the adapter is gone."""
    for lock in glob.glob(os.path.join(os.environ.get("MOCHI_SYSFS", "/sys"), "class/rfkill/*")):
        try:
            with open(os.path.join(lock, "name"), encoding="ascii") as f:
                mine = f.read().strip() == path.rsplit("/", 1)[-1]
            if mine:
                with open(os.path.join(lock, "index"), encoding="ascii") as f:
                    _order(int(f.read()), 2, 1)
        except (OSError, ValueError):
            continue                         # it is off now all the same, only not after the next start


def set_powered(on, patience=3.0):
    """On: the adapter that Mochi uses. Off: all of them (a stick beside the one that is built in would go on sending, also in airplane mode)."""
    st = state()
    adapter, others = _adapter(st), [a for a in st["adapters"][1:] if a["powered"]]
    lock = locks() if on else {}
    if lock.get("hard"):
        raise BtError("Bluetooth is switched off by a hardware switch or key.")
    if lock.get("soft"):
        unlock()
    until = time.monotonic() + (patience if lock.get("soft") else 0)
    while True:
        try:
            _set(adapter["path"], ADAPTER, "Powered", GLib.Variant("b", on))
            if not on:
                stay_off(adapter["path"])
                for other in others:
                    _set(other["path"], ADAPTER, "Powered", GLib.Variant("b", False))
                    stay_off(other["path"])
            return on
        except BtError:                      # BlueZ hears of the lock a moment later, or is already at it
            if time.monotonic() > until:
                raise
            time.sleep(.15)


def set_visible(on):
    """Can other devices find this PC? BlueZ switches it off again after three minutes by itself; here it lasts until somebody says so."""
    adapter = _adapter()["path"]
    _set(adapter, ADAPTER, "DiscoverableTimeout", GLib.Variant("u", 0 if on else 180))
    if on:
        _set(adapter, ADAPTER, "Pairable", GLib.Variant("b", True))
    _set(adapter, ADAPTER, "Discoverable", GLib.Variant("b", on))


def start_discovery(classic=False):
    """classic: only the older kind of Bluetooth, the one that sends files. Else the search spends most of its time on the newer one."""
    adapter = _adapter()
    if not adapter["powered"]:
        raise BtError("Bluetooth is off. Turn it on first.")
    if classic:
        _call(adapter["path"], ADAPTER, "SetDiscoveryFilter", GLib.Variant("(a{sv})", ({"Transport": GLib.Variant("s", "bredr")},)))
    if classic or not adapter["discovering"]:                    # another program may be at it, too: that search is not for us
        _call(adapter["path"], ADAPTER, "StartDiscovery")
    return True


def stop_discovery():
    adapter = _adapter()
    if adapter["discovering"]:
        try:
            _call(adapter["path"], ADAPTER, "StopDiscovery")
        except BtError:
            pass  # another app may own the scan
    return True


def connect(address):
    dev = _device(address)
    if not dev["paired"]:
        raise BtError(f"Pair with {dev['name']} first.")
    _call(dev["path"], DEVICE, "Connect", timeout=60000)
    return dev["name"]


def join(address):
    """Connect a device, however that comes about: some do it by themselves as soon as they are paired."""
    dev = _device(address)
    try:
        return dev["name"] if dev["connected"] else connect(address)
    except BtError as err:
        if "AlreadyConnected" in str(err.__cause__) or _device(address)["connected"]:
            return dev["name"]
        raise


def disconnect(address):
    dev = _device(address)
    _call(dev["path"], DEVICE, "Disconnect")
    return dev["name"]


def remove(address):
    """Forget a device (unpair it)."""
    st = state()
    dev = _device(address, st)
    adapter = dev["adapter"] or _adapter(st)["path"]
    _call(adapter, ADAPTER, "RemoveDevice", GLib.Variant("(o)", (dev["path"],)))
    return dev["name"]


AGENT_XML = """<node><interface name="org.bluez.Agent1">
<method name="Release"/>
<method name="RequestPinCode"><arg type="o" direction="in"/><arg type="s" direction="out"/></method>
<method name="DisplayPinCode"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="RequestPasskey"><arg type="o" direction="in"/><arg type="u" direction="out"/></method>
<method name="DisplayPasskey"><arg type="o" direction="in"/><arg type="u" direction="in"/><arg type="q" direction="in"/></method>
<method name="RequestConfirmation"><arg type="o" direction="in"/><arg type="u" direction="in"/></method>
<method name="RequestAuthorization"><arg type="o" direction="in"/></method>
<method name="AuthorizeService"><arg type="o" direction="in"/><arg type="s" direction="in"/></method>
<method name="Cancel"/>
</interface></node>"""


class Agent:
    """Answers BlueZ's pairing questions.

    ask(kind, device_name, value, done) is called for each question; call
    done(answer) when the person has answered (now or later):
      "confirm" (value = 6-digit code) -> done(True/False)
      "pin"     (value None)           -> done("1234") or done(None)
      "passkey" (value None)           -> done(123456) or done(None)
      "show"    (value = code to type on the device) -> no answer needed
      "authorize" (value None)         -> done(True/False)
    names: {address: name} of the devices that are known already. (For others BlueZ is asked, and that has to be waited for.)
    gone(): the question needs no answer any more. The other side has said no, or has waited too long.
    """

    def __init__(self, ask, capability="KeyboardDisplay", names=None, gone=None):
        self.ask, self.gone = ask, gone
        self.names = names or {}
        self.capability = capability
        self.reg_id = None
        self.bus = None

    def _name(self, path):
        address = path.rsplit("dev_", 1)[-1].replace("_", ":")
        if address in self.names:
            return self.names[address]
        try:
            props = _call(path, PROPS, "GetAll", GLib.Variant("(s)", (DEVICE,)), "(a{sv})", bus=self.bus)[0]
            return props.get("Alias") or props.get("Address") or path
        except BtError:
            return path

    def _method(self, _conn, _sender, _path, _iface, method, params, invocation):
        args = params.unpack()
        rejected = ("org.bluez.Error.Rejected", "Rejected")

        def answer_bool(ok):
            invocation.return_value(None) if ok else invocation.return_dbus_error(*rejected)

        if method == "RequestConfirmation":
            self.ask("confirm", self._name(args[0]), f"{args[1]:06d}", answer_bool)
        elif method in ("RequestAuthorization", "AuthorizeService"):
            self.ask("authorize", self._name(args[0]), None, answer_bool)
        elif method == "RequestPinCode":
            self.ask("pin", self._name(args[0]), None,
                     lambda pin: invocation.return_value(GLib.Variant("(s)", (pin,))) if pin
                     else invocation.return_dbus_error(*rejected))
        elif method == "RequestPasskey":
            self.ask("passkey", self._name(args[0]), None,
                     lambda key: invocation.return_value(GLib.Variant("(u)", (int(key),))) if key is not None
                     else invocation.return_dbus_error(*rejected))
        elif method in ("DisplayPasskey", "DisplayPinCode"):
            code = f"{args[1]:06d}" if method == "DisplayPasskey" else args[1]
            self.ask("show", self._name(args[0]), code, lambda _x=None: None)
            invocation.return_value(None)
        else:  # Release, Cancel
            invocation.return_value(None)
            if method == "Cancel" and self.gone:
                self.gone()

    def register(self):
        self.bus = _bus()
        info = Gio.DBusNodeInfo.new_for_xml(AGENT_XML).interfaces[0]
        self.reg_id = self.bus.register_object(AGENT_PATH, info, self._method, None, None)
        _call("/org/bluez", AGENT_MANAGER, "RegisterAgent",
              GLib.Variant("(os)", (AGENT_PATH, self.capability)), bus=self.bus)
        try:
            _call("/org/bluez", AGENT_MANAGER, "RequestDefaultAgent", GLib.Variant("(o)", (AGENT_PATH,)), bus=self.bus)
        except BtError:
            pass  # another agent is the default; BlueZ still asks ours for our own pairings
        return self

    def unregister(self):
        if self.reg_id is None:
            return
        try:
            _call("/org/bluez", AGENT_MANAGER, "UnregisterAgent", GLib.Variant("(o)", (AGENT_PATH,)), bus=self.bus)
        except BtError:
            pass
        self.bus.unregister_object(self.reg_id)
        self.reg_id = None


def pair_async(address, done):
    """Pair (and trust) a device without blocking; done(error_text or None).

    Needs a registered Agent and a running GLib main loop.
    """
    dev = _device(address)
    bus = _bus()

    def finished(source, result):
        try:
            source.call_finish(result)
        except GLib.Error as err:
            done(_friendly(err))
            return
        try:
            _set(dev["path"], DEVICE, "Trusted", GLib.Variant("b", True), bus=bus)
        except BtError:
            pass
        done(None)

    bus.call(BLUEZ, dev["path"], DEVICE, "Pair", None, None, Gio.DBusCallFlags.NONE, 90000, None, finished)
    return dev["name"]


def pair(address, ask):
    """Pair and trust a device, answering BlueZ through ask (see Agent). Blocks."""
    agent = Agent(ask).register()
    loop = GLib.MainLoop()
    outcome = {}

    def done(error):
        outcome["error"] = error
        loop.quit()
    try:
        name = pair_async(address, done)
        loop.run()
    finally:
        agent.unregister()
    if outcome.get("error"):
        raise BtError(outcome["error"])
    return name


def adapters_in_kernel():
    """Bluetooth adapters the kernel knows about, even while bluetoothd is stopped."""
    sysdir = os.environ.get("MOCHI_SYS_BLUETOOTH", "/sys/class/bluetooth")
    try:
        return sorted(n for n in os.listdir(sysdir) if n.startswith("hci"))
    except OSError:
        return []


def hint(st):
    if not st["available"]:
        # bluetoothd only starts when the kernel has an adapter: say which case it is.
        if not adapters_in_kernel():
            return "No Bluetooth adapter found."
        return "The Bluetooth service is not running."
    if not st["adapters"]:
        return "No Bluetooth adapter found."
    a = st["adapters"][0]
    if not a["powered"]:
        return "Bluetooth is off."
    connected = [d["name"] for d in st["devices"] if d["connected"]]
    if connected:
        return "Connected: " + ", ".join(connected) + "."
    return "Bluetooth is on. No device connected."
