"""Phase 7: a PC with one disk, and Windows has all of it. Somebody wants Mochi beside it, and keeps every photo.

  The choice     what does the installer offer, and what has it chosen by itself?
  Making room    Windows is made smaller
  Untouched      every file of Windows is still there, byte by byte
  The menu       both can be started"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from phase7_neighbour import MAKE  # noqa: E402

INSTALLED = UEFI = True
EXPLORE = True


def OWN_DISK(path):
    folder = os.path.dirname(path)
    raw = os.path.join(folder, "one-disk.img")
    make = MAKE.replace("truncate -s 6G", "truncate -s 60G").replace("-n 3:0:+3G -t", "-n 3:0:+50G -t")
    subprocess.run(["sudo", "bash", "-c", make, "make", raw, os.path.join(folder, "mnt-windows")], check=True)
    subprocess.run(["sudo", "chown", str(os.getuid()), raw], check=True)
    subprocess.run(["qemu-img", "convert", "-O", "qcow2", raw, path], check=True)
    os.unlink(raw)


def CHOOSE(t, use, text):
    low = text.casefold()
    if "how would you like to install" not in low:
        return None
    t.shot("the-choice")
    print("--- the choice\n" + text, flush=True)
    for line in text.splitlines():
        kind, name = [x.strip() for x in line.split("|")[:2]] if "|" in line else ("", "")
        if kind == "radio button":
            print("->", use("press", "firefox", name), flush=True)
            time.sleep(3)
            print(f"--- {name}\n" + use("list", "firefox"), flush=True)
            t.shot("choice-" + "".join(c if c.isalnum() else "-" for c in name.lower())[:40])
    now = use("list", "firefox")
    for name in ("Reclaim", "Reclaim space", "Reclaim additional space"):
        if f"button | {name}".casefold() in now.casefold():
            print("->", use("press", "firefox", name), flush=True)
            time.sleep(4)
            print(f"--- {name}\n" + use("list", "firefox"), flush=True)
            t.shot("reclaim")
            break
    raise SystemExit("explored")


def scene(t):
    pass
