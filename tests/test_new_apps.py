"""An app that is installed while the desktop runs: is it noticed? Also when its entry is in a folder below, as Wine's are. (Real GIO, real files.)"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

MODULES = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rootfs/usr/share/mochi/python")
# In a process of its own, because GIO asks only once where the entries are.
PROGRAM = """
import json, os, shutil, sys, time
sys.path.insert(0, %r)
import mochi_apps
from gi.repository import GLib
top = os.path.join(os.environ["XDG_DATA_HOME"], "applications")
loop, seen = GLib.MainLoop(), []

def entry(path, name):
    path = os.path.join(top, path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(f"[Desktop Entry]\\nType=Application\\nName={name}\\nExec=env true\\n")

def then(ms, do):
    GLib.timeout_add(ms, lambda: do() and False)
if "home" in sys.argv:
    os.makedirs(top)
watch = mochi_apps.Watch(lambda: seen.append(sorted(a["name"] for a in mochi_apps.installed())))
mochi_apps.installed()
then(100, lambda: entry("chess.desktop", "Chess"))
then(1200, lambda: entry("wine/Programs/7-Zip/7-Zip File Manager.desktop", "7-Zip File Manager"))
then(3200, lambda: entry("wine/Programs/PuTTY/PuTTY.desktop", "PuTTY"))
then(5200, lambda: shutil.rmtree(os.path.join(top, "wine")))
then(1100, lambda: seen.append("1"))
then(3100, lambda: seen.append("2"))
then(5100, lambda: seen.append("3"))
then(7300, loop.quit)
loop.run()
print(json.dumps({"seen": seen, "left": os.listdir(top), "ears": len(watch.ears), "at rest": len(seen)}))
""" % MODULES


class NewAppsTests(unittest.TestCase):
    def play(self, *args):
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(d + "/bin")
            for name in ("wine",):
                with open(os.path.join(d, "bin", name), "w") as f:
                    f.write("#!/bin/sh\n")
                os.chmod(f.name, 0o755)
            env = dict(os.environ, XDG_DATA_HOME=d + "/data", XDG_DATA_DIRS=d + "/none", XDG_CONFIG_HOME=d + "/config", PATH=d + "/bin:/usr/bin:/bin")
            res = subprocess.run([sys.executable, "-W", "ignore", "-c", PROGRAM, *args], capture_output=True, text=True, env=env, timeout=60)
            self.assertEqual(res.returncode, 0, res.stderr)
            return json.loads(res.stdout)

    def test_noticed(self):
        for start in (("home",), ()):                            # with the folder, and in a home where nobody has made it yet
            said = self.play(*start)
            seen = said["seen"]
            at = [seen.index(mark) for mark in "123"]
            self.assertEqual(seen[at[0] - 1], ["Chess"], (start, seen))
            self.assertEqual(seen[at[1] - 1], ["7-Zip File Manager", "Chess"], (start, seen))
            self.assertEqual(seen[at[2] - 1], ["7-Zip File Manager", "Chess", "PuTTY"], (start, seen))
            self.assertEqual(seen[-1], ["Chess"], (start, seen))
            self.assertEqual((said["left"], said["ears"]), (["chess.desktop"], 0), "no traces")
            self.assertLess(said["at rest"], 30, "it comes to rest")


if __name__ == "__main__":
    unittest.main()
