#!/usr/bin/python3
"""Airplane mode against a fake NetworkManager and a fake BlueZ (python-dbusmock) on a private system bus.

The promise: on means that every radio is off. Off brings back what was on before, and nothing else.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import dbus
import dbusmock
from dbusmock.templates.networkmanager import DeviceState

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "rootfs/usr/share/mochi/python"))


class AirplaneTests(dbusmock.DBusTestCase):
    @classmethod
    def setUpClass(cls):
        cls.start_system_bus()
        import mochi_bt
        import mochi_net
        import mochi_radio
        cls.bt, cls.net, cls.radio = mochi_bt, mochi_net, mochi_radio

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="mochi-radio-")
        env = mock.patch.dict(os.environ, XDG_STATE_HOME=self.home, MOCHI_SYSFS=self.home)
        env.start()
        self.addCleanup(env.stop)
        self.services = []

    def tearDown(self):
        for service in self.services:
            service.terminate()
            service.wait()

    def service(self, name):
        process, obj = self.spawn_server_template(name, {}, stdout=subprocess.DEVNULL)
        self.services.append(process)
        return dbus.Interface(obj, "org.bluez.Mock" if name == "bluez5" else dbusmock.MOCK_IFACE)

    def pc(self, wifi=True, bluetooth=True):
        if wifi:
            self.service("networkmanager").AddWiFiDevice("wifi0", "wlan0", DeviceState.DISCONNECTED)
            self.net.set_wwan(True)
        if bluetooth:
            self.service("bluez5").AddAdapter("hci0", "mochi-pc")

    def now(self):
        return self.net.status(), self.bt.state()

    def on(self):
        return {name for name, on in self.radio.switches(*self.now()).items() if on}

    def file(self):
        return os.path.join(self.home, "mochi/airplane.json")

    def test_all_off_and_all_back(self):
        self.pc()
        self.assertEqual(self.on(), {"wifi", "wwan", "bluetooth"})
        self.assertTrue(self.radio.airplane(True, *self.now()))
        self.assertEqual(self.on(), set())
        self.assertFalse(self.radio.airplane(False, *self.now()))
        self.assertEqual(self.on(), {"wifi", "wwan", "bluetooth"})
        self.assertFalse(os.path.exists(self.file()), "nothing stays behind")

    def test_what_was_off_stays_off(self):
        self.pc()
        self.bt.set_powered(False)
        self.radio.airplane(True, *self.now())
        self.radio.airplane(False, *self.now())
        self.assertEqual(self.on(), {"wifi", "wwan"}, "Bluetooth was off before")
        self.net.set_wifi(False)
        self.bt.set_powered(True)
        self.radio.airplane(True, *self.now())
        self.radio.airplane(False, *self.now())
        self.assertEqual(self.on(), {"wwan", "bluetooth"}, "and the other way round")

    def test_switched_on_in_the_plane(self):
        """Bluetooth headphones while flying: that is a choice of its own, and stays."""
        self.pc()
        self.radio.airplane(True, *self.now())
        self.bt.set_powered(True)
        self.assertEqual(self.radio.sending(*self.now()), {"wifi": False, "bluetooth": True})
        self.radio.airplane(True, *self.now())
        self.assertEqual(self.on(), set())
        self.radio.airplane(False, *self.now())
        self.assertEqual(self.on(), {"bluetooth"}, "what was on at that moment")

    def test_every_radio_was_off_one_by_one(self):
        """Nothing is written down then: airplane mode off means everything on."""
        self.pc()
        self.net.set_wifi(False)
        self.net.set_wwan(False)
        self.bt.set_powered(False)
        self.assertEqual(self.radio.sending(*self.now()), {"wifi": False, "bluetooth": False})
        self.radio.airplane(False, *self.now())
        self.assertEqual(self.on(), {"wifi", "wwan", "bluetooth"})

    def test_the_one_that_was_on_is_unplugged(self):
        """Only the Bluetooth stick was on before, and it is gone: the switch must not do nothing at all."""
        self.pc(bluetooth=False)
        self.net.set_wifi(False)
        os.makedirs(os.path.dirname(self.file()))
        with open(self.file(), "w") as fh:
            json.dump(["bluetooth", "wwan"], fh)
        self.radio.airplane(False, *self.now())
        self.assertEqual(self.on(), {"wifi", "wwan"})

    def test_a_pc_without_bluetooth(self):
        self.pc(bluetooth=False)
        self.radio.airplane(True, *self.now())
        self.assertEqual(self.on(), set())
        self.radio.airplane(False, *self.now())
        self.assertEqual(self.on(), {"wifi", "wwan"})

    def test_a_pc_without_any_radio(self):
        self.service("networkmanager").AddEthernetDevice("eth0", "enp1s0", DeviceState.ACTIVATED)
        self.assertEqual(self.radio.sending(*self.now()), {}, "nothing to switch: no airplane mode")

    def test_one_fails(self):
        """The rest is switched all the same, and the reason is told."""
        self.pc()
        with mock.patch.object(self.net, "set_wifi", side_effect=self.net.NetError("Not allowed: your account may not change this network setting.")), \
                self.assertRaisesRegex(RuntimeError, "Not allowed"):
            self.radio.airplane(True, *self.now())
        self.assertEqual(self.on(), {"wifi"})
        self.radio.airplane(False, *self.now())
        self.assertEqual(self.on(), {"wifi", "wwan", "bluetooth"})

    def test_a_damaged_file(self):
        self.pc()
        os.makedirs(os.path.dirname(self.file()))
        for text in ("", "{", '"wifi"', '{"wifi": 1}', '["radio", 3]'):
            with open(self.file(), "w") as fh:
                fh.write(text)
            self.assertEqual(self.radio.remembered(), [])
        self.net.set_wifi(False)
        self.radio.airplane(False, *self.now())
        self.assertIn("wifi", self.on())
        with open(self.file(), "w") as fh:
            json.dump(["bluetooth", "wifi"], fh)
        self.assertEqual(self.radio.remembered(), ["bluetooth", "wifi"])


if __name__ == "__main__":
    unittest.main()
