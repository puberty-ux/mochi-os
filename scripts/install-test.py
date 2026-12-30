#!/usr/bin/env python3
"""Install Mochi OS on an empty disk in a virtual PC, start the installed system, log in, and check it.

  scripts/install-test.py ISO OUTDIR

Scenes that say INSTALLED = True are played on such a system, too (scripts/preview-vm.py calls play()).

Goes through the installer by what its buttons say (tests/vm/a11y.py), then starts
the PC from its disk: boot splash, login, desktop, name of the system, settings
that stay after another restart. Pictures of every step in OUTDIR/steps, the
result in OUTDIR/install-report.txt.
"""
import importlib.util
import json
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


def install(t, choose=None):
    """Through the installer, page by page. True when it says it is done. choose(t, use, text): something to do on a page before going on, e.g. the right disk."""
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
            for field, value in (("Full name", NAME), ("User name", LOGIN), ("password 1", WORD), ("password 2", WORD)):
                print(use("focus", "firefox", field), flush=True)
                t.key("ctrl-a", .2)
                t.type(value, .5)
            time.sleep(1.5)
            t.shot(f"install-{page:02d}-filled")
        if choose:
            text = choose(t, use, text) or text
            low = text.casefold()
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


def shows_login(size, data):
    """The login screen writes the time into its first line and its keys into the last one, and is black otherwise. Nothing else on the way does that."""
    row = int(size.split()[0]) * 3
    top, bottom, all_of_it = (sum(c > 90 for c in part) for part in (data[:row * 16], data[-row * 16:], data[::97]))
    return top > 60 and bottom > 60 and all_of_it < len(data) / 97 * .1


def login_there(t, seconds=240):
    """Until it is there. (Waiting until the screen stands still isn't enough: a black one does, too.)"""
    path, end = os.path.join(t.vm.dir, "login.ppm"), time.time() + seconds
    while time.time() < end:
        t.vm.q.shot(path, fmt="ppm")
        with open(path, "rb") as fh:
            _kind, size, _most, data = fh.read().split(b"\n", 3)
        if shows_login(size, data):
            return True
        time.sleep(1)
    return False


def log_in(t):
    """From the login screen to the desktop, typed like a person would."""
    if not login_there(t):
        print("the login screen doesn't come", flush=True)
    time.sleep(1.5)
    t.shot(f"{t.stage}-login")
    if t.stage == "first":
        t.type(LOGIN + "\n", 2.5)             # the login screen remembers the name for the next time
    t.type(WORD + "\n", 1)
    ok = t.vm.wait_for(rd.desktop_visible, 180, "desktop after login")
    t.vm.wait_stable(3, 60)
    t.shot(f"{t.stage}-desktop")
    return ok


def fresh(t):
    """The guest helper of a new session counts from one: old questions and answers must go."""
    t.n = 0
    for folder, first in ((t.serve, "c"), (t.guest_dir, "o")):
        for f in os.listdir(folder):
            if f[0] == first and f[1:].split(".")[0].isdigit():
                os.unlink(os.path.join(folder, f))


def helper(t):
    """Start the guest helper of a fresh session, from a terminal window."""
    fresh(t)
    t.key("meta_l-ret", 6)
    # The one of the last login may still be there (systemd waits ten seconds before it ends a person's services): two would answer every question twice.
    t.type(f"curl -s 10.0.2.2:{rd.SHARE_PORT}/a >/tmp/a;systemctl --user stop ask;systemd-run --user --unit=ask --collect sh /tmp/a\n", 3)
    for c in t.clients():
        if c["class"] == "org.gnome.Ptyxis":
            t.guest(f"hyprctl dispatch 'hl.dsp.window.close({{ window = \"address:{c['address']}\" }})'")


