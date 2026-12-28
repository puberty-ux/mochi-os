#!/usr/bin/python3
"""When nobody is at the PC: hypridle's file, and who starts it. (That the screen really goes dark, and that a film keeps it on: tests/vm/repair/phase7_sleep.py.)"""
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.environ.get("MOCHI_PYDIR", os.path.join(HERE, "../rootfs/usr/share/mochi/python")))
import mochi_idle  # noqa: E402
import mochi_prefs  # noqa: E402


def prefs(**changes):
    return dict(mochi_prefs.DEFAULTS, **changes)


class Words(unittest.TestCase):
    def test_minutes(self):
        self.assertEqual([mochi_idle.words(m) for m in (0, 1, 5, 60, 90, 120)], ["Never", "1 minute", "5 minutes", "1 hour", "90 minutes", "2 hours"])

    def test_a_time_of_ones_own_can_be_seen(self):
        self.assertEqual([m for m, _w in mochi_idle.choices("sleep_after", 30)], list(mochi_idle.MINUTES["sleep_after"]))
        self.assertIn((45, "45 minutes"), mochi_idle.choices("sleep_after", 45))


class File(unittest.TestCase):
    def test_mochis_own_is_never(self):
        self.assertEqual(mochi_idle.text(prefs()), "")

    def test_the_screen(self):
        said = mochi_idle.text(prefs(screen_off=10))
        self.assertIn("timeout = 600\n    on-timeout = mochi-lock --wait; hyprctl dispatch 'hl.dsp.dpms({ action = \"disable\" })'\n    on-resume = hyprctl dispatch 'hl.dsp.dpms({ action = \"enable\" })'", said)
        self.assertNotIn("suspend", said)
        self.assertEqual(said.count("{\n"), said.count("\n}"))

    def test_without_a_password(self):
        for said in (mochi_idle.text(prefs(screen_off=10, ask_again=False)), mochi_idle.text(prefs(screen_off=10), live=True)):
            self.assertNotIn("mochi-lock", said)
            self.assertIn("disable", said)

    def test_sleeping_too(self):
        said = mochi_idle.text(prefs(screen_off=5, sleep_after=30))
        self.assertEqual(said.count("listener {"), 2)
        self.assertIn("timeout = 1800\n    on-timeout = systemctl suspend\n}", said)
        self.assertIn("after_sleep_cmd", said)

    def test_the_safe_session_leaves_the_screen_alone(self):
        self.assertEqual(mochi_idle.text(prefs(screen_off=5), full=False), "")
        self.assertNotIn("hyprctl", mochi_idle.text(prefs(screen_off=5, sleep_after=30), full=False))

    def test_only_minutes_that_make_sense_are_kept(self):
        for bad in (-1, 241, "5", True, 2.5):
            self.assertEqual(mochi_prefs.clean({"version": mochi_prefs.VERSION, "screen_off": bad})["screen_off"], 0, bad)
        self.assertEqual(mochi_prefs.clean({"version": mochi_prefs.VERSION, "screen_off": 15})["screen_off"], 15)


class Service(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp()
        tools = os.path.join(self.home, "bin")
        os.makedirs(tools)
        self.log = os.path.join(self.home, "log")
        tool = os.path.join(tools, "systemctl")
        with open(tool, "w") as fh:
            fh.write(f'#!/bin/sh\necho "$*" >> {self.log}\nexit ${{FAILS:-0}}\n')
        os.chmod(tool, 0o755 | stat.S_IXUSR)
        patch = mock.patch.dict(os.environ, XDG_CONFIG_HOME=os.path.join(self.home, "config"), PATH=tools + ":" + os.environ["PATH"])
        patch.start()
        self.addCleanup(patch.stop)

    def said(self):
        with open(self.log) as fh:
            return fh.read().splitlines()

    def test_on_and_off(self):
        self.assertTrue(mochi_idle.apply(mochi_idle.text(prefs(sleep_after=30))))
        with open(mochi_idle.config()) as fh:
            self.assertIn("timeout = 1800", fh.read())
        self.assertFalse(mochi_idle.apply(""))
        self.assertFalse(os.path.exists(mochi_idle.config()))
        self.assertEqual(self.said(), ["--user restart mochi-idle.service", "--user stop mochi-idle.service"])

    def test_it_says_when_it_does_not_start(self):
        with mock.patch.dict(os.environ, FAILS="1"), self.assertRaises(RuntimeError):
            mochi_idle.apply(mochi_idle.text(prefs(sleep_after=30)))


@unittest.skipUnless(os.environ.get("WAYLAND_DISPLAY") and not subprocess.run(["sh", "-c", "command -v hypridle"], capture_output=True).returncode, "needs a desktop and hypridle")
class Real(unittest.TestCase):
    """hypridle itself reads the file, on a real (empty) desktop."""

    def test_it_understands_every_line(self):
        for more in ({}, {"sleep_after": 1}, {"sleep_after": 1, "ask_again": False}):
            path = os.path.join(tempfile.mkdtemp(), "idle.conf")
            with open(path, "w") as fh:
                fh.write(mochi_idle.text(prefs(screen_off=1, **more)))
            run = subprocess.Popen(["hypridle", "--verbose", "--config", path], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
            time.sleep(1.5)
            run.terminate()                      # (without a system bus it has gone by itself)
            said = run.communicate(timeout=10)[0]
            self.assertNotRegex(said.lower(), r"config error|failed to parse|invalid|unknown", said)
            self.assertIn("wayland done", said, "it has read everything and is ready")
            self.assertIn("on-timeout: mochi-lock --wait; " if more.get("ask_again", True) else "on-timeout: hyprctl", said)
            self.assertIn("hyprctl dispatch 'hl.dsp.dpms({ action = \"disable\" })'\n", said, "to the last bracket")
            self.assertIn(f"found {1 + bool(more)} rules", said)


if __name__ == "__main__":
    unittest.main()
