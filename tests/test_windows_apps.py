#!/usr/bin/python3
"""Windows programs: what Mochi reads from such a file, what it suggests, and when it asks (mochi_windows.py).

The programs are made up here, byte by byte, so nothing of somebody else's has to lie in the repository."""

import os
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
PYDIR = os.path.join(HERE, "../rootfs/usr/share/mochi/python")
sys.path.insert(0, PYDIR)
import mochi_windows as mw  # noqa: E402


def program(machine=0x8664, product="", company="", rest=b""):
    """The smallest thing that is still a Windows program: a head, one section, and in it the card with its name."""
    card = b"\0" * 6
    for word, text in (("CompanyName", company), ("ProductName", product)):
        if text:
            card += word.encode("utf-16-le") + b"\0\0" + b"\0\0" + text.encode("utf-16-le") + b"\0\0" + b"\0" * 6
    options = 240
    where = 0x80 + 24 + options + 40
    return (b"MZ" + b"\0" * 0x3A + struct.pack("<I", 0x80) + b"\0" * (0x80 - 0x40) + b"PE\0\0" + struct.pack("<HH12xHH", machine, 1, options, 2) + b"\0" * options
            + struct.pack("<8s8xII16x", b".rsrc", len(card), where) + card + rest)


class WindowsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        mw.TRUSTED = os.path.join(self.tmp.name, "state", "windows.json")

    def file(self, name, data):
        path = os.path.join(self.tmp.name, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def test_reads_the_card(self):
        self.assertEqual(mw.about(self.file("x.exe", program(product="Größe Pro", company="Ünal & Co"))),
                         {"name": "x.exe", "kind": "program", "bits": "64", "product": "Größe Pro", "company": "Ünal & Co"})
        self.assertEqual(mw.about(self.file("Game Setup.exe", program(0x14C)))["kind"], "installer")
        self.assertEqual(mw.about(self.file("a.exe", program(0x14C)))["bits"], "32")
        self.assertEqual(mw.about(self.file("a.msi", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\0" * 600))["kind"], "installer")
        self.assertEqual(mw.about(self.file("a.lnk", b"L\0\0\0" + b"\0" * 100))["kind"], "link")

    def test_broken_files_are_no_trouble(self):
        good = program(product="A", company="B")
        for data in (b"", b"MZ", b"MZ" + b"\xff" * 100, good[:150], good[:300], good[:-9], b"hello" * 100, good.replace(b".rsrc", b".rsrX"), good[:0x3C] + b"\xff\xff\xff\x7f" + good[0x40:]):
            self.assertEqual(mw.about(self.file("x.exe", data))["name"], "x.exe")
        self.assertIsNone(mw.about("/nowhere/x.exe")["kind"])

    def test_finds_what_does_the_same(self):
        def kin(name, product=""):
            return [n for n, _i, _w in mw.kin({"name": name, "product": product})]
        for name, first in (("ChromeSetup.exe", "Chromium"), ("7z2501-x64.exe", "Files opens archives itself"), ("winrar-x64-701.exe", "Files opens archives itself"), ("SteamSetup.exe", "Steam"),
                            ("tsetup-x64.5.0.exe", "Telegram"), ("npp.8.6.Installer.x64.exe", "Text Editor"), ("Photoshop_Set-Up.exe", "GIMP"), ("vlc-3.0.21-win64.exe", "Video Player"),
                            ("VSCodeUserSetup-x64-1.95.exe", "Visual Studio Code"), ("OfficeSetup.exe", "LibreOffice"), ("idman642build10.exe", "JDownloader"), ("SHAREit.exe", "Mochi Share")):
            self.assertEqual(kin(name)[:1], [first], name)
        self.assertEqual(kin("setup.exe", "Audacity"), ["Audacity"], "the name on the card counts, too")
        for name in ("setup.exe", "MyTool.exe", "password.exe", "crossword.exe", "humidity.exe"):
            self.assertEqual(kin(name), [], name)

    def test_every_suggestion_is_complete(self):
        ids = set()
        for _pattern, *apps in mw._KIN:
            for name, aid, where in apps:
                self.assertTrue(name and " " not in aid and where in (mw.HERE, mw.FEDORA, mw.FLATHUB), aid)
                ids.add(aid)
        self.assertGreater(len(ids), 45)

    def test_what_needs_a_real_windows(self):
        self.assertIn("Boxes", mw.hopeless({"name": "ETABS_21_Setup.exe", "product": "", "bits": "64"}))
        self.assertIn("ARM", mw.hopeless({"name": "a.exe", "product": "", "bits": "arm"}))
        self.assertIsNone(mw.hopeless({"name": "putty.exe", "product": "PuTTY suite", "bits": "64"}))

    def test_asks_again_when_the_file_changed(self):
        path = self.file("a.exe", program())
        self.assertFalse(mw.trusted(path))
        mw.trust(path), mw.trust(path)
        self.assertTrue(mw.trusted(path))
        self.assertEqual(len(mw._marks()), 1)
        self.file("a.exe", program(rest=b"something else"))
        self.assertFalse(mw.trusted(path), "another file with the same name")
        self.assertFalse(mw.trusted("/nowhere"))
        with open(mw.TRUSTED, "w") as f:
            f.write("{broken")
        self.assertFalse(mw.trusted(path))

    def test_starts_it_like_a_double_click(self):
        with mock.patch.object(mw.mochi_apps, "start_scoped") as start:
            mw.run("/home/me/My Game/setup.msi")
        self.assertEqual(start.call_args[0][0], ["wine", "start", "/unix", "/home/me/My Game/setup.msi"])


class DefaultsTests(unittest.TestCase):
    def test_a_double_click_ends_up_here(self):
        with open(os.path.join(HERE, "../rootfs/etc/xdg/mimeapps.list"), encoding="utf-8") as f:
            lines = dict(line.strip().split("=", 1) for line in f if "=" in line and not line.startswith("#"))
        # and what Wine leaves behind: the launcher doesn't show programs that nobody can start any more
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(os.path.join(d, "applications/wine/Programs"))
            with open(os.path.join(d, "applications/wine/Programs/Seven.desktop"), "w") as f:
                f.write("[Desktop Entry]\nType=Application\nName=Seven\nExec=env WINEPREFIX=/x wine start x.lnk\n")
            code = "import mochi_apps, shutil\nfor there in (None, '/usr/bin/wine'):\n    mochi_apps.shutil.which = lambda n: there\n    print([a['name'] for a in mochi_apps.installed()])"
            res = subprocess.run([sys.executable, "-W", "ignore", "-c", code], capture_output=True, text=True, env=dict(os.environ, XDG_DATA_HOME=d, XDG_DATA_DIRS="/nowhere", PYTHONPATH=PYDIR))
            self.assertEqual(res.stdout.split("\n")[:2], ["[]", "['Seven']"], res.stderr)
        for kind in ("application/vnd.microsoft.portable-executable", "application/x-msdownload", "application/x-msi", "application/vnd.ms-msi", "application/x-ms-shortcut"):
            self.assertEqual(lines[kind], "org.mochi.Windows.desktop", kind)


if __name__ == "__main__":
    unittest.main()
