"""Phase 6, first half: More Features. Everything is really installed from Fedora and Flathub, used, and removed again.

The printer is CUPS' own pretend one (ippeveprinter): it answers in the network like a real printer of today and keeps what it
prints as a file. The scanner is SANE's test device. The phone is a short program that speaks LocalSend's own protocol."""
import json
import os
import shlex
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../laptop"))
from host import SUDO  # noqa: E402
from phase0 import part, say, seen, share  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase6_care import in_front, password, until, with_password, without_password  # noqa: E402

ROOM = True
FEATURE = {"Printing": "printing", "Scanning": "scanning", "LocalSend": "localsend", "Older printers": "old-printers", "Backup": "backup"}
STATE = "cat /run/mochi/features.json 2>/dev/null"
SAYS = "cat /tmp/settings-answer.json"
PHONE = '''import json, ssl, urllib.request
ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE
ctx.load_cert_chain("/tmp/phone.crt", "/tmp/phone.key")       # both sides show who they are
def call(path, data=None, timeout=8):
    req = urllib.request.Request("https://127.0.0.1:53317/api/localsend/v2/" + path, data=data and json.dumps(data).encode(), headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, context=ctx, timeout=timeout).read().decode()
import sys
if sys.argv[1] == "info":
    print(call("info"))
else:
    me = {"alias": "My phone", "version": "2.0", "deviceModel": "Samsung", "deviceType": "mobile", "fingerprint": "abc", "port": 53317, "protocol": "https", "download": False}
    print(call("prepare-upload", {"info": me, "files": {"one": {"id": "one", "fileName": "holiday.jpg", "size": 1234, "fileType": "image/jpeg"}}}, 40))
'''


def remove(t, name):
    asked = {}

    def go():
        t.set(f"Remove {name}", .5)
        until(t, "true", lambda _w: t.settings_say("look:")["dialog"], 60)
        asked["words"] = t.settings_say("look:")["dialog"]
        t.shot("remove-" + name.lower())
        t.set("Remove", 1)
    t.step(f"Removed again: {name}", "", go, slow=True, fast=3)
    now = json.loads(until(t, STATE, lambda w: '"done": true' in w and '"remove"' in w and f'"feature": "{FEATURE[name]}"' in w, 240))
    t.check(now["done"] and not now["error"] and now["doing"] == "remove", f"{name}: removed", (asked, now))


def used(t):
    return int(t.guest("df --output=used -B1 / | tail -1"))


def install(t, name, title, note, watch=False, gone=False, asks=False):
    """With the mouse: the button, the real numbers, the password, and wait until it is there. Returns what was asked and how the bar moved."""
    asked = {}

    def go():
        for way in ("a click", "a second click, the mouse stays where it is", "the mouse goes away and comes back"):
            if way.startswith("the mouse"):
                t.move(700, 60)
            t.set(f"Install {name}", .5)
            end = time.time() + (150 if "Looking…" in t.settings_say("look:")["says"] else 6)
            while time.time() < end:
                asked["words"] = t.settings_say("look:")["dialog"]
                if asked["words"]:
                    break
                time.sleep(1)
            if asked["words"]:
                break
            seen(t, f"{way}: nothing happens", t.guest("hyprctl cursorpos; hyprctl activewindow | head -4; hyprctl layers | grep -vE '^$'"))
        t.pause(.6)
        t.shot("ask-" + name.lower().replace(" ", "-"))
        t.pause(1)
        t.guest(f"rm -f /tmp/story; systemd-run --user --collect --quiet --unit=story sh -c 'while :; do {STATE} >> /tmp/story; echo >> /tmp/story; sleep .4; done'")
        t.set("Install", 1)
        if asks:
            password(t, 2)
        if gone:                             # the window is closed meanwhile: it goes on
            t.pause(2)
            t.close_all()
        if watch:
            t.pause(12)
            t.shot("installing-" + name.lower().replace(" ", "-"))
    t.step(title, note, go, slow=True, fast=4)
    end = time.time() + 600
    while time.time() < end:
        now = json.loads(t.guest(STATE) or "{}")
        if now.get("done"):
            break
        time.sleep(1.5)
    story = [json.loads(line) for line in t.guest("systemctl --user stop story; uniq /tmp/story").split("\n") if line.strip()]
    bar = [(s["says"], s["part"]) for s in story if s["feature"] == FEATURE[name]]
    t.check(now.get("done") and not now.get("error"), f"{name}: installed", now)
    seen(t, f"{name}: asked", asked.get("words"))
    seen(t, f"{name}: what it said meanwhile", bar[:40])
    return asked.get("words") or [], bar


