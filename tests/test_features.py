"""Tests for mochi-features (More Features) and mochi_care: with pretend tools that say what the real ones said.

tests/fixtures/dnf5-*.txt are real answers of dnf5 on Fedora 45. The real thing, with a real printer, is
tests/vm/repair/phase6_features.py."""

import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock
from xml.etree import ElementTree

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYDIR = os.path.join(ROOT, "rootfs/usr/share/mochi/python")
TOOL = os.path.join(ROOT, "rootfs/usr/bin/mochi-features")
FIXTURES = os.path.join(ROOT, "tests/fixtures")
sys.path.insert(0, PYDIR)
import mochi_care  # noqa: E402
import mochi_features as mf  # noqa: E402

# A pretend system: files in $W say what is installed, and what is switched on.
TOOLS = {
    "rpm": 'shift 3; for p in "$@"; do [ -e "$W/have/$p" ] && echo "$p" || echo "package $p is not installed"; done',
    "dnf5": '''case "$*" in
  *--assumeno*) cat "$FIXTURES/dnf5-assumeno.txt"; exit 1 ;;
  *install*) [ -n "$NO_NET" ] && { echo ">>> Curl error (6): Could not resolve host"; echo "Failed to download metadata"; exit 1; }
             cat "$FIXTURES/dnf5-install.txt"; for p in "$@"; do case "$p" in -*|install) ;; *) touch "$W/have/$p" ;; esac; done ;;
  *remove*) for p in "$@"; do case "$p" in -*|remove) ;; *) rm -f "$W/have/$p" ;; esac; done; echo "[1/1] Removing cups-1:2.4   100% | " ;;
esac''',
    "systemctl": '''case "$1" in
  enable|disable) for u in "$@"; do case "$u" in *.*) [ "$1" = enable ] && touch "$W/on/$u" || rm -f "$W/on/$u" ;; esac; done ;;
  show) for u; do :; done
        if [ -e "$W/unknown/$u" ]; then echo LoadState=not-found; echo ActiveState=inactive
        else echo LoadState=loaded; [ -e "$W/on/$u" ] && echo ActiveState=active || echo ActiveState=inactive; fi
        [ -z "$LAST" ] || { echo "Result=$LAST"; echo "ExecMainExitTimestamp=@1766800000"; } ;;
esac''',
    # The unit runs on its own: whoever started it doesn't wait.
    "systemd-run": '''while [ "${1#--}" != "$1" ]; do [ "$1" = --wait ] && wait=1; shift; done
[ -n "$wait" ] && exec "$@"
"$@" > /dev/null 2>&1 &''',
    "flatpak": 'case "$*" in install*) mkdir -p "$MOCHI_FLATPAKS/$(for a; do :; done; echo "$a")" ;; uninstall*app) rm -rf "$MOCHI_FLATPAKS"/* ;; esac',
    "firewall-cmd": 'case "$1" in --list-services) echo mdns ssh something-else ;; --list-ports) echo 53317/tcp 53317/udp 9/tcp ;; esac',
    "firewall-offline-cmd": "",
    "coredumpctl": '[ -n "$CRASHED" ] || { echo "No coredumps found." >&2; exit 1; }; echo "$CRASHED"',
    "fwupdmgr": '[ -z "$FIRMWARE" ] && { echo "{}"; exit 2; }; echo "$FIRMWARE"',
}


