"""Tests for mochi_bt / mochi-bt against a fake BlueZ (python-dbusmock).

The fake runs on a private system bus; no real Bluetooth is touched.
"""

import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import dbus
import dbusmock
from gi.repository import Gio, GLib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYDIR = os.path.join(ROOT, "rootfs/usr/share/mochi/python")
CLI = os.path.join(ROOT, "rootfs/usr/bin/mochi-bt")
sys.path.insert(0, PYDIR)

HEADPHONES = "AA:BB:CC:DD:EE:01"
KEYBOARD = "AA:BB:CC:DD:EE:02"


class BtTests(dbusmock.DBusTestCase):
    @classmethod
    def setUpClass(cls):
        cls.start_system_bus()
        cls.dbus_con = cls.get_dbus(system_bus=True)
        import mochi_bt
        cls.bt = mochi_bt

    def setUp(self):
        self.p_mock, self.obj = self.spawn_server_template("bluez5", {}, stdout=subprocess.DEVNULL)
        self.mock = dbus.Interface(self.obj, "org.bluez.Mock")

    def tearDown(self):
        self.p_mock.terminate()
        self.p_mock.wait()

    def two_devices(self):
        self.mock.AddAdapter("hci0", "mochi-pc")
        self.mock.AddDevice("hci0", HEADPHONES, "Studio Headphones")
        self.mock.AddDevice("hci0", KEYBOARD, "Keys")
        self.mock.PairDevice("hci0", KEYBOARD)

    def test_state(self):
        self.two_devices()
        st = self.bt.state()
        self.assertTrue(st["available"])
        self.assertEqual(st["adapters"][0]["name"], "mochi-pc")
        self.assertTrue(st["adapters"][0]["powered"])
        names = [d["name"] for d in st["devices"]]
        self.assertEqual(names, ["Keys", "Studio Headphones"], "paired devices first")
        self.assertTrue(st["devices"][0]["paired"])
        self.assertEqual(self.bt.hint(st), "Bluetooth is on. No device connected.")

    def test_power_and_discovery(self):
        self.two_devices()
        self.bt.start_discovery()
        self.assertTrue(self.bt.state()["adapters"][0]["discovering"])
        self.bt.stop_discovery()
        self.assertFalse(self.bt.state()["adapters"][0]["discovering"])
        self.bt.set_powered(False)
        st = self.bt.state()
        self.assertFalse(st["adapters"][0]["powered"])
        self.assertEqual(self.bt.hint(st), "Bluetooth is off.")
        with self.assertRaisesRegex(self.bt.BtError, "off"):
            self.bt.start_discovery()

    def test_pair_trusts_the_device(self):
        self.two_devices()
        asked = []
        name = self.bt.pair(HEADPHONES, lambda *a: asked.append(a))
        self.assertEqual(name, "Studio Headphones")
        dev = self.bt._device(HEADPHONES)
        self.assertTrue(dev["paired"])
        self.assertTrue(dev["trusted"], "paired devices reconnect on their own")
        with self.assertRaisesRegex(self.bt.BtError, "Already paired"):
            self.bt.pair(HEADPHONES, lambda *a: None)

    def test_connect_disconnect_remove(self):
        self.two_devices()
        with self.assertRaisesRegex(self.bt.BtError, "Pair with Studio Headphones first"):
            self.bt.connect(HEADPHONES)
        self.assertEqual(self.bt.connect("Keys"), "Keys")
        with self.assertRaisesRegex(self.bt.BtError, "Already connected"):
            self.bt.connect(KEYBOARD)
        self.assertEqual(self.bt.join(KEYBOARD), "Keys", "it is connected, however that came about")
        self.bt.disconnect(KEYBOARD)
        self.assertEqual(self.bt.join(KEYBOARD), "Keys")
        self.bt.disconnect(KEYBOARD)
        with self.assertRaisesRegex(self.bt.BtError, "Not connected"):
            self.bt.disconnect(KEYBOARD)
        self.assertEqual(self.bt.remove(KEYBOARD), "Keys")
        self.assertNotIn(KEYBOARD, [d["address"] for d in self.bt.state()["devices"]])
        with self.assertRaisesRegex(self.bt.BtError, "No Bluetooth device"):
            self.bt.remove("00:00:00:00:00:00")

    def lock(self, soft="0", hard="0", kind="bluetooth"):
        """What the kernel says about a radio that is blocked."""
        sysfs = tempfile.mkdtemp()
        folder = os.path.join(sysfs, "class/rfkill/rfkill0")
        os.makedirs(folder)
        for name, text in (("type", kind), ("soft", soft), ("hard", hard)):
            with open(os.path.join(folder, name), "w") as fh:
                fh.write(text + "\n")
        order = os.path.join(sysfs, "rfkill")
        open(order, "w").close()
        return mock.patch.dict(os.environ, MOCHI_SYSFS=sysfs, MOCHI_RFKILL=order), order

    def test_words_for_people(self):
        """Every reason in BlueZ's src/error.h why a device can't be connected."""
        for reason in ("already-connected", "page-timeout", "profile-unavailable", "sdp-search", "create-socket", "invalid-argument", "adapter-not-powered",
                       "not-supported", "bad-socket", "memory-allocation", "busy", "concurrent-connection-limit", "timeout", "refused", "aborted-by-remote",
                       "aborted-by-local", "lmp-protocol-error", "canceled", "key-missing", "unknown", "gatt-browsing"):
            for kind in ("br", "le"):
                said = self.bt._friendly(GLib.Error(f"GDBus.Error:org.bluez.Error.Failed: {kind}-connection-{reason}"))
                self.assertRegex(said, r"^[A-Z][^_]*\.$|^[A-Z].*\?$", reason)
                self.assertNotIn("connection-", said)
        self.assertIn("Is it on", self.bt._friendly(GLib.Error("GDBus.Error:org.bluez.Error.Failed: br-connection-page-timeout")))
        self.assertIn("in use with a phone", self.bt._friendly(GLib.Error("GDBus.Error:org.bluez.Error.Failed: le-connection-refused")))
        self.assertEqual(self.bt._friendly(GLib.Error("GDBus.Error:org.bluez.Error.Failed: br-connection-canceled")), "Stopped.")

    def test_two_adapters(self):
        # One is built in, one is a stick. "Off", and airplane mode with it, means both; what is on is the one that counts.
        self.two_devices()
        self.mock.AddAdapter("hci1", "stick")
        self.bt.set_powered(False)
        self.assertEqual([a["powered"] for a in self.bt.state()["adapters"]], [False, False])
        self.bt.set_powered(True)
        first, second = self.bt.state()["adapters"]
        self.assertEqual((first["powered"], second["powered"], first["path"][-4:]), (True, False, "hci0"))
        self.bt._set("/org/bluez/hci0", self.bt.ADAPTER, "Powered", self.bt.GLib.Variant("b", False))
        self.bt._set("/org/bluez/hci1", self.bt.ADAPTER, "Powered", self.bt.GLib.Variant("b", True))
        self.assertEqual((self.bt.state()["adapters"][0]["path"][-4:], self.bt.hint(self.bt.state())), ("hci1", "Bluetooth is on. No device connected."))

    def test_off_stays_off_after_a_restart(self):
        """BlueZ switches every adapter on when the PC starts. systemd remembers what the kernel holds off."""
        self.two_devices()
        name = self.bt.state()["adapters"][0]["path"].rsplit("/", 1)[-1]
        env, order = self.lock()
        folder = os.path.dirname(order) + "/class/rfkill"
        for n, (who, index) in enumerate((("thinkpad_bluetooth_sw", 3), (name, 7), ("phy0", 1)), 1):
            os.makedirs(f"{folder}/rfkill{n}")
            for what, text in (("name", who), ("index", index)):
                with open(f"{folder}/rfkill{n}/{what}", "w") as fh:
                    fh.write(f"{text}\n")
        with env:
            self.bt.set_powered(False)
            with open(order, "rb") as fh:
                # struct rfkill_event: this one, kind Bluetooth, "change it", soft, not hard. Not the switch that takes the adapter away altogether.
                self.assertEqual(fh.read(), (7).to_bytes(4, sys.byteorder) + bytes((2, 2, 1, 0)))
            self.assertFalse(self.bt.state()["adapters"][0]["powered"])
        with env, mock.patch.dict(os.environ, MOCHI_RFKILL=order + "/none"):
            self.bt.set_powered(True)
            self.assertFalse(self.bt.set_powered(False), "whoever may not write there can switch it off all the same")

    def test_locked_by_the_kernel(self):
        """After an airplane key, or a session that left it so, BlueZ alone can't switch Bluetooth on."""
        self.two_devices()
        self.bt.set_powered(False)
        env, order = self.lock(soft="1")
        with env:
            self.assertEqual(self.bt.locks(), {"soft": True, "hard": False})
            self.assertTrue(self.bt.set_powered(True))
            self.assertTrue(self.bt.state()["adapters"][0]["powered"])
            with open(order, "rb") as fh:
                # struct rfkill_event: no single radio, kind Bluetooth, "all of them", not soft, not hard
                self.assertEqual(fh.read(), b"\0\0\0\0" + bytes((2, 3, 0, 0)))
            self.bt.set_powered(False)                       # switching off needs no key
            with open(order, "rb") as fh:
                self.assertEqual(len(fh.read()), 8)
        env, order = self.lock(hard="1")
        with env, self.assertRaisesRegex(self.bt.BtError, "hardware switch"):
            self.bt.set_powered(True)
        env, order = self.lock(soft="1", kind="wlan")
        with env:
            self.assertEqual(self.bt.locks(), {"soft": False, "hard": False}, "somebody else's lock")
        env, order = self.lock(soft="1")
        os.unlink(order)
        with env, mock.patch.dict(os.environ, MOCHI_RFKILL=order + "/none"), self.assertRaisesRegex(self.bt.BtError, "blocked"):
            self.bt.set_powered(True)

    def test_bluez_needs_a_moment(self):
        """Right after the lock is gone BlueZ may still say no: it is asked again, but not for ever."""
        self.two_devices()
        self.bt.set_powered(False)
        env, _order = self.lock(soft="1")
        real, tries = self.bt._set, []

        def slow(*args, **kw):
            tries.append(1)
            if len(tries) < 4:
                raise self.bt.BtError("Bluetooth is blocked (airplane mode or a hardware switch).")
            return real(*args, **kw)
        with env, mock.patch.object(self.bt, "_set", slow):
            self.assertTrue(self.bt.set_powered(True))
        self.assertEqual(len(tries), 4)
        with env, mock.patch.object(self.bt, "_set", side_effect=self.bt.BtError("no")) as never, self.assertRaises(self.bt.BtError):
            self.bt.set_powered(True, patience=.4)
        self.assertGreater(never.call_count, 1)

    def test_no_adapter(self):
        with self.assertRaisesRegex(self.bt.BtError, "No Bluetooth adapter"):
            self.bt.set_powered(True)
        self.assertEqual(self.bt.hint(self.bt.state()), "No Bluetooth adapter found.")

    def ask_agent(self, method, args, reply_type):
        """Call our agent the way BlueZ would, from a second connection."""
        caller = Gio.DBusConnection.new_for_address_sync(
            os.environ["DBUS_SYSTEM_BUS_ADDRESS"],
            Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None)
        loop = GLib.MainLoop()
        out = {}

        def finished(source, result):
            try:
                out["value"] = source.call_finish(result).unpack()
            except GLib.Error as err:
                out["error"] = err.message
            loop.quit()
        caller.call(self.bt._bus().get_unique_name(), self.bt.AGENT_PATH, "org.bluez.Agent1", method, args,
                    GLib.VariantType(reply_type) if reply_type else None, Gio.DBusCallFlags.NONE, 5000, None, finished)
        GLib.timeout_add(5000, loop.quit)
        loop.run()
        return out

    def test_agent_answers_pairing_questions(self):
        self.two_devices()
        dev = self.bt._device(HEADPHONES)["path"]
        answers = {"confirm": True, "pin": "0000", "passkey": 123456, "authorize": False}
        asked = []

        def ask(kind, name, value, done):
            asked.append((kind, name, value))
            done(answers.get(kind))
        agent = self.bt.Agent(ask).register()
        try:
            self.assertEqual(self.ask_agent("RequestConfirmation", GLib.Variant("(ou)", (dev, 42)), None), {"value": ()})
            self.assertEqual(self.ask_agent("RequestPinCode", GLib.Variant("(o)", (dev,)), "(s)"), {"value": ("0000",)})
            self.assertEqual(self.ask_agent("RequestPasskey", GLib.Variant("(o)", (dev,)), "(u)"), {"value": (123456,)})
            refused = self.ask_agent("RequestAuthorization", GLib.Variant("(o)", (dev,)), None)
            self.assertIn("Rejected", refused["error"])
            self.ask_agent("DisplayPasskey", GLib.Variant("(ouq)", (dev, 7, 0)), None)
        finally:
            agent.unregister()
        self.assertEqual(asked[0], ("confirm", "Studio Headphones", "000042"))
        self.assertIn(("show", "Studio Headphones", "000007"), asked)

    def test_a_question_that_is_over(self):
        """The phone waited too long, or said no: BlueZ takes its question back, and whoever shows it hears of that."""
        self.two_devices()
        gone = []
        agent = self.bt.Agent(lambda *_: None, gone=lambda: gone.append(1)).register()
        try:
            self.ask_agent("Cancel", None, None)
            self.ask_agent("Release", None, None)
        finally:
            agent.unregister()
        self.assertEqual(gone, [1])

    def test_a_search_for_those_that_take_files(self):
        """Only the older kind of Bluetooth sends files: the whole search is for it, also when another program searches already."""
        self.two_devices()
        calls = []
        real = self.bt._call
        self.bt._call = lambda path, iface, method, *more, **named: (calls.append(method), None if method in ("SetDiscoveryFilter", "StartDiscovery") else real(path, iface, method, *more, **named))[1]
        self.addCleanup(setattr, self.bt, "_call", real)
        self.bt.start_discovery(classic=True)
        self.assertEqual([c for c in calls if "Discovery" in c], ["SetDiscoveryFilter", "StartDiscovery"])

    def test_agent_rejects_when_person_says_no(self):
        self.two_devices()
        dev = self.bt._device(HEADPHONES)["path"]
        agent = self.bt.Agent(lambda kind, name, value, done: done(False if kind == "confirm" else None)).register()
        try:
            out = self.ask_agent("RequestConfirmation", GLib.Variant("(ou)", (dev, 1)), None)
            self.assertIn("Rejected", out["error"])
            out = self.ask_agent("RequestPinCode", GLib.Variant("(o)", (dev,)), "(s)")
            self.assertIn("Rejected", out["error"])
        finally:
            agent.unregister()

    def test_cli(self):
        self.two_devices()
        env = dict(os.environ, MOCHI_PYDIR=PYDIR)
        out = subprocess.run([sys.executable, CLI, "status"], env=env, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("Studio Headphones", out.stdout)
        self.assertIn("paired", out.stdout)
        out = subprocess.run([sys.executable, CLI, "connect", HEADPHONES], env=env, capture_output=True, text=True)
        self.assertEqual(out.returncode, 1)
        self.assertIn("Pair with", out.stderr)
        self.assertEqual(subprocess.run([sys.executable, CLI, "scan", "soon"], env=env,
                                        capture_output=True).returncode, 2)


class NoBlueZTests(dbusmock.DBusTestCase):
    @classmethod
    def setUpClass(cls):
        cls.start_system_bus()

    def test_not_running(self):
        import mochi_bt
        sysdir = tempfile.mkdtemp()
        os.mkdir(os.path.join(sysdir, "hci0"))
        os.environ["MOCHI_SYS_BLUETOOTH"] = sysdir
        try:
            st = mochi_bt.state()
            self.assertFalse(st["available"])
            self.assertEqual(mochi_bt.hint(st), "The Bluetooth service is not running.")
            with self.assertRaisesRegex(mochi_bt.BtError, "not running"):
                mochi_bt.set_powered(True)
        finally:
            del os.environ["MOCHI_SYS_BLUETOOTH"]

    def test_no_adapter_and_no_service(self):
        # A PC without Bluetooth: bluetoothd doesn't start at all. Say "no adapter".
        import mochi_bt
        os.environ["MOCHI_SYS_BLUETOOTH"] = tempfile.mkdtemp()
        try:
            self.assertEqual(mochi_bt.hint(mochi_bt.state()), "No Bluetooth adapter found.")
        finally:
            del os.environ["MOCHI_SYS_BLUETOOTH"]


if __name__ == "__main__":
    unittest.main()
