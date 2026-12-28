"""Mochi networking: Wi-Fi, Ethernet, phone tethering and mobile broadband.

Talks to NetworkManager over D-Bus (system bus) only. Every state shown comes
from NetworkManager; every change is a NetworkManager call, so its polkit
rules decide what a user may do (nothing here runs as root).

Shared by the `mochi-net` command and the Mochi Connections window.
"""

import contextlib
import os
import re
import subprocess
import time
import urllib.parse

from gi.repository import Gio, GLib

NM = "org.freedesktop.NetworkManager"
NM_PATH = "/org/freedesktop/NetworkManager"
SETTINGS_PATH = "/org/freedesktop/NetworkManager/Settings"
DEV = NM + ".Device"
WIFI = NM + ".Device.Wireless"
WIRED = NM + ".Device.Wired"
AP = NM + ".AccessPoint"
ACTIVE = NM + ".Connection.Active"
CONN = NM + ".Settings.Connection"
PORTAL = "http://fedoraproject.org/static/hotspot.txt"
PROPS = "org.freedesktop.DBus.Properties"

# NMDeviceType
TYPES = {1: "ethernet", 2: "wifi", 5: "bluetooth", 8: "modem", 30: "wifi-p2p"}
# NMDeviceState
STATES = {0: "unknown", 10: "unmanaged", 20: "unavailable", 30: "disconnected",
          40: "connecting", 50: "connecting", 60: "needs password", 70: "getting an address",
          80: "checking", 90: "connecting", 100: "connected", 110: "disconnecting", 120: "failed"}
JOINING = range(40, 100)             # on its way to a connection
# What kind of phone or adapter sits behind a USB network driver.
PHONE_DRIVERS = {"rndis_host": "Android phone (USB tethering)",
                 "cdc_ncm": "Phone (USB tethering)",
                 "cdc_ether": "Phone or USB network adapter",
                 "ipheth": "iPhone (USB tethering)"}
# NM80211ApSecurityFlags
SEC_KEY_PSK = 0x100
SEC_KEY_8021X = 0x200
SEC_KEY_SAE = 0x400
SEC_KEY_OWE = 0x800
AP_FLAG_PRIVACY = 0x1


class NetError(Exception):
    """A network action failed; the message is meant for people."""


def _bus():
    try:
        return Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
    except GLib.Error as err:
        raise NetError("The system message bus is not reachable.") from err


def _friendly(err):
    msg = err.message if isinstance(err, GLib.Error) else str(err)
    if "PermissionDenied" in msg or "NotAuthorized" in msg or "not authorized" in msg.lower():
        return "Not allowed: your account may not change this network setting."
    if "ServiceUnknown" in msg or "was not provided by any" in msg:
        return "NetworkManager is not running."
    if "UnknownConnection" in msg or "UnknownDevice" in msg:
        return "That network or device is gone. Try again."
    return msg.split(":", 2)[-1].strip() or "The network action failed."


def _call(path, iface, method, args=None, reply=None, timeout=20000, bus=None):
    try:
        res = (bus or _bus()).call_sync(NM, path, iface, method, args,
                                        GLib.VariantType(reply) if reply else None,
                                        Gio.DBusCallFlags.NONE, timeout, None)
    except GLib.Error as err:
        raise NetError(_friendly(err)) from err
    return res.unpack() if res is not None else None


def _all(path, iface, bus=None):
    return _call(path, PROPS, "GetAll", GLib.Variant("(s)", (iface,)), "(a{sv})", bus=bus)[0]


def _get(path, iface, name, bus=None):
    return _call(path, PROPS, "Get", GLib.Variant("(ss)", (iface, name)), "(v)", bus=bus)[0]


def available():
    """Is NetworkManager running?"""
    try:
        bus = _bus()
        res = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                            "NameHasOwner", GLib.Variant("(s)", (NM,)), GLib.VariantType("(b)"),
                            Gio.DBusCallFlags.NONE, 3000, None)
        return res.unpack()[0]
    except (GLib.Error, NetError):
        return False


def _ssid(raw):
    if isinstance(raw, (bytes, bytearray)):
        data = bytes(raw)
    else:
        data = bytes(raw or [])
    return data.decode("utf-8", "replace")


