#!/usr/bin/env python3
"""The film of the Mochi desktop: one tour of the real ISO in a virtual PC.

  scripts/record-tour.py ISO OUTDIR

Power on, boot splash, desktop, welcome guide, top bar, dock, launcher, panels,
notifications, windows, workspaces, overview, looks, wallpapers, glass, Settings,
Mochi AI, lock screen, shut down; then the safe-graphics session. Most of it is
done with a real (virtual) mouse and keyboard. Each chapter also checks the real
state behind the picture: OUTDIR/tour-report.txt, the film: OUTDIR/mochi-tour.mp4,
what it shows and from which build: OUTDIR/film.txt.

The picture comes straight from the virtual screen. Two things differ from a
normal PC. The boot entry gets mochi.session=hyprland: the virtual PC has no
graphics card, so Mochi would otherwise choose safe graphics. And because its
processor has to draw everything, movement is filmed slowed down four times
(Settings > Motion > Speed) and played four times as fast; captions say so.
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("rd", os.path.join(HERE, "record-demo.py"))
rd = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rd)
sys.path.insert(0, HERE)
import ppm2png  # noqa: E402

AGENT = f"""#!/bin/sh
cd /tmp || exit 1
n=1
while :; do
    # (Not for ever: when the PC sleeps in the middle of a question, its answer never comes.)
    if curl -sf --max-time 10 -o /tmp/c.sh http://10.0.2.2:{rd.SHARE_PORT}/c$n.sh; then
        timeout 90 sh /tmp/c.sh > /tmp/o.txt 2>&1
        echo "__END__" >> /tmp/o.txt
        until curl -s --max-time 60 -T /tmp/o.txt http://10.0.2.2:{rd.SHARE_PORT}/o$n.txt > /dev/null; do sleep 0.5; done
        n=$((n + 1))
    else
        sleep 0.2
    fi
