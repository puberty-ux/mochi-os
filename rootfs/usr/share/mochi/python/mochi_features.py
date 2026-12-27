"""More Features: what not everybody needs, installed when somebody wants it, and removed again.

The list is fixed. The program that installs (mochi-features, as root) takes only the names in it, never a package from outside.
Sizes were measured on Mochi itself (docs/repair/PHASE6-PLAN.md); look_up() asks again, for this PC and today. An app from Flathub
brings a base system along that others share: `base` is its size, when it is not there yet.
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
    "windows": {
        "name": "Windows apps", "symbol": "app-window", "about": "Wine runs many Windows programs, not all", "size": (640, 2100), "packages": ("wine",), "opens": ("mochi-windows",),
        "note": "Wine is no cage: a Windows program can read and change all your files, as on Windows. Only open what you trust."},
    "bottles": {
        "name": "Bottles", "symbol": "archive", "about": "For tinkerers: every Windows program in a box of its own, with its own version of Wine", "size": (195, 595), "flatpak": "com.usebottles.bottles",
        "runtime": "org.gnome.Platform/x86_64/50", "base": (421, 1100), "opens": ("flatpak", "run", "com.usebottles.bottles"),
        "note": "It comes from Flathub, the big app store for Linux, which Software then shows, too. At its first start it downloads its own Wine."},
    "localsend": {
        "name": "LocalSend", "symbol": "paper-plane-tilt", "about": "Send files between your phone and this PC, without a cable and without the internet",
        "size": (23, 58), "flatpak": "org.localsend.localsend_app", "runtime": "org.freedesktop.Platform/x86_64/26.08", "base": (600, 1240), "ports": ("53317/tcp", "53317/udp"),
        "opens": ("flatpak", "run", "org.localsend.localsend_app"),
        "note": "It comes from Flathub, the big app store for Linux, which Software then shows, too. One door in the firewall (53317) is opened so that your phone finds this PC."},
}


class FeatureError(Exception):
    pass


def language(name):
    """The same for a language ("language-fa_IR"): Fedora's pack with LibreOffice's words, the spelling and the fonts. {} when there is none."""
    import mochi_language
    code = name.removeprefix("language-")
    pack = mochi_language.pack(code) if name.startswith("language-") and code in [c[0] for c in mochi_language.CHOICES] else ""
    return {"name": "Words and spelling for " + mochi_language.words(code), "symbol": "translate", "about": "LibreOffice's menus, checking the spelling, and the right fonts", "size": None,
            "packages": (pack,), "opens": ()} if pack else {}


def feature(name):
    if language(name):
        return language(name)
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


def installed(names=FEATURES):
    """Which of these features are there."""
    asked = {name: feature(name) for name in names}
    have = there(sorted({p for f in asked.values() for p in f.get("packages", ())}))
    return {name for name, f in asked.items()
            if (os.path.isdir(os.path.join(FLATPAKS, f["flatpak"])) if "flatpak" in f else have.issuperset(f["packages"]))}


def place(name):
    """Where it needs its room."""
    folder = os.path.dirname(FLATPAKS)
    return folder if "flatpak" in feature(name) and os.path.isdir(folder) else "/"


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
        names = [name, *(n for n in FEATURES if FEATURES[n].get("needs") == name)]
        mine = [p for n in names for p in came.get(n, feature(n).get("packages", ()))]
    else:
        mine = [*feature(f["needs"])["packages"], *f["packages"]] if "needs" in f else list(f.get("packages", ()))
    have = there(mine) if mine else set()
    return [p for p in mine if (p in have) == (doing == "remove")]


def about(name):
    """(MB to download, MB on the disk), as they were measured; with the base system as long as it is not there. None: nobody did."""
    f = feature(name)
    complete = "flatpak" not in f or os.path.isdir(os.path.join(os.path.dirname(FLATPAKS), "runtime", f["runtime"]))
    return f["size"] if complete else tuple(a + b for a, b in zip(f["size"], f["base"]))


def words(megabytes):
    return f"{megabytes / 1000:.1f} GB" if megabytes >= 1000 else f"{megabytes} MB"


def cost(name, doing="install"):
    """What it would cost, asked now: {"download", "disk": words, "need": bytes of room it wants, "packages"}. As root, so that the
    lists that dnf fetches for it (the first time some 50 MB) are the same ones that the install then uses."""
    f = feature(name)
    if "flatpak" in f:
        load, disk = about(name)
        if doing == "remove" and set(os.listdir(FLATPAKS)) <= {f["flatpak"]}:       # nobody else needs the base system any more
            disk += f["base"][1]
        return {"download": f"About {words(load)}", "disk": words(disk), "need": (load + disk) * 10**6 if doing == "install" else 0, "packages": 1,
                "base": disk > f["size"][1]}
    wanted = packages_for(name, doing)
    if not wanted:
        return {"download": "0 MB", "disk": "0 MB", "need": 0, "packages": 0}
    res = _run(["dnf5", doing, "--assumeno", *wanted], timeout=600)
    return sizes(res.stdout + res.stderr)


def look_up(name, doing="install"):
    """The same for the person at the PC. Takes a while the first time."""
    return json.loads(as_root("size", name, doing, "--json"))


def sizes(said):
    """Reads what dnf5 says before it would start."""
    def one(pattern):
        found = re.search(pattern, said)
        return (float(found.group(1)), found.group(2)) if found else None
    disk, load = one(r"After this operation, ([\d.]+) (\w+) (?:extra will be used|will be freed)"), one(r"Need to download ([\d.]+) (\w+)") or (0, "B")
    if disk is None:
        raise FeatureError(trouble(said))
    room = sum(n * 1024 ** ("B", "KiB", "MiB", "GiB").index(unit) for n, unit in (disk, load) if unit in ("B", "KiB", "MiB", "GiB"))
    said_as = [f"{n:g} {unit.replace('iB', 'B').replace('KB', 'kB')}" for n, unit in (load, disk)]
    return {"download": said_as[0], "disk": said_as[1], "need": 0 if "will be freed" in said else round(room),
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
    """Run mochi-features as root; polkit asks for the password. Returns what it said, when it has started the work (install, remove)
    or done it."""
    res = _run(["pkexec", TOOL, *args], timeout=900)
    if res.returncode in (126, 127) and not res.stderr.strip().startswith("mochi-features"):
        raise FeatureError("Nothing was changed: that needs your password.")
    if res.returncode:
        raise FeatureError(res.stderr.strip().removeprefix("mochi-features: ") or "It didn't work.")
    return res.stdout
