"""Tests for mochi-drivers, using a fake /sys, /proc and firmware."""

import atexit
import importlib.machinery
import importlib.util
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "rootfs/usr/bin/mochi-drivers")


def write(path, text, mode="w"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, mode) as handle:
        handle.write(text)


class FakePC:
    """A temporary directory laid out like / for one machine."""

    def __init__(self, live=False, secure_boot=False):
        self.root = tempfile.mkdtemp(prefix="mochi-fakepc-")
        atexit.register(shutil.rmtree, self.root, True)
        self.slot = 0
        self.kfd = 1
        write(self.path("proc/cmdline"),
              "BOOT_IMAGE=/vmlinuz root=live:CDLABEL=Mochi rd.live.image quiet\n" if live
              else "BOOT_IMAGE=/vmlinuz root=UUID=1234 ro quiet\n")
        write(self.path("etc/os-release"), 'NAME="Mochi OS"\nVERSION_ID=45\n')
        efivar = self.path("sys/firmware/efi/efivars/SecureBoot-8be4df61-93ca-11d2-aa0d-00e098032b8c")
        write(efivar, bytes([6, 0, 0, 0, 1 if secure_boot else 0]), "wb")
        # node 0 is always the processor
        write(self.path("sys/class/kfd/kfd/topology/nodes/0/properties"), "cpu_cores_count 8\ngfx_target_version 0\n")

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def gpu(self, vendor, device, driver, gfx=None, boot_vga=True):
        dev = self.path("sys/bus/pci/devices", f"0000:0{self.slot}:00.0")
        self.slot += 1
        write(os.path.join(dev, "class"), "0x030000\n")
        write(os.path.join(dev, "vendor"), vendor + "\n")
        write(os.path.join(dev, "device"), device + "\n")
        write(os.path.join(dev, "boot_vga"), "1\n" if boot_vga else "0\n")
        if driver:
            os.makedirs(self.path("sys/bus/pci/drivers", driver), exist_ok=True)
            os.symlink(self.path("sys/bus/pci/drivers", driver), os.path.join(dev, "driver"))
        if gfx is not None:
            write(self.path(f"sys/class/kfd/kfd/topology/nodes/{self.kfd}/properties"),
                  f"simd_count 64\ngfx_target_version {gfx}\n")
            self.kfd += 1
        return self

    def mochi_iso(self):
        """What the Mochi ISO ships: RPM Fusion repos and both video decoders."""
        write(self.path("usr/share/dnf5/repos.d/rpmfusion-nonfree.repo"), "[rpmfusion-nonfree]\n")
        write(self.path("usr/lib64/dri-freeworld/radeonsi_drv_video.so"), "")
        write(self.path("usr/lib64/dri-nonfree/iHD_drv_video.so"), "")
        return self

    def other_device(self):
        """A non-graphics PCI device (network card) that must be ignored."""
        dev = self.path("sys/bus/pci/devices", f"0000:0{self.slot}:00.0")
        self.slot += 1
        write(os.path.join(dev, "class"), "0x020000\n")
        write(os.path.join(dev, "vendor"), "0x8086\n")
        write(os.path.join(dev, "device"), "0x15f3\n")
        return self


def load(root, extra_env=None):
    """Import mochi-drivers with MOCHI_SYSROOT pointed at a fake PC."""
    env = {"MOCHI_SYSROOT": root,
           "MOCHI_DRIVERS_STATE": os.path.join(root, "etc/mochi/drivers.json"),
           "MOCHI_OLLAMA_ENV": os.path.join(root, "etc/mochi/ollama.env"),
           "MOCHI_DRIVERS_LOG": os.path.join(root, "var/log/mochi-drivers.log")}
    env.update(extra_env or {})
    old = {k: os.environ.get(k) for k in env}
    os.environ.update(env)
    try:
        loader = importlib.machinery.SourceFileLoader("mochi_drivers", TOOL)
        spec = importlib.util.spec_from_loader("mochi_drivers", loader)
        module = importlib.util.module_from_spec(spec)
        loader.exec_module(module)
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return module