done
"""

SLOW = 4                # how much slower movement is filmed (and faster it is shown)


class Tour:
    def __init__(self, iso, out, session="hyprland", disk=None):
        """iso: None starts the system that was installed on `disk`."""
        self.out, self.session = out, session
        self.steps = os.path.join(out, "steps")
        self.work = tempfile.mkdtemp(prefix="mochi-tour-", dir=os.environ.get("RUNNER_TEMP"))
        self.serve = os.path.join(self.work, "serve")
        # Each start counts its questions from one: another start's answers must not lie there.
        self.guest_dir = os.path.join(out, "guest" if session else "guest-safe")
        os.makedirs(self.serve)
        os.makedirs(self.steps, exist_ok=True)
        os.makedirs(os.path.join(out, "clips"), exist_ok=True)
        self.n = 0
        self.clips = []
        self.results = []
        self.chapters = []
        self.seconds = 0.0
        self.slow = 1                   # 4 while movement is filmed slowed down
        self.build = {}
        self.mouse = (640, 400)
        self.size = (1280, 800)         # what the desktop counts in; other numbers after another resolution or scale was chosen
        with open(os.path.join(self.serve, "a"), "w") as fh:
            fh.write(AGENT)
        self.server = rd.start_share_server(self.serve, self.guest_dir)
        self.iso = self.film_iso(iso) if session and iso else iso
        sticks = rd.make_usb_sticks(self.work, media=rd.make_media(self.work)) if iso and not disk else None
        self.disk = disk
        self.vm = rd.VM(self.work, self.iso, "vm-tour", mem=6144, usb_image=sticks, disk=disk)
        self.rec = rd.Recorder(self.vm.rec_sock, 12)
        self.rec.start()

    def film_iso(self, iso):
        rd.iso_extract(iso, self.work)
        cfg = os.path.join(self.work, "grub.cfg")
        with open(cfg) as fh:
            text = fh.read()
        text = re.sub(r"(?m)^(\s*linux\S*\s.*rd\.live\.image.*)$", rf"\1 mochi.session={self.session}", text)
        os.chmod(cfg, 0o644)
        with open(cfg, "w") as fh:
            fh.write(text)
        new = os.path.join(self.work, "tour.iso")
        subprocess.run(["xorriso", "-indev", iso, "-outdev", new, "-map", cfg, "/boot/grub2/grub.cfg",
                        "-boot_image", "any", "replay"], check=True, stdout=subprocess.DEVNULL)
        return new

    # ---- report
    def check(self, ok, what, detail=""):
        line = f"{'PASS' if ok else 'FAIL'}  {what}" + (f"  [{' '.join(str(detail).split())[:160]}]" if detail else "")
        self.results.append((bool(ok), line))
        rd.log("  " + line)

    # ---- filming: one captioned clip per step
    def step(self, title, note, fn, slow=False, fast=1):
        """fast: shown at this speed (the caption says so), for chapters that mostly wait for the virtual PC."""
        i = len(self.clips)
        if slow:
            self.prefs(f"motion_speed={1 / SLOW}")
            self.slow = SLOW
            time.sleep(1.5)
        folder = os.path.join(self.work, f"s{i:03d}")
        self.rec.start_segment(folder)
        try:
            fn()
        except Exception as err:  # noqa: BLE001 - one broken step must not end the tour
            self.check(False, f"{title}: step stopped", repr(err))
        time.sleep(0.3)
        self.rec.stop_segment()
        time.sleep(0.15)
        self.cut(i, folder, title, note, SLOW if slow else fast,
                 "filmed slowed down, shown at normal speed" if slow else None)
        if slow:
            self.slow = 1
            self.prefs("motion_speed=1.0")

    @staticmethod
    def without_waiting(folder, rows, longest):
        """Leaves out what comes after `longest` seconds of an empty screen (a PNG of one colour is tiny)."""
        kept, run, before = [], 0.0, None
        for name, length in rows:
            size = os.path.getsize(os.path.join(folder, name))
            run = run + length if size < 12000 and before is not None and abs(size - before) < 800 else 0.0
            before = size if size < 12000 else None
            if run <= longest:
                kept.append((name, length))
        return kept

    def cut(self, i, folder, title, note, speed=1.0, tag=None, waiting=None, extra=""):
        """extra: more ffmpeg filters for the picture, e.g. a measurement written over it."""
        rows = []
        try:
            with open(os.path.join(folder, "frames.txt")) as fh:
                rows = [(a, float(b)) for a, b in (ln.split() for ln in fh)]
        except OSError:
            pass
        rows = [r for r in rows if os.path.getsize(os.path.join(folder, r[0])) > 0]
        if len(rows) < 2:
            return
        shown = [(name, nxt - t) for (name, t), (_, nxt) in zip(rows, rows[1:] + [(None, rows[-1][1] + 0.1)])]
        if waiting:
            shown = self.without_waiting(folder, shown, waiting)
        lst = os.path.join(folder, "list.txt")
        with open(lst, "w") as fh:
            for name, length in shown:
                fh.write(f"file '{folder}/{name}'\nduration {max(length / speed, 0.001):.4f}\n")
            fh.write(f"file '{folder}/{shown[-1][0]}'\n")
        tag = tag or (f"{speed:g}x speed" if speed != 1 else "real speed")
        vf = ("scale=1280:800:force_original_aspect_ratio=decrease,pad=1280:880:(ow-iw)/2:(800-ih)/2:color=0x0b0c0d,"
              f"drawtext=fontfile={rd.FONT_BOLD}:text='{rd.esc(title)}':fontcolor=white:fontsize=26:x=24:y=812,"
              f"drawtext=fontfile={rd.FONT}:text='{rd.esc(note)}':fontcolor=0xc6c9ce:fontsize=18:x=24:y=847,"
              f"drawtext=fontfile={rd.FONT}:text='{rd.esc(tag)}':fontcolor=0x8b8f96:fontsize=15:x=w-tw-24:y=819,"
              f"fps=30{extra},format=yuv420p")
        clip = os.path.join(self.out, "clips", f"{i:03d}.mp4")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
                        "-vf", vf, "-c:v", "libx264", "-preset", "medium", "-crf", "20", clip], check=True)
        self.chapters.append((self.seconds, title))
        self.seconds += sum(length for _name, length in shown) / speed
        self.clips.append(clip)
        shutil.rmtree(folder, ignore_errors=True)

    # ---- driving
    def pause(self, seconds):
        time.sleep(seconds * self.slow)

    def key(self, spec, wait=1.5):
        self.vm.q.key(spec, 60)
        self.pause(wait)

    def type(self, text, wait=1.0):
        self.vm.q.type(text, 0.06 * self.slow)
        self.pause(wait)

    def button(self, down, button="left"):
        self.vm.q.cmd("input-send-event", events=[{"type": "btn", "data": {"down": down, "button": button}}])

    def move(self, x, y, seconds=0.45, at_once=False):
        x0, y0 = self.mouse
        seconds *= self.slow
        n = max(12, round(seconds * 30))
        for i in range(1, n + 1):
            f = i / n
            f = f * (2 - f) if at_once else f * f * (3 - 2 * f)
            px, py = x0 + (x - x0) * f, y0 + (y - y0) * f
            self.vm.q.cmd("input-send-event", events=[
                {"type": "abs", "data": {"axis": "x", "value": int(px * 32767 / self.size[0])}},
                {"type": "abs", "data": {"axis": "y", "value": int(py * 32767 / self.size[1])}}])
            time.sleep(seconds / n)
        self.mouse = (x, y)

    def click(self, x, y, wait=1.5, button="left"):
        self.move(x, y)
        self.pause(0.15)
        for down in (True, False):
            self.button(down, button)
            time.sleep(0.08)
        self.pause(wait)

    def drag(self, x, y, seconds=0.9, wait=0.8):
        """From where the mouse is to (x, y) with the button held down. It sets off at once, like a hand:
        whoever rests on a slider for a second gets GTK's fine adjustment, a quarter of the way. A busy
        virtual PC made that second out of a slow start."""
        self.button(True)
        self.pause(0.1)
        self.move(x, y, seconds, at_once=True)
        self.pause(0.2)
        self.button(False)
        self.pause(wait)

    # ---- where things are, asked from the desktop itself
    def where(self, words):
        """The middle of a button in an open panel or the top bar, by what it says."""
        self.hook("where:" + words)
        spot = self.state()["spot"]
        if not spot:
            raise RuntimeError(f"nothing on the screen says '{words}'")
        return spot

    def press(self, words, wait=1.2):
        self.click(*self.where(words), wait)

    def has(self, words):
        self.hook("where:" + words)
        return bool(self.state()["spot"])

    def settings_say(self, command):
        """A command for Mochi Settings started with tests/drive_settings.py."""
        self.guest("gdbus call --session --dest org.mochi.Settings --object-path /org/mochi/Settings --method "
                   f"org.gtk.Actions.Activate test \"[<'{command}'>]\" '{{}}' >/dev/null; sleep .25")
        return json.loads(self.guest("cat /tmp/settings-answer.json"))

    def control(self, name):
        """Where a control of the Settings window is on the screen (scrolls to it)."""
        self.settings_say("where:" + name)
        time.sleep(0.4)
        answer = self.settings_say("where:" + name)
        if not answer["ok"]:
            raise RuntimeError(f"Settings has no '{name}'")
        win = next(c for c in self.clients() if c["class"] == "org.mochi.Settings")
        return win["at"][0] + answer["spot"][0], win["at"][1] + answer["spot"][1]

    def set(self, name, wait=1.2):
        """Click a control of Settings with the mouse."""
        self.click(*self.control(name), wait)

    def slide(self, name, percent, seconds=0.9, wait=0.8):
        """Drag a slider's knob to `percent` of its length."""
        now = self.settings_say("value:" + name)["value"]
        self.move(*self.control(f"{name}={now}"))
        self.drag(*self.control(f"{name}={percent}"), seconds, wait)

    def prefs(self, changes, look=None):
        """Settings (and a look) chosen the way Mochi Settings saves them (not filmed)."""
        if look:
            changes = f"**{{**P.choose_look(P.load(), \"{look}\"), **dict({changes})}}"
        said = self.guest("python3 -c 'import sys; sys.path.insert(0, \"/usr/share/mochi/python\"); import mochi_prefs as P; "
                          f"P.update({changes})' 2>&1")
        if said:
            raise RuntimeError(f"settings not saved: {said[-300:]}")

    def guest(self, script, timeout=100):
        self.n += 1
        path = os.path.join(self.serve, f"c{self.n}.sh")
        with open(path + ".tmp", "w") as fh:
            fh.write(script + "\n")
        os.replace(path + ".tmp", path)
        res = os.path.join(self.guest_dir, f"o{self.n}.txt")
        end = time.time() + timeout
        while time.time() < end:
            if os.path.exists(res):
                with open(res, errors="replace") as fh:
                    text = fh.read()
                if text.rstrip().endswith("__END__"):
                    return text.rstrip()[:-7].strip()
            time.sleep(0.1)
        raise RuntimeError(f"guest helper didn't answer: {script[:60]}")

    def hook(self, what):
        self.guest("gdbus call --session --dest org.mochi.Shell --object-path /org/mochi/Shell --method "
                   f"org.gtk.Actions.Activate test \"[<'{what}'>]\" '{{}}'")

    def state(self):
        """What the desktop says about itself; asked again while it is still starting."""
        path = "$HOME/.cache/mochi/shell-state.json"
        for _ in range(20):
            text = self.guest(f"rm -f {path}; gdbus call --session --dest org.mochi.Shell --object-path /org/mochi/Shell --method "
                              "org.gtk.Actions.Activate test \"[<'state'>]\" '{}' >/dev/null 2>&1; "
                              f"for i in $(seq 30); do [ -s {path} ] && break; sleep .1; done; cat {path} 2>/dev/null")
            if text:
                return json.loads(text)
            time.sleep(1)
        raise RuntimeError("the desktop doesn't answer")

    def clients(self):
        try:
            return json.loads(self.guest("hyprctl clients -j") or "[]")
        except ValueError:                       # not Hyprland: the safe session
            return []

    def close_all(self):
        for c in self.clients():
            self.guest(f"hyprctl dispatch 'hl.dsp.window.close({{ window = \"address:{c['address']}\" }})'")
        time.sleep(1.2)
        for c in self.clients():
            self.guest(f"kill {int(c['pid'])}")

    def wait_window(self, before, seconds=45):
        end = time.time() + seconds
        while time.time() < end:
            new = [c for c in self.clients() if c["address"] not in before and c.get("class")]
            if new:
                return new[0]
            time.sleep(0.4)
        return None

    def shot(self, name):
        self.vm.step_shot(self.steps, name)

    def other_firmware(self, kind):
        """The PC is off. It starts from its disk again with other settings of its firmware ("secure": Secure Boot on), which has forgotten all else, as after a reset."""
        self.rec.quit = True
        os.environ["VM_FIRMWARE"] = kind
        if os.path.exists(self.disk + ".vars"):
            os.replace(self.disk + ".vars", self.disk + ".vars-before")
        self.vm = rd.VM(self.work, None, "vm-" + kind, mem=6144, disk=self.disk)
        self.rec = rd.Recorder(self.vm.rec_sock, 12)
        self.rec.start()

    def finish(self):
        self.rec.quit = True
        self.vm.stop()
        self.server.shutdown()
        self.server.server_close()              # the next tour uses the same port
        shutil.copy(os.path.join(self.vm.dir, "serial.log"), os.path.join(self.out, "serial-tour.log"))
        bad = [r for ok, r in self.results if not ok]
        with open(os.path.join(self.out, "tour-report.txt"), "w") as fh:
            passed = sum(r.startswith("PASS") for _, r in self.results)      # a line "SEEN" only says what was there: nothing was checked
            fh.write(f"{passed} passed, {len(bad)} failed\n\n")
            fh.write("\n".join(r for _, r in self.results) + "\n\nCHAPTERS\n")
            for t, title in self.chapters:
                fh.write(f"{int(t) // 60}:{int(t) % 60:02d}  {title}\n")


