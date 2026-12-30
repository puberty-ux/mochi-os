"""New versions of Mochi itself: is there one, what is new in it, and bringing it in. (mochi-update; Settings > System > Updates; docs/UPDATES.md.)

Where to look stands in one place, /etc/yum.repos.d/mochi.repo. The look is one small file there (news.json, about a kilobyte). Everything else is dnf's
work: it takes nothing that isn't signed with Mochi's key."""

import configparser
import json
import os
import re
import subprocess
import urllib.error
import urllib.request

REPO = os.environ.get("MOCHI_UPDATE_REPO", "/etc/yum.repos.d/mochi.repo")
HERE = os.environ.get("MOCHI_VERSION_FILE", "/usr/share/mochi/version")
HELPER = os.environ.get("MOCHI_UPDATE_HELPER", "/usr/libexec/mochi/mochi-update-helper")
CMDLINE = os.environ.get("MOCHI_CMDLINE", "/proc/cmdline")
TIMER = "mochi-update.timer"


class Trouble(Exception):
    """Something the person should read."""


def _read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return fh.read().strip()
    except OSError:
        return ""


def here():
    """The version on this PC."""
    return _read(HERE) or "?"


def is_live():
    return "rd.live.image" in _read(CMDLINE).split()


def order(version):
    """For sorting: 0.5-rc1 < 0.5 < 0.5.1 < 0.10."""
    main, _, early = str(version).replace("~", "-").partition("-")
    numbers = [int(n) for n in re.findall(r"\d+", main)]
    return numbers, not early, [int(n) for n in re.findall(r"\d+", early)]


def source():
    """The address that dnf looks at, too."""
    repo = configparser.ConfigParser(interpolation=None)
    try:
        repo.read_string(_read(REPO))
        mochi = repo["mochi"]
    except (configparser.Error, KeyError):
        raise Trouble("Mochi's update source is missing on this PC (/etc/yum.repos.d/mochi.repo)") from None
    if not mochi.getboolean("enabled", fallback=True):
        raise Trouble("Mochi's update source is switched off (/etc/yum.repos.d/mochi.repo)")
    fedora = re.search(r'^VERSION_ID="?(\d+)', _read("/etc/os-release"), re.MULTILINE)
    return mochi.get("baseurl", "").split()[0].replace("$releasever", fedora[1] if fedora else "45").rstrip("/") + "/"


def look(timeout=12):
    """{"here", "newest", "newer": bool, "news": [{"version", "day", "news": [...]}, ...] (only what is newer than here, the newest first)}"""
    try:
        request = urllib.request.Request(source() + "news.json", headers={"User-Agent": "mochi-update", "Cache-Control": "no-cache"})
        with urllib.request.urlopen(request, timeout=timeout) as answer:  # noqa: S310 - the address is root's
            said = json.loads(answer.read(200_000))
        versions = [{"version": str(v["version"])[:20], "day": str(v.get("day", ""))[:10], "news": [str(n)[:300] for n in v["news"][:12]]} for v in said[:6]]
    except urllib.error.HTTPError as err:
        raise Trouble(f"The update source answers with an error ({err.code}). Try again later.") from None
    except (urllib.error.URLError, TimeoutError, OSError):
        raise Trouble("Couldn't look: no internet, or GitHub doesn't answer") from None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Trouble("The update source said something that makes no sense. Try again later.") from None
    mine = here()
    newer = sorted((v for v in versions if order(v["version"]) > order(mine)), key=lambda v: order(v["version"]), reverse=True)
    return {"here": mine, "newest": newer[0]["version"] if newer else mine, "newer": bool(newer), "news": newer}


def _helper(what):
    if is_live():
        raise Trouble("This is the USB stick: what is brought in would be gone after a restart. Install Mochi first.")
    argv = ([] if os.geteuid() == 0 else ["pkexec"]) + [HELPER, what]
    try:
        res = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=1800, check=False)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise Trouble(f"It didn't work: {err}") from None
    if res.returncode in (126, 127) and "authori" in (res.stderr + res.stdout).lower():
        raise Trouble("Not allowed without the password")
    if res.returncode:
        said = [line.strip() for line in (res.stderr + "\n" + res.stdout).splitlines() if line.strip() and not line.startswith(("Updating and loading", "Repositories loaded"))]
        raise Trouble("It didn't work" + (f": {said[0]}" if said else ""))


def install():
    """Bring in the newest version. Returns the version that is here afterwards."""
    _helper("install")
    return here()


def repair():
    """Every file of Mochi as it came. (What somebody changed in /etc stays.)"""
    _helper("repair")
    return here()


# ---------------------------------------------------------------- once a day, by itself
def _systemctl(*args):
    return subprocess.run(["systemctl", "--user", *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=20, check=False)


def tells():
    """Does it look by itself? None: nobody can say (no systemd for this person)."""
    try:
        said = _systemctl("is-enabled", TIMER).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None
    return said not in ("masked", "disabled") if said else None


def set_tells(on):
    res = _systemctl("unmask", "--now", TIMER) if on else _systemctl("mask", "--now", TIMER)
    if on and res.returncode == 0:
        res = _systemctl("start", TIMER)
    if res.returncode:
        raise Trouble(res.stderr.strip().splitlines()[-1] if res.stderr.strip() else "systemd doesn't want to")