class Pretend(unittest.TestCase):
    def setUp(self):
        self.w = tempfile.mkdtemp(prefix="mochi-features-")
        self.addCleanup(lambda: shutil.rmtree(self.w, ignore_errors=True))
        bin_ = os.path.join(self.w, "bin")
        for d in ("bin", "have", "on", "unknown", "flatpaks"):
            os.mkdir(os.path.join(self.w, d))
        for name, does in TOOLS.items():
            path = os.path.join(bin_, name)
            with open(path, "w", encoding="utf-8") as fh:
                fh.write(f'#!/bin/bash\necho "{name} $*" >> "$W/log"\n{does}\n')
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
        self.env = {"W": self.w, "FIXTURES": FIXTURES, "PATH": bin_ + ":" + os.environ["PATH"], "MOCHI_PYTHON": PYDIR, "MOCHI_FEATURES_TEST": "1",
                    "MOCHI_FEATURES_STATE": os.path.join(self.w, "run/state.json"), "MOCHI_FEATURES_ADDED": os.path.join(self.w, "lib/added.json"),
                    "MOCHI_FEATURES_LOG": os.path.join(self.w, "log.txt"), "MOCHI_FLATPAKS": os.path.join(self.w, "flatpaks")}
        old = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)
        self.addCleanup(lambda: [os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v) for k, v in old.items()])
        mf.STATE, mf.ADDED, mf.FLATPAKS = (self.env[k] for k in ("MOCHI_FEATURES_STATE", "MOCHI_FEATURES_ADDED", "MOCHI_FLATPAKS"))

    def tool(self, *args, **env):
        return subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, timeout=30, env=dict(os.environ, **env))

    def log(self):
        with open(os.path.join(self.w, "log"), encoding="utf-8") as fh:
            return fh.read()

    def on(self):
        return set(os.listdir(os.path.join(self.w, "on")))

    def have(self):
        return set(os.listdir(os.path.join(self.w, "have")))


