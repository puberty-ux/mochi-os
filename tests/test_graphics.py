"""Tests for mochi_graphics and mochi-graphics: which card gets which treatment, what
happens after crashes, and whether the picture test sees what it should. Fake /sys and
/dev/dri; no graphics card and no screen needed."""

import atexit
import ctypes
import errno
import json
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PYDIR = os.path.join(ROOT, "rootfs/usr/share/mochi/python")
TOOL = os.path.join(ROOT, "rootfs/usr/bin/mochi-graphics")
sys.path.insert(0, PYDIR)

import mochi_graphics as g  # noqa: E402

IN_ONE_GO = {"amdgpu": True, "i915": True, "xe": True, "nvidia": True, "virtio_gpu": True, "bochs-drm": True,
             "nouveau": False, "radeon": False}


# What mochi-session hears on the owner's PC (GTX 1050 Ti, nouveau).
OWNERS = ["MOCHI_POINTER=desktop", "MOCHI_GLASS=light", "GSK_RENDERER=gl"]


class PC:
    """A temporary /sys, /dev/dri, home and library folder."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="mochi-pc-")
        atexit.register(shutil.rmtree, self.root, True)
        self.home = os.path.join(self.root, "home")
        os.makedirs(os.path.join(self.root, "sys/class/drm"))
        os.makedirs(os.path.join(self.root, "dri"))
        self.put("lib/libgallium-26.3.2.so")
        self.put("lib/libgtk-4.so.1.2400.2")
        self.count = 0

    def put(self, path, text=""):
        path = os.path.join(self.root, path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as fh:
            fh.write(text)
        return path

    def card(self, driver, vendor=0x10de, device=0x1c82, main=True, screens=("HDMI-A-1",)):
        name, self.count = f"card{self.count}", self.count + 1
        dev = f"sys/devices/{name}"
        self.put(dev + "/vendor", f"0x{vendor:04x}\n")
        self.put(dev + "/device", f"0x{device:04x}\n")
        self.put(dev + "/boot_vga", "1\n" if main else "0\n")
        if driver:
            os.makedirs(os.path.join(self.root, "sys/drivers", driver), exist_ok=True)
            os.symlink(os.path.join(self.root, "sys/drivers", driver), os.path.join(self.root, dev, "driver"))
        os.makedirs(os.path.join(self.root, "sys/class/drm", name))
        os.symlink(os.path.join(self.root, dev), os.path.join(self.root, "sys/class/drm", name, "device"))
        for s in ("HDMI-A-1", "DP-1"):
            self.put(f"sys/class/drm/{name}-{s}/status", "connected\n" if s in screens else "disconnected\n")
        self.put(f"dri/{name}")
        self.put(f"dri/renderD{128 + self.count - 1}")
        return self

    def settings(self, **prefs):
        self.put("home/.config/mochi/shell.json", json.dumps({"version": 2, **prefs}))
        return self

    @property
    def env(self):
        return {"HOME": self.home, "MOCHI_SYSFS": os.path.join(self.root, "sys"), "MOCHI_DRI_DIR": os.path.join(self.root, "dri"),
                "MOCHI_LIB_DIR": os.path.join(self.root, "lib")}


class Graphics(unittest.TestCase):
    def setUp(self):
        self.pc = PC()
        self.answers = dict(IN_ONE_GO)
        env = mock.patch.dict(os.environ, self.pc.env)
        env.start()
        self.addCleanup(env.stop)
        for name in ("XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME", "AQ_NO_ATOMIC", "GSK_RENDERER"):
            os.environ.pop(name, None)
        for name, value in (("SYSFS", self.pc.env["MOCHI_SYSFS"]), ("DRI", self.pc.env["MOCHI_DRI_DIR"]), ("LIBS", self.pc.env["MOCHI_LIB_DIR"])):
            patch = mock.patch.object(g, name, value)
            patch.start()
            self.addCleanup(patch.stop)

        def ask(node, wait=1.0):
            driver = os.path.realpath(os.path.join(g.SYSFS, "class/drm", os.path.basename(node), "device/driver"))
            return self.answers.get(os.path.basename(driver))
        patch = mock.patch.object(g, "atomic", ask)
        self.really_ask = g.atomic
        patch.start()
        self.addCleanup(patch.stop)

    def choice(self):
        got = g.now()
        return got["pointer"][0], got["drawing"][0]

    # ---- which card gets what
    def test_the_owners_pc(self):
        """GTX 1050 Ti with the open driver: Hyprland draws the pointer, OpenGL the apps, and there is less to soften."""
        self.pc.card("nouveau")
        self.assertEqual(self.choice(), ("desktop", "gl"))
        self.assertIn("nouveau", g.now()["pointer"][1])
        self.assertIn("rings and shadows", g.now()["drawing"][1])
        self.assertEqual(g.now()["glass"], ("light", "the open NVIDIA driver can't run a card of this age at full speed"))

    def test_everyone_else_keeps_the_usual_way(self):
        for driver, vendor, device in (("nvidia", 0x10de, 0x1c82), ("nvidia", 0x10de, 0x2684), ("amdgpu", 0x1002, 0x73bf),
                                       ("i915", 0x8086, 0x0126), ("xe", 0x8086, 0xe20b), ("virtio_gpu", 0x1af4, 0x1050)):
            with self.subTest(driver=driver, device=hex(device)):
                self.pc = PC().card(driver, vendor, device)
                with mock.patch.object(g, "SYSFS", self.pc.env["MOCHI_SYSFS"]):
                    self.assertEqual(self.choice(), ("card", ""))
                    self.assertFalse(g.now()["known"])
                    self.assertEqual(g.now()["glass"][0], "")

    def test_old_amd_only_gets_the_pointer(self):
        self.pc.card("radeon", 0x1002, 0x6798)
        self.assertEqual(self.choice(), ("desktop", ""))

    def test_newer_nvidia_with_the_open_driver_keeps_vulkan(self):
        self.pc.card("nouveau", 0x10de, 0x2684)
        self.assertEqual(self.choice(), ("desktop", ""))
        self.assertEqual(g.now()["glass"][0], "", "from Turing on this driver runs a card at full speed")

    def test_a_later_kernel_changes_the_pointer_by_itself(self):
        self.pc.card("nouveau")
        self.answers["nouveau"] = True                     # kernel 7.4 and later
        self.assertEqual(self.choice(), ("card", "gl"))

    def test_only_cards_with_a_screen_count_for_the_pointer(self):
        """A laptop: Intel shows the picture, the NVIDIA card only helps out."""
        self.pc.card("i915", 0x8086, 0x9a49).card("nouveau", main=False, screens=())
        self.assertEqual(self.choice(), ("card", ""))

    def test_a_second_screen_on_an_old_driver_counts(self):
        self.pc.card("amdgpu", 0x1002, 0x73bf).card("nouveau", main=False, screens=("DP-1",))
        self.assertEqual(self.choice(), ("desktop", ""))

    def test_a_pc_without_any_card(self):
        self.assertEqual(self.choice(), ("card", ""))
        self.assertFalse(g.has_3d())

    def test_the_main_card_comes_first(self):
        self.pc.card("nouveau", main=False, screens=()).card("amdgpu", 0x1002, 0x73bf)
        self.assertEqual([c["driver"] for c in g.cards()], ["amdgpu", "nouveau"])

    # ---- the question to the driver
    def test_asking_the_driver(self):
        node = self.pc.put("dri/card9")
        with mock.patch.object(g.fcntl, "ioctl", return_value=0) as ioctl:
            self.assertIs(self.really_ask(node), True)
            self.assertEqual(ioctl.call_args.args[1:], (0x4010640d, (3).to_bytes(8, "little") + (1).to_bytes(8, "little")))
        with mock.patch.object(g.fcntl, "ioctl", side_effect=OSError(errno.EOPNOTSUPP, "no")):
            self.assertIs(self.really_ask(node), False)
        self.assertIsNone(self.really_ask(node))             # an ordinary file isn't a graphics card
        self.assertIsNone(self.really_ask(node + "-gone"))
        with mock.patch.dict(os.environ, AQ_NO_ATOMIC="1"):
            self.assertIs(self.really_ask(node), False)

    def kernel(self, screens):
        """A pretend answer of the kernel to the three questions of matrix(): what feeds a screen, its properties, their names."""
        def write(address, layout, numbers):
            ctypes.memmove(address, struct.pack(f"={len(numbers)}{layout}", *numbers), struct.calcsize(f"={len(numbers)}{layout}"))
        names = sorted({name for props in screens for name in props})

        def ioctl(_fd, request, data=None, *_):
            if request == 0x4010640d:
                return 0                                                     # all changes in one go: yes
            number, size = request & 0xff, request >> 16 & 0x3fff
            self.assertEqual((request >> 30, request >> 8 & 0xff, size), (3, 0x64, len(data)))
            if number == 0xa0:
                got = list(struct.unpack("=4Q8I", data))
                self.assertEqual(size, 64)
                if got[1] and got[5]:
                    write(got[1], "I", [40 + n for n in range(len(screens))])
                got[5] = len(screens)
                data[:] = struct.pack("=4Q8I", *got)
            elif number == 0xb9:
                self.assertEqual(size, 32)
                props, values, count, crtc, kind = struct.unpack("=2Q3I4x", data)
                self.assertEqual(kind, 0xcccccccc)
                has = screens[crtc - 40]
                if props and count:
                    write(props, "I", [names.index(n) for n in has])
                    write(values, "Q", [7 for _ in has])
                data[:] = struct.pack("=2Q3I4x", props, values, len(has), crtc, kind)
            elif number == 0xaa:
                self.assertEqual(size, 64)
                got = list(struct.unpack("=2Q2I32s2I", data))
                got[4] = names[got[2]].encode()
                data[:] = struct.pack("=2Q2I32s2I", *got)
            else:
                raise AssertionError(hex(request))
            return 0
        return mock.patch.object(g.fcntl, "ioctl", ioctl)

    def test_can_the_card_tint_a_screen(self):
        """Night Light: Hyprland leaves warm colours to the card, and doesn't say so when the card can't."""
        node = self.pc.put("dri/card9")
        usual, plain = ["ACTIVE", "MODE_ID", "GAMMA_LUT", "CTM"], ["ACTIVE", "MODE_ID", "VRR_ENABLED"]
        with mock.patch.object(g, "atomic", self.really_ask):
            for screens, answer in (([usual, usual], True), ([usual, plain], False), ([plain], False), ([], False), ([[], usual], False)):
                with self.kernel(screens):
                    self.assertIs(g.matrix(node), answer, screens)
            with self.kernel([usual]), mock.patch.dict(os.environ, AQ_NO_ATOMIC="1"):
                self.assertIs(g.matrix(node), False, "then Hyprland doesn't use it, whatever the card says")
            self.assertFalse(g.matrix(node), "an ordinary file")
            self.assertFalse(g.matrix(node + "-gone"))

    def test_every_screen_must_be_able_to(self):
        can = {}
        with mock.patch.object(g, "matrix", lambda node: can[os.path.basename(node)]):
            self.assertTrue(g.tints(), "no card at all: nothing to work around")
            self.pc.card("amdgpu", 0x1002, 0x73bf).card("nouveau", main=False, screens=("DP-1",)).card("i915", 0x8086, 0x0126, main=False, screens=())
            for answers, result in (((True, True, False), True), ((True, False, True), False), ((None, True, True), True)):
                can.update(zip(("card0", "card1", "card2"), answers))
                self.assertIs(g.tints(), result, answers)

    def test_waits_for_the_permission(self):
        node = self.pc.put("dri/card9")
        real, tries = os.open, []

        def slow(*args, **kw):
            tries.append(1)
            if len(tries) < 3:
                raise PermissionError(errno.EACCES, "not yet")
            return real(*args, **kw)
        with mock.patch.object(g.os, "open", slow), mock.patch.object(g.fcntl, "ioctl", return_value=0):
            self.assertIs(self.really_ask(node), True)
        self.assertEqual(len(tries), 3)
        with mock.patch.object(g.os, "open", side_effect=PermissionError(errno.EACCES, "never")):
            self.assertIsNone(self.really_ask(node, wait=.15))

    def test_an_unknown_answer_from_the_two_known_drivers(self):
        self.answers.update(nouveau=None, amdgpu=None)
        self.pc.card("nouveau")
        self.assertEqual(self.choice()[0], "desktop")
        self.pc = PC().card("amdgpu", 0x1002, 0x73bf)
        with mock.patch.object(g, "SYSFS", self.pc.env["MOCHI_SYSFS"]):
            self.assertEqual(self.choice()[0], "card")

    # ---- a person's own choice
    def test_a_persons_choice_wins(self):
        self.pc.card("nouveau").settings(pointer="card", drawing="cairo")
        self.assertEqual(self.choice(), ("card", "cairo"))
        self.assertEqual(g.now()["drawing"][1], "you chose this")
        self.pc.settings(pointer="auto", drawing="auto")
        self.assertEqual(self.choice(), ("desktop", "gl"))
        self.pc.settings(pointer="nonsense", drawing=["gl"])
        self.assertEqual(self.choice(), ("desktop", "gl"))
        self.pc.put("home/.config/mochi/shell.json", "{ broken")
        self.assertEqual(self.choice(), ("desktop", "gl"))

    # ---- mochi-session's question
    def start(self):
        out, err = [], []
        with mock.patch("builtins.print", lambda *a, file=None, **_k: (err if file else out).append(" ".join(map(str, a)))):
            g.start()
        return out, "\n".join(err)

    def test_start(self):
        self.pc.card("nouveau")
        out, err = self.start()
        self.assertEqual(out, OWNERS)
        self.assertIn("card0: nouveau [10de:1c82], changes one by one, screens: HDMI-A-1", err)
        self.assertIn("Pointer drawn by the desktop: this graphics driver (nouveau) would make its own pointer flicker.", err)
        self.assertEqual(len(g.remembered()["history"]), 3)
        self.start()
        self.assertEqual(len(g.remembered()["history"]), 3, "nothing new, nothing written down")
        self.pc.settings(drawing="cairo")
        self.assertEqual(self.start()[0], [*OWNERS[:2], "GSK_RENDERER=cairo"])
        self.assertIn("by the processor: you chose this", g.remembered()["history"][-1][1])

    def test_a_chosen_pointer_does_not_hide_what_the_card_needs(self):
        self.pc.card("nouveau")
        self.pc.settings(pointer="card")
        out, err = self.start()
        self.assertEqual(out[0], "MOCHI_POINTER=desktop", "Automatic has to be right again without a new login")
        self.assertIn("Pointer drawn by the graphics card: you chose this.", err)
        self.assertEqual(g.remembered()["last"]["pointer"], ["card", "you chose this"])

    def test_nor_on_a_card_that_needs_nothing(self):
        self.pc.card("amdgpu", 0x1002, 0x73bf)
        self.pc.settings(pointer="desktop")
        out, err = self.start()
        self.assertEqual(out, ["MOCHI_POINTER=card"])
        self.assertIn("Pointer drawn by the desktop: you chose this.", err)

    def test_start_on_an_ordinary_pc(self):
        self.pc.card("amdgpu", 0x1002, 0x73bf)
        self.assertEqual(self.start()[0], ["MOCHI_POINTER=card"])
        self.assertFalse(any("Glass" in what for _when, what in g.remembered()["history"]), "nothing to say about the glass here")

    def test_start_without_a_place_to_write(self):
        self.pc.card("nouveau").put("home/.local", "a file where the folder should be")
        out, err = self.start()
        self.assertEqual(out, OWNERS)
        self.assertIn("can't write", err)

    def test_start_with_a_broken_memory(self):
        self.pc.card("nouveau").put("home/.local/state/mochi/graphics.json", '{"crashed": [], "history": 7, "crashes": null')
        self.assertEqual(self.start()[0], OWNERS)
        self.pc.put("home/.local/state/mochi/graphics.json", '{"crashed": [], "history": 7, "crashes": null, "for": 3}')
        self.assertEqual(self.start()[0], OWNERS)

    # ---- crashes
    def test_two_crashes_in_a_row(self):
        self.pc.card("amdgpu", 0x1002, 0x73bf)
        self.start()
        self.assertIsNone(g.stopped("dumped", "SEGV", ""))
        self.assertEqual(g.message(), "")
        self.assertEqual(g.stopped("dumped", "SEGV", ""), "gl")
        self.assertEqual(g.message(), "The desktop crashed twice while drawing with Vulkan. Now it is drawn with OpenGL.")
        self.assertEqual(g.message(), "", "said once")
        self.assertEqual(self.choice()[1], "gl")
        self.assertIn("Vulkan is left out", g.now()["drawing"][1])
        self.assertIsNone(g.stopped("killed", "ABRT", "gl"))
        self.assertEqual(g.stopped("killed", "ABRT", "gl"), "cairo")
        self.assertIn("the processor draws it", g.message())
        self.assertEqual(self.choice()[1], "cairo")
        self.assertIsNone(g.stopped("dumped", "SEGV", "cairo"), "there is nothing safer")

    def test_the_open_nvidia_driver_never_goes_back_to_vulkan(self):
        self.pc.card("nouveau")
        self.start()
        g.stopped("dumped", "SEGV", "gl")
        self.assertEqual(g.stopped("dumped", "SEGV", "gl"), "cairo")
        self.assertEqual(self.start()[0][-1], "GSK_RENDERER=cairo")

    def test_a_crash_with_the_persons_own_choice(self):
        """The choice stays theirs; for now the desktop has to come back."""
        self.pc.card("amdgpu", 0x1002, 0x73bf).settings(drawing="gl")
        self.start()
        g.stopped("dumped", "SEGV", "gl")
        self.assertEqual(g.stopped("dumped", "SEGV", "gl"), "cairo")

    def test_ordinary_ends_are_no_crashes(self):
        self.pc.card("amdgpu", 0x1002, 0x73bf)
        for code, status in (("exited", "0"), ("exited", "1"), ("killed", "TERM"), ("killed", "KILL"), ("killed", "HUP"), ("", "")):
            for _ in range(3):
                self.assertIsNone(g.stopped(code, status, ""))
        self.assertEqual(g.remembered()["crashes"], [])

    def test_crashes_far_apart(self):
        self.pc.card("amdgpu", 0x1002, 0x73bf)
        g.stopped("dumped", "SEGV", "")
        with g._memory() as state:
            state["crashes"] = [time.time() - g.IN_A_ROW - 5]
        self.assertIsNone(g.stopped("dumped", "SEGV", ""))

    def test_another_driver_version_is_a_new_chance(self):
        self.pc.card("amdgpu", 0x1002, 0x73bf)
        self.start()
        g.stopped("dumped", "SEGV", "")
        g.stopped("dumped", "SEGV", "")
        self.assertEqual(self.start()[0], ["MOCHI_POINTER=card", "GSK_RENDERER=gl"])
        os.rename(os.path.join(self.pc.root, "lib/libgallium-26.3.2.so"), os.path.join(self.pc.root, "lib/libgallium-26.3.4.so"))
        self.assertEqual(self.start()[0], ["MOCHI_POINTER=card"])
        self.assertTrue(any("new try" in what for _when, what in g.remembered()["history"]))

    def test_the_history_stays_short(self):
        with g._memory() as state:
            for i in range(50):
                g._note(state, str(i))
        self.assertEqual([w for _t, w in g.remembered()["history"]], [str(i) for i in range(30, 50)])

    # ---- the comparison of pictures
    def test_wrong(self):
        for scale in (1, 2):
            wide, high = g.WIDE * scale, g.HIGH * scale
            right = bytes((200, 210, 205, 255)) * (wide * high)
            self.assertEqual(g.wrong(right, right, wide, scale), [])
            for name in g.PLACES:
                x, y, w, h = g.PLACES[name][0]
                soft = bytearray(right)
                for row in range(y * scale, (y + h) * scale):       # a whole place that is one level darker: nothing
                    for i in range((row * wide + x * scale) * 4, (row * wide + (x + w) * scale) * 4, 4):
                        soft[i] -= 1
                self.assertEqual(g.wrong(right, bytes(soft), wide, scale), [], name)
                hole = bytearray(right)
                for row in range(y * scale, (y + 7) * scale):       # a missing piece of 7 x 7
                    for i in range((row * wide + x * scale) * 4, (row * wide + (x + 7) * scale) * 4, 4):
                        hole[i:i + 3] = b"\0\0\0"
                self.assertEqual(g.wrong(right, bytes(hole), wide, scale), [name], f"{name}, scale {scale}")
            self.assertEqual(g.wrong(right, bytes(len(right)), wide, scale), ["rings", "shadows", "corners"])

    def test_places_are_inside_the_picture_and_have_words(self):
        self.assertEqual(set(g.PLACES), set(g.SAYS))
        self.assertEqual(set(g.PLACES), set(g.LIMITS))
        for places in g.PLACES.values():
            for x, y, w, h in places:
                self.assertTrue(0 <= x and 0 <= y and x + w <= g.WIDE and y + h <= g.HIGH, (x, y, w, h))

    # ---- the test as a whole, with a pretend way of drawing
    def drawn(self, script):
        """What test() makes of a `mochi-graphics draw` that behaves like `script`."""
        folder = os.path.join(self.pc.root, "bin")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "mochi-graphics")
        with open(path, "w") as fh:
            fh.write("#!/bin/bash\nway=$2 file=$3\n" + script)
        os.chmod(path, 0o755)
        with mock.patch.dict(os.environ, PATH=folder + ":" + os.environ["PATH"]):
            return g.test(("gl",), patience=1)["gl"]

    def test_results(self):
        r = self.drawn('touch "$file"; echo \'{"wrong": [], "by": "NV137"}\'')
        self.assertEqual((r["ok"], r["says"], r["by"], r["soft"], bool(r["picture"])), (True, "correct", "NV137", False, True))
        self.assertEqual(g.remembered()["tests"], {"gl": ""})
        r = self.drawn('touch "$file"; echo \'{"wrong": ["rings", "shadows"], "by": "NV137"}\'')
        self.assertEqual((r["ok"], r["says"]), (False, "rings are incomplete and shadows are wrong"))
        self.assertEqual(g.remembered()["tests"], {"gl": "rings are incomplete and shadows are wrong"})
        self.assertIn("OpenGL rings are incomplete", g.remembered()["history"][-1][1])
        r = self.drawn('touch "$file"; kill -SEGV $$')        # half a picture is no picture
        self.assertEqual((r["ok"], r["says"], r["picture"]), (False, "crashed (SIGSEGV)", ""))
        r = self.drawn("exec sleep 5")
        self.assertEqual((r["ok"], r["says"]), (False, "took too long"))
        r = self.drawn('echo \'{"error": "no such thing"}\'')
        self.assertEqual((r["ok"], r["says"]), (None, "isn't available here"))
        r = self.drawn('touch "$file"; echo \'{"wrong": [], "by": "llvmpipe (LLVM 23)"}\'')
        self.assertTrue(r["soft"])

    def test_the_vulkan_cards_name(self):
        out = "Vulkan Device 0:\n    Intel(R) HD (Integrated GPU)\n    Vendor ID: 1\nVulkan Device 1:\n    NVIDIA GeForce GTX 1050 Ti (NVK GP107) (Discrete GPU)\n"
        self.assertIn("NVK GP107", g._vulkan_name(out, "Using Vulkan device 1, queue 0\n"))
        self.assertIn("Intel", g._vulkan_name(out, ""))
        self.assertEqual(g._vulkan_name("", ""), "")

    # ---- the command
    def tool(self, *args, **more):
        env = {k: v for k, v in os.environ.items() if k not in ("GSK_RENDERER", "EXIT_CODE", "EXIT_STATUS")}
        return subprocess.run([sys.executable, TOOL, *args], env={**env, "MOCHI_PYDIR": PYDIR, **more}, capture_output=True, text=True)

    def test_the_command(self):
        self.pc.card("nouveau")
        self.assertEqual(self.tool("start").stdout.split(), OWNERS)
        shown = self.tool().stdout
        self.assertIn("Glass     Glass softened lightly", shown)
        self.assertIn("nouveau [10de:1c82]", shown)
        self.assertIn("From the next login on", shown)
        self.assertNotIn("From the next login on", self.tool(GSK_RENDERER="gl").stdout)
        self.assertIn("Mesa 26.3.2, GTK 4.24.2", shown)
        self.assertEqual(self.tool("nonsense").returncode, 2)
        self.assertEqual(self.tool("draw", "crayon", "/tmp/x").returncode, 2)
        self.assertEqual(self.tool("--help").returncode, 0)

    def session(self, now=""):
        """A pretend systemd and D-Bus: what they are asked ends up in a file."""
        for name in ("systemctl", "dbus-update-activation-environment"):
            path = self.pc.put(f"bin/{name}", f'''#!/bin/sh
[ "$2" = show-environment ] && {{ printf "%s\\n" LANG=C {now} EDITOR=nano; exit; }}
echo "{name} $*" >> {self.pc.root}/asked
''')
            os.chmod(path, 0o755)
        return {"PATH": os.path.join(self.pc.root, "bin") + ":" + os.environ["PATH"]}

    def asked(self):
        try:
            with open(os.path.join(self.pc.root, "asked")) as fh:
                return fh.read().splitlines()
        except OSError:
            return []

    def test_the_command_after_a_crash(self):
        self.pc.card("amdgpu", 0x1002, 0x73bf)
        env = {**self.session(), "EXIT_CODE": "dumped", "EXIT_STATUS": "SEGV"}
        self.tool("stopped", **env)
        self.assertEqual(self.asked(), [])
        self.assertIn("crashed twice", self.tool("stopped", **env).stderr)
        self.assertEqual(self.asked(), ["dbus-update-activation-environment --systemd GSK_RENDERER=gl"])

    def test_switching_without_a_new_login(self):
        self.pc.card("nouveau").settings(drawing="cairo")
        restart = "systemctl --user --no-block restart mochi-shell.service"
        with mock.patch.dict(os.environ, self.session("GSK_RENDERER=gl")):
            self.assertEqual(g.in_use(), "gl")
            self.assertEqual(g.switch(), "cairo")
            self.assertEqual(self.asked(), ["dbus-update-activation-environment --systemd GSK_RENDERER=cairo", restart])
        self.pc = PC().card("amdgpu", 0x1002, 0x73bf)
        with mock.patch.dict(os.environ, {**self.session(), "HOME": self.pc.home}), mock.patch.object(g, "SYSFS", self.pc.env["MOCHI_SYSFS"]):
            self.assertEqual(g.in_use(), "")
            self.assertEqual(g.switch(), "")                    # back to GTK's own choice
            self.assertEqual(self.asked(), ["dbus-update-activation-environment --systemd GSK_RENDERER=",
                                            "systemctl --user unset-environment GSK_RENDERER", restart])

    def test_switching_where_nobody_listens(self):
        self.pc.card("nouveau")
        with mock.patch.dict(os.environ, PATH="/nowhere", GSK_RENDERER="gl"):
            self.assertEqual(g.in_use(), "gl")
            self.assertRaises(OSError, g.switch)

    def test_a_damaged_memory(self):
        self.pc.put("home/.local/state/mochi/graphics.json", json.dumps(
            {"history": [["a", "b"], "x", ["only one"], [1, 2], None], "crashes": ["x", 5], "crashed": {"gl": 3, "vulkan": "why", "crayon": "x"},
             "tests": {"gl": None, "cairo": ""}, "tell": ["x"]}))
        state = g.remembered()
        self.assertEqual((state["history"], state["crashes"], state["crashed"], state["tests"], state["tell"]),
                         ([["a", "b"]], [5], {"vulkan": "why"}, {"cairo": ""}, ""))


if __name__ == "__main__":
    unittest.main()
