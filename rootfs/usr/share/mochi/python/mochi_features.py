"""More Features: what not everybody needs, installed when somebody wants it, and removed again.

The list is fixed. The program that installs (mochi-features, as root) takes only the names in it, never a package from outside.
Sizes: `about` was measured on Mochi itself (docs/repair/PHASE6-PLAN.md); look_up() asks again, for this PC and today.
"""

import json
import os
import re
import subprocess

STATE = os.environ.get("MOCHI_FEATURES_STATE", "/run/mochi/features.json")       # what is being done right now, for everybody to read
ADDED = os.environ.get("MOCHI_FEATURES_ADDED", "/var/lib/mochi/features.json")    # which packages came with a feature
FLATPAKS = os.environ.get("MOCHI_FLATPAKS", "/var/lib/flatpak/app")
TOOL = "/usr/bin/mochi-features"

FEATURES = {
    "printing": {
        "name": "Printing", "symbol": "printer", "about": "Printers of the last ten years or so, by cable or in your network", "size": (32, 109),
        "packages": ("cups", "cups-browsed", "cups-filters", "ipp-usb", "nss-mdns"), "units": ("cups.socket", "cups.path", "cups.service", "cups-browsed.service"),
        "opens": ("mochi-gnome-settings", "printers")},
    "old-printers": {
        "name": "Older printers", "symbol": "printer", "about": "Many more drivers, for printers that Printing alone doesn't know", "size": (96, 177),
        "packages": ("gutenprint-cups", "foomatic-db-ppds", "hplip"), "needs": "printing", "opens": ("mochi-gnome-settings", "printers")},
    "scanning": {
        "name": "Scanning", "symbol": "scan", "about": "Document Scanner, with drivers for scanners by cable or in your network", "size": (11, 38),
        "packages": ("simple-scan", "sane-airscan"), "opens": ("simple-scan",)},
    "backup": {
        "name": "Backup", "symbol": "clock-counter-clockwise", "about": "Déjà Dup keeps copies of your files on another disk or online, by itself", "size": (83, 495),
        "packages": ("deja-dup",), "opens": ("deja-dup",)},
    "localsend": {
        "name": "LocalSend", "symbol": "paper-plane-tilt", "about": "Send files between your phone and this PC, without a cable and without the internet",
        "size": (23, 58), "flatpak": "org.localsend.localsend_app", "ports": ("53317/tcp", "53317/udp"),
        "opens": ("flatpak", "run", "org.localsend.localsend_app"),
        "note": "It comes from Flathub, the big app store for Linux, which Software then shows, too. One door in the firewall (53317) is opened so that your phone finds this PC."},
}


class FeatureError(Exception):
    pass


def feature(name):
    if name not in FEATURES:
        raise FeatureError(f"There is no feature called '{name}'. There are: {', '.join(FEATURES)}.")
    return FEATURES[name]


def _run(argv, timeout=30):
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=dict(os.environ, LC_ALL="C.UTF-8"))
    except (OSError, subprocess.SubprocessError) as err:
        raise FeatureError(str(err)) from err


def there(packages):
    """Which of these packages are installed."""
    said = _run(["rpm", "-q", "--qf", "%{NAME}\n", *packages]).stdout.split("\n")
    return {p for p in packages if p in said}


def installed():
    """The names of the features that are there."""
    have = there(sorted({p for f in FEATURES.values() for p in f.get("packages", ())}))
    return {name for name, f in FEATURES.items()
            if (os.path.isdir(os.path.join(FLATPAKS, f["flatpak"])) if "flatpak" in f else have.issuperset(f["packages"]))}


def read(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def going_on():
    """What the installer says: {"feature", "doing": "install" or "remove", "says", "part": 0-1 or None, "done", "error"}, or {}.
    Something that was cut off (a power cut, a killed program) isn't going on any more."""
    now = read(STATE)
    if now and not now.get("done") and not os.path.isdir(f"/proc/{now.get('pid')}"):
        now.update(done=True, error="It was interrupted. Try again.")
    return now


def packages_for(name, doing="install"):
    """What dnf is asked for: only what is missing, or only what once came with it."""
    f = feature(name)
    if doing == "remove":
        came = read(ADDED)
        names = [n for n in FEATURES if n == name or FEATURES[n].get("needs") == name]
        mine = [p for n in names for p in came.get(n, FEATURES[n].get("packages", ()))]
    else:
        mine = [*feature(f["needs"])["packages"], *f["packages"]] if "needs" in f else list(f.get("packages", ()))
    have = there(mine) if mine else set()
    return [p for p in mine if (p in have) == (doing == "remove")]


def look_up(name, doing="install"):
    """What it would cost, asked now: {"download", "disk", "packages"}. Takes a while the first time: dnf fetches its lists."""
    f = feature(name)
    if "flatpak" in f:
        return {"download": f"about {f['size'][0]} MB", "disk": f"about {f['size'][1]} MB", "packages": 1}
    wanted = packages_for(name, doing)
    if not wanted:
        return {"download": "0 MB", "disk": "0 MB", "packages": 0}
    res = _run(["dnf5", doing, "--assumeno", *wanted], timeout=300)
    return sizes(res.stdout + res.stderr)


def sizes(said):
    """Reads what dnf5 says before it would start."""
    def one(pattern):
        found = re.search(pattern, said)
        return found.group(1).replace("iB", "B").replace("KB", "kB") if found else None
    disk = one(r"After this operation, ([\d.]+ \w+) (?:extra will be used|will be freed)")
    if disk is None:
        raise FeatureError(trouble(said))
    return {"download": one(r"Need to download ([\d.]+ \w+)") or "0 B", "disk": disk,
            "packages": sum(int(n) for n in re.findall(r"^ (?:Installing|Removing):\s+(\d+) package", said, re.M))}


def trouble(said):
    """What dnf or flatpak complain about, in words that help."""
    if re.search(r"Curl error|Could not resolve|Unable to load summary|While fetching|No enabled repositories|Failed to download", said):
        return "Couldn't fetch it. Is the internet there?"
    if re.search(r"more space needed|No space left", said):
        return "There isn't enough room on the disk."
    lines = [line.strip() for line in said.splitlines() if line.strip()]
    worst = [line for line in lines if re.match(r"(error|failed|problem|no match)", line, re.I)]
    return (worst or lines or ["It didn't work, and nobody said why."])[0][:200]


def as_root(*args):
    """Run mochi-features as root; polkit asks for the password. Returns when it has started the work (install, remove) or done it."""
    res = _run(["pkexec", TOOL, *args], timeout=300)
    if res.returncode in (126, 127) and not res.stderr.strip().startswith("mochi-features"):
        raise FeatureError("Nothing was changed: that needs your password.")
    if res.returncode:
        raise FeatureError(res.stderr.strip().removeprefix("mochi-features: ") or "It didn't work.")
