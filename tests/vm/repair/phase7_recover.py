"""Phase 7: what if something goes wrong? On a Mochi that was installed on a disk.

  A typo         in the file for one's own Hyprland settings, which Mochi invites people to change: while the desktop runs, and at the next login
  Broken files   everything that Mochi writes for itself is rubbish
  It dies        the desktop's program; then Hyprland itself, once, and three times in two minutes
  The lock       the lock screen crashes while the PC is locked
  A full disk    not a byte is free in the home folder: can somebody log in, and make room?
  No Hyprland    it doesn't start at all: the safe session comes, and says why
  The password   a wrong one at the login screen
  An update      everything that Fedora has newer, then a restart"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from phase0 import part, say, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase6_care import until  # noqa: E402
from phase6_nvidia import reboot, root  # noqa: E402

INSTALLED = True
OWN = "~/.config/hypr/hyprland.lua"
BINDS = "hyprctl -j binds | python3 -c 'import json, sys; print(len(json.load(sys.stdin)))'"


def there(t):
    """Is there a desktop to work with?"""
    s = t.state()
    return bool(s["bars"] and s["docks"] and s["wallpapers"])


def console(t, command):
    """Another way in, for a desktop that lets nobody do anything: Ctrl + Alt + F3, and log in there."""
    t.key("ctrl-alt-f3", 4)
    t.type(t.login + "\n", 2)
    t.type(t.word + "\n", 4)
    t.type(command + "\n", 3)
    t.shot("console")
    t.type("exit\n", 1)
    t.key("ctrl-alt-f1", 3)


def relogin(t, seconds=20):
    """Out and in again. True when a desktop comes."""
    t.guest("(sleep 1; loginctl terminate-session $(loginctl list-sessions --no-legend | awk '$3 == \"" + t.login + "\" {print $1; exit}')) > /dev/null 2>&1 &")
    time.sleep(seconds)
    return t.log_in()


def typo(t):
    root(t, "true")
    t.guest(f"cp {OWN} ~/kept.lua")
    whole = int(t.guest(BINDS))
    t.guest(f"printf '\\nhl.config({{ general = {{ gaps_out = 30 }} }})\\n' >> {OWN}; sleep 3")
    gap = t.guest("hyprctl getoption general:gaps_out | head -2")
    t.check("30" in gap, "a change in one's own file counts at once", gap)
    t.guest(f"printf 'hl.config({{ general = {{ gaps_out = 8 }}\\n' >> {OWN}; sleep 3")          # two brackets are missing
    t.shot("typo-running")
    left = int(t.guest(BINDS))
    t.check(left >= whole, "a typo in it while the desktop runs: every shortcut still works", f"{left} of {whole}")
    seen(t, "what Hyprland says", t.guest("hyprctl configerrors | head -5"))
    t.key("meta_l-spc", 1.5)
    t.check(t.state()["popups"]["launcher"], "and Super + Space opens the launcher")
    t.key("esc", 1)
    came = []

    def go():
        came.append(relogin(t))
        time.sleep(8)
    t.step("A typo in your own hyprland.lua", "Log out, and in again", go, fast=5)
    ok = bool(came and came[0])
    t.shot("typo-login")
    t.check(ok, "a typo in it at login: there is a desktop all the same")
    if not ok:
        console(t, f"cp ~/kept.lua {OWN}; sudo -S systemctl reboot <<< {t.word}")
        time.sleep(8)
        t.starts += 1
        t.log_in()
        t.helper()
        return
    t.helper()
    t.check(there(t), "with bar, dock and wallpaper")
    t.check(int(t.guest(BINDS)) >= whole, "and with all shortcuts", t.guest(BINDS))
    said = t.guest("makoctl history -j; makoctl list -j")
    t.check("Your own Hyprland file" in said and "Line " in said, "and somebody says which file has the mistake, and in which line", said[-300:])
    t.shot("typo-told")
    t.guest(f"cp ~/kept.lua {OWN}; sleep 2")


def rubbish(t):
    t.guest("cd ~/.config/mochi; mkdir -p ~/kept; cp -a . ~/kept/; for f in shell.json look.lua input.lua monitors.lua hyprlock.conf mako.conf fuzzel.ini; do head -c 700 /dev/urandom > $f; done; sync")
    ok = relogin(t)
    t.shot("rubbish")
    t.check(ok, "every file of Mochi's own is rubbish: there is a desktop all the same")
    t.helper()
    t.check(there(t), "with bar, dock and wallpaper")
    t.key("meta_l-l", 3)
    t.check(t.guest("pidof hyprlock || echo none") != "none", "and it can be locked")
    t.type(t.word, .4)
    t.key("ret", 3)
    t.check(t.guest("pidof hyprlock || echo none") == "none", "and opened")
    t.guest("cp -a ~/kept/. ~/.config/mochi/; rm -rf ~/kept; sleep 2")


def back(t, seconds=60):
    """A desktop again, without anybody typing a password? The test's helper went down with the old one."""
    time.sleep(8)
    ok = t.vm.wait_for(tour(t, "rd").desktop_visible, seconds, "a desktop, without a login")
    t.vm.wait_stable(3, 40)
    if ok:
        t.helper()
    return ok