def packages(p):
    """All package names a plan installs (URLs left out)."""
    names = []
    for _, argv in p["steps"]:
        if argv[:3] == ["dnf", "-y", "install"]:
            names += [a for a in argv[3:] if not a.startswith("http")]
    return names


def commands(p):
    return [argv[0] if argv[0] != "dnf" else "dnf " + " ".join(
        a for a in argv[3:] if not a.startswith("http")) for _, argv in p["steps"]]


class NvidiaTests(unittest.TestCase):
    def test_family_boundaries(self):
        m = load(FakePC().root)
        self.assertEqual(m.nvidia_family(0x128B), "kepler-or-older")      # GT 710
        self.assertEqual(m.nvidia_family(0x1381), "maxwell-pascal-volta")  # GTX 750
        self.assertEqual(m.nvidia_family(0x1C03), "maxwell-pascal-volta")  # GTX 1060 6GB
        self.assertEqual(m.nvidia_family(0x1D81), "maxwell-pascal-volta")  # Titan V
        self.assertEqual(m.nvidia_family(0x1E04), "turing-or-newer")       # RTX 2080 Ti
        self.assertEqual(m.nvidia_family(0x2184), "turing-or-newer")       # GTX 1660
        self.assertEqual(m.nvidia_family(0x2786), "turing-or-newer")       # RTX 4070
        self.assertEqual(m.nvidia_family(0x2B85), "turing-or-newer")       # RTX 5090

    def test_pascal_gets_580xx_legacy(self):
        pc = FakePC().gpu("0x10de", "0x1c03", "nouveau")
        m = load(pc.root)
        info = m.detect()
        self.assertEqual(info["gpus"][0]["family"], "maxwell-pascal-volta")
        self.assertIn("580xx", info["gpus"][0]["advice"])
        p = m.plan(info)
        self.assertEqual(packages(p), ["akmod-nvidia-580xx", "xorg-x11-drv-nvidia-580xx-cuda",
                                       "libva-nvidia-driver"])
        self.assertTrue(p["needs_restart"])
        self.assertFalse(p["mok_enrollment"])
        self.assertEqual(commands(p)[-1], "akmods")
        self.assertIn("rpmfusion-nonfree-release-45.noarch.rpm", " ".join(p["steps"][0][1]))

    def test_rtx_gets_current_driver(self):
        pc = FakePC().gpu("0x10de", "0x2786", "nouveau")
        p = load(pc.root).plan(load(pc.root).detect())
        self.assertEqual(packages(p), ["akmod-nvidia", "xorg-x11-drv-nvidia-cuda", "libva-nvidia-driver"])

    def test_kepler_keeps_nouveau(self):
        pc = FakePC().gpu("0x10de", "0x128b", "nouveau")
        m = load(pc.root)
        info = m.detect()
        self.assertIn("nouveau", info["gpus"][0]["advice"])
        self.assertEqual(m.plan(info)["steps"], [])

    def test_driver_already_running(self):
        pc = FakePC().gpu("0x10de", "0x2786", "nvidia")
        self.assertIn("installed and running", load(pc.root).detect()["gpus"][0]["advice"])

    def test_secure_boot_key_comes_before_driver(self):
        pc = FakePC(secure_boot=True).gpu("0x10de", "0x1c03", "nouveau")
        m = load(pc.root)
        info = m.detect()
        self.assertTrue(info["secure_boot"])
        p = m.plan(info)
        self.assertTrue(p["mok_enrollment"])
        order = commands(p)
        self.assertLess(order.index("kmodgenca"), order.index("mokutil"))
        driver = [i for i, c in enumerate(order) if "akmod-nvidia" in c][0]
        self.assertLess(order.index("mokutil"), driver, "key must exist before the first driver build")

    def test_secure_boot_without_nvidia_needs_no_key(self):
        pc = FakePC(secure_boot=True).gpu("0x8086", "0x9a49", "i915")
        p = load(pc.root).plan(load(pc.root).detect())
        self.assertFalse(p["mok_enrollment"])
        self.assertNotIn("mokutil", commands(p))

    def test_laptop_intel_plus_nvidia(self):
        pc = FakePC().gpu("0x8086", "0x9a49", "i915").gpu("0x10de", "0x2520", "nouveau", boot_vga=False)
        p = load(pc.root).plan(load(pc.root).detect())
        self.assertIn("intel-media-driver", packages(p))
        self.assertIn("akmod-nvidia", packages(p))


