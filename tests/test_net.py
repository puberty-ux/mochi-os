"""Tests for mochi_net / mochi-net against a fake NetworkManager (python-dbusmock).

The fake runs on a private system bus, so nothing here touches real networking.
"""

import os
import subprocess
import sys
import tempfile
import unittest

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

    def test_hint_without_wifi_adapter(self):
        self.mock.AddEthernetDevice("eth0", "enp1s0", DeviceState.UNAVAILABLE)
        self.assertIn("No Wi-Fi adapter", self.net.hint(self.net.status()))
        # NetworkManager still says "Wi-Fi enabled" with no adapter: the CLI must not.
        env = dict(os.environ, MOCHI_PYDIR=PYDIR)
        out = subprocess.run([sys.executable, CLI, "status"], env=env, capture_output=True, text=True)
        self.assertIn("Wi-Fi: no adapter", out.stdout)
        self.assertEqual(self.net.scan(), 0)

    def test_adapter_not_ready(self):
        dev = self.mock.AddWiFiDevice("wifi0", "wlan0", DeviceState.UNAVAILABLE)
        self.set_dev(dev, "Driver", "rtw88_8822bu")
        self.assertIn("firmware is missing (driver: rtw88_8822bu)", self.net.hint(self.net.status()))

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
