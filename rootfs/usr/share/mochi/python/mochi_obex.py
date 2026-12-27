"""Files over Bluetooth, the way phones have sent them for twenty years. BlueZ's obexd does the work, this module asks it.

Android phones, Windows and other Linux PCs take and send files like this. iPhones and iPads don't: Apple keeps it to its own devices.
It is slow, one or two megabytes in ten seconds, but it needs no network at all."""

import contextlib
import os
import tempfile
import time

from gi.repository import Gio, GLib

OBEX, ROOT = "org.bluez.obex", "/org/bluez/obex"
CLIENT, PUSH, TRANSFER, SESSION, MANAGER = (f"org.bluez.obex.{n}1" for n in ("Client", "ObjectPush", "Transfer", "Session", "AgentManager"))
PROPS = "org.freedesktop.DBus.Properties"
AGENT_PATH = "/org/mochi/share/bluetooth"
AGENT_XML = """<node><interface name="org.bluez.obex.Agent1"><method name="Release"/><method name="Cancel"/>
<method name="AuthorizePush"><arg type="o" direction="in"/><arg type="s" direction="out"/></method></interface></node>"""


class ObexError(Exception):
    """It didn't work; the message is meant for people."""


def _friendly(err):
    said = err.message if isinstance(err, GLib.Error) else str(err)
    for word, meant in (("Unable to find service record", "It doesn't take files over Bluetooth. (iPhones never do.)"), ("Forbidden", "The other side said no."),
                        ("Host is down", "It didn't answer. Is it close, and its Bluetooth on?"), ("Page Timeout", "It didn't answer. Is it close, and its Bluetooth on?"),
                        ("timed out", "It didn't answer in time. Is it close, and does it wait for a yes on its screen?"),
                        ("Connection refused", "It doesn't take files now. Look at its screen, or pair the two first."), ("ServiceUnknown", "The Bluetooth file service isn't there."),
                        ("Permission denied", "The two have to be paired first.")):
        if word.lower() in said.lower():
            return meant
    return "It didn't work: " + (said.rsplit(":", 1)[-1].strip() or "no reason given")


def _bus():
    return Gio.bus_get_sync(Gio.BusType.SESSION, None)


def _call(path, iface, method, args=None, reply=None, timeout=60000):
    try:
        res = _bus().call_sync(OBEX, path, iface, method, args, GLib.VariantType(reply) if reply else None, Gio.DBusCallFlags.NONE, timeout, None)
    except GLib.Error as err:
        raise ObexError(_friendly(err)) from err
    return res.unpack() if res is not None else None


def _all(path, iface):
    return _call(path, PROPS, "GetAll", GLib.Variant("(s)", (iface,)), "(a{sv})")[0]


def _follow(transfer, move, stopped=lambda: False):
    """Until it is through. move(bytes so far, size)."""
    while True:
        try:
            now = _all(transfer, TRANSFER)
        except ObexError:                                        # obexd forgets a transfer soon after its end
            return None
        move(now.get("Transferred", 0), now.get("Size", 0))
        if now["Status"] in ("complete", "error"):
            return now["Status"] == "complete"
        if stopped():
            with contextlib.suppress(ObexError):
                _call(transfer, TRANSFER, "Cancel")
            return False
        time.sleep(.2)


def send(address, path, move=lambda at, size: None, stopped=lambda: False):
    """Send one file and wait for how that ends. The other device asks its owner first, so this can take a while."""
    session, = _call(ROOT, CLIENT, "CreateSession", GLib.Variant("(sa{sv})", (address, {"Target": GLib.Variant("s", "opp")})), "(o)")
    try:
        transfer, first = _call(session, PUSH, "SendFile", GLib.Variant("(s)", (os.path.abspath(path),)), "(oa{sv})")
        last = [0, first.get("Size", 0)]

        def moved(at, size):
            last[:] = at, size
            move(at, size)
        good = _follow(transfer, moved, stopped)
        if stopped():
            raise ObexError("Stopped")
        if good is False or good is None and last[0] < last[1]:
            raise ObexError("The other side said no, or the connection broke.")
        move(last[1], last[1])
    finally:
        with contextlib.suppress(ObexError):
            _call(ROOT, CLIENT, "RemoveSession", GLib.Variant("(o)", (session,)))


def room(name):
    """Where a file can arrive: obexd writes nowhere but below its own folder, and says "not permitted" for the rest. Whoever takes it moves it away
    from here afterwards, and calls `clear`."""
    inbox = os.path.join(GLib.get_user_cache_dir(), "obexd")
    os.makedirs(inbox, exist_ok=True)
    return os.path.join(tempfile.mkdtemp(prefix="mochi-", dir=inbox), name.replace("/", "_").lstrip(".") or "File")


def clear(path):
    """What `room` made is not needed any more."""
    with contextlib.suppress(OSError):
        os.unlink(path)
    with contextlib.suppress(OSError):
        os.rmdir(os.path.dirname(path))


class Receiver:
    """Takes files that other devices send.

    ask(address, name, size, answer) is called on the main loop for each one; answer(path) takes it and puts it there (see `room`), answer(None) refuses.
    begun(path, transfer) follows it from a thread: see `follow`."""

    def __init__(self, ask, begun):
        self.ask, self.begun, self.bus, self.reg = ask, begun, None, None

    def _method(self, _conn, _sender, _path, _iface, method, params, invocation):
        if method != "AuthorizePush":
            return invocation.return_value(None)
        transfer = params.unpack()[0]

        def answer(path):
            if path:
                invocation.return_value(GLib.Variant("(s)", (path,)))
                self.begun(path, transfer)
            else:
                invocation.return_dbus_error("org.bluez.obex.Error.Rejected", "Rejected")
        try:
            about = _all(transfer, TRANSFER)
            other = _all(about["Session"], SESSION).get("Destination", "")
        except (ObexError, KeyError):
            return answer(None)
        return self.ask(other, about.get("Name") or "File", about.get("Size", 0), answer)

    def start(self):
        try:
            self.bus = _bus()
        except GLib.Error as err:
            raise ObexError("The message bus isn't there.") from err
        self.reg = self.bus.register_object(AGENT_PATH, Gio.DBusNodeInfo.new_for_xml(AGENT_XML).interfaces[0], self._method, None, None)
        try:
            _call(ROOT, MANAGER, "RegisterAgent", GLib.Variant("(o)", (AGENT_PATH,)))
        except ObexError:
            self.bus.unregister_object(self.reg)
            self.reg = None
            raise
        return self

    def stop(self):
        if self.reg:
            with contextlib.suppress(ObexError):
                _call(ROOT, MANAGER, "UnregisterAgent", GLib.Variant("(o)", (AGENT_PATH,)))
            self.bus.unregister_object(self.reg)
            self.reg = None


follow = _follow
