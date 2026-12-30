"""Mochi Share without a network: the network that this PC makes itself, files over Bluetooth, and the code for the camera.
NetworkManager and obexd are pretended (python-dbusmock); phase6_share.py uses the real ones.

  dbus-run-session -- python3 tests/test_share_radio.py"""
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

import dbus
import dbusmock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "../rootfs/usr/share/mochi/python"))
import mochi_net  # noqa: E402
import mochi_obex  # noqa: E402
import mochi_qr  # noqa: E402
from gi.repository import GLib  # noqa: E402

NM, NM_PATH = "org.freedesktop.NetworkManager", "/org/freedesktop/NetworkManager"
IW = """phy#0
	* 2412.0 MHz [1] (20.0 dBm)
	* 5180.0 MHz [36] ({36})
	* 5260.0 MHz [52] (20.0 dBm) (No IR, radar detection)
	* 5745.0 MHz [149] ({149})
"""


class OwnNetworkTests(dbusmock.DBusTestCase):
    @classmethod
    def setUpClass(cls):
        cls.start_system_bus()
        cls.bus = cls.get_dbus(system_bus=True)

    def setUp(self):
        self.log = tempfile.NamedTemporaryFile(mode="w+", prefix="mochi-own-", suffix=".log")
        self.nm, self.obj = self.spawn_server_template("networkmanager", {}, stdout=self.log)
        self.mock = dbus.Interface(self.obj, dbusmock.MOCK_IFACE)

    def tearDown(self):
        self.nm.terminate()
        self.nm.wait()
        self.log.close()

    def adapter(self, can, works=(1, 2)):
        """One that can do `can`. Networks on the bands in `works` come up (1: 2.4 GHz, 2: 5 GHz)."""
        dev = self.mock.AddWiFiDevice("wifi0", "wlan0", 30)
        self.bus.get_object(NM, dev).UpdateProperties(NM + ".Device.Wireless", {"WirelessCapabilities": dbus.UInt32(can)}, dbus_interface=dbusmock.MOCK_IFACE)
        top = dbus.Interface(self.bus.get_object(NM, NM_PATH), dbusmock.MOCK_IFACE)
        top.AddMethod(NM, "AddAndActivateConnection2", "a{sa{sv}}ooa{sv}", "ooa{sv}", f"""import dbusmock
path = "/org/freedesktop/NetworkManager/ActiveConnection/own"
band = 2 if args[0]["802-11-wireless"]["band"] == "a" else 1
if path not in dbusmock.get_objects():
    self.AddObject("/org/freedesktop/NetworkManager/IP4Config/own", "{NM}.IP4Config", {{"AddressData": dbus.Array([dbus.Dictionary({{"address": "10.42.0.1", "prefix": dbus.UInt32(24)}}, signature="sv")], signature="a{{sv}}"),
        "Gateway": "", "NameserverData": dbus.Array([], signature="a{{sv}}")}}, [])
    self.AddObject(path, "{NM}.Connection.Active", {{"State": dbus.UInt32(1), "Ip4Config": dbus.ObjectPath("/org/freedesktop/NetworkManager/IP4Config/own")}}, [])
dbusmock.get_object(path).UpdateProperties("{NM}.Connection.Active", {{"State": dbus.UInt32(2 if band in {tuple(works)!r} else 4)}})
ret = (dbus.ObjectPath("/org/freedesktop/NetworkManager/Settings/own"), dbus.ObjectPath(path), dbus.Dictionary({{}}, signature="sv"))""")
        top.AddMethod(NM, "DeactivateConnection", "o", "", f"""import dbusmock
dbusmock.get_object(args[0]).UpdateProperties("{NM}.Connection.Active", {{"State": dbus.UInt32(4)}})""")

    def asked(self, method):
        self.log.flush()
        with open(self.log.name, encoding="utf-8", errors="replace") as f:
            return [line for line in f if f" {method} " in line]

    def test_no_adapter_that_can(self):
        with self.assertRaisesRegex(mochi_net.NetError, "no Wi-Fi adapter that can make a network"):
            mochi_net.OwnNetwork("Mochi Share", "abcdefghij").start()
        self.adapter(0x400)
        self.assertIsNone(mochi_net.network_maker(), "this one can't be a router")

    def test_a_network_that_belongs_to_the_program(self):
        self.adapter(0x40)
        own = mochi_net.OwnNetwork("Mochi Share", "abcdefghij").start()
        self.assertEqual((own.address, own.iface, own.alive()), ("10.42.0.1", "wlan0", True))
        said, = self.asked("AddAndActivateConnection2")
        for word in ('"persist": "volatile"', '"bind-activation": "dbus-client"', '"mode": "ap"', '"band": "bg"', '"key-mgmt": "wpa-psk"', '"rsn"', '"ccmp"', '"method": "shared"', '"autoconnect": False'):
            self.assertIn(word.replace('"', ""), said.replace('"', "").replace("'", ""), "never saved, gone with the program, encrypted")
        own.stop()
        self.assertEqual((own.alive(), own.address, len(self.asked("DeactivateConnection"))), (False, None, 1))
        own.stop()
        self.assertEqual(len(self.asked("DeactivateConnection")), 1, "twice does no harm")

    def test_faster_where_it_is_allowed(self):
        self.adapter(0x440, works=(1,))
        with mock.patch.object(mochi_net, "_open_channel", return_value=36):
            own = mochi_net.OwnNetwork("Mochi Share", "abcdefghij").start()
        bands = ["band: a" in line.replace('"', "").replace("'", "") for line in self.asked("AddAndActivateConnection2")]
        self.assertEqual((bands, own.alive()), ([True, False], True), "5 GHz didn't work: 2.4 GHz")

    def test_which_channel(self):
        def iw(argv, **_more):
            return subprocess.CompletedProcess(argv, 0, "Interface wlan0\n\twiphy 0\n" if argv[1] == "dev" else IW.replace("{36}", first).replace("{149}", second))
        for first, second, best in (("20.0 dBm", "20.0 dBm", 36), ("disabled", "20.0 dBm", 149), ("20.0 dBm) (No IR", "disabled", None)):
            with mock.patch.object(mochi_net.subprocess, "run", iw):
                self.assertEqual(mochi_net._open_channel("wlan0"), best, (first, second))
        with mock.patch.object(mochi_net.subprocess, "run", side_effect=OSError):
            self.assertIsNone(mochi_net._open_channel("wlan0"))

    def test_nothing_works(self):
        self.adapter(0x40, works=())
        with self.assertRaisesRegex(mochi_net.NetError, "couldn't make a network"):
            mochi_net.OwnNetwork("Mochi Share", "abcdefghij").start()

    def test_what_the_camera_reads(self):
        self.assertEqual(mochi_net.OwnNetwork('My; "PC"', "a:b,c\\d").ticket(), 'WIFI:T:WPA;S:My\\; \\"PC\\";P:a\\:b\\,c\\\\d;;')


