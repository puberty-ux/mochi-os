"""Tests for mochi-lowram and mochi-lowram-helper, using a fake /proc and /sys."""

import importlib.machinery
import importlib.util
import json
import os
import stat
import subprocess
import sys
import tempfile
import textwrap
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOWRAM = os.path.join(ROOT, "rootfs/usr/bin/mochi-lowram")
HELPER = os.path.join(ROOT, "rootfs/usr/libexec/mochi/mochi-lowram-helper")


def load(path, name):
    loader = importlib.machinery.SourceFileLoader(name, path)
    spec = importlib.util.spec_from_loader(name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


MEMINFO = textwrap.dedent("""\
    MemTotal:        8000000 kB
    MemFree:         2000000 kB
    MemAvailable:    5000000 kB
    SwapTotal:       4000000 kB
    SwapFree:        3000000 kB
    """)

SWAPS = textwrap.dedent("""\
    Filename\t\t\t\tType\t\tSize\t\tUsed\t\tPriority
    /dev/zram0                              partition\t4000000\t\t1000000\t\t100
    """)


class FakeSystem:
    """A temporary directory laid out like / with GPUs, zram and meminfo."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        write(self.path("proc/meminfo"), MEMINFO)
        write(self.path("proc/swaps"), SWAPS)
        write(self.path("sys/block/zram0/disksize"), str(4096 * 1024 * 1024))
        write(self.path("sys/block/zram0/mm_stat"), "1048576000 262144000 270000000 0 0 0 0 0 0")
        write(self.path("sys/block/zram0/comp_algorithm"), "lzo lzo-rle lz4 [zstd]")
        write(self.path("sys/block/sda/size"), "1")
        # AMD GPU with VRAM counters (amdgpu exposes them in sysfs)
        write(self.path("sys/class/drm/card0/device/vendor"), "0x1002")
        write(self.path("sys/class/drm/card0/device/mem_info_vram_total"), str(8 * 1024 ** 3))
        write(self.path("sys/class/drm/card0/device/mem_info_vram_used"), str(512 * 1024 ** 2))
        os.makedirs(self.path("sys/bus/pci/drivers/amdgpu"), exist_ok=True)
        os.symlink(self.path("sys/bus/pci/drivers/amdgpu"), self.path("sys/class/drm/card0/device/driver"))
        os.makedirs(self.path("sys/class/drm/card0-HDMI-A-1"), exist_ok=True)
        # NVIDIA GTX 1060 (pci id 10de:1c03): proprietary driver exposes no VRAM in sysfs
        write(self.path("sys/class/drm/card1/device/vendor"), "0x10de")
        write(self.path("sys/class/drm/card1/device/device"), "0x1c03")

    def path(self, rel):
        return os.path.join(self.root, rel)

    def cleanup(self):
        self.tmp.cleanup()


class LowRamStatusTests(unittest.TestCase):
    def setUp(self):
        self.fake = FakeSystem()
        os.environ["MOCHI_SYSROOT"] = self.fake.root
        os.environ["MOCHI_LOWRAM_STATE"] = self.fake.path("run/mochi/lowram.state")
        self.mod = load(LOWRAM, "mochi_lowram")

    def tearDown(self):
        for key in ("MOCHI_SYSROOT", "MOCHI_LOWRAM_STATE"):
            os.environ.pop(key, None)
        self.fake.cleanup()

    def test_ram_and_swap_numbers(self):
        info = self.mod.status()
        self.assertEqual(info["ram"]["total"], 8000000 * 1024)
        self.assertEqual(info["ram"]["available"], 5000000 * 1024)
        self.assertEqual(info["ram"]["used"], 3000000 * 1024)
        self.assertEqual(info["swap"]["used"], 1000000 * 1024)
        self.assertEqual(info["swap"]["devices"][0]["name"], "/dev/zram0")
        self.assertEqual(info["swap"]["devices"][0]["priority"], 100)

    def test_zram_details(self):
        zram = self.mod.status()["zram"]
        self.assertEqual(len(zram), 1)
        self.assertEqual(zram[0]["algorithm"], "zstd")
        self.assertEqual(zram[0]["stored"], 1048576000)
        self.assertEqual(zram[0]["ram_used"], 270000000)

    def test_gpus_skip_connectors_and_read_amd_vram(self):
        gpus = self.mod.status()["gpus"]
        self.assertEqual([g["card"] for g in gpus], ["card0", "card1"])
        amd, nvidia = gpus
        self.assertEqual(amd["vendor"], "AMD")
        self.assertEqual(amd["driver"], "amdgpu")
        self.assertEqual(amd["vram_total"], 8 * 1024 ** 3)
        self.assertEqual(nvidia["vendor"], "NVIDIA")
        self.assertIsNone(nvidia["vram_total"])  # nvidia-smi is not asked inside a fake root

    def test_mode_flag(self):
        self.assertEqual(self.mod.status()["lowram_mode"], "off")
        self.assertIsNone(self.mod.status()["last_boost"])
        write(os.environ["MOCHI_LOWRAM_STATE"], "on")
        write(self.fake.path("run/mochi/lowram.result"), json.dumps({"freed": 300 * 1024 ** 2}))
        self.mod = load(LOWRAM, "mochi_lowram")
        info = self.mod.status()
        self.assertEqual(info["lowram_mode"], "on")
        self.assertEqual(info["last_boost"]["freed"], 300 * 1024 ** 2)

    def test_cli_json_and_text(self):
        env = dict(os.environ)
        out = subprocess.run([sys.executable, LOWRAM, "status", "--json"],
                             capture_output=True, text=True, env=env, check=True).stdout
        self.assertEqual(json.loads(out)["ram"]["total"], 8000000 * 1024)
        text = subprocess.run([sys.executable, LOWRAM, "status"],
                              capture_output=True, text=True, env=env, check=True).stdout
        self.assertIn("AI Boost: off", text)
        self.assertIn("AMD (amdgpu)", text)
        self.assertIn("zram0 (zstd)", text)

    def test_notification_only_inside_a_desktop(self):
        bindir = self.fake.path("fakebin")
        os.makedirs(bindir, exist_ok=True)
        log = self.fake.path("notify.log")
        tool = os.path.join(bindir, "notify-send")
        write(tool, "#!/bin/sh\nprintf '%s\\n' \"$@\" >> " + log + "\n")
        os.chmod(tool, 0o755)
        saved = {k: os.environ.get(k) for k in ("PATH", "WAYLAND_DISPLAY")}
        try:
            os.environ["PATH"] = bindir + os.pathsep + saved["PATH"]
            os.environ.pop("WAYLAND_DISPLAY", None)
            self.mod._notify(True)
            self.assertFalse(os.path.exists(log))      # no desktop: stay quiet
            os.environ["WAYLAND_DISPLAY"] = "wayland-1"
            self.mod._notify(True)
            self.mod._notify(False)
            with open(log, encoding="utf-8") as handle:
                lines = handle.read().splitlines()
            self.assertIn("AI Boost on", lines)
            self.assertIn("AI Boost off", lines)
            self.mod._notify(True, 412 * 1024 ** 2, auto=True)
            with open(log, encoding="utf-8") as handle:
                text = handle.read()
            self.assertIn("AI Boost on (memory was running low)", text)
            self.assertIn("Freed 412.0 MiB", text)
            self.mod._notify(True, 0)
            with open(log, encoding="utf-8") as handle:
                self.assertIn("Nothing much to free right now", handle.read())
        finally:
            for key, value in saved.items():
                if value is None:
                    os.environ.pop(key, None)
                else:
                    os.environ[key] = value

    def test_unknown_command(self):
        result = subprocess.run([sys.executable, LOWRAM, "explode"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)

    def test_human_sizes(self):
        self.assertEqual(self.mod.human(512), "512 B")
        self.assertEqual(self.mod.human(1536 * 1024 ** 2), "1.5 GiB")
        self.assertEqual(self.mod.human(None), "?")


class HelperTests(unittest.TestCase):
    """Run the root helper against a fake systemctl and a fake /proc/sys/vm."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = self.tmp.name
        self.run_dir = os.path.join(base, "run")
        self.vm_dir = os.path.join(base, "vm")
        os.makedirs(self.vm_dir)
        for name in ("drop_caches", "compact_memory"):
            write(os.path.join(self.vm_dir, name), "0")
        self.calls = os.path.join(base, "calls.log")
        self.active = os.path.join(base, "active")  # units listed here are "running"
        write(self.active, "avahi-daemon.service\navahi-daemon.socket\ncups.service\n")
        # Free memory: 1000 MB before; stopping a service "frees" 100 MB.
        self.meminfo = os.path.join(base, "meminfo")
        write(self.meminfo, "MemTotal: 4000000 kB\nMemAvailable: 1024000 kB\n")
        # A cgroup v2 tree: services, the AI engine, and a user's session.
        self.cg = os.path.join(base, "cgroup")
        for unit, mb in (("cups.service", 40), ("ollama.service", 3000),
                         ("systemd-journald.service", 20), ("tiny.service", 0), ("init.scope", 8)):
            write(os.path.join(self.cg, "system.slice", unit, "memory.current"), str(mb * 1024 * 1024))
            write(os.path.join(self.cg, "system.slice", unit, "memory.reclaim"), "")
        write(os.path.join(self.cg, "user.slice/user-1000.slice/memory.current"), str(800 * 1024 * 1024))
        write(os.path.join(self.cg, "user.slice/user-1000.slice/memory.reclaim"), "")
        self.systemctl = os.path.join(base, "systemctl")
        write(self.systemctl, textwrap.dedent(f"""\
            #!/bin/sh
            echo "$@" >> "{self.calls}"
            if [ "$1" = is-active ]; then grep -qx "$3" "{self.active}"; exit $?; fi
            did=$1; shift
            for unit; do case $did in
                # a service that needs its socket (Requires=, as avahi and cups do) ends with it
                stop) grep -vx -e "$unit" -e "$(echo "$unit" | sed 's/[.]socket$/.service/')" "{self.active}" > "{self.active}.new"; mv "{self.active}.new" "{self.active}"
                    printf 'MemTotal: 4000000 kB\\nMemAvailable: 1126400 kB\\n' > "{base}/meminfo" ;;
                start) echo "$unit" >> "{self.active}" ;;
            esac; done
            exit 0
            """))
        os.chmod(self.systemctl, os.stat(self.systemctl).st_mode | stat.S_IEXEC)
        self.conf = os.path.join(base, "lowram.conf")
        write(self.conf, textwrap.dedent("""\
            # test config
            SYSTEM_UNITS="avahi-daemon.service avahi-daemon.socket cups.service ModemManager.service packagekit.service evil;rm.service user.slice"
            PROTECT_UNITS="systemd-journald.service"
            """))
        self.env = dict(os.environ, MOCHI_LOWRAM_CONF=self.conf, MOCHI_LOWRAM_RUNDIR=self.run_dir,
                        MOCHI_PROC_VM=self.vm_dir, MOCHI_SYSTEMCTL=self.systemctl,
                        MOCHI_MEMINFO=self.meminfo, MOCHI_CGROUP=self.cg, MOCHI_SETTLE="0",
                        MOCHI_NMCLI=self.fake_nmcli("ethernet:connected\nwifi:disconnected\n"))

    def fake_nmcli(self, output):
        path = os.path.join(self.tmp.name, "nmcli")
        write(path, "#!/bin/sh\nprintf '" + output.replace("\n", "\\n") + "'\n")
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        return path

    def tearDown(self):
        self.tmp.cleanup()

    def helper(self, *args):
        return subprocess.run([sys.executable, HELPER, *args], capture_output=True, text=True, env=self.env)

    def read(self, path):
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def test_modem_kept_while_mobile_internet_runs(self):
        with open(self.active, "a", encoding="utf-8") as handle:
            handle.write("ModemManager.service\n")
        self.env["MOCHI_NMCLI"] = self.fake_nmcli("gsm:connected\nwifi:unavailable\n")
        self.helper("on")
        stopped = self.read(os.path.join(self.run_dir, "lowram.stopped")).split()
        self.assertNotIn("ModemManager.service", stopped)
        self.helper("off")
        self.env["MOCHI_NMCLI"] = self.fake_nmcli("gsm:disconnected\n")
        self.helper("on")
        stopped = self.read(os.path.join(self.run_dir, "lowram.stopped")).split()
        self.assertIn("ModemManager.service", stopped, "paused again once the modem is idle")

    def test_packagekit_kept_while_installing(self):
        import fcntl
        with open(self.active, "a", encoding="utf-8") as handle:
            handle.write("packagekit.service\n")
        lock = os.path.join(self.tmp.name, ".rpm.lock")
        self.env["MOCHI_RPM_LOCK"] = lock
        with open(lock, "w") as held:
            fcntl.lockf(held, fcntl.LOCK_EX)       # what rpm does during an install
            self.helper("on")
            stopped = self.read(os.path.join(self.run_dir, "lowram.stopped")).split()
            self.assertNotIn("packagekit.service", stopped)
            self.helper("off")
            fcntl.lockf(held, fcntl.LOCK_UN)
        self.helper("on")
        stopped = self.read(os.path.join(self.run_dir, "lowram.stopped")).split()
        self.assertIn("packagekit.service", stopped, "paused once the install is over")

    def reclaimed(self, *parts):
        return self.read(os.path.join(self.cg, *parts, "memory.reclaim"))

    def test_on_stops_only_running_listed_units_and_reclaims(self):
        self.assertEqual(self.helper("on").returncode, 0)
        self.assertEqual(self.read(os.path.join(self.run_dir, "lowram.state")), "on")
        stopped = self.read(os.path.join(self.run_dir, "lowram.stopped")).split()
        self.assertEqual(sorted(stopped), ["avahi-daemon.service", "avahi-daemon.socket", "cups.service"])
        calls = self.read(self.calls)
        # In one go: a socket that is left alone would start its service again, and so would a program that asks for it.
        self.assertEqual([c.split()[0] for c in calls.splitlines()].count("stop"), 1)
        self.assertNotIn("stop ModemManager.service", calls)  # it wasn't running
        self.assertNotIn("evil", calls)                        # bad unit names are ignored
        self.assertNotIn("user.slice", calls)                  # slices can't be paused
        self.assertEqual(self.read(os.path.join(self.vm_dir, "drop_caches")), "0")  # off by default
        self.assertEqual(self.read(os.path.join(self.vm_dir, "compact_memory")), "1")

    def test_off_starts_everything_that_ran_before(self):
        """B64: the socket went first and took its service along, so the service counted as "wasn't running" and stayed off."""
        before = sorted(self.read(self.active).split())
        self.helper("on")
        self.assertEqual(self.read(self.active).split(), [])
        self.helper("off")
        self.assertEqual(sorted(self.read(self.active).split()), before)

    def test_squeeze_spares_the_ai_engine(self):
        self.helper("on")
        mb = 1024 * 1024
        self.assertEqual(self.reclaimed("system.slice", "cups.service"), f"{20 * mb} swappiness=max")    # 50%
        self.assertEqual(self.reclaimed("system.slice", "init.scope"), f"{4 * mb} swappiness=max")
        self.assertEqual(self.reclaimed("system.slice", "ollama.service"), "")            # never
        self.assertEqual(self.reclaimed("system.slice", "systemd-journald.service"), "")  # PROTECT_UNITS
        self.assertEqual(self.reclaimed("system.slice", "tiny.service"), "")              # nothing to gain
        self.assertEqual(self.reclaimed("user.slice", "user-1000.slice"), f"{200 * mb} swappiness=max")  # 25%

    def test_squeeze_leaves_the_programs_themselves_alone(self):
        """Their files would have to be read from the USB stick again. An older kernel doesn't know the word for it, and is asked without."""
        import errno
        helper = load(HELPER, "lowram_helper")

        def asked(refuses):
            heard = []

            def kernel(_knob, words):
                heard.append(words)
                if refuses in words:
                    raise OSError(errno.EINVAL, "Invalid argument")
                raise OSError(errno.EAGAIN, "Resource temporarily unavailable")
            helper.write = kernel
            helper.reclaim("knob", 1000)
            return heard
        self.assertEqual(asked("nothing"), ["1000 swappiness=max"])
        self.assertEqual(asked("swappiness"), ["1000 swappiness=max", "1000"])

    def test_squeeze_percentages_and_switch(self):
        with open(self.conf, "a", encoding="utf-8") as handle:
            handle.write('SQUEEZE_SERVICES_PERCENT="10"\nSQUEEZE_SESSION_PERCENT="0"\nDROP_CACHES="yes"\n')
        self.helper("on")
        self.assertEqual(self.reclaimed("system.slice", "cups.service"), f"{4 * 1024 * 1024} swappiness=max")
        self.assertEqual(self.reclaimed("user.slice", "user-1000.slice"), "")
        self.assertEqual(self.read(os.path.join(self.vm_dir, "drop_caches")), "1")
        with open(self.conf, "a", encoding="utf-8") as handle:
            handle.write('SQUEEZE="no"\n')
        write(os.path.join(self.cg, "system.slice/cups.service/memory.reclaim"), "")
        self.helper("on")
        self.assertEqual(self.reclaimed("system.slice", "cups.service"), "")

    def test_measures_what_it_freed(self):
        self.helper("on")
        result = json.loads(self.read(os.path.join(self.run_dir, "lowram.result")))
        self.assertEqual(result["freed"], 100 * 1024 * 1024)
        self.assertEqual(sorted(result["paused"]), ["avahi-daemon.service", "avahi-daemon.socket", "cups.service"])
        self.assertGreater(result["squeeze_asked"], 0)

    def test_without_cgroup_v2(self):
        self.env["MOCHI_CGROUP"] = os.path.join(self.tmp.name, "nothing-here")
        self.assertEqual(self.helper("on").returncode, 0)

    def test_off_restarts_what_on_stopped(self):
        self.helper("on")
        self.assertEqual(self.helper("off").returncode, 0)
        self.assertEqual(self.read(os.path.join(self.run_dir, "lowram.state")), "off")
        self.assertFalse(os.path.exists(os.path.join(self.run_dir, "lowram.stopped")))
        active = self.read(self.active).split()
        self.assertIn("avahi-daemon.service", active)
        self.assertIn("cups.service", active)

    def test_on_twice_then_off_restores_everything(self):
        self.helper("on")
        self.helper("on")  # second "on" finds nothing running; must not forget the first list
        self.helper("off")
        active = self.read(self.active).split()
        self.assertIn("avahi-daemon.service", active)
        self.assertIn("cups.service", active)

    def test_a_list_that_was_shortened_meanwhile(self):
        # What "on" has stopped comes back, also when somebody took it off the list in between.
        self.assertEqual(self.helper("on").returncode, 0)
        self.assertEqual(self.read(self.active).split(), [])
        write(self.conf, 'SYSTEM_UNITS="ModemManager.service"\n')
        self.assertEqual(self.helper("off").returncode, 0)
        self.assertEqual(sorted(self.read(self.active).split()), ["avahi-daemon.service", "avahi-daemon.socket", "cups.service"])

    def test_the_services_of_the_person(self):
        """mochi-lowram itself, with a pretend `systemctl --user`: on, on again, off."""
        tools, running = os.path.join(self.tmp.name, "bin"), os.path.join(self.tmp.name, "mine")
        write(running, "obex.service\n")
        for name, text in (("systemctl", f"""\
                #!/bin/sh
                [ "$1" = --user ] || exit 9
                case $2 in
                    is-active) grep -qx "$4" "{running}" ;;
                    stop) grep -vx "$3" "{running}" > "{running}.new"; mv "{running}.new" "{running}" ;;
                    start) echo "$3" >> "{running}" ;;
                esac
                """), ("pkexec", '#!/bin/sh\nexec "$@"\n'), ("notify-send", "#!/bin/sh\n")):
            write(os.path.join(tools, name), textwrap.dedent(text))
            os.chmod(os.path.join(tools, name), 0o755)
        write(self.conf, 'SYSTEM_UNITS="cups.service"\nUSER_UNITS="obex.service other.service"\n')
        env = dict(self.env, PATH=tools + os.pathsep + os.environ["PATH"], XDG_RUNTIME_DIR=self.tmp.name, MOCHI_LOWRAM_HELPER=HELPER,
                   MOCHI_LOWRAM_STATE=os.path.join(self.run_dir, "lowram.state"))
        env.pop("HYPRLAND_INSTANCE_SIGNATURE", None)
        told = lambda what: subprocess.run([sys.executable, LOWRAM, what], capture_output=True, text=True, env=env, check=True).stdout
        self.assertIn("now on", told("on"))
        self.assertEqual(self.read(running).split(), [])
        told("on")                               # the watcher, or a second click
        self.assertIn("now off", told("off"))
        self.assertEqual(self.read(running).split(), ["obex.service"], "nothing is forgotten, and nothing starts that didn't run before")
        told("off")
        self.assertEqual(self.read(running).split(), ["obex.service"])

    def test_rejects_anything_but_on_off(self):
        for args in ((), ("status",), ("on", "extra"), ("--unit=sshd.service",)):
            self.assertEqual(self.helper(*args).returncode, 2, args)


if __name__ == "__main__":
    unittest.main(verbosity=2)