class AmdIntelTests(unittest.TestCase):
    def test_gfx_target_decoding(self):
        pc = FakePC().gpu("0x1002", "0x73bf", "amdgpu", gfx=100300).gpu("0x1002", "0x15bf", "amdgpu", gfx=110003)
        self.assertEqual(load(pc.root).amd_gfx_targets(), ["gfx1030", "gfx1103"])

    def test_gfx90a_hex_stepping(self):
        pc = FakePC().gpu("0x1002", "0x740c", "amdgpu", gfx=90010)
        self.assertEqual(load(pc.root).amd_gfx_targets(), ["gfx90a"])

    def test_rx6800_rocm_supported(self):
        pc = FakePC().gpu("0x1002", "0x73bf", "amdgpu", gfx=100300)
        m = load(pc.root)
        info = m.detect()
        self.assertEqual(info["gpus"][0]["rocm"], "supported")
        self.assertEqual(packages(m.plan(info)), ["mesa-va-drivers-freeworld"])
        p = m.plan(info, with_rocm=True)
        self.assertEqual(packages(p), ["mesa-va-drivers-freeworld", "ollama-rocm", "rocminfo"])
        self.assertFalse(p["needs_restart"])
        self.assertFalse(any(a[0] == "mochi-drivers" for _, a in p["steps"]))

    def test_rx6500_needs_override(self):
        pc = FakePC().gpu("0x1002", "0x743f", "amdgpu", gfx=100304)
        m = load(pc.root)
        info = m.detect()
        self.assertEqual(info["gpus"][0]["rocm"], "with-override")
        p = m.plan(info, with_rocm=True)
        self.assertEqual(p["steps"][-1][1],
                         ["mochi-drivers", "--write-ollama-env", "HSA_OVERRIDE_GFX_VERSION=10.3.0"])

    def test_rx5700_has_no_rocm(self):
        pc = FakePC().gpu("0x1002", "0x731f", "amdgpu", gfx=100100)
        m = load(pc.root)
        info = m.detect()
        self.assertEqual(info["gpus"][0]["rocm"], "unsupported")
        self.assertIn("Vulkan", info["gpus"][0]["advice"])
        p = m.plan(info, with_rocm=True)
        self.assertNotIn("ollama-rocm", packages(p))
        self.assertTrue(any("Vulkan" in n for n in p["notes"]))

    def test_intel_gets_full_codecs(self):
        pc = FakePC().gpu("0x8086", "0x9a49", "i915").other_device()
        m = load(pc.root)
        info = m.detect()
        self.assertEqual(len(info["gpus"]), 1, "network card is not a GPU")
        p = m.plan(info)
        self.assertEqual(packages(p), ["intel-media-driver"])
        self.assertFalse(p["needs_restart"])

    def test_mochi_iso_skips_what_it_already_has(self):
        # RPM Fusion and the AMD/Intel decoders come with the ISO: nothing to do
        # for those cards, and NVIDIA skips straight to the driver.
        pc = FakePC().mochi_iso().gpu("0x8086", "0x9a49", "i915")
        m = load(pc.root)
        self.assertEqual(m.plan(m.detect())["steps"], [])
        pc = FakePC().mochi_iso().gpu("0x1002", "0x73bf", "amdgpu", gfx=100300)
        m = load(pc.root)
        self.assertEqual(m.plan(m.detect())["steps"], [])
        pc = FakePC().mochi_iso().gpu("0x10de", "0x2786", "nouveau")
        m = load(pc.root)
        p = m.plan(m.detect())
        self.assertNotIn("rpmfusion", " ".join(" ".join(a) for _, a in p["steps"]))
        self.assertEqual(packages(p), ["akmod-nvidia", "xorg-x11-drv-nvidia-cuda", "libva-nvidia-driver"])

    def test_virtual_machine_graphics(self):
        pc = FakePC().gpu("0x1234", "0x1111", "bochs-drm")
        m = load(pc.root)
        info = m.detect()
        self.assertEqual(info["gpus"][0]["vendor"], "Virtual")
        self.assertIn("nothing to install", info["gpus"][0]["advice"])
        self.assertEqual(m.plan(info)["steps"], [])

    def test_no_gpu(self):
        m = load(FakePC().root)
        info = m.detect()
        self.assertEqual(info["gpus"], [])
        self.assertEqual(m.plan(info)["steps"], [])