def menu(t, seconds=90):
    """Until the boot menu is there (1280x720, 01_mochi_gfx): one line is bright from the left to the right, the one that is chosen."""
    file, end = os.path.join(t.work, "menu.ppm"), time.time() + seconds
    while time.time() < end:
        t.vm.q.cmd("screendump", filename=file, format="ppm")
        time.sleep(.2)
        with open(file, "rb") as f:
            _kind, size, _most, data = f.read().split(b"\n", 3)
        w, h = map(int, size.split())
        if (h == 720 or os.environ.get("VM_FIRMWARE") == "secure") and any(sum(c > 90 for c in data[y * w * 3:(y + 1) * w * 3:3]) > w * .6 for y in range(0, h, 4)):
            return True
    return False


def boot(t):
    folder = os.path.join(t.work, "s000")
    t.rec.start_segment(folder)
    if os.environ.get("VM_FIRMWARE") in ("uefi", "secure"):
        # The files that UEFI reads are in a small disk image inside the ISO, so the word for the full desktop is typed: E, at the end of the line "linux", F10.
        t.check(menu(t), "UEFI: the boot menu shows itself")
        t.shot("menu-uefi")
        for k in ("e", "down", "down", "end"):
            t.key(k, .5)
        t.type(f" mochi.session={t.session}", .5)
        t.shot("menu-uefi-typed")
        t.key("f10", 0)
    else:
        time.sleep(6)
        t.key("ret", 0)              # "Start Mochi OS": no need to wait for the countdown
    ok = t.vm.wait_for(rd.desktop_visible, 900, "desktop")
    t.vm.wait_stable(3, 40)
    took = time.time() - t.vm.started
    t.rec.stop_segment()
    time.sleep(0.2)
    t.check(ok, "boots from the boot menu to the desktop", f"{took:.0f} s in the virtual PC")
    t.shot("boot")
    t.cut(0, folder, "Power on", "Boot menu, the Mochi splash, then the desktop with the welcome guide", 3.0,
          f"3x speed, empty screens shortened; it took {took:.0f} s", waiting=4.5)
    if not ok:
        raise RuntimeError("no desktop")
    # Not filmed: start the helper from a terminal, then close the terminal.
    t.key("meta_l-ret", 6)
    t.type(f"curl -s 10.0.2.2:{rd.SHARE_PORT}/a >/tmp/a;systemd-run --user sh /tmp/a\n", 3)
    for c in t.clients():
        if c["class"] == "org.gnome.Ptyxis":
            t.guest(f"hyprctl dispatch 'hl.dsp.window.close({{ window = \"address:{c['address']}\" }})'")
    time.sleep(1)
    t.check("mochi.session=hyprland" in t.guest("cat /proc/cmdline"), "filmed on the full Hyprland desktop")


