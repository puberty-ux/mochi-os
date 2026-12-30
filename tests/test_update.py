#!/usr/bin/env python3
"""New versions of Mochi itself: from the package and its signature to the message on the desktop. Nothing here needs the internet or Mochi's real key.

Needs rpm-build, rpm-sign, createrepo_c, gnupg2, dnf5, systemd and dconf for the second half (root in a Fedora container, as in tests/run-checks.sh)."""
import contextlib
import glob
import http.server
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "rootfs/usr/share/mochi/python"))
sys.dont_write_bytecode = True
import mochi_update as update  # noqa: E402

NEWS = [{"version": "0.5.2", "day": "2027-01-09", "news": ["Quicker <b>dock</b>", "Three mistakes repaired"]}, {"version": "0.5.1", "day": "2027-01-03", "news": ["A smaller launcher"]},
        {"version": "0.5", "day": "2026-12-30", "news": ["The first"]}]


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(path, mode)
    return path


def read(path):
    with open(path, encoding="utf-8") as fh:
        return fh.read()


class Source(http.server.BaseHTTPRequestHandler):
    said, code, asked = b"", 200, []

    def do_GET(self):  # noqa: N802
        Source.asked.append(self.path)
        self.send_response(Source.code)
        self.end_headers()
        with contextlib.suppress(OSError):
            self.wfile.write(Source.said)

    def log_message(self, *_):
        pass


