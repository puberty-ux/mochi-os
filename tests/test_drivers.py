"""Tests for mochi-drivers, using a fake /sys, /proc and firmware."""

import atexit
import importlib.machinery
import importlib.util
import io
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(ROOT, "rootfs/usr/bin/mochi-drivers")
KERNEL = "7.3.11-300.fc45"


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
                  f"simd_count 64\ngfx_target_version {gfx}\ndevice_id {int(device, 16)}\n")
            self.kfd += 1
        return self

    def mochi_iso(self):
        """What the Mochi ISO ships: RPM Fusion repos and both video decoders."""
        write(self.path("usr/share/dnf5/repos.d/rpmfusion-nonfree.repo"), "[rpmfusion-nonfree]\n")
        write(self.path("usr/lib64/dri-freeworld/radeonsi_drv_video.so"), "")
        write(self.path("usr/lib64/dri-nonfree/iHD_drv_video.so"), "")
        return self

    def driver(self, kernel=KERNEL + ".x86_64"):
        """NVIDIA's driver, built for this kernel."""
        write(self.path(f"lib/modules/{kernel}/extra/nvidia-580xx/nvidia.ko.xz"), "")
        return self

    def boot_menu(self, *versions):
        """The lines that Fedora's kernel packages put into the boot menu."""
        for v in versions:
            write(self.path(f"boot/loader/entries/0123abcd-{v}.x86_64.conf"),
                  f"title Mochi OS ({v}.x86_64) 45\nversion {v}.x86_64\nlinux /vmlinuz-{v}.x86_64\ninitrd /initramfs-{v}.x86_64.img $tuned_initrd\n"
                  "options root=UUID=1234 ro rhgb quiet $tuned_params rd.driver.blacklist=nouveau,nova_core modprobe.blacklist=nouveau,nova_core\ngrub_users $grub_users\n")
        write(self.path("boot/loader/entries/0123abcd-0-rescue.conf"), "title Mochi OS (0-rescue)\nversion 0-rescue\nlinux /vmlinuz-0-rescue\ninitrd /initramfs-0-rescue.img\noptions ro\n")
        os.makedirs(self.path("boot/grub2"), exist_ok=True)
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
           "MOCHI_DRIVERS_LOG": os.path.join(root, "var/log/mochi-drivers.log"),
           "MOCHI_DRIVERS_PROGRESS": os.path.join(root, "run/mochi/drivers.json"),
           "MOCHI_BOOT": os.path.join(root, "boot")}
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