# ---------------------------------------------------------------- scenes
def welcome(t):
    if not [c for c in t.clients() if c["class"] == "org.mochi.Welcome"]:
        t.guest("systemd-run --user mochi-welcome --force")
        time.sleep(4)
    wins = [c for c in t.clients() if c["class"] == "org.mochi.Welcome"]
    t.check(wins, "the welcome guide opens at first start")
    t.guest(f"hyprctl dispatch 'hl.dsp.focus({{ window = \"address:{wins[0]['address']}\" }})'")
    time.sleep(1.5)
    t.shot("welcome")
    x, y = wins[0]["at"]
    w, h = wins[0]["size"]
    following = (x + w - 90, y + h - 52)
    t.click(*following, 1.8)
    t.shot("welcome-language")
    t.click(*following, 1.6)
    t.click(x + w / 2, y + 220, 3)            # Colourful
    t.check(t.state()["look"] == "colour", "welcome guide: a click changes the whole desktop")
    t.shot("welcome-colourful")
    t.click(x + 170, y + 220, 2.5)            # Monochrome
    for n in range(7):
        t.click(*following, 1.7)
        if n == 1:
            t.shot("welcome-pc")
    t.shot("welcome-last")
    t.click(*following, 1.5)
    t.check(not [c for c in t.clients() if c["class"] == "org.mochi.Welcome"], "all 10 steps, then Done closes it")


def desktop(t):
    t.move(980, 560)
    time.sleep(3.5)
    s = t.state()
    t.check(s["look"] == "pure" and s["wallpapers"][0].endswith("first-light.jpg"), "Pure Monochrome on First Light")
    t.shot("desktop")


def top_bar(t):
    t.press("Mochi menu", 1.6)
    t.shot("menu-mochi")
    for name in ("App menu", "Window", "Go", "Help"):
        t.press(name, 1.3)
    t.shot("menu-help")
    t.key("esc", 0.6)
    t.press(": calendar", 2.2)
    t.check(t.state()["popups"]["calendar"], "a click on the clock opens the calendar")
    t.shot("calendar")
    t.key("esc", 0.8)


def dock(t):
    spots = {k["key"]: k["at"] for k in t.state()["dock_spots"][0]}
    row = 745
    first, last = spots["launcher"], spots["trash"]
    t.move(first, row, 0.5)
    t.move(last, row, 1.7)
    t.move(spots["org.gnome.Nautilus"], row, 0.9)
    t.pause(0.5)
    t.check(max(k["scale"] for k in t.state()["dock_spots"][0]) > 1.3, "icons grow under the pointer")
    t.shot("dock-magnify")
    before = {c["address"] for c in t.clients()}
    t.click(spots["org.gnome.Nautilus"], row, 2.5)
    w = t.wait_window(before, 60)
    t.check(w and "Nautilus" in w["class"], "a click on the dock opens Files", w and w["class"])
    t.pause(0.6)
    t.shot("files")
    t.click(spots["org.gnome.Nautilus"], row, 1.2, "right")
    t.shot("dock-menu")
    t.key("esc", 0.6)
    t.move(640, 300, 0.4)


def dock_hides(t):
    t.prefs("dock_autohide=True")
    time.sleep(2.5)
    t.check(t.state()["dock_hidden"][0] == 1, "Hide the dock: it slides away")
    t.move(640, 799, 0.4)
    t.pause(1.2)
    t.shot("dock-back")
    t.move(640, 400, 0.4)
    t.pause(1)
    t.prefs("dock_autohide=False")
    time.sleep(1)
    t.close_all()


def launcher(t):
    t.key("meta_l-spc", 1.4)
    t.check(t.state()["popups"]["launcher"], "Super + Space opens the launcher")
    t.shot("launcher")
    t.press("Productivity", 1)
    t.press("All apps", 1.2)
    t.shot("launcher-all")
    t.type("calc", 1)
    t.shot("launcher-search")
    before = {c["address"] for c in t.clients()}
    t.key("ret", 1)
    w = t.wait_window(before)
    t.check(w and "Calculator" in w["class"], "typing 'calc' and Enter starts Calculator", w and w["class"])
    t.pause(1.2)
    t.close_all()


