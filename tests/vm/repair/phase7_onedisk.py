"""Phase 7: a PC with one disk, and Windows has all of it. Somebody wants Mochi beside it, and keeps every photo.

  The choice     what has the installer chosen by itself, and what does it say?
  Making room    Windows' part of the disk is made smaller, in the installer
  Untouched      every file of Windows is still there, byte by byte, and its file system is in order
  The menu       both can be started, and the photos can be opened from Mochi"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from phase0 import part, say, seen  # noqa: E402
from phase6_nvidia import again, root  # noqa: E402
from phase7_neighbour import MAKE, files  # noqa: E402

INSTALLED = UEFI = True
KEEP = 24                       # GB for Windows afterwards, of 53.7
KNOWN = {}
SUMS = r"""set -e
case "$1" in
    *.qcow2) dev=/dev/nbd0; modprobe nbd max_part=16; qemu-nbd -r -c $dev "$1"; trap 'umount "$2" 2> /dev/null || true; qemu-nbd -d $dev > /dev/null' EXIT; sleep 2; partprobe $dev 2> /dev/null || true; sleep 1 ;;
    *) dev=$(losetup -rfP --show "$1"); trap 'umount "$2" 2> /dev/null || true; losetup -d $dev' EXIT ;;
esac
for p in 1 3 4; do
    if [ $p = 1 ]; then mount -o ro ${dev}p1 "$2"; else ntfsfix -n ${dev}p$p > /tmp/fix$p.txt 2>&1 && echo "in order: $p" || { echo "NOT in order: $p"; tail -3 /tmp/fix$p.txt; }; mount -t ntfs-3g -o ro ${dev}p$p "$2"; fi
    (cd "$2"; [ $p = 1 ] && cd EFI/Microsoft; find . -type f ! -path './System Volume*' -print0 | sort -z | xargs -0 sha256sum | sed "s/^/$p /")
    umount "$2"
