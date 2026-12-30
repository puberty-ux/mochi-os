"""The audit after Phase 7: NVIDIA's own driver and Secure Boot, with everything real except the card (the pretend GTX 1050 Ti of phase6_nvidia).

  Switched off     Secure Boot is off, the driver is installed. It is signed all the same
  Switched on      somebody switches Secure Boot on: the kernel refuses the driver, and Settings knows why
  Asked twice      the key is asked for, and once more before the restart: only the last number counts
  The blue screen  the firmware's own screen, with that number
  It starts        the kernel takes the driver now, and only misses the card. Asking again would change nothing, and says so
  Unsigned         a driver that an older Mochi built without a key: it is built anew, signed, and works at once, because the key is known"""
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from audit_live import root  # noqa: E402
from phase0 import part, pixels, say, seen  # noqa: E402
from phase6_nvidia import CARD, NOW, graphics, reboot, watch  # noqa: E402

INSTALLED, FIRMWARE = True, "uefi"
KO = "/lib/modules/$(uname -r)/extra/nvidia-580xx/nvidia.ko.xz"
LOAD = "modprobe -r nvidia 2>/dev/null; dmesg -C; modprobe nvidia 2>&1 | tail -2; dmesg | grep -iE 'nvidia|key was rejected|unsigned|lockdown' | tail -4"


def pretend(t):
    root(t, "cat > /usr/local/bin/pretend-card <<'CARD'\n" + CARD + "CARD\nchmod +x /usr/local/bin/pretend-card\n"
         "printf '[Unit]\\nDescription=A pretend graphics card\\nBefore=greetd.service\\n[Service]\\nType=oneshot\\nExecStart=/bin/bash /usr/local/bin/pretend-card\\n[Install]\\nWantedBy=multi-user.target\\n' > /etc/systemd/system/pretend-card.service\n"
         "restorecon /etc/systemd/system/pretend-card.service /usr/local/bin/pretend-card; systemctl daemon-reload; systemctl enable --now pretend-card")


def driver(t, *words, seconds=1800):
    """mochi-drivers in the background, as Settings starts it. What it says at the end."""
    root(t, f"mochi-drivers {' '.join(words)} --background")
    now, story = watch(t, seconds)
    seen(t, f"mochi-drivers {words[0]}", [s for s, _part in story])
    if now.get("error"):
        print(t.guest("tail -40 /var/log/mochi-drivers.log"), flush=True)
    return now


def switched_off(t):
    pretend(t)
    said = t.guest("mokutil --sb-state")
    t.check("disabled" in said or "doesn't support" in said, "Secure Boot is off", said)
    say(t, "plan", "mochi-drivers detect; mochi-drivers plan")
    now = driver(t, "install")
    t.check(now.get("done") and not now.get("error") and now.get("restart") and not now.get("mok"), "NVIDIA's driver is installed; nobody speaks of a blue screen", now)
    signer = root(t, f"modinfo -F signer {KO}; modinfo -F version {KO}; mochi-drivers --signed $(uname -r) && echo ours")
    t.check(signer.endswith("ours"), "and it is signed with this PC's own key, although nobody asks for that today", signer)
    t.check(reboot(t), "it starts again")
    said = root(t, LOAD)
    t.check("No NVIDIA GPU found" in said, "without Secure Boot the kernel takes the driver, and misses the card", said)


def off(t):
    root(t, "systemd-run --quiet --on-active=1 systemctl poweroff")
    for _ in range(90):
        if t.vm.proc.poll() is not None:
            return
        time.sleep(1)
    raise RuntimeError("the PC doesn't switch off")


def switched_on(t):
    off(t)
    t.other_firmware("secure")
    t.check(t.log_in(), "with Secure Boot switched on, the PC still starts")
    t.helper()
    t.close_all()
    t.check("SecureBoot enabled" in t.guest("mokutil --sb-state"), "Secure Boot is on now")
    said = root(t, LOAD)
    t.check("rejected" in said.lower() or "not permitted" in said.lower(), "the kernel refuses the driver: it doesn't know who signed it", said)
    s = graphics(t)
    t.shot("refused")
    t.check(any("Secure Boot doesn't let" in w for w in s["says"]), "Settings knows why", [w for w in s["says"] if "NVIDIA" in w or "Secure" in w])
    t.close_all()