os.environ["MOCHI_KERNEL"] = KERNEL + ".x86_64"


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
        self.assertEqual(packages(p), ["kernel-devel-" + KERNEL, "akmods", "mokutil", "akmod-nvidia-580xx", "xorg-x11-drv-nvidia-580xx-cuda",
                                       "libva-nvidia-driver"])
        # Signed also where Secure Boot is off: whoever switches it on later would have a driver that never starts again.
        order = commands(p)
        self.assertLess(order.index("kmodgenca"), [i for i, c in enumerate(order) if "akmod-nvidia" in c][0])
        self.assertNotIn("mokutil", order)
        self.assertTrue(p["needs_restart"])
        self.assertFalse(p["mok_enrollment"])
        # built for exactly this kernel, looked at whether it is really there, and a way back in the boot menu
        self.assertEqual([argv for _, argv in p["steps"]][-3:], [["akmods", "--force", "--kernels", KERNEL + ".x86_64"], ["mochi-drivers", "--built", KERNEL + ".x86_64"], ["mochi-drivers", "--way-back"]])
        self.assertIn("rpmfusion-nonfree-release-45.noarch.rpm", " ".join(p["steps"][0][1]))

    def test_rtx_gets_current_driver(self):
        pc = FakePC().gpu("0x10de", "0x2786", "nouveau")
        p = load(pc.root).plan(load(pc.root).detect())
        self.assertEqual(packages(p), ["kernel-devel-" + KERNEL, "akmods", "mokutil", "akmod-nvidia", "xorg-x11-drv-nvidia-cuda", "libva-nvidia-driver"])

    def test_headers_of_an_older_kernel_are_gone(self):
        # Fedora's shelves hold the newest kernel only: then that one comes along, and the present one stays beside it.
        pc = FakePC().mochi_iso().gpu("0x10de", "0x1c82", "nouveau")
        m = load(pc.root)
        info = m.detect()
        info["kernel_for"] = "7.4.2-300.fc45.x86_64"
        p = m.plan(info)
        self.assertEqual(p["steps"][0][1], ["dnf", "-y", "install", "kernel-7.4.2-300.fc45", "kernel-modules-extra-7.4.2-300.fc45", "kernel-devel-7.4.2-300.fc45"])
        self.assertIn("The one that runs now stays", p["steps"][0][0])
        self.assertIn(["akmods", "--force", "--kernels", "7.4.2-300.fc45.x86_64"], [argv for _, argv in p["steps"]])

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
        self.assertEqual(load(pc.root).amd_gfx_targets(), [(0x73bf, "gfx1030"), (0x15bf, "gfx1103")])
        self.assertEqual([g["gfx_target"] for g in load(pc.root).detect()["gpus"]], ["gfx1030", "gfx1103"])

    def test_an_old_card_beside_a_new_one(self):
        # The old one isn't in the list of cards that can calculate: the new one's target must not end up with it.
        pc = FakePC().gpu("0x1002", "0x683f", "radeon").gpu("0x1002", "0x73ff", "amdgpu", gfx=100302)
        old, new = load(pc.root).detect()["gpus"]
        self.assertNotIn("gfx_target", old)
        self.assertEqual((new["gfx_target"], new["rocm"], new["hsa_override"]), ("gfx1032", "with-override", "10.3.0"))

    def test_a_kernel_that_does_not_name_the_card(self):
        pc = FakePC().gpu("0x1002", "0x73bf", "amdgpu", gfx=100300)
        write(pc.path("sys/class/kfd/kfd/topology/nodes/1/properties"), "gfx_target_version 100300\n")
        self.assertEqual(load(pc.root).detect()["gpus"][0]["gfx_target"], "gfx1030")

    def test_gfx90a_hex_stepping(self):
        pc = FakePC().gpu("0x1002", "0x740c", "amdgpu", gfx=90010)
        self.assertEqual(load(pc.root).amd_gfx_targets(), [(0x740c, "gfx90a")])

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

    def test_old_intel_chips_have_a_decoder_of_their_own(self):
        # Intel's own list: the media driver begins with Broadwell, without Cherry Trail.
        old = {"0x0112": "Core i7-2700K", "0x0166": "Ivy Bridge", "0x0412": "Haswell", "0x0a16": "Haswell, laptop", "0x0f31": "Bay Trail", "0x22b0": "Cherry Trail", "0x0046": "Ironlake", "0x2e32": "G41"}
        new = {"0x1616": "Broadwell", "0x1912": "Skylake", "0x5a85": "Apollo Lake", "0x3e92": "Coffee Lake", "0x9a49": "Tiger Lake", "0x56a0": "Arc A770", "0xe20b": "Arc B580", "0x64a0": "Lunar Lake"}
        for wanted, chips in (("libva-intel-driver", old), ("intel-media-driver", new)):
            for chip, name in chips.items():
                m = load(FakePC().gpu("0x8086", chip, "i915").root)
                self.assertEqual(packages(m.plan(m.detect())), [wanted], name)
        m = load(FakePC().mochi_iso().gpu("0x8086", "0x0112", "i915").root)
        self.assertEqual(packages(m.plan(m.detect())), ["libva-intel-driver"], "what the ISO has is for newer ones")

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
        self.assertEqual(packages(p), ["kernel-devel-" + KERNEL, "akmods", "mokutil", "akmod-nvidia", "xorg-x11-drv-nvidia-cuda", "libva-nvidia-driver"])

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
class WayBackTests(unittest.TestCase):
    def test_lines_for_the_boot_menu(self):
        pc = FakePC().boot_menu("7.2.11-300.fc45", "7.10.1-200.fc45")
        m = load(pc.root)
        place = pc.path("boot/grub2/custom.cfg")
        m.way_back()
        text = open(place).read()
        self.assertEqual(re.findall(r"^menuentry '(.*?)'", text, re.MULTILINE),
                         ["Mochi OS with the open graphics driver (7.10.1-200.fc45.x86_64)", "Mochi OS with the open graphics driver (7.2.11-300.fc45.x86_64)"], "the newest first, no rescue")
        line = next(l.strip() for l in text.splitlines() if "vmlinuz-7.10.1" in l)
        self.assertEqual(line, "linux /vmlinuz-7.10.1-200.fc45.x86_64 root=UUID=1234 ro rhgb quiet $tuned_params "
                               "rd.driver.blacklist=nvidia,nvidia_drm,nvidia_modeset,nvidia_uvm modprobe.blacklist=nvidia,nvidia_drm,nvidia_modeset,nvidia_uvm")
        self.assertIn("  initrd /initramfs-7.10.1-200.fc45.x86_64.img $tuned_initrd\n", text)
        self.assertEqual(os.stat(place).st_mode & 0o777, 0o600)
        if shutil.which("grub2-script-check"):
            subprocess.run(["grub2-script-check", place], check=True)
        m.way_back()
        self.assertEqual(open(place).read(), text, "again: the same")
        m.way_back(remove=True)
        self.assertFalse(os.path.exists(place))

    def test_somebody_elses_lines_stay(self):
        pc = FakePC().boot_menu(KERNEL)
        m = load(pc.root)
        place = pc.path("boot/grub2/custom.cfg")
        write(place, "set timeout=9\nmenuentry 'Mine' { chainloader +1 }\n")
        m.way_back()
        self.assertTrue(open(place).read().startswith("set timeout=9\nmenuentry 'Mine' { chainloader +1 }\n# Mochi OS"))
        m.way_back(remove=True)
        self.assertEqual(open(place).read(), "set timeout=9\nmenuentry 'Mine' { chainloader +1 }\n")

    def test_no_boot_menu(self):
        m = load(FakePC().root)
        self.assertEqual(m.way_back(), [])


