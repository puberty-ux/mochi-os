"""Phase 7: Mochi is installed on a PC with UEFI, next to a disk with Windows. That disk is the first one, as on most PCs, and nothing on it may change.

  Windows is pretended: its partitions, its boot loader's files and somebody's photos are there, but nothing that runs.
  The choice     the installer has to be told which disk; what does it take by itself?
  Untouched      after the installation the disk of Windows is compared with a copy from before, byte by byte
  The menu       Windows is in the boot menu, so that both can be started
  The files      its disks are in Files; a click opens them, for reading and writing"""
import hashlib
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from phase0 import part, say, seen  # noqa: E402
from phase6_care import until  # noqa: E402
from phase6_nvidia import again, password, root  # noqa: E402

INSTALLED = UEFI = True
DISK = {}
SPOTS = {"Windows": (88, 365), "Data": (74, 403)}          # in the side of Files, should the accessibility tree not say it
MAKE = r"""set -e
truncate -s 6G "$1"
sgdisk -Z "$1" > /dev/null 2>&1 || true
sgdisk -n 1:0:+260M -t 1:ef00 -c 1:"EFI system partition" -n 2:0:+16M -t 2:0c01 -c 2:"Microsoft reserved partition" -n 3:0:+3G -t 3:0700 -c 3:"Basic data partition" -n 4:0:0 -t 4:0700 -c 4:"Basic data partition" "$1" > /dev/null
dev=$(losetup -fP --show "$1"); trap 'umount "$2" 2> /dev/null || true; losetup -d $dev' EXIT
mkfs.vfat -F 32 -n SYSTEM ${dev}p1 > /dev/null; mkfs.ntfs -Q -L Windows ${dev}p3 > /dev/null; mkfs.ntfs -Q -L Data ${dev}p4 > /dev/null
mkdir -p "$2"
mount ${dev}p1 "$2"; mkdir -p "$2/EFI/Microsoft/Boot" "$2/EFI/Boot"; head -c 1500000 /dev/urandom > "$2/EFI/Microsoft/Boot/bootmgfw.efi"; cp "$2/EFI/Microsoft/Boot/bootmgfw.efi" "$2/EFI/Boot/bootx64.efi"
head -c 60000 /dev/urandom > "$2/EFI/Microsoft/Boot/BCD"; umount "$2"
mount -t ntfs-3g ${dev}p3 "$2"; mkdir -p "$2/Windows/System32" "$2/Users/Owner/Pictures" "$2/Program Files"; head -c 900000 /dev/urandom > "$2/Windows/System32/winload.efi"
echo 'my photos' > "$2/Users/Owner/Pictures/list.txt"; head -c 40000000 /dev/urandom > "$2/Users/Owner/Pictures/holiday.raw"; umount "$2"
mount -t ntfs-3g ${dev}p4 "$2"; echo 'years of work' > "$2/work.txt"; head -c 200000000 /dev/urandom > "$2/archive.bin"; umount "$2"
sync
"""


def summed(path):
    out = hashlib.sha256()
    with open(path, "rb") as fh:
        while piece := fh.read(1 << 22):
            out.update(piece)
    return out.hexdigest()


def NEIGHBOUR(folder):
    path = os.path.join(folder, "windows.img")
    subprocess.run(["sudo", "bash", "-c", MAKE, "make", path, os.path.join(folder, "mnt-windows")], check=True)
    subprocess.run(["sudo", "chown", str(os.getuid()), path], check=True)
    DISK.update(path=path, sum=summed(path))
    print("the disk of Windows:", DISK, flush=True)
    return path


