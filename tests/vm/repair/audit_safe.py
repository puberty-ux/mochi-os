"""The audit after Phase 7: a PC without a usable graphics driver, from the boot menu to the desktop.

Until now the safe session was always reached the automatic way (nothing chosen, no 3D driver, but the virtual screen's own small driver). Here somebody asks
for it: with every line of the menu that promises safe graphics, on an old PC (BIOS) and on a new one (UEFI, Secure Boot on), and with the word
mochi.session=safe. And at last an old PC where nobody can draw a picture: the person has to be told what helps.

"card": the virtual screen that the boot loader has no driver of its own for, as in every real PC. "std": the plain one of QEMU."""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from phase0 import part, seen  # noqa: E402

SECOND, SMALLER = ["down"], ["down", "down", "down", "ret"]          # the second line; Troubleshooting, and there the first
PCS = [
    ("old-pc", "an old PC (BIOS), safe graphics", "bios", "std", SECOND, (1024, 768), " nomodeset vga=792 mochi.safegfx=1 "),
    ("old-pc-smaller", "an old PC (BIOS), the smaller picture", "bios", "std", SMALLER, (800, 600), " nomodeset vga=788 mochi.safegfx=1 "),
    ("new-pc", "a new PC (Secure Boot on), safe graphics", "secure", "virtio", SECOND, (1280, 720), " nomodeset bochs.modeset=1 mochi.safegfx=1 "),
    ("new-pc-smaller", "a new PC (Secure Boot on), 1024x768", "secure", "virtio", SMALLER, (1024, 768), " nomodeset bochs.modeset=1 mochi.safegfx=1 "),
    ("plain-screen", "QEMU's plain screen with UEFI, safe graphics", "secure", "std", SECOND, None, " nomodeset bochs.modeset=1 mochi.safegfx=1 "),
    ("typed", "a new PC (Secure Boot on), mochi.session=safe", "secure", "virtio", "mochi.session=safe", None, " mochi.session=safe "),
]


def choose(tour, t, how):
    t.check(tour.menu(t), "the boot menu shows itself")
    if isinstance(how, str):
        for k in ("e", "down", "down", "end"):
            t.key(k, .5)
        t.type(" " + how, .5)
        t.shot("typed")
        t.key("f10", 0)
        return
    for k in how:
        t.key(k, .8)
    t.shot("line")
    t.key("ret", 0)


def look(tour, t, how, size, words):
    line = t.guest("cat /proc/cmdline") + " "
    t.check(words in line, "started with the words of that line", line)
    now = t.size = t.vm.stats()[2]                  # the mouse has to know it, too
    t.check(now == size if size else now[0] >= 1024, "the picture has the size that the line promises" if size else "the picture has a usual size", now)
    why = t.guest("grep 'safe graphics session' ~/.local/state/mochi/session.log")
    t.check(("safe graphics was picked" if isinstance(how, str) else "nomodeset was set") in why, "Mochi knows why", why)
    seen(t, "who draws", t.guest("cat /sys/class/drm/card*/device/uevent | grep -E 'DRIVER|MODALIAS' | tr '\\n' ' '; ls /dev/dri | tr '\\n' ' '; echo; free -m | sed -n 2p; "
                                 "echo $WLR_RENDERER $GSK_RENDERER; systemctl --failed --no-legend"))
    tour.safe_session(t)
    if size and size[0] <= 1024:                    # does everything fit? (Pictures, for somebody who looks at them.)
        t.guest("setsid -f mochi-settings > /dev/null 2>&1")
        time.sleep(6)
        seen(t, "Settings on this small screen", tour.picture(t, "small-settings"))
        t.close_all()
        t.guest("pkill -f mochi-settings; systemd-run --user liveinst")
        time.sleep(75)
        seen(t, "the installer on this small screen", tour.picture(t, "small-installer"))


def nobody_draws(tour, t):
    """An old PC, the normal line with "nomodeset" at its end, as many guides tell people: no driver, and no picture from the BIOS."""
    choose(tour, t, "nomodeset")
    end, told = time.time() + 400, ""
    while time.time() < end and t.vm.stats()[2][1] != 400:                # the text screen of the nineties: 720 x 400 points
        time.sleep(3)
    time.sleep(60)
    t.shot("nobody-draws")
    t.key("ctrl-alt-f3", 4)
    t.type("liveuser\n", 4)
    t.type(f"curl -s 10.0.2.2:{tour.rd.SHARE_PORT}/a >/tmp/a; setsid sh /tmp/a >/dev/null 2>&1 &\n", 5)
    told = t.guest("sudo cat /dev/vcs1 | fold -w 80")
    t.check("Mochi cannot show its desktop on this PC yet." in told and "Start Mochi OS (safe graphics ...)" in told and "Press Enter" in told, "a text says what helps", told)
    t.check("Found 0 GPUs" in t.guest("cat ~/.local/state/mochi/session.log"), "because there is really nothing to draw on")
    t.key("ctrl-alt-f1", 2)
    t.key("ret", 8)
    t.shot("after-enter")
    after = t.guest("sudo cat /dev/vcs1 | fold -w 80")
    t.check("Username" in after or "Authenticate" in after, "after Enter the login screen comes", after)


def RUN(tour, iso, out):
    results = []
    for folder, name, firmware, screen, how, size, words in PCS + [("nobody", "an old PC where nobody can draw", "bios", "std", None, None, "")]:
        os.environ["VM_FIRMWARE"], os.environ["VM_GRAPHICS"] = firmware, screen
        t = tour.Tour(iso, os.path.join(out, folder), session=None)
        try:
            if how is None:
                part(t, name, lambda t: nobody_draws(tour, t))
            else:
                part(t, name, lambda t, how=how, size=size, words=words: (choose(tour, t, how), tour.boot_safe(t), look(tour, t, how, size, words)))
        finally:
            t.finish()
        results += [f"{'PASS' if ok else 'FAIL'}  {name}: {line.split('  ', 1)[1]}" for ok, line in t.results]
        with open(os.path.join(out, "tour-report.txt"), "w") as f:
            bad = sum(r.startswith("FAIL") for r in results)
            f.write(f"{len(results) - bad} passed, {bad} failed\n\n" + "\n".join(results) + "\n")