class Features(Pretend):
    def test_the_list_makes_sense(self):
        import mochi_icons
        for name, f in mf.FEATURES.items():
            self.assertTrue("packages" in f or "flatpak" in f, name)
            self.assertIn(f.get("needs", name), mf.FEATURES)
            picture = os.path.join(ROOT, "rootfs/usr/share/mochi/icons/hicolor/scalable/actions", mochi_icons.symbol(f["symbol"]) + ".svg")
            self.assertTrue(os.path.exists(picture), picture)

    def test_real_numbers(self):
        with open(os.path.join(FIXTURES, "dnf5-assumeno.txt"), encoding="utf-8") as fh:
            self.assertEqual(mf.sizes(fh.read()), {"download": "11 MB", "disk": "38 MB", "need": 49 * 1024 ** 2, "packages": 16})
        self.assertEqual(json.loads(self.tool("size", "scanning", "--json").stdout)["packages"], 16)
        self.assertEqual(self.tool("size", "scanning").stdout, "16 packages, 11 MB to download, 38 MB on the disk.\n")
        with self.assertRaisesRegex(mf.FeatureError, "Is the internet there"):
            mf.sizes(">>> Curl error (6): Could not resolve host: mirrors.fedoraproject.org\nFailed to download metadata")

    def test_the_base_system_counts_once(self):
        with mock.patch.dict(mf.FEATURES["localsend"], base=(200, 1700)):
            self.assertEqual({k: mf.cost("localsend")[k] for k in ("download", "disk", "need", "base")},
                             {"download": "About 223 MB", "disk": "1.8 GB", "need": 1981 * 10**6, "base": True})
            os.makedirs(os.path.join(self.w, "runtime", mf.FEATURES["localsend"]["runtime"]))
            self.assertEqual((mf.cost("localsend")["disk"], mf.about("localsend")), ("58 MB", (23, 58)))
            for others, back in ((["org.localsend.localsend_app"], "1.8 GB"), (["org.localsend.localsend_app", "org.other.App"], "58 MB")):
                for app in others:
                    os.makedirs(os.path.join(mf.FLATPAKS, app), exist_ok=True)
                self.assertEqual(mf.cost("localsend", "remove")["disk"], back, "the base system goes with the last app that uses it")

    def test_who_is_asked_for_a_password(self):
        """Only the question for a size goes without one. (pkexec takes the first action that fits the program and its first word.)"""
        tree = ElementTree.parse(os.path.join(ROOT, "rootfs/usr/share/polkit-1/actions/org.mochi.features.policy"))
        rules = {}
        for action in tree.iter("action"):
            notes = {a.get("key").rsplit(".", 1)[1]: a.text for a in action.iter("annotate")}
            self.assertEqual(notes["path"], mf.TOOL)
            rules[notes["argv1"]] = [action.find("defaults/" + who).text for who in ("allow_any", "allow_inactive", "allow_active")]
        self.assertEqual(rules, {"size": ["auth_admin", "auth_admin", "yes"], **{w: ["auth_admin"] * 3 for w in ("install", "remove", "switch")}})

    def test_install_and_remove(self):
        res = self.tool("install", "printing", "--wait")
        self.assertEqual((res.returncode, res.stdout), (0, "Done.\n"), res.stderr)
        self.assertEqual(mf.installed(), {"printing"})
        self.assertIn("cups.socket", self.on())
        now = mf.going_on()
        self.assertEqual((now["feature"], now["done"], now["error"], now["part"]), ("printing", True, None, 1))
        self.assertEqual(self.tool("remove", "printing", "--wait").returncode, 0)
        self.assertEqual((mf.installed(), self.on(), self.have()), (set(), set(), set()))

    def test_what_was_there_before_stays(self):
        open(os.path.join(self.w, "have/nss-mdns"), "w").close()
        self.tool("install", "printing", "--wait")
        self.assertNotIn("install cups cups-browsed cups-filters ipp-usb nss-mdns", self.log())
        self.tool("remove", "printing", "--wait")
        self.assertEqual(self.have(), {"nss-mdns"}, "Mochi came with it, or somebody installed it")

    def test_older_printers_bring_printing_and_go_with_it(self):
        self.tool("install", "old-printers", "--wait")
        self.assertEqual(mf.installed(), {"printing", "old-printers"})
        self.assertIn("cups.service", self.on())
        self.tool("remove", "old-printers", "--wait")
        self.assertEqual(mf.installed(), {"printing"}, "only the drivers go")
        self.tool("install", "old-printers", "--wait")
        self.tool("remove", "printing", "--wait")
        self.assertEqual(mf.installed(), set())

    def test_from_flathub(self):
        open(os.path.join(self.w, "on/firewalld.service"), "w").close()
        self.assertEqual(self.tool("install", "localsend", "--wait").returncode, 0)
        self.assertEqual(mf.installed(), {"localsend"})
        self.assertIn("flatpak remote-add --system --if-not-exists flathub /usr/lib/fedora-third-party/conf.d/fedora-flathub.flatpakrepo", self.log())
        for word in ("--add-port=53317/tcp", "--permanent --add-port=53317/udp"):
            self.assertIn("firewall-cmd " + word, self.log())
        self.tool("remove", "localsend", "--wait")
        self.assertEqual(mf.installed(), set())
        self.assertIn("firewall-cmd --permanent --remove-port=53317/udp", self.log(), "the door is closed again")

    def test_without_internet(self):
        res = self.tool("install", "scanning", "--wait", NO_NET="1")
        self.assertEqual((res.returncode, res.stdout), (1, "Couldn't fetch it. Is the internet there?\n"))
        self.assertEqual(mf.installed(), set())

    def test_nothing_but_the_list(self):
        self.assertEqual(self.tool("install", "telnet-server").returncode, 2)
        self.assertEqual(self.tool("switch", "sshd", "on").returncode, 2)
        self.assertFalse(os.path.exists(os.path.join(self.w, "log")), "nothing was even asked")

    def test_only_root_may(self):
        if os.geteuid() == 0:
            res = subprocess.run(["setpriv", "--reuid=65534", "--clear-groups", sys.executable, TOOL, "install", "printing"], capture_output=True, text=True,
                                 env={k: v for k, v in os.environ.items() if k != "MOCHI_FEATURES_TEST"})
        else:
            res = self.tool("install", "printing", MOCHI_FEATURES_TEST="")
        self.assertEqual(res.returncode, 1)
        self.assertIn("run it with sudo", res.stderr)

    def test_one_after_the_other(self):
        os.makedirs(os.path.dirname(mf.STATE))
        state = {"feature": "backup", "doing": "install", "pid": os.getpid(), "says": "x", "part": .2, "done": False, "error": None}
        with open(mf.STATE, "w", encoding="utf-8") as fh:
            json.dump(state, fh)
        res = self.tool("install", "scanning")
        self.assertIn("Backup is still being installed", res.stderr)
        with open(mf.STATE, "w", encoding="utf-8") as fh:
            json.dump(dict(state, pid=999999999), fh)
        self.assertEqual(mf.going_on()["error"], "It was interrupted. Try again.")
        self.assertEqual(self.tool("install", "scanning").returncode, 0, "after a power cut it can be started again")
        end = time.time() + 10
        while time.time() < end and not (mf.going_on().get("done") and mf.installed()):
            time.sleep(.1)
        self.assertEqual(mf.installed(), {"scanning"})

    def test_names_that_are_cut_off(self):
        """dnf5's columns are narrow: a long name loses its end, and there is one space less."""
        step = self.module().STEP.match("[ 9/98] Installing adobe-mappings-cmap- 100% | 158.2 MiB/s |  14.6 MiB |  00m00s")
        self.assertEqual(step.groups(), ("9", "98", "Installing adobe-mappings-cmap-"))

    def module(self):
        import importlib.machinery
        import importlib.util
        spec = importlib.util.spec_from_loader("features_tool", importlib.machinery.SourceFileLoader("features_tool", TOOL))
        tool = importlib.util.module_from_spec(spec)
        sys.dont_write_bytecode = True
        spec.loader.exec_module(tool)
        return tool

    def test_the_bar_goes_up(self):
        seen = []
        tool = self.module()
        tool.write = lambda path, what: seen.append((what.get("says"), what.get("part")))
        job = tool.Work("scanning", "install")
        job.run(["dnf5", "--assumeyes", "install", "simple-scan"])
        job.log.close()
        self.assertEqual(seen[1:], [("Downloading 1 of 1", .5), ("Downloading 1 of 1", .5), ("Verify package files", .667), ("Prepare transaction", .833),
                                    ("Installing hunspell-fa", 1.0)])


