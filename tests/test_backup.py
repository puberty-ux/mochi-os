"""Tests for mochi_backup: what Déjà Dup's clock says, and its switch (pretend gsettings)."""
import datetime
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rootfs/usr/share/mochi/python"))
import mochi_backup  # noqa: E402

GSETTINGS = """#!/bin/sh
[ -n "$BROKEN" ] && { echo "No such schema" >&2; exit 1; }
case "$1" in
set) [ -n "$STUCK" ] || echo "$4" > "$KEEP" ;;
list-recursively) echo "org.gnome.DejaDup last-backup '$LAST'"; echo "org.gnome.DejaDup periodic $(cat "$KEEP")"; echo "org.gnome.DejaDup periodic-period ${DAYS:-7}"
    echo "org.gnome.DejaDup.Local folder 'periodic x'" ;;
esac
"""


class BackupTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        for name, text in (("gsettings", GSETTINGS), ("deja-dup", "#!/bin/sh\n")):
            with open(os.path.join(d.name, name), "w") as f:
                f.write(text)
            os.chmod(f.name, 0o755)
        with open(os.path.join(d.name, "keep"), "w") as f:
            f.write("false\n")
        self.bin = d.name
        env = mock.patch.dict(os.environ, PATH=d.name + ":/usr/bin:/bin", KEEP=f.name)
        env.start()
        self.addCleanup(env.stop)

    def test_before_the_first(self):
        self.assertEqual(mochi_backup.told(), {"there": True, "last": None, "itself": False, "days": 7})

    def test_the_last_one_in_our_time(self):
        with mock.patch.dict(os.environ, LAST="2026-12-26T18:30:00.000000Z", DAYS="1", TZ="Asia/Kabul"):
            import time
            time.tzset()
            self.addCleanup(time.tzset)
            said = mochi_backup.told()
        self.assertEqual((said["last"], said["days"]), (datetime.datetime(2026, 12, 26, 23, 0), 1))

    def test_the_switch(self):
        mochi_backup.by_itself(True)
        self.assertTrue(mochi_backup.told()["itself"])
        mochi_backup.by_itself(False)
        self.assertFalse(mochi_backup.told()["itself"])
        for trouble in ("BROKEN", "STUCK"):
            with mock.patch.dict(os.environ, {trouble: "1"}), self.assertRaises(OSError):
                mochi_backup.by_itself(True)

    def test_not_there(self):
        os.remove(os.path.join(self.bin, "deja-dup"))
        self.assertFalse(mochi_backup.told()["there"])


if __name__ == "__main__":
    unittest.main()