done
sfdisk -d $dev | grep -E 'name=|type=' | sed "s#$dev##; s/^/table /"
"""


def look_into(raw, folder):
    said = subprocess.run(["sudo", "bash", "-c", SUMS, "sums", raw, folder], capture_output=True, text=True, check=False)
    print(said.stdout, said.stderr, flush=True)
    return {tuple(ln.split(None, 1))[1].split(None, 1)[1] + " on " + ln[0]: ln.split()[1] for ln in said.stdout.splitlines() if ln[:2] in ("1 ", "3 ", "4 ")}, said.stdout


def OWN_DISK(path):
    folder = os.path.dirname(path)
    raw, mount = os.path.join(folder, "one-disk.img"), os.path.join(folder, "mnt-windows")
    make = MAKE.replace("truncate -s 6G", "truncate -s 60G").replace("-n 3:0:+3G -t", "-n 3:0:+50G -t")
    subprocess.run(["sudo", "bash", "-c", make, "make", raw, mount], check=True)
    subprocess.run(["sudo", "chown", str(os.getuid()), raw], check=True)
    KNOWN["files"], _ = look_into(raw, mount)
    subprocess.run(["qemu-img", "convert", "-O", "qcow2", raw, path], check=True)
    os.unlink(raw)
    KNOWN["disk"] = path


def lines(text):
    """[(kind, name, state, x, y, w, h)]"""
    out = []
    for ln in text.splitlines():
        bits = [b.strip() for b in ln.split("|")]
        if len(bits) >= 4 and " " in bits[3] and "," in bits[3]:
            (x, y), (w, h) = bits[3].split()[0].split(","), bits[3].split()[1].split("x")
            out.append((bits[0], bits[1], bits[2], int(x), int(y), int(w), int(h)))
    return out


def CHOOSE(t, use, text):
    low = text.casefold()
    agree = next((ln for ln in lines(text) if ln[0] == "check box" and "partitions will be modified" in ln[1]), None)
    if agree:                                    # the last page, before anything is written
        t.shot("the-last-page")
        KNOWN["last page"] = text
        KNOWN["asked"] = "button | Install | off" in text
        win = next(c for c in t.clients() if c["class"] in ("liveinst", "firefox", "org.mozilla.firefox") or "nstall" in c["title"])
        t.click(win["at"][0] + agree[3] + agree[5] // 2, win["at"][1] + agree[4] + agree[6] // 2, 1.5)
        return use("list", "firefox")
    if "how would you like to install" not in low or KNOWN.get("room"):
        return None
    t.shot("the-choice")
    chosen = [n for kind, n, state, *_ in lines(text) if kind == "radio button" and "checked" in state]
    KNOWN["chosen"] = chosen
    print("chosen by itself:", chosen, flush=True)
    if not chosen or "Share disk" not in chosen[0]:
        return None
    pages = []
    t.step("One disk, and Windows has all of it", "The installer keeps it, and asks how much smaller it may become", lambda: pages.append(make_room(t, use)), fast=2)
    return pages[0] if pages else None


def make_room(t, use):
    print("->", use("press", "firefox", "Next"), flush=True)
    time.sleep(8)
    page = use("list", "firefox")
    print("--- making room\n" + page[:7000], flush=True)
    t.shot("make-room")
    win = next(c for c in t.clients() if c["class"] in ("liveinst", "firefox", "org.mozilla.firefox") or "nstall" in c["title"])
    at = lambda ln: (win["at"][0] + ln[3] + ln[5] // 2, win["at"][1] + ln[4] + ln[6] // 2)
    # What is in the table isn't told to a screen reader; its lines are 37 pixels high: head, disk, and four parts. Before the bin there is the button that makes smaller.
    table = next((ln for ln in lines(page) if ln[0] == "table"), None)
    if not table:
        return None
    KNOWN["table"] = table
    t.click(win["at"][0] + table[3] + table[5] - 72, win["at"][1] + table[4] + table[6] - 37 - 19, 2)
    page = use("list", "firefox")
    print("--- how small?\n" + page[:7000], flush=True)
    t.shot("how-small")
    fields = [ln for ln in lines(page) if ln[0] in ("entry", "text", "spin button")]
    if not fields:
        raise RuntimeError("the installer doesn't let anybody make Windows smaller")
    t.click(*at(fields[-1]), 1)
    inside = [ln for ln in lines(use("list", "firefox")) if "focus" in ln[2]]
    print("the keyboard is in", inside, flush=True)
    KNOWN["typed"] = any(ln[0] == fields[-1][0] for ln in inside)
    if KNOWN["typed"]:
        t.key("ctrl-a", .3)
        t.type(str(KEEP), .5)
        t.key("tab", 1)
    else:                                        # the page doesn't let the keyboard into the field: with the mouse, then. The line begins at the window's edge.
        knob, box = next(ln for ln in lines(page) if ln[0] == "slider"), next(ln for ln in lines(page) if ln[0] == "dialog")
        x, y = at(knob)
        left = win["at"][0] + box[3] + 24
        t.move(x, y)
        t.drag(left + (x - left) * KEEP / 53.7, y, 1.2, 1)
    t.shot("how-small-typed")
    print("->", use("press", "firefox", "Resize"), flush=True)
    time.sleep(2)
    page = use("list", "firefox")
    print("--- afterwards\n" + page[:7000], flush=True)
    t.shot("room-made")
    KNOWN["room"] = page
    button = [ln for ln in lines(page) if ln[0] == "button" and ln[1] == "Reclaim space"]
    KNOWN["ready"] = "off" not in button[-1][2]
    t.click(*at(button[-1]), 8)
    page = use("list", "firefox")
    print("--- and on\n" + page[:4000], flush=True)
    t.shot("after-making-room")
    return page


def AFTER_INSTALL(t):
    folder = os.path.dirname(KNOWN["disk"])
    now, said = look_into(KNOWN["disk"], os.path.join(folder, "mnt-windows"))
    if not now:                                  # no nbd in this kernel: a copy that such a file can be read from
        raw = os.path.join(folder, "after.img")
        subprocess.run(["qemu-img", "convert", "-O", "raw", KNOWN["disk"], raw], check=True)
        now, said = look_into(raw, os.path.join(folder, "mnt-windows"))
        os.unlink(raw)
    t.check(bool(KNOWN.get("chosen")) and "Share disk" in KNOWN["chosen"][0], "the installer sees Windows, and keeps it if nobody says otherwise", KNOWN.get("chosen"))
    seen(t, "the size could be typed", KNOWN.get("typed"))
    t.check(bool(KNOWN.get("ready")), "Windows' part of the disk can be made smaller in the installer", f"53.7 GB before, {KEEP} GB now")
    t.check(KNOWN.get("asked") and "Resizing the following partitions from Windows: vda3" in KNOWN.get("last page", ""),
            "before anything is written it says what will become of Windows, and wants a tick for it", KNOWN.get("last page", "")[-400:])
    before = KNOWN["files"]
    gone = [f for f, code in before.items() if now.get(f) != code]
    t.check(len(before) > 5 and not gone, "every file of Windows is the same as before, byte by byte", gone or f"{len(before)} files")
    t.check(said.count("in order: ") == 2 and "NOT" not in said, "and its file systems are in order")


def scene(t):
    t.starts, t.share_port = 1, type(t).share.rsplit(":", 1)[1]
    t.close_all()
    say(t, "disks", "lsblk -f; lsblk -o NAME,SIZE,FSUSE%,PARTLABEL; efibootmgr 2>/dev/null")

    def menu(t):
        found = root(t, "grep -iE '^ *menuentry' /boot/grub2/grub.cfg")
        t.check("windows" in found.lower(), "Windows is in the boot menu", found)

        def go():
            t.guest("(sleep 1; systemctl reboot) > /dev/null 2>&1 &")
            time.sleep(3)
            t.check(again(t, keys=("down", "down", "up", "up", "ret")), "both are there, and Mochi starts")
        t.step("Both can be started", "The boot menu of the installed PC", go, fast=4)
    part(t, "The boot menu", menu)
    t.step("The files of Windows", "A click in Files; the owner's password, once", lambda: part(t, "The files", files), fast=3)
