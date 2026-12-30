"""Phase 6, first half: privacy, updates, sign-in pages, OpenVPN, shared folders, drawing on screenshots.

With the real services: firewalld, systemd, NetworkManager, a real OpenVPN server on the PC outside, a real Samba server, a program
that really crashes. Only the hotel is pretended: a small web server that answers like one. Passwords are typed into
the real question of polkit (the live user's is empty)."""
import http.server
import json
import os
import shutil
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../laptop"))
from host import SUDO  # noqa: E402
from phase0 import part, say, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase5_truth import chosen  # noqa: E402

NEEDS = "gvfs-smb gvfs-gphoto2 NetworkManager-config-connectivity-fedora NetworkManager-openvpn dnf5-plugin-automatic swappy fontawesome4-fonts gnome-logs hunspell-fa xdg-user-dirs"
PAGE = ("<title>Hotel Mochi</title><body style='font: 28px sans-serif; text-align: center; padding: 12%'><h1>Hotel Mochi</h1>"
        "<p>Room and name, please.</p><a href='/pay'>Connect me</a>")


class Hotel(http.server.BaseHTTPRequestHandler):
    """Answers every question with its own page until somebody has paid. It stands outside the virtual PC: NetworkManager asks through the
    network card, never through the PC itself."""
    paid, log = False, []

    def do_GET(self):
        Hotel.paid = Hotel.paid or self.path == "/pay"
        Hotel.log.append(f"{self.path} {self.headers.get('User-Agent', '')[:60]}")
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(("OK" if Hotel.paid else PAGE).encode())

    def log_message(self, *_args):
        pass


# On the PC that runs the virtual one: a server with a certificate authority of its own, and one user.
OPENVPN = r'''set -e
command -v openvpn > /dev/null || (apt-get -qq update; apt-get -qq -y install openvpn) > /dev/null 2>&1
rm -rf "$1"; mkdir -p "$1"; cd "$1"
openssl req -x509 -newkey rsa:2048 -nodes -keyout ca.key -out ca.crt -days 9 -subj /CN=MochiCA -addext basicConstraints=critical,CA:TRUE 2> /dev/null
openssl req -newkey rsa:2048 -nodes -keyout srv.key -out srv.csr -subj /CN=server 2> /dev/null
printf 'basicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\nkeyUsage=digitalSignature,keyEncipherment\n' > ext
openssl x509 -req -in srv.csr -CA ca.crt -CAkey ca.key -CAcreateserial -out srv.crt -days 9 -extfile ext 2> /dev/null
printf '#!/bin/sh\n[ "$(sed -n 1p "$1")" = mochi ] && [ "$(sed -n 2p "$1")" = "sesame open" ]\n' > check.sh; chmod 755 check.sh
cat > server.conf <<X
dev tun
proto udp
port 1194
server 10.88.0.0 255.255.255.0
topology subnet
ca $1/ca.crt
cert $1/srv.crt
key $1/srv.key
dh none
verify-client-cert none
username-as-common-name
script-security 2
auth-user-pass-verify $1/check.sh via-file
tmp-dir $1
keepalive 5 20
X
{ printf 'client\ndev tun\nproto udp\nremote 10.0.2.2 1194\nnobind\nremote-cert-tls server\nauth-user-pass\n<ca>\n'; cat ca.crt; echo '</ca>'; } > Office.ovpn
chmod 755 "$1"; chmod 644 Office.ovpn
openvpn --config server.conf --daemon --log "$1/log"
sleep 3; tail -1 "$1/log"; chmod 644 "$1/log"
'''


def with_password(t):
    """The live user has none, so polkit asks nothing. For this test there is one, as on an installed Mochi."""
    t.guest(f"rm -f /tmp/no-password; {SUDO} systemd-run --quiet --collect --unit=give-back sh -c 'echo liveuser:mochi | chpasswd; while [ ! -e /tmp/no-password ]; do sleep .3; done; passwd -d liveuser'; sleep 1")


def without_password(t):
    t.guest("touch /tmp/no-password; sleep 1.5")


