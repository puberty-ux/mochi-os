"""The audit after Phase 7: Mochi on the disk of an old PC (BIOS) that has to live without a driver for its graphics card.

Whoever installs from the USB stick's safe graphics gets both of its words on the disk: Fedora's installer keeps "nomodeset" and "vga" (anaconda.conf,
preserved_arguments). Here they are written there by hand, with the command from docs/SYSTEM.md, and taken away again.

  Both words      the desktop, in 1024x768
  Only one        nobody can draw: a text says which word is missing
  Taken away      the PC starts as before

And on the way: Low-RAM mode is on when the PC restarts. No service may be switched off for good."""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from audit_live import root  # noqa: E402
from phase0 import part, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402

INSTALLED = True
UNITS = "systemctl list-unit-files --no-legend | grep -v transient | sort > ~/units.{0}; systemctl --user list-unit-files --no-legend | grep -v transient | sort > ~/units.user.{0}"


def words(t, *grubby):
    said = root(t, f"grubby --update-kernel=ALL {' '.join(grubby)}; grep -h ^options /boot/loader/entries/*.conf")
    seen(t, " ".join(grubby), said)
    return said


def restart(t):
    t.guest("(sleep 1; systemctl reboot) > /dev/null 2>&1 &")
    time.sleep(12)


def paused(t):
    """Low-RAM mode (AI Boost) is on when the PC restarts: does it leave anything behind?"""
    t.guest(UNITS.format("before"))
    said = t.guest("mochi-lowram on > /dev/null; cat /run/mochi/lowram.stopped; echo; cat $XDG_RUNTIME_DIR/mochi-lowram-user.stopped 2> /dev/null; echo; echo state: $(cat /run/mochi/lowram.state)")
    t.check("state: on" in said, "Low-RAM mode is on", " ".join(said.split()))


def back(t):
    t.guest(UNITS.format("after"))
    said = t.guest("diff ~/units.before ~/units.after; diff ~/units.user.before ~/units.user.after; ls /run/mochi/lowram.stopped $XDG_RUNTIME_DIR/mochi-lowram-user.stopped 2> /dev/null; "
                   "[ \"$(cat /run/mochi/lowram.state 2> /dev/null)\" = on ] && echo still on")
    t.check(not said.strip(), "after the restart Low-RAM mode is off, and no service was switched off for good", said)
    seen(t, "Low-RAM mode now", t.guest("mochi-lowram status | head -1; systemctl --failed --no-legend"))


def both(t):
    paused(t)
    said = words(t, '--args="nomodeset vga=792"', "--remove-args=mochi.session=hyprland")
    t.check(all(" nomodeset vga=792" in line for line in said.splitlines()), "both words are in every line of the menu", said)
    restart(t)
    t.check(t.log_in(), "with both words the PC starts, and the account logs in")
    size = t.vm.stats()[2]
    t.check(size == (1024, 768), "the picture has 1024 x 768 points", size)
    t.size, before = size, t.size
    shown = tour(t, "picture")(t, "both-words")
    t.check(shown.endswith("a desktop"), "and it is Mochi's desktop", shown)
    t.helper()
    seen(t, "who draws", t.guest("cat /proc/cmdline; cat /sys/class/drm/card*/device/uevent; ls /dev/dri; pgrep -a labwc; head -3 ~/.local/state/mochi/session.log"))
    back(t)
    t.check("labwc" in t.guest("pgrep -a labwc") and "simple-framebuffer" in t.guest("cat /sys/class/drm/card*/device/uevent"), "labwc draws, into the picture of the BIOS")
    t.size = before


def only_one(t):
    said = words(t, "--remove-args=vga")
    t.check(all(" nomodeset" in line and "vga=" not in line for line in said.splitlines()), "only nomodeset is left", said)
    restart(t)
    end = time.time() + 240
    while time.time() < end and t.vm.stats()[2] != (720, 400):
        time.sleep(3)
    time.sleep(75)                                                      # no picture tells when the login screen is there: it is the text screen all the time
    t.shot("one-word-login")
    t.type(t.word + "\n", 12)                                           # the login screen remembers the name
    t.shot("one-word")
    t.fresh()
    t.key("ctrl-alt-f3", 4)
    t.type(t.login + "\n", 3)
    t.type(t.word + "\n", 5)
    t.type(f"curl -s 10.0.2.2:{t.share_port}/a >/tmp/a; setsid sh /tmp/a >/dev/null 2>&1 &\n", 5)
    told = root(t, "cat /dev/vcs1 | fold -w 80")
    t.check("Mochi cannot show its desktop on this PC yet." in told and "nomodeset vga=792" in told, "a text says which words help", told)


def taken_away(t):
    said = words(t, '--remove-args="nomodeset vga"', "--args=mochi.session=hyprland")
    t.check("nomodeset" not in said and "vga=" not in said, "both words are gone", said)
    restart(t)
    t.check(t.log_in(), "without them the PC starts as before")
    t.helper()
    t.check("Hyprland" in t.guest("pgrep -a Hyprland"), "with the full desktop", t.guest("cat /proc/cmdline"))


def scene(t):
    t.close_all()
    for name, fn in (("Both words", both), ("Only one", only_one), ("Taken away", taken_away)):
        part(t, name, fn)