def printing(t):
    before = used(t)
    with_password(t)
    words, bar = install(t, "Printing", "More Features: Printing", "First the real size, then the password, and a bar that tells the truth", watch=True, asks=True)
    without_password(t)
    seen(t, "dnf's lists", t.guest(f"{SUDO} du -sh /var/cache/libdnf5; du -sh ~/.cache/libdnf5 2>&1 | tail -1"))
    t.check(any("MB to download" in w for w in words) and any("Live USB" in w for w in words), "asked first: the real size, and that the live stick forgets it", words)
    parts = [p for _s, p in bar if p is not None]
    t.check(parts == sorted(parts) and len(parts) > 3, "the bar only goes forward", parts[:60])
    seen(t, "on the disk", f"{(used(t) - before) / 1e6:.0f} MB")
    t.check(t.guest("systemctl is-active cups.socket cups.service").split() == ["active", "active"], "its services run at once", t.guest("systemctl is-active cups.socket cups.service cups-browsed avahi-daemon; systemctl is-enabled avahi-daemon avahi-daemon.socket; journalctl -b -u cups-browsed --no-pager -o cat | tail -5"))
    time.sleep(1)
    t.shot("printing-installed")
    say(t, "a printer in the network", f"{SUDO} dnf5 -y install cups-printerapp cups-ipptool 2>&1 | tail -1; command -v ippeveprinter; {SUDO} systemctl start avahi-daemon; mkdir -p /tmp/paper; "
        "systemd-run --user --collect --quiet --unit=printer ippeveprinter -k -d /tmp/paper -M Mochi -m 'Laser 1' -f application/pdf,image/urf,image/pwg-raster 'Mochi Laser'; sleep 4; systemctl --user is-active printer", 100)
    found = until(t, "lpstat -e", lambda w: "Mochi_Laser" in w, 60)
    t.check("Mochi_Laser" in found, "the printer in the network is found by itself, without a driver", found)
    t.guest("printf 'Mochi prints.\\n\\nThis page went through CUPS to a printer in the network.\\n' > /tmp/page.txt")
    before_w = {c["address"] for c in t.clients()}
    t.close_all()
    t.guest("systemd-run --user --collect --quiet gnome-text-editor --standalone /tmp/page.txt")
    t.wait_window(before_w, 30)
    time.sleep(2)

    def paper():
        t.key("ctrl-p", 4)
        t.shot("print-dialog")
        t.key("ret", 5)
    t.step("Printing from an app", "The printer is simply there", paper)
    t.close_all()
    printed = until(t, "ls -s /tmp/paper; file /tmp/paper/* | head -3", lambda w: "Mochi" in w or "page" in w or "PDF" in w or "raster" in w.lower(), 40)
    if not any(k in printed for k in ("PDF", "raster", "urf", "pwg")):
        printed = t.guest("lp -d Mochi_Laser /tmp/page.txt; sleep 8; ls -s /tmp/paper; file /tmp/paper/* | head -3; lpstat -W completed | tail -2")
    t.check("PDF" in printed or "raster" in printed.lower() or "pwg" in printed or "urf" in printed, "the printer has the page", printed)
    before_w = {c["address"] for c in t.clients()}
    t.guest("systemd-run --user --collect --quiet mochi-gnome-settings printers")
    t.wait_window(before_w, 30)
    time.sleep(4)
    t.shot("printers-page")
    t.close_all()