def password(t, wait=2.5):
    """Typed into the window that polkit opens."""
    t.pause(1.5)
    t.type("mochi", .4)
    t.key("ret", wait)


def until(t, script, true, seconds=20):
    end = time.time() + seconds
    while True:
        said = t.guest(script)
        if true(said) or time.time() > end:
            return said
        time.sleep(.7)


def page(t, key, wait=1.5):
    t.settings_say("page:" + key)
    time.sleep(wait)
    return t.settings_say("look:")


def privacy(t):
    tour(t, "open_settings")(t, "privacy")
    t.guest("systemd-run --user --collect --quiet gnome-calculator; sleep 4; pkill -SEGV -f '^/usr/bin/gnome-calculator|^gnome-calculator'; sleep 7; coredumpctl list --no-pager | tail -2")
    said = page(t, "home") and page(t, "privacy", 3)["says"]
    doors = t.guest("firewall-cmd --list-services; firewall-cmd --list-ports; firewall-cmd --state")
    t.check(any("except for:" in w for w in said), "the firewall's page says what it lets through, without asking for a password", (doors, [w for w in said if "Keeps" in w]))
    t.check("Calculator" in said and any("SIGSEGV" in w for w in said), "a program that crashed is there, with its name", said)
    t.shot("privacy")
    active = "systemctl is-active firewalld; systemctl is-enabled firewalld"
    with_password(t)

    def cancel():
        t.set("Firewall", 1.6)
        t.shot("privacy-password")
        t.key("esc", 2)
    t.step("The firewall's switch asks for the password", "Whoever cancels changes nothing, and the switch says so", cancel)
    now = t.settings_say("look:")
    t.check(t.guest(active).split() == ["active", "enabled"], "cancelled: the firewall is still on", t.guest(active))
    t.check(t.settings_say("is:Firewall")["value"] is True, "and its switch, too", now["says"][:4])
    seen(t, "what Settings said about it", t.guest("journalctl --user -b --no-pager -o cat | grep -i 'needs your password' | tail -2"))

    def off_and_on():
        t.set("Firewall", 1)
        password(t)
        t.pause(1)
    t.step("With the password it is switched for real", "", off_and_on)
    t.check(until(t, active, lambda w: w.split() == ["inactive", "disabled"]).split() == ["inactive", "disabled"], "off: firewalld is stopped, and stays off after a restart", t.guest(active))
    time.sleep(2.5)                          # the switch rests while its question is being answered
    t.shot("privacy-off")
    t.check(any(w.startswith("Off: other devices") for w in t.settings_say("look:")["says"]), "and the page says what that means")
    t.set("Firewall", 1)
    password(t)
    t.check(until(t, active, lambda w: w.split() == ["active", "enabled"]).split() == ["active", "enabled"], "on again", t.guest(active))
    without_password(t)


def updates(t):
    tour(t, "open_settings")(t, "updates")
    time.sleep(4)
    state = "systemctl is-active dnf5-automatic.timer; systemctl is-enabled dnf5-automatic.timer"
    t.check(t.guest(state).split() == ["inactive", "disabled"], "updates that install themselves: off, until somebody wants them", t.guest(state))
    seen(t, "firmware, as fwupd says it", t.settings_say("look:")["says"])

    def on():
        t.set("Install updates by themselves", 2)
        t.set("Look now", 1)
        t.pause(9)
    t.step("Updates that install themselves: one switch", "Off until somebody wants it", on)
    t.check(until(t, state, lambda w: w.split() == ["active", "enabled"]).split() == ["active", "enabled"], "on: the real timer", t.guest("systemctl list-timers dnf5-automatic.timer --no-pager | head -2"))
    said = until(t, "true", lambda _w: any("firmware" in w and "Asking" not in w for w in t.settings_say("look:")["says"][:12]), 90)
    t.check(any(w.startswith(("No newer firmware", "Couldn't ask")) or "newer firmware" in w for w in t.settings_say("look:")["says"]), "firmware: a clear answer", (said, t.settings_say("look:")["says"]))
    t.shot("updates")
    conf = t.guest(f"{SUDO} dnf5 automatic --no-downloadupdates --no-installupdates 2>&1 | tail -4; grep -c 'apply_updates = yes' /etc/dnf/automatic.conf", 100)
    seen(t, "dnf5 automatic reads its settings", conf)
    t.set("Install updates by themselves", 1)
    t.check(until(t, state, lambda w: w.split() == ["inactive", "disabled"]).split() == ["inactive", "disabled"], "and off again", t.guest(state))