class Look(unittest.TestCase):
    """mochi_update.py and mochi-update, with a small update source of our own."""

    @classmethod
    def setUpClass(cls):
        cls.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Source)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.address = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir)
        Source.said, Source.code, Source.asked = json.dumps(NEWS).encode(), 200, []
        real = read(os.path.join(ROOT, "rootfs/etc/yum.repos.d/mochi.repo"))
        base = next(line for line in real.splitlines() if line.startswith("baseurl="))
        self.repo = write(f"{self.dir}/mochi.repo", real.replace(base, f"baseurl={self.address}/$releasever/"))
        self.version = write(f"{self.dir}/version", "0.5\n")
        self.cmdline = write(f"{self.dir}/cmdline", "root=UUID=1 ro quiet\n")
        update.REPO, update.HERE, update.CMDLINE = self.repo, self.version, self.cmdline

    def test_which_is_newer(self):
        right = ["0.4", "0.5-test9", "0.5-rc1", "0.5~rc2", "0.5", "0.5.1", "0.5.2", "0.5.10", "0.6-rc1", "0.6", "0.10", "1.0"]
        for a, b in zip(right, right[1:]):
            if (a, b) != ("0.5-test9", "0.5-rc1"):          # (that both are before 0.5 is all that counts)
                self.assertLess(update.order(a), update.order(b), (a, b))
        self.assertLess(update.order("0.5-test9"), update.order("0.5"))

    def test_only_what_is_newer_is_told(self):
        said = update.look()
        self.assertEqual((said["here"], said["newest"], said["newer"]), ("0.5", "0.5.2", True))
        self.assertEqual([v["version"] for v in said["news"]], ["0.5.2", "0.5.1"])
        self.assertRegex(Source.asked[0], r"^/\d+/news\.json$", "the same address as dnf's")
        write(self.version, "0.5.2\n")
        said = update.look()
        self.assertEqual((said["newer"], said["newest"], said["news"]), (False, "0.5.2", []))
        write(self.version, "0.6-rc1\n")                    # somebody who tries out the next one isn't sent back
        self.assertFalse(update.look()["newer"])

    def test_trouble_has_words(self):
        Source.code = 404
        with self.assertRaisesRegex(update.Trouble, "answers with an error .404."):
            update.look()
        Source.code = 200
        for nonsense in (b"<html>hello</html>", b"[]x", b'{"version": 1}', b'[{"news": "x"}]', b"\xff\xfe"):
            Source.said = nonsense
            with self.assertRaisesRegex(update.Trouble, "makes no sense", msg=nonsense):
                update.look()
        write(self.repo, read(self.repo).replace(self.address, "http://127.0.0.1:9"))
        with self.assertRaisesRegex(update.Trouble, "no internet"):
            update.look()
        write(self.repo, read(self.repo).replace("enabled=1", "enabled=0"))
        with self.assertRaisesRegex(update.Trouble, "switched off"):
            update.look()
        os.unlink(self.repo)
        with self.assertRaisesRegex(update.Trouble, "missing"):
            update.look()

    def test_nobody_fills_the_window_with_it(self):
        Source.said = json.dumps([{"version": "9" * 500, "day": "x" * 99, "news": ["y" * 500] * 30}] * 10).encode()
        said = update.look()
        self.assertLessEqual(len(said["news"]), 6)
        self.assertTrue(all(len(v["version"]) <= 20 and len(v["news"]) <= 12 and all(len(n) <= 300 for n in v["news"]) for v in said["news"]))
        Source.said = b" " * 30_000_000                     # nobody reads thirty megabytes of news
        with self.assertRaises(update.Trouble):
            update.look()

    def tool(self, *args, **env):
        fakes = f"{self.dir}/fakes"
        write(f"{fakes}/notify-send", f'#!/bin/sh\nprintf "%s|" "$@" >> {self.dir}/told; echo >> {self.dir}/told; echo "$ANSWER"\n', 0o755)
        write(f"{fakes}/mochi-settings", f'#!/bin/sh\necho "$@" > {self.dir}/opened\n', 0o755)
        write(f"{fakes}/systemd-run", f'#!/bin/sh\necho "$@" > {self.dir}/unit\n[ "$UNIT" ] || exit 1\nwhile [ "$1" != -- ]; do shift; done; shift; "$@" &\n', 0o755)
        write(f"{fakes}/pkexec", f'#!/bin/sh\necho "$@" >> {self.dir}/root\n[ "$REFUSE" ] && {{ echo "Error executing command as another user: Not authorized" >&2; exit 127; }}\n'
                                 f'[ "$BROKEN" ] && {{ echo " Mochi OS 100% | 5.1 MiB/s | 2.1 KiB | 00m00s"; echo "$BROKEN" >&2; exit 1; }}\necho 0.5.2 > {self.version}\n', 0o755)
        return subprocess.run([sys.executable, os.path.join(ROOT, "rootfs/usr/bin/mochi-update"), *args], capture_output=True, text=True, timeout=60, env={
            **os.environ, "PATH": f"{fakes}:{os.environ['PATH']}", "MOCHI_PYDIR": os.path.join(ROOT, "rootfs/usr/share/mochi/python"), "MOCHI_UPDATE_REPO": self.repo,
            "MOCHI_VERSION_FILE": self.version, "MOCHI_CMDLINE": self.cmdline, "XDG_STATE_HOME": f"{self.dir}/state", "HOME": self.dir, **env})

    def test_the_message_comes_once_for_each_version(self):
        for _ in range(3):
            self.assertEqual(self.tool("tell").returncode, 0)
        self.assertEqual(read(f"{self.dir}/told").count("Mochi 0.5.2 is there"), 1)
        for number, unit in (("0.5.3", "1"), ("0.5.4", "")):
            Source.said = json.dumps([{"version": number, "day": "2027-01-20", "news": ["One more"]}] + NEWS).encode()
            for name in ("opened", "unit"):
                with contextlib.suppress(FileNotFoundError):
                    os.unlink(f"{self.dir}/{name}")
            self.tool("tell", ANSWER="default", UNIT=unit)
            self.assertEqual(read(f"{self.dir}/told").count(f"Mochi {number} is there"), 1)
            for _ in range(50):
                if os.path.exists(f"{self.dir}/opened"):
                    break
                threading.Event().wait(.1)
            self.assertEqual(read(f"{self.dir}/opened").strip(), "--page updates", "a click on the message shows it in Settings")
            # It runs as a service that ends right afterwards, and systemd ends with it whatever it has started itself. (On 0.5's first ISO nothing opened.)
            self.assertIn("--user", read(f"{self.dir}/unit"), "Settings gets a unit of its own")

    def test_quiet_without_internet_and_on_the_usb_stick(self):
        write(self.repo, read(self.repo).replace(self.address, "http://127.0.0.1:9"))
        res = self.tool("tell")
        self.assertEqual((res.returncode, res.stdout, res.stderr), (0, "", ""))
        self.setUp()
        write(self.cmdline, "BOOT_IMAGE=x root=live:CDLABEL=M rd.live.image quiet\n")
        self.assertEqual(self.tool("tell").returncode, 0)
        self.assertEqual(Source.asked, [], "the USB stick asks nobody")
        res = self.tool("install")
        self.assertEqual(res.returncode, 1)
        self.assertIn("USB stick", res.stderr)

    @unittest.skipIf(os.geteuid() == 0 and not shutil.which("setpriv"), "needs setpriv")
    def test_installing(self):
        # (as somebody who isn't root: root needs no pkexec)
        run = subprocess.run
        subprocess.run = lambda argv, **more: run((["setpriv", "--reuid=65534", "--clear-groups"] if os.geteuid() == 0 and argv[0] == sys.executable else []) + argv, **more)
        self.addCleanup(setattr, subprocess, "run", run)
        os.chmod(self.dir, 0o777)
        os.chmod(self.version, 0o666)
        res = self.tool("install")
        self.assertEqual((res.returncode, res.stderr), (0, ""))
        self.assertIn("Mochi OS 0.5.2: installed", res.stdout)
        self.assertEqual(read(f"{self.dir}/root").strip(), "/usr/libexec/mochi/mochi-update-helper install")
        self.assertIn("newest already", self.tool("install").stdout)
        self.assertIn("Not allowed", self.tool("install", REFUSE="1").stderr)
        self.assertIn("couldn't be fetched", self.tool("install", BROKEN="Failed to download packages").stderr)
        said = self.tool("install", BROKEN="Something that nobody has seen before").stderr
        self.assertIn("It didn't work", said)
        self.assertNotIn("MiB/s", said, "a progress bar is no reason")
        self.assertEqual(self.tool("something").returncode, 2)


