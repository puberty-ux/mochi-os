"""Earlier states of the system, for Settings: what is remembered, and the way back. The work is done by /usr/bin/mochi-earlier, as root."""

import json
import os
import subprocess

TOOL = os.environ.get("MOCHI_EARLIER", "/usr/bin/mochi-earlier")


class EarlierError(Exception):
    """Something the person should read."""


def as_root(*args, timeout=900):
    """polkit asks for the password. (Looking, and remembering the present state, need none.)"""
    argv = [TOOL, *args] if "MOCHI_EARLIER" in os.environ else ["pkexec", TOOL, *args]
    try:
        res = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise EarlierError(str(err)) from err
    if res.returncode in (126, 127) and not res.stderr.startswith("mochi-earlier"):
        raise EarlierError("Nothing was changed: that needs your password.")
    if res.returncode:
        raise EarlierError(res.stderr.strip().removeprefix("mochi-earlier: ") or "It didn't work.")
    return res.stdout


def told():
    """{"possible", "why", "on", "restart", "states": [{"name", "when", "kind", "says", "runs"}]}"""
    return json.loads(as_root("list", "--json", timeout=60))


def before(kind):
    """For programs that are about to change the system, as root: remember it first. It never stops them."""
    try:
        subprocess.run([TOOL, "make", kind, "--quiet"], capture_output=True, timeout=120)
    except (OSError, subprocess.SubprocessError):
        pass
