"""When nobody is at the PC: the screen goes dark after a while, and the PC sleeps. (Settings > Power. Mochi's own values are "never".)

hypridle does the waiting. It hears from the desktop when mouse and keyboard rest, and from films and calls that somebody is there all the same. It needs
memory of its own, so it only runs when one of the two times was chosen.
"""

import os
import subprocess

SERVICE = "mochi-idle.service"
SCREEN = "hyprctl dispatch 'hl.dsp.dpms({ action = \"%s\" })'"
MINUTES = {"screen_off": (0, 1, 2, 5, 10, 15, 30, 60), "sleep_after": (0, 10, 15, 30, 60, 120)}


def config():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "mochi", "hypridle.conf")


def words(minutes):
    """"Never", "10 minutes", "1 hour"."""
    if not minutes:
        return "Never"
    many, unit = (minutes // 60, "hour") if minutes % 60 == 0 else (minutes, "minute")
    return f"{many} {unit}{'' if many == 1 else 's'}"


def choices(key, now):
    """For Settings: [(minutes, words)]. A time that somebody wrote into the file by hand is one of them."""
    return [(m, words(m)) for m in sorted({*MINUTES[key], now})]


def text(prefs, full=True, live=False):
    """hypridle's file; "" when there is nothing to wait for. The safe session can't switch a screen off. The live USB has no password to ask for."""
    lock = prefs["ask_again"] and not live
    parts = []
    if prefs["screen_off"] and full:
        parts.append((prefs["screen_off"], ("mochi-lock --wait; " if lock else "") + SCREEN % "disable", SCREEN % "enable"))
    if prefs["sleep_after"]:
        parts.append((prefs["sleep_after"], "systemctl suspend", ""))
    if not parts:
        return ""
    # Locking before it sleeps is the desktop's own work (mochi_power.Guard). A screen that was dark before is on again afterwards.
    out = ["# Written by Mochi Settings > Power.", "general {", "    inhibit_sleep = 0"] + ([f"    after_sleep_cmd = {SCREEN % 'enable'}"] if full else []) + ["}"]
    for minutes, then, back in parts:
        out += ["listener {", f"    timeout = {minutes * 60}", f"    on-timeout = {then}"] + ([f"    on-resume = {back}"] if back else []) + ["}"]
    return "\n".join(out) + "\n"


def apply(wanted):
    """Write `wanted` (see text) and start, start again or stop hypridle. Runs on a worker thread."""
    path = config()
    if not wanted:
        if os.path.exists(path):
            os.unlink(path)
        subprocess.run(["systemctl", "--user", "stop", SERVICE], capture_output=True, check=False, timeout=20)
        return False
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as fh:
        fh.write(wanted)
    os.replace(path + ".tmp", path)
    said = subprocess.run(["systemctl", "--user", "restart", SERVICE], capture_output=True, text=True, check=False, timeout=20)
    if said.returncode:
        raise RuntimeError(said.stderr.strip() or "hypridle doesn't start")
    return True