def installed(t):
    """The system on the disk: first start, first login, and what was set after another restart."""
    say = lambda what, cmd: print(f"--- {what}\n{t.guest(cmd)}", flush=True)
    sudo = f"echo {WORD} | sudo -S -p ''"
    for i in range(24):                                       # the start in pictures: boot menu, splash, login
        time.sleep(1.5)
        t.shot(f"start-{i:02d}")
    t.stage = "first"
    t.check(log_in(t), "the installed system starts from its disk, and the new account logs in")
    helper(t)
    name = t.guest(". /etc/os-release; echo $PRETTY_NAME; hostname; id -Gn")
    t.check(name.startswith("Mochi OS"), "the installed system is called Mochi OS", name)
    say("system", "cat /proc/cmdline; lsblk -f; free -m; systemctl --failed --no-legend; systemd-analyze; ls /boot/loader/entries; "
        f"{sudo} grep -h ^title /boot/loader/entries/*.conf; plymouth-set-default-theme; cat /etc/greetd/config.toml | tail -4")
    failed = t.guest("systemctl --failed --no-legend --plain | awk '{print $1}'").split()
    t.check(not failed, "no service failed to start", failed)
    for unit in failed:
        say(unit, f"{sudo} journalctl -b -u {unit} --no-pager -n 12")
    failed = t.guest("systemctl --user --failed --no-legend --plain | awk '{print $1}'").split()
    t.check(not failed, "no service of the user failed to start", failed)
    for unit in failed:
        say(unit, f"journalctl --user -b -u {unit} --no-pager -n 12")
    say("security labels", "getenforce; ls -Zd / /etc /etc/mochi /usr/bin/mochi-shell ~/.config/mochi")
    strays = t.guest(f"{sudo} sh -c 'find / -xdev \\( -nouser -o -nogroup \\); find / -maxdepth 0 ! -uid 0; find /etc /usr -xdev -uid +999' | head -8")
    t.check(not strays, "no system file belongs to a person", strays)       # services own a few folders of theirs
    t.check([c for c in t.clients() if c["class"] == "org.mochi.Welcome"], "the welcome guide opens at the first login")
    t.shot("first-welcome")
    t.close_all()
    s = t.state()
    t.check(s["look"] == "pure" and s["wallpapers"][0].endswith("first-light.jpg"), "a new account starts in Pure Monochrome on First Light")
    t.prefs('wallpaper="eclipse", dock_size=64', look="graphite")
    time.sleep(3)
    t.shot("first-changed")
    t.key("meta_l-l", 3)
    t.shot("locked")
    t.type("wrong", .4)
    t.key("ret", 3)
    t.check(t.guest("pidof hyprlock || echo none") != "none", "lock screen: a wrong password is refused")
    t.type(WORD, .4)
    t.key("ret", 3)
    t.check(t.guest("pidof hyprlock || echo none") == "none", "lock screen: the account's password unlocks")
    t.guest("(sleep 1; systemctl reboot) > /dev/null 2>&1 &")
    time.sleep(20)
    t.stage = "second"
    t.check(log_in(t), "it starts and logs in again after a restart")
    helper(t)
    s = t.state()
    kept = (s["look"], os.path.basename(s["wallpapers"][0]), s["prefs"]["dock_size"])
    t.check(kept == ("graphite", "eclipse.jpg", 64), "look, wallpaper and dock size are still there after the restart", kept)
    t.check(not [c for c in t.clients() if c["class"] == "org.mochi.Welcome"], "the welcome guide doesn't come back")
    t.shot("second-kept")
    say("journal", "journalctl -b -p err --no-pager | tail -25")


def with_desktop(t):
    """A virtual PC has no graphics card: ask for the full desktop at every start."""
    print(t.guest("printf '\\n' | sudo -S sh -c \"sed -i 's/^options .*/& mochi.session=hyprland/' /mnt/sysroot/boot/loader/entries/*.conf; "
                  "grep -h -E '^(title|options)' /mnt/sysroot/boot/loader/entries/*.conf; [ ! -e /mnt/sysroot/etc/kernel/cmdline ] || sed -i 's/$/ mochi.session=hyprland/' /mnt/sysroot/etc/kernel/cmdline; sync\""), flush=True)


def power_off(t):
    t.guest("(sleep 1; systemctl poweroff) > /dev/null 2>&1 &")
    for _ in range(60):
        if t.vm.proc.poll() is not None:
            break
        time.sleep(1)


def lay_over(t, rpms):
    """This checkout's files over the system that was just installed, before its first start: as if the ISO had had them."""
    preview = load("preview_vm", os.path.join(HERE, "preview-vm.py"))
    names = preview.pack(t, rpms)
    sudo, new = "printf '\\n' | sudo -S", "/mnt/sysroot"
    if names:
        print(t.guest(f"mkdir -p /tmp/rpms; cd /tmp/rpms; for f in {' '.join(names)}; do curl -s -O {SHARE}/$f; done; "
                      f"{sudo} rpm --root {new} --import /usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-45-primary; {sudo} rpm --root {new} -U --nodeps --replacepkgs /tmp/rpms/*.rpm 2>&1; rm -rf /tmp/rpms", 300))
    print(t.guest(f"curl -s -o /tmp/rootfs.tgz {SHARE}/rootfs.tgz; {sudo} tar xzf /tmp/rootfs.tgz -C {new} --no-same-owner; rm /tmp/rootfs.tgz; "
                  f"{sudo} chroot {new} sh -c 'glib-compile-schemas /usr/share/glib-2.0/schemas; dconf update; /usr/libexec/mochi/mochi-identity; gtk4-update-icon-cache -qtf /usr/share/icons/hicolor; "
                  f"cp -rf /etc/skel/. /home/{LOGIN}/; chown -R {LOGIN}: /home/{LOGIN}'; "
                  f"{sudo} setfiles -F -r {new} {new}/etc/selinux/targeted/contexts/files/file_contexts {new}/etc {new}/usr/bin {new}/usr/libexec {new}/usr/lib/kernel {new}/usr/lib/systemd "
                  f"{new}/usr/share/mochi {new}/usr/share/polkit-1 {new}/usr/share/applications {new}/usr/share/nautilus-python {new}/home 2>&1 | tail -5; sync", 300), flush=True)


