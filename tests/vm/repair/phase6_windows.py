"""Phase 6, second half: Windows programs, on a Mochi that was installed on a disk. Real programs, real Wine.

  The question   a double click on an installer: what it is, what Linux has instead, and Cancel changes nothing
  Support        Windows App Support is installed from that window; then PuTTY runs
  An installer   7-Zip's own one; afterwards its program is in the launcher, like any app. And an .msi, and a program of 32 bits
  Take it away   with one click in Settings; the double click asks again"""
import json
import os
import shlex
import shutil
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import part, say, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase5_truth import chosen  # noqa: E402
from phase6_care import until  # noqa: E402
from phase6_nvidia import password, root  # noqa: E402

INSTALLED = True
NOW = "cat /run/mochi/features.json 2>/dev/null"
PROGRAMS = {"7z2409-x64.exe": "https://www.7-zip.org/a/7z2409-x64.exe", "7z2409-x64.msi": "https://www.7-zip.org/a/7z2409-x64.msi",
            "putty.exe": "https://the.earth.li/~sgtatham/putty/latest/w64/putty.exe", "putty32.exe": "https://the.earth.li/~sgtatham/putty/latest/w32/putty.exe"}


def words(t, app="mochi-windows"):
    return t.guest(f"python3 /tmp/a11y.py list {app} | grep -vE '^(APP|image)' | cut -d'|' -f2 | sed 's/^ *//;s/ *$//' | grep -v '^$' | uniq", 40)


def press(t, name, wait=1.2, app="mochi-windows", cls="org.mochi.Windows"):
    """With the mouse, wherever it is in that window."""
    said = t.guest(f"python3 /tmp/a11y.py where {app} {shlex.quote(name)}", 40).split()
    if len(said) != 2:
        raise RuntimeError(f"no '{name}': {said} in {words(t, app)}")
    win = next(c for c in t.clients() if c["class"] == cls)
    t.click(win["at"][0] + int(said[0]), win["at"][1] + int(said[1]), wait)


def double_click(t, name):
    """In Files, on the program."""
    t.close_all()
    before = {c["address"] for c in t.clients()}
    t.guest("systemd-run --user --collect --quiet nautilus --new-window ~/Downloads")
    t.wait_window(before, 30)
    t.pause(2.5)
    spot = t.guest(f"python3 /tmp/a11y.py where nautilus {shlex.quote(name)}", 40).split()
    before = {c["address"] for c in t.clients()}
    if len(spot) == 2 and all(n.isdigit() for n in spot):
        win = next(c for c in t.clients() if "Nautilus" in c["class"])
        x, y = win["at"][0] + int(spot[0]), win["at"][1] + int(spot[1])
        t.click(x, y, .05)
        for down in (True, False):
            t.button(down)
    else:                                            # by typing its name, as many do
        t.type(name, 1.2)
        t.key("ret", 1)
    return t.wait_window(before, 25)


def question(t):
    seen(t, "how Files opens it", t.guest("cd ~/Downloads; for f in *; do echo \"$f: $(xdg-mime query filetype \"$f\") $(xdg-mime query default $(xdg-mime query filetype \"$f\"))\"; done"))

    def go():
        w = double_click(t, "7z2409-x64.exe")
        t.pause(2)
        t.check(w and w["class"] == "org.mochi.Windows", "a double click on a Windows installer opens Mochi's question", w and (w["class"], w["title"], w["size"]))
    t.step("A Windows program", "A double click asks first: there is a Linux way, Windows App Support, or Cancel", go)
    t.shot("question")
    said = words(t)
    t.check("7z2409-x64.exe" in said and "Files opens archives itself" in said and "Install Windows apps" in said and "Cancel" in said, "it knows 7-Zip, what Mochi has for it, and offers the support", said)
    press(t, "Cancel", 1.5)
    t.check("org.mochi.Windows" not in str(t.clients()), "Cancel closes it")
    t.check(t.guest("rpm -q wine") == "package wine is not installed", "and nothing was installed")


