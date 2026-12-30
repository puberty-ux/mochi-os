"""Who may do what as root: Mochi's polkit actions, looked at as pkexec looks at them."""
import glob
import os
import re
import subprocess
import unittest
from xml.etree import ElementTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ACTIONS = os.path.join(ROOT, "rootfs/usr/share/polkit-1/actions")
# What the person at the PC may do without a password. Whoever adds one has to add it here, too, and to think twice.
FREE = {"org.mochi.features.size", "org.mochi.drivers.size", "org.mochi.earlier.list", "org.mochi.earlier.make", "org.mochi.share.door",
        # As Fedora does it with its own updates (org.freedesktop.packagekit.system-update). Nobody can choose anything with these two: the helper takes no other word,
        # fetches this one package from the source in /etc, never an older one, and only with Mochi's signature (tests/test_update.py).
        "org.mochi.update.install", "org.mochi.update.repair"}


def actions():
    for file in glob.glob(os.path.join(ACTIONS, "org.mochi.*.policy")):
        for a in ElementTree.parse(file).getroot().iter("action"):
            notes = {n.get("key").rsplit(".", 1)[1]: n.text for n in a.iter("annotate")}
            yield a.get("id"), notes.get("path"), notes.get("argv1"), {d.tag: d.text for d in a.find("defaults")}


class PermissionTests(unittest.TestCase):
    def test_no_password_only_for_these(self):
        self.assertEqual({name for name, _p, _a, may in actions() if may["allow_active"] == "yes"}, FREE)
        for name, _path, _verb, may in actions():
            self.assertTrue(may["allow_any"].startswith("auth_admin") and may["allow_inactive"].startswith("auth_admin"), name)

    def test_only_one_fits(self):
        """pkexec takes the first action with the program's path whose argv1 fits or is missing, and the order is chance. In the virtual PC "Remember it"
        asked for a password because another action, without argv1, was found first."""
        by_path = {}
        for name, path, verb, _may in actions():
            by_path.setdefault(path, []).append((verb, name))
        for path, them in by_path.items():
            if len(them) > 1:
                verbs = [v for v, _n in them]
                self.assertTrue(all(verbs) and len(set(verbs)) == len(verbs), (path, them))
            self.assertTrue(os.path.exists(os.path.join(ROOT, "rootfs", path.lstrip("/"))), path)

    def test_every_command_has_one(self):
        """What Mochi's own windows ask pkexec for."""
        here = {(path, verb) for _n, path, verb, _m in actions()}
        for module, tool in (("mochi_drivers.py", "/usr/bin/mochi-drivers"), ("mochi_earlier.py", "/usr/bin/mochi-earlier"), ("mochi_features.py", "/usr/bin/mochi-features")):
            used = set()
            for file in [os.path.join(ROOT, "rootfs/usr/share/mochi/python", module), *glob.glob(os.path.join(ROOT, "rootfs/usr/share/mochi/python/mochisettings/*.py")),
                         os.path.join(ROOT, "rootfs/usr/bin/mochi-ai-panel"), os.path.join(ROOT, "rootfs/usr/bin/mochi-welcome")]:
                with open(file, encoding="utf-8") as f:
                    text = f.read()
                stem = module.removesuffix(".py")
                used |= set(re.findall(rf"(?:\b{stem}\.)as_root,?\(?\s*\"(\w+)\"", text))
                if file.endswith(module):
                    used |= set(re.findall(r"\bas_root\(\"(\w+)\"", text))
                if stem == "mochi_earlier" and file.endswith("care.py"):
                    used |= set(re.findall(r"self\.do\(\"(\w+)\"", text))
            self.assertTrue(used, f"{module}: found nothing, is this test still right?")
            self.assertEqual({v for v in used if (tool, v) not in here}, set(), module)

    def test_the_update_takes_two_words(self):
        """Whatever else it is asked for, it does nothing."""
        helper = "usr/libexec/mochi/mochi-update-helper"
        self.assertEqual({verb for _n, path, verb, _m in actions() if path == "/" + helper}, {"install", "repair"})
        for words in ([], ["remove"], ["install", "bash"], ["repair", "--repo=mine"], ["-y"], ["install; id"]):
            res = subprocess.run(["bash", os.path.join(ROOT, "rootfs", helper), *words], capture_output=True, text=True)
            self.assertEqual((res.returncode, res.stdout, res.stderr), (2, "", "mochi-update-helper: install or repair\n"), words)


if __name__ == "__main__":
    unittest.main()