class EnvFileTests(unittest.TestCase):
    def test_write_and_replace(self):
        pc = FakePC()
        m = load(pc.root)
        shipped = os.path.join(ROOT, "rootfs/etc/mochi/ollama.env")
        with open(shipped) as handle:
            original = handle.read()
        write(pc.path("etc/mochi/ollama.env"), original)
        m.write_ollama_env("HSA_OVERRIDE_GFX_VERSION=10.3.0")
        m.write_ollama_env("HSA_OVERRIDE_GFX_VERSION=11.0.0")
        with open(pc.path("etc/mochi/ollama.env")) as handle:
            now = handle.read()
        self.assertTrue(now.startswith(original), "comments and settings kept, nothing repeated")
        self.assertEqual(now[len(original):], "HSA_OVERRIDE_GFX_VERSION=11.0.0\n")

    def test_refuses_anything_else(self):
        m = load(FakePC().root)
        for bad in ["LD_PRELOAD=/tmp/x.so", "HSA_OVERRIDE_GFX_VERSION=10.3.0\nLD_PRELOAD=x",
                    "HSA_OVERRIDE_GFX_VERSION=$(reboot)"]:
            with self.assertRaises(SystemExit):
                m.write_ollama_env(bad)


@unittest.skipUnless(os.geteuid() == 0, "install needs root")
class InstallTests(unittest.TestCase):
    """Runs install with fake dnf/kmodgenca/mokutil/akmods that only log."""

    def setUp(self):
        self.bin = tempfile.TemporaryDirectory()
        self.calls = os.path.join(self.bin.name, "calls")
        for name in ["dnf", "kmodgenca", "akmods", "mokutil"]:
            script = os.path.join(self.bin.name, name)
            write(script, "#!/bin/sh\n"
                          f'echo "{name} $*" >> "{self.calls}"\n'
                          "case \"$1\" in --generate-hash=*) echo '$6$fakesalt$fakehash';; esac\n"
                          f'[ -n "$FAIL_ON" ] && [ "{name}" = "$FAIL_ON" ] && exit 1\n'
                          "exit 0\n")
            os.chmod(script, os.stat(script).st_mode | stat.S_IEXEC)
        self.path = os.environ["PATH"]
        os.environ["PATH"] = self.bin.name + os.pathsep + self.path

    def tearDown(self):
        os.environ["PATH"] = self.path
        os.environ.pop("FAIL_ON", None)

    def run_install(self, pc, with_rocm=False):
        m = load(pc.root)
        out = io.StringIO()
        with redirect_stdout(out):
            rc = m.install(m.detect(), with_rocm, assume_yes=True)
        calls = open(self.calls).read().splitlines() if os.path.exists(self.calls) else []
        return rc, out.getvalue(), calls

    def test_live_usb_refuses(self):
        rc, out, calls = self.run_install(FakePC(live=True).gpu("0x10de", "0x2786", "nouveau"))
        self.assertEqual(rc, 3)
        self.assertIn("Install Mochi OS first", out)
        self.assertEqual(calls, [])

    def test_secure_boot_install(self):
        pc = FakePC(secure_boot=True).gpu("0x10de", "0x1c03", "nouveau")
        rc, out, calls = self.run_install(pc)
        self.assertEqual(rc, 0, out)
        names = [c.split()[0] + (" " + c.split()[1] if c.startswith("mokutil") else "") for c in calls]
        self.assertEqual(names, ["dnf", "dnf", "kmodgenca", "mokutil --generate-hash=" + names[3].split("=", 1)[1],
                                 "mokutil --import", "dnf", "akmods"])
        importing = [c for c in calls if c.startswith("mokutil --import")][0]
        self.assertIn("--hash-file", importing)
        hash_file = importing.split("--hash-file ")[1]
        self.assertFalse(os.path.exists(hash_file), "password hash file must be removed")
        with open(pc.path("etc/mochi/drivers.json")) as handle:
            state = json.load(handle)
        self.assertTrue(state["ok"])
        self.assertRegex(state["mok_password"], r"^[2-9]{8}$")
        self.assertIn(state["mok_password"], out)
        self.assertIn("Restart", out)

    def test_failure_is_reported(self):
        os.environ["FAIL_ON"] = "akmods"
        pc = FakePC().gpu("0x10de", "0x2786", "nouveau")
        rc, out, _ = self.run_install(pc)
        self.assertEqual(rc, 5)
        self.assertIn("Something failed", out)
        with open(pc.path("etc/mochi/drivers.json")) as handle:
            self.assertFalse(json.load(handle)["ok"])

    def test_rocm_override_install(self):
        pc = FakePC().gpu("0x1002", "0x743f", "amdgpu", gfx=100304)
        rc, out, calls = self.run_install(pc, with_rocm=True)
        self.assertEqual(rc, 0, out)
        self.assertTrue(any("ollama-rocm" in c for c in calls))
        with open(pc.path("etc/mochi/ollama.env")) as handle:
            self.assertIn("HSA_OVERRIDE_GFX_VERSION=10.3.0", handle.read())

    def test_nothing_to_do(self):
        rc, out, calls = self.run_install(FakePC())
        self.assertEqual(rc, 0)
        self.assertIn("Nothing to install", out)
        self.assertEqual(calls, [])