def hotel(t):
    threading.Thread(target=http.server.ThreadingHTTPServer(("", 8099), Hotel).serve_forever, daemon=True).start()
    t.guest(f"printf '[connectivity]\\nenabled=true\\nuri=http://10.0.2.2:8099/look\\nresponse=OK\\ninterval=300\\n' > /tmp/hotel.conf; {SUDO} cp /tmp/hotel.conf /etc/NetworkManager/conf.d/99-hotel.conf; "
            f"{SUDO} nmcli general reload conf; sleep 1; nmcli networking connectivity check; mkdir -p /tmp/fox; "
            "echo 'user_pref(\"browser.aboutwelcome.enabled\", false); user_pref(\"datareporting.policy.dataSubmissionEnabled\", false);' > /tmp/fox/user.js")
    said = until(t, "nmcli networking connectivity check", lambda w: w == "portal")
    t.check(said == "portal", "NetworkManager says: this network wants a sign-in", said)
    messages = until(t, "makoctl list", lambda w: "wants you to sign in" in w)
    t.check("wants you to sign in" in messages and "Open the page" in messages, "a message with a button", messages[-300:])

    def sign_in():
        t.pause(1)
        t.press("Open the page", 9)
        t.pause(3)
        t.shot("hotel")
    t.step("A hotel's Wi-Fi: Mochi notices that it wants a sign-in", "One click opens its page", sign_in)
    t.hook("page:wifi")
    time.sleep(1.5)
    words = t.state()["page_says"]
    t.check("Sign in to this network" in words, "the panel has the same button", words)
    t.shot("hotel-panel")
    t.key("esc", .5)
    t.key("esc", 1)
    t.check(any("Mozilla" in line for line in Hotel.log), "Firefox really opened the hotel's page", Hotel.log[-6:])
    t.guest("curl -s http://10.0.2.2:8099/pay > /dev/null; nmcli networking connectivity check")
    messages = until(t, "nmcli networking connectivity check; makoctl list", lambda w: "wants you to sign in" not in w)
    t.check(messages.startswith("full") and "wants you to sign in" not in messages, "signed in: the message goes away by itself", messages[:200])
    t.close_all()
    tour(t, "open_settings")(t, "privacy")
    t.set("Look for sign-in pages", 1.5)
    say_ = "busctl get-property org.freedesktop.NetworkManager /org/freedesktop/NetworkManager org.freedesktop.NetworkManager ConnectivityCheckEnabled"
    t.check(t.guest(say_) == "b false", "whoever doesn't want that asking can switch it off", t.guest(say_))
    t.set("Look for sign-in pages", 1.5)
    t.check(t.guest(say_) == "b true", "and on", t.guest(say_))
    t.guest(f"{SUDO} rm /etc/NetworkManager/conf.d/99-hotel.conf; {SUDO} nmcli general reload conf")


