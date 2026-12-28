#!/usr/bin/env python3
"""Look at unreleased desktop code on a real Hyprland session, without an ISO build.

  scripts/preview-vm.py ISO OUTDIR SCENE.py [RPM_DIR]
  scripts/preview-vm.py ISO OUTDIR film [RPM_DIR]       rehearse scripts/record-tour.py

Boots an ISO that already exists in a virtual PC (KVM), copies this checkout's
rootfs/ over the running live system (unless OVERLAY=false: the ISO as it is),
restarts the desktop, then runs SCENE.py's scene(t). `t` is the same helper that films the tour, so a scene can
press keys, move the mouse, read state, take pictures and film clips. Results:
OUTDIR/steps/*.png, OUTDIR/tour-report.txt, OUTDIR/scene.mp4 with chapters.json, and logs.
"""

import glob
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


tour = load("record_tour", os.path.join(HERE, "record-tour.py"))
SUDO = "printf '\\n' | sudo -S"
SHARE = f"http://10.0.2.2:{tour.rd.SHARE_PORT}"


def pack(t, rpms):
    """This checkout's files and the packages that the ISO doesn't have yet, where the virtual PC can fetch them. Returns the packages' names."""
    subprocess.run(["tar", "--exclude=__pycache__", "-czf", os.path.join(t.serve, "rootfs.tgz"),
                    "-C", os.path.join(ROOT, "rootfs"), "."], check=True)
    names = []
    for path in sorted(glob.glob(os.path.join(rpms, "*.rpm"))) if rpms else []:
        shutil.copy(path, t.serve)
        names.append(os.path.basename(path))
    return names


def overlay(t, rpms):
    """This checkout's files over the live system, then the desktop restarts with them."""
    t.close_all()                                # the older ISO's welcome guide
    names = pack(t, rpms)
    if names:
        print(t.guest("mkdir -p /tmp/rpms; cd /tmp/rpms; for f in " + " ".join(names) +
                      f"; do curl -s -O {SHARE}/$f; done; {SUDO} rpm --import /usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-45-primary; "
                      f"{SUDO} rpm -U --nodeps --replacepkgs *.rpm; "
                      "cd /tmp; rm -rf /tmp/rpms", timeout=300))
    t.guest(f"curl -s -o /tmp/rootfs.tgz {SHARE}/rootfs.tgz; {SUDO} tar xzf /tmp/rootfs.tgz -C / --no-same-owner; "
            f"{SUDO} sh -c 'glib-compile-schemas /usr/share/glib-2.0/schemas; dconf update; systemctl daemon-reload; /usr/libexec/mochi/mochi-identity; "
            "[ ! -e /usr/lib/tmpfiles.d/mochi.conf ] || systemd-tmpfiles --create /usr/lib/tmpfiles.d/mochi.conf; "
            "gtk4-update-icon-cache -qtf /usr/share/icons/hicolor'; "
            "cp -rf /etc/skel/. ~/; rm -f ~/.config/mochi/shell.json; systemctl --user daemon-reload; "
            # The portals tell apps the icon theme and colours; they read the old defaults when they started.
            "systemctl --user restart xdg-desktop-portal-gtk xdg-desktop-portal", timeout=200)
    restart(t)


def restart(t):
    # In the safe session an older ISO's desktop didn't say so to its services.
    t.guest("hyprctl reload >/dev/null; pkill -HUP -x labwc && systemctl --user set-environment MOCHI_SAFE_GRAPHICS=1 GSK_RENDERER=cairo; "
            "makoctl reload; systemctl --user restart mochi-shell.service; sleep 4; "
            "systemctl --user is-active mochi-shell.service", timeout=60)
    time.sleep(3)


def main():
    iso, out, scene = sys.argv[1:4]
    rpms = sys.argv[4] if len(sys.argv) > 4 else None
    os.makedirs(out, exist_ok=True)
    tour.Tour.share = SHARE
    if scene in ("film", "film-safe"):
        tour.run(iso, out, prepare=lambda t: overlay(t, rpms), only_safe=scene == "film-safe")
        return
    mod = load("scene", scene)
    if callable(getattr(mod, "RUN", None)):      # it starts its virtual PCs itself
        mod.RUN(tour, iso, out)
        return
    if getattr(mod, "LAPTOP", False):
        os.environ["VM_LAPTOP"] = load("laptop", os.path.join(ROOT, "tests/vm/laptop/host.py")).table()
    if getattr(mod, "INSTALLED", False):         # on a Mochi that was installed on a disk
        load("install_test", os.path.join(HERE, "install-test.py")).play(iso, out, mod, rpms)
        return
    os.environ["VM_GRAPHICS"] = getattr(mod, "GRAPHICS", "std")
    if getattr(mod, "FIRMWARE", None):           # "uefi" or "secure" (Secure Boot is on) instead of a BIOS
        os.environ["VM_FIRMWARE"] = mod.FIRMWARE
    disk = None
    if getattr(mod, "ROOM", False):              # an empty disk of 30 GB, for what doesn't fit into the live system's memory
        disk = os.path.join(os.environ.get("RUNNER_TEMP", "/tmp"), "mochi-room.qcow2")
    t = tour.Tour(iso, out, disk=disk)
    t.restart = lambda: restart(t)
    try:
        tour.boot(t)
        if getattr(mod, "BEFORE", None):
            mod.BEFORE(t)
        if getattr(mod, "OVERLAY", True) and os.environ.get("OVERLAY") != "false":
            overlay(t, rpms)
        mod.scene(t)
        if len(t.clips) > 1:                     # the first one is the start-up
            tour.rd.join_clips(t.clips[1:], os.path.join(out, "scene.mp4"))
            starts = [at for at, _title in t.chapters[1:]]
            with open(os.path.join(out, "chapters.json"), "w") as fh:        # for scripts/phase-film.py: when each one begins
                json.dump([[round(at - starts[0], 2), title] for at, title in t.chapters[1:]], fh, indent=1)
    finally:
        try:
            for name, cmd in (("shell-journal", "journalctl --user -b --no-pager -u mochi-shell.service"),
                              ("hyprland-log", "cat /run/user/$(id -u)/hypr/*/hyprland.log | tail -400"),
                              ("session-log", "cat ~/.local/state/mochi/session.log"),
                              ("shell-json", "cat ~/.config/mochi/shell.json")):
                with open(os.path.join(out, name + ".txt"), "w") as fh:
                    fh.write(t.guest(cmd + " 2>&1"))
        except Exception as err:  # noqa: BLE001 - logs are a bonus
            print("logs:", err)
        t.finish()


if __name__ == "__main__":
    main()