class BluetoothTests(dbusmock.DBusTestCase):
    """obexd's part, played by dbusmock."""

    @classmethod
    def setUpClass(cls):
        cls.bus = dbus.SessionBus()

    def setUp(self):
        self.log = tempfile.NamedTemporaryFile(mode="w+", prefix="mochi-obex-", suffix=".log")
        self.obexd = self.spawn_server("org.bluez.obex", "/org/bluez/obex", "org.bluez.obex.Client1", system_bus=False, stdout=self.log)
        self.top = dbus.Interface(self.bus.get_object("org.bluez.obex", "/org/bluez/obex"), dbusmock.MOCK_IFACE)
        self.top.AddMethod("org.bluez.obex.Client1", "CreateSession", "sa{sv}", "o", """if args[0].startswith("00"):
    raise dbus.exceptions.DBusException({"00:1": "Unable to find service record", "00:2": "Host is down (112)"}.get(args[0], "Something: odd"), name="org.bluez.obex.Error.Failed")
ret = dbus.ObjectPath("/org/bluez/obex/client/session0")""")
        self.top.AddMethod("org.bluez.obex.Client1", "RemoveSession", "o", "", "")
        self.top.AddMethod("org.bluez.obex.AgentManager1", "RegisterAgent", "o", "", "")
        self.top.AddMethod("org.bluez.obex.AgentManager1", "UnregisterAgent", "o", "", "")
        self.top.AddObject("/org/bluez/obex/client/session0", "org.bluez.obex.Session1", {"Destination": "AA:BB:CC:DD:EE:FF"}, [])
        self.session = dbus.Interface(self.bus.get_object("org.bluez.obex", "/org/bluez/obex/client/session0"), dbusmock.MOCK_IFACE)
        self.session.AddMethod("org.bluez.obex.ObjectPush1", "SendFile", "s", "oa{sv}", 'ret = (dbus.ObjectPath("/org/bluez/obex/client/session0/transfer0"), dbus.Dictionary({"Size": dbus.UInt64(1000)}, signature="sv"))')
        self.top.AddObject("/org/bluez/obex/client/session0/transfer0", "org.bluez.obex.Transfer1",
                           {"Status": "queued", "Transferred": dbus.UInt64(0), "Size": dbus.UInt64(1000), "Name": "photo.jpg", "Session": dbus.ObjectPath("/org/bluez/obex/client/session0")}, [("Cancel", "", "", "")])
        self.transfer = dbus.Interface(self.bus.get_object("org.bluez.obex", "/org/bluez/obex/client/session0/transfer0"), dbusmock.MOCK_IFACE)

    def tearDown(self):
        self.obexd.terminate()
        self.obexd.wait()
        self.log.close()

    def now(self, status, at):
        self.transfer.UpdateProperties("org.bluez.obex.Transfer1", {"Status": status, "Transferred": dbus.UInt64(at)})

    def asked(self, method):
        self.log.flush()
        with open(self.log.name, encoding="utf-8", errors="replace") as f:
            return sum(f" {method}" in line for line in f)

    def send(self, *steps, stopped=lambda: False, address="AA:BB:CC:DD:EE:FF"):
        moves, ended = [], []

        def work():
            try:
                mochi_obex.send(address, "/tmp/photo.jpg", lambda at, size: moves.append((at, size)), stopped)
                ended.append("sent")
            except mochi_obex.ObexError as err:
                ended.append(str(err))
        w = threading.Thread(target=work)
        w.start()
        for step in steps:
            time.sleep(.5)
            self.now(*step)
        w.join(10)
        return ended, moves

    def test_sending(self):
        ended, moves = self.send(("active", 400), ("complete", 1000))
        self.assertEqual((ended, moves[0], moves[-1]), (["sent"], (0, 1000), (1000, 1000)))
        self.assertIn((400, 1000), moves, "the bar moves on the way")
        self.assertEqual(self.asked("RemoveSession"), 1, "and hangs up")

    def test_the_other_side_says_no(self):
        self.assertEqual(self.send(("error", 0))[0], ["The other side said no, or the connection broke."])
        for address, words in (("00:1", "It doesn't take files over Bluetooth. (iPhones never do.)"), ("00:2", "It didn't answer. Is it close, and its Bluetooth on?"), ("00:3", "It didn't work: odd")):
            self.assertEqual(self.send(address=address)[0], [words])

    def test_never_mind(self):
        stop = threading.Event()
        threading.Timer(.6, stop.set).start()
        self.assertEqual(self.send(("active", 10), stopped=stop.is_set)[0], ["Stopped"])
        self.assertEqual(self.asked("Cancel"), 1)

    def offer(self, answers):
        """A phone offers a file: what obexd hears from Mochi Share."""
        said, begun = [], []
        r = mochi_obex.Receiver(lambda *who: (said.append(who[:3]), who[3](answers))[0], lambda *what: begun.append(what)).start()
        loop, out = GLib.MainLoop(), []

        def call():
            out.append(subprocess.run(["gdbus", "call", "--session", "--dest", r.bus.get_unique_name(), "--object-path", mochi_obex.AGENT_PATH, "--method", "org.bluez.obex.Agent1.AuthorizePush",
                                       "/org/bluez/obex/client/session0/transfer0"], capture_output=True, text=True, timeout=20))
            GLib.idle_add(loop.quit)
        threading.Thread(target=call).start()
        GLib.timeout_add_seconds(20, loop.quit)
        loop.run()
        r.stop()
        self.assertEqual((self.asked("RegisterAgent"), self.asked("UnregisterAgent")), (1, 1))
        return said, begun, out[0]

    def test_taking(self):
        said, begun, out = self.offer("/tmp/in/photo.jpg")
        self.assertEqual((said, begun), ([("AA:BB:CC:DD:EE:FF", "photo.jpg", 1000)], [("/tmp/in/photo.jpg", "/org/bluez/obex/client/session0/transfer0")]))
        self.assertEqual(out.stdout.strip(), "('/tmp/in/photo.jpg',)")

    def test_refusing(self):
        _said, begun, out = self.offer(None)
        self.assertEqual(begun, [])
        self.assertIn("org.bluez.obex.Error.Rejected", out.stderr)

    def test_no_service(self):
        with mock.patch.object(mochi_obex, "OBEX", "org.mochi.Nobody"), self.assertRaisesRegex(mochi_obex.ObexError, "The Bluetooth file service isn't there"):
            mochi_obex.Receiver(None, None).start()