def support(t):
    free = int(t.guest("df --output=avail -B1 / | tail -1"))

    def go():
        double_click(t, "putty.exe")
        t.pause(1.5)
        press(t, "Install Windows apps", 1)
        until(t, "python3 /tmp/a11y.py list mochi-windows", lambda w: "to download" in w and "Install Windows apps?" in w, 240)
        t.pause(1.5)
        t.shot("real-size")
        seen(t, "asked", words(t))
        press(t, "Install", 1)
        password(t, 6)
    t.step("Windows App Support", "The real size first, then the password. It comes from Fedora", go)
    t.shot("installing")
    end = time.time() + 900
    while time.time() < end:
        now = json.loads(t.guest(NOW) or "{}")
        if now.get("done"):
            break
        time.sleep(3)
    t.check(now.get("done") and not now.get("error"), "installed", now)
    seen(t, "on the disk, MB", round((free - int(t.guest("df --output=avail -B1 / | tail -1"))) / 1e6))
    said = until(t, "python3 /tmp/a11y.py list mochi-windows", lambda w: "Open it" in w, 20)
    t.shot("ready")
    t.check("Open it" in said and "no cage" in said, "the same window goes on: it asks before it opens the program, and says that Wine is no cage", words(t))
    before = {c["address"] for c in t.clients()}

    def run():
        press(t, "Open it", 1)
        w, end = None, time.time() + 150                 # first Wine's own small window: it makes its Windows folder
        while time.time() < end and not w:
            w = next((c for c in t.clients() if c["address"] not in before and "PuTTY" in c["title"]), None)
            time.sleep(1)
        t.pause(2)
        t.check(w and "putty" in (w["title"] + w["class"]).lower(), "PuTTY runs", w and (w["class"], w["title"], w["size"], w["xwayland"]))
    t.step("PuTTY", "A real Windows program. The very first start takes longer", run)
    t.shot("putty")
    t.check(until(t, "hyprctl clients -j", lambda w: "org.mochi.Windows" not in w, 15) and True, "the question is gone by itself")
    seen(t, "Wine", t.guest("wine --version; du -sh ~/.wine; ls ~/.wine/drive_c | tr '\\n' ' '"))
    t.close_all()


def installer(t):
    before = {c["address"] for c in t.clients()}

    def setup():
        double_click(t, "7z2409-x64.exe")
        t.pause(1.5)
        press(t, "Don't ask again for this file", .8)
        press(t, "Open it", 1)
        w = None
        end = time.time() + 60
        while time.time() < end and not w:
            w = next((c for c in t.clients() if "7-Zip" in c["title"]), None)
            time.sleep(1)
        t.check(w, "7-Zip's own installer opens", w and (w["class"], w["title"]))
        t.pause(1.5)
        t.shot("7zip-setup")
        t.key("ret", 5)                              # its button: Install
        t.shot("7zip-done")
        t.key("ret", 2)                              # Close
    t.step("An installer", "7-Zip's own one, as on Windows", setup)
    menu = t.guest("find ~/.local/share/applications -name '*.desktop' | grep -i 7-zip; ls '/home/mochi/.wine/drive_c/Program Files/7-Zip' | head -5")
    t.check("7zFM.exe" in menu and ".desktop" in menu, "it is installed, and has an entry like any app", menu)
    t.close_all()

    def launch():
        t.key("meta_l-spc", 1.5)
        t.type("7-zip", 1.5)
        t.shot("launcher")
        t.key("ret", 4)
    before = {c["address"] for c in t.clients()}
    t.step("In the launcher", "What an installer adds is there like any other app", launch)
    w = t.wait_window(before, 40)
    t.check(w and "7-Zip" in w["title"], "7-Zip starts from Mochi's launcher", w and (w["class"], w["title"]))
    t.shot("7zip")
    t.close_all()
    # asked never again for the same file; an .msi; and a program of 32 bits
    before = {c["address"] for c in t.clients()}
    t.guest("systemd-run --user --collect --quiet mochi-windows ~/Downloads/7z2409-x64.exe")
    time.sleep(12)
    now = [c["title"] for c in t.clients()]
    t.check(any("7-Zip" in n for n in now) and "Windows apps" not in now, "“Don't ask again” is kept for this file", now)
    t.close_all()
    for name, want in (("7z2409-x64.msi", "7-Zip"), ("putty32.exe", "PuTTY")):
        t.guest(f"systemd-run --user --collect --quiet mochi-windows ~/Downloads/{name}")
        until(t, "python3 /tmp/a11y.py list mochi-windows", lambda w: "Open it" in w, 20)
        press(t, "Open it", 1)
        end, found = time.time() + 60, []
        while time.time() < end and not found:
            found = [(c["class"], c["title"]) for c in t.clients() if want in c["title"] and c["class"] != "org.mochi.Windows"]
            time.sleep(1)
        t.check(found, f"{name} runs", found or [c["title"] for c in t.clients()])
        t.pause(1)
        t.shot(name.replace(".", "-"))
        t.close_all()
    t.guest("systemd-run --user --collect --quiet mochi-windows; sleep 3")
    t.shot("tools")
    said = words(t)
    t.check("Remove Windows programs" in said and "Drive C:" in said, "without a file: Wine's tools", said)
    t.close_all()


