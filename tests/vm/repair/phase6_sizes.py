"""What would it cost? For everything that Phase 6 might add: the real download and the real space on the disk.

Asked on the finished ISO itself, with exactly the packages that it has. Nothing gets installed: dnf is told "no" (--assumeno),
and so is flatpak."""
import base64
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import seen  # noqa: E402

RPM = {
    "wine": "wine", "wine, only what it needs": "--setopt=install_weak_deps=False wine", "winetricks": "winetricks",
    "nvidia 580xx": "akmod-nvidia-580xx xorg-x11-drv-nvidia-580xx",
    "printing, new printers": "cups cups-browsed cups-filters ipp-usb nss-mdns",
    "printing, old printers too": "cups cups-browsed cups-filters ipp-usb nss-mdns gutenprint-cups foomatic-db-ppds hplip",
    "printer window": "system-config-printer", "scanning": "simple-scan sane-airscan",
    "windows shares": "gvfs-smb", "cameras": "gvfs-gphoto2", "iphone files": "ifuse libimobiledevice-utils",
    "kde connect": "kde-connect", "valent": "valent", "localsend": "localsend",
    "backup deja-dup": "deja-dup", "backup pika": "pika-backup", "snapshots snapper": "snapper", "snapshots timeshift": "timeshift",
    "automatic updates": "dnf5-plugin-automatic", "firewall window": "firewall-config", "vpn openvpn": "NetworkManager-openvpn-gnome",
    "hotel wi-fi": "NetworkManager-config-connectivity-fedora", "annotate satty": "satty", "annotate swappy": "swappy",
    "logs": "gnome-logs", "crashes": "systemd-coredump", "crashes abrt": "abrt-desktop", "spelling persian": "hunspell-fa",
}
FLATPAK = {"bottles": "com.usebottles.bottles", "localsend (flathub)": "org.localsend.localsend_app", "valent (flathub)": "ca.andyholmes.Valent"}


def script():
    lines = ["#!/bin/bash", "exec 2>&1", "export LC_ALL=C.UTF-8", "echo \"root: $(findmnt -no FSTYPE /) firewalld: $(systemctl is-active firewalld)\"",
             "echo \"repos: $(dnf -q repolist --enabled | awk 'NR>1{print $1}' | tr '\\n' ' ')\"", "dnf -q makecache || echo 'no makecache'"]
    for name, what in RPM.items():
        lines.append(f"o=$(dnf install --assumeno --enablerepo='rpmfusion*' {what} 2>&1); echo \"RPM {name} | $(grep -E 'Need to download|extra will be used|Nothing to do|No match|not found|Problem' <<<\"$o\" "
                     "| tr '\\n' ' ' | cut -c1-330) | $(grep -cE '^ [a-zA-Z0-9]' <<<\"$o\") lines, i686: $(grep -c ' i686 ' <<<\"$o\")\"")
    lines += ["sudo flatpak remote-add --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo",     # only in this live PC
              "echo \"remotes: $(flatpak remotes --columns=name | tr '\\n' ' ')\"",
              "echo \"installer: $(grep -rhE '^default_scheme|^file_system_type' /etc/anaconda /usr/share/anaconda 2>/dev/null | sort | uniq -c | tr '\\n' ' ')\"",
              "echo \"crashes: $(rpm -qf /usr/bin/coredumpctl 2>&1 | head -1); store: $(systemd-analyze cat-config systemd/coredump.conf 2>/dev/null | grep -E '^(Storage|MaxUse)' | tr '\\n' ' ')\"",
              "echo \"updates: $(sudo -u liveuser dbus-run-session gsettings get org.gnome.software download-updates 2>&1 | tail -1), $(systemctl is-enabled fwupd-refresh.timer 2>&1)\""]
    for name, what in FLATPAK.items():
        lines.append(f"echo \"FLATPAK {name} | $(flatpak remote-info flathub {what} 2>&1 | grep -E 'Version|Runtime:|Download|Installed|rror' | tr -s ' ' | tr '\\n' ' ' | cut -c1-300)\"; "
                     f"echo n | sudo flatpak install --system flathub {what} 2>&1 | grep -E '^ *[0-9]+\\.|rror' | tr -s ' \\t' ' ' | cut -c1-150")
    return "\n".join(lines + ["echo DONE"]) + "\n"


def scene(t):
    t.guest(f"echo {base64.b64encode(script().encode()).decode()} | base64 -d > /tmp/sizes.sh")
    t.guest("sudo systemd-run --quiet --collect --unit=sizes sh -c 'bash /tmp/sizes.sh > /tmp/sizes.txt'")
    said, end = "", time.time() + 1500
    while "DONE" not in said and time.time() < end:
        time.sleep(10)
        said = t.guest("cat /tmp/sizes.txt 2>/dev/null") or ""
    with open(os.path.join(t.out, "sizes.txt"), "w") as f:
        f.write(said)
    for line in said.splitlines():
        name, _, rest = line.partition("|")
        seen(t, name.strip(), rest.strip())
    t.check("DONE" in said, "every size was asked for")