def _security(ap):
    flags = ap.get("RsnFlags", 0) | ap.get("WpaFlags", 0)
    if flags & SEC_KEY_8021X:
        return "enterprise", "WPA Enterprise (sign-in with a user name)"
    if flags & SEC_KEY_SAE:
        return "sae", "WPA3"
    if flags & SEC_KEY_PSK:
        return "psk", "WPA2"
    if flags & SEC_KEY_OWE:
        return "owe", "Open (encrypted)"
    if ap.get("Flags", 0) & AP_FLAG_PRIVACY:
        return "wep", "WEP (old, not secure)"
    return "open", "Open (no password)"


def _ip4(path, bus):
    if not path or path == "/":
        return None
    try:
        data = _get(path, NM + ".IP4Config", "AddressData", bus)
    except NetError:
        return None
    return data[0]["address"] if data else None


def _kind(dtype, driver):
    kind = TYPES.get(dtype)
    if kind == "ethernet" and driver in PHONE_DRIVERS:
        return "phone"
    return kind


def _label(kind, driver, iface):
    if kind == "phone":
        return PHONE_DRIVERS[driver]
    return {"wifi": "Wi-Fi", "ethernet": "Ethernet (cable)", "modem": "Mobile broadband",
            "bluetooth": "Bluetooth network", "wifi-p2p": "Wi-Fi Direct"}.get(kind, iface)


def devices(bus=None):
    """Network adapters NetworkManager knows (loopback and virtual ones left out)."""
    bus = bus or _bus()
    out = []
    for path in _call(NM_PATH, NM, "GetDevices", reply="(ao)", bus=bus)[0]:
        props = _all(path, DEV, bus)
        kind = _kind(props.get("DeviceType"), props.get("Driver", ""))
        if kind is None:
            continue
        state = props.get("State", 0)
        dev = {"path": path, "iface": props.get("Interface", ""), "kind": kind,
               "label": _label(kind, props.get("Driver", ""), props.get("Interface", "")),
               "driver": props.get("Driver", ""), "state": state,
               "state_text": STATES.get(state, "unknown"), "connected": state == 100,
               "managed": bool(props.get("Managed", True)),
               "ip4": _ip4(props.get("Ip4Config"), bus) if state == 100 else None,
               "connection": None, "ssid": None, "strength": None, "speed": None}
        active = props.get("ActiveConnection")
        dev["active"] = active if active and active != "/" else None
        if dev["active"]:
            try:
                dev["connection"] = _get(active, ACTIVE, "Id", bus)
            except NetError:
                pass
        if kind == "wifi":
            try:
                ap = _all(path, WIFI, bus).get("ActiveAccessPoint")
            except NetError:
                ap = None
            if ap and ap != "/":
                try:
                    app = _all(ap, AP, bus)
                    dev["ssid"] = _ssid(app.get("Ssid"))
                    dev["strength"] = int(app.get("Strength", 0))
                except NetError:
                    pass
        elif kind in ("ethernet", "phone"):
            try:
                wired = _all(path, WIRED, bus)
                dev["speed"] = wired.get("Speed") or None
                dev["cable"] = bool(wired.get("Carrier", True))
            except NetError:
                dev["cable"] = None
        out.append(dev)
    return out


def listen(changed):
    """changed() on the main loop when an adapter comes, goes or changes its state. Returns what ends it."""
    try:
        bus = _bus()
    except NetError:
        return lambda: None
    ears = [bus.signal_subscribe(NM, iface, name, None, None, Gio.DBusSignalFlags.NONE, lambda *_: changed())
            for iface, name in ((NM, "DeviceAdded"), (NM, "DeviceRemoved"), (DEV, "StateChanged"))]
    return lambda: [bus.signal_unsubscribe(e) for e in ears] and None


def status():
    """Everything a status display needs, read from NetworkManager."""
    if not available():
        return {"available": False, "devices": [], "wifi_enabled": False, "wifi_hardware": False, "wwan_enabled": False,
                "networking": False, "primary": None, "connectivity": "unknown"}
    bus = _bus()
    nm = _all(NM_PATH, NM, bus)
    connectivity = {1: "none", 2: "portal", 3: "limited", 4: "full"}.get(nm.get("Connectivity", 0), "unknown")
    return {"available": True, "devices": devices(bus),
            "wifi_enabled": bool(nm.get("WirelessEnabled", False)),
            "wifi_hardware": bool(nm.get("WirelessHardwareEnabled", True)),
            "networking": bool(nm.get("NetworkingEnabled", True)), "wwan_enabled": bool(nm.get("WwanEnabled", True)),
            "primary": nm.get("PrimaryConnection"),
            "connectivity": connectivity, "vpns": vpns(bus, nm.get("ActiveConnections", []))}


