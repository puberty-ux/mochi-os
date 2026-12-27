"""Phase 6, second half: NVIDIA's own driver, on a Mochi that was installed on a disk.

A virtual PC has no such card. It gets a pretend one: a folder over /sys/bus/pci/devices with the owner's GTX 1050 Ti in it, for everything that
asks which cards there are. The rest is real: the questions, RPM Fusion's packages, the building, the boot menu, the restarts, the way back, taking it
away. What nobody can see here is the driver drawing a picture: that needs the card.

  A build that fails    whatever is built, fails: Mochi takes everything away again, and says so
  Install               explained, real sizes, password, bar, restart
  The black screen      the PC is switched off and on in the middle; the boot menu's last line starts it with the open driver
  Take it away          with one click, and nothing of it stays"""
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import part, say, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase5_truth import chosen  # noqa: E402
from phase6_care import until  # noqa: E402

INSTALLED = True
NOW = "cat /run/mochi/drivers.json 2>/dev/null"
CARD = r"""#!/bin/bash
# A pretend GTX 1050 Ti instead of the virtual PC's own screen, for everything that reads /sys/bus/pci/devices
set -e
mountpoint -q /sys/bus/pci/devices && exit 0
d=/run/pretend/devices; mkdir -p $d /run/pretend/drivers/nouveau
for x in /sys/bus/pci/devices/*; do case "$(cat $x/class)" in 0x03*) ;; *) ln -s "$(readlink -f $x)" $d/;; esac; done
c=$d/0000:01:00.0; mkdir -p $c
echo 0x030000 > $c/class; echo 0x10de > $c/vendor; echo 0x1c82 > $c/device; echo 0x1043 > $c/subsystem_vendor; echo 0x85d1 > $c/subsystem_device; echo 0xa1 > $c/revision
echo 1 > $c/boot_vga; echo 11 > $c/irq; for i in $(seq 13); do echo "0x0000000000000000 0x0000000000000000 0x0000000000000000"; done > $c/resource
printf '\xde\x10\x82\x1c\x07\x00\x10\x00\xa1\x00\x00\x03\x00\x00\x00\x00' > $c/config; head -c 240 /dev/zero >> $c/config
ln -s /run/pretend/drivers/nouveau $c/driver
mount --bind $d /sys/bus/pci/devices
"""


def root(t, script, seconds=100):
    t.guest("cat > /tmp/r.sh <<'ROOT'\n" + script + "\nROOT")
    return t.guest(f"echo {t.word} | sudo -S -p '' true 2> /dev/null; echo {t.word} | sudo -S -p '' bash /tmp/r.sh 2>&1", seconds)      # the first time sudo lectures


def password(t, wait=2.5):
    """Typed into the window that polkit opens."""
    t.pause(2)
    t.shot("password")
    t.type(t.word, .4)
    t.key("ret", wait)


def graphics(t):
    tour(t, "open_settings")(t, "graphics")
    until(t, "true", lambda _w: any("Driver:" in s for s in t.settings_say("look:")["says"]), 20)
    return t.settings_say("look:")


def offer(t):
    """The button, the real sizes, and what it says."""
    t.set("Look closer…", 1)
    until(t, "true", lambda _w: t.settings_say("look:")["dialog"], 180)
    t.pause(1)
    words = t.settings_say("look:")["dialog"]
    if not words:
        t.shot("no-explanation")
        raise RuntimeError("it doesn't explain anything")
    return words


def watch(t, seconds):
    """Until it is done: [(what it says, how far)]."""
    story, end = [], time.time() + seconds
    while time.time() < end:
        now = json.loads(t.guest(NOW) or "{}")
        if not story or story[-1] != (now.get("says"), now.get("part")):
            story.append((now.get("says"), now.get("part")))
        if now.get("done"):
            break
        time.sleep(2)
    return now, story


def menu(t, seconds=90):
    """Until the boot menu is there (1280x720, 01_mochi_gfx): one line is bright from the left to the right, the one that is chosen."""
    file, end = os.path.join(t.work, "menu.ppm"), time.time() + seconds
    while time.time() < end:
        t.vm.q.cmd("screendump", filename=file, format="ppm")
        time.sleep(.2)
        with open(file, "rb") as f:
            _kind, size, _most, data = f.read().split(b"\n", 3)
        w, h = map(int, size.split())
        if h == 720 and any(sum(c > 90 for c in data[y * w * 3:(y + 1) * w * 3:3]) > w * .6 for y in range(0, h, 4)):
            return True
    return False