def asked_twice(t):
    so_far = t.guest("wc -l < /var/log/mochi-drivers.log")              # the installation's own story, with its "akmods", is in there
    first = driver(t, "trust")
    second = driver(t, "trust")
    t.check(first.get("mok") and second.get("mok") and first["mok"] != second["mok"], "asked twice before the restart: two numbers", (first.get("mok"), second.get("mok")))
    log = t.guest(f"tail -n +{int(so_far) + 1} /var/log/mochi-drivers.log")
    t.check(log.count("mokutil --import") == 2 and "akmods --force" not in log and "Build the driver once more" not in log, "nothing had to be built for it", log[-300:])
    seen(t, "what waits for the restart", root(t, "mokutil --list-new 2>&1 | grep -E 'Subject:|SHA1' | head -3"))
    t.number = second["mok"]


def is_blue(t):
    _w, _h, px = pixels(t)
    some = [px[i:i + 3] for i in range(0, len(px) - 3, 3 * 991)]
    return sum(c[2] > 100 and c[0] < 90 and c[1] < 90 for c in some) > len(some) * .5


def blue_screen(t):
    root(t, "systemd-run --quiet --on-active=1 systemctl reboot")
    end, blue = time.time() + 90, False
    while time.time() < end and not blue:                # it waits ten seconds for a key, then the PC starts as if nothing had been asked
        time.sleep(.4)
        blue = is_blue(t)
    t.shot("mok-1-press-any-key")
    t.check(blue, "a blue screen comes at the start")
    for n, (what, keys) in enumerate((("menu", ("ret",)), ("enroll", ("down", "ret")), ("continue", ("down", "ret")), ("yes", ("down", "ret")))):
        for k in keys:
            t.key(k, .8)
        t.shot(f"mok-{n + 2}-after-{what}")
    t.type(t.number, .8)
    t.shot("mok-6-number")
    t.key("ret", 1.5)
    t.shot("mok-7-done")
    t.key("ret", 1)                                      # "Reboot"
    t.check(t.log_in(), "after it, the PC starts")
    t.helper()
    t.close_all()
    said = root(t, "mokutil --test-key /etc/pki/akmods/certs/public_key.der; mokutil --list-enrolled | grep -c 'Subject:'")
    t.check("already enrolled" in said or "trusted keyring" in said, "the firmware trusts the key: the last number was the right one", said)


def starts(t):
    said = root(t, LOAD)
    t.check("No NVIDIA GPU found" in said and "rejected" not in said.lower(), "the kernel takes the driver with Secure Boot on, and only misses the card", said)
    now = driver(t, "trust")
    t.check(not now.get("mok") and "isn't what keeps it from starting" in (now.get("error") or ""), "asking once more says that Secure Boot isn't the reason any more", now)


STRIP = """python3 - <<'PY'
import glob, lzma, os
path = glob.glob("/lib/modules/" + os.uname().release + "/extra/nvidia-580xx/nvidia.ko.xz")[0]
data, mark = lzma.open(path).read(), b"~Module signature appended~\\n"
size = int.from_bytes(data[-len(mark) - 4:-len(mark)], "big")
with open(path, "wb") as f:
    f.write(lzma.compress(data[:-(len(mark) + 12 + size)], check=lzma.CHECK_CRC32, preset=1))
PY"""


def unsigned(t):
    root(t, "modprobe -r nvidia\n" + STRIP)
    said = root(t, "mochi-drivers --signed $(uname -r) || echo unsigned; " + LOAD)
    t.check(said.startswith("unsigned") and "No NVIDIA GPU found" not in said, "a driver without a signature: refused", said)
    now = driver(t, "trust")
    t.check(now.get("done") and not now.get("error") and now.get("restart") and not now.get("mok"), "it is built anew, and nobody is sent to a blue screen that wouldn't come", now)
    t.check("There will be no blue screen" in t.guest("tail -60 /var/log/mochi-drivers.log"), "the log says why")
    said = root(t, "mochi-drivers --signed $(uname -r) && echo signed; " + LOAD)
    t.check("signed" in said and "No NVIDIA GPU found" in said, "and the kernel takes it at once", said)


PARTS = (("Switched off", switched_off), ("Switched on", switched_on), ("Asked twice", asked_twice), ("The blue screen", blue_screen), ("It starts", starts), ("Unsigned", unsigned))


def scene(t):
    t.starts = 0
    t.close_all()
    for name, fn in PARTS:
        part(t, name, fn)
    seen(t, "the last word", json.dumps(json.loads(t.guest(NOW) or "{}")))
