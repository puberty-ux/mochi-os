"""Copies of the user's own files on another disk or another PC. Déjà Dup makes them (More Features); this reads its clock and sets it."""

import datetime
import os
import shutil
import subprocess

SCHEMA = "org.gnome.DejaDup"


def _settings(*args):
    """The command and not Gio.Settings: that one only knows apps that were there when this program began."""
    res = subprocess.run(["gsettings", *args], capture_output=True, text=True, timeout=10, env=dict(os.environ, LC_ALL="C.UTF-8"))
    return res.stdout.strip() if res.returncode == 0 else None


def told():
    """{"there": it is installed, "last": when the last one was made or None, "itself": it works by itself, "days": how often}."""
    out = {"there": False, "last": None, "itself": False, "days": 7}
    if not shutil.which("deja-dup"):
        return out
    said = _settings("list-recursively", SCHEMA)
    if said is None:
        return out
    now = {line.split()[1]: line.split(None, 2)[2] for line in said.splitlines() if line.startswith(SCHEMA + " ") and len(line.split(None, 2)) == 3}
    out.update(there=True, itself=now.get("periodic") == "true")
    try:
        out["days"] = int(now.get("periodic-period", "7"))
        out["last"] = datetime.datetime.fromisoformat(now.get("last-backup", "").strip("'")).astimezone().replace(tzinfo=None)
    except ValueError:                                           # there was none yet
        pass
    return out


def by_itself(on):
    """Its own switch. The clock is a small program of its own that starts with the desktop."""
    if _settings("set", SCHEMA, "periodic", "true" if on else "false") is None or told()["itself"] != on:
        raise OSError("That didn't work")