def in_use(st):
    """The adapter that this PC is online with: with a cable and Wi-Fi both connected, the one that NetworkManager
    sends everything through. None: nothing is connected."""
    on = [d for d in st["devices"] if d["connected"]]
    return next((d for d in on if d["active"] and d["active"] == st.get("primary")), on[0] if on else None)


def joining(st):
    """The adapter that is just being connected, or None."""
    return next((d for d in st["devices"] if d["state"] in JOINING), None)


def vpns(bus=None, active_paths=None):
    """VPN connections set up on this PC (WireGuard and VPN plugins), and which are on."""
    bus = bus or _bus()
    if active_paths is None:
        active_paths = _get(NM_PATH, NM, "ActiveConnections", bus)
    active = {}
    for path in active_paths:
        try:
            props = _all(path, ACTIVE, bus)
        except NetError:
            continue
        if props.get("State") in (1, 2):          # activating, activated
            active[props.get("Connection")] = path, props["State"] == 2
    out = []
    for path in _call(SETTINGS_PATH, NM + ".Settings", "ListConnections", reply="(ao)", bus=bus)[0]:
        try:
            conn = _call(path, CONN, "GetSettings", reply="(a{sa{sv}})", bus=bus)[0].get("connection", {})
        except NetError:
            continue
        if conn.get("type") in ("vpn", "wireguard"):
            where, on = active.get(path, (None, False))
            out.append({"name": conn.get("id", "VPN"), "path": path, "on": on, "busy": bool(where) and not on, "active": where})
    return sorted(out, key=lambda v: v["name"].lower())


def set_vpn(path, on):
    """Switch one VPN connection on or off."""
    bus = _bus()
    if on:
        _call(NM_PATH, NM, "ActivateConnection", GLib.Variant("(ooo)", (path, "/", "/")), "(o)", bus=bus)
        return True
    active = next((v["active"] for v in vpns(bus) if v["path"] == path), None)
    if active:
        _call(NM_PATH, NM, "DeactivateConnection", GLib.Variant("(o)", (active,)), bus=bus)
    return False


def add_vpn(filename):
    """Add a VPN from the file that its provider gives out: WireGuard (.conf) or OpenVPN (.ovpn). NetworkManager's own import.
    Returns {"name", "path", "login": whether it wants a user name and a password}."""
    kind = "openvpn" if filename.lower().endswith(".ovpn") else "wireguard"
    try:
        res = subprocess.run(["nmcli", "connection", "import", "type", kind, "file", filename],
                             capture_output=True, text=True, timeout=30, env=dict(os.environ, LC_ALL="C.UTF-8"))
    except (OSError, subprocess.SubprocessError) as err:
        raise NetError(f"Couldn't read that file: {err}") from err
    if res.returncode != 0:
        raise NetError((res.stderr or res.stdout).strip().replace("Error: ", "") or "That isn't a VPN file.")
    uuid = re.search(r"\(([0-9a-f-]{36})\)", res.stdout)
    if not uuid:
        return {"name": "VPN", "path": None, "login": False}
    bus = _bus()
    path = _call(SETTINGS_PATH, NM + ".Settings", "GetConnectionByUuid", GLib.Variant("(s)", (uuid[1],)), "(o)", bus=bus)[0]
    conn = _call(path, CONN, "GetSettings", reply="(a{sa{sv}})", bus=bus)[0]
    return {"name": conn["connection"].get("id", "VPN"), "path": path, "login": "password" in conn.get("vpn", {}).get("data", {}).get("connection-type", "")}


def vpn_login(path, user, password):
    """Give a VPN its user name and password. NetworkManager keeps them where only root can read."""
    bus = _bus()
    try:
        now = bus.call_sync(NM, path, CONN, "GetSettings", None, GLib.VariantType("(a{sa{sv}})"), Gio.DBusCallFlags.NONE, 10000, None).get_child_value(0)
    except GLib.Error as err:
        raise NetError(_friendly(err)) from err
    parts = {}
    for i in range(now.n_children()):
        part = now.get_child_value(i)
        inside = part.get_child_value(1)
        parts[part.get_child_value(0).get_string()] = {
            e.get_child_value(0).get_string(): e.get_child_value(1).get_variant() for e in map(inside.get_child_value, range(inside.n_children()))}
    parts["vpn"]["data"] = GLib.Variant("a{ss}", {**parts["vpn"]["data"].unpack(), "username": user, "password-flags": "0"})
    parts["vpn"]["secrets"] = GLib.Variant("a{ss}", {"password": password})
    _call(path, CONN, "Update", GLib.Variant("(a{sa{sv}})", (parts,)), bus=bus)


