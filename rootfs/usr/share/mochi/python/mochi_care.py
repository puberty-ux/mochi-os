"""Looking after the PC: the firewall, updates, firmware, and what crashed. Asked from the services that know."""

import datetime
import json
import os
import signal
import subprocess

# Parts of the system that can be switched, and the unit behind each. mochi-features switches them, as root.
SWITCHES = {"firewall": "firewalld.service", "updates": "dnf5-automatic.timer", "firmware": "fwupd-refresh.timer"}
DOORS = {"mdns": "finding it by its name", "ssh": "remote login (SSH)", "dhcpv6-client": "getting an address", "samba": "shared folders",
         "samba-client": "shared folders of other PCs", "ipp-client": "finding printers", "5050/tcp": "Mochi Share", "5051/tcp": "Mochi Share", "5052/tcp": "Mochi Share", "53317/tcp": "LocalSend", "53317/udp": "LocalSend"}
# Why a program ended, in plain words.
FAULTS = {"SIGSEGV": "Memory fault", "SIGBUS": "Memory fault", "SIGABRT": "Gave up by itself", "SIGTRAP": "Gave up by itself",
          "SIGILL": "Not made for this processor", "SIGFPE": "Calculation fault"}


def _run(argv, timeout=20):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=dict(os.environ, LC_ALL="C.UTF-8"))
    except (OSError, subprocess.SubprocessError) as err:
        return subprocess.CompletedProcess(argv, 127, "", str(err))


def _unit(name, *wanted):
    res = _run(["systemctl", "show", "--timestamp=unix", "-p", ",".join(wanted), name])
    return dict(line.split("=", 1) for line in res.stdout.splitlines() if "=" in line)


def is_on(name):
    """True or False, as systemd says; None when this PC doesn't have that part."""
    said = _unit(SWITCHES[name], "LoadState", "ActiveState")
    return said.get("ActiveState") in ("active", "activating", "reloading") if said.get("LoadState") == "loaded" else None


def doors():
    """What the firewall lets through to this PC, in plain words. None: it is off."""
    if not is_on("firewall"):
        return None
    let = [w for what in ("--list-services", "--list-ports") for w in _run(["firewall-cmd", what]).stdout.split()]
    return list(dict.fromkeys(DOORS.get(w, w) for w in let))


def last_update():
    """When updates were last installed by themselves, and whether that went well: (datetime, True or False), or None."""
    said = _unit("dnf5-automatic.service", "ExecMainExitTimestamp", "Result")
    when = said.get("ExecMainExitTimestamp", "").removeprefix("@")
    return (datetime.datetime.fromtimestamp(int(when)), said.get("Result") == "success") if when.isdigit() and int(when) else None


def firmware(look=False):
    """Newer firmware for the parts of this PC: {"devices": [{"name", "version", "new"}], "error"}. look: fetch the makers' lists first."""
    if look:
        res = _run(["fwupdmgr", "refresh", "--force", "--json"], timeout=120)
        if res.returncode not in (0, 2):
            return {"devices": [], "error": "Couldn't ask the makers. Is the internet there?"}
    res = _run(["fwupdmgr", "get-updates", "--json"], timeout=60)
    try:
        said = json.loads(res.stdout or "{}")
    except ValueError:
        said = {}
    if res.returncode == 127:
        return {"devices": [], "error": "fwupd isn't installed."}
    return {"error": None, "devices": [{"name": d.get("Name", "A part of this PC"), "version": d.get("Version", "?"), "new": d["Releases"][0].get("Version", "?")}
                                       for d in said.get("Devices", []) if d.get("Releases")]}


def crashes(limit=5):
    """The newest crashes that the system noted: [{"exe", "when", "why"}]."""
    res = _run(["coredumpctl", "list", "--json=short", "--no-pager", "--reverse", "-n", str(limit)])
    try:
        found = json.loads(res.stdout or "[]")
    except ValueError:
        return []
    out = []
    for c in found:
        try:
            why = signal.Signals(c.get("sig")).name
        except ValueError:
            why = "crashed"
        out.append({"exe": c.get("exe") or "?", "when": datetime.datetime.fromtimestamp(c.get("time", 0) / 1e6), "why": why})
    return out
