"""Windows programs on Mochi: what a file is, which Linux app does the same, and how Wine starts it (mochi-windows is the window).

Mochi comes without Wine: it is 600 MB to download, and most people never need it. Settings > More Features has it, and so has the question
that comes when somebody opens an .exe."""

import json
import os
import re
import shutil
import struct

import mochi_apps

TRUSTED = os.path.join(os.environ.get("XDG_STATE_HOME") or os.path.expanduser("~/.local/state"), "mochi", "windows.json")
PREFIX = os.environ.get("WINEPREFIX") or os.path.expanduser("~/.wine")
HERE, FEDORA, FLATHUB = "here", "fedora", "flathub"     # Mochi has it already; Software has it; it is on flathub.org

# What people download most, and what does the same here. The names were looked up at Fedora 45 and Flathub on 27 December 2026.
_KIN = (
    (r"chrome", ("Chromium", "org.chromium.Chromium", FEDORA), ("Google Chrome", "com.google.Chrome", FLATHUB)),
    (r"firefox", ("Firefox", "org.mozilla.firefox", HERE)),
    (r"microsoft ?edge|edgesetup", ("Microsoft Edge", "com.microsoft.Edge", FLATHUB), ("Firefox", "org.mozilla.firefox", HERE)),
    (r"brave", ("Brave", "com.brave.Browser", FLATHUB)),
    (r"opera", ("Opera", "com.opera.Opera", FLATHUB)),
    (r"vlc|media ?player|kmplayer|potplayer|gom ?player", ("Video Player", "org.gnome.Showtime", HERE), ("VLC", "org.videolan.VLC", FEDORA)),
    (r"photoshop|paint\.?net|gimp|photoscape", ("GIMP", "org.gimp.GIMP", FEDORA), ("Krita", "org.kde.krita", FEDORA)),
    (r"lightroom", ("darktable", "org.darktable.Darktable", FEDORA)),
    (r"illustrator|coreldraw|inkscape", ("Inkscape", "org.inkscape.Inkscape", FEDORA)),
    (r"premiere|filmora|capcut|vegas|movie ?maker|camtasia", ("Kdenlive", "org.kde.kdenlive", FEDORA), ("Shotcut", "org.shotcut.Shotcut", FEDORA)),
    (r"blender|3ds ?max|cinema ?4d|maya", ("Blender", "org.blender.Blender", FEDORA)),
    (r"office|\bword|winword|\bexcel|powerpoint", ("LibreOffice", "libreoffice-startcenter", HERE), ("ONLYOFFICE", "org.onlyoffice.desktopeditors", FLATHUB)),
    (r"winrar|wrar|7-?zip|^7z\d|winzip|peazip", ("Files opens archives itself", "org.gnome.FileRoller", HERE)),
    (r"acrobat|acrord|foxit|sumatra|pdf ?reader", ("Document Viewer", "org.gnome.Papers", HERE)),
    (r"steam", ("Steam", "com.valvesoftware.Steam", FLATHUB)),
    (r"epic ?games|epicinstaller|gog ?galaxy", ("Heroic", "com.heroicgameslauncher.hgl", FLATHUB)),
    (r"minecraft|tlauncher", ("Prism Launcher", "org.prismlauncher.PrismLauncher", FLATHUB)),
    (r"discord", ("Discord", "com.discordapp.Discord", FLATHUB)),
    (r"telegram|tsetup", ("Telegram", "org.telegram.desktop", FLATHUB)),
    (r"whatsapp", ("ZapZap, for WhatsApp", "com.rtosta.zapzap", FLATHUB)),
    (r"viber", ("Viber", "com.viber.Viber", FLATHUB)),
    (r"signal", ("Signal", "org.signal.Signal", FLATHUB)),
    (r"zoom", ("Zoom", "us.zoom.Zoom", FLATHUB)),
    (r"teams", ("Portal for Teams", "com.github.IsmaelMartinez.teams_for_linux", FLATHUB)),
    (r"spotify", ("Spotify", "com.spotify.Client", FLATHUB)),
    (r"itunes|winamp|aimp|foobar", ("Rhythmbox", "org.gnome.Rhythmbox3", HERE)),
    (r"obs-?studio|bandicam|fraps", ("OBS Studio", "com.obsproject.Studio", FEDORA)),
    (r"audacity", ("Audacity", "org.audacityteam.Audacity", FEDORA)),
    (r"fl ?studio|ableton|cubase", ("LMMS", "io.lmms.LMMS", FEDORA)),
    (r"handbrake|format ?factory", ("HandBrake", "fr.handbrake.ghb", FLATHUB)),
    (r"autocad|zwcad|gstarcad|librecad", ("LibreCAD", "org.librecad.librecad", FEDORA), ("FreeCAD", "org.freecad.FreeCAD", FLATHUB)),
    (r"solidworks|inventor|fusion ?360|freecad", ("FreeCAD", "org.freecad.FreeCAD", FLATHUB)),
    (r"arcgis|qgis", ("QGIS", "org.qgis.qgis", FEDORA)),
    (r"matlab|octave", ("GNU Octave", "org.octave.Octave", FEDORA)),
    (r"vs ?code|vscodeusersetup|visual studio code", ("Visual Studio Code", "com.visualstudio.code", FLATHUB)),
    (r"notepad\+\+|^npp\.", ("Text Editor", "org.gnome.TextEditor", HERE), ("Geany", "org.geany.Geany", FEDORA), ("Kate", "org.kde.kate", FEDORA)),
    (r"pycharm", ("PyCharm", "com.jetbrains.PyCharm-Community", FLATHUB)),
    (r"arduino", ("Arduino IDE", "cc.arduino.IDE2", FLATHUB)),
    (r"filezilla|winscp", ("FileZilla", "org.filezillaproject.Filezilla", FEDORA)),
    (r"u?torrent|bittorrent", ("qBittorrent", "org.qbittorrent.qBittorrent", FEDORA)),
    (r"internet ?download ?manager|\bidman?\b|idman\d", ("JDownloader", "org.jdownloader.JDownloader", FLATHUB)),
    (r"anydesk", ("AnyDesk", "com.anydesk.Anydesk", FLATHUB)),
    (r"teamviewer|remote ?desktop", ("Remmina", "org.remmina.Remmina", FEDORA), ("AnyDesk", "com.anydesk.Anydesk", FLATHUB)),
    (r"rufus|balena|etcher|win32diskimager", ("Fedora Media Writer", "org.fedoraproject.MediaWriter", FEDORA)),
    (r"dropbox", ("Dropbox", "com.dropbox.Client", FLATHUB)),
    (r"keepass", ("KeePassXC", "org.keepassxc.KeePassXC", FEDORA)),
    (r"bitwarden", ("Bitwarden", "com.bitwarden.desktop", FLATHUB)),
    (r"calibre", ("calibre", "com.calibre_ebook.calibre", FEDORA)),
    (r"wireshark", ("Wireshark", "org.wireshark.Wireshark", FEDORA)),
    (r"cura", ("Cura", "com.ultimaker.cura", FEDORA)),
    (r"kicad", ("KiCad", "org.kicad.KiCad", FEDORA)),
    (r"shareit|xender|zapya", ("Mochi Share", "org.mochi.Share", HERE)),
)
# These need a real Windows. Saying so saves somebody 600 MB and an evening.
_HOPELESS = (
    (r"etabs|sap ?2000|csi ?bridge|revit|\bsafe ?\d\d|tekla|staad|3ds ?max|solidworks|autocad", "Programs like this one check their licence deep in Windows. They rarely run in Wine. A virtual PC with a real "
     "Windows in it is the better way: the app Boxes does that."),
    (r"valorant|vanguard|easyanticheat|battleye|faceit|fortnite", "Games with this kind of protection refuse everything that isn't a real Windows."),
    (r"antivirus|avast|avira|kaspersky|\bavg\b|eset|norton|mcafee|360 ?total|ccleaner|driver ?(booster|pack|easy)", "It looks after Windows itself. Here it would find nothing to do, and this PC doesn't need it."),
)
_KINDS = {0x8664: "64", 0x014C: "32", 0xAA64: "arm", 0x01C4: "arm"}