def quick(t):
    t.press("Sound:", 1.4)                    # the speaker in the top bar goes straight to the sound page
    t.shot("quick-sound")
    t.press("Back", 1)
    t.check(t.state()["popups"]["quick"], "Quick Settings open from the top bar")
    t.shot("quick-settings")
    t.press("Power mode", 1)
    t.key("esc", 0.6)


def quick_works(t):
    t.key("meta_l-s", 1.5)
    for tile, words, test, want in (
            ("dnd", "Do Not Disturb", "makoctl mode", "do-not-disturb"),
            # Two ways to warm a screen: a program that asks the graphics card, or, where the card can't, Hyprland itself.
            ("night", "Night Light", "hyprctl getoption decoration:screen_shader | grep -q night.frag && echo active || "
             "systemctl --user is-active mochi-night-light", "active"),
            ("dark", "Dark style", "gsettings get org.gnome.desktop.interface color-scheme", "prefer-dark"),
            ("boost", "AI Boost", "mochi-lowram status | head -1 | cut -d' ' -f3", "on")):
        t.press(words, 3 if tile != "boost" else 6)
        real = t.guest(test)
        good = real.split()[-1:] == [want] if tile in ("night", "boost") else want in real
        t.check(good and t.state()["quick"][tile]["on"], f"Quick Settings: {words} really switches on", real)
        if tile == "dark":
            t.shot("quick-dark")
        t.press(words, 2 if tile != "boost" else 6)
        t.check(not t.state()["quick"][tile]["on"], f"Quick Settings: {words} switches off again")
    t.key("esc", 1)


def notifications(t):
    before = int(t.state()["bars"][0]["badge"] or 0)            # AI Boost has said something already
    for n, (who, title, body) in enumerate((("Calendar", "Lunch with Sara", "In 15 minutes"), ("Software", "Updates are ready", "4 apps, 32 MB"),
                                            ("Calendar", "Dentist", "Tomorrow at 9:30"))):
        t.guest(f"notify-send -a {who} '{title}' '{body}'")
        t.pause(0.7)
    t.shot("notifications-arrive")
    badge = t.state()["bars"][0]["badge"]
    t.check(badge == str(before + 3), "the bell counts three new ones", (before, badge))
    t.pause(0.5)
    t.key("meta_l-n", 1.6)
    t.shot("notifications")
    t.press("Clear all", 1.2)
    t.key("esc", 0.6)


def windows(t):
    for _ in range(3):
        t.key("meta_l-ret", 1.3)
    t.check(len(t.clients()) == 3, "three terminals tile side by side", len(t.clients()))
    t.shot("tiling")
    t.key("meta_l-shift-left", 0.8)
    t.key("meta_l-v", 0.9)
    t.key("meta_l-v", 0.8)
    t.key("meta_l-f", 0.9)
    t.key("meta_l-f", 0.8)
    t.key("meta_l-m", 1.2)
    s = t.state()
    t.check(any("1 minimised" in d for d in s["docks"][0]), "Super + M: the window goes into the dock", s["docks"][0])
    t.shot("minimised")
    spot = next(k["at"] for k in s["dock_spots"][0] if k["key"] == "org.gnome.Ptyxis")
    t.click(spot, 745, 1.4)
    t.check(not any("minimised" in d for d in t.state()["docks"][0]), "a click on its icon brings it back")


def workspaces(t):
    t.key("meta_l-shift-2", 0.8)
    t.key("meta_l-2", 1)
    t.key("meta_l-1", 0.9)
    t.key("meta_l-2", 0.9)
    t.check(json.loads(t.guest("hyprctl activeworkspace -j"))["id"] == 2, "Super + 2 slides to workspace 2")
    t.key("meta_l-tab", 1.8)
    t.shot("overview")
    t.check(t.state()["popups"]["overview"], "Super + Tab shows every window and workspace")
    t.key("esc", 0.8)
    t.key("meta_l-1", 0.9)


def open_settings(t, page):
    """The normal Settings window, with a remote control that says where things are."""
    t.close_all()
    shutil.copy(os.path.join(HERE, "../tests/drive_settings.py"), os.path.join(t.serve, "drive_settings.py"))
    t.guest(f"curl -s -o /tmp/drive_settings.py http://10.0.2.2:{rd.SHARE_PORT}/drive_settings.py; rm -f /tmp/settings-answer.json; "
            f"systemd-run --user python3 /tmp/drive_settings.py /tmp/settings-answer.json {page}")
    t.wait_window({c["address"] for c in t.clients()})
    time.sleep(3)
    t.settings_say("look:")


def looks(t):
    for name, look in (("Soft Silver", "silver"), ("Dark Graphite", "graphite"), ("Colourful Glass", "colour"), ("Custom", "custom")):
        t.set(name, 2.2)
        t.check(t.state()["look"] == look, f"look: {name}")
        t.shot("look-" + look)
    t.set("Purple and blue", 2)
    t.shot("palette-purple")
    t.set("Icons: Accent", 1.5)
    t.set("Icons: Colour", 1.5)
    t.set("Pure Monochrome", 1.2)
    t.set("Icons: Monochrome", 1.5)


def wallpapers(t):
    t.settings_say("page:wallpaper")
    time.sleep(1.5)
    for name, wid in (("Silver Forms", "silver-forms"), ("Eclipse", "eclipse"), ("Drift, silver", "drift-mono")):
        t.set(name, 1.8)
        t.check(t.state()["wallpapers"][0].endswith(wid + ".jpg"), f"wallpaper: {name}")
    t.shot("wallpaper-drift")
    t.slide("Blur", 40)
    t.set("Colour", 1)
    t.shot("wallpaper-colour")
    t.set("Restore defaults", 2)
    t.check(t.state()["wallpapers"][0].endswith("first-light.jpg") and not t.state()["prefs"]["wallpaper_blur"],
            "Restore defaults brings First Light back, without blur")