class CliTests(unittest.TestCase):
    def test_detect_json_and_plan(self):
        pc = FakePC().gpu("0x10de", "0x1c03", "nouveau")
        env = {**os.environ, "MOCHI_SYSROOT": pc.root}
        out = subprocess.run([sys.executable, TOOL, "detect", "--json"], env=env,
                             capture_output=True, text=True, check=True).stdout
        self.assertEqual(json.loads(out)["gpus"][0]["family"], "maxwell-pascal-volta")
        out = subprocess.run([sys.executable, TOOL, "plan"], env=env,
                             capture_output=True, text=True, check=True).stdout
        self.assertIn("akmod-nvidia-580xx", out)
        out = subprocess.run([sys.executable, TOOL], env=env,
                             capture_output=True, text=True, check=True).stdout
        self.assertIn("580xx legacy driver", out)


def every_planned_package():
    """Every package any plan can install, for the package-existence check."""
    names = set()
    for pc, rocm in [(FakePC(secure_boot=True).gpu("0x10de", "0x1c03", "nouveau"), False),
                     (FakePC().gpu("0x10de", "0x2786", "nouveau"), False),
                     (FakePC().gpu("0x1002", "0x743f", "amdgpu", gfx=100304), True),
                     (FakePC().gpu("0x8086", "0x9a49", "i915"), False)]:
        m = load(pc.root)
        names.update(packages(m.plan(m.detect(), with_rocm=rocm)))
    return sorted(names)


if __name__ == "__main__":
    if sys.argv[1:] == ["--list-packages"]:
        print("\n".join(every_planned_package()))
    else:
        unittest.main()