class Care(Pretend):
    def test_switches(self):
        self.assertIs(mochi_care.is_on("firewall"), False)
        self.assertEqual(self.tool("switch", "firewall", "on").returncode, 0)
        self.assertIs(mochi_care.is_on("firewall"), True)
        self.tool("switch", "firewall", "off")
        self.assertIs(mochi_care.is_on("firewall"), False)
        open(os.path.join(self.w, "unknown/dnf5-automatic.timer"), "w").close()
        self.assertIsNone(mochi_care.is_on("updates"))

    def test_doors_in_plain_words(self):
        self.assertIsNone(mochi_care.doors(), "it is off")
        open(os.path.join(self.w, "on/firewalld.service"), "w").close()
        self.assertEqual(mochi_care.doors(), ["finding it by its name", "remote login (SSH)", "something-else", "LocalSend", "9/tcp"])

    def test_last_update(self):
        self.assertIsNone(mochi_care.last_update())
        os.environ["LAST"] = "exit-code"
        self.addCleanup(lambda: os.environ.pop("LAST", None))
        when, well = mochi_care.last_update()
        self.assertEqual((int(when.timestamp()), well), (1766800000, False))

    def test_crashes(self):
        self.assertEqual(mochi_care.crashes(), [])
        os.environ["CRASHED"] = json.dumps([{"time": 1766800000000000, "pid": 5, "sig": 11, "corefile": "present", "exe": "/usr/bin/showtime"}])
        self.addCleanup(lambda: os.environ.pop("CRASHED", None))
        found = mochi_care.crashes()
        self.assertEqual((found[0]["exe"], found[0]["why"], int(found[0]["when"].timestamp())), ("/usr/bin/showtime", "SIGSEGV", 1766800000))

    def test_firmware(self):
        self.assertEqual(mochi_care.firmware(), {"devices": [], "error": None})
        os.environ["FIRMWARE"] = json.dumps({"Devices": [{"Name": "SSD", "Version": "1", "Releases": [{"Version": "3"}, {"Version": "2"}]}, {"Name": "Fan", "Version": "1"}]})
        self.addCleanup(lambda: os.environ.pop("FIRMWARE", None))
        self.assertEqual(mochi_care.firmware()["devices"], [{"name": "SSD", "version": "1", "new": "3"}])


if __name__ == "__main__":
    unittest.main()