def glass(t):
    t.settings_say("page:glass")
    time.sleep(1.5)
    before = t.state()["alpha"]["dock"]
    t.set("Dock", 1)
    t.slide("Opacity", 12, 1.2)
    clear = t.state()["alpha"]["dock"]
    t.slide("Opacity", 88, 1.6)
    solid = t.state()["alpha"]["dock"]
    t.check(clear < .3 and before < .7 < solid, "glass: the dock's opacity follows the slider", (clear, before, solid))
    t.shot("glass-dock")
    t.set("Everything", 1)
    t.slide("Blur, whole desktop", 5)
    t.slide("Blur, whole desktop", 80)
    t.slide("Corner radius", 90)
    t.shot("glass-corners")
    t.set("Restore defaults", 2)
    t.check(abs(t.state()["alpha"]["dock"] - before) < .01, "Restore defaults brings Mochi's glass back")


def bar_and_dock(t):
    t.settings_say("page:topbar")
    time.sleep(1.5)
    x, y = t.control("Show Weather")
    ex, ey = t.control("Search")
    t.move(x, y)
    t.drag(ex, ey - 12, 1.1, 1.5)
    t.check("weather" in t.state()["bars"][0]["modules"], "top bar: a module dragged out of Hidden", t.state()["bars"][0]["modules"])
    t.shot("bar-weather")
    t.set("Workspaces: Dots", 1.2)
    t.set("Restore defaults", 1.5)
    t.settings_say("page:dock")
    time.sleep(1.2)
    t.slide("Icon size", 80)
    t.set("Position: Left", 1.8)
    t.shot("dock-left")
    t.set("Position: Bottom", 1.2)
    t.set("Restore defaults", 1.5)


def every_page(t):
    keys = ("icons", "motion", "access", "network", "bluetooth", "sound", "display", "notifications", "power", "keyboard", "storage",
            "apps", "features", "users", "privacy", "datetime", "updates", "ai", "aiboost", "graphics", "about", "home")
    bad = []
    for key in keys:
        got = t.settings_say("page:" + key)
        time.sleep(1.1)
        t.shot("settings-" + key)
        if got["page"] != key or len(got["says"]) < 2:
            bad.append(key)
    t.check(not bad, f"all {len(keys) + 5} Settings pages open and say something", bad)


def accessibility(t):
    t.settings_say("page:access")
    time.sleep(1.2)
    t.set("Text size: 125%", 2)
    t.shot("access-text")
    t.set("High contrast", 2)
    t.check(t.state()["alpha"]["quick"] >= .97, "high contrast makes panels solid")
    t.shot("access-contrast")
    t.set("Restore defaults", 2)
    t.set("Magnifier", 2)
    t.move(300, 300, 1)
    t.pause(.6)                              # in the middle of a movement a picture of the screen is half old, half new
    t.shot("access-magnifier")
    t.move(900, 500, 1)
    t.set("Magnifier", 1.2)
    t.close_all()


def ai_ready(t):
    """Not filmed: a small AI model, so the assistant has something to think with."""
    out = t.guest("mochi-ai start; for i in $(seq 40); do curl -sf 127.0.0.1:11434/api/version && break; sleep 1; done", 90)
    got = ""
    for _ in range(3):
        got = t.guest("curl -s -m 85 127.0.0.1:11434/api/pull -d '{\"model\": \"smollm2:135m\"}' | tail -c 200", 95)
        if "success" in got:
            break
    t.check("success" in got, "a small AI model is downloaded (smollm2:135m, 271 MB)", got or out)
    t.guest("mochi-ai stop", 60)
    return "success" in got


def assistant(t):
    t.key("meta_l-a", 1.8)
    t.shot("assistant")
    t.press("Start the engine", 1)
    for _ in range(40):
        if t.state()["assistant"]["state"].endswith(("ready", "in memory")):
            break
        time.sleep(1)
    t.check("smollm2" in t.state()["assistant"]["state"], "the quick panel starts the engine and finds the model", t.state()["assistant"]["state"])
    time.sleep(4)                                 # a PC that is still busy repeats letters
    t.type("Why is the sky blue?", 1.5)
    t.key("ret", 2)
    for _ in range(100):                          # typing on a busy PC arrives late
        s = t.state()["assistant"]
        if s["last"] and not s["busy"]:
            break
        time.sleep(1)
    time.sleep(1)
    t.shot("assistant-answer")
    if t.state()["assistant"]["busy"]:            # a small model can write a whole essay, slowly
        t.press("Stop", 4)
    said = t.state()["assistant"]["last"]
    t.check(len(said) > 20, "Mochi AI answers in the quick panel, on this PC", said)
    time.sleep(1.5)
    t.key("esc", 1)


def ai_app(t):
    t.key("meta_l-shift-a", 1)
    t.wait_window(set())
    time.sleep(5)
    t.shot("ai-app")
    t.move(640, 520)
    for _ in range(6):
        t.vm.q.cmd("input-send-event", events=[{"type": "btn", "data": {"down": True, "button": "wheel-down"}},
                                               {"type": "btn", "data": {"down": False, "button": "wheel-down"}}])
        time.sleep(0.25)
    time.sleep(1.5)
    t.shot("ai-app-models")
    t.guest("mochi-ai stop", 60)
    t.close_all()


def other_apps(t):
    for name, cmd, wait in (("taskmanager", "mochi-taskmanager --performance", 7), ("commands", "mochi-commands --search update", 3.5),
                            ("connections", "mochi-connections", 3.5)):
        t.guest(f"systemd-run --user --scope {cmd} >/dev/null 2>&1 &")
        t.wait_window(set())
        time.sleep(wait)
        t.shot("app-" + name)
        t.close_all()