def play(iso, out, scene, rpms):
    """Installs Mochi, starts it from its disk, logs in, and plays the scene there. It has t.word, the password of the account."""
    tour.Tour.share = SHARE
    disk = os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "mochi-disk.qcow2")
    if getattr(scene, "UEFI", False) or getattr(scene, "FIRMWARE", None):
        os.environ["VM_FIRMWARE"] = getattr(scene, "FIRMWARE", "uefi")
    if getattr(scene, "NEIGHBOUR", None):
        os.environ["VM_NEIGHBOUR"] = scene.NEIGHBOUR(os.path.dirname(disk))
    if getattr(scene, "OWN_DISK", None):                      # the PC's disk isn't empty
        scene.OWN_DISK(disk)
    t = tour.Tour(iso, out, disk=disk)
    results, ok = t.results, False
    try:
        tour.boot(t)
        ok = install(t, getattr(scene, "CHOOSE", None))
        t.check(ok, "the installer finishes")
        if ok:
            if os.environ.get("OVERLAY") != "false":
                lay_over(t, rpms)
            with_desktop(t)
            power_off(t)
    finally:
        t.finish()
    if getattr(scene, "AFTER_INSTALL", None):
        scene.AFTER_INSTALL(t)
    if not ok:
        return
    first, t = t, tour.Tour(None, out, disk=disk)
    t.clips, t.chapters, t.seconds = first.clips, first.chapters, first.seconds              # what was filmed during the installation
    t.results, t.stage, t.word, t.login = results, "first", WORD, LOGIN
    t.share_port = rd.SHARE_PORT
    t.log_in, t.helper, t.fresh = (lambda: log_in(t)), (lambda: helper(t)), (lambda: fresh(t))
    try:
        t.check(log_in(t), "the installed system starts from its disk, and the new account logs in")
        t.stage = "again"
        helper(t)
        scene.scene(t)
        film(t, out)
    finally:
        try:
            for name, cmd in (("shell-journal", "journalctl --user -b --no-pager -u mochi-shell.service"), ("session-log", "cat ~/.local/state/mochi/session.log"),
                              ("journal", f"echo {WORD} | sudo -S -p '' journalctl -b --no-pager -p warning | tail -300")):
                with open(os.path.join(out, name + ".txt"), "w") as fh:
                    fh.write(t.guest(cmd + " 2>&1"))
        except Exception as err:  # noqa: BLE001 - logs are a bonus
            print("logs:", err)
        t.finish()
    if getattr(scene, "STICK", None):
        with_stick(first.iso, out, scene, disk, t)


def with_stick(iso, out, scene, disk, before):
    """The USB stick once more, beside the disk that has Mochi on it now: scene.STICK(t). (iso: the one that was made for the installation, there may be no room for another.)"""
    class Again(tour.Tour):
        def film_iso(self, iso):
            return iso
    t = Again(iso, out, disk=disk)
    t.results, t.clips, t.chapters, t.seconds, t.login = before.results, before.clips, before.chapters, before.seconds, LOGIN
    fresh(t)
    try:
        tour.boot(t)
        scene.STICK(t)
        film(t, out)
    finally:
        t.finish()


def film(t, out):
    """What was filmed so far, in one piece, and where each chapter begins."""
    if t.clips:
        tour.rd.join_clips(t.clips, os.path.join(out, "scene.mp4"))
        with open(os.path.join(out, "chapters.json"), "w") as fh:
            json.dump([[round(at, 2), title] for at, title in t.chapters], fh, indent=1)


def main():
    iso, out = sys.argv[1:3]
    rehearse = len(sys.argv) > 3                              # lay this checkout over the live system first
    os.makedirs(out, exist_ok=True)
    disk = os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "mochi-disk.qcow2")
    t = tour.Tour(iso, out, disk=disk)
    results = t.results
    ok = False
    try:
        tour.boot(t)
        if rehearse:
            load("preview_vm", os.path.join(HERE, "preview-vm.py")).overlay(t, None)
        ok = install(t)
        t.check(ok, "the installer finishes")
        if ok:
            with_desktop(t)
        print(t.guest("printf '\\n' | sudo -S tail -15 /tmp/anaconda.log"), flush=True)
        if ok:
            power_off(t)
    finally:
        t.finish()
    if ok:
        t = tour.Tour(None, out, disk=disk)
        t.results = results
        t.stage = ""
        try:
            installed(t)
        finally:
            t.finish()
    shutil.move(os.path.join(out, "tour-report.txt"), os.path.join(out, "install-report.txt"))


if __name__ == "__main__":
    main()
