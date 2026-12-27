"""Phase 6, second half: a phone on a cable. QEMU has a pretend one that speaks MTP, as Android phones do. For the internet of a phone the virtual PC plays
the phone itself, with the parts of the kernel that Android uses. (Nobody has a pretend iPhone: that needs a real one.)"""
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


# A phone with USB tethering is a Linux that plays a network card, and hands out addresses. So this does what Android does, with the same parts of the
# kernel, on a USB port that has no wire (dummy_hcd). The phone lives in a network of its own.
TETHER = """set -e
modprobe -a dummy_hcd libcomposite usb_f_ncm
mountpoint -q /sys/kernel/config || mount -t configfs none /sys/kernel/config
mkdir -p /sys/kernel/config/usb_gadget/phone; cd /sys/kernel/config/usb_gadget/phone
echo 0x04e8 > idVendor; echo 0x6864 > idProduct; echo 0x0200 > bcdUSB
mkdir -p strings/0x409 configs/c.1 functions/ncm.phone0
echo Samsung > strings/0x409/manufacturer; echo 'Galaxy S21 FE' > strings/0x409/product; echo R5CTMOCHI > strings/0x409/serialnumber
ln -sf /sys/kernel/config/usb_gadget/phone/functions/ncm.phone0 configs/c.1/
ls /sys/class/udc | head -1 > UDC
sleep .5
card=$(cat functions/ncm.phone0/ifname)
ip netns add phone; ip link set $card netns phone
in='ip netns exec phone'
$in ip address add 192.168.42.129/24 dev $card; $in ip link set lo up; $in ip link set $card up
$in dnsmasq --interface=$card --bind-interfaces --port=0 --user=root --dhcp-range=192.168.42.10,192.168.42.99,1h --dhcp-option=3,192.168.42.129 --dhcp-option=6,192.168.42.129 --pid-file=/run/phone-dhcp.pid --dhcp-leasefile=/run/phone.leases
mkdir -p /run/phone; echo from the phone > /run/phone/hello
systemd-run --quiet --collect --unit=phone-web --property=NetworkNamespacePath=/run/netns/phone python3 -m http.server 80 --bind 192.168.42.129 --directory /run/phone
echo plugged in as $card"""


def internet(t):
    tour(t, "open_settings")(t, "bluetooth")
    t.guest("cat > /tmp/tether.sh <<'SH'\n" + TETHER + "\nSH")
    said = {}

    def come():
        said["plug"] = t.guest(f"{SUDO} bash /tmp/tether.sh 2>&1 | tail -5", 60)
        until(t, "ip -4 -br address", lambda w: "192.168.42." in w, 40)
        t.pause(3)
    t.step("Its internet", "USB tethering: nothing to set up", come)
    wire = t.guest("nmcli -t -f DEVICE,TYPE,STATE,CONNECTION device; ip -4 -br address")
    name = next((w.split()[0] for w in wire.splitlines() if "192.168.42." in w), "")
    t.check(name, "connected by itself", (wire, said, "" if name else t.guest("sudo dmesg | tail -15; ls /sys/class/net")))
    if not name:
        return
    seen(t, "its driver", t.guest(f"basename $(readlink /sys/class/net/{name}/device/driver); lsusb | grep -i 04e8"))
    out = t.guest(f"curl -s -m 10 --interface {name} http://192.168.42.129/hello; ip route show default")
    t.check("from the phone" in out and f"via 192.168.42.129 dev {name}" in out, "and it is a way out: the phone answers, and is a gateway", out)
    s = says(t)
    t.shot("tethering")
    t.check("Connected" in s["says"] and any("(USB tethering)" in w for w in s["says"]), "Settings shows it, by itself", s["says"][-8:])
    t.close_all()
    t.guest("mochi-shell-ctl quick-settings")
    time.sleep(1.5)
    t.shot("quick-settings")
    t.guest("mochi-shell-ctl quick-settings")
    tour(t, "open_settings")(t, "bluetooth")
    t.guest(f"echo | {SUDO} tee /sys/kernel/config/usb_gadget/phone/UDC")
    until(t, "true", lambda _w: not any("(USB tethering)" in w for w in says(t)["says"]), 15)
    t.check(not any("(USB tethering)" in w for w in says(t)["says"]), "taken out: it is gone from the page", says(t)["says"][-4:])
    t.guest(f"{SUDO} systemctl stop phone-web; {SUDO} pkill -F /run/phone-dhcp.pid; {SUDO} ip netns delete phone")


PARTS = (("Files", files), ("Internet", internet))


def scene(t):
    t.close_all()
    for name, fn in chosen(PARTS):
        part(t, name, fn)