def portal_page():
    """The page to open where a hotel or café wants a sign-in first: any plain one, because the network answers with its own instead."""
    try:
        return _get(NM_PATH, NM, "ConnectivityCheckUri") or PORTAL
    except NetError:
        return PORTAL


def checks_portal():
    """Whether NetworkManager looks if a network wants a sign-in. None: it can't."""
    try:
        return _get(NM_PATH, NM, "ConnectivityCheckEnabled") if _get(NM_PATH, NM, "ConnectivityCheckAvailable") else None
    except NetError:
        return None


def set_checks_portal(on):
    _call(NM_PATH, "org.freedesktop.DBus.Properties", "Set", GLib.Variant("(ssv)", (NM, "ConnectivityCheckEnabled", GLib.Variant("b", on))))


def shared_folder(typed):
    """What somebody types for a folder on another PC, as the address that Files opens: \\\\PC\\Music, PC/Music or smb://PC/Music."""
    kind, _, rest = typed.strip().replace("\\", "/").rpartition("://")
    rest = rest.strip("/")
    if not rest or " " in rest.split("/")[0]:
        raise NetError("An address looks like this: \\\\PC\\Folder")
    return f"{kind or 'smb'}://" + urllib.parse.quote(rest, safe="/@:%")


def _wifi_devices(bus):
    return [d for d in devices(bus) if d["kind"] == "wifi"]


# ---------------------------------------------------------------- a network that this PC makes itself
CAN_AP, CAN_5GHZ = 0x40, 0x400       # NM80211: NMDeviceWifiCapabilities


def network_maker(bus=None):
    """The Wi-Fi adapter that can be a small router: {"path", "iface", "ssid": the network it is in now, "fast": knows 5 GHz}, or None."""
    bus = bus or _bus()
    for dev in _wifi_devices(bus):
        can = _get(dev["path"], WIFI, "WirelessCapabilities", bus)
        if dev["managed"] and can & CAN_AP:
            return {"path": dev["path"], "iface": dev["iface"], "ssid": dev["ssid"], "fast": bool(can & CAN_5GHZ)}
    return None


