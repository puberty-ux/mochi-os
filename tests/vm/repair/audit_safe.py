"""The audit after Phase 7: a PC without a usable graphics driver, from the boot menu to the desktop.

Until now the safe session was always reached the automatic way (nothing chosen, no 3D driver). Here somebody asks for it: with the menu's second line, on an
old PC (BIOS) and on a new one (UEFI, Secure Boot on), and with the word mochi.session=safe."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from phase0 import part, seen  # noqa: E402

LINE = "the line for safe graphics"


def start(tour, t, typed):
    t.check(tour.menu(t), "the boot menu shows itself")
    t.shot("menu")
    if typed:
        for k in ("e", "down", "down", "end"):
            t.key(k, .5)
        t.type(" " + typed, .5)
        t.shot("typed")
        t.key("f10", 0)
    else:
        t.key("down", .6)
        t.shot("second-line")
        t.key("ret", 0)
    tour.boot_safe(t)


def look(tour, t, typed):
    line = t.guest("cat /proc/cmdline")
    t.check((typed or "nomodeset mochi.safegfx=1") in line, "started as asked for", line)
    size = t.vm.stats()[2]
    t.check(typed or size == (1280, 720), "the picture has 1280 x 720 points", size)
    why = t.guest("grep 'safe graphics session' ~/.local/state/mochi/session.log")
    t.check(("safe graphics was picked" if typed else "nomodeset was set") in why, "Mochi knows why", why)
    seen(t, "drivers and memory", t.guest("ls /dev/dri 2>&1 | tr '\\n' ' '; free -m | sed -n 2p; echo $WLR_RENDERER $GSK_RENDERER; systemctl --failed --no-legend"))
    tour.safe_session(t)


def RUN(tour, iso, out):
    results = []
    for firmware, typed in (("bios", None), ("secure", None), ("secure", "mochi.session=safe")):
        os.environ["VM_FIRMWARE"] = firmware
        name = f"{'an old PC (BIOS)' if firmware == 'bios' else 'a new PC (Secure Boot on)'}, {typed or LINE}"
        t = tour.Tour(iso, os.path.join(out, firmware + ("-typed" if typed else "")), session=None)
        try:
            part(t, name, lambda t, typed=typed: (start(tour, t, typed), look(tour, t, typed)))
        finally:
            t.finish()
        results += [f"{'PASS' if ok else 'FAIL'}  {name}: {line.split('  ', 1)[1]}" for ok, line in t.results]
    with open(os.path.join(out, "tour-report.txt"), "w") as f:
        bad = sum(r.startswith("FAIL") for r in results)
        f.write(f"{len(results) - bad} passed, {bad} failed\n\n" + "\n".join(results) + "\n")