def dies(t):
    whole = int(t.guest(BINDS))
    t.guest("systemd-run --user --collect --quiet gnome-text-editor; sleep 4")
    t.guest("pkill -KILL -f bin/mochi-shell")
    began = time.time()
    until(t, "gdbus introspect --session --dest org.mochi.Shell --object-path /org/mochi/Shell 2>&1 | head -1", lambda s: "node" in s, 40)
    t.check(there(t), "the desktop's program dies: it is back by itself", f"after {time.time() - began:.0f} s")
    t.check(any("TextEditor" in c["class"] for c in t.clients()), "and the windows never went away")
    came = []

    def go():
        t.guest("(sleep 1; pkill -KILL -x Hyprland) > /dev/null 2>&1 &")
        came.append(back(t))
        time.sleep(3)
        t.key("meta_l-spc", 2)
        t.key("esc", 1)
    t.step("Hyprland crashes", "Killed on purpose. Then Super + Space, to see whose desktop it is", go, fast=2)
    ok = bool(came and came[0])
    t.shot("hyprland-died")
    t.check(ok and there(t), "Hyprland crashes: the desktop is back without a login")
    if not ok:
        t.log_in()
        t.helper()
    t.check(int(t.guest(BINDS)) >= whole, "and it is Mochi's own, with every shortcut, not Hyprland's emergency setup", f"{t.guest(BINDS)} of {whole}")
    said = t.guest("makoctl list -j; makoctl history -j")
    t.check("crashed and started again" in said, "and it says what happened", said[-200:])
    t.guest("makoctl dismiss -a")
    for _ in range(2):
        t.guest("(sleep 1; pkill -KILL -x Hyprland) > /dev/null 2>&1 &")
        ok = back(t)
    t.shot("three-crashes")
    t.check(ok and "labwc" in t.guest("pgrep -a labwc"), "three crashes in two minutes: the safe session comes by itself")
    seen(t, "why, says the log", t.guest("tail -3 ~/.local/state/mochi/session.log"))
    t.check(reboot(t) and "Hyprland" in t.guest("pgrep -a Hyprland"), "and after a restart the full desktop is tried again")


def lock(t):
    """The lock screen crashes while the PC is locked."""
    t.key("meta_l-l", 3)
    t.check(t.guest("pidof hyprlock || echo none") != "none", "the PC is locked")
    for n in (1, 2):
        t.guest("pkill -KILL -x hyprlock; sleep .1")
        t.vm.q.shot(os.path.join(t.steps, f"lock-gone-{n}.png"))
        until(t, "pidof hyprlock || echo none", lambda s: s != "none", 8)
        time.sleep(2.5)
    t.shot("lock-back")
    t.check(t.guest("pidof hyprlock || echo none") != "none", "the lock screen crashes, twice: it is there again")
    t.type("wrong", .4)
    t.key("ret", 3)
    t.check(t.guest("pidof hyprlock || echo none") != "none", "still nobody gets in without the password")
    t.type(t.word, .4)
    t.key("ret", 3)
    t.check(t.guest("pidof hyprlock || echo none") == "none", "and with it the desktop is back")


LAYERS = "hyprctl layers | grep -oE 'mochi-(bar|dock|wallpaper)' | sort -u | tr '\\n' ' '"


def full(t):
    try:
        no_room(t)
    finally:
        t.guest("rm -f ~/film.bin ~/film2.bin ~/film3.bin ~/probe; sync; sleep 2")
    t.check(int(t.guest("df --output=avail -B1M ~ | tail -1")) > 1000, "and room can be made")
    time.sleep(2)
    t.check(there(t), "and all goes on")