def _open_channel(iface):
    """A 5 GHz channel that anybody may use here without asking (which ones that are, the country decides). None: only 2.4 GHz is left,
    which every device knows but is slower."""
    try:
        phy = re.search(r"wiphy (\d+)", subprocess.run(["iw", "dev", iface, "info"], capture_output=True, text=True, timeout=5).stdout)[1]
        said = subprocess.run(["iw", "phy", "phy" + phy, "channels"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError, TypeError):
        return None
    for part in re.split(r"\n\s*\* ", said):
        found = re.match(r"5\d\d\d(?:\.\d)? MHz \[(\d+)\]", part)
        if found and int(found[1]) in (36, 40, 44, 48, 149, 153, 157, 161) and not re.search(r"disabled|No IR|Radar", part, re.I):
            return int(found[1])
    return None


class OwnNetwork:
    """A small Wi-Fi network that this PC makes, for a place without one. Its adapter leaves the network it was in, and goes back afterwards.

    NetworkManager gives the others their addresses, and lets them into the internet if this PC has it another way. The network belongs
    to the program that asked for it: it is gone with stop(), and by itself when the program ends, however it ends."""

    def __init__(self, ssid, password):
        self.ssid, self.password, self.active, self.iface, self.address = ssid, password, None, None, None

    def _settings(self, channel):
        import getpass
        text, words, number = (lambda v: GLib.Variant("s", v)), (lambda *v: GLib.Variant("as", v)), (lambda v: GLib.Variant("u", v))
        wifi = {"ssid": GLib.Variant("ay", self.ssid.encode()), "mode": text("ap"), "band": text("a" if channel else "bg")}
        if channel:
            wifi["channel"] = number(channel)
        return {"connection": {"id": text(self.ssid), "type": text("802-11-wireless"), "autoconnect": GLib.Variant("b", False),
                               "permissions": words(f"user:{getpass.getuser()}:")},
                "802-11-wireless": wifi,
                "802-11-wireless-security": {"key-mgmt": text("wpa-psk"), "psk": text(self.password), "proto": words("rsn"),
                                             "pairwise": words("ccmp"), "group": words("ccmp")},
                "ipv4": {"method": text("shared")}, "ipv6": {"method": text("ignore")}}

    def start(self, timeout=25.0):
        dev = network_maker()
        if dev is None:
            raise NetError("This PC has no Wi-Fi adapter that can make a network.")
        self.iface, trouble = dev["iface"], None
        for channel in dict.fromkeys((_open_channel(self.iface) if dev["fast"] else None, None)):
            try:
                self._try(dev["path"], channel, timeout)
                return self
            except NetError as err:
                trouble = err
                self.stop()
        raise trouble

    def _try(self, device, channel, timeout):
        bus = _bus()
        self.active = _call(NM_PATH, NM, "AddAndActivateConnection2",
                            GLib.Variant("(a{sa{sv}}ooa{sv})", (self._settings(channel), device, "/", {
                                "persist": GLib.Variant("s", "volatile"), "bind-activation": GLib.Variant("s", "dbus-client")})), "(ooa{sv})", bus=bus)[1]
        until = time.monotonic() + timeout
        while time.monotonic() < until:
            try:
                state = _get(self.active, ACTIVE, "State", bus)
            except NetError:
                state = 4
            if state == 2:
                self.address = _ip4(_get(self.active, ACTIVE, "Ip4Config", bus), bus)
                if self.address:
                    return
            if state > 2:
                break
            time.sleep(.2)
        raise NetError("The Wi-Fi adapter couldn't make a network." if channel is None else "Not on 5 GHz.")

    def stop(self):
        if self.active:
            with contextlib.suppress(NetError):
                _call(NM_PATH, NM, "DeactivateConnection", GLib.Variant("(o)", (self.active,)))
            self.active = self.address = None

    def alive(self):
        with contextlib.suppress(NetError):
            return bool(self.active) and _get(self.active, ACTIVE, "State") == 2
        return False

    def guests(self):
        """How many devices have joined it."""
        try:
            with open("/proc/net/arp", encoding="ascii") as f:
                return sum(line.split()[5] == self.iface and line.split()[2] != "0x0" for line in f.readlines()[1:])
        except (OSError, IndexError):
            return 0

    def ticket(self):
        """What a phone's camera reads to join it."""
        def safe(words):
            return re.sub(r'([\\;,:"])', r"\\\1", words)
        return f"WIFI:T:WPA;S:{safe(self.ssid)};P:{safe(self.password)};;"


def _known_ssids(bus):
    known = {}
    for path in _call(SETTINGS_PATH, NM + ".Settings", "ListConnections", reply="(ao)", bus=bus)[0]:
        try:
            settings = _call(path, CONN, "GetSettings", reply="(a{sa{sv}})", bus=bus)[0]
        except NetError:
            continue
        wifi = settings.get("802-11-wireless")
        if wifi and wifi.get("ssid"):
            known.setdefault(_ssid(wifi["ssid"]), []).append(path)
    return known


def networks(bus=None):
    """Wi-Fi networks in range, strongest first; one entry per name."""
    bus = bus or _bus()
    known = _known_ssids(bus)
    best = {}
    for dev in _wifi_devices(bus):
        for ap in _call(dev["path"], WIFI, "GetAllAccessPoints", reply="(ao)", bus=bus)[0]:
            try:
                props = _all(ap, AP, bus)
            except NetError:
                continue
            ssid = _ssid(props.get("Ssid"))
            if not ssid:
                continue  # hidden network: needs its name typed in
            key, text = _security(props)
            entry = {"ssid": ssid, "strength": int(props.get("Strength", 0)), "security": key,
                     "security_text": text, "secure": key not in ("open", "owe"),
                     "active": dev["ssid"] == ssid and dev["connected"], "known": ssid in known,
                     "device": dev["path"], "iface": dev["iface"], "ap": ap,
                     "band": "5 GHz" if props.get("Frequency", 0) > 4000 else "2.4 GHz"}
            old = best.get(ssid)
            if old is None or entry["active"] or (not old["active"] and entry["strength"] > old["strength"]):
                best[ssid] = entry
    return sorted(best.values(), key=lambda e: (not e["active"], -e["strength"], e["ssid"].lower()))


def scan(bus=None, wait=0.0):
    """Ask every Wi-Fi adapter for a fresh scan (NetworkManager may refuse if one just ran). It takes some seconds, and until then networks() says what the
    last one has found, maybe long ago. The windows hear of the new ones by themselves; whoever can't, waits: up to `wait` seconds, for a scan that ends
    after this question. (One that ended two seconds before it knows nothing of what came into range since.)"""
    bus = bus or _bus()
    paths = [d["path"] for d in _wifi_devices(bus)]

    def last(path):
        with contextlib.suppress(NetError):
            return _get(path, WIFI, "LastScan", bus)                                  # when it ended, in ms since the PC started; -1: never
        return None                                                                   # unplugged
    before, until, asked = {path: last(path) for path in paths} if wait else {}, time.monotonic() + wait, set()

    def ask(path):
        with contextlib.suppress(NetError):          # "scanning not allowed immediately following previous scan" is fine
            _call(path, WIFI, "RequestScan", GLib.Variant("(a{sv})", ({},)), bus=bus)
            asked.add(path)

    def done(path):
        now = last(path)
        return now is None or now != before[path]
    for path in paths:
        ask(path)
    while time.monotonic() < until and not all(map(done, paths)):
        time.sleep(.25)
        for path in set(paths) - asked:              # just switched on, or in the middle of a scan
            ask(path)
    return len(asked)


def _set_radios(kind, enabled, patience=1.5):
    """NetworkManager says yes before the radio is on: the kernel has to tell it first. Whoever asks how things are right
    after this should hear the truth, so wait for it, but not for long (a switch on the laptop can hold it off)."""
    _call(NM_PATH, PROPS, "Set", GLib.Variant("(ssv)", (NM, kind, GLib.Variant("b", enabled))))
    until = time.monotonic() + patience
    while (now := _get(NM_PATH, NM, kind)) != enabled and time.monotonic() < until:
        time.sleep(.03)
    return now


def set_wifi(enabled):
    """Turn Wi-Fi radios on or off. NetworkManager only notes the wish when a switch on the PC holds them off: that isn't "on"."""
    now = _set_radios("WirelessEnabled", enabled)
    if enabled and not _get(NM_PATH, NM, "WirelessHardwareEnabled"):
        raise NetError("Wi-Fi is switched off by a hardware switch or key.")
    return now


def set_wwan(enabled):
    """Turn mobile-broadband radios (modems) on or off; part of airplane mode."""
    return _set_radios("WwanEnabled", enabled)


def valid_password(security, password):
    """None if fine, else what is wrong (said for people)."""
    if security in ("open", "owe"):
        return None
    if not password:
        return "This network needs a password."
    if security in ("psk", "sae"):
        if len(password) == 64 and all(c in "0123456789abcdefABCDEF" for c in password):
            return None
        if not 8 <= len(password.encode("utf-8")) <= 63:
            return "Wi-Fi passwords are 8 to 63 characters long."
    return None


def _wifi_settings(ssid, security, password):
    settings = {
        "connection": {"id": GLib.Variant("s", ssid), "type": GLib.Variant("s", "802-11-wireless")},
        "802-11-wireless": {"ssid": GLib.Variant("ay", ssid.encode("utf-8")),
                            "mode": GLib.Variant("s", "infrastructure")},
    }
    if security in ("psk", "sae"):
        settings["802-11-wireless-security"] = {"key-mgmt": GLib.Variant("s", "sae" if security == "sae" else "wpa-psk"),
                                                "psk": GLib.Variant("s", password)}
    elif security == "owe":
        settings["802-11-wireless-security"] = {"key-mgmt": GLib.Variant("s", "owe")}
    return settings


def connect(ssid, password=None):
    """Join a Wi-Fi network by name. Returns the active-connection path.

    A network joined before reconnects with its saved settings; a new one is
    saved by NetworkManager (system-wide, password stored root-only).
    """
    return _connect(ssid, password)[0]


def _connect(ssid, password):
    """The path of the attempt, the path of what NetworkManager saved for it just now (or None), and the network."""
    bus = _bus()
    found = [n for n in networks(bus) if n["ssid"] == ssid]
    if not found:
        raise NetError(f"No Wi-Fi network called '{ssid}' is in range.")
    net = found[0]
    known = _known_ssids(bus).get(ssid)
    if known and not password:
        return _call(NM_PATH, NM, "ActivateConnection",
                     GLib.Variant("(ooo)", (known[0], net["device"], "/")), "(o)", bus=bus)[0], None, net
    if net["security"] == "enterprise":
        raise NetError("This network signs in with a user name (WPA Enterprise); that comes with Mochi Settings.")
    if net["security"] == "wep":
        raise NetError("This network uses WEP, which is broken and not supported. Ask for WPA2 or WPA3.")
    problem = valid_password(net["security"], password)
    if problem:
        raise NetError(problem)
    if known:  # a new password for a saved network: replace the old entry
        for path in known:
            try:
                _call(path, CONN, "Delete", bus=bus)
            except NetError:
                pass
    saved, attempt = _call(NM_PATH, NM, "AddAndActivateConnection",
                           GLib.Variant("(a{sa{sv}}oo)", (_wifi_settings(ssid, net["security"], password),
                                                          net["device"], net["ap"])), "(oo)", bus=bus)
    return attempt, saved, net


def join(ssid, password=None, timeout=75.0, poll=0.3):
    """Join a Wi-Fi network and wait for how that ends: its adapter, or a NetError that says why not.

    The adapter says "failed" only for a blink. But NetworkManager gives every attempt an object of its own, and
    throws it away when it gives up. A new network that refused isn't kept: saved with a wrong password it would be
    tried again and again, and nobody would be asked for another one.
    """
    (attempt, saved, net), deadline, dev = _connect(ssid, password), time.monotonic() + timeout, None
    while time.monotonic() < deadline:
        try:
            state = _get(attempt, ACTIVE, "State")
        except NetError:
            if not available():
                raise
            state = 4
        if state > 2:                        # on its way out, or gone
            if dev and dev["state"] >= 70:
                raise NetError("The network let this PC in, but gave it no address. Try again, or restart the router.")
            if saved:
                with contextlib.suppress(NetError):
                    _call(saved, CONN, "Delete")
            raise NetError("Could not connect: wrong password, or the network refused." if net["secure"]
                           else "Could not connect: the network refused, or it is too far away.")
        dev = next((d for d in devices() if d["active"] == attempt), dev)
        if dev and dev["active"] == attempt and dev["connected"]:
            return dev
        time.sleep(poll)
    raise NetError("Still not connected after %d seconds%s." % (timeout, f" (state: {dev['state_text']})" if dev else ""))


def disconnect(iface):
    """Disconnect one adapter (it stays off until you connect again)."""
    for dev in devices():
        if dev["iface"] == iface:
            active = _get(dev["path"], DEV, "ActiveConnection")
            if not active or active == "/":
                raise NetError(f"{iface} is not connected.")
            _call(NM_PATH, NM, "DeactivateConnection", GLib.Variant("(o)", (active,)))
            return True
    raise NetError(f"No network adapter called {iface}.")


def forget(ssid):
    """Delete saved settings (and password) for a Wi-Fi network."""
    bus = _bus()
    paths = _known_ssids(bus).get(ssid, [])
    if not paths:
        raise NetError(f"'{ssid}' is not a saved network.")
    for path in paths:
        _call(path, CONN, "Delete", bus=bus)
    return len(paths)


def hint(st):
    """One plain sentence about what is going on, for status lines."""
    if not st["available"]:
        return "NetworkManager is not running, so networks can't be shown."
    wifi = [d for d in st["devices"] if d["kind"] == "wifi"]
    d = in_use(st)
    if d:
        name = d["ssid"] or d["connection"] or d["label"]
        return f"{name} wants you to sign in first." if st["connectivity"] == "portal" else f"Connected: {name} ({d['label']})."
    d = joining(st)
    if d:
        return f"Connecting to {d['connection'] or d['ssid'] or d['label']}…"
    if not wifi and not st["devices"]:
        return "No network adapters found."
    if not wifi:
        return "No Wi-Fi adapter found. Plug in a cable, a phone or a USB Wi-Fi adapter."
    if not st["wifi_hardware"]:
        return "Wi-Fi is switched off by a hardware switch or key (airplane mode)."
    if not st["wifi_enabled"]:
        return "Wi-Fi is off."
    if all(d["state_text"] == "unavailable" for d in wifi):
        return ("The Wi-Fi adapter isn't ready: it may be switched off, or its driver or "
                f"firmware is missing (driver: {wifi[0]['driver'] or 'none'}).")
    return "Not connected. Pick a Wi-Fi network."