def again(t, hard=False, keys=()):
    """The PC starts again: normally, or switched off and on. keys: what is pressed in the boot menu."""
    if hard:
        t.vm.q.cmd("system_reset")
    if keys:
        t.check(menu(t), "the boot menu shows itself")
        t.shot(f"menu-{t.starts}")
        for k in keys:
            t.key(k, .5)
            t.shot(f"menu-{t.starts}-{k}")
    time.sleep(14 if keys else 26)                   # a black screen stands still, too: log_in mustn't take it for the login
    t.starts += 1
    ok = t.log_in()
    t.helper()
    t.close_all()
    return ok


def nothing_left(t, when):
    said = root(t, "rpm -qa '*nvidia*' | grep -v firmware; grep -l nouveau /boot/loader/entries/*.conf /etc/kernel/cmdline 2>/dev/null; cat /boot/grub2/custom.cfg 2>/dev/null; ls /lib/modules/*/extra 2>/dev/null; echo end")
    t.check(said == "end", f"{when}: nothing of the driver is left", said)


def failing(t):
    root(t, "echo '%__make /bin/false' > /etc/rpm/macros.zz-pretend")        # whatever is built: it fails
    s = graphics(t)
    t.shot("graphics")
    t.check(any("NVIDIA 580xx fits" in w and "1050 Ti" in w for w in s["says"]), "Settings knows the card, and which driver is the right one for it", [w for w in s["says"] if "NVIDIA" in w])
    words = offer(t)
    t.shot("explained")
    t.check(any("MB are downloaded" in w for w in words) and any("stays installed" in w for w in words) and any("open graphics driver" in w for w in words), "explained first: the real size, the building, the way back", words)
    seen(t, "the explanation", words)
    t.set("Install", 1)
    password(t)
    now, story = watch(t, 900)
    seen(t, "what it said meanwhile", story)
    t.check(now.get("done") and "Nothing was changed" in (now.get("error") or ""), "a driver that can't be built: Mochi says so", now)
    time.sleep(3)
    t.check(any("didn't work" in w for w in t.settings_say("look:")["says"]), "Settings says it, too", t.settings_say("look:")["says"])
    t.shot("failed")
    nothing_left(t, "after a failed build")
    root(t, "rm /etc/rpm/macros.zz-pretend")


def install(t):
    kernel = t.guest("uname -r")
    graphics(t)

    def ask():
        offer(t)
        t.pause(3)
        t.set("Install", 1)
        password(t, 6)
    t.step("NVIDIA's own driver", "First what happens, the real size, and the way back. Then the password", ask)
    t.shot("installing")
    t.close_all()                                    # the window is closed: it goes on
    busy = t.guest("systemd-inhibit --list --no-legend | grep -i driver")
    t.key("meta_l-shift-e", 2)
    t.pause(1.2)
    t.press("Shut down", 1.5)
    t.shot("better-wait")                            # “Better wait: The graphics driver is being installed.”
    t.key("esc", .8)
    t.key("esc", .8)
    t.check("The graphics driver is being installed" in busy, "nobody switches the PC off meanwhile without being told", busy)
    now, story = watch(t, 1200)
    seen(t, "what it said meanwhile", story)
    t.check(now.get("done") and not now.get("error") and now.get("restart"), "installed and built", (now, t.guest("tail -40 /var/log/mochi-drivers.log") if now.get("error") else ""))
    module = root(t, f"modinfo -F version nvidia; ls /lib/modules/{kernel}/extra/nvidia-580xx/; modprobe nvidia 2>&1; dmesg | grep -i nvrm | tail -3")
    t.check("580." in module and "nvidia-drm.ko.xz" in module and "No NVIDIA GPU found" in module, "the driver was built for this kernel, starts, and only misses its card", module)
    menu = root(t, "cat /boot/grub2/custom.cfg; grub2-script-check /boot/grub2/custom.cfg && echo right; grub2-editenv - list; grep -h ^options /boot/loader/entries/*.conf")
    t.check("with the open graphics driver" in menu and "right" in menu and "menu_show_once=1" in menu, "the boot menu has a way back, and shows itself next time", menu)
    t.check(kernel in t.guest("rpm -q kernel-core --qf '%{VERSION}-%{RELEASE}.%{ARCH}\\n'"), "the kernel that worked before is still there", t.guest("rpm -q kernel-core"))
    s = graphics(t)
    t.shot("installed")
    t.check(any("The driver is installed" in w for w in s["says"]), "Settings, opened again: installed, and it wants a restart", s["says"])

    def restart():
        t.set("Restart…", 1.5)
        t.set("Restart", 4)
    t.step("Restart", "", restart)
    t.check(again(t, keys=("ret",)), "it starts again, with the new driver")
    said = t.guest("cat /proc/cmdline; lsmod | grep -c '^nvidia'; systemctl is-active nvidia-fallback")
    t.check("rd.driver.blacklist=nouveau" in said, "a normal start asks for NVIDIA's driver", said)
    s = graphics(t)
    t.shot("without-card")
    t.check(any("installed, but doesn't run" in w for w in s["says"]), "without a real card it can't run, and Settings says that", s["says"])
    t.close_all()


