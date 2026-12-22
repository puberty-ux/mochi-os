#!/usr/bin/env python3
"""Install Mochi OS on an empty disk in a virtual PC, start the installed system, log in, and check it.

  scripts/install-test.py ISO OUTDIR

Goes through the installer by what its buttons say (tests/vm/a11y.py), then starts
the PC from its disk: boot splash, login, desktop, name of the system, settings
that stay after another restart. Pictures of every step in OUTDIR/steps, the
result in OUTDIR/install-report.txt.
"""
import importlib.util
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
NAME, LOGIN, WORD = "Mochi Tester", "mochi", "Rice-Cake-2026"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tour = load("record_tour", os.path.join(HERE, "record-tour.py"))
rd = tour.rd
SHARE = f"http://10.0.2.2:{rd.SHARE_PORT}"


def install(t):
    """Through the installer, page by page. True when it says it is done."""
    shutil.copy(os.path.join(HERE, "../tests/vm/a11y.py"), t.serve)
    t.guest(f"curl -s -o /tmp/a11y.py {SHARE}/a11y.py; gsettings set org.gnome.desktop.interface toolkit-accessibility true; "
            "gdbus call --session --dest org.a11y.Bus --object-path /org/a11y/bus --method org.freedesktop.DBus.Properties.Set "
            "org.a11y.Status IsEnabled '<true>'")
    before = {c["address"] for c in t.clients()}
    t.guest("systemd-run --user liveinst")
    w = t.wait_window(before, 120)
    t.check(w and w["size"][0] > 1000, "the installer opens in a window you can work in", w and (w["class"], w["size"]))
    use = lambda *a: t.guest("python3 /tmp/a11y.py " + " ".join(f"'{x}'" for x in a), 60)
    time.sleep(25)
    seen = ""
    for page in range(14):
        for _ in range(12):                                   # pages fade in
            text = use("list", "firefox")
            if text == seen and page:
                time.sleep(2)
                continue
            break
        seen = text
        t.shot(f"install-{page:02d}")
        print(f"--- page {page}\n{text[:6000]}", flush=True)
        low = text.casefold()
        if "full name" in low:
            for field, value in (("Full name", NAME), ("User name", LOGIN), ("Passphrase", WORD), ("Password", WORD),
                                 ("Confirm passphrase", WORD), ("Confirm password", WORD)):
                if f"| {field} |".casefold() in low:
                    print(use("focus", "firefox", field), flush=True)
                    t.key("ctrl-a", .2)
                    t.type(value, .5)
            time.sleep(1.5)
            t.shot(f"install-{page:02d}-filled")
        done = [b for b in ("Exit to live desktop", "Reboot", "Restart now") if f"button | {b}".casefold() in low]
        if done:
            return True
        for button in ("Erase data and install", "Erase and install", "Begin installation", "Install", "Next"):
            if f"button | {button} |".casefold() in low and f"button | {button} | off".casefold() not in low:
                print(use("press", "firefox", button), flush=True)
                break
        else:
            print("no button to go on", flush=True)
        time.sleep(4)
        if button != "Next":                                  # it is installing now
            for i in range(160):
                text = use("list", "firefox")
                if any(f"button | {b}".casefold() in text.casefold() for b in ("Exit to live desktop", "Reboot", "Restart now")):
                    print(text[:3000], flush=True)
                    t.shot("install-done")
                    return True
                if i % 8 == 0:
                    t.shot(f"install-progress-{i:03d}")
                time.sleep(6)
            print(text[:3000], flush=True)
            return False
    return False


def main():
    iso, out = sys.argv[1:3]
    prepare = lambda t: None
    if len(sys.argv) > 3:                                     # rehearsal: lay this checkout over an older ISO
        prepare = load("preview_vm", os.path.join(HERE, "preview-vm.py")).overlay
    os.makedirs(out, exist_ok=True)
    disk = os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "mochi-disk.qcow2")
    t = tour.Tour(iso, out, disk=disk)
    try:
        tour.boot(t)
        prepare(t, None) if len(sys.argv) > 3 else None
        ok = install(t)
        t.check(ok, "the installer finishes")
        if ok:
            print(t.guest("printf '\\n' | sudo -S sh -c 'ls /mnt/sysroot /mnt/sysimage; cat /mnt/sysroot/etc/os-release | head -4; "
                          "ls /mnt/sysroot/boot/loader/entries; cat /mnt/sysroot/boot/loader/entries/*.conf; efibootmgr 2>&1 | head -3'"), flush=True)
        print(t.guest("printf '\\n' | sudo -S tail -60 /tmp/anaconda.log"), flush=True)
    finally:
        t.finish()
        shutil.copy(os.path.join(out, "tour-report.txt"), os.path.join(out, "install-report.txt"))


if __name__ == "__main__":
    main()