class ExplainTests(unittest.TestCase):
    def test_pascal(self):
        m = load(FakePC().gpu("0x10de", "0x1c82", "nouveau").root)
        e = m.explain(m.detect())
        self.assertEqual((e["driver"], e["card"], e["family"]), ("NVIDIA 580xx", "0x1c82", "maxwell-pascal-volta"))
        self.assertIn("left behind", " ".join(e["good"]))
        self.assertNotIn("Secure Boot", " ".join(e["steps"]))
        self.assertIn(f"({KERNEL}.x86_64) stays installed", e["back"][0])
        self.assertIn("“Mochi OS with the open graphics driver”", " ".join(e["back"]))

    def test_secure_boot_is_explained(self):
        m = load(FakePC(secure_boot=True).gpu("0x10de", "0x2786", "nouveau").root)
        e = m.explain(m.detect())
        self.assertEqual(e["driver"], "NVIDIA")
        self.assertIn("“Enroll MOK”", " ".join(e["steps"]))
        self.assertNotIn("left behind", " ".join(e["good"]))

    def test_nothing_to_explain(self):
        for pc in (FakePC(), FakePC().gpu("0x1002", "0x73bf", "amdgpu", gfx=100300), FakePC().gpu("0x10de", "0x128b", "nouveau")):
            m = load(pc.root)
            self.assertEqual(m.explain(m.detect()), {})


