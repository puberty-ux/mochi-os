"""Phase 5, a look around: does the virtual PC work as a laptop, and what do the services say in it?"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../laptop"))
from host import SUDO, buds, hand_over, laptop  # noqa: E402

LAPTOP = True


def look(t, name):
    t.guest("mochi-shell-ctl quick-settings; sleep 2")
    t.shot(name)
    t.guest("mochi-shell-ctl quick-settings; sleep 1")


def say(t, title, text):
    print(f"## {title}\n{text}\n", flush=True)


def scene(t):
    say(t, "handed over", hand_over(t))
    say(t, "power supply", t.guest("grep -H . /sys/class/power_supply/*/{status,capacity,online} 2>/dev/null; upower -i /org/freedesktop/UPower/devices/DisplayDevice | head -20"))
    laptop(t, "screen")
    laptop(t, "battery", 42)
    laptop(t, "wifi", "/tmp/laptop/mac80211_hwsim.ko.xz")
    buds(t)
    say(t, "network", t.guest("sleep 6; nmcli dev; nmcli dev wifi list --rescan yes; mochi-net status"))
    say(t, "bluetooth", t.guest("bluetoothctl show | head -12; mochi-bt status; systemctl status mochi-buds --no-pager | tail -5"))
    say(t, "rfkill", t.guest("ls -l /dev/rfkill; getfacl -p /dev/rfkill; for r in /sys/class/rfkill/*; do echo $(cat $r/type $r/soft $r/hard); done"))
    say(t, "brightness", t.guest("grep -H . /sys/class/backlight/*/{type,brightness,max_brightness}; brightnessctl -c backlight -e4 -n2 set 5%-; cat /sys/class/backlight/*/actual_brightness"))
    say(t, "night light", t.guest("cd /usr/share/mochi/python; python3 -c 'import mochi_graphics as g, glob; print({n: (g.atomic(n), g.matrix(n)) for n in glob.glob(\"/dev/dri/card*\")}, g.tints())' 2>&1; "
                                  "ls -la $XDG_RUNTIME_DIR/systemd/transient | head; hyprctl getoption decoration:screen_shader -j"))
    say(t, "power modes", t.guest("busctl get-property org.freedesktop.UPower.PowerProfiles /org/freedesktop/UPower/PowerProfiles org.freedesktop.UPower.PowerProfiles ActiveProfile Profiles"))
    say(t, "state", {k: v for k, v in t.state().items() if k in ("bars", "quick")})
    look(t, "laptop")
    t.hook("page:wifi")
    t.guest("sleep 4")
    t.shot("laptop-wifi")
    t.hook("page:bt")
    t.guest("sleep 2")
    t.shot("laptop-bluetooth")
    say(t, "journal", t.guest("journalctl --user -b -u mochi-shell --no-pager | tail -20; sudo -n dmesg 2>/dev/null | tail -5"))
    t.check(SUDO, "looked around")