def lock_ready(t):
    """Not filmed: the live user has no password; give it one, as an installed PC would have."""
    t.key("meta_l-l", 2)
    t.check(t.guest("pidof hyprlock || echo none") == "none", "live USB: lock is refused, with an explanation")
    t.guest("printf '\\n' | sudo -S sh -c 'rm -f /run/mochi/live-no-password; echo liveuser:mochi | chpasswd'")
    time.sleep(5)


def lock(t):
    t.key("meta_l-l", 2)
    t.shot("lock")
    t.type("wrong", 0.4)
    t.key("ret", 1.3)
    t.check(t.guest("pidof hyprlock || echo none") != "none", "a wrong password keeps it locked")
    t.type("mochi", 0.4)
    t.key("ret", 1.5)
    t.check(t.guest("pidof hyprlock || echo none") == "none", "the right password unlocks")


def shell_mib(t):
    """The desktop's own program, with its share of what programs have in common."""
    return round(int(t.guest("awk '/^Pss:/{print $2}' /proc/$(systemctl --user show -p MainPID --value mochi-shell)/smaps_rollup") or 0) / 1024)


def health(t):
    log = t.guest("journalctl --user -b --no-pager -u mochi-shell.service | tail -80")
    t.check("Traceback" not in log and "can't start" not in log, "the desktop's own log has no errors")
    every = t.guest("journalctl --user -b --no-pager | grep -c Traceback")
    t.check(every == "0", "no Mochi app logged an error", every)
    with open(os.path.join(t.out, "shell-journal.txt"), "w") as fh:
        fh.write(log)
    numbers = t.guest("free -m | sed -n 2p; ps -eo rss,comm --sort=-rss | head -12; systemd-analyze; hyprctl configerrors")
    numbers += (f"\nmochi-shell: {t.shell_began} MiB at the start of the film, {shell_mib(t)} MiB at its end. It draws with OpenGL here, and the processor "
                "computes that:\nwhat a graphics card would keep in its own memory counts as the program's. Every panel costs that once.")
    print(numbers, flush=True)
    with open(os.path.join(t.out, "numbers.txt"), "w") as fh:
        fh.write(numbers + "\n")


def shutdown(t):
    t.key("meta_l-shift-e", 2)
    t.shot("session-menu")
    t.press("Shut down", 1.5)
    t.shot("shutdown-confirm")
    t.press("Shut down", 0.5)
    for i in range(90):
        if t.vm.proc.poll() is not None:
            break
        time.sleep(1)
    t.check(t.vm.proc.poll() is not None, "Shut down from the session menu powers the PC off", f"{i} s")


def safe_session(t):
    """The other desktop: no graphics card, chosen by Mochi itself."""
    s = t.state()
    t.check("labwc" in t.guest("pgrep -a labwc") and not t.guest("pgrep -a Hyprland"), "without a graphics card Mochi picks the safe session (labwc)")
    t.check(s["monitors"] == 1 and len(s["docks"]) == 1 and s["alpha"]["quick"] > .95, "safe session: the same bar and dock, as solid panels", s["alpha"])
    t.guest("pkill -f mochi-welcome")
    time.sleep(1.5)
    t.shot("safe-desktop")
    t.key("meta_l-spc", 2)
    t.shot("safe-launcher")
    t.check(t.state()["popups"]["launcher"], "safe session: launcher")
    t.key("esc", 1)
    t.key("meta_l-s", 2)
    t.shot("safe-quick")
    t.press("Do Not Disturb", 1.5)
    s = t.state()
    bell = s["bars"][0]["icons"]["notifications"]
    t.check("do-not-disturb" in t.guest("makoctl mode") and s["quick"]["dnd"]["on"] and (bell["icon"], bell["moves"]) == ("bell-slash", False),
            "safe session: Do Not Disturb really switches on, and the bell is crossed out at once", bell)
    t.press("Do Not Disturb", 1)
    t.key("esc", 1)
    for _ in range(2):
        t.key("meta_l-ret", 2)
    s = t.state()
    t.check(any("2 windows" in d for d in s["docks"][0]), "safe session: the dock lists real windows", s["docks"][0])
    t.key("meta_l-m", 1.5)
    t.check(any("1 minimised" in d for d in t.state()["docks"][0]), "safe session: minimise")
    t.shot("safe-windows")
    t.key("meta_l-2", 1.5)
    t.check("current" in t.state()["bars"][0]["workspaces"][1], "safe session: workspace 2")
    t.key("meta_l-1", 1.2)
    t.guest("pkill foot")
    t.guest("systemd-run --user mochi-settings --page appearance")
    time.sleep(5)
    t.shot("safe-settings")


FILM = (  # title, caption, scene, and either "movement" (filmed slowed down, shown at normal speed) or how fast it is shown
    ("Welcome guide", "Ten short steps; the look changes the desktop at once", welcome, 2),
    ("The desktop", "Pure Monochrome on First Light", desktop, 1),
    ("Top bar", "Mochi menu, app, Window, Go and Help menus, calendar", top_bar, "movement"),
    ("Dock", "Icons grow under the pointer; one click opens Files, right-click for more", dock, "movement"),
    ("Dock that hides", "It slides away, and back when the pointer touches the edge", dock_hides, "movement"),
    ("Launcher", "Super + Space: favourites, categories, search; Enter starts Calculator", launcher, "movement"),
    ("Quick Settings", "Opens from the top bar", quick, "movement"),
    ("Quick Settings at work", "Do Not Disturb, Night Light, Dark style, AI Boost: each one checked in the system", quick_works, 2),
    ("Notifications", "Cards slide in; Super + N shows the list", notifications, "movement"),
    ("Windows", "Tile, float, full screen, minimise into the dock and back", windows, "movement"),
    ("Workspaces and overview", "Super + 1, 2 slides; Super + Tab shows everything", workspaces, "movement"),
    ("Looks", "Settings, Appearance: monochrome, silver, graphite, colourful, your own", looks, 2),
    ("Wallpapers", "Ten of them, or your own pictures", wallpapers, 2),
    ("Glass", "Opacity, blur and corners, for everything or for one part", glass, 3),
    ("Top bar and dock, your way", "Drag modules in; dock size and place", bar_and_dock, 2),
    ("Every Settings page", "Network, sound, display, power, users and the rest", every_page, 2),
    ("Accessibility", "Bigger text, high contrast, magnifier", accessibility, 2),
    ("Mochi AI, quick panel", "Super + A: the engine starts, the answer is made on this PC", assistant, 8),
    ("Mochi AI, the app", "Memory, AI Boost, drivers, models, chat", ai_app, 2),
    ("More Mochi apps", "Task Manager, Commands, Connections", other_apps, 2),
    ("Lock screen", "A wrong password is refused, the right one unlocks", lock, "movement"),
    ("Shut down", "Session menu, confirm, power off", shutdown, 1),
)