class Files(unittest.TestCase):
    def test_the_source_is_signed_and_the_key_is_there(self):
        repo = read(os.path.join(ROOT, "rootfs/etc/yum.repos.d/mochi.repo"))
        self.assertRegex(repo, r"(?m)^gpgcheck=1$")
        self.assertRegex(repo, r"(?m)^baseurl=https://")
        self.assertRegex(repo, r"(?m)^skip_if_unavailable=1$", "Fedora's updates don't wait for ours")
        key = repo.split("gpgkey=file://")[1].split("\n")[0]
        self.assertTrue(os.path.exists(ROOT + "/rootfs" + key))
        self.assertNotIn("PRIVATE", read(ROOT + "/rootfs" + key))

    def test_root_does_two_things_and_no_third(self):
        """The helper with a dnf5 and an rpm that only play their parts. What dnf5 says here is what the real one says (Handing_out.test_the_real_words)."""
        helper = os.path.join(ROOT, "rootfs/usr/libexec/mochi/mochi-update-helper")
        nothing = (0, "", "Nothing to do.")
        needs = "Problem: cannot install the best update candidate for package mochi-desktop-0.5-1.noarch\n  - nothing provides hyprland >= 0.58 needed by mochi-desktop-0.6-1.noarch from mochi"
        gone = "Installed packages for argument 'mochi-desktop' are not available in repositories in the same version, available versions: mochi-desktop-0:0.5.2-1.noarch, cannot reinstall."
        with tempfile.TemporaryDirectory() as d:
            write(f"{d}/rpm", f'#!/bin/sh\n[ -s {d}/version ] || exit 1\n[ "$2" = --quiet ] || cat {d}/version\n', 0o755)
            write(f"{d}/dnf5", f'#!/bin/sh\necho "$@" >> {d}/log\nn=$(wc -l < {d}/log); [ ! -s {d}/version-$n ] || cp {d}/version-$n {d}/version; cat {d}/says-$n; exit $(cat {d}/code-$n)\n', 0o755)
            copy = write(f"{d}/helper", read(helper).replace("PATH=/usr/bin:/usr/sbin", f"PATH={d}:/usr/bin"), 0o755)

            def run(word, *answers, here="0.5-1"):
                """answers: what each call of dnf5 leads to: (its exit code, the version that is here afterwards or "", its words)"""
                write(f"{d}/version", here)
                write(f"{d}/log", "")
                for n, (code, version, says) in enumerate(answers, 1):
                    write(f"{d}/code-{n}", str(code))
                    write(f"{d}/version-{n}", version)
                    write(f"{d}/says-{n}", says + "\n")
                res = subprocess.run([copy, *word.split()], capture_output=True, text=True, check=False)
                asked = [line.replace("-y --refresh ", "").replace(" mochi-desktop", "") for line in read(f"{d}/log").splitlines()]
                self.assertEqual(len(asked), len(answers), (word, asked, res.stderr))
                return res.returncode, asked
            mine = "--repo=mochi "
            self.assertEqual(run("install", (0, "0.5.1-1", "Complete!")), (0, [mine + "upgrade"]))
            self.assertEqual(run("install", nothing), (0, [mine + "upgrade"]))
            # It needs something new from Fedora, or a later Hyprland. dnf leaves it out and says that all is well.
            self.assertEqual(run("install", (0, "", needs), (0, "0.6-1", "Complete!")), (0, [mine + "upgrade", "upgrade"]))
            self.assertEqual(run("install", (0, "", needs), (0, "", needs)), (1, [mine + "upgrade", "upgrade"]), "that isn't there yet: it says so")
            self.assertEqual(run("install", (1, "", "Transaction failed: Signature verification failed.")), (1, [mine + "upgrade"]), "a stranger's: nobody asks a second time")
            self.assertEqual(run("install", (0, "0.5.1-1", "Complete!"), here=""), (0, [mine + "install"]), "a Mochi from before there was a package")
            self.assertEqual(run("install", (1, "", needs), (0, "0.6-1", "Complete!"), here=""), (0, [mine + "install", "install"]))
            self.assertEqual(run("repair", (0, "", "Complete!")), (0, [mine + "reinstall"]))
            self.assertEqual(run("repair", (1, "", gone), (0, "0.5.2-1", "Complete!")), (0, [mine + "reinstall", mine + "upgrade"]), "the newest one is whole, too")
            self.assertEqual(run("repair", (1, "", gone), nothing), (1, [mine + "reinstall", mine + "upgrade"]), "nobody says that it is repaired when it isn't")
            for bad in ("", "firefox", "install firefox", "install --nogpgcheck", "--help"):
                self.assertEqual(run(bad), (2, []), bad)