def vpn(t):
    far = os.path.join(t.work, "ovpn")
    said = subprocess.run(["sudo", "bash", "-s", far], input=OPENVPN, capture_output=True, text=True, timeout=240)
    seen(t, "a server, outside the virtual PC", (said.stdout + said.stderr)[-300:])
    shutil.copy(os.path.join(far, "Office.ovpn"), t.serve)
    t.guest(f"mkdir -p ~/Downloads; curl -s -o ~/Downloads/Office.ovpn {t.share}/Office.ovpn; ls -l ~/Downloads")
    tour(t, "open_settings")(t, "network")

    def add():
        t.set("Choose a file…", 3)
        t.shot("vpn-file")
        seen(t, "the file dialog", [(c["class"], c["title"], c["at"], c["size"]) for c in t.clients()])
        t.type("/", .8)          # it opens the line for typing in GTK's window; what comes in that moment gets lost
        t.type("home/liveuser/Downloads/Office.ovpn", 1)
        t.key("ret", 3)
        t.shot("vpn-login")
        t.type("mochi", .4)
        t.key("tab", .3)
        t.type("sesame open", .5)
        t.key("ret", 2.5)
    t.step("Settings > Network: a VPN from an OpenVPN file", "Mochi asks for the name and password that the provider gave", add)
    kept = t.guest(f"nmcli -g vpn.data connection show Office; {SUDO} nmcli -s -g vpn.secrets connection show Office")
    t.check("username = mochi" in kept and "sesame open" in kept, "NetworkManager has it, with the sign-in", kept[:400])
    t.close_all()
    t.guest("mochi-shell-ctl quick-settings; sleep 1.5")

    def on():
        t.press("VPN", 6)
        t.pause(3)
    t.step("Then one switch in Quick Settings", "", on)
    state = until(t, "nmcli -t -f NAME,TYPE,STATE connection show --active; ping -c 2 -W 2 10.88.0.1 | tail -2", lambda w: "Office:vpn:activated" in w and " 0% packet loss" in w, 30)
    t.check("Office:vpn:activated" in state and " 0% packet loss" in state, "the tunnel stands, and the other end answers", state)
    t.shot("vpn-on")
    seen(t, "both ends", (t.guest("ip route get 10.88.0.1; ip route get 10.0.2.2"), subprocess.run(["tail", "-4", os.path.join(far, "log")], capture_output=True, text=True).stdout))
    t.guest("mochi-shell-ctl quick-settings; nmcli connection down Office; nmcli connection delete Office")


def in_front(t, what, new):
    """What Settings has opened is in front of it, not behind (B65). Hyprland lists its windows as they lie on each other, the last one on top."""
    now = t.clients()
    settings = next((c for c in now if c["class"] == "org.mochi.Settings"), None)
    new = next((c for c in now if new and c["address"] == new["address"]), None) or next((c for c in now if c["title"] and c is not settings), None)
    t.check(new and settings and new["floating"] and now.index(new) > now.index(settings), f"{what} is in front of Settings",
            [(c["class"], c["title"], c["floating"], c["at"], c["size"]) for c in now])


def folders(t):
    say(t, "a PC that shares a folder", f"{SUDO} dnf5 -y install samba 2>&1 | tail -1; mkdir -p /tmp/share; echo 'la la la' > '/tmp/share/Our song.txt'; chmod -R a+rwX /tmp/share; "
        f"printf '[global]\\nmap to guest = Bad User\\n[Music]\\npath = /tmp/share\\nguest ok = yes\\nread only = no\\n' > /tmp/smb.conf; {SUDO} cp /tmp/smb.conf /etc/samba/smb.conf; {SUDO} setenforce 0; {SUDO} systemctl start smb; systemctl is-active smb", 100)
    tour(t, "open_settings")(t, "network")
    before = {c["address"] for c in t.clients()}

    def go():
        t.click(*t.control("Open a shared folder"), .5)
        t.type("\\\\127.0.0.1\\Music", .6)
        t.key("ret", 1)
        t.wait_window(before, 30)
        t.pause(4)
        t.shot("shared-folder-asks")
        ask = next((c for c in t.clients() if not c["title"] and "autilus" in c["class"]), None)
        if ask:                                  # "Connect", at the right end of its title bar
            t.click(ask["at"][0] + ask["size"][0] - 50, ask["at"][1] + 22, 5)
    t.step("A folder of a Windows PC", "Its address as Windows writes it; Files opens it, and asks as whom", go)
    t.shot("shared-folder")
    seen(t, "windows", [c["title"] for c in t.clients()])
    inside = t.guest("gio list smb://127.0.0.1/Music 2>&1; gio cat 'smb://127.0.0.1/Music/Our%20song.txt' 2>&1")
    t.check("Our song.txt" in inside and "la la la" in inside, "it is open: the file in it can be read", inside)
    in_front(t, "Files", None)
    t.close_all()
    before = {c["address"] for c in t.clients()}
    t.guest("systemd-run --user --collect --quiet nautilus --new-window")
    new = t.wait_window(before, 30)
    t.check(new and not new["floating"], "opened any other way, Files is a tile as before", new and (new["title"], new["floating"], new["size"]))


