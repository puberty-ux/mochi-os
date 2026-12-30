"""AI Boost pauses services and wakes all of them again (B64).

Files has its Network place open, so it asks avahi (the service that finds PCs and printers by name) for something all the time, and
wakes it when it is gone. The old helper stopped one service after the other: avahi was woken in between and stopped in the middle
of its start, where it crashes, and afterwards only its socket was started again. Now everything stops and starts in one go."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import seen  # noqa: E402

RUNS = "for u in $(sed -n 's/^SYSTEM_UNITS=\"\\(.*\\)\"/\\1/p' /etc/mochi/lowram.conf); do [ \"$(systemctl is-active $u)\" = active ] && echo $u; done"
CRASHES = "coredumpctl list --no-pager 2>/dev/null | grep -c avahi-daemon"
BY_THEMSELVES = {"packagekit.service", "fwupd.service", "geoclue.service"}      # end when nobody needs them


def scene(t):
    t.close_all()
    t.guest("systemd-run --user --collect --quiet nautilus --new-window; sleep 6; (timeout 20 gio list network:///; timeout 20 gio mount dns-sd:///; timeout 20 gio list dns-sd:///) > /dev/null 2>&1", 90)
    t.check(t.guest("pgrep -c gvfsd-dnssd") == "1", "Files looks for other PCs in the network")
    before = set(t.guest(RUNS).split()) - BY_THEMSELVES
    seen(t, "running before", sorted(before))
    t.check({"avahi-daemon.service", "avahi-daemon.socket"} <= before and t.guest(CRASHES) == "0", "avahi runs and hasn't crashed")
    missing, paused = [], []
    for turn in range(6):
        t.guest(f"mochi-lowram on > /dev/null 2>&1; sleep {1 + turn}", 60)
        paused.append(before - set(t.guest(RUNS).split()))
        t.guest("mochi-lowram off > /dev/null 2>&1; sleep 3", 60)
        missing.append(before - set(t.guest(RUNS).split()))
    seen(t, "paused, each time", [sorted(p) for p in paused])
    t.check(all(paused), "AI Boost pauses something each time")
    t.check(not any(missing), "switched off: everything runs again that ran before, six times", [sorted(m) for m in missing])
    t.check(t.guest(CRASHES) == "0", "and avahi hasn't crashed", t.guest(CRASHES))
    t.close_all()
