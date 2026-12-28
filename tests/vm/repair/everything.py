#!/usr/bin/python3
"""Everything that a person can set, as the system itself sees it at this moment: JSON. (Runs in the virtual PC, as the person.)

Nothing here asks Mochi: files, GNOME's database, Hyprland, NetworkManager, BlueZ, PipeWire, systemd and polkit's services answer.
"""
import glob
import hashlib
import json
import os
import re
import subprocess

HOME = os.path.expanduser("~")
OPTIONS = ("general:gaps_in", "general:gaps_out", "general:border_size", "decoration:rounding", "decoration:active_opacity", "decoration:blur:enabled",
           "decoration:blur:size", "decoration:blur:passes", "decoration:shadow:enabled", "decoration:screen_shader", "animations:enabled", "cursor:no_hardware_cursors",
           "cursor:zoom_factor", "input:kb_layout", "input:kb_options", "render:cm_enabled")
UNITS = ("firewalld.service", "bluetooth.service", "NetworkManager.service", "dnf5-automatic.timer", "dnf-automatic.timer", "fwupd-refresh.timer", "systemd-timesyncd.service",
         "chronyd.service", "mochi-identity.service", "abrtd.service", "cups.socket", "sshd.service")


def run(*argv):
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=20, env=dict(os.environ, LC_ALL="C.UTF-8"))
    except (OSError, subprocess.SubprocessError) as err:
        return f"? {type(err).__name__}"
    return done.stdout.strip()


def hypr(*argv):
    try:
        return json.loads(run("hyprctl", "-j", *argv))
    except ValueError:
        return None


def mochi():
    try:
        with open(f"{HOME}/.config/mochi/shell.json", encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError) as err:
        return {"broken": str(err)}


def gnome():
    out, path = {}, ""
    for line in run("dconf", "dump", "/").splitlines():
        if line.startswith("["):
            path = line.strip("[]")
        elif "=" in line:
            key, _, value = line.partition("=")
            out[f"{path}/{key}"] = value
    for line in run("gsettings", "list-recursively", "org.gnome.desktop.interface").splitlines():          # what counts, also where nobody has chosen anything
        _schema, key, value = line.split(" ", 2)
        out["org/gnome/desktop/interface/" + key] = value
    return out


def desktop():
    answers = {name: hypr("getoption", name) for name in OPTIONS}
    plain = {name: {k: v for k, v in a.items() if k not in ("option", "set")} if a else None for name, a in answers.items()}
    screens = [{k: m.get(k) for k in ("name", "width", "height", "scale", "transform", "x", "y")} | {"refreshRate": round(m.get("refreshRate", 0))} for m in hypr("monitors") or []]
    layers = sorted([layer["namespace"], layer["x"], layer["y"], layer["w"], layer["h"]] for m in (hypr("layers") or {}).values()
                    for level in m["levels"].values() for layer in level)
    keyboards = sorted({k["layout"] for k in (hypr("devices") or {}).get("keyboards", [])})
    return {"options": plain, "screens": screens, "layers": layers, "keyboards": keyboards}


def files():
    out = {}
    for pattern in (".config/mochi/*", ".config/hypr/*", ".config/mako/*", ".config/gtk-*/*", ".config/fuzzel/*", ".config/mimeapps.list", ".config/locale.conf", ".config/autostart/*"):
        for path in glob.glob(os.path.join(HOME, pattern)):
            if os.path.isfile(path) and not path.endswith((".lock", "shell.json")):
                with open(path, "rb") as fh:
                    text = fh.read()
                # Mochi's own small files line by line, so that a difference can be seen.
                out[os.path.relpath(path, HOME)] = hashlib.sha256(text).hexdigest()[:12] if len(text) > 6000 or b"\0" in text else text.decode(errors="replace").splitlines()
    return out


def sound():
    out = {}
    for what in ("SINK", "SOURCE"):
        name = re.search(r'node\.name = "([^"]+)"', run("wpctl", "inspect", f"@DEFAULT_AUDIO_{what}@"))
        out[what.lower()] = [name[1] if name else None, run("wpctl", "get-volume", f"@DEFAULT_AUDIO_{what}@")]
    return out


def main():
    print(json.dumps({
        "mochi": mochi(), "gnome": gnome(), "desktop": desktop(), "files": files(), "sound": sound(),
        "radio": {"wifi": run("nmcli", "radio", "wifi"), "wwan": run("nmcli", "radio", "wwan"),
                  "saved": sorted(run("nmcli", "-g", "NAME,TYPE,AUTOCONNECT", "con", "show").splitlines()),
                  "in use": sorted(run("nmcli", "-g", "NAME,TYPE", "con", "show", "--active").splitlines())},
        "bluetooth": {"powered": "Powered: yes" in run("timeout", "5", "bluetoothctl", "show"), "paired": sorted(run("timeout", "5", "bluetoothctl", "devices", "Paired").splitlines())},
        "quiet": sorted(run("makoctl", "mode").split()),
        "power": run("busctl", "--json=short", "get-property", "org.freedesktop.UPower.PowerProfiles", "/org/freedesktop/UPower/PowerProfiles", "org.freedesktop.UPower.PowerProfiles", "ActiveProfile"),
        "time": run("timedatectl", "show", "-p", "Timezone", "-p", "NTP", "-p", "LocalRTC").splitlines(),
        "language": run("localectl", "status").splitlines(),
        "services": {u: [run("systemctl", "is-enabled", u), run("systemctl", "is-active", u)] for u in UNITS},
        "portal": run("sh", "-c", "grep -rhs -A3 connectivity /etc/NetworkManager/conf.d /usr/lib/NetworkManager/conf.d | tr '\\n' ' '"),
        "drawing": sorted(ln for ln in run("systemctl", "--user", "show-environment").splitlines() if ln.startswith(("GSK_", "MOCHI_", "LANG", "XDG_CURRENT"))),
    }))


if __name__ == "__main__":
    main()
