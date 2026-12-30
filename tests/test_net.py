"""Tests for mochi_net / mochi-net against a fake NetworkManager (python-dbusmock).

The fake runs on a private system bus, so nothing here touches real networking.
"""

import os
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

import dbus
import dbusmock
from dbusmock.templates.networkmanager import (DeviceState, InfrastructureMode,
                                                NM80211ApSecurityFlags, MANAGER_IFACE, MANAGER_OBJ,
                                                SETTINGS_IFACE, SETTINGS_OBJ, DEVICE_IFACE)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYDIR = os.path.join(ROOT, "rootfs/usr/share/mochi/python")
CLI = os.path.join(ROOT, "rootfs/usr/bin/mochi-net")
sys.path.insert(0, PYDIR)

PSK = NM80211ApSecurityFlags.NM_802_11_AP_SEC_KEY_MGMT_PSK
OPEN = NM80211ApSecurityFlags.NM_802_11_AP_SEC_NONE
EAP = NM80211ApSecurityFlags.NM_802_11_AP_SEC_KEY_MGMT_802_1X


class NetTests(dbusmock.DBusTestCase):
    @classmethod
    def setUpClass(cls):
        cls.start_system_bus()
        cls.dbus_con = cls.get_dbus(system_bus=True)
        import mochi_net
        cls.net = mochi_net

    def setUp(self):
        # The mock writes every call it gets to this log (to check what was sent).
        self.log = tempfile.NamedTemporaryFile(mode="w+", prefix="mochi-nm-", suffix=".log")
        self.p_mock, self.obj = self.spawn_server_template("networkmanager", {}, stdout=self.log)
        self.mock = dbus.Interface(self.obj, dbusmock.MOCK_IFACE)

    def tearDown(self):
        self.p_mock.terminate()
        self.p_mock.wait()
        self.log.close()

    def calls(self, method):
        self.log.flush()
        with open(self.log.name, encoding="utf-8", errors="replace") as handle:
            return [line for line in handle if f" {method} " in line or line.rstrip().endswith(f" {method}")]

    # ---- helpers -------------------------------------------------------
    def wifi(self, state=DeviceState.DISCONNECTED):
        dev = self.mock.AddWiFiDevice("wifi0", "wlan0", state)
        self.mock.AddAccessPoint(dev, "home5", "HomeNet", "11:11:11:11:11:01", InfrastructureMode.NM_802_11_MODE_INFRA,
                                 5180, 54000, 82, PSK)
        self.mock.AddAccessPoint(dev, "home24", "HomeNet", "11:11:11:11:11:02", InfrastructureMode.NM_802_11_MODE_INFRA,
                                 2437, 54000, 40, PSK)
        self.mock.AddAccessPoint(dev, "cafe", "Cafe Free", "11:11:11:11:11:03", InfrastructureMode.NM_802_11_MODE_INFRA,
                                 2412, 54000, 61, OPEN)
        self.mock.AddAccessPoint(dev, "work", "Uni-Staff", "11:11:11:11:11:04", InfrastructureMode.NM_802_11_MODE_INFRA,
                                 2462, 54000, 70, EAP)
        return dev

    def set_dev(self, path, name, value):
        self.mock.SetProperty(path, DEVICE_IFACE, name, value)

    def connections(self):
        settings = self.dbus_con.get_object("org.freedesktop.NetworkManager", SETTINGS_OBJ)
        out = []
        for path in settings.ListConnections(dbus_interface=SETTINGS_IFACE):
            conn = self.dbus_con.get_object("org.freedesktop.NetworkManager", path)
            out.append(conn.GetSettings(dbus_interface="org.freedesktop.NetworkManager.Settings.Connection"))
        return out

    # ---- tests ---------------------------------------------------------
    def test_networks_strongest_first_one_per_name(self):
        self.wifi()
        nets = self.net.networks()
        self.assertEqual([n["ssid"] for n in nets], ["HomeNet", "Uni-Staff", "Cafe Free"])
        home = nets[0]
        self.assertEqual((home["strength"], home["band"], home["security"]), (82, "5 GHz", "psk"))
        self.assertTrue(home["secure"])
        self.assertEqual(nets[2]["security_text"], "Open (no password)")
        self.assertEqual(nets[1]["security"], "enterprise")

    def test_status_lists_adapters(self):
        self.wifi()
        eth = self.mock.AddEthernetDevice("eth0", "enp1s0", DeviceState.ACTIVATED)
        st = self.net.status()
        self.assertTrue(st["available"])
        kinds = {d["iface"]: (d["kind"], d["state_text"]) for d in st["devices"]}
        self.assertEqual(kinds["wlan0"], ("wifi", "disconnected"))
        self.assertEqual(kinds["enp1s0"], ("ethernet", "connected"))
        self.assertTrue(st["wifi_enabled"])
        self.assertIn("Connected", self.net.hint(st))
        self.assertTrue(eth)

    def test_phone_tethering_is_recognised(self):
        android = self.mock.AddEthernetDevice("usb0", "enp0s20u1", DeviceState.ACTIVATED)
        self.set_dev(android, "Driver", "rndis_host")
        iphone = self.mock.AddEthernetDevice("usb1", "eth1", DeviceState.DISCONNECTED)
        self.set_dev(iphone, "Driver", "ipheth")
        devs = {d["iface"]: d for d in self.net.devices()}
        self.assertEqual(devs["enp0s20u1"]["kind"], "phone")
        self.assertEqual(devs["enp0s20u1"]["label"], "Android phone (USB tethering)")
        self.assertEqual(devs["eth1"]["label"], "iPhone (USB tethering)")

    def test_connect_new_network_saves_password(self):
        self.wifi()
        with self.assertRaisesRegex(self.net.NetError, "needs a password"):
            self.net.connect("HomeNet")
        with self.assertRaisesRegex(self.net.NetError, "8 to 63"):
            self.net.connect("HomeNet", "short")
        self.net.connect("HomeNet", "correct horse battery")
        saved = self.connections()
        self.assertEqual(len(saved), 1)
        # Like the real NetworkManager, saved passwords are never read back;
        # check what was sent instead (the mock logs every call).
        sent = "".join(self.calls("AddAndActivateConnection"))
        self.assertIn("correct horse battery", sent)
        self.assertIn("wpa-psk", sent)
        self.assertIn("AccessPoint/home5", sent, "joins through the strongest access point")

    def test_open_network_needs_no_password(self):
        self.wifi()
        self.net.connect("Cafe Free")
        saved = self.connections()
        self.assertNotIn("802-11-wireless-security", saved[0])

    def test_unsupported_networks_say_why(self):
        self.wifi()
        with self.assertRaisesRegex(self.net.NetError, "Enterprise"):
            self.net.connect("Uni-Staff", "whatever1")
        with self.assertRaisesRegex(self.net.NetError, "in range"):
            self.net.connect("Nowhere")

    def test_known_network_reconnects_without_password(self):
        dev = self.wifi()
        self.mock.AddWiFiConnection(dev, "homeconn", "HomeNet", "wpa-psk")
        nets = {n["ssid"]: n for n in self.net.networks()}
        self.assertTrue(nets["HomeNet"]["known"])
        active = self.net.connect("HomeNet")
        self.assertTrue(active.startswith("/org/freedesktop/NetworkManager/ActiveConnection"))
        self.assertEqual(len(self.connections()), 1, "no duplicate saved")

    def try_first(self, dev, state):
        """This pretend NetworkManager has joined the moment it is asked to; a real one has to try first."""
        manager = dbus.Interface(self.dbus_con.get_object("org.freedesktop.NetworkManager", MANAGER_OBJ), dbusmock.MOCK_IFACE)
        manager.AddMethod(MANAGER_IFACE, "AddAndActivateConnection", "a{sa{sv}}oo", "oo", f"""import dbusmock
ret = self.add_and_activate_connection(self, *args)
dbusmock.get_object(ret[1]).UpdateProperties('{MANAGER_IFACE}.Connection.Active', {{'State': dbus.UInt32(1)}})
dbusmock.get_object(args[1]).UpdateProperties('{DEVICE_IFACE}', {{'State': dbus.UInt32({state})}})""")

    def attempt(self, dev):
        """The path of the attempt that is under way, as soon as there is one."""
        props = dbus.Interface(self.dbus_con.get_object("org.freedesktop.NetworkManager", dev), dbus.PROPERTIES_IFACE)
        for _ in range(200):
            path = props.Get(DEVICE_IFACE, "ActiveConnection")
            if str(path) != "/":
                return path
            time.sleep(.02)
        self.fail("nobody tries to join")

    def test_joining(self):
        dev = self.wifi()
        got = self.net.join("HomeNet", "correct horse battery", poll=.05)
        self.assertEqual((got["iface"], got["connected"]), ("wlan0", True))
        self.mock.RemoveActiveConnection(dev, self.attempt(dev))
        # NetworkManager gives up: its adapter is "failed" for a blink, then as if nothing had been. That must be known at
        # once, and not after the longest time a network may take.
        for state, words, kept in ((50, "wrong password", 0), (70, "no address", 1)):
            self.try_first(dev, state)
            with ThreadPoolExecutor(1) as pool:
                ends = pool.submit(self.net.join, "HomeNet", "wrong horse battery", 20, .05)
                path = self.attempt(dev)
                time.sleep(.4)
                self.assertFalse(ends.done(), "while it tries, nobody says anything")
                self.mock.RemoveActiveConnection(dev, path)
                began = time.monotonic()
                with self.assertRaisesRegex(self.net.NetError, words):
                    ends.result(10)
                self.assertLess(time.monotonic() - began, 1.5)
            self.assertEqual(len(self.connections()), kept, "a network isn't saved with a password that is wrong")
        self.try_first(dev, 50)
        with ThreadPoolExecutor(1) as pool:
            ends = pool.submit(self.net.join, "Cafe Free", None, 20, .05)
            path = self.attempt(dev)
            time.sleep(.2)
            self.mock.RemoveActiveConnection(dev, path)
            with self.assertRaisesRegex(self.net.NetError, "too far away"):
                ends.result(10)
        self.try_first(dev, 70)
        with self.assertRaisesRegex(self.net.NetError, r"after 1 seconds \(state: getting an address\)"):
            self.net.join("HomeNet", "wrong horse battery", 1, .05)

    def test_joining_while_the_service_goes_away(self):
        dev = self.wifi()
        self.try_first(dev, 50)
        with ThreadPoolExecutor(1) as pool:
            ends = pool.submit(self.net.join, "HomeNet", "correct horse battery", 20, .05)
            self.attempt(dev)
            self.p_mock.terminate()
            self.p_mock.wait()
            with self.assertRaisesRegex(self.net.NetError, "not running"):
                ends.result(10)

    def test_forget(self):
        dev = self.wifi()
        self.mock.AddWiFiConnection(dev, "homeconn", "HomeNet", "wpa-psk")
        self.assertEqual(self.net.forget("HomeNet"), 1)
        self.assertEqual(self.connections(), [])
        with self.assertRaisesRegex(self.net.NetError, "not a saved network"):
            self.net.forget("HomeNet")

    def test_disconnect(self):
        dev = self.wifi()
        conn = self.mock.AddWiFiConnection(dev, "homeconn", "HomeNet", "wpa-psk")
        self.mock.AddActiveConnection([dev], conn, "/", "homeactive", 2)
        self.assertTrue(self.net.disconnect("wlan0"))
        with self.assertRaisesRegex(self.net.NetError, "No network adapter"):
            self.net.disconnect("wlan9")

    def test_wifi_off_and_no_adapter(self):
        self.wifi()
        self.net.set_wifi(False)
        st = self.net.status()
        self.assertFalse(st["wifi_enabled"])
        self.assertEqual(self.net.hint(st), "Wi-Fi is off.")
        nm = self.dbus_con.get_object("org.freedesktop.NetworkManager", MANAGER_OBJ)
        self.assertFalse(nm.Get(MANAGER_IFACE, "WirelessEnabled", dbus_interface=dbus.PROPERTIES_IFACE))

    def test_a_switch_on_the_pc_holds_it_off(self):
        # NetworkManager says "WirelessEnabled" as soon as somebody wishes it; the radio is off all the same.
        self.wifi()
        self.mock.SetProperty(MANAGER_OBJ, MANAGER_IFACE, "WirelessHardwareEnabled", False)
        with self.assertRaisesRegex(self.net.NetError, "hardware switch"):
            self.net.set_wifi(True)
        out = subprocess.run([sys.executable, CLI, "wifi", "on"], capture_output=True, text=True, env=dict(os.environ, MOCHI_PYDIR=PYDIR))
        self.assertEqual((out.returncode, "Wi-Fi is on" in out.stdout), (1, False), out)
        self.assertFalse(self.net.set_wifi(False), "off is off")

    def look_around(self, dev, takes, sees="New Router", ago=600):
        """The adapter's scan as it really is: asked for, it takes a while, and only then NetworkManager knows more. The one before ended `ago` seconds ago."""
        wireless = "org.freedesktop.NetworkManager.Device.Wireless"
        now = lambda: dbus.Int64(time.clock_gettime(time.CLOCK_BOOTTIME) * 1000)
        old = now() - ago * 1000
        try:
            self.mock.SetProperty(dev, wireless, "LastScan", old)
        except dbus.exceptions.DBusException:
            dbus.Interface(self.dbus_con.get_object("org.freedesktop.NetworkManager", dev), dbusmock.MOCK_IFACE).AddProperty(wireless, "LastScan", old)

        def ends():
            time.sleep(takes)
            self.mock.AddAccessPoint(dev, sees.replace(" ", ""), sees, "11:11:11:11:11:09", InfrastructureMode.NM_802_11_MODE_INFRA, 2412, 54000, 77, OPEN)
            self.mock.SetProperty(dev, wireless, "LastScan", now())
        return ThreadPoolExecutor(1).submit(ends)

    def test_the_list_is_from_now(self):
        # Until 0.5-test8 `mochi-net wifi` asked for a scan and printed what the one before had found.
        dev = self.wifi()
        job = self.look_around(dev, .9)
        began = time.monotonic()
        self.net.scan(wait=8)
        took = time.monotonic() - began
        job.result()
        self.assertTrue(.8 < took < 3, took)
        self.assertIn("New Router", [n["ssid"] for n in self.net.networks()])
        began = time.monotonic()
        self.net.scan()                          # as the windows do it: at once
        self.assertLess(time.monotonic() - began, .5)

    def test_a_scan_from_a_moment_ago_is_not_from_now(self):
        """NetworkManager looks around by itself every now and then. Such a scan may have ended a second before somebody asks, and a router that was switched
        on since isn't in it. (Found on the finished ISO of 0.5-test9: three seconds were good enough until then.)"""
        dev = self.wifi()
        job = self.look_around(dev, .8, sees="Just Switched On", ago=1)
        self.net.scan(wait=8)
        found = [n["ssid"] for n in self.net.networks()]
        job.result()
        self.assertIn("Just Switched On", found)

    def test_nobody_waits_for_ever(self):
        dev = self.wifi()
        job = self.look_around(dev, 2.5)
        began = time.monotonic()
        self.net.scan(wait=1)
        self.assertTrue(.9 < time.monotonic() - began < 2)
        job.result()

    def test_the_command_waits_for_it(self):
        dev = self.wifi()
        job = self.look_around(dev, 1.2)
        out = subprocess.run([sys.executable, CLI, "wifi"], capture_output=True, text=True, env=dict(os.environ, MOCHI_PYDIR=PYDIR))
        job.result()
        self.assertIn("New Router", out.stdout)

    def test_the_kernel_needs_a_moment(self):
        """NetworkManager says yes at once, and says that Wi-Fi is on only when the kernel has told it so."""
        self.wifi()
        real, asked = self.net._get, []

        def slow(path, iface, name, bus=None):
            asked.append(name)
            return False if name == "WirelessEnabled" and len(asked) < 4 else real(path, iface, name, bus)
        with mock.patch.object(self.net, "_get", slow):
            self.assertTrue(self.net.set_wifi(True))
        self.assertEqual([a for a in asked if a == "WirelessEnabled"], ["WirelessEnabled"] * 4)
        began = time.monotonic()
        with mock.patch.object(self.net, "_get", return_value=False):          # a switch on the laptop holds it off
            with self.assertRaisesRegex(self.net.NetError, "hardware switch"):
                self.net.set_wifi(True)
        self.assertTrue(1.4 < time.monotonic() - began < 2.5, "but it isn't waited for for ever")

    def test_hint_without_wifi_adapter(self):
        self.mock.AddEthernetDevice("eth0", "enp1s0", DeviceState.UNAVAILABLE)
        self.assertIn("No Wi-Fi adapter", self.net.hint(self.net.status()))
        # NetworkManager still says "Wi-Fi enabled" with no adapter: the CLI must not.
        env = dict(os.environ, MOCHI_PYDIR=PYDIR)
        out = subprocess.run([sys.executable, CLI, "status"], env=env, capture_output=True, text=True)
        self.assertIn("Wi-Fi: no adapter", out.stdout)
        self.assertEqual(self.net.scan(), 0)

    def test_hears_when_a_phone_comes_and_goes(self):
        from gi.repository import GLib
        heard, loop = [], GLib.MainLoop()
        deaf = self.net.listen(lambda: (heard.append(1), loop.quit()))

        def wait(ms=3000):
            timer = GLib.timeout_add(ms, loop.quit)
            before = len(heard)
            loop.run()
            if len(heard) > before:
                GLib.source_remove(timer)
            return len(heard) > before
        phone = self.mock.AddEthernetDevice("phone0", "usb0", DeviceState.ACTIVATED)
        self.assertTrue(wait(), "a new adapter")
        while wait(300):
            pass
        manager = self.dbus_con.get_object("org.freedesktop.NetworkManager", MANAGER_OBJ)
        manager.EmitSignal(MANAGER_IFACE, "DeviceRemoved", "o", [phone], dbus_interface=dbusmock.MOCK_IFACE)
        self.assertTrue(wait(), "gone again")
        deaf()
        manager.EmitSignal(MANAGER_IFACE, "DeviceRemoved", "o", [phone], dbus_interface=dbusmock.MOCK_IFACE)
        self.assertFalse(wait(500), "and nobody listens any more")

    def test_the_connection_that_is_used(self):
        """A cable and Wi-Fi at once: NetworkManager says which one everything goes through."""
        wifi = self.wifi(DeviceState.ACTIVATED)
        cable = self.mock.AddEthernetDevice("eth0", "enp1s0", DeviceState.ACTIVATED)
        self.set_dev(wifi, "ActiveConnection", dbus.ObjectPath("/active/wifi"))
        self.set_dev(cable, "ActiveConnection", dbus.ObjectPath("/active/cable"))
        manager = self.dbus_con.get_object("org.freedesktop.NetworkManager", MANAGER_OBJ)
        manager.AddProperty(MANAGER_IFACE, "PrimaryConnection", dbus.ObjectPath("/"), dbus_interface=dbusmock.MOCK_IFACE)
        for primary, iface in (("/active/cable", "enp1s0"), ("/active/wifi", "wlan0")):
            self.mock.SetProperty(MANAGER_OBJ, MANAGER_IFACE, "PrimaryConnection", dbus.ObjectPath(primary))
            st = self.net.status()
            self.assertEqual(self.net.in_use(st)["iface"], iface)
        self.mock.SetProperty(MANAGER_OBJ, MANAGER_IFACE, "PrimaryConnection", dbus.ObjectPath("/"))
        self.assertIsNotNone(self.net.in_use(self.net.status()), "a network without internet still counts")
        for dev in (wifi, cable):
            self.set_dev(dev, "State", dbus.UInt32(DeviceState.DISCONNECTED))
        self.assertIsNone(self.net.in_use(self.net.status()))

    def test_on_its_way(self):
        dev = self.wifi()
        self.assertIsNone(self.net.joining(self.net.status()))
        for state in (DeviceState.PREPARE, DeviceState.CONFIG, DeviceState.NEED_AUTH, DeviceState.IP_CONFIG):
            self.set_dev(dev, "State", dbus.UInt32(state))
            st = self.net.status()
            self.assertEqual(self.net.joining(st)["iface"], "wlan0", state)
            self.assertIn("Connecting", self.net.hint(st))
        for state in (DeviceState.ACTIVATED, DeviceState.FAILED, DeviceState.UNAVAILABLE):
            self.set_dev(dev, "State", dbus.UInt32(state))
            self.assertIsNone(self.net.joining(self.net.status()), state)

    def test_a_vpn_on_its_way(self):
        """Off, being connected, on: a VPN that is only trying isn't on yet."""
        settings = dbus.Interface(self.dbus_con.get_object("org.freedesktop.NetworkManager", SETTINGS_OBJ), SETTINGS_IFACE)
        about = dbus.Dictionary({"id": "Office", "type": "wireguard", "uuid": "0b0b"}, signature="sv")
        path = settings.AddConnection(dbus.Dictionary({"connection": about}, signature="sa{sv}"))
        self.assertEqual([(v["name"], v["on"], v["busy"]) for v in self.net.vpns()], [("Office", False, False)])
        active = self.mock.AddActiveConnection(dbus.Array([], signature="s"), path, "/", "office", 1)
        self.assertEqual([(v["on"], v["busy"]) for v in self.net.vpns()], [(False, True)])
        self.mock.SetProperty(active, "org.freedesktop.NetworkManager.Connection.Active", "State", dbus.UInt32(2))
        self.assertEqual([(v["on"], v["busy"]) for v in self.net.vpns()], [(True, False)])
        self.net.set_vpn(path, False)
        self.assertEqual(len(self.calls("DeactivateConnection")), 1)

    def test_adapter_not_ready(self):
        dev = self.mock.AddWiFiDevice("wifi0", "wlan0", DeviceState.UNAVAILABLE)
        self.set_dev(dev, "Driver", "rtw88_8822bu")
        self.assertIn("firmware is missing (driver: rtw88_8822bu)", self.net.hint(self.net.status()))

    def test_a_network_that_wants_a_sign_in(self):
        self.assertIsNone(self.net.checks_portal(), "a NetworkManager that can't look")
        self.assertEqual(self.net.portal_page(), self.net.PORTAL)
        manager = dbus.Interface(self.dbus_con.get_object("org.freedesktop.NetworkManager", MANAGER_OBJ), dbusmock.MOCK_IFACE)
        for name, value in (("ConnectivityCheckAvailable", True), ("ConnectivityCheckEnabled", True), ("ConnectivityCheckUri", "http://example.org/look")):
            manager.AddProperty(MANAGER_IFACE, name, value)
        self.assertIs(self.net.checks_portal(), True)
        self.assertEqual(self.net.portal_page(), "http://example.org/look")
        self.net.set_checks_portal(False)
        self.assertIs(self.net.checks_portal(), False)

    def test_addresses_of_shared_folders(self):
        for typed, address in (("\\\\PC\\Music", "smb://PC/Music"), ("\\\\192.168.1.5\\Our Photos\\", "smb://192.168.1.5/Our%20Photos"), ("PC/Music", "smb://PC/Music"),
                               ("smb://PC/Music", "smb://PC/Music"), (" sftp://me@pc/home ", "sftp://me@pc/home"), ("PC", "smb://PC")):
            self.assertEqual(self.net.shared_folder(typed), address)
        for wrong in ("", "\\\\", "my computer/x"):
            with self.assertRaisesRegex(self.net.NetError, "looks like this"):
                self.net.shared_folder(wrong)

    def test_password_rules(self):
        v = self.net.valid_password
        self.assertIsNone(v("open", None))
        self.assertIsNone(v("psk", "a" * 8))
        self.assertIsNone(v("psk", "ab" * 32))           # 64 hex digits = raw key
        self.assertIsNotNone(v("psk", "x" * 64))         # 64 non-hex: too long
        self.assertIsNotNone(v("sae", "1234567"))

    def test_cli(self):
        self.wifi()
        env = dict(os.environ, MOCHI_PYDIR=PYDIR)
        out = subprocess.run([sys.executable, CLI, "wifi"], env=env, capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertIn("HomeNet", out.stdout)
        self.assertIn("WPA2", out.stdout)
        out = subprocess.run([sys.executable, CLI, "connect", "HomeNet", "--password-stdin"], env=env,
                             input="tiny\n", capture_output=True, text=True)
        self.assertEqual(out.returncode, 1)
        self.assertIn("8 to 63", out.stderr)
        out = subprocess.run([sys.executable, CLI, "status", "--json"], env=env, capture_output=True, text=True)
        self.assertIn('"wifi_enabled": true', out.stdout)
        out = subprocess.run([sys.executable, CLI, "status"], env=env, capture_output=True, text=True)
        self.assertIn("Wi-Fi: on", out.stdout)
        self.assertEqual(subprocess.run([sys.executable, CLI, "frob"], env=env, capture_output=True).returncode, 2)


class NoNetworkManagerTests(dbusmock.DBusTestCase):
    """A system bus with no NetworkManager on it (stopped, or a broken install)."""

    @classmethod
    def setUpClass(cls):
        cls.start_system_bus()

    def test_not_running(self):
        import mochi_net
        st = mochi_net.status()
        self.assertFalse(st["available"])
        self.assertIn("not running", mochi_net.hint(st))
        with self.assertRaisesRegex(mochi_net.NetError, "not running"):
            mochi_net.set_wifi(True)


if __name__ == "__main__":
    unittest.main()