def black(t):
    """The screen stays black: a person holds the power button, starts again, and takes the last line of the menu."""
    t.guest("(sleep 1; systemctl reboot) > /dev/null 2>&1 &")
    time.sleep(45)                                   # at the login; nobody can see it
    t.shot("nobody-logs-in")
    t.check(again(t, hard=True, keys=("end", "ret")), "switched off and on: it starts with the last line of the boot menu")
    said = t.guest("cat /proc/cmdline")
    t.check("modprobe.blacklist=nvidia,nvidia_drm" in said and "blacklist=nouveau" not in said, "that line starts the open driver", said)
    s = graphics(t)
    t.shot("open-line")
    t.check(any("This start uses the open driver" in w for w in s["says"]), "Settings knows it", s["says"])


def away(t):
    graphics(t)

    def go():
        t.set("Back to the open driver…", 1.5)
        t.pause(1.5)
        t.shot("back")
        t.set("Take it away", 1)
        password(t, 4)
    t.step("Back to the open driver", "One click, the password, a restart", go)
    now, story = watch(t, 600)
    seen(t, "what it said meanwhile", story)
    t.check(now.get("done") and not now.get("error"), "taken away", (now, t.guest("tail -30 /var/log/mochi-drivers.log") if now.get("error") else ""))
    nothing_left(t, "taken away")
    t.guest("(sleep 1; systemctl reboot) > /dev/null 2>&1 &")
    t.check(again(t), "it starts as on the first day")
    said = t.guest("cat /proc/cmdline; lsinitrd --version >/dev/null 2>&1; systemctl --failed --no-legend --plain")
    t.check("nouveau" not in said and "nvidia" not in said, "and nothing in its start speaks of drivers any more", said)
    s = graphics(t)
    t.check(any("NVIDIA 580xx fits" in w for w in s["says"]), "Settings offers it again", s["says"])
    t.shot("as-before")


PARTS = (("A build that fails", failing), ("Install", install), ("The black screen", black), ("Take it away", away))


def scene(t):
    t.starts = 0
    t.close_all()
    root(t, "cat > /usr/local/bin/pretend-card <<'CARD'\n" + CARD + "CARD\nchmod +x /usr/local/bin/pretend-card\n"
         "printf '[Unit]\\nDescription=A pretend graphics card\\nBefore=greetd.service\\n[Service]\\nType=oneshot\\nExecStart=/bin/bash /usr/local/bin/pretend-card\\n[Install]\\nWantedBy=multi-user.target\\n' > /etc/systemd/system/pretend-card.service\n"
         "systemctl daemon-reload; systemctl enable --now pretend-card")
    say(t, "the pretend card", "lspci -mm | grep VGA; mochi-drivers detect; mochi-drivers plan; rpm -q grubby; grubby --info=ALL 2>/dev/null | head -8; ls /etc/grub.d; df -h / /tmp | cat; findmnt -no FSTYPE,SOURCE /; cat /etc/kernel/cmdline")
    for name, fn in chosen(PARTS):
        part(t, name, fn)