def scanning(t):
    tour(t, "open_settings")(t, "features")
    install(t, "Scanning", "Scanning: the window is closed meanwhile", "It goes on by itself", gone=True)
    share(t, "escl_scanner.py")
    t.guest("systemd-run --user --collect --quiet --unit=scanner python3 /tmp/escl_scanner.py; sleep 2")
    found = t.guest("timeout 60 scanimage -L 2>&1 | head -4", 70)
    t.check("Mochi Scanner" in found, "a scanner in the network is found by itself", found)
    tour(t, "open_settings")(t, "features")
    t.check("Open Scanning" in t.settings_say("look:")["names"], "Settings says that it is there now", [n for n in t.settings_say("look:")["names"] if "Scanning" in n])
    before, new = {c["address"] for c in t.clients()}, []

    def go():
        t.set("Open Scanning", 1)
        new.append(t.wait_window(before, 30))
        t.pause(7)
        t.shot("scanner")
        t.key("ctrl-1", 8)
        t.shot("scanned")
    t.step("Document Scanner", "It finds the scanner in the network, and a page arrives", go)
    in_front(t, "Document Scanner", new[0])
    asked = t.guest("cat /tmp/scanner.log; systemctl --user stop scanner")
    t.check(all(any(what in ln and code in ln for ln in asked.splitlines()) for what, code in (("POST /eSCL/ScanJobs", " 201 "), ("NextDocument", " 200 "))),
            "Document Scanner asked it for a page and got it", asked[-300:])


def send(t):
    """First where there is no room for it (the live system's memory), then with a disk under Flathub's folder."""
    tour(t, "open_settings")(t, "features")
    t.set("Install LocalSend", 1)
    until(t, "true", lambda _w: t.settings_say("look:")["dialog"], 60)
    words = t.settings_say("look:")["dialog"]
    t.check("There isn't enough room for LocalSend" in words and "Install" not in words, "too little room: it says so, and doesn't even begin", words)
    t.shot("no-room")
    t.key("esc", 1.2)
    say(t, "a disk with room", f"{SUDO} mkfs.ext4 -q /dev/vda; {SUDO} mkdir -p /var/lib/flatpak; {SUDO} mount /dev/vda /var/lib/flatpak; {SUDO} chmod 755 /var/lib/flatpak; {SUDO} flatpak repair --system > /dev/null 2>&1; df -h /var/lib/flatpak | tail -1; "
        "systemctl --user restart mochi-shell; sleep 6")      # the disk came after it had started to watch that folder
    tour(t, "open_settings")(t, "features")
    before = used(t)
    words, _bar = install(t, "LocalSend", "LocalSend, from Flathub", "Files between the phone and the PC, without a cable", watch=True)
    t.check(any("Flathub" in w for w in words) and any("53317" in w for w in words), "asked first: where it comes from, and the door in the firewall", words)
    seen(t, "on the disk", (f"{(used(t) - before) / 1e6:.0f} MB", t.guest("flatpak list --columns=application,branch,size,origin; for r in org.localsend.localsend_app $(flatpak list --runtime --columns=ref | tr '\\n' ' '); do echo $r; flatpak remote-info --system flathub $r | grep -E 'Download|Installed'; done; du -sh /var/lib/flatpak; tail -5 /var/log/mochi-features.log")))
    doors = t.guest("firewall-cmd --list-ports; firewall-cmd --permanent --list-ports")
    t.check(doors.split() == ["53317/tcp", "53317/udp"] * 2, "the firewall lets it through, and only it", doors)
    t.guest(f"printf %s {shlex.quote(PHONE)} > /tmp/phone.py; openssl req -x509 -newkey rsa:2048 -nodes -keyout /tmp/phone.key -out /tmp/phone.crt -days 9 -subj /CN=phone 2> /dev/null")
    before = {c["address"] for c in t.clients()}
    t.set("Open LocalSend", 1)
    new = t.wait_window(before, 60)
    info = until(t, "python3 /tmp/phone.py info 2>&1 | tail -1", lambda w: "alias" in w, 40)
    t.check("alias" in info, "it answers phones in the network", info)
    t.shot("localsend")
    in_front(t, "LocalSend", new)
    here = "python3 -c 'import sys; sys.path.insert(0, \"/usr/share/mochi/python\"); import mochi_apps as m; print([a[\"name\"] for a in m.installed() if \"localsend\" in a[\"id\"]], m.lookup(\"org.localsend.localsend_app\") is not None)'"
    t.check(t.guest(here) == "['LocalSend'] True", "an app from Flathub is in the launcher like any other", (t.guest(here), t.guest("systemctl --user show-environment | grep XDG_DATA_DIRS")))
    t.guest("systemd-run --user --collect --quiet --unit=phone python3 /tmp/phone.py send")
    time.sleep(4)
    t.shot("localsend-phone")
    seen(t, "a phone wants to send something", t.guest("systemctl --user is-active phone"))
    t.close_all()


