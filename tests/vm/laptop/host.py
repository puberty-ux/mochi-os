"""The other half of laptop.py, for the PC that runs the virtual one: what has to be there before it starts, and what is
handed over to it afterwards. A scene that wants a laptop says LAPTOP = True and calls hand_over(t)."""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
KERNELS = "https://kojipkgs.fedoraproject.org/packages/kernel/{version}/{release}/{arch}/kernel-modules-internal-{version}-{release}.{arch}.rpm"
BUMBLE = ("bumble==0.0.236", "pyee==16.1.2", "typing_extensions==4.16.0")
SUDO = "printf '\\n' | sudo -S"
RUN = f"{SUDO} python3 /tmp/laptop/laptop.py"
# An installed Mochi has the pretend hardware at every start, before the services that look for it: as if it were built in.
UNITS = {"pretend-radio": """[Unit]
Before=NetworkManager.service
After=systemd-modules-load.service local-fs.target
[Service]
Type=oneshot
RemainAfterExit=yes
SELinuxContext=unconfined_u:unconfined_r:unconfined_t:s0
ExecStart=/usr/bin/python3 /opt/laptop/laptop.py wifi
[Install]
WantedBy=multi-user.target
""", "pretend-buds": """[Unit]
Before=bluetooth.service
Wants=modprobe@hci_vhci.service
After=modprobe@hci_vhci.service
[Service]
SELinuxContext=unconfined_u:unconfined_r:unconfined_t:s0
ExecStart=/usr/bin/python3 /opt/laptop/buds.py /opt/laptop/bumble
[Install]
WantedBy=multi-user.target
"""}


def sudo(t):
    """The live system's person has no password; the one of an installed Mochi does."""
    return f"echo {t.word} | sudo -S -p ''" if getattr(t, "word", None) else SUDO


def table():
    """laptop.asl, translated for the virtual PC's firmware. (Needs iasl: Ubuntu's acpica-tools.)"""
    out = os.path.join(tempfile.mkdtemp(prefix="mochi-laptop-"), "laptop")
    subprocess.run(["iasl", "-p", out, os.path.join(HERE, "laptop.asl")], check=True, stdout=subprocess.DEVNULL)
    return out + ".aml"


def hand_over(t):
    """Fedora's package with the kernel's pretend radio (the ISO has only the parts for real hardware), and Bumble."""
    kernel = t.guest("uname -r")
    version, rest = kernel.split("-", 1)
    release, arch = rest.rsplit(".", 1)
    urllib.request.urlretrieve(KERNELS.format(version=version, release=release, arch=arch), os.path.join(t.serve, "radio.rpm"))
    with tempfile.TemporaryDirectory() as folder:
        wheels, stack = os.path.join(folder, "wheels"), os.path.join(folder, "laptop", "bumble")
        subprocess.run([sys.executable, "-m", "pip", "download", "-q", "--no-deps", "-d", wheels, *BUMBLE], check=True)
        for wheel in os.listdir(wheels):
            shutil.unpack_archive(os.path.join(wheels, wheel), stack, "zip")
        for name in ("laptop.py", "buds.py", "phone.py"):
            shutil.copy(os.path.join(HERE, name), os.path.join(folder, "laptop"))
        subprocess.run(["tar", "-czf", os.path.join(t.serve, "laptop.tgz"), "-C", folder, "laptop"], check=True)
    return t.guest(f"cd /tmp; curl -s -O {t.share}/laptop.tgz; curl -s -O {t.share}/radio.rpm; tar xzf laptop.tgz; "
                   "rpm2archive -n < radio.rpm | tar x -O --wildcards '*/mac80211_hwsim.ko.xz' > laptop/mac80211_hwsim.ko.xz; "
                   "rm radio.rpm laptop.tgz; ls laptop | tr '\\n' ' '")


def laptop(t, *words, seconds=100):
    """One order for laptop.py. What it has to say is an error."""
    said = re.sub(r"\[sudo\] password for \w+: ?", "", t.guest(f"{sudo(t)} python3 {getattr(t, 'bench', '/tmp/laptop')}/laptop.py {' '.join(str(w) for w in words)} 2>&1", timeout=seconds)).strip()
    if said:
        raise RuntimeError(f"laptop {' '.join(map(str, words))}: {said[-300:]}")


def build_in(t):
    """For an installed Mochi: Wi-Fi with three routers around, and Bluetooth with headphones, from the next start on. The test forgets nothing at a restart."""
    print(hand_over(t), flush=True)
    for name, text in UNITS.items():
        t.guest(f"cat > /tmp/{name}.service <<'UNIT'\n{text}UNIT")
    t.bench = "/opt/laptop"
    said = t.guest(f"{sudo(t)} sh -c 'rm -rf /opt/laptop; cp -r /tmp/laptop /opt/; d=/lib/modules/$(uname -r)/extra; mkdir -p $d; mv /opt/laptop/mac80211_hwsim.ko.xz $d/; depmod -a; "
                   f"mv /tmp/pretend-*.service /etc/systemd/system/; chown -R root: /opt/laptop $d /etc/systemd/system; restorecon -RF /opt/laptop /lib/modules/$(uname -r) /etc/systemd/system; "
                   f"systemctl daemon-reload; systemctl enable {' '.join(UNITS)}' 2>&1", 200)
    print(said, flush=True)


def buds(t, more=False, phone=False):
    """A Bluetooth adapter, and headphones in range of it. more: two devices that want a code, too. phone: one that sends and takes files."""
    t.guest(f"{sudo(t)} modprobe hci_vhci; {sudo(t)} systemd-run --quiet --unit=mochi-buds python3 /tmp/laptop/buds.py /tmp/laptop/bumble{' more' if more else ''}{' phone' if phone else ''}; "
            f"for i in $(seq 40); do [ -d /sys/class/bluetooth/hci0 ] && break; sleep .25; done; sleep 2; {sudo(t)} systemctl start bluetooth")
