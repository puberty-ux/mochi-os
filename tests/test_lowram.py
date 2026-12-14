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
        write(os.environ["MOCHI_LOWRAM_STATE"], "on")
        self.assertEqual(self.mod.status()["lowram_mode"], "on")

    def test_cli_json_and_text(self):
        env = dict(os.environ)
        out = subprocess.run([sys.executable, LOWRAM, "status", "--json"],
                             capture_output=True, text=True, env=env, check=True).stdout
        self.assertEqual(json.loads(out)["ram"]["total"], 8000000 * 1024)
        text = subprocess.run([sys.executable, LOWRAM, "status"],
                              capture_output=True, text=True, env=env, check=True).stdout
        self.assertIn("Low-RAM mode: off", text)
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
            self.assertIn("Low-RAM mode on", lines)
            self.assertIn("Low-RAM mode off", lines)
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
        write(self.active, "avahi-daemon.service\ncups.service\n")
        self.systemctl = os.path.join(base, "systemctl")
        write(self.systemctl, textwrap.dedent(f"""\
            #!/bin/sh
            echo "$@" >> "{self.calls}"
            if [ "$1" = is-active ]; then grep -qx "$3" "{self.active}"; exit $?; fi
            if [ "$1" = stop ]; then grep -vx "$2" "{self.active}" > "{self.active}.new"; mv "{self.active}.new" "{self.active}"; fi
            if [ "$1" = start ]; then echo "$2" >> "{self.active}"; fi
            exit 0
            """))
        os.chmod(self.systemctl, os.stat(self.systemctl).st_mode | stat.S_IEXEC)
        self.conf = os.path.join(base, "lowram.conf")
        write(self.conf, textwrap.dedent("""\
            # test config
            SYSTEM_UNITS="avahi-daemon.service cups.service ModemManager.service evil;rm.service"
            DROP_CACHES="yes"
            """))
        self.env = dict(os.environ, MOCHI_LOWRAM_CONF=self.conf, MOCHI_LOWRAM_RUNDIR=self.run_dir,
                        MOCHI_PROC_VM=self.vm_dir, MOCHI_SYSTEMCTL=self.systemctl)

    def tearDown(self):
        self.tmp.cleanup()

    def helper(self, *args):
        return subprocess.run([sys.executable, HELPER, *args], capture_output=True, text=True, env=self.env)

    def read(self, path):
        with open(path, encoding="utf-8") as handle:
            return handle.read()

    def test_on_stops_only_running_listed_units_and_reclaims(self):
        self.assertEqual(self.helper("on").returncode, 0)
        self.assertEqual(self.read(os.path.join(self.run_dir, "lowram.state")), "on")
        stopped = self.read(os.path.join(self.run_dir, "lowram.stopped")).split()
        self.assertEqual(stopped, ["avahi-daemon.service", "cups.service"])
        calls = self.read(self.calls)
        self.assertNotIn("stop ModemManager.service", calls)  # it wasn't running
        self.assertNotIn("evil", calls)                        # bad unit names are ignored
        self.assertEqual(self.read(os.path.join(self.vm_dir, "drop_caches")), "1")
        self.assertEqual(self.read(os.path.join(self.vm_dir, "compact_memory")), "1")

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

    def test_rejects_anything_but_on_off(self):
        for args in ((), ("status",), ("on", "extra"), ("--unit=sshd.service",)):
            self.assertEqual(self.helper(*args).returncode, 2, args)


if __name__ == "__main__":
    unittest.main(verbosity=2)
