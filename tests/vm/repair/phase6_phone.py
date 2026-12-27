"""Phase 6, second half: a phone on a cable. QEMU has a pretend one that speaks MTP, as Android phones do, and a pretend network card of the kind that
a phone becomes with USB tethering. (Nobody has a pretend iPhone: that needs a real one.)"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../laptop"))
from host import SUDO  # noqa: E402
from phase0 import part, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase5_truth import chosen  # noqa: E402
from phase6_care import until  # noqa: E402


def plug(t, **what):
    t.vm.q.cmd("device_add", bus="xhci.0", **what)


def says(t):
    return t.settings_say("look:")


def files(t):
    phone = os.path.join(t.work, "phone")
    os.makedirs(os.path.join(phone, "DCIM"))
    with open(os.path.join(phone, "DCIM", "IMG_0001.jpg"), "wb") as f:
        photo = os.urandom(3_000_000)
        f.write(photo)
    tour(t, "open_settings")(t, "bluetooth")
    s = says(t)
    t.check(any("Plug it in, unlock it" in w for w in s["says"]) and "Open Mochi Share" in s["names"], "without a phone: how it goes, and Mochi Share", s["says"])
    t.shot("no-phone")

    def come():
        plug(t, driver="usb-mtp", id="phone", rootdir=phone, readonly=False)
        until(t, "true", lambda _w: any(n.startswith("The files of") for n in says(t)["names"]), 25)
        t.pause(2)
    t.step("A phone on the cable", "Settings sees it at once", come)
    s = says(t)
    names = [n for n in s["names"] if n.startswith("The files of")]
    t.shot("phone")
    t.check(names and any("on a cable" in w for w in s["says"]), "the page changes by itself when the phone is plugged in", s["says"])
    before = {c["address"] for c in t.clients()}

    def open_it():
        t.set(names[0], 1)
        t.wait_window(before, 30)
        t.pause(3)
    t.step("Its files", "One click opens them in Files", open_it)
    t.shot("phone-files")
    place = t.guest("gio mount -l | grep -o 'mtp://[^ ]*' | head -1")
    said = until(t, f"gio list -a standard::display-name '{place}'; for f in $(gio list '{place}'); do echo \"$f: $(gio list \"{place}$f\" | tr '\\n' ' ')\"; done", lambda w: "DCIM" in w or "IMG" in w, 20)
    seen(t, "what is on it", said)
    store = t.guest(f"gio list '{place}' | head -1")
    inside = f"{place}{store}/" if "DCIM" not in store else place
    t.guest(f"rm -rf ~/Phone; mkdir ~/Phone; gio copy \"{inside}DCIM/IMG_0001.jpg\" ~/Phone/ 2>&1; echo 'from the PC' > ~/Phone/note.txt; gio copy ~/Phone/note.txt \"{inside}DCIM/note.txt\" 2>&1", 60)
    size = t.guest("stat -c %s ~/Phone/IMG_0001.jpg")
    t.check(size == str(len(photo)), "a photo comes over, whole", size)
    note = os.path.join(phone, "DCIM", "note.txt")
    t.check(os.path.exists(note) and open(note).read() == "from the PC\n", "and a file from the PC lands on the phone", os.listdir(os.path.join(phone, "DCIM")))
    t.close_all()
    tour(t, "open_settings")(t, "bluetooth")
    t.vm.q.cmd("device_del", id="phone")
    until(t, "true", lambda _w: not any(n.startswith("The files of") for n in says(t)["names"]), 20)
    t.check(not any(n.startswith("The files of") for n in says(t)["names"]), "taken out: it is gone from the page", says(t)["says"])


def internet(t):
    # Two drivers want QEMU's pretended one: it has the number of a toy from 2004, for which there is one of its own. Phones only get the right one.
    t.guest(f"echo 'blacklist cdc_subset' | {SUDO} tee /etc/modprobe.d/pretended.conf")
    tour(t, "open_settings")(t, "bluetooth")

    def come():
        t.vm.q.cmd("netdev_add", type="user", id="tether", net="192.168.42.0/24")
        plug(t, driver="usb-net", id="tether", netdev="tether")
        until(t, "ip -4 -br address", lambda w: "192.168.42." in w, 40)
        t.pause(3)
    t.step("Its internet", "USB tethering: nothing to set up", come)
    wire = t.guest("nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device; ip -4 -br address")
    name = next((w.split()[0] for w in wire.splitlines() if "192.168.42." in w), "")
    t.check(name, "connected by itself", wire)
    out = t.guest(f"curl -s -m 10 --interface {name} http://fedoraproject.org/static/hotspot.txt")
    t.check(out == "OK", "the internet comes through the phone", out)
    s = says(t)
    t.shot("tethering")
    seen(t, "its driver", t.guest(f"readlink /sys/class/net/{name}/device/driver"))
    t.check("Connected" in s["says"] and "Phone or USB network adapter" in s["says"], "Settings shows it, by itself", s["says"][-8:])
    t.close_all()
    t.guest("mochi-shell-ctl quick-settings")
    time.sleep(1.5)
    t.shot("quick-settings")
    t.guest("mochi-shell-ctl quick-settings")
    tour(t, "open_settings")(t, "bluetooth")
    t.vm.q.cmd("device_del", id="tether")
    until(t, "true", lambda _w: "Phone or USB network adapter" not in says(t)["says"], 15)
    t.check("Phone or USB network adapter" not in says(t)["says"], "taken out: it is gone from the page", says(t)["says"][-4:])


PARTS = (("Files", files), ("Internet", internet))


def scene(t):
    t.close_all()
    for name, fn in chosen(PARTS):
        part(t, name, fn)