def CHOOSE(t, use, text):
    """Like a person who reads: where it asks for the disk, the empty one is taken, and only that."""
    low = text.casefold()
    if "destination" not in low and "disk" not in low:
        return None
    if "no disks selected" not in low:
        return None
    if "page" not in DISK:
        DISK["page"] = text
        t.shot("which-disk")
    for words in ("Change destination", "Change", "Select disk", "Destination"):
        if f"button | {words}".casefold() in low:
            print("->", use("press", "firefox", words), flush=True)
            time.sleep(2)
            inside = use("list", "firefox")
            print("--- the disks\n" + inside[:3500], flush=True)
            t.shot("the-disks")
            # The small box in front of the empty disk (the line around it has the same name): with the mouse, as a person does it.
            box = next((ln for ln in inside.splitlines() if ln.startswith("check box") and "32.2 GB" in ln and "Windows" not in ln), "")
            t.warned = "Currently installed: Windows" in inside
            if box:
                at, size = box.split("|")[3].split()
                (x, y), (w, h) = (at.split(",")), (size.split("x"))
                win = next(c for c in t.clients() if c["class"] in ("liveinst", "firefox", "org.mozilla.firefox") or "nstall" in c["title"])
                t.click(win["at"][0] + int(x) + int(w) // 2, win["at"][1] + int(y) + int(h) // 2, 1)
            time.sleep(1)
            t.shot("the-disks-chosen")
            after = use("list", "firefox")
            for button in ("Select", "Done", "Apply", "OK", "Save"):
                if f"button | {button} |".casefold() in after.casefold():
                    print("->", use("press", "firefox", button), flush=True)
                    time.sleep(2)
                    break
            after = use("list", "firefox")
            print("--- afterwards\n" + after[:3500], flush=True)
            return after
    return None


def AFTER_INSTALL(t):
    now = summed(DISK["path"])
    t.check(now == DISK["sum"], "the disk of Windows is the same as before, byte by byte", now[:16] + " " + DISK["sum"][:16])
    t.check("no disks selected" in DISK.get("page", "").casefold(), "the installer takes no disk by itself: it asks", DISK.get("page", "nothing")[:200])
    t.check(getattr(t, "warned", False), "and it says which one has Windows")


def files(t):
    before = {c["address"] for c in t.clients()}
    t.guest("systemd-run --user --collect --quiet nautilus --new-window; sleep 4")
    t.wait_window(before, 20)
    t.shot("files-disks")
    shutil.copy(os.path.join(HERE, "..", "a11y.py"), t.serve)
    t.guest(f"curl -s -o /tmp/a11y.py {t.share}/a11y.py; gsettings set org.gnome.desktop.interface toolkit-accessibility true")
    asked = []
    for name in ("Windows", "Data"):
        spot = t.guest(f"python3 /tmp/a11y.py where nautilus {name}", 40).split()
        win = next(c for c in t.clients() if "autilus" in c["class"])
        print(name, spot, win["at"], flush=True)
        t.click(*((win["at"][0] + int(spot[0]), win["at"][1] + int(spot[1])) if len(spot) >= 2 and spot[0].lstrip("-").isdigit() else SPOTS[name]), 3)
        if "yes" not in t.guest(f"mountpoint -q /run/media/$USER/{name} && echo yes"):
            asked.append(name)
            password(t)                      # like every disk that is built in: the owner's password, once
        until(t, f"mountpoint -q /run/media/$USER/{name} && echo yes; sleep 1", lambda s: "yes" in s, 15)
        t.shot("files-" + name)
    said = t.guest("cat /run/media/$USER/Windows/Users/Owner/Pictures/list.txt; echo 'from Mochi' > /run/media/$USER/Data/hello.txt; cat /run/media/$USER/Data/hello.txt /run/media/$USER/Data/work.txt", 60)
    t.check("my photos" in said and "from Mochi" in said and "years of work" in said, "the files on it can be read and written from Mochi, with a click in Files", said)
    seen(t, "the password was asked for", asked)
    t.close_all()                            # as long as Files shows such a folder, it is busy
    t.guest("pkill nautilus; sleep 2")
    said = t.guest("for l in Windows Data; do udisksctl unmount -b $(lsblk -nrpo NAME,LABEL | awk -v l=$l '$2==l{print $1}') 2>&1; done", 60)
    t.check(said.count("Unmounted") == 2, "and put away again", said)


def scene(t):
    t.starts, t.share_port = 1, type(t).share.rsplit(":", 1)[1]
    t.close_all()
    say(t, "disks", "lsblk -f; cat /proc/cmdline; [ -d /sys/firmware/efi ] && echo UEFI; efibootmgr 2>/dev/null")
    t.check("yes" in t.guest("[ -d /sys/firmware/efi ] && echo yes"), "it was started by UEFI")

    def menu(t):
        found = root(t, "grep -iE '^ *menuentry' /boot/grub2/grub.cfg; ls /boot/loader/entries")
        t.check("windows" in found.lower(), "Windows is in the boot menu", found)
        t.guest("(sleep 1; systemctl reboot) > /dev/null 2>&1 &")
        time.sleep(3)
        t.check(again(t, keys=("down", "up", "ret")), "both are there, and Mochi starts")

    part(t, "The boot menu", menu)
    part(t, "The files", files)
