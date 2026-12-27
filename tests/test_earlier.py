"""Tests for mochi-earlier on a real Btrfs disk (a file). They need root, loop devices and btrfs-progs, and are skipped without them: on a
person's PC and in most CI containers. The big test on an installed Mochi is tests/vm/repair/phase6_earlier.py.

The system on that disk is a small one: two kernels that are text files, a program, an own file. Only chroot is a pretend one."""
import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOTFS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rootfs")
TOOL = os.path.join(ROOTFS, "usr/bin/mochi-earlier")
OLD, NEW = "7.2.11-300.fc45.x86_64", "7.3.11-300.fc45.x86_64"


def sh(*argv, **more):
    return subprocess.run(argv, check=True, capture_output=True, text=True, **more).stdout


def possible():
    """Can such a disk really be made here? Only trying tells."""
    if os.geteuid() or not all(map(shutil.which, ("btrfs", "mkfs.btrfs", "losetup"))):
        return False
    with tempfile.TemporaryDirectory(dir="/var/tmp") as d:
        with open(d + "/disk", "wb") as f:
            f.truncate(200 << 20)
        os.mkdir(d + "/there")
        try:
            loop = sh("losetup", "-f", "--show", d + "/disk").strip()
        except subprocess.CalledProcessError:
            return False
        try:
            sh("mkfs.btrfs", "-q", loop)
            sh("mount", loop, d + "/there")
            sh("umount", d + "/there")
            return True
        except subprocess.CalledProcessError:
            return False
        finally:
            subprocess.run(["losetup", "-d", loop], capture_output=True)


HERE = possible()


def entry(version, more=""):
    return f"title Mochi OS ({version}) 45\nversion {version}\nlinux /vmlinuz-{version}\ninitrd /initramfs-{version}.img\noptions root=UUID=1 ro rootflags=subvol=root rhgb quiet{more}\n"