def away(t):
    tour(t, "open_settings")(t, "features")
    until(t, "true", lambda _w: "Open Windows apps" in t.settings_say("look:")["names"], 20)

    def go():
        t.set("Remove Windows apps", .5)
        until(t, "true", lambda _w: t.settings_say("look:")["dialog"], 60)
        t.pause(1)
        t.shot("remove")
        t.set("Remove", 1)
        password(t, 3)
    t.step("Taken away again", "", go)
    now = json.loads(until(t, NOW, lambda w: '"done": true' in w and '"remove"' in w, 300))
    t.check(now["done"] and not now["error"], "removed", now)
    t.check("not installed" in t.guest("rpm -q wine wine-core"), "nothing of Wine is left", t.guest("rpm -qa 'wine*' | head"))
    seen(t, "what stays, because it is the person's", t.guest("du -sh ~/.wine; find ~/.local/share/applications -name '*.desktop' | grep -i wine | wc -l"))
    t.key("meta_l-spc", 1.5)
    t.type("7-zip", 1.5)
    s = t.state()
    t.check("7-Zip File Manager" not in s["launcher"]["titles"], "the launcher doesn't offer programs that can't start any more", s["launcher"])
    t.key("esc", .6)
    t.key("esc", .6)
    t.guest("systemd-run --user --collect --quiet mochi-windows; sleep 4")
    t.shot("left-behind")
    press(t, "Delete…", 1.2)
    press(t, "Delete", 4)
    left = t.guest("ls -d ~/.wine ~/.local/share/applications/wine 2>&1; gio trash --list | head -3")
    t.check(left.count("No such file") == 2 and ".wine" in left, "the Windows folder can go, too: into the trash", left)
    t.close_all()
    w = double_click(t, "7z2409-x64.exe")
    t.pause(1.5)
    t.check(w and "Install Windows apps" in words(t), "the double click asks again", w and w["class"])


def mochi_features_size():
    """What Mochi says about Bottles when there is nothing from Flathub yet: megabytes to download, and on the disk."""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../../../rootfs/usr/share/mochi/python"))
    import mochi_features
    f = mochi_features.FEATURES["bottles"]
    return f["size"][0] + f["base"][0], f["size"][1] + f["base"][1]


def bottles(t):
    """For tinkerers, from Flathub: installed, opened, and removed again."""
    size = "du -sm --apparent-size /var/lib/flatpak | cut -f1; df -m --output=used / | tail -1; cat /sys/class/net/*/statistics/rx_bytes | sort -n | tail -1"
    before_it = [int(n) for n in root(t, size).split()]
    tour(t, "open_settings")(t, "features")
    until(t, "true", lambda _w: "Install Bottles" in t.settings_say("look:")["names"], 20)

    def go():
        t.set("Install Bottles", .5)
        until(t, "true", lambda _w: t.settings_say("look:")["dialog"], 60)
        t.pause(1)
        t.shot("bottles-asks")
        t.set("Install", 1)
        password(t, 3)
    t.step("Bottles", "For tinkerers: every Windows program in a box of its own. From Flathub", go)
    now = json.loads(until(t, NOW, lambda w: '"done": true' in w and '"feature": "bottles"' in w and '"install"' in w, 900))
    t.check(now["done"] and not now["error"], "installed from Flathub", now)
    now_it = [int(n) for n in root(t, size).split()]
    load, disk = (now_it[2] - before_it[2]) / 1e6, now_it[0] - before_it[0]
    said = [int(n) for n in mochi_features_size()]
    t.check(abs(load - said[0]) < said[0] * .15 and abs(disk - said[1]) < said[1] * .15, "as big as Mochi had said", {"MB downloaded": round(load), "MB on the disk": disk, "of the disk's room": now_it[1] - before_it[1], "said": said,
                                                                                                                 "parts": t.guest("flatpak list --columns=application,branch,size")})
    before = {c["address"] for c in t.clients()}
    t.set("Open Bottles", 1)
    w = t.wait_window(before, 90)
    time.sleep(8)
    t.shot("bottles")
    t.check(w and "ottles" in w["class"] + w["title"], "it opens", w and (w["class"], w["title"]))
    t.close_all()
    tour(t, "open_settings")(t, "features")
    t.set("Remove Bottles", .5)
    until(t, "true", lambda _w: t.settings_say("look:")["dialog"], 60)
    t.set("Remove", 1)
    password(t, 3)
    now = json.loads(until(t, NOW, lambda w: '"done": true' in w and '"remove"' in w and '"feature": "bottles"' in w, 300))
    t.check(now["done"] and not now["error"] and not t.guest("flatpak list --columns=application"), "and nothing of it stays, its base system neither", (now, t.guest("flatpak list --columns=application")))


PARTS = (("The question", question), ("Support", support), ("An installer", installer), ("Take it away", away), ("Bottles", bottles))


def scene(t):
    for name, url in PROGRAMS.items():
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as r, open(os.path.join(t.serve, name), "wb") as f:
            shutil.copyfileobj(r, f)
    t.close_all()
    shutil.copy(os.path.join(os.path.dirname(os.path.abspath(__file__)), "../a11y.py"), t.serve)
    t.guest(f"curl -s -o /tmp/a11y.py {t.share}/a11y.py")
    say(t, "the programs", "mkdir -p ~/Downloads; cd ~/Downloads; for f in " + " ".join(PROGRAMS) + f"; do curl -s -O {t.share}/$f; done; file *")
    t.guest("gsettings set org.gnome.desktop.interface toolkit-accessibility true; gdbus call --session --dest org.a11y.Bus --object-path /org/a11y/bus --method org.freedesktop.DBus.Properties.Set "
            "org.a11y.Status IsEnabled '<true>'")
    for name, fn in chosen(PARTS):
        part(t, name, fn)