def film_info(t, iso, seconds):
    """What a viewer needs to know about the film, in one text file."""
    build = t.build or {}
    lines = ["Mochi OS, the desktop on film", "", f"Film        mochi-tour.mp4, {int(seconds) // 60}:{int(seconds) % 60:02d}",
             f"Build       {build.get('name', '?')} from {os.path.basename(iso)} ({os.path.getsize(iso) / 1e9:.2f} GB)",
             f"Commit      {os.environ.get('GITHUB_SHA', 'local')[:12]}", f"Recorded    {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime())}",
             f"Desktop     {build.get('desktop', '?')}", "Machine     virtual PC (QEMU, no graphics card), 1280 x 800",
             "", "CHAPTERS"]
    lines += [f"{int(at) // 60}:{int(at) % 60:02d}  {title}" for at, title in t.chapters]
    bad = [line for ok, line in t.results if not ok]
    lines += ["", "KNOWN ISSUES IN THIS RECORDING"] + (bad or ["none: every check behind the pictures passed"])
    with open(os.path.join(t.out, "film.txt"), "w") as fh:
        fh.write("\n".join(lines) + "\n")
    print("\n".join(lines), flush=True)


def film(t):
    """Every scene. `t` has booted."""
    t.build = {"name": t.guest(". /etc/os-release; echo $PRETTY_NAME"),
               "desktop": t.guest("hyprctl version | head -1 | cut -d' ' -f1-2") + " with the Mochi shell"}
    # The picture of a window that flies into the dock needs OpenGL; without a graphics card Mochi leaves it out.
    t.guest("systemctl --user set-environment GSK_RENDERER=gl; systemctl --user restart mochi-shell.service; sleep 5")
    t.shell_began = shell_mib(t)
    before = {looks: lambda: open_settings(t, "appearance"), assistant: lambda: ai_ready(t), lock: lambda: lock_ready(t),
              shutdown: lambda: health(t)}
    for title, note, scene, pace in FILM:
        try:
            before.get(scene, lambda: None)()
        except Exception as err:  # noqa: BLE001 - the scene itself will show what is missing
            t.check(False, f"{title}: getting ready", repr(err))
        t.step(title, note, lambda s=scene: s(t), slow=pace == "movement", fast=pace if pace != "movement" else 1)


def run(iso, out, prepare=lambda t: None, only_safe=False):
    """Both boots and the finished film. prepare(t) runs after each start-up, not filmed
    (scripts/preview-vm.py uses it to lay an unreleased desktop over an older ISO)."""
    clips, results, chapters, seconds, build = [], [], [], 0.0, {}
    if not only_safe:
        t = Tour(iso, out)
        try:
            boot(t)
            prepare(t)
            film(t)
        finally:
            t.finish()
        clips, results, chapters, seconds, build = t.clips, t.results, t.chapters, t.seconds, t.build
    # The second desktop: boot again, and let Mochi choose for this PC without a graphics card.
    safe = Tour(iso, out, session=None)
    safe.clips, safe.results, safe.chapters, safe.seconds = clips, results, chapters, seconds
    try:
        boot_safe(safe)
        prepare(safe)
        safe.step("Safe graphics", "Without a graphics card Mochi uses this lighter session: same bar and dock, no blur", lambda: safe_session(safe))
    finally:
        safe.finish()
    safe.build = build
    rd.join_clips(clips, os.path.join(out, "mochi-tour.mp4"))
    film_info(safe, iso, safe.seconds)


def main():
    run(*sys.argv[1:3])
    return 0


def picture(t, name):
    """A picture of the screen, and in words what is on it (scripts/ppm2png.py)."""
    t.shot(name)
    return ppm2png.describe(os.path.join(t.steps, name + ".png"))


def boot_safe(t):
    """Not filmed: start-up of the safe session. (A line of the boot menu may have been chosen before.)"""
    ok = t.vm.wait_for(rd.desktop_visible, 900, "safe desktop")
    t.vm.wait_stable(3, 60)
    t.check(ok, "boots without any graphics driver", f"{time.time() - t.vm.started:.0f} s in the virtual PC")
    if not ok:
        raise RuntimeError("no safe desktop")
    # Everything can be there, and the screen still show confetti (the kernel and the graphics card disagreed about the mode).
    shown = picture(t, "safe-boot")
    t.check(shown.endswith("a desktop"), "and the picture is whole", shown)
    t.key("meta_l-ret", 5)
    t.type(f"curl -s 10.0.2.2:{rd.SHARE_PORT}/a >/tmp/a;systemd-run --user sh /tmp/a\n", 3)
    t.guest("pkill foot")
    time.sleep(1)


if __name__ == "__main__":
    sys.exit(main())
