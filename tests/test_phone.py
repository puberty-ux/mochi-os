"""Tests for mochi_phone: which phones and cameras are on a cable (pretend GIO). The real thing is tests/vm/repair/phase6_phone.py."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rootfs/usr/share/mochi/python"))
import mochi_phone  # noqa: E402


def thing(name, uri, **more):
    place = mock.Mock()
    place.get_uri.return_value = uri
    return mock.Mock(**{"get_name.return_value": name, "get_activation_root.return_value": place if uri else None, "get_root.return_value": place,
                        "is_shadowed.return_value": more.get("shadowed", False)})


class PhoneTests(unittest.TestCase):
    def test_only_phones_and_cameras(self):
        monitor = mock.Mock()
        monitor.get_volumes.return_value = [thing("MOCHIFAT", "file:///run/media/x"), thing("SAMSUNG_Galaxy S21_FE", "mtp://SAMSUNG_SAMSUNG_Android_R5/"),
                                            thing("Disk", None), thing("Ali’s iPhone", "afc://00008101/"), thing("Ali’s iPhone", "gphoto2://Apple_Inc./")]
        monitor.get_mounts.return_value = [thing("mtp", "mtp://SAMSUNG_SAMSUNG_Android_R5/"), thing("PowerShot", "gphoto2://Canon/"), thing("hidden", "mtp://x/", shadowed=True),
                                           thing("Home", "file:///home/x")]
        found = mochi_phone.plugged(monitor)
        self.assertEqual([(p["name"], p["kind"]) for p in found], [("Ali’s iPhone", "gphoto2"), ("Ali’s iPhone", "afc"), ("PowerShot", "gphoto2"), ("SAMSUNG Galaxy S21 FE", "mtp")])
        self.assertEqual(found[3]["says"], "Android phone or tablet")

    def test_nothing_there(self):
        monitor = mock.Mock()
        monitor.get_volumes.return_value = monitor.get_mounts.return_value = []
        self.assertEqual(mochi_phone.plugged(monitor), [])

    def test_a_phone_without_a_name(self):
        self.assertEqual(mochi_phone.describe("", "mtp://x/")["name"], "Android phone or tablet")


if __name__ == "__main__":
    unittest.main()
