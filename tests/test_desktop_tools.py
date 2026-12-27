"""Tests for mochi-screenshot, mochi-clipboard and mochi-polkit-agent.

Fake-tool tests always run: grim, slurp, wl-copy, cliphist, fuzzel, notify-send
and systemctl are small scripts that log what they were asked to do.
LabwcTests run the real tools (grim, wl-clipboard, cliphist) inside a headless
labwc, the same compositor as Mochi's safe-graphics session, when it's installed.
"""

import os
import shutil
import signal
import stat
import struct
import subprocess
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SHOT = os.path.join(ROOT, "rootfs/usr/bin/mochi-screenshot")
CLIP = os.path.join(ROOT, "rootfs/usr/bin/mochi-clipboard")
AGENT = os.path.join(ROOT, "rootfs/usr/libexec/mochi/mochi-polkit-agent")
LABWC_CONFIG = os.path.join(ROOT, "rootfs/usr/share/mochi/labwc")
BASH = shutil.which("bash") or "/bin/bash"


def write_exe(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("#!/bin/sh\n" + text)
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)


def png_size(path):
    with open(path, "rb") as fh:
        head = fh.read(24)
    assert head[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    return struct.unpack(">II", head[16:24])


class Fakes(unittest.TestCase):
    """A temp HOME and a bin/ of fake tools that append to log.txt."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.home = os.path.join(self.tmp, "home")
        self.bin = os.path.join(self.tmp, "bin")
        self.log = os.path.join(self.tmp, "log.txt")
        os.makedirs(self.home)
        os.makedirs(self.bin)
        open(self.log, "w").close()
        self.logger("notify-send")
        self.logger("wl-copy", 'cat > "$LOG.clip"')
        write_exe(os.path.join(self.bin, "xdg-user-dir"), 'echo "$HOME/Pictures"\n')
        write_exe(os.path.join(self.bin, "grim"),
                  'echo "grim $*" >> "$LOG"\n'
                  '[ -n "$FAIL_GRIM" ] && { echo "compositor does not support screencopy" >&2; exit 1; }\n'
                  'for last; do :; done\nprintf "\\211PNG fake" > "$last"\n')
        write_exe(os.path.join(self.bin, "slurp"),
                  'echo "slurp $*" >> "$LOG"\n'
                  '[ -n "$CANCEL" ] && exit 1\necho "10,20 300x200"\n')

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def logger(self, name, extra=""):
        write_exe(os.path.join(self.bin, name), f'echo "{name} $*" >> "$LOG"\n{extra}\n')

    def run_tool(self, *args, env=None, path_only=False):
        e = {"HOME": self.home, "LOG": self.log, "LANG": "C.UTF-8",
             "PATH": self.bin + ("" if path_only else ":/usr/bin:/bin")}
        e.update(env or {})
        return subprocess.run([BASH, *args], env=e, capture_output=True, text=True, timeout=30)

    def logged(self):
        with open(self.log, encoding="utf-8") as fh:
            return fh.read()


class ScreenshotTests(Fakes):
    def shots(self):
        d = os.path.join(self.home, "Pictures", "Screenshots")
        return sorted(os.listdir(d)) if os.path.isdir(d) else []

    def told(self):
        """The log, once the message is out. (Where Swappy is really installed, it has a button and is sent in the background.)"""
        end = time.time() + 5
        while time.time() < end and "notify-send" not in self.logged():
            time.sleep(.05)
        return self.logged().replace("-A draw=Draw on it ", "")

    def test_region_saves_copies_and_says_where(self):
        r = self.run_tool(SHOT, "region")
        self.assertEqual(r.returncode, 0, r.stderr)
        saved = r.stdout.strip()
        self.assertTrue(saved.startswith(os.path.join(self.home, "Pictures", "Screenshots", "Screenshot_")))
        self.assertTrue(os.path.getsize(saved) > 0)
        log = self.told()
        self.assertIn("grim -g 10,20 300x200 " + saved, log)
        self.assertIn("wl-copy --type image/png", log)
        self.assertIn("notify-send -a Screenshot -i " + saved + " Screenshot saved and copied ~/Pictures/Screenshots/", log)
        with open(self.log + ".clip", "rb") as fh:
            self.assertTrue(fh.read().startswith(b"\x89PNG"))

    def test_draw_on_it(self):
        """The message has a button. Only a click on it opens the picture in Swappy, which saves in the same folder."""
        self.logger("swappy")
        for answer in ("", "draw"):
            open(self.log, "w").close()
            self.logger("notify-send", f"echo {answer}")
            res = self.run_tool(SHOT, "full")
            self.assertEqual(res.returncode, 0, res.stderr)
            picture = res.stdout.strip()
            end = time.time() + 5
            while time.time() < end and "notify-send" not in self.logged():
                time.sleep(.05)
            time.sleep(.3)
            self.assertIn("-A draw=Draw on it", self.logged())
            self.assertEqual(f"swappy -f {picture}" in self.logged(), answer == "draw")
        with open(os.path.join(self.home, ".config/swappy/config"), encoding="utf-8") as fh:
            said = fh.read()
        self.assertIn(f"save_dir={self.home}/Pictures/Screenshots\n", said)
        self.assertIn("save_filename_format=Screenshot_%Y-%m-%d_%H-%M-%S_drawn.png", said)

    def test_cancelled_region_does_nothing(self):
        r = self.run_tool(SHOT, "region", env={"CANCEL": "1"})
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.shots(), [])
        self.assertNotIn("grim", self.logged())
        self.assertNotIn("notify-send", self.logged())

    def test_full_screen(self):
        r = self.run_tool(SHOT, "full")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("grim " + r.stdout.strip(), self.logged())
        self.assertNotIn("slurp", self.logged())
        self.assertEqual(len(self.shots()), 1)

    def test_output_without_hyprland_takes_everything(self):
        r = self.run_tool(SHOT, "output")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(" -o ", self.logged())

    def test_two_shots_in_one_second_both_kept(self):
        write_exe(os.path.join(self.bin, "date"), 'echo 2026-12-20_10-00-00\n')
        a = self.run_tool(SHOT, "full").stdout.strip()
        b = self.run_tool(SHOT, "full").stdout.strip()
        self.assertNotEqual(a, b)
        self.assertEqual(self.shots(), ["Screenshot_2026-12-20_10-00-00.png", "Screenshot_2026-12-20_10-00-00_2.png"])

    def test_grim_failure_is_reported_and_leaves_no_file(self):
        r = self.run_tool(SHOT, "full", env={"FAIL_GRIM": "1"})
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.shots(), [])
        self.assertIn("Screenshot failed compositor does not support screencopy", self.logged())

    def test_folder_not_writable_is_reported(self):
        os.makedirs(os.path.join(self.home, "Pictures"))
        with open(os.path.join(self.home, "Pictures", "Screenshots"), "w") as fh:
            fh.write("a file where the folder should be")
        r = self.run_tool(SHOT, "full")
        self.assertEqual(r.returncode, 1)
        self.assertIn("Screenshot not saved", self.logged())
        self.assertNotIn("grim", self.logged())

    # ---- where Hyprland draws the pointer itself (mochi-graphics)
    def drawn_pointer(self, drawn="int: 1", out_of_sight="bool: false"):
        write_exe(os.path.join(self.bin, "hyprctl"),
                  f'case "$*" in\n*no_hardware_cursors) printf "{drawn}\\nset: true" ;;\n'
                  f'*cursor:invisible) printf "{out_of_sight}\\nset: false" ;;\n'
                  'eval*) echo "$*" >> "$LOG"; echo ok ;;\nesac\n')
        return {"HYPRLAND_INSTANCE_SIGNATURE": "x"}

    def steps(self):
        words = {"invisible = true": "hidden", "invisible = false": "shown", "grim ": "picture", "slurp ": "choose"}
        return [name for line in self.logged().splitlines() for key, name in words.items() if key in line]

    def test_a_pointer_drawn_by_the_desktop_is_not_in_the_picture(self):
        for mode, before in (("full", []), ("region", ["choose"])):
            open(self.log, "w").close()
            r = self.run_tool(SHOT, mode, env=self.drawn_pointer())
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(self.steps()[:len(before) + 3], before + ["hidden", "picture", "shown"], mode)

    def test_a_pointer_drawn_by_the_card_is_left_alone(self):
        for drawn, out_of_sight in (("int: 2", "bool: false"), ("int: 0", "bool: false"), ("int: 1", "bool: true"), ("no such option", "")):
            open(self.log, "w").close()
            self.assertEqual(self.run_tool(SHOT, "full", env=self.drawn_pointer(drawn, out_of_sight)).returncode, 0)
            self.assertEqual(self.steps(), ["picture"], (drawn, out_of_sight))

    def test_the_pointer_comes_back_after_a_failure(self):
        r = self.run_tool(SHOT, "full", env={**self.drawn_pointer(), "FAIL_GRIM": "1"})
        self.assertEqual(r.returncode, 1)
        self.assertEqual(self.steps()[:3], ["hidden", "picture", "shown"])

    def test_the_pointer_comes_back_when_the_tool_is_killed(self):
        write_exe(os.path.join(self.bin, "grim"), 'echo "grim $*" >> "$LOG"\nexec sleep 20\n')
        env = {"HOME": self.home, "LOG": self.log, "LANG": "C.UTF-8", "PATH": self.bin + ":/usr/bin:/bin", **self.drawn_pointer()}
        for how, patience in ((signal.SIGTERM, 6), (signal.SIGKILL, 6)):
            open(self.log, "w").close()
            tool = subprocess.Popen([BASH, SHOT, "full"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            until = time.time() + 5
            while "picture" not in self.steps() and time.time() < until:
                time.sleep(.05)
            self.assertEqual(self.steps(), ["hidden", "picture"], how.name)
            tool.send_signal(how)
            until = time.time() + patience
            while "shown" not in self.steps() and time.time() < until:
                time.sleep(.1)
            self.assertIn("shown", self.steps(), how.name)
            subprocess.run(["pkill", "-s", str(tool.pid), "sleep"], check=False)
            tool.wait()

    def test_without_clipboard_still_saves(self):
        os.remove(os.path.join(self.bin, "wl-copy"))
        write_exe(os.path.join(self.bin, "wl-copy"), "exit 1\n")
        r = self.run_tool(SHOT, "full")
        self.assertEqual(r.returncode, 0)
        self.assertIn("Screenshot saved ~/Pictures", self.told())

    def test_unknown_mode(self):
        r = self.run_tool(SHOT, "selfie")
        self.assertEqual(r.returncode, 2)
        self.assertIn("unknown mode", r.stderr)


class ClipboardTests(Fakes):
    def setUp(self):
        super().setUp()
        hist = os.path.join(self.tmp, "history.txt")
        with open(hist, "w") as fh:
            fh.write("2\tsecond copy\n1\tfirst copy\n")
        write_exe(os.path.join(self.bin, "cliphist"),
                  'echo "cliphist $*" >> "$LOG"\n'
                  f'case "$1" in list) [ -z "$EMPTY" ] && cat "{hist}" ;; '
                  'decode) read -r line; printf "%s" "${line#*\t}" ;; wipe) : ;; esac\n')
        write_exe(os.path.join(self.bin, "fuzzel"),
                  'echo "fuzzel $*" >> "$LOG"\ncat > "$LOG.menu"\n'
                  '[ -n "$ESC" ] && exit 1\nsed -n 2p "$LOG.menu"\n')
        self.logger("wl-paste")

    def test_pick_puts_the_chosen_copy_back(self):
        r = self.run_tool(CLIP)
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(self.log + ".clip") as fh:
            self.assertEqual(fh.read(), "first copy")
        with open(self.log + ".menu") as fh:
            self.assertEqual(fh.read(), "2\tsecond copy\n1\tfirst copy\n")

    def test_escape_changes_nothing(self):
        r = self.run_tool(CLIP, env={"ESC": "1"})
        self.assertEqual(r.returncode, 0)
        self.assertNotIn("wl-copy", self.logged())

    def test_empty_history_says_so(self):
        r = self.run_tool(CLIP, env={"EMPTY": "1"})
        self.assertEqual(r.returncode, 0)
        self.assertIn("Clipboard history is empty", self.logged())
        self.assertNotIn("fuzzel", self.logged())

    def test_watch_runs_one_watcher(self):
        r = self.run_tool(CLIP, "watch")
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.logged().strip(), "wl-paste --watch cliphist store")

    def test_clear(self):
        r = self.run_tool(CLIP, "clear")
        self.assertEqual(r.returncode, 0)
        self.assertIn("cliphist wipe", self.logged())
        self.assertIn("Clipboard history cleared", self.logged())

    def test_missing_cliphist_is_explained(self):
        os.remove(os.path.join(self.bin, "cliphist"))
        # Only the fake bin/ on PATH (plus the shell's own needs), so no real cliphist is found.
        for tool in ("sed", "cat"):
            src = shutil.which(tool)
            if src:
                os.symlink(src, os.path.join(self.bin, tool))
        r = self.run_tool(CLIP, path_only=True)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Clipboard history isn't available cliphist is not installed.", self.logged())


class PolkitAgentTests(Fakes):
    def test_starts_the_agent(self):
        agent = os.path.join(self.bin, "agent")
        write_exe(agent, 'echo "agent running" >> "$LOG"\n')
        r = self.run_tool(AGENT, env={"MOCHI_POLKIT_AGENT": agent})
        self.assertEqual(r.returncode, 0)
        self.assertEqual(self.logged().strip(), "agent running")

    def test_missing_agent_is_said_out_loud(self):
        r = self.run_tool(AGENT, env={"MOCHI_POLKIT_AGENT": os.path.join(self.bin, "nope")})
        self.assertEqual(r.returncode, 1)
        self.assertIn("password prompts won't appear", r.stderr)
        self.assertIn("Password prompts are missing", self.logged())


@unittest.skipUnless(all(shutil.which(t) for t in ("labwc", "grim", "wl-copy", "wl-paste", "cliphist")),
                     "labwc, grim, wl-clipboard and cliphist are needed")
class LabwcTests(unittest.TestCase):
    """The real tools in a headless labwc (software rendering, like the safe session)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp()
        cls.runtime = os.path.join(cls.tmp, "run")
        os.makedirs(cls.runtime, mode=0o700)
        cls.home = os.path.join(cls.tmp, "home")
        os.makedirs(cls.home)
        cls.bin = os.path.join(cls.tmp, "bin")
        os.makedirs(cls.bin)
        # Region: a fixed rectangle instead of a mouse drag.
        write_exe(os.path.join(cls.bin, "slurp"), 'echo "40,30 320x240"\n')
        write_exe(os.path.join(cls.bin, "notify-send"), 'echo "$*" >> "$HOME/notes.txt"\n')
        cls.env = {"HOME": cls.home, "XDG_RUNTIME_DIR": cls.runtime, "LANG": "C.UTF-8",
                   "PATH": cls.bin + ":/usr/bin:/bin", "WLR_BACKENDS": "headless",
                   "WLR_RENDERER": "pixman", "WLR_HEADLESS_OUTPUTS": "1", "WLR_LIBINPUT_NO_DEVICES": "1",
                   "XDG_CURRENT_DESKTOP": "X-Mochi-Safe:labwc:wlroots"}
        # -C: Mochi's safe-session config; no autostart (it would start the welcome window).
        cfg = os.path.join(cls.tmp, "labwc")
        os.makedirs(cfg)
        shutil.copy(os.path.join(LABWC_CONFIG, "rc.xml"), cfg)
        cls.compositor = subprocess.Popen(["labwc", "--config-dir", cfg], env=cls.env,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(60):
            socks = [f for f in os.listdir(cls.runtime) if f.startswith("wayland-") and not f.endswith(".lock")]
            if socks:
                break
            time.sleep(0.25)
        if not socks:
            cls.compositor.kill()
            raise unittest.SkipTest("labwc did not start")
        cls.env["WAYLAND_DISPLAY"] = socks[0]
        cls.watcher = None

    @classmethod
    def tearDownClass(cls):
        if cls.watcher:
            cls.watcher.kill()
        cls.compositor.send_signal(signal.SIGTERM)
        try:
            cls.compositor.wait(10)
        except subprocess.TimeoutExpired:
            cls.compositor.kill()
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def run_tool(self, *args, **kw):
        return subprocess.run(list(args), env=self.env, capture_output=True, text=True, timeout=30, **kw)

    def start_watcher(self):
        type(self).watcher = subprocess.Popen(["bash", CLIP, "watch"], env=self.env,
                                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        time.sleep(1)

    def history(self):
        return self.run_tool("cliphist", "list").stdout

    def copy(self, text):
        # wl-copy leaves a helper serving the clipboard: don't wait on its output.
        subprocess.run(["wl-copy", text], env=self.env, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=30)
        time.sleep(1)

    def test_1_history_keeps_copies_in_order(self):
        self.start_watcher()
        self.copy("hello from mochi")
        self.copy("second copy")
        hist = self.history().splitlines()
        self.assertEqual([h.split("\t", 1)[1] for h in hist[:2]], ["second copy", "hello from mochi"])

    def test_2_history_survives_a_restart(self):
        type(self).watcher.kill()
        type(self).watcher.wait()
        self.assertIn("hello from mochi", self.history())
        self.assertTrue(os.path.exists(os.path.join(self.home, ".cache", "cliphist", "db")))
        self.start_watcher()
        self.copy("after restart")
        self.assertEqual(self.history().splitlines()[0].split("\t", 1)[1], "after restart")

    def test_3_decode_puts_an_old_copy_back(self):
        line = next(h for h in self.history().splitlines() if h.endswith("hello from mochi"))
        decoded = self.run_tool("cliphist", "decode", input=line + "\n").stdout
        self.copy(decoded)
        self.assertEqual(self.run_tool("wl-paste", "--no-newline").stdout, "hello from mochi")

    def test_4_full_screenshot(self):
        r = self.run_tool("bash", SHOT, "full")
        self.assertEqual(r.returncode, 0, r.stderr)
        direct = os.path.join(self.tmp, "direct.png")
        self.run_tool("grim", direct)
        self.assertEqual(png_size(r.stdout.strip()), png_size(direct))   # the whole screen
        types = self.run_tool("wl-paste", "--list-types").stdout
        self.assertIn("image/png", types)
        with open(os.path.join(self.home, "notes.txt")) as fh:
            self.assertIn("Screenshot saved and copied", fh.read())

    def test_5_region_screenshot(self):
        r = self.run_tool("bash", SHOT, "region")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(png_size(r.stdout.strip()), (320, 240))

    def test_6_screenshot_lands_in_history(self):
        time.sleep(1)
        self.assertIn("binary data", self.history().splitlines()[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
