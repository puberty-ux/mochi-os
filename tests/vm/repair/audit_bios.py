"""A closer look: an old PC (BIOS), the menu's line for safe graphics. What is on the screen, and what does the system say in its text console?"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from phase0 import say  # noqa: E402

LOOK = ("cat /proc/cmdline; ls -la /dev/dri /dev/fb* 2>&1; cat /proc/fb; ls /sys/bus/platform/devices | grep -iE 'simple|vesa|efi|frame'; ls /sys/bus/platform/drivers | grep -iE 'simple|vesa|efi'; "
        "lsmod | grep -iE 'drm|bochs|vesa'; sudo dmesg | grep -iE 'fb0|vesa|simple|drm|sysfb|framebuffer|screen_info|bochs|nomodeset'; echo ---; cat ~/.local/state/mochi/session.log 2>/dev/null | tail -30; echo ---; "
        "systemctl status greetd --no-pager | tail -12; journalctl -b -u greetd --no-pager | tail -20; loginctl; systemctl --failed --no-legend")


def RUN(tour, iso, out):
    os.environ["VM_FIRMWARE"] = "bios"
    t = tour.Tour(iso, out, session=None)
    try:
        t.check(tour.menu(t), "the boot menu shows itself")
        t.key("down", .6)
        t.shot("line")
        t.key("ret", 0)
        for i in range(8):
            time.sleep(15)
            t.shot(f"after-{15 * (i + 1):03d}s")
            print(15 * (i + 1), t.vm.stats(), flush=True)
        t.key("ctrl-alt-f3", 4)
        t.shot("console-1")
        t.type("liveuser\n", 4)
        t.shot("console-2")
        t.type(f"curl -s 10.0.2.2:{tour.rd.SHARE_PORT}/a >/tmp/a; setsid sh /tmp/a >/dev/null 2>&1 &\n", 4)
        t.shot("console-3")
        say(t, "what it says", LOOK)
    finally:
        t.finish()
