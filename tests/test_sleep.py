#!/usr/bin/python3
"""The screen is locked before the PC sleeps: mochi_power.Guard with a pretend logind (python3-dbusmock). In a file of its own: it runs a main loop, and GLib
ends a program whose connection to the system's bus is gone, also one of an earlier test. (With the real thing: tests/vm/repair/phase7_sleep.py.)"""
import os
import sys
import threading
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("MOCHI_PYDIR", os.path.join(HERE, "../rootfs/usr/share/mochi/python")))
try:
    import dbus
    import dbusmock
    HAVE_DBUSMOCK = True
except ImportError:
    HAVE_DBUSMOCK = False
from gi.repository import GLib  # noqa: E402


@unittest.skipUnless(HAVE_DBUSMOCK, "python3-dbusmock is not installed")
class SleepTests(dbusmock.DBusTestCase if HAVE_DBUSMOCK else unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.start_system_bus()
        import mochi_power
        cls.mp = mochi_power

    def setUp(self):
        self.proc, self.login = self.spawn_server_template("logind", {})
        self.addCleanup(lambda: (self.proc.terminate(), self.proc.wait()))

    def test_locked_before_it_sleeps(self):
        """logind waits until the lock is given back, and Mochi gives it back when the screen is locked; after waking up it takes another one."""
        login = dbus.Interface(self.login, dbusmock.MOCK_IFACE)
        login.AddMethod("org.freedesktop.login1.Manager", "Inhibit", "ssss", "h",
                        "import os\nr, w = os.pipe()\nself.ends = getattr(self, 'ends', []) + [r]\nret = dbus.types.UnixFd(w)\nos.close(w)")
        story, busy = [], threading.Event()
        loop = GLib.MainContext.default()

        def before():
            story.append(("locking", os.fstat(held).st_mode > 0))
            busy.wait(5)
        self.mp._bus().set_exit_on_close(False)              # GLib ends whoever loses the system's bus, and this test's one goes with the test
        guard = self.mp.Guard(before, lambda: story.append("awake"))
        held = guard.lock
        self.assertIsNotNone(held)
        self.assertEqual([[str(a) for a in args] for _w, args in login.GetMethodCalls("Inhibit")], [["sleep", "Mochi", "The screen is locked first", "delay"]])

        def until(true):
            end = time.time() + 5
            while not true() and time.time() < end:
                loop.iteration(False)
                time.sleep(.01)
            self.assertTrue(true(), story)
        login.EmitSignal("org.freedesktop.login1.Manager", "PrepareForSleep", "b", [True])
        until(lambda: story)
        self.assertEqual(story, [("locking", True)], "while it locks, the PC is held")
        os.fstat(held)
        busy.set()
        until(lambda: not os.path.exists(f"/proc/self/fd/{held}"))
        login.EmitSignal("org.freedesktop.login1.Manager", "PrepareForSleep", "b", [False])
        until(lambda: story[-1] == "awake")
        self.assertIsNotNone(guard.lock, "ready for the next time")
        self.assertEqual(len(login.GetMethodCalls("Inhibit")), 2)
        guard.end()
        self.assertIsNone(guard.lock)

    def test_without_logind(self):
        """Then it sleeps without waiting; nothing else breaks."""
        self.proc.terminate()
        self.proc.wait()
        guard = self.mp.Guard(lambda: None)
        self.assertIsNone(guard.lock)
        guard.end()


if __name__ == "__main__":
    unittest.main()