@unittest.skipUnless(shutil.which("systemctl") and shutil.which("dconf"), "needs systemd and dconf")
class Setup(unittest.TestCase):
    """mochi-setup: what runs after every installation and update."""

    def setUp(self):
        self.root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.root)
        for tree in ("usr/libexec/mochi", "usr/lib/systemd", "usr/share/plymouth", "etc/dconf"):
            shutil.copytree(f"{ROOT}/rootfs/{tree}", f"{self.root}/{tree}", ignore=shutil.ignore_patterns("__pycache__"))
        write(f"{self.root}/usr/share/mochi/version", "0.5\n")
        write(f"{self.root}/usr/lib/os-release", 'NAME="Fedora Linux"\nID=fedora\nVERSION_ID=45\n')
        write(f"{self.root}/usr/share/applications/org.gnome.Ptyxis.desktop", "[Desktop Entry]\nExec=ptyxis\nDBusActivatable=true\n")
        write(f"{self.root}/etc/greetd/config.toml", "# Fedora's\n")
        for name in ("greetd/config.toml", "dnf/automatic.conf"):
            write(f"{self.root}/usr/share/mochi/etc/{name}", read(f"{ROOT}/rootfs/etc/{name}"))

    def run_it(self):
        res = subprocess.run([f"{self.root}/usr/libexec/mochi/mochi-setup", self.root], capture_output=True, text=True, check=False)
        self.assertEqual((res.returncode, res.stderr), (0, ""))

    def on(self, kind, unit, target):
        return os.path.lexists(f"{self.root}/etc/systemd/{kind}/{target}.wants/{unit}")

    def test_first_time(self):
        self.run_it()
        self.assertIn("mochi-session", read(f"{self.root}/etc/greetd/config.toml"))
        self.assertEqual(read(f"{self.root}/etc/greetd/config.toml.before-mochi"), "# Fedora's\n")
        self.assertIn("apply_updates", read(f"{self.root}/etc/dnf/automatic.conf"))
        self.assertTrue(self.on("system", "mochi-identity.service", "multi-user.target"))
        for unit in ("mochi-shell.service", "mochi-aiboost-watch.service", "mochi-update.timer"):
            self.assertTrue(self.on("user", unit, "mochi-session.target"), unit)
        self.assertIn('PRETTY_NAME="Mochi OS 0.5"', read(f"{self.root}/etc/os-release"))
        self.assertTrue(os.path.exists(f"{self.root}/etc/dconf/db/local"))
        self.assertIn("Exec=ptyxis --new-window", read(f"{self.root}/usr/local/share/applications/org.gnome.Ptyxis.desktop"))
        for path in (f"{self.root}/etc/greetd/config.toml", f"{self.root}/etc/os-release"):
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o644, path)

    def test_an_update_respects_what_people_changed(self):
        self.run_it()
        # Switched off by the person, and a settings file of their own; the other one is as Mochi left it.
        os.unlink(f"{self.root}/etc/systemd/user/mochi-session.target.wants/mochi-update.timer")
        write(f"{self.root}/etc/greetd/config.toml", "# mine\n")
        write(f"{self.root}/usr/share/mochi/etc/greetd/config.toml", "# Mochi's next\n")
        write(f"{self.root}/usr/share/mochi/etc/dnf/automatic.conf", "# Mochi's next\n")
        write(f"{self.root}/usr/share/mochi/version", "0.5.1\n")
        self.run_it()
        self.assertFalse(self.on("user", "mochi-update.timer", "mochi-session.target"), "what somebody switched off stays off")
        self.assertEqual(read(f"{self.root}/etc/greetd/config.toml"), "# mine\n")
        self.assertEqual(read(f"{self.root}/etc/dnf/automatic.conf"), "# Mochi's next\n")
        self.assertIn('PRETTY_NAME="Mochi OS 0.5.1"', read(f"{self.root}/etc/os-release"))
        self.assertEqual(read(f"{self.root}/etc/greetd/config.toml.before-mochi"), "# Fedora's\n")