class WindowTests(unittest.TestCase):
    """mochi_drivers: what the windows of Settings and Mochi AI know."""

    def setUp(self):
        sys.path.insert(0, os.path.join(ROOT, "rootfs/usr/share/mochi/python"))
        import mochi_drivers
        self.md = mochi_drivers
        self.folder = tempfile.TemporaryDirectory()
        self.md.PROGRESS = os.path.join(self.folder.name, "drivers.json")

    def tearDown(self):
        self.folder.cleanup()

    def test_how_far_it_is(self):
        self.assertEqual(self.md.going_on(), {})
        job = {"doing": "install", "says": "Building", "part": .5, "pid": os.getpid(), "done": False, "error": None}
        write(self.md.PROGRESS, json.dumps(job))
        self.assertEqual(self.md.going_on(), job)
        write(self.md.PROGRESS, json.dumps({**job, "pid": 2 ** 22 + 1}))
        self.assertEqual((self.md.going_on()["done"], self.md.going_on()["error"]), (True, "It was interrupted. Try again."))

    def test_there_are_words_for_every_reason(self):
        with open(TOOL) as fh:
            tool = fh.read()
        self.assertEqual(set(re.findall(r'"(restart|open|kernel|key|other)"', tool)), set(self.md.WHY))

    def test_it_says_why_it_does_not_run(self):
        pc = FakePC(secure_boot=True).mochi_iso().gpu("0x10de", "0x1c82", "nouveau")
        m = load(pc.root)
        m.nvidia_packages = lambda: {"akmod-nvidia-580xx": "580.196.07", "xorg-x11-drv-nvidia-580xx": "580.196.07"}
        self.assertEqual(m.detect()["nvidia"], {"installed": True, "version": "580.196.07", "built": False, "runs": False, "why": "kernel"})
        self.assertIn("akmods", [c.split()[0] for c in commands(m.plan(m.detect()))], "then it is built")
        write(pc.path(f"lib/modules/{KERNEL}.x86_64/extra/nvidia-580xx/nvidia.ko.xz"), "")
        self.assertEqual(m.detect()["nvidia"]["why"], "key")
        self.assertIn("580.196.07 is installed, but not in use", m.detect()["gpus"][0]["advice"])
        self.assertEqual(m.plan(m.detect())["steps"], [], "installing it once more helps nobody")
        write(pc.path("proc/cmdline"), f"ro quiet modprobe.blacklist={m.NVIDIA_OFF}")
        self.assertEqual(m.detect()["nvidia"]["why"], "open")
        m.write_state(ok=True)
        self.assertEqual(m.detect()["nvidia"]["why"], "restart")
        os.makedirs(pc.path("sys/module/nvidia"))
        self.assertEqual((m.detect()["nvidia"]["runs"], m.detect()["nvidia"]["why"]), (True, ""))


