"""The button on the desktop's own message has to open Settings every time, not nearly every time.

One run of phase1_drawing.py lost a press: the message had been forgotten by the notification
service after 15 seconds, although important ones stay. This shows the message and presses its
button again and again, now and then after a longer wait, and writes down what every program of the
chain (notify-send, systemd-run, Settings) said."""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import say, seen  # noqa: E402
from phase0_pointer import SUDO  # noqa: E402

GRAPHICS = "virtio"
TIMES = 10
WRAPPERS = r"""
cat > /tmp/systemd-run <<'X'
#!/bin/bash
echo "$(date +%T.%N) systemd-run $*" >> /tmp/chain.log
/usr/bin/systemd-run "$@" 2>> /tmp/chain.log
echo "$(date +%T.%N) systemd-run ended with $?" >> /tmp/chain.log
X
cat > /tmp/notify-send <<'X'
#!/bin/bash
out=$(/usr/bin/notify-send "$@" 2>> /tmp/chain.log); rc=$?
echo "$(date +%T.%N) notify-send ended with $rc, said [$out]" >> /tmp/chain.log
printf '%s\n' "$out"
X
"""


def scene(t):
    t.close_all()
    t.guest(WRAPPERS + f"{SUDO} install -m 755 /tmp/systemd-run /tmp/notify-send /usr/local/bin/")
    say(t, "the wrappers are used", "systemctl --user show-environment | grep ^PATH; ls -l /usr/local/bin")
    lost = 0
    for n in range(1, TIMES + 1):
        t.move(640, 400, .2)
        t.guest("rm -f /tmp/chain.log; python3 -c 'import sys; sys.path.insert(0, \"/usr/share/mochi/python\"); import mochi_graphics as g\n"
                "with g._memory() as s: s[\"tell\"] = \"The desktop crashed twice while drawing with OpenGL. Now the processor draws it.\"'; "
                "systemctl --user restart mochi-shell")
        for _ in range(40):
            time.sleep(.5)
            if t.state()["toasts"]:
                break
        time.sleep(19 if n % 4 == 1 else n % 4)
        t.move(1049, 158, .5)
        time.sleep(.4)
        t.click(1049, 158, .5)
        clicked = time.time()
        came = None
        while time.time() - clicked < 12:
            if any(c["class"] == "org.mochi.Settings" for c in t.clients()):
                came = time.time() - clicked
                break
            time.sleep(.4)
        if came is None:
            lost += 1
            t.shot(f"lost-{n}")
            say(t, f"press {n} was lost", "cat /tmp/chain.log; echo ---; ps aux | grep -E 'notify-send|mochi-settings|systemd-run' | grep -v grep; echo ---; "
                "makoctl list -j; makoctl history -j | head -20; echo ---; systemctl --user list-units --all --no-pager 'app-mochi*' 'run-*'; echo ---; "
                "journalctl --user -b --no-pager --since '-40s' | tail -60; echo ---; coredumpctl list --no-pager 2>&1 | tail -5; "
                "busctl --user list --no-pager | grep -i 'mochi\\|Notifications'")
        else:
            print(f"press {n}: Settings after {came:.1f} s", flush=True)
            if n < 3:
                say(t, "the chain when it works", "cat /tmp/chain.log")
        t.close_all()
    seen(t, "presses, lost ones", (TIMES, lost))
    t.check(lost == 0, "the button opens Settings every time", f"{TIMES - lost} of {TIMES}")