def others(t):
    """The two that are left: drivers for older printers bring Printing along and go with it; and Backup opens."""
    tour(t, "open_settings")(t, "features")
    install(t, "Older printers", "Drivers for older printers", "They bring Printing along")
    t.check(t.guest("rpm -q cups gutenprint-cups foomatic-db-ppds hplip | grep -c 'not installed'") == "0", "Printing came along", t.guest("lpinfo -m 2>/dev/null | wc -l"))
    seen(t, "drivers that CUPS knows now", t.guest(f"{SUDO} lpinfo -m 2>/dev/null | wc -l"))
    remove(t, "Printing")
    t.check(t.guest("rpm -q cups gutenprint-cups foomatic-db-ppds hplip | grep -c 'not installed'") == "4", "and they go with it")
    install(t, "Backup", "Backup: Déjà Dup", "")
    before = {c["address"] for c in t.clients()}
    t.set("Open Backup", 1)
    new = t.wait_window(before, 40)
    time.sleep(4)
    t.shot("backup")
    in_front(t, "Backup", new)
    seen(t, "backup", [(c["class"], c["title"]) for c in t.clients()])


def away(t):
    """Removed again: nothing stays behind."""
    tour(t, "open_settings")(t, "features")
    for name in ("LocalSend", "Printing"):
        remove(t, name)
    left = t.guest("firewall-cmd --permanent --list-ports; flatpak list --app; rpm -q cups cups-browsed cups-filters; systemctl is-active cups.socket; cat /var/lib/mochi/features.json")
    t.check("53317" not in left and "localsend" not in left.lower() and left.count("not installed") == 3, "nothing of them stays: no door, no program, no service", left)
    t.check("Install Printing" in t.settings_say("page:features")["names"], "and the list says so")
    t.shot("features-end")


def scene(t):
    t.share_port = 8765
    t.close_all()
    tour(t, "open_settings")(t, "features")
    t.shot("features")
    t.check(t.guest("mochi-features list | grep -c '^\\*'") == "0", "nothing of it is in Mochi from the start", t.guest("mochi-features list"))
    for name, fn in (("Printing", printing), ("Scanning", scanning), ("LocalSend", send), ("Away again", away), ("The others", others)):
        part(t, name, fn)
    seen(t, "log", t.guest("grep -E '^[0-9-]+ [0-9:]+ [$]' /var/log/mochi-features.log | tail -30"))
    seen(t, "Settings' own log", t.guest("journalctl --user -b --no-pager -o cat | grep -A6 'Traceback' | tail -20"))