class InstallTests(unittest.TestCase):
    """Runs install and remove with pretend tools that note how they were called. dnf remembers what is installed, akmods puts
    a module where the real one does; FAIL_ON=tool makes one fail, LIES=1 makes akmods say that all is well without a module."""

    def setUp(self):
        self.bin = tempfile.TemporaryDirectory()
        self.calls, self.there = os.path.join(self.bin.name, "calls"), os.path.join(self.bin.name, "installed")
        write(self.there, "nvidia-gpu-firmware\nbash\n")
        extra = {
            "dnf": 'case "$*" in *repoquery*latest*) echo "$NEWEST";; *repoquery*) echo "$HEADERS";; "-y remove "*) grep -v "^bash\\|firmware" "$THERE" > /dev/null; printf "nvidia-gpu-firmware\\nbash\\n" > "$THERE";;\n'
                   '  "-y install "*) for a in "$@"; do case "$a" in *nvidia*) echo "$a" >> "$THERE";; esac; done;; esac\n',
            "rpm": 'cat "$THERE"\n',
            "akmods": '[ -z "$LIES$FAIL_ON" ] && mkdir -p "$ROOT/lib/modules/$3/extra/nvidia" && touch "$ROOT/lib/modules/$3/extra/nvidia/nvidia.ko.xz"\n',
            # KEY_IS: what it says about the driver's key (mokutil 0.7.2, print_skip_message)
            "mokutil": "case \"$1\" in --generate-hash=*) echo '$6$fakesalt$fakehash';; --test-key) echo \"$2 ${KEY_IS:-is not enrolled}\";; esac\n",
            # SIGNED_BY: the number of the key that signed the driver. Building it anew signs it with the one that is there.
            "modinfo": '[ -z "$SIGNED_BY$(cat "$ROOT/signed" 2> /dev/null)" ] || echo "${SIGNED_BY:-0A:1B:2C}"\n',
            "openssl": 'echo "serial=0A1B2C"\n'}
        extra["akmods"] += 'case "$*" in *--rebuild*) echo yes > "$ROOT/signed";; esac\n'
        for name in ["dnf", "rpm", "kmodgenca", "akmods", "mokutil", "grubby", "dracut", "grub2-editenv", "modinfo", "openssl"]:
            script = os.path.join(self.bin.name, name)
            write(script, "#!/bin/sh\n" + ("" if name == "rpm" else f'echo "{name} $*" >> "{self.calls}"\n') + f'[ "{name}" = "$FAIL_ON" ] && exit 1\n' + extra.get(name, "") + "exit 0\n")
            os.chmod(script, os.stat(script).st_mode | stat.S_IEXEC)
        self.env = dict(os.environ)
        os.environ.update(PATH=self.bin.name + os.pathsep + os.environ["PATH"], THERE=self.there, HEADERS=KERNEL + ".x86_64", NEWEST="7.4.2-300.fc45.x86_64")

    def tearDown(self):
        os.environ.clear()
        os.environ.update(self.env)
        self.bin.cleanup()

    def run_install(self, pc, with_rocm=False, what="install"):
        os.environ["ROOT"] = pc.root
        m = load(pc.root)
        out = io.StringIO()
        with redirect_stdout(out):
            rc = m.install(m.detect(), with_rocm, assume_yes=True) if what == "install" else m.trust(m.detect()) if what == "trust" else m.remove(m.detect(), True)
        calls = open(self.calls).read().splitlines() if os.path.exists(self.calls) else []
        return rc, out.getvalue(), calls

    def said(self, pc):
        with open(pc.path("run/mochi/drivers.json")) as handle:
            return json.load(handle)

    def test_live_usb_refuses(self):
        rc, out, calls = self.run_install(FakePC(live=True).gpu("0x10de", "0x2786", "nouveau"))
        self.assertEqual(rc, 3)
        self.assertIn("Install Mochi OS first", out)
        self.assertEqual(calls, [])

    def test_secure_boot_install(self):
        pc = FakePC(secure_boot=True).gpu("0x10de", "0x1c03", "nouveau")
        rc, out, calls = self.run_install(pc)
        self.assertEqual(rc, 0, out)
        names = [re.sub(r"=.*", "", " ".join(c.split()[:2])) if c.startswith("mokutil") else c.split()[0] for c in calls if "repoquery" not in c]
        self.assertEqual(names, ["dnf", "dnf", "dnf", "kmodgenca", "mokutil --test-key", "mokutil --generate-hash", "mokutil --import", "dnf", "akmods"])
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
        self.assertEqual({k: self.said(pc)[k] for k in ("done", "error", "restart", "mok")}, {"done": True, "error": None, "restart": True, "mok": state["mok_password"]})

    def test_a_key_that_the_pc_trusts_already(self):
        # mokutil says "SKIP" and that all is well, and no blue screen comes: then nobody may be sent to one with a number.
        for words in ("is already enrolled", "is already in db", "is already in the built-in trusted keyring"):
            os.environ["KEY_IS"] = words
            pc = FakePC(secure_boot=True).mochi_iso().gpu("0x10de", "0x1c82", "nouveau")
            rc, out, calls = self.run_install(pc)
            self.assertEqual(rc, 0, out)
            self.assertFalse([c for c in calls if "--import" in c], words)
            self.assertIn("There will be no blue screen", out)
            self.assertEqual((self.said(pc)["mok"], self.said(pc)["restart"]), (None, True))
            self.assertNotIn("mok_password", json.load(open(pc.path("etc/mochi/drivers.json"))))
            os.unlink(self.calls)

    def test_asked_twice_before_the_restart(self):
        # mokutil keeps the first request, and its number, and says that all is well. The number that Mochi shows must be the one that counts.
        os.environ["KEY_IS"] = "is already in the enrollment request"
        pc = FakePC(secure_boot=True).mochi_iso().gpu("0x10de", "0x1c82", "nouveau")
        rc, out, calls = self.run_install(pc)
        self.assertEqual(rc, 0, out)
        order = [c.split()[1].partition("=")[0] for c in calls if c.startswith("mokutil")]
        self.assertEqual(order, ["--test-key", "--revoke-import", "--generate-hash", "--import"])
        self.assertIn(self.said(pc)["mok"], [c for c in calls if "--generate-hash" in c][0])

    def test_no_blue_screen_after_a_failed_build(self):
        os.environ["FAIL_ON"] = "akmods"
        pc = FakePC(secure_boot=True).mochi_iso().gpu("0x10de", "0x1c82", "nouveau")
        rc, out, calls = self.run_install(pc)
        self.assertEqual((rc, self.said(pc)["mok"]), (5, None), out)
        self.assertEqual([c.split()[1] for c in calls if c.startswith("mokutil")][-1], "--revoke-import")

    def test_trust_what_is_signed(self):
        os.environ["SIGNED_BY"] = "0A:1B:2C"
        pc = FakePC(secure_boot=True).mochi_iso().gpu("0x10de", "0x1c82", "nouveau").driver()
        rc, out, calls = self.run_install(pc, what="trust")
        self.assertEqual(rc, 0, out)
        self.assertFalse([c for c in calls if c.startswith("akmods")], "nothing has to be built")
        self.assertRegex(self.said(pc)["mok"], r"^[2-9]{8}$")

    def test_secure_boot_was_switched_on_later(self):
        # Nobody signed that driver, or another key did: trusting the present one alone would change nothing, for ever.
        for signer in ("", "77:88:99"):
            os.environ["SIGNED_BY"] = signer
            pc = FakePC(secure_boot=True).mochi_iso().gpu("0x10de", "0x1c82", "nouveau").driver()
            m = load(pc.root)
            self.assertFalse(m.signed(KERNEL + ".x86_64"))
            if signer:
                os.environ["SIGNED_BY"] = ""
            rc, out, calls = self.run_install(pc, what="trust")
            self.assertEqual(rc, 0, out)
            names = [c.split()[0] if not c.startswith("mokutil") else c.split()[1].partition("=")[0] for c in calls]
            self.assertLess(names.index("kmodgenca"), names.index("akmods"))
            self.assertLess(names.index("akmods"), names.index("--import"))
            self.assertIn(f"akmods --force --rebuild --kernels {KERNEL}.x86_64", calls)
            self.assertRegex(self.said(pc)["mok"], r"^[2-9]{8}$")
            os.unlink(self.calls)

    def test_built_anew_and_still_not_signed(self):
        os.environ["SIGNED_BY"] = "77:88:99"
        pc = FakePC(secure_boot=True).mochi_iso().gpu("0x10de", "0x1c82", "nouveau").driver()
        rc, out, calls = self.run_install(pc, what="trust")
        self.assertEqual(rc, 5, out)
        self.assertIn("Look whether it is signed", self.said(pc)["error"])
        self.assertFalse([c for c in calls if "--import" in c])

    def test_the_key_is_not_the_reason(self):
        os.environ.update(SIGNED_BY="0A:1B:2C", KEY_IS="is already enrolled")
        pc = FakePC(secure_boot=True).mochi_iso().gpu("0x10de", "0x1c82", "nouveau").driver()
        rc, out, calls = self.run_install(pc, what="trust")
        self.assertEqual((rc, self.said(pc)["mok"], self.said(pc)["restart"]), (5, None, False), out)
        self.assertIn("Secure Boot isn't what keeps it from starting", self.said(pc)["error"])

    def test_a_pc_that_needs_safe_graphics(self):
        # Installed with safe graphics: the installer keeps the word "nomodeset". NVIDIA's package takes it out of the normal lines (its own script, 580xx and 620).
        # Without it the open driver would show nothing on this PC: neither the way back nor taking the driver away may forget that.
        pc = FakePC().mochi_iso().boot_menu(KERNEL).gpu("0x10de", "0x1c82", "nouveau")
        line = pc.path(f"boot/loader/entries/0123abcd-{KERNEL}.x86_64.conf")
        text = open(line).read()
        write(line, text.replace("rhgb quiet", "rhgb quiet nomodeset"))
        os.environ["LINE"] = line
        dnf = open(os.path.join(self.bin.name, "dnf")).read()
        write(os.path.join(self.bin.name, "dnf"), dnf.replace("exit 0\n", 'case "$*" in *akmod-nvidia*) sed -i "s/ nomodeset//" "$LINE";; esac\nexit 0\n'))
        rc, out, calls = self.run_install(pc)
        self.assertEqual(rc, 0, out)
        self.assertNotIn("nomodeset", open(line).read(), "the normal line starts NVIDIA's driver")
        back = open(pc.path("boot/grub2/custom.cfg")).read()
        self.assertIn(" nomodeset rd.driver.blacklist=nvidia", back)
        load(pc.root).way_back()                                                        # a new kernel: made anew
        self.assertEqual(open(pc.path("boot/grub2/custom.cfg")).read(), back)
        rc, out, calls = self.run_install(pc, what="remove")
        self.assertEqual(rc, 0, out)
        self.assertIn("grubby --update-kernel=ALL --args=nomodeset", calls)
        self.assertFalse(os.path.exists(pc.path("etc/mochi/drivers.json")))

    def test_the_way_back_is_there_after_the_install(self):
        pc = FakePC().mochi_iso().boot_menu(KERNEL).gpu("0x10de", "0x1c82", "nouveau")
        rc, out, calls = self.run_install(pc)
        self.assertEqual(rc, 0, out)
        self.assertIn("grub2-editenv - set menu_show_once=1", calls)
        self.assertIn("with the open graphics driver", open(pc.path("boot/grub2/custom.cfg")).read())
        # and away again with it, in one go
        rc, out, calls = self.run_install(pc, what="remove")
        self.assertEqual(rc, 0, out)
        gone = [c for c in calls if c.startswith("dnf -y remove")][0]
        self.assertEqual(sorted(gone.split()[3:]), ["akmod-nvidia-580xx", "libva-nvidia-driver", "xorg-x11-drv-nvidia-580xx-cuda"])
        self.assertTrue([c for c in calls if c.startswith("grubby --update-kernel=ALL --remove-args rd.driver.blacklist=nouveau")])
        self.assertFalse([c for c in calls if "nomodeset" in c], "this PC never needed safe graphics")
        self.assertFalse(os.path.exists(pc.path("boot/grub2/custom.cfg")))
        self.assertFalse(os.path.exists(pc.path("etc/mochi/drivers.json")))
        self.assertEqual((self.said(pc)["doing"], self.said(pc)["done"], self.said(pc)["restart"]), ("remove", True, True))
        rc, out, _ = self.run_install(pc, what="remove")
        self.assertEqual((rc, out), (0, "There is no NVIDIA driver to remove.\n"))

    def test_akmods_says_all_is_well_but_there_is_no_driver(self):
        # It ends with 0 also when a build failed.
        os.environ["LIES"] = "1"
        pc = FakePC().mochi_iso().boot_menu(KERNEL).gpu("0x10de", "0x1c82", "nouveau")
        rc, out, calls = self.run_install(pc)
        self.assertEqual(rc, 5)
        self.assertIn("The driver goes away again", out)
        self.assertTrue([c for c in calls if c.startswith("dnf -y remove akmod-nvidia-580xx")], calls)
        self.assertFalse(os.path.exists(pc.path("boot/grub2/custom.cfg")))
        self.assertIn("Look whether it was built", self.said(pc)["error"])
        self.assertFalse(self.said(pc)["restart"])

    def test_the_newest_kernel_comes_along(self):
        os.environ["HEADERS"] = ""
        pc = FakePC().mochi_iso().boot_menu(KERNEL).gpu("0x10de", "0x1c82", "nouveau")
        rc, out, calls = self.run_install(pc)
        self.assertEqual(rc, 0, out)
        self.assertIn("dnf -y install kernel-7.4.2-300.fc45 kernel-modules-extra-7.4.2-300.fc45 kernel-devel-7.4.2-300.fc45", calls)
        self.assertIn("akmods --force --kernels 7.4.2-300.fc45.x86_64", calls)

    def test_failure_is_reported(self):
        os.environ["FAIL_ON"] = "akmods"
        pc = FakePC().gpu("0x10de", "0x2786", "nouveau")
        rc, out, _ = self.run_install(pc)
        self.assertEqual(rc, 5)
        self.assertIn("Something failed", out)
        with open(pc.path("etc/mochi/drivers.json")) as handle:
            self.assertFalse(json.load(handle)["ok"])
        self.assertEqual(open(self.there).read().split(), ["nvidia-gpu-firmware", "bash"], "and it is as before")
        self.assertIn("didn't work. Nothing was changed", self.said(pc)["error"])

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
                     (FakePC().gpu("0x8086", "0x9a49", "i915"), False), (FakePC().gpu("0x8086", "0x0112", "i915"), False)]:
        m = load(pc.root)
        names.update(packages(m.plan(m.detect(), with_rocm=rocm)))
    return sorted(n.removesuffix("-" + KERNEL) for n in names)


if __name__ == "__main__":
    if sys.argv[1:] == ["--list-packages"]:
        print("\n".join(every_planned_package()))
    else:
        unittest.main()