@unittest.skipUnless(HERE, "needs root, Btrfs and loop devices")
class EarlierTests(unittest.TestCase):
    def setUp(self):
        self.w = tempfile.mkdtemp(prefix="mochi-earlier-", dir="/var/tmp")
        self.addCleanup(shutil.rmtree, self.w, True)
        disk = os.path.join(self.w, "disk")
        with open(disk, "wb") as f:
            f.truncate(20 << 30)
        self.loop = sh("losetup", "-f", "--show", disk).strip()
        self.addCleanup(subprocess.run, ["losetup", "-d", self.loop])
        sh("mkfs.btrfs", "-q", self.loop)
        self.root, self.boot, self.bin = (os.path.join(self.w, n) for n in ("root", "boot", "bin"))
        for d in (self.root, self.boot, self.bin):
            os.mkdir(d)
        sh("mount", self.loop, self.root)
        for part in ("root", "home"):
            sh("btrfs", "subvolume", "create", os.path.join(self.root, part))
        sh("umount", self.root)
        self.start()
        sh("mount", "-t", "tmpfs", "boot", self.boot)
        self.addCleanup(subprocess.run, ["umount", self.boot], capture_output=True)
        for d in ("loader/entries", "grub2"):
            os.makedirs(os.path.join(self.boot, d))
        for d in ("dev", "proc", "sys", "run", "boot"):
            os.mkdir(os.path.join(self.root, d))
        self.put("usr/bin/program", "version 1")
        self.put("etc/mochi/own.conf", "as it was")
        self.kernel(OLD)
        self.write(self.boot, "loader/entries/ab-0-rescue.conf", "title rescue\nversion 0-rescue\n")
        self.tool("grub2-editenv", f'[ "$2" = list ] && cat {self.w}/env 2>/dev/null; [ "$2" = set ] && echo "$3" > {self.w}/env; exit 0')
        self.tool("chroot", f'echo "$@" >> {self.w}/calls; case "$*" in *"kernel-install add"*) echo k > {self.boot}/vmlinuz-$4; echo i > {self.boot}/initramfs-$4.img; '
                            f'printf "title made anew\\nversion $4\\n" > {self.boot}/loader/entries/ab-$4.conf;; esac')
        self.env = dict(os.environ, PATH=self.bin + ":" + os.environ["PATH"], MOCHI_EARLIER_ROOT=self.root, MOCHI_BOOT=self.boot)

    # ---- the pretend PC
    def start(self):
        """The PC starts: the part called root becomes the system."""
        sh("mount", "-o", "subvol=root", self.loop, self.root)
        self.addCleanup(subprocess.run, ["umount", self.root], capture_output=True)

    def restart(self):
        sh("umount", self.root)
        self.start()

    def tool(self, name, text):
        self.write(self.bin, name, "#!/bin/sh\n" + text + "\n")
        os.chmod(os.path.join(self.bin, name), 0o755)

    @staticmethod
    def write(*path_and_text):
        *path, text = path_and_text
        path = os.path.join(*path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)

    def put(self, path, text):
        self.write(self.root, path, text)

    def get(self, path, root=None):
        with contextlib.suppress(OSError), open(os.path.join(root or self.root, path)) as f:
            return f.read()

    def kernel(self, version, more=""):
        self.put(f"usr/lib/modules/{version}/vmlinuz", "k")
        for name in (f"vmlinuz-{version}", f"initramfs-{version}.img", f"config-{version}"):
            self.write(self.boot, name, "k")
        self.write(self.boot, f"loader/entries/ab-{version}.conf", entry(version, more))
        self.write(self.w, "env", f"saved_entry=ab-{version}\n")

    def lines(self):
        return sorted(os.listdir(os.path.join(self.boot, "loader/entries")))

    def run_tool(self, *args, good=True):
        res = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, env=self.env)
        self.assertEqual(res.returncode == 0, good, res.stdout + res.stderr)
        return res.stdout.strip() if good else res.stderr.strip()

    def states(self):
        return json.loads(self.run_tool("list", "--json"))

    # ---- what it has to do
    def test_there_and_back_again(self):
        self.assertEqual(self.states(), {"possible": True, "why": "", "on": True, "restart": False, "states": []})
        first = self.run_tool("make")
        self.put("usr/bin/program", "version 2, broken")
        self.put("usr/bin/another", "new")
        os.unlink(os.path.join(self.root, "etc/mochi/own.conf"))
        said = self.states()["states"]
        self.assertEqual([(s["name"], s["kind"], s["kernels"], s["runs"], s["says"]) for s in said], [(first, "hand", [OLD], False, "Remembered by hand")])
        self.run_tool("back", first)
        self.assertEqual(self.get("usr/bin/program"), "version 2, broken", "nothing changes under the running system")
        self.assertTrue(self.states()["restart"])
        self.assertIn("Restart the PC", self.run_tool("back", first, good=False))
        self.assertIn("Restart the PC", self.run_tool("make", good=False))
        self.restart()
        self.assertEqual((self.get("usr/bin/program"), self.get("usr/bin/another"), self.get("etc/mochi/own.conf")), ("version 1", None, "as it was"))
        self.put("usr/bin/program", "version 1, used on")               # it can be written
        said = self.states()
        self.assertEqual((said["restart"], [s["kind"] for s in said["states"]]), (False, ["back", "hand"]))
        # and back from there
        self.run_tool("back", said["states"][0]["name"])
        self.restart()
        self.assertEqual((self.get("usr/bin/program"), self.get("usr/bin/another")), ("version 2, broken", "new"))
        self.assertEqual(self.get("var/x") or "", "")

    def test_the_boot_menu_goes_along(self):
        first = self.run_tool("make")
        self.kernel(NEW, " rd.driver.blacklist=nouveau")                 # an update brought a kernel, and a driver changed the words of all lines
        self.write(self.boot, f"loader/entries/ab-{OLD}.conf", entry(OLD, " rd.driver.blacklist=nouveau"))
        self.write(self.boot, "grub2/custom.cfg", "menuentry 'open driver'\n")
        self.run_tool("back", first)
        self.assertEqual(self.lines(), ["ab-0-rescue.conf", f"ab-{OLD}.conf"], "no line for a kernel that this system doesn't have")
        self.assertEqual(self.get(f"loader/entries/ab-{OLD}.conf", self.boot), entry(OLD), "with the words that it had then")
        self.assertIsNone(self.get("grub2/custom.cfg", self.boot))
        self.assertEqual(self.get("env", self.w), f"saved_entry=ab-{OLD}\n")
        self.restart()
        present = self.states()["states"][0]["name"]
        self.run_tool("back", present)
        self.assertEqual(self.lines(), ["ab-0-rescue.conf", f"ab-{OLD}.conf", f"ab-{NEW}.conf"])
        self.assertIn("blacklist=nouveau", self.get(f"loader/entries/ab-{NEW}.conf", self.boot))
        self.assertEqual((self.get("grub2/custom.cfg", self.boot), self.get("env", self.w)), ("menuentry 'open driver'\n", f"saved_entry=ab-{NEW}\n"))
        self.assertIsNone(self.get("calls", self.w), "no kernel had to be made")

    def test_a_kernel_that_is_missing_in_boot_is_made_anew(self):
        first = self.run_tool("make")
        self.kernel(NEW)
        for name in (f"vmlinuz-{OLD}", f"initramfs-{OLD}.img", f"loader/entries/ab-{OLD}.conf"):
            os.unlink(os.path.join(self.boot, name))
        shutil.rmtree(os.path.join(self.root, "usr/lib/modules", OLD))
        self.run_tool("back", first)
        self.assertIn(f"kernel-install add {OLD} /usr/lib/modules/{OLD}/vmlinuz", self.get("calls", self.w))
        self.assertEqual(self.lines(), ["ab-0-rescue.conf", f"ab-{OLD}.conf"])
        self.assertEqual(self.get(f"loader/entries/ab-{OLD}.conf", self.boot), entry(OLD))
        # when even that fails, nothing has happened
        self.restart()
        again = self.run_tool("make")
        self.kernel(NEW)
        os.unlink(os.path.join(self.boot, f"vmlinuz-{OLD}"))
        self.tool("chroot", "echo no room >&2; exit 1")
        before = self.lines()
        self.assertIn("chroot: no room", self.run_tool("back", again, good=False))
        self.assertEqual((self.lines(), self.states()["restart"]), (before, False))
        self.restart()
        self.assertIn(NEW, os.listdir(os.path.join(self.root, "usr/lib/modules")))

    def test_by_itself_but_not_too_often(self):
        self.put("var/cache/libdnf5/updates-1/packages/big.rpm", "x" * 1000)
        self.put("etc/keep.rpm", "x")
        name = self.run_tool("make", "update")
        self.assertTrue(name.endswith("-update"))
        self.assertIn("Nothing to do", self.run_tool("make", "driver"), "half an hour hasn't passed")
        self.assertEqual(self.run_tool("make", "update", "--quiet"), "")
        self.assertTrue(self.run_tool("make").endswith("-hand"), "a person may always")
        with self.disk() as top:
            kept = os.path.join(top, "mochi-states", name)
            self.assertFalse(os.path.exists(os.path.join(kept, "var/cache/libdnf5/updates-1/packages/big.rpm")), "downloads aren't kept in the copy")
            self.assertTrue(os.path.exists(os.path.join(kept, "etc/keep.rpm")))
            self.assertIn("ro=true", sh("btrfs", "property", "get", "-ts", kept))
        self.assertTrue(os.path.exists(os.path.join(self.root, "var/cache/libdnf5/updates-1/packages/big.rpm")), "but in the system")
        self.run_tool("switch", "off")
        self.assertFalse(self.states()["on"])
        self.age()
        self.assertIn("Nothing to do", self.run_tool("make", "update"))
        self.run_tool("switch", "on")
        self.assertTrue(self.run_tool("make", "update").endswith("-update"))

    def test_only_the_newest_are_kept(self):
        for n in range(8):
            self.run_tool("make", "update")
            self.age()
        mine = self.run_tool("make")
        kinds = [s["kind"] for s in self.states()["states"]]
        self.assertEqual(sorted(kinds), ["hand"] + ["update"] * 6)
        self.run_tool("forget", mine)
        self.assertEqual([s["kind"] for s in self.states()["states"]], ["update"] * 6)
        self.assertIn("isn't there any more", self.run_tool("forget", mine, good=False))
        self.assertIn("isn't there any more", self.run_tool("back", "../../home", good=False))
        with self.disk() as top:
            self.assertEqual(len(os.listdir(os.path.join(top, "mochi-states"))), 12, "each with its words, and no words without a state")

    def test_an_update_that_waited_does_not_begin(self):
        self.put("usr/lib/sysimage/libdnf5/offline/offline-transaction-state.toml", "ready")
        os.symlink("/usr/lib/sysimage/libdnf5/offline", os.path.join(self.root, "system-update"))
        first = self.run_tool("make", "update")
        self.run_tool("back", first)
        self.restart()
        self.assertFalse(os.path.lexists(os.path.join(self.root, "system-update")))
        self.assertFalse(os.path.exists(os.path.join(self.root, "usr/lib/sysimage/libdnf5/offline")))

    def test_files_of_kernels_that_nobody_has(self):
        self.kernel(NEW)
        first = self.run_tool("make")
        shutil.rmtree(os.path.join(self.root, "usr/lib/modules", NEW))
        os.unlink(os.path.join(self.boot, f"loader/entries/ab-{NEW}.conf"))
        self.run_tool("make")
        self.assertTrue(os.path.exists(os.path.join(self.boot, f"vmlinuz-{NEW}")), "a remembered state has that kernel")
        self.run_tool("forget", first)
        left = os.listdir(self.boot)
        self.assertFalse([n for n in left if NEW in n], left)
        self.assertIn(f"vmlinuz-{OLD}", left)

    def test_a_disk_of_another_kind(self):
        os.mkdir(os.path.join(self.w, "other"))
        self.env["MOCHI_EARLIER_ROOT"] = os.path.join(self.w, "other")
        sh("mount", "-t", "tmpfs", "x", self.env["MOCHI_EARLIER_ROOT"])
        self.addCleanup(subprocess.run, ["umount", self.env["MOCHI_EARLIER_ROOT"]])
        said = self.states()
        self.assertEqual((said["possible"], said["states"]), (False, []))
        self.assertIn("This disk has tmpfs", said["why"])
        self.assertEqual(self.run_tool("make", "update", "--quiet"), "", "dnf isn't told of it")

    # ---- help
    @contextlib.contextmanager
    def disk(self):
        top = os.path.join(self.w, "top")
        os.makedirs(top, exist_ok=True)
        sh("mount", "-o", "subvolid=5", self.loop, top)
        try:
            yield top
        finally:
            sh("umount", top)

    def age(self):
        """An hour passes."""
        with self.disk() as top:
            folder = os.path.join(top, "mochi-states")
            for name in sorted(os.listdir(folder)):
                when, rest = name.split("-", 1)
                os.rename(os.path.join(folder, name), os.path.join(folder, f"{int(when) - 3600}-{rest}"))


if __name__ == "__main__":
    print("a real Btrfs disk" if HERE else "skipped: this needs root, Btrfs and loop devices")
    unittest.main()