NEEDED = ("rpmbuild", "rpmsign", "createrepo_c", "gpg", "dnf5")


@unittest.skipUnless(all(map(shutil.which, NEEDED)), "needs " + ", ".join(NEEDED))
class Handing_out(unittest.TestCase):  # noqa: N801
    """scripts/make-update.sh with a key made just now, small packages that are called mochi-desktop, and Fedora's own dnf as the one who looks at the signature."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp()
        cls.keys = {}
        for name in ("ours", "stranger"):
            home = f"{cls.dir}/{name}"
            os.mkdir(home, 0o700)
            gpg = ["gpg", "--homedir", home, "--batch", "--quiet"]
            subprocess.run([*gpg, "--passphrase", "", "--quick-gen-key", f"{name} (test)", "ed25519", "sign", "never"], check=True, capture_output=True)
            secret = subprocess.run([*gpg, "--export-secret-keys"], check=True, capture_output=True).stdout
            public = subprocess.run([*gpg, "--armor", "--export"], check=True, capture_output=True, text=True).stdout
            cls.keys[name] = subprocess.run(["base64", "-w0"], input=secret, check=True, capture_output=True).stdout.decode()
            write(f"{cls.dir}/{name}.pub", public)
            subprocess.run(["gpgconf", "--homedir", home, "--kill", "all"], check=False, capture_output=True)
        cls.rpm = {}
        for version, words in (("0.5.2", "another 0.5.2"), ("0.5", "t"), ("0.5.1", "t"), ("0.5.2", "t"), ("0.5.10", "t"), ("0.6~rc1", "t")):
            write(f"{cls.dir}/t.spec", f"Name: mochi-desktop\nVersion: {version}\nRelease: 1.fc45\nSummary: {words}\nLicense: GPL-3.0-only\nBuildArch: noarch\n%description\nt\n"
                                       f"%install\nmkdir -p %{{buildroot}}/usr/share/mochi\necho {version} > %{{buildroot}}/usr/share/mochi/version\n%files\n/usr/share/mochi/version\n")
            subprocess.run(["rpmbuild", "-bb", "--quiet", "--define", f"_topdir {cls.dir}/b", f"{cls.dir}/t.spec"], check=True, capture_output=True)
            cls.rpm[version] = f"{cls.dir}/b/RPMS/noarch/mochi-desktop-{version}-1.fc45.noarch.rpm"
            if words != "t":
                cls.rpm[words] = shutil.move(cls.rpm[version], f"{cls.dir}/{words.replace(' ', '-')}.rpm")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.dir)

    def setUp(self):
        self.source = tempfile.mkdtemp(dir=self.dir)
        self.changes = f"{self.source}-changes.md"

    def make(self, version, key="ours", ok=True, **env):
        plain = version.replace("~", "-").removeprefix("another ")
        write(self.changes, f"# News\n\n## {plain} (3 January 2027)\n\n- Something in {plain}\n- And 100 % more\n")
        res = subprocess.run(["bash", f"{ROOT}/scripts/make-update.sh", self.rpm[version], self.source], capture_output=True, text=True, check=False, env={
            **os.environ, "MOCHI_UPDATE_KEY": self.keys[key], "MOCHI_PUBLIC_KEY": f"{self.dir}/ours.pub", "MOCHI_CHANGES": self.changes, **env})
        self.assertEqual(res.returncode == 0, ok, res.stdout + res.stderr)
        self.assertNotIn(self.keys[key][:40], res.stdout + res.stderr)
        return res.stdout + res.stderr

    def there(self):
        return [os.path.basename(p).split("-")[2] for p in sorted(glob.glob(f"{self.source}/45/*.rpm"), key=os.path.getmtime)]

    def test_three_versions_stay(self):
        for version in ("0.5", "0.5.1", "0.5.2", "0.5.10"):
            self.assertIn("In the update source", self.make(version))
        self.assertEqual(sorted(self.there()), ["0.5.1", "0.5.10", "0.5.2"])
        self.assertEqual(json.loads(read(f"{self.source}/45/news.json"))[0]["news"][0], "Something in 0.5.10")

    def test_what_isnt_handed_out(self):
        self.make("0.5.2")
        self.assertIn("isn't newer than 0.5.2", self.make("0.5.1", ok=False))
        self.assertIn("isn't newer than 0.5.2", self.make("another 0.5.2", ok=False))
        self.assertIn("for trying things out", self.make("0.6~rc1", ok=False))
        self.assertIn("another key", self.make("0.5.10", key="stranger", ok=False))
        self.assertIn("isn't there", self.make("0.5.10", ok=False, MOCHI_UPDATE_KEY=""))
        self.assertIn("isn't a key", self.make("0.5.10", ok=False, MOCHI_UPDATE_KEY="bm90IGEga2V5"))
        self.assertEqual(self.there(), ["0.5.2"])

    def test_the_same_one_twice(self):
        """The release is started once more, for example because the ISO's part of it failed: nothing is signed or written anew."""
        self.make("0.5.2")
        def all_of_it():
            return {p: (os.stat(p).st_mtime_ns, os.stat(p).st_size) for p in glob.glob(f"{self.source}/45/**", recursive=True)}
        before = all_of_it()
        self.assertIn("already, the very same package", self.make("0.5.2"))
        self.assertEqual(all_of_it(), before)

    def test_a_source_without_a_package(self):
        """Before the first package is signed: a PC learns that it has the newest one, dnf has nothing to do and nothing to complain about. Then the first package joins it."""
        write(self.changes, "# News\n\n## 0.5 (30 December 2026)\n\n- Something\n")
        env = {k: v for k, v in os.environ.items() if k != "MOCHI_UPDATE_KEY"} | {"MOCHI_CHANGES": self.changes}

        def nothing_yet():
            res = subprocess.run(["bash", f"{ROOT}/scripts/make-update.sh", "--nothing-yet", self.source], capture_output=True, text=True, check=False, env=env)
            return res.returncode, res.stdout + res.stderr
        self.assertEqual(nothing_yet(), (0, "The update source is there, without a package\n"))
        self.assertEqual([v["version"] for v in json.loads(read(f"{self.source}/45/news.json"))], ["0.5"])
        run, there = self.pc(self.small("mochi-desktop", "0.5"))
        code, said = run("install")
        self.assertEqual((code, there()), (0, ["mochi-desktop 0.5"]), said)
        self.assertNotRegex(said, "(?i)error|fail|404|warning")
        code, said = run("repair")
        self.assertEqual((code, there()), (1, ["mochi-desktop 0.5"]), "there is nothing to repair it with yet: " + said)
        self.assertIn("already", nothing_yet()[1], "it never takes the place of one that is there")
        self.make("0.5.1")
        code, said = run("install")
        self.assertEqual((code, there()), (0, ["mochi-desktop 0.5.1"]), said)

    def test_a_later_hyprland_waits(self):
        """Hyprland 0.58 is out, and nobody has tried Mochi with it yet: dnf leaves it out, and what belongs to it, and brings in everything else. With the very lines of
        Mochi's package, and with "best" as Fedora sets it. (PackageKit 1.4, which Software uses, was tried by hand: it doesn't even list it.)"""
        with open(f"{ROOT}/packaging/mochi-desktop.spec", encoding="utf-8") as fh:
            lines = [line for line in fh.read().splitlines() if re.match(r"(Requires|Conflicts): +hyprland ", line)]
        self.assertEqual(len(lines), 2, lines)
        root, repo = f"{self.source}-root", f"{self.source}-later"
        now = [self.small("mochi-desktop", "0.5", *lines), self.small("hyprland", "0.57.2"), self.small("hyprland-guiutils", "0.2", "Requires: hyprland >= 0.57"),
               self.small("security", "1")]
        later = [self.small("hyprland", "0.58.0"), self.small("hyprland-guiutils", "0.3", "Requires: hyprland >= 0.58"), self.small("security", "2")]
        os.makedirs(root)
        os.makedirs(repo)
        for package in later:
            shutil.move(package, repo)
        subprocess.run(["createrepo_c", "--quiet", repo], check=True, capture_output=True)
        subprocess.run(["rpm", "--root", root, "--initdb"], check=True, capture_output=True)
        subprocess.run(["rpm", "--root", root, "-i", "--nosignature", *now], check=True, capture_output=True)
        write(f"{repo}-list/later.repo", f"[later]\nname=later\nbaseurl=file://{repo}\ngpgcheck=0\n")
        best = re.search(r"(?m)^best=(\w+)", read("/usr/share/dnf5/libdnf.conf.d/20-fedora-defaults.conf"))[1]
        res = subprocess.run(["dnf5", "-y", f"--installroot={root}", f"--setopt=reposdir={repo}-list", f"--setopt=best={best}", "--releasever=45", "upgrade"], capture_output=True, text=True, check=False)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        said = subprocess.run(["rpm", "--root", root, "-qa", "--qf", "%{NAME} %{VERSION}\n"], check=True, capture_output=True, text=True).stdout.split("\n")
        self.assertEqual(sorted(filter(None, said)), ["hyprland 0.57.2", "hyprland-guiutils 0.2", "mochi-desktop 0.5", "security 2"], res.stdout + res.stderr)

    def pc(self, *installed):
        """A small PC with these packages, and the helper that root runs there: (its folder, run(word) -> (exit code, what it said))"""
        root, tools = f"{self.source}-root", f"{self.source}-tools"
        os.makedirs(root)
        subprocess.run(["rpm", "--root", root, "--initdb"], check=True, capture_output=True)
        subprocess.run(["rpm", "--root", root, "-i", "--nosignature", "--nodeps", *installed], check=True, capture_output=True)
        real = read(f"{ROOT}/rootfs/etc/yum.repos.d/mochi.repo")
        base = next(line for line in real.splitlines() if line.startswith("baseurl="))
        write(f"{tools}/repos/mochi.repo", real.replace(base, f"baseurl=file://{self.source}/$releasever/").replace("file:///etc/pki/rpm-gpg/RPM-GPG-KEY-mochi-os", f"file://{self.dir}/ours.pub"))
        write(f"{tools}/repos/later.repo", f"[later]\nname=later\nbaseurl=file://{self.source}-later\ngpgcheck=0\nskip_if_unavailable=1\n")
        best = re.search(r"(?m)^best=(\w+)", read("/usr/share/dnf5/libdnf.conf.d/20-fedora-defaults.conf"))[1]
        write(f"{tools}/dnf5", f'#!/bin/sh\nexec /usr/bin/dnf5 --installroot={root} --setopt=reposdir={tools}/repos --setopt=cachedir={root}-cache --setopt=best={best} --releasever=45 "$@"\n', 0o755)
        write(f"{tools}/rpm", f'#!/bin/sh\nexec /usr/bin/rpm --root={root} "$@"\n', 0o755)
        helper = write(f"{tools}/helper", read(f"{ROOT}/rootfs/usr/libexec/mochi/mochi-update-helper").replace("PATH=/usr/bin:/usr/sbin", f"PATH={tools}:/usr/bin:/usr/sbin"), 0o755)

        def run(word):
            res = subprocess.run([helper, word], capture_output=True, text=True, check=False)
            return res.returncode, res.stdout + res.stderr

        def there():
            said = subprocess.run([f"{tools}/rpm", "-qa", "--qf", "%{NAME} %{VERSION}\n"], check=True, capture_output=True, text=True).stdout
            return sorted(line for line in said.splitlines() if not line.startswith("gpg-pubkey "))
        return run, there

    def hand_out(self, package, signed="ours", folder=None):
        """This package alone is in the update source."""
        folder = folder or f"{self.source}/45"
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        file = shutil.move(package, folder)
        if signed:
            subprocess.run(["rpmsign", "--define", "_openpgp_sign gpg", "--define", f"_openpgp_sign_id {signed} (test)", "--define", f"_gpg_name {signed} (test)", "--addsign", file],
                           env={**os.environ, "GNUPGHOME": f"{self.dir}/{signed}"}, check=True, capture_output=True)
        subprocess.run(["createrepo_c", "--quiet", folder], check=True, capture_output=True)
        return file

    def test_the_next_hyprland_comes_with_mochi(self):
        """Mochi 0.6 was tested with Hyprland 0.58 and wants it: one click brings in both. (dnf, asked for Mochi's source alone, leaves it out and says that all is well. The
        helper of 0.5's first ISO believed that.)"""
        run, there = self.pc(self.small("mochi-desktop", "0.5", "Requires: hyprland >= 0.57", "Conflicts: hyprland >= 0.58"), self.small("hyprland", "0.57.2"))
        self.hand_out(self.small("mochi-desktop", "0.6", "Requires: hyprland >= 0.58", "Conflicts: hyprland >= 0.59"))
        code, said = run("install")
        self.assertEqual((code, there()), (1, ["hyprland 0.57.2", "mochi-desktop 0.5"]), said)
        self.assertEqual(update.reason(said), "The new version needs hyprland >= 0.58, and that isn't there yet. Try again tomorrow. Nothing was installed.")
        self.hand_out(self.small("hyprland", "0.58.0"), signed=None, folder=f"{self.source}-later")
        code, said = run("install")
        self.assertEqual((code, there()), (0, ["hyprland 0.58.0", "mochi-desktop 0.6"]), said)

    def test_the_real_words(self):
        """What the real dnf says when something is wrong, and what people read of it."""
        run, there = self.pc(self.small("mochi-desktop", "0.5"))
        for signed in (None, "stranger"):
            self.hand_out(self.small("mochi-desktop", "0.5.1"), signed)
            code, said = run("install")
            self.assertEqual((code, update.reason(said), there()), (1, "It isn't signed with Mochi's key, so nothing was installed.", ["mochi-desktop 0.5"]), said)
        os.unlink(self.hand_out(self.small("mochi-desktop", "0.5.2")))
        code, said = run("install")
        self.assertEqual((code, update.reason(said)), (1, "It couldn't be fetched: no internet, or GitHub doesn't answer. Nothing was installed."), said)
        self.hand_out(self.small("mochi-desktop", "0.4"))
        code, said = run("repair")
        self.assertEqual((code, update.reason(said)), (1, "This version isn't in the update source, and a newer one isn't either."), said)
        self.assertEqual((run("install")[0], there()), (0, ["mochi-desktop 0.5"]), "nobody goes back to an older one")
        self.hand_out(self.small("mochi-desktop", "0.5.3"))
        code, said = run("repair")
        self.assertEqual((code, there()), (0, ["mochi-desktop 0.5.3"]), said)
        code, said = run("repair")
        self.assertEqual((code, there()), (0, ["mochi-desktop 0.5.3"]), said)

    def small(self, name, version, *lines):
        """A package with nothing in it."""
        write(f"{self.source}-spec/{name}.spec", "\n".join((f"Name: {name}", f"Version: {version}", "Release: 1", "Summary: t", "License: GPL-3.0-or-later", "BuildArch: noarch", *lines,
                                                            "%description", "t", "%files", "")))
        subprocess.run(["rpmbuild", "-bb", "--quiet", "--define", f"_topdir {self.source}-build", f"{self.source}-spec/{name}.spec"], check=True, capture_output=True)
        return f"{self.source}-build/RPMS/noarch/{name}-{version}-1.noarch.rpm"

    def dnf(self, *args, root):
        real = read(f"{ROOT}/rootfs/etc/yum.repos.d/mochi.repo")
        base = next(line for line in real.splitlines() if line.startswith("baseurl="))
        repos = f"{self.source}-repos"
        write(f"{repos}/mochi.repo", real.replace(base, f"baseurl=file://{self.source}/$releasever/").replace("file:///etc/pki/rpm-gpg/RPM-GPG-KEY-mochi-os", f"file://{self.dir}/ours.pub"))
        return subprocess.run(["dnf5", "-y", f"--installroot={root}", "--releasever=45", f"--setopt=reposdir={repos}", "--setopt=cachedir=" + root + "-cache", "--refresh", "--repo=mochi", *args,
                               "mochi-desktop"], capture_output=True, text=True, check=False)

    def test_an_installed_pc(self):
        root = f"{self.source}-root"

        def version():
            return read(f"{root}/usr/share/mochi/version").strip()
        self.make("0.5")
        res = self.dnf("install", root=root)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertEqual(version(), "0.5")
        self.make("0.5.1")
        self.assertEqual(self.dnf("upgrade", root=root).returncode, 0)
        self.assertEqual(version(), "0.5.1")
        os.unlink(f"{root}/usr/share/mochi/version")
        self.assertEqual(self.dnf("reinstall", root=root).returncode, 0)
        self.assertEqual(version(), "0.5.1", "mochi-update repair")

        # Somebody else gets at the update source and puts a package of their own there: without a signature, or with one of theirs.
        for name in ("nobody", "stranger"):
            fake = f"{self.source}/45/mochi-desktop-0.5.10-1.fc45.noarch.rpm"
            shutil.copy(self.rpm["0.5.10"], fake)
            if name == "stranger":
                key = subprocess.run(["gpg", "--homedir", f"{self.dir}/stranger", "--batch", "--list-keys", "--with-colons"], capture_output=True, text=True, check=True).stdout
                key = next(line.split(":")[9] for line in key.splitlines() if line.startswith("fpr"))
                subprocess.run(["rpmsign", "--define", "_openpgp_sign gpg", "--define", f"_openpgp_sign_id {key}", "--define", f"_gpg_name {key}", "--addsign", fake], check=True, capture_output=True,
                               env={**os.environ, "GNUPGHOME": f"{self.dir}/stranger"})
            subprocess.run(["createrepo_c", "--quiet", f"{self.source}/45"], check=True, capture_output=True)
            res = self.dnf("upgrade", root=root)
            self.assertNotEqual(res.returncode, 0, f"{name}: {res.stdout}")
            self.assertEqual(version(), "0.5.1", name)


if __name__ == "__main__":
    unittest.main()