def drawing(t):
    t.close_all()
    t.guest("rm -rf ~/Pictures/Screenshots; mochi-screenshot full; sleep 1.5")
    messages = t.guest("makoctl list")
    t.check("Draw on it" in messages, "the message of a screenshot has a button for drawing", messages[-250:])

    def draw():
        t.press("Draw on it", 4)
        t.shot("draw-open")
        t.move(560, 420)
        t.drag(1100, 640, 1.2, 1)
        t.shot("draw-done")
        t.key("ctrl-s", 2.5)
    t.step("A screenshot, and a click on \"Draw on it\"", "Arrows, text, blurred parts; Ctrl + S saves a second picture", draw)
    files = t.guest("cd ~/Pictures/Screenshots; ls; md5sum * | cut -d' ' -f1 | sort -u | wc -l").split("\n")
    t.check(any(f.endswith("_drawn.png") for f in files) and len(files) == 3 and files[-1] == "2", "the drawing is saved next to the screenshot, which stays as it was", files)
    t.close_all()


def small_things(t):
    got = t.guest("ls /usr/share/hunspell/fa_IR.dic; systemctl --user list-unit-files 'gvfs-gphoto2*' --no-pager --no-legend; ls /usr/share/gvfs/remote-volume-monitors | tr '\\n' ' '; "
                  "readlink /usr/share/polkit-1/actions/org.fedoraproject.FirewallD1.policy; command -v gnome-logs mochi-features")
    home = t.guest("ls ~ | tr '\\n' ' '; xdg-user-dir DOWNLOAD")
    if not os.environ.get("MISSING"):            # made at login, so only by an ISO that has it
        t.check(all(w in home for w in ("Documents", "Downloads", "Music", "Pictures", "Videos")), "the home folder has the usual folders", home)
    t.check("fa_IR.dic" in got and "gphoto2" in got and "gnome-logs" in got, "Persian spelling, cameras and logs are there", got)
    before = {c["address"] for c in t.clients()}
    tour(t, "open_settings")(t, "about")
    t.guest("systemd-run --user --collect --quiet gnome-logs")
    t.wait_window(before | {c["address"] for c in t.clients()}, 30)
    time.sleep(3)
    t.shot("logs")
    t.close_all()


PARTS = (("Privacy", privacy), ("Updates", updates), ("A hotel's Wi-Fi", hotel), ("OpenVPN", vpn), ("Shared folders", folders), ("Drawing on a screenshot", drawing), ("Small things", small_things))


def scene(t):
    t.close_all()
    missing = t.guest(f"rpm -q --qf '' {NEEDS} | grep 'not installed' | cut -d' ' -f2 | tr '\\n' ' '")
    os.environ["MISSING"] = missing
    if missing:
        say(t, "an older ISO: not in it yet", f"{SUDO} dnf5 -y install {missing} 2>&1 | tail -2; {SUDO} systemctl reload NetworkManager; "
            f"{SUDO} ln -sf org.fedoraproject.FirewallD1.desktop.policy.choice /usr/share/polkit-1/actions/org.fedoraproject.FirewallD1.policy; {SUDO} systemctl restart polkit", 100)
    for name, fn in chosen(PARTS):
        part(t, name, fn)
    said = t.guest("journalctl --user -b -u mochi-shell --no-pager -o cat | grep -E 'Traceback|Error|CRITICAL|Gtk-WARNING|mochi-shell: ' | sort | uniq -c | tail -12")
    t.check(not said, "nothing in the desktop's log", said)
    seen(t, "Settings' own log", t.guest("journalctl --user -b --no-pager -o cat | grep -A6 'Traceback' | tail -20"))
    with open(os.path.join(t.out, "care.json"), "w") as fh:
        json.dump({"missing": missing}, fh)