def _said(data, word):
    """A text from the program's own card: "ProductName", then the name, both with two bytes for each letter."""
    key = word.encode("utf-16-le") + b"\0\0"
    at = data.find(key)
    if at < 0:
        return ""
    at += len(key)
    while data[at:at + 2] == b"\0\0":
        at += 2
    end = at
    while end < len(data) - 1 and data[end:end + 2] != b"\0\0" and end - at < 300:
        end += 2
    return " ".join(data[at:end].decode("utf-16-le", "replace").split())


def about(path):
    """{"name": of the file, "product", "company", "kind": "program", "installer", "link" or None, "bits": "64", "32", "arm" or None}"""
    name, found = os.path.basename(path), {"kind": None, "bits": None, "product": "", "company": ""}
    try:
        with open(path, "rb") as f:
            start = f.read(4096)
            if start[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" and name.lower().endswith((".msi", ".msp")):
                found["kind"] = "installer"
            elif name.lower().endswith(".lnk") and start[:4] == b"L\0\0\0":
                found["kind"] = "link"
            elif start[:2] == b"MZ":
                at = struct.unpack_from("<I", start, 0x3C)[0]
                f.seek(at)
                head = f.read(4096)
                if head[:4] == b"PE\0\0":
                    machine, sections, options = struct.unpack_from("<HH12xH", head, 4)
                    found.update(kind="program", bits=_KINDS.get(machine))
                    for n in range(min(sections, 60)):
                        title, size, where = struct.unpack_from("<8s8xII", head, 24 + options + 40 * n)
                        if title.rstrip(b"\0") == b".rsrc":
                            f.seek(where)
                            card = f.read(min(size, 32 << 20))
                            found.update(product=_said(card, "ProductName"), company=_said(card, "CompanyName"))
                            break
                if re.search(r"setup|install", name + found["product"], re.I):
                    found["kind"] = found["kind"] and "installer"
    except (OSError, struct.error):
        pass
    return dict(found, name=name)


def kin(facts):
    """Linux apps that do the same: [(name, id, where it comes from)]."""
    words = [w.lower() for w in (facts["product"], facts["name"]) if w]
    return next((list(apps) for pattern, *apps in _KIN if any(re.search(pattern, w) for w in words)), [])


def hopeless(facts):
    """Why it won't run, when that is known. Or None."""
    words = [w.lower() for w in (facts["product"], facts["name"]) if w]
    if facts["bits"] == "arm":
        return "It was made for PCs with an ARM processor. Look for its version for Intel and AMD (x64)."
    return next((why for pattern, why in _HOPELESS if any(re.search(pattern, w) for w in words)), None)


def supported():
    return shutil.which("wine") is not None


def _mark(path):
    s = os.stat(path)
    return [os.path.realpath(path), s.st_size, s.st_mtime_ns]


def _marks():
    try:
        with open(TRUSTED, encoding="utf-8") as f:
            known = json.load(f)
        return [m for m in known if isinstance(m, list)]
    except (OSError, ValueError, TypeError):
        return []


def trusted(path):
    """Did somebody say "don't ask again" for exactly this file? (Another one with its name has to be asked for.)"""
    try:
        return _mark(path) in _marks()
    except OSError:
        return False


def trust(path):
    marks = [m for m in _marks() if m[0] != os.path.realpath(path)] + [_mark(path)]
    os.makedirs(os.path.dirname(TRUSTED), exist_ok=True)
    with open(TRUSTED + ".new", "w", encoding="utf-8") as f:
        json.dump(marks[-300:], f)
    os.replace(TRUSTED + ".new", TRUSTED)


def first_time():
    """Wine makes a small Windows folder in the home folder at its first start: that takes a minute."""
    return not os.path.isdir(os.path.join(PREFIX, "drive_c"))


def run(path):
    """Start it, the way a double click in Windows would: from its own folder, and installers with Windows' installer."""
    os.environ.setdefault("WINEDEBUG", "-all")
    return mochi_apps.start_scoped(["wine", "start", "/unix", os.path.abspath(path)], "wine")


def tool(name):
    """One of Wine's own: uninstaller, winecfg."""
    os.environ.setdefault("WINEDEBUG", "-all")
    return mochi_apps.start_scoped(["wine", name], "wine")


def weight():
    """How many bytes the Windows folder takes."""
    total = 0
    for here, _folders, files in os.walk(PREFIX):
        for name in files:
            try:
                total += os.lstat(os.path.join(here, name)).st_blocks * 512
            except OSError:
                pass
    return total


def clean():
    """The Windows folder goes to the trash, and the entries of its programs in the launcher with it."""
    from gi.repository import Gio
    data = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    Gio.File.new_for_path(PREFIX).trash(None)
    shutil.rmtree(os.path.join(data, "applications", "wine"), ignore_errors=True)
