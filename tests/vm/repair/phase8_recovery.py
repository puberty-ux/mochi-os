"""Phase 8: docs/RECOVERY.md, followed word by word on an installed Mochi (an old PC with BIOS).

  A word in the boot menu   e, the end of the line, "nomodeset vga=792", F10: the safe session comes, this one time
  No desktop at all         neither Hyprland nor labwc is there any more. Ctrl + Alt + F3, and the lines of the guide lead back to the state before
  The files                 the USB stick is started beside that disk. Files finds it, and the person's own files can be read and copied"""
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from phase0 import part, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase5_truth import chosen  # noqa: E402
from phase6_earlier import states  # noqa: E402
from phase6_nvidia import again, root  # noqa: E402

INSTALLED = True
with open(os.path.join(HERE, "../../../docs/RECOVERY.md"), encoding="utf-8") as _fh:
    GUIDE = _fh.read()


def restart(t, seconds=10):
    t.guest("(sleep 1; systemctl reboot) > /dev/null 2>&1 &")
    time.sleep(seconds)


def word(t):
    words = re.search(r"on an old PC with BIOS `(nomodeset vga=\d+)`", GUIDE)[1]
    restart(t, 0)                                           # the menu is there for five seconds only
    t.check(tour(t, "menu")(t), "the boot menu shows itself")

    def typed():
        for k in ("e", "down", "down", "down", "end"):
            t.key(k, .5)
        t.type(" " + words, 1.5)
        t.shot("boot-menu-typed")
        t.key("f10", 0)
    t.step("Black screen? A word in the boot menu", f"The key E, the end of the line \"linux\", then: {words}, and F10", typed)
    t.check(t.log_in(), "with the words typed there the PC starts, and the account logs in")
    size, before = t.vm.stats()[2], t.size
    t.check(size == (1024, 768), "in the picture that the PC's own firmware offers", size)
    t.size = size
    shown = tour(t, "picture")(t, "safe-session")
    t.check(shown.endswith("a desktop"), "it is Mochi's desktop", shown)
    t.helper()
    t.check("labwc" in t.guest("pgrep -a labwc") and words in t.guest("cat /proc/cmdline"), "the safe session", t.guest("head -3 ~/.local/state/mochi/session.log"))
    restart(t)
    t.size = before
    t.check(again(t), "the next start is as always")
    t.check("Hyprland" in t.guest("pgrep -a Hyprland") and "nomodeset" not in t.guest("cat /proc/cmdline"), "the words counted for one start only")


def console(t):
    """The lines of the guide, typed. The state's name is read from the screen by a person; the test knows it already."""
    lines = re.findall(r"(?m)^\s*(sudo .*)$", GUIDE)
    t.check(lines == ["sudo mochi-earlier list", "sudo mochi-earlier back NAME", "sudo systemctl reboot"], "the guide's lines", lines)
    t.guest("mkdir -p ~/Documents; echo mine > ~/Documents/mine.txt")
    root(t, "mochi-earlier make update")
    name = states(t)["states"][0]["name"]
    root(t, "echo broken > /etc/mochi-test; rm -f /usr/bin/Hyprland /usr/bin/hyprland /usr/bin/start-hyprland /usr/bin/labwc; ls /usr/bin | grep -i -E 'hyprland$|labwc$'")
    restart(t)
    time.sleep(75)                                          # the PC starts, and the login screen is there
    t.shot("login")

    def nothing():
        t.type(t.word + "\n", 25)
        t.shot("no-desktop-comes")
    t.step("An accident: no desktop comes any more", "Hyprland and labwc are both gone. Mochi says what it knows", nothing, fast=6)

    def there():
        t.key("ctrl-alt-f3", 4)
        t.type(t.login + "\n", 3)
        t.type(t.word + "\n", 5)
        t.type(lines[0] + "\n", 3)
        t.type(t.word + "\n", 6)
        t.shot("the-list")
        t.type(lines[1].replace("NAME", name) + "\n", 60)
        t.shot("gone-back")
        t.type(lines[2] + "\n", 12)
    t.step("Going back without a desktop", "Ctrl + Alt + F3, the name, the password, and three lines", there, fast=6)
    t.check(again(t), "the PC starts with the state from before the trouble")
    said = t.guest("cat /etc/mochi-test; cat ~/Documents/mine.txt; pgrep -a Hyprland; systemctl --failed --no-legend --plain")
    t.check("No such file" in said and "mine" in said.splitlines() and "Hyprland" in said, "the desktop is back, and the person's file is there", said)


PARTS = [("A word in the boot menu", word), ("No desktop at all", console)]


def scene(t):
    t.starts = 0
    t.close_all()
    for name, fn in chosen(PARTS):
        part(t, name, fn)


def STICK(t):                                               # noqa: N802
    """The live USB stick, on the PC whose disk has the Mochi from above."""
    def files(t):
        t.close_all()                                       # (the welcome guide)
        seen(t, "the disks", t.guest("lsblk -no NAME,FSTYPE,LABEL,SIZE,MOUNTPOINTS; id -un; id -u"))
        disk = t.guest("lsblk -nrpo NAME,FSTYPE | awk '$2 == \"btrfs\" {print $1; exit}'").strip()
        found = {}

        def look():
            t.guest("systemd-run --user --quiet nautilus --new-window")
            time.sleep(7)
            t.shot("files")
            found["said"] = t.guest(f"timeout 60 gio mount -d {disk} 2>&1; findmnt -no TARGET {disk}")            # what a click on it does
            found["where"] = found["said"].strip().splitlines()[-1] if "/run/media" in found["said"] else ""
            time.sleep(3)
            t.shot("files-with-the-disk")
            t.guest(f"systemd-run --user --quiet nautilus --new-window '{found['where']}/home'")
            time.sleep(6)
            t.shot("the-disk")
        t.step("The person's files, with the USB stick", "The PC was started from it. Its own disk is in Files, and in it the folder \"home\"", look)
        where = found["where"]
        t.check(where, "a click on the disk opens it, without a password", found["said"])
        said = t.guest(f"ls '{where}' '{where}/home'; cp '{where}/home/{t.login}/Documents/mine.txt' ~/Desktop/ && cat ~/Desktop/mine.txt")
        t.check(said.strip().endswith("mine"), "the folder home, the person's folder, and the file in it can be copied", said)
    part(t, "The files, with the USB stick", files)

