#!/usr/bin/python3
"""A virtual PC becomes a laptop: Wi-Fi, Bluetooth, a battery, a screen with a brightness.  (Runs in it, as root.)

Everything below the desktop is real: the kernel's drivers, NetworkManager, wpa_supplicant, BlueZ, UPower, logind.
Only the hardware at the very bottom is pretended, by the kernel's own test parts and by the table in laptop.asl.

  laptop.py screen [off]                 a chip that dims the screen (/sys/class/backlight), or none
  laptop.py battery 42 [charging|full]   what the battery says from now on (see laptop.asl)
  laptop.py key brighter|darker          the laptop's own keys
  laptop.py wifi [HWSIM.ko]              a Wi-Fi adapter, and three routers nearby (their passwords: "correct horse")
  laptop.py signal -60 [HomeNet]         how strongly the adapter hears them (or one of them), in dBm
  laptop.py router HomeNet on|off|again  one of them loses its power
"""

import contextlib
import glob
import os
import subprocess
import sys
import time

RUN = "/run/mochi-laptop"
ALARM = "/sys/class/power_supply/BAT0/alarm"
ROUTERS = {"HomeNet": (2437, "psk"), "Cafe": (2412, "open"), "Neighbours": (2462, "sae")}


def run(*argv, check=True, **kw):
    return subprocess.run(argv, check=check, text=True, capture_output=True, **kw).stdout


def write(path, text):
    with open(path, "w", encoding="ascii") as f:
        f.write(str(text))


def read(path):
    with open(path, encoding="ascii") as f:
        return f.read().strip()


def screen(there="on"):
    """The kernel's pretend bus (i2c-stub) with a chip on it that a real driver looks after."""
    run("modprobe", "i2c-stub", "chip_addr=0x30")
    run("modprobe", "ktz8866")
    bus = next(os.path.dirname(n) for n in glob.glob("/sys/bus/i2c/devices/i2c-*/name") if "SMBus stub" in read(n))
    if there == "on":
        write(bus + "/new_device", "ktz8866 0x30\n")
    else:
        write(bus + "/delete_device", "0x30\n")


def battery(percent, state="on-battery"):
    write(ALARM, 1000 * (100000 + {"on-battery": 1000, "charging": 2000, "full": 3000}[state] + int(percent)))


def key(name):
    write(ALARM, 1000 * {"brighter": 104001, "darker": 104002}[name])


def phys():
    return {os.path.basename(p): int(read(p + "/index")) for p in glob.glob("/sys/class/ieee80211/phy*")}


def wifi(module=None):
    """Radios that hear each other. One stays here, the others are the routers: in a network of their own, so that what
    is sent really goes through the air."""
    run("mount", "-t", "debugfs", "none", "/sys/kernel/debug", check=False)      # it may be there already
    os.makedirs(RUN, exist_ok=True)
    run("modprobe", "mac80211")
    run(*(["insmod", module] if module else ["modprobe", "mac80211_hwsim"]), f"radios={1 + len(ROUTERS)}")
    time.sleep(1)
    _here, *there = sorted(phys(), key=lambda p: phys()[p])
    run("ip", "netns", "add", "air")
    names = {}
    for phy in there:
        names[phy] = os.path.basename(glob.glob(f"/sys/class/ieee80211/{phy}/device/net/*")[0])
        run("nmcli", "device", "set", names[phy], "managed", "no", check=False)
    for n, (phy, (ssid, (freq, kind))) in enumerate(zip(there, ROUTERS.items())):
        run("iw", "phy", phy, "set", "netns", "name", "air")
        run("ip", "-n", "air", "address", "add", f"192.168.{77 + n}.1/24", "dev", names[phy])
        run("ip", "-n", "air", "link", "set", names[phy], "up")
        lock = {"open": "key_mgmt=NONE", "psk": 'key_mgmt=WPA-PSK\n proto=RSN\n psk="correct horse"',
                "sae": 'key_mgmt=SAE\n proto=RSN\n ieee80211w=2\n sae_password="correct horse"'}[kind]
        write(f"{RUN}/{ssid}.conf", f'network={{\n ssid="{ssid}"\n mode=2\n frequency={freq}\n {lock}\n}}\n')
        write(f"{RUN}/{ssid}.name", names[phy])
        write(f"{RUN}/{ssid}.phy", phy)
        router(ssid, "on")
        run("ip", "netns", "exec", "air", "iw", "dev", names[phy], "set", "txpower", "fixed", "0")
        signal(-45, ssid)
    subprocess.Popen(["ip", "netns", "exec", "air", "dnsmasq", "--keep-in-foreground", "--conf-file=/dev/null", "--no-resolv", "--no-hosts",
                      "--leasefile-ro", "--log-facility=" + RUN + "/dhcp.log", "--address=/#/192.168.77.1", "--dhcp-authoritative",
                      "--dhcp-reply-delay=2",                      # like many a real router
                      *(f"--dhcp-range=192.168.{77 + n}.10,192.168.{77 + n}.99,1h" for n in range(len(ROUTERS)))], start_new_session=True)


def router(ssid, power):
    name, pid = read(f"{RUN}/{ssid}.name"), f"{RUN}/{ssid}.pid"
    if power != "on" and os.path.exists(pid):
        old = read(pid)
        run("kill", old, check=False)
        for _ in range(30):
            if not os.path.exists("/proc/" + old):
                break
            time.sleep(.1)
        with contextlib.suppress(FileNotFoundError):
            os.unlink(pid)
    if power != "off":
        run("ip", "netns", "exec", "air", "wpa_supplicant", "-B", "-P", pid, "-i", name, "-D", "nl80211", "-c", f"{RUN}/{ssid}.conf",
            "-f", f"{RUN}/{ssid}.log")


def signal(dbm, only=None):
    """In this pretend air it is the sender that knows how loudly it is heard: that number and the power it sends with,
    which is 0 dBm here. (The kernel reads the number as one without a sign.)"""
    for ssid in [only] if only else ROUTERS:
        write(f"/sys/kernel/debug/ieee80211/{read(f'{RUN}/{ssid}.phy')}/hwsim/rx_rssi", int(dbm) % 2 ** 64)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("screen", "battery", "key", "wifi", "signal", "router"):
        sys.exit(__doc__)
    try:
        globals()[sys.argv[1]](*sys.argv[2:])
    except subprocess.CalledProcessError as err:
        sys.exit(f"{' '.join(err.cmd)}: {err.stderr.strip()}")