class WindowTests(unittest.TestCase):
    """What the window makes of it: who is around, and who answers when Bluetooth asks. (No window is opened.)"""

    def setUp(self):
        import mochi_share_window as w
        self.w, self.app = w, w.MochiShare()
        self.app.win, self.app.way, self.app.shown = mock.Mock(), "bluetooth", None
        self.app.devices, self.app.bt_words, self.app.take = mock.Mock(), mock.Mock(), mock.Mock()
        self.rows = []
        ui = mock.patch.multiple(w.ui, clear=lambda _b: self.rows.clear(), chip=mock.Mock(), name_it=mock.Mock(), row=lambda name, *_c, sub="": self.rows.append((name, sub)))
        ui.start()
        self.addCleanup(ui.stop)

    def told(self, *devices, **more):
        self.app.show_near({"adapters": [{"powered": more.get("on", True)}], "devices": [dict({"address": "AA:00:00:00:00:0" + str(n), "paired": False, "rssi": None, "icon": "phone"}, **d) for n, d in enumerate(devices)]})
        return list(self.rows), self.app.bt_words.set_label.call_args[0][0]

    def test_who_is_around(self):
        self.app.looking = True
        self.assertEqual(self.told({"name": "Tablet", "paired": True}), ([("Tablet", "Paired")], "Looking around…"))
        others = [{"name": "Tablet", "paired": True}, {"name": "Galaxy", "rssi": -50}, {"name": "Buds", "rssi": -40, "icon": "audio-headset"}, {"name": "AA-00-00-00-00-03", "rssi": -90}, {"name": "Gone long ago"}]
        self.assertEqual(self.told(*others)[0], [("Tablet", "Paired"), ("Galaxy", "Nearby")], "no headphones, and nobody without a name")
        self.app.looking = False
        others[1] = {"name": "Galaxy"}                           # the search is over: BlueZ forgets at once how near it was
        self.app.devices.append.reset_mock()
        self.assertEqual(self.told(*others), ([("Tablet", "Paired"), ("Galaxy", "Nearby")], ""), "it stays on the list")
        self.app.devices.append.assert_not_called()

    def test_nobody(self):
        self.assertIn("Nobody yet", self.told()[1])
        self.assertIn("Bluetooth is off", self.told(on=False)[1])

    def test_a_file_arrives(self):
        """obexd writes only below ~/.cache/obexd (its source: filesystem.c, EPERM). From there it goes to Downloads, under a name that is free."""
        with tempfile.TemporaryDirectory() as d:
            inbox, downloads = os.path.join(d, "obexd"), os.path.join(d, "Mochi Share")
            self.app.share = self.w.mochi_share.Share("PC", downloads)
            answers = []
            with mock.patch.object(self.w.mochi_obex.GLib, "get_user_cache_dir", return_value=d), mock.patch.object(self.w.mochi_bt, "state", return_value={"devices": [{"address": "AA", "name": "Galaxy"}]}), \
                    mock.patch.object(self.app, "question", side_effect=lambda head, _body, _yes, said: said(True)) as asked, mock.patch.object(self.app, "poke"):
                for good, there in ((True, ["photo.jpg"]), (True, ["photo (2).jpg", "photo.jpg"]), (False, ["photo (2).jpg", "photo.jpg"])):
                    self.app.wants_to_send("AA", "photo.jpg", 5, answers.append)
                    path = answers[-1]
                    self.assertTrue(path.startswith(inbox + "/") and path.endswith("/photo.jpg"), path)
                    with open(path, "w") as f:
                        f.write("bytes")
                    with mock.patch.object(self.w.mochi_obex, "follow", return_value=good):
                        self.app.follow_push(path, f"/transfer{len(answers)}")
                        for w in threading.enumerate():
                            if w is not threading.current_thread():
                                w.join(5)
                    self.assertEqual((sorted(os.listdir(downloads)), os.listdir(inbox)), (there, []))
            asked.assert_called_once()                           # ten photos are not ten questions
            states = [(m.name, m.state, os.path.basename(m.path)) for m in self.app.share.coming.values()]
            self.assertEqual(states, [("photo.jpg", "done", "photo.jpg"), ("photo.jpg", "done", "photo (2).jpg"), ("photo.jpg", "stopped", "photo.jpg")])

    def test_who_answers(self):
        """Also while it only sends: a phone that was never here wants to be paired first."""
        with mock.patch.object(self.w.mochi_bt, "Agent") as agent:
            self.app.sends = 1
            self.app.answers(True)
            self.app.answers(True)
            agent.return_value.register.assert_called_once()
            self.app.no_more()
            self.assertIsNotNone(self.app.agent, "receiving ends, but something is still sent")
            self.app.sends = 0
            self.app.answers(False)
            self.assertIsNone(self.app.agent)
            agent.return_value.register.return_value.unregister.assert_called_once()


class CodeTests(unittest.TestCase):
    """ZXing reads the codes from pictures of the real screen in phase6_share.py; this looks at their form."""

    def test_form(self):
        corner = ["#######", "#.....#", "#.###.#", "#.###.#", "#.###.#", "#.....#", "#######"]
        for text in ("http://192.168.1.23:5050/2QTwPRdEN8gG/", "WIFI:T:WPA;S:Mochi Share;P:k7mbn3xtq9;;", "سلام", "x" * 400):
            rows = mochi_qr.squares(text)
            n = len(rows)
            self.assertTrue(n >= 21 and (n - 21) % 4 == 0 and all(len(r) == n for r in rows), n)
            for top, left in ((0, 0), (0, n - 7), (n - 7, 0)):
                self.assertEqual(["".join("#" if c else "." for c in r[left:left + 7]) for r in rows[top:top + 7]], corner)
        self.assertNotEqual(mochi_qr.squares("http://a/1"), mochi_qr.squares("http://a/2"))
        with self.assertRaises(ValueError):
            mochi_qr.squares("x" * 4000)


if __name__ == "__main__":
    unittest.main()
