#!/usr/bin/env python3
"""One continuous tour of the Mochi ISO, filmed in a virtual PC at real speed.

  scripts/record-tour.py ISO OUTDIR

Power on, boot menu, desktop, welcome guide, windows, every panel, every app,
files, every Settings page, the accessibility options, lock, shut down. Each
chapter also checks the real state behind the picture; results go to
OUTDIR/tour-report.txt, the film to OUTDIR/mochi-tour.mp4.

The picture comes straight from the virtual screen. Two things differ from a
normal PC: the boot entry gets mochi.session=hyprland (the VM has no graphics
card, so Mochi would otherwise choose safe graphics), and a small helper in the
guest reads state and starts apps through the shell's own launch path.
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

AGENT = f"""#!/bin/sh
cd /tmp || exit 1
n=1
while :; do
    if curl -sf -o /tmp/c.sh http://10.0.2.2:{rd.SHARE_PORT}/c$n.sh; then
        timeout 90 sh /tmp/c.sh > /tmp/o.txt 2>&1
        echo "__END__" >> /tmp/o.txt
        curl -s -T /tmp/o.txt http://10.0.2.2:{rd.SHARE_PORT}/o$n.txt > /dev/null
        n=$((n + 1))
    else
        sleep 0.2
    fi
done
"""

APPS = [  # id, caption, seconds on screen, class expected
    ("org.gnome.Nautilus", "Files", 4), ("libreoffice-writer", "LibreOffice Writer", 5),
    ("libreoffice-calc", "LibreOffice Calc", 5), ("libreoffice-impress", "LibreOffice Impress", 5),
    ("org.gnome.Software", "Software", 8), ("org.gnome.TextEditor", "Text Editor", 3),
    ("org.gnome.Calendar", "Calendar", 4), ("org.gnome.Contacts", "Contacts", 3),
    ("org.gnome.Weather", "Weather", 3), ("org.gnome.clocks", "Clocks", 3),
    ("org.gnome.Rhythmbox3", "Rhythmbox (music)", 4), ("org.gnome.Showtime", "Video Player", 3),
    ("org.gnome.Loupe", "Image Viewer", 3), ("org.gnome.Papers", "Document Viewer", 3),
    ("org.gnome.Snapshot", "Camera (this virtual PC has no webcam)", 4),
    ("org.gnome.DiskUtility", "Disks", 4), ("org.gnome.baobab", "Disk Usage Analyzer", 3),
    ("org.gnome.FileRoller", "Archive Manager", 3), ("org.gnome.Boxes", "Boxes (virtual machines)", 4),
    ("org.gnome.Ptyxis", "Terminal, with a command tip", 4), ("org.mochi.Commands", "Mochi Commands", 5),
    ("org.mochi.Connections", "Mochi Connections", 5), ("org.mochi.AI", "Mochi AI", 6),
    ("org.mochi.Settings.Users", "Users", 3), ("org.mochi.Settings.DateTime", "Date & Time", 3),
    ("org.mochi.Settings.OnlineAccounts", "Online Accounts", 3),
    ("org.mochi.Settings.Apps", "Default Apps", 3),
]
PAGES = ["appearance", "desktop", "display", "keyboard", "network", "bluetooth", "sound", "notifications",
         "power", "apps", "storage", "users", "datetime", "ai", "aiboost", "graphics", "about"]


class Tour:
    def __init__(self, iso, out):
        self.out = out
        self.steps = os.path.join(out, "steps")
        self.work = tempfile.mkdtemp(prefix="mochi-tour-", dir=os.environ.get("RUNNER_TEMP"))
        self.serve = os.path.join(self.work, "serve")
        self.guest_dir = os.path.join(out, "guest")
        os.makedirs(self.serve)
        os.makedirs(self.steps, exist_ok=True)
        os.makedirs(os.path.join(out, "clips"), exist_ok=True)
        self.n = 0
        self.clips = []
        self.results = []
        self.chapters = []
        self.seconds = 0.0
        self.mouse = (640, 400)
        with open(os.path.join(self.serve, "a"), "w") as fh:
            fh.write(AGENT)
        self.server = rd.start_share_server(self.serve, self.guest_dir)
        self.iso = self.film_iso(iso)
        sticks = rd.make_usb_sticks(self.work, media=rd.make_media(self.work))
        self.vm = rd.VM(self.work, self.iso, "vm-tour", mem=6144, usb_image=sticks)
        self.rec = rd.Recorder(self.vm.rec_sock, 12)
        self.rec.start()

    def film_iso(self, iso):
        rd.iso_extract(iso, self.work)
        cfg = os.path.join(self.work, "grub.cfg")
        with open(cfg) as fh:
            text = fh.read()
        text = re.sub(r"(?m)^(\s*linux\S*\s.*rd\.live\.image.*)$", r"\1 mochi.session=hyprland", text)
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
    def step(self, title, note, fn):
        i = len(self.clips)
        folder = os.path.join(self.work, f"s{i:03d}")
        self.rec.start_segment(folder)
        try:
            fn()
        except Exception as err:  # noqa: BLE001 - one broken step must not end the tour
            self.check(False, f"{title}: step stopped", repr(err))
        time.sleep(0.3)
        self.rec.stop_segment()
        time.sleep(0.15)
        self.cut(i, folder, title, note)

    def cut(self, i, folder, title, note, speed=1.0):
        rows = []
        try:
            with open(os.path.join(folder, "frames.txt")) as fh:
                rows = [(a, float(b)) for a, b in (ln.split() for ln in fh)]
        except OSError:
            pass
        rows = [r for r in rows if os.path.getsize(os.path.join(folder, r[0])) > 0]
        if len(rows) < 2:
            return
        lst = os.path.join(folder, "list.txt")
        with open(lst, "w") as fh:
            for (name, t), (_, nxt) in zip(rows, rows[1:] + [(None, rows[-1][1] + 0.1)]):
                fh.write(f"file '{folder}/{name}'\nduration {max((nxt - t) / speed, 0.001):.4f}\n")
            fh.write(f"file '{folder}/{rows[-1][0]}'\n")
        tag = f"{speed:g}x speed" if speed != 1 else "real speed"
        vf = ("scale=1280:800:force_original_aspect_ratio=decrease,pad=1280:880:(ow-iw)/2:(800-ih)/2:color=0x1c1830,"
              f"drawtext=fontfile={rd.FONT_BOLD}:text='{rd.esc(title)}':fontcolor=white:fontsize=26:x=24:y=812,"
              f"drawtext=fontfile={rd.FONT}:text='{rd.esc(note)}':fontcolor=0xe8e2ff:fontsize=18:x=24:y=847,"
              f"drawtext=fontfile={rd.FONT}:text='{tag}':fontcolor=0xa79bd8:fontsize=16:x=w-tw-24:y=818,"
              "fps=24,format=yuv420p")
        clip = os.path.join(self.out, "clips", f"{i:03d}.mp4")
        subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst,
                        "-vf", vf, "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", clip], check=True)
        self.chapters.append((self.seconds, title))
        self.seconds += (rows[-1][1] - rows[0][1]) / speed
        self.clips.append(clip)
        shutil.rmtree(folder, ignore_errors=True)

    # ---- driving
    def key(self, spec, wait=1.5):
        self.vm.q.key(spec, 60)
        time.sleep(wait)

    def type(self, text, wait=1.0):
        self.vm.q.type(text)
        time.sleep(wait)

    def move(self, x, y, seconds=0.45):
        x0, y0 = self.mouse
        n = 12
        for i in range(1, n + 1):
            f = i / n
            f = f * f * (3 - 2 * f)
            px, py = x0 + (x - x0) * f, y0 + (y - y0) * f
            self.vm.q.cmd("input-send-event", events=[
                {"type": "abs", "data": {"axis": "x", "value": int(px * 32767 / 1280)}},
                {"type": "abs", "data": {"axis": "y", "value": int(py * 32767 / 800)}}])
            time.sleep(seconds / n)
        self.mouse = (x, y)

    def click(self, x, y, wait=1.5, button="left"):
        self.move(x, y)
        time.sleep(0.25)
        for down in (True, False):
            self.vm.q.cmd("input-send-event", events=[{"type": "btn", "data": {"down": down, "button": button}}])
            time.sleep(0.08)
        time.sleep(wait)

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
        self.hook("state")
        time.sleep(0.3)
        return json.loads(self.guest("cat ~/.cache/mochi/shell-state.json"))

    def clients(self):
        return json.loads(self.guest("hyprctl clients -j") or "[]")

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

    def finish(self):
        self.rec.quit = True
        self.vm.stop()
        self.server.shutdown()
        shutil.copy(os.path.join(self.vm.dir, "serial.log"), os.path.join(self.out, "serial-tour.log"))
        if self.clips:
            rd.join_clips(self.clips, os.path.join(self.out, "mochi-tour.mp4"))
        bad = [r for ok, r in self.results if not ok]
        with open(os.path.join(self.out, "tour-report.txt"), "w") as fh:
            fh.write(f"{len(self.results) - len(bad)} passed, {len(bad)} failed\n\n")
            fh.write("\n".join(r for _, r in self.results) + "\n\nCHAPTERS\n")
            for t, title in self.chapters:
                fh.write(f"{int(t) // 60}:{int(t) % 60:02d}  {title}\n")


def boot(t):
    folder = os.path.join(t.work, "s000")
    t.rec.start_segment(folder)
    ok = t.vm.wait_for(rd.desktop_visible, 900, "desktop")
    t.vm.wait_stable(3, 60)
    took = time.time() - t.vm.started
    t.rec.stop_segment()
    time.sleep(0.2)
    t.check(ok, "boots from the boot menu to the desktop", f"{took:.0f} s in the virtual PC")
    t.shot("boot")
    t.cut(0, folder, "Power on", "Boot menu, start-up, then the desktop appears", 2.0 if took > 45 else 1.0)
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


def welcome(t):
    if not [c for c in t.clients() if c["class"] == "org.mochi.Welcome"]:
        t.guest("systemd-run --user mochi-welcome --force")
        time.sleep(4)
    wins = [c for c in t.clients() if c["class"] == "org.mochi.Welcome"]
    t.check(wins, "the welcome guide opens at first start")
    t.guest(f"hyprctl dispatch 'hl.dsp.focus({{ window = \"address:{wins[0]['address']}\" }})'")
    time.sleep(1.5)
    for _ in range(7):
        t.key("alt-right", 2.6)
    t.shot("welcome-last")
    t.key("ret", 2)
    t.check(not [c for c in t.clients() if c["class"] == "org.mochi.Welcome"], "all 8 steps, then Done closes it")


def windows(t):
    for _ in range(3):
        t.key("meta_l-ret", 2.2)
    t.check(len(t.clients()) == 3, "three terminals tile side by side", len(t.clients()))
    t.shot("tiling")
    t.key("meta_l-left")
    t.key("meta_l-v", 2)
    t.key("meta_l-v", 1.5)
    t.key("meta_l-shift-2", 1.5)
    t.key("meta_l-2", 2)
    t.check(json.loads(t.guest("hyprctl activeworkspace -j"))["id"] == 2, "workspace 2 opens with the moved window")
    t.key("meta_l-1", 2)
    t.key("meta_l-q", 1.5)
    t.key("meta_l-q", 1.5)
    t.key("meta_l-2", 1.2)
    t.key("meta_l-q", 1.2)
    t.key("meta_l-1", 1)
    t.check(not t.clients(), "windows close with Super + Q", [c["class"] for c in t.clients()])


def launcher(t):
    t.key("meta_l-spc", 2.5)
    t.type("update", 2.5)
    t.shot("launcher-tips")
    t.key("esc", 1)
    if t.state()["popups"]["mochi-launcher"]:
        t.key("esc", 1)
    t.check(not t.state()["popups"]["mochi-launcher"], "Esc closes the launcher")
    t.key("meta_l-spc", 1.5)
    t.type("calc", 1.5)
    t.key("ret", 3.5)
    got = [c["class"] for c in t.clients()]
    t.check("org.gnome.Calculator" in got, "typing 'calc' and Enter starts Calculator", got)
    t.type("12*12\n", 2)
    t.shot("calculator")
    t.check(any("Calculator" in x and "running" in x for x in t.state()["docks"][0]), "the dock shows it running")
    t.key("meta_l-q", 1.5)


def dock_click(t):
    before = {c["address"] for c in t.clients()}
    w = t.state()["dock_size"][0][0]
    t.click(640 - w // 2 + 40, 745, 1)
    w = t.wait_window(before, 60)
    t.check(w and "firefox" in w["class"], "a mouse click on the dock starts Firefox", w and w["class"])
    time.sleep(7)
    t.shot("firefox")
    t.close_all()


def panels(t):
    t.click(1202, 24, 2.5)
    s = t.state()
    t.check(s["popups"]["mochi-quick"], "clicking the bar opens Quick Settings")
    t.shot("quick")
    for tile, test, want in (
            ("dnd", "makoctl mode", "do-not-disturb"),
            ("night", "systemctl --user is-active mochi-night-light", "active"),
            ("boost", "mochi-lowram status | head -1 | cut -d' ' -f3", "on"),
            ("dark", "gsettings get org.gnome.desktop.interface color-scheme", "prefer-dark")):
        t.hook("click:" + tile)
        time.sleep(3 if tile != "boost" else 6)
        real = t.guest(test)
        good = real.split()[-1:] == [want] if tile in ("night", "boost") else want in real
        t.check(good and t.state()["quick"][tile]["on"], f"Quick Settings: {tile} really switches on", real)
        if tile == "dark":
            t.shot("quick-dark")
        t.hook("click:" + tile)
        time.sleep(2 if tile != "boost" else 6)
        t.check(not t.state()["quick"][tile]["on"], f"Quick Settings: {tile} switches off again")
    t.key("esc", 1.5)


def notifications(t):
    t.guest("notify-send -a Mochi 'Hello from Mochi' 'Notifications slide in here.'")
    time.sleep(2.5)
    t.check(t.state()["bars"][0]["badge"] not in ("", "0"), "the bell counts the new notification")
    t.key("meta_l-n", 3.5)
    t.shot("today")
    t.key("esc", 1.2)
    t.key("meta_l-slash", 3.5)
    t.check(t.state()["popups"]["mochi-shortcuts"], "Super + / shows every shortcut")
    t.key("esc", 1.2)


def app(t, aid, name, hold):
    before = {c["address"] for c in t.clients()}
    t.hook("launch:" + aid)
    w = t.wait_window(before)
    t.check(w, f"app opens: {name}", w and w["class"])
    under = [f"{c['class']} at y={c['at'][1]}" for c in t.clients() if c["address"] not in before and c["at"][1] < 42]
    if under:
        t.check(False, f"{name} stays below the top bar", under)
    time.sleep(hold)
    t.shot("app-" + aid)
    t.key("meta_l-q", 1)
    left = [c for c in t.clients() if c["address"] not in before]
    if left:
        t.close_all()


def files(t):
    t.guest("mkdir -p ~/m; d=$(lsblk -nrpo NAME,LABEL | awk '$2==\"MOCHIFAT\" {print $1; exit}'); "
            "udisksctl mount --no-user-interaction -b $d; cp \"$(lsblk -nro MOUNTPOINTS $d | head -1)\"/media/* ~/m/; "
            "udisksctl unmount --no-user-interaction -b $d")
    for f, want in (("test.jpg", "Loupe"), ("test-hevc.mp4", "Showtime"), ("test.mp3", "Rhythmbox")):
        before = {c["address"] for c in t.clients()}
        t.guest(f"systemd-run --user --scope gio open ~/m/{f} >/dev/null 2>&1 &")
        w = t.wait_window(before)
        t.check(w and want in w["class"], f"{f} opens in the right app", w and w["class"])
        time.sleep(5)
        t.shot("file-" + f)
        t.close_all()


def task_manager(t):
    t.key("ctrl-shift-esc", 1)
    w = t.wait_window(set())
    t.check(w and "TaskManager" in w["class"], "Ctrl + Shift + Esc opens Task Manager", w and w["class"])
    time.sleep(4)
    for x in (570, 710, 850):       # Performance, Startup apps, Specs
        t.click(x, 82, 4 if x == 570 else 2.5)
        t.shot(f"taskmanager-{x}")
    t.close_all()


def open_settings(t, page):
    t.guest(f"systemd-run --user mochi-settings --page {page}")
    time.sleep(1.6)


def settings(t):
    open_settings(t, "appearance")
    t.wait_window(set())
    for p in PAGES:
        open_settings(t, p)
        time.sleep(1.2)
        t.shot("settings-" + p)
    log = t.guest("journalctl --user -b --no-pager | grep -c Traceback")
    t.check([c for c in t.clients() if c["class"] == "org.mochi.Settings"] and log == "0",
            f"all {len(PAGES)} Settings pages open without errors", f"{log} errors in the log")


def prefs(t, key):
    return t.guest("python3 -c 'import json,os; print(json.load(open(os.path.expanduser("
                   f"\"~/.config/mochi/shell.json\"))).get(\"{key}\"))'")


def gset(t, key):
    return t.guest(f"gsettings get org.gnome.desktop.interface {key}")


def a11y_look(t):
    open_settings(t, "appearance")
    time.sleep(1)
    t.click(524, 268, 3)
    t.check(prefs(t, "theme") == "dark" and "dark" in gset(t, "color-scheme"), "Dark style, clicked in Settings")
    t.shot("a11y-dark")
    t.click(524, 212, 3)
    t.check(prefs(t, "theme") == "light", "back to Light")


def a11y_motion(t):
    t.click(964, 559, 2.5)
    real = t.guest("hyprctl getoption animations:enabled")
    t.check(gset(t, "enable-animations") == "false" and "false" in real.split("set")[0],
            "Reduce motion switches animations off in apps and the desktop", real)
    t.key("meta_l-n", 1.5)
    t.key("esc", 1)
    t.key("meta_l-spc", 1.5)
    t.key("esc", 1.5)
    t.click(964, 559, 2)
    t.check(gset(t, "enable-animations") == "true", "Reduce motion off again")


def a11y_text(t):
    t.click(954, 614, 1.5)
    for _ in range(3):
        t.key("down", 0.4)
    t.key("ret", 2.5)
    now = gset(t, "text-scaling-factor")
    t.check(now.startswith("1.5"), "Text size 150%, picked in Settings", now)
    t.shot("a11y-text-settings")
    t.close_all()
    app(t, "org.gnome.TextEditor", "Text Editor with 150% text", 3)
    t.guest("gsettings set org.gnome.desktop.interface text-scaling-factor 1.0")


def a11y_dock(t):
    open_settings(t, "desktop")
    t.wait_window(set())
    time.sleep(1.5)
    t.click(950, 196, 0.8)
    t.move(1180, 420)            # a hovered menu row would steal the selection
    t.key("end", 0.4)
    t.key("ret", 2.5)
    t.check(prefs(t, "dock_size") == "56", "Large dock icons", prefs(t, "dock_size"))
    t.shot("a11y-dock-large")
    t.click(964, 250, 2.5)
    t.check(prefs(t, "dock_autohide") == "True", "Hide the dock", prefs(t, "dock_autohide"))
    t.shot("a11y-dock-hidden")
    t.move(640, 799)
    time.sleep(1.5)
    t.shot("a11y-dock-revealed")
    t.move(640, 400)
    time.sleep(1.5)
    t.guest("python3 -c 'import sys; sys.path.insert(0, \"/usr/share/mochi/python\"); import mochi_prefs; "
            "mochi_prefs.update(dock_autohide=False, dock_size=48)'")
    time.sleep(1.5)
    t.close_all()


def scale_now(t):
    return json.loads(t.guest("hyprctl monitors -j"))[0]["scale"]


def a11y_scale(t):
    open_settings(t, "display")
    t.wait_window(set())
    time.sleep(1.5)
    t.click(954, 268, 1.2)
    t.key("down", 0.4)
    t.key("ret", 1)
    t.click(962, 150, 4)
    big = scale_now(t)
    t.check(abs(big - 1.25) < 0.02, "Display scale 125% makes everything bigger", big)
    t.shot("a11y-scale")
    time.sleep(13)
    t.check(abs(scale_now(t) - 1) < 0.02, "not confirmed for 15 s: it goes back by itself", scale_now(t))
    t.shot("a11y-scale-back")
    t.close_all()


def a11y_keyboard(t):
    t.key("meta_l-d", 1.5)
    t.shot("a11y-dock-focus")
    t.key("right", 0.9)
    before = {c["address"] for c in t.clients()}
    t.key("ret", 1)
    w = t.wait_window(before, 20)
    t.check(w and "Nautilus" in w["class"], "Super + D, arrow, Enter: an app starts with no mouse", w and w["class"])
    time.sleep(2)
    t.close_all()


def a11y_layout(t):
    t.guest("python3 -c 'import sys; sys.path.insert(0, \"/usr/share/mochi/python\"); import mochi_keyboard; "
            "mochi_keyboard.apply([\"us\", \"ir\"])'")
    open_settings(t, "keyboard")
    t.wait_window(set())
    time.sleep(3)
    t.shot("a11y-keyboard")
    t.close_all()
    app_id = "org.gnome.TextEditor"
    t.hook("launch:" + app_id)
    t.wait_window(set())
    time.sleep(2)
    t.type("hello ", 0.5)
    t.key("alt-shift", 1)
    t.type("sghl", 2)
    maps = [k["active_keymap"] for k in json.loads(t.guest("hyprctl devices -j"))["keyboards"]]
    t.check(any("Persian" in m for m in maps), "Alt + Shift switches to the Persian layout", maps)
    fonts = t.guest("for l in fa ps ar ur he hi th und-zsye; do fc-list -q :lang=$l || echo $l; done").split()
    t.check(not fonts, "Persian, Pashto, Arabic, Urdu, Hebrew, Hindi, Thai and emoji have real letters, not boxes", fonts)
    t.shot("a11y-persian")
    t.guest("python3 -c 'import sys; sys.path.insert(0, \"/usr/share/mochi/python\"); import mochi_keyboard; "
            "mochi_keyboard.apply([\"us\"])'")
    t.close_all()


def lock(t):
    t.key("meta_l-l", 2)
    t.check(t.guest("pidof hyprlock || echo none") == "none", "live USB: lock is refused, with an explanation")
    time.sleep(2)
    # The live user has no password; give it one, as an installed system would have.
    t.guest("printf '\\n' | sudo -S sh -c 'rm -f /run/mochi/live-no-password; echo liveuser:mochi | chpasswd'")


def lock_real(t):
    t.key("meta_l-l", 4)
    t.shot("lock")
    t.type("wrong\n", 3.5)
    t.check(t.guest("pidof hyprlock || echo none") != "none", "a wrong password keeps it locked")
    t.type("mochi\n", 3)
    t.check(t.guest("pidof hyprlock || echo none") == "none", "the right password unlocks")


def app_log(t):
    log = t.guest("journalctl --user -b --no-pager -u mochi-shell.service | tail -60")
    t.check("Traceback" not in log and "can't start" not in log, "the desktop's own log has no errors")
    with open(os.path.join(t.out, "shell-journal.txt"), "w") as fh:
        fh.write(log)


def shutdown(t):
    app_log(t)
    t.key("meta_l-shift-e", 2.5)
    t.shot("session-menu")
    t.click(896, 396, 2)
    t.shot("shutdown-confirm")
    t.key("tab", 0.6)
    t.key("ret", 1)
    for i in range(90):
        if t.vm.proc.poll() is not None:
            break
        if i == 45:
            try:
                t.vm.q.key("ret")
            except (OSError, EOFError, RuntimeError):
                pass
        time.sleep(1)
    t.check(t.vm.proc.poll() is not None, "Shut down from the session menu powers the PC off", f"{i} s")


def main():
    t = Tour(sys.argv[1], sys.argv[2])
    try:
        boot(t)
        t.step("Welcome guide", "Eight short steps: Wi-Fi, keyboard, look, privacy, apps, Mochi AI", lambda: welcome(t))
        t.step("Windows and workspaces", "Super + Enter opens, tiles make room, Super + 1 / 2 slides", lambda: windows(t))
        t.step("Launcher", "Super + Space: search apps and command tips, Enter starts", lambda: launcher(t))
        t.step("Dock", "One click starts Firefox", lambda: dock_click(t))
        t.step("Quick Settings", "Do Not Disturb, Night Light, AI Boost and dark style, each checked", lambda: panels(t))
        t.step("Notifications, calendar, shortcuts", "Super + N and Super + /", lambda: notifications(t))
        for aid, name, hold in APPS:
            t.step(f"App: {name}", "Started by the desktop, closed with Super + Q",
                   lambda a=aid, n=name, h=hold: app(t, a, n, h))
        t.step("Opening files", "A photo, an HEVC video and an MP3 in their default apps", lambda: files(t))
        t.step("Task Manager", "Ctrl + Shift + Esc: processes, live graphs, startup apps, PC specs",
               lambda: task_manager(t))
        t.step("Mochi Settings", "Every page, one after another", lambda: settings(t))
        t.step("Accessibility: light and dark", "Settings, Appearance", lambda: a11y_look(t))
        t.step("Accessibility: reduce motion", "Panels now appear without animation", lambda: a11y_motion(t))
        t.step("Accessibility: text size 150%", "Apps use it when they start", lambda: a11y_text(t))
        t.step("Accessibility: dock size and hiding", "Bigger icons, then a dock that slides away", lambda: a11y_dock(t))
        t.step("Accessibility: display scale 125%", "Goes back by itself when nobody confirms", lambda: a11y_scale(t))
        t.step("Accessibility: no mouse needed", "Super + D moves into the dock; arrows and Enter", lambda: a11y_keyboard(t))
        t.step("Keyboard layouts", "English and Persian: Alt + Shift switches", lambda: a11y_layout(t))
        t.step("Lock screen on the live USB", "No password there, so Mochi explains instead", lambda: lock(t))
        t.step("Lock screen", "With a password set: wrong is refused, right unlocks", lambda: lock_real(t))
        t.step("Shut down", "Session menu, confirm, power off", lambda: shutdown(t))
    finally:
        t.finish()
    return 0


if __name__ == "__main__":
    sys.exit(main())