def no_room(t):
    said = []

    def fill():
        t.guest("n=$(df --output=avail -B1M ~ | tail -1); fallocate -l $((n - 900))M ~/film.bin; sync")
        said.append(until(t, "makoctl list; sleep 3", lambda s: "almost full" in s, 50))
        time.sleep(4)
    t.step("The disk gets full", "Less than 1 GB is left", fill, fast=6)
    said = said[0] if said else ""
    t.shot("almost-full")
    t.check("The disk is almost full" in said, "less than 1 GB is left: somebody says it", said[:300])
    t.guest("n=$(df --output=avail -B1M ~ | tail -1); fallocate -l $((n - 300))M ~/film3.bin; timeout 60 dd if=/dev/urandom of=$HOME/film2.bin bs=1M 2> /dev/null; sync; df -h ~ | tail -1", 100)
    said = t.guest("df -h ~ | tail -1; head -c 3000000 /dev/urandom > ~/probe && echo there was room || echo no room")
    print("full:", said, flush=True)
    # The desktop writes down what it shows for the tests, which it can't now: so Hyprland is asked.
    t.check("no room" in said and len(t.guest(LAYERS).split()) >= 2, "not a byte is free: the desktop goes on", said + " | " + t.guest(LAYERS))
    ok = relogin(t)
    t.shot("full-login")
    t.check(ok, "not a byte is free: somebody can log in all the same")
    t.helper()
    time.sleep(2)
    t.check(len(t.guest(LAYERS).split()) >= 2 and t.guest("pgrep -f bin/mochi-shell || echo none") != "none", "with bar and dock", t.guest(LAYERS))
    look = t.guest("python3 -c \"import json, os; d = json.load(open(os.path.expanduser('~/.config/mochi/shell.json'))); print(len(d))\"")
    t.check(look.isdigit() and int(look) > 30, "and no setting was lost", look)


def broken_hyprland(t):
    root(t, "mv /usr/bin/Hyprland /usr/bin/Hyprland.off; printf '#!/bin/sh\\nexit 1\\n' > /usr/bin/Hyprland; chmod 755 /usr/bin/Hyprland")
    ok = relogin(t)
    t.shot("no-hyprland")
    t.helper()
    t.check(ok and "labwc" in t.guest("pgrep -a labwc"), "Hyprland doesn't start at all: the safe session comes by itself")
    seen(t, "why, says the log", t.guest("tail -4 ~/.local/state/mochi/session.log"))
    root(t, "mv -f /usr/bin/Hyprland.off /usr/bin/Hyprland; restorecon /usr/bin/Hyprland")
    t.check(reboot(t) and there(t), "and with Hyprland again, the full desktop")


def password(t):
    t.guest("(sleep 1; systemctl reboot) > /dev/null 2>&1 &")
    time.sleep(15)
    t.starts += 1
    t.log_in.__globals__["login_there"](t)               # of scripts/install-test.py
    time.sleep(1.5)
    t.type("wrong\n", 1)
    inside = t.vm.wait_for(tour(t, "rd").desktop_visible, 20, "a desktop after a wrong password")
    t.shot("wrong-password")
    t.check(not inside, "a wrong password at the login screen: nobody gets in")
    t.check(t.log_in(), "and the right one afterwards opens the desktop")
    t.helper()


def update(t):
    before = t.guest("uname -r; rpm -q hyprland gtk4 mesa-dri-drivers systemd | tr '\\n' ' '")
    root(t, "systemd-run --quiet --collect --unit=test-upgrade sh -c 'dnf -y upgrade --refresh > /tmp/upgrade.txt 2>&1; echo \"exit $?\" >> /tmp/upgrade.txt'")
    until(t, "tail -1 /tmp/upgrade.txt; sleep 8", lambda s: s.startswith("exit"), 2400)
    said = t.guest("tail -1 /tmp/upgrade.txt; grep -iE 'error|conflict|failed|problem' /tmp/upgrade.txt | head -8")
    print(said, flush=True)
    t.check("exit 0" in said, "everything that Fedora has newer is installed", said)
    seen(t, "how many packages", t.guest("grep -E '^ (Upgrading|Installing|Removing|Replacing|Reinstalling)' /tmp/upgrade.txt | tr '\\n' ' '"))
    t.check(reboot(t) and there(t), "and after a restart the desktop is there")
    t.shot("updated")
    seen(t, "before", before)
    seen(t, "after", t.guest("uname -r; rpm -q hyprland gtk4 mesa-dri-drivers systemd | tr '\\n' ' '"))
    failed = t.guest("systemctl --failed --no-legend --plain; systemctl --user --failed --no-legend --plain")
    t.check(not failed, "no service has failed", failed)
    t.check(t.guest("hyprctl configerrors") in ("", "no errors"), "Hyprland still understands Mochi's setup", t.guest("hyprctl configerrors")[:300])


def scene(t):
    t.starts = 1
    t.close_all()
    say(t, "disk", "df -h / /home; lsblk")
    part(t, "A typo", typo)
    part(t, "Rubbish", rubbish)
    t.step("The lock screen crashes", "Killed twice while the PC is locked", lambda: part(t, "The lock screen", lock), fast=2)
    part(t, "It dies", dies)
    part(t, "A full disk", full)
    part(t, "No Hyprland", broken_hyprland)
    part(t, "A wrong password", password)
    part(t, "An update", update)
