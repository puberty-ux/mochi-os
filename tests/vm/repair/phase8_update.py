"""Phase 8: an installed Mochi gets a new version of itself. (Needs an ISO on which Mochi is a package, and TEST_UPDATE: tests/vm/make-test-update.sh.)

  As installed    the package is there, everything agrees with it, the daily look is on
  The message     there is a new version; a click shows it in Settings
  Install it      with a click, without a password; bar and dock are the new ones; what the person changed stays
  A stranger      somebody else's package in the update source isn't accepted
  An accident     a file of Mochi is gone: repair
  Go back         to the state before the update, and to the new version once more"""
import os
import shutil
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from phase0 import part, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase5_truth import chosen  # noqa: E402
from phase6_care import until  # noqa: E402
from phase6_earlier import states  # noqa: E402
from phase6_nvidia import again, root  # noqa: E402

INSTALLED = True
UPDATE = os.path.join(HERE, "../../../update")


def source(t, which):
    """The PC looks at our small source instead of at GitHub, and trusts the test's key: these two things, and nothing else."""
    root(t, f"sed -i 's#^baseurl=.*#baseurl={t.share}/update/{which}/$releasever/#' /etc/yum.repos.d/mochi.repo")


def version(t):
    return t.guest("rpm -q --qf '%{VERSION}' mochi-desktop; echo; cat /usr/share/mochi/version; cat $XDG_RUNTIME_DIR/mochi-shell-is 2> /dev/null").split()


def words(t):
    return t.settings_say("look:")["says"]


def page(t, wait_for):
    tour(t, "open_settings")(t, "updates")
    until(t, "true", lambda _w: any(wait_for in s for s in words(t)), 40)
    return words(t)


def installed(t):
    said = root(t, "rpm -q mochi-desktop; echo ---; rpm -V mochi-desktop; echo ---; rpm -qf /usr/bin/mochi-shell /etc/greetd/config.toml; ls /etc/greetd; cat /etc/dnf/protected.d/mochi.conf | tail -1")
    name, changed, rest = (p.strip() for p in said.split("---"))
    t.check(name.startswith("mochi-desktop-0.5"), "Mochi's own files are a package", name)
    t.check(not changed, "every one of them is as it came", changed)
    seen(t, "whose files these are", rest)
    t.first = version(t)[0]
    said = t.guest("systemctl --user is-enabled mochi-update.timer; systemctl --user list-timers mochi-update.timer --no-legend; systemctl --user is-active mochi-shell; systemctl --failed --no-legend")
    t.check(said.startswith("enabled") and "mochi-update" in said, "the look for a new version comes once a day", said)
    said = root(t, "dnf -y remove mochi-desktop 2>&1 | tail -3; rpm -q mochi-desktop")
    t.check("not installed" not in said, "nobody removes it by accident", said)
    shutil.copytree(UPDATE, os.path.join(t.serve, "update"))
    root(t, f"curl -s -o /etc/pki/rpm-gpg/RPM-GPG-KEY-mochi-os {t.share}/update/test.pub; rpmkeys --import /etc/pki/rpm-gpg/RPM-GPG-KEY-mochi-os")
    source(t, "good")
    # Two settings files that the person has changed; the new version brings new ones of both.
    root(t, "echo '# mine' >> /etc/mochi/lowram.conf")
    t.guest("mkdir -p ~/Documents; echo mine > ~/Documents/mine.txt")


def message(t):
    def look():
        t.guest("systemctl --user start --no-block mochi-update.service")
        until(t, "makoctl list", lambda w: "Mochi 0.5.1 is there" in w, 30)
        t.pause(2)
        t.shot("message")
    t.step("A new Mochi", "Once a day it looks for one, and says so once", look)
    t.check("Mochi 0.5.1 is there" in t.guest("makoctl list"), "a message says that there is a new version", t.guest("makoctl list")[:300])
    t.guest("makoctl invoke; sleep 4")
    t.check("mochi-settings" in t.guest("pgrep -af mochi-settings"), "a click on it opens Settings")
    t.shot("settings-from-the-message")
    t.close_all()
    t.guest("systemctl --user start mochi-update.service; sleep 1")
    t.check("0.5.1" not in t.guest("makoctl list"), "it doesn't say so a second time")


def install(t):
    said = page(t, "0.5.1 is there")
    t.shot("there-is-one")
    t.check(any("0.5.1 is there" in w for w in said) and any("only a test" in w for w in said), "Settings shows the new version, and what is new in it", said[:30])
    shell = t.guest("systemctl --user show -P MainPID mochi-shell")
    began = time.time()

    def press():
        t.set("Install 0.5.1", 1)
        t.shot("installing")
        until(t, "true", lambda _w: any("It is installed" in w for w in words(t)), 200)
        t.pause(2)
    t.step("Install it", "A few megabytes. No password: only what is signed with Mochi's key is accepted", press)
    seen(t, "that took", f"{time.time() - began:.0f} s")
    t.shot("installed")
    t.check(any("It is installed" in w for w in words(t)), "Settings says that it is installed", words(t)[:12])
    until(t, "cat $XDG_RUNTIME_DIR/mochi-shell-is", lambda w: "0.5.1" in w, 30)
    t.check(version(t) == ["0.5.1", "0.5.1", "0.5.1"], "the package, its files, and the bar and dock that run are the new ones", version(t))
    t.check(t.guest("systemctl --user show -P MainPID mochi-shell") != shell, "bar and dock have started anew by themselves")
    t.close_all()
    t.pause(1)
    t.shot("desktop-after")
    said = root(t, "tail -1 /etc/mochi/lowram.conf; ls /etc/mochi; tail -1 /etc/mochi/lowram.conf.rpmnew; tail -1 /etc/sysctl.d/90-mochi-memory.conf; rpm -V mochi-desktop; cat /etc/os-release | grep PRETTY")
    t.check(said.startswith("# mine") and "lowram.conf.rpmnew" in said, "what the person changed stays, the new one lies beside it", said)
    t.check(said.count("(as it comes with 0.5.1)") == 2, "what nobody changed is the new one", said)
    t.check('PRETTY_NAME="Mochi OS 0.5.1"' in said, "the system calls itself by the new number", said)
    said = root(t, "restorecon -nRv /usr/bin /usr/share/mochi /usr/share/polkit-1 /usr/libexec/mochi /usr/lib/systemd /etc 2>&1 | head -8")
    t.check("Would relabel" not in said, "SELinux: every new file has its right label", said)
    said = t.guest("hyprctl configerrors; systemctl --failed --no-legend --plain; systemctl --user --failed --no-legend --plain")
    t.check(not said.strip(), "Hyprland and systemd have nothing to complain about", said)
    kinds = [s["kind"] for s in states(t)["states"]]
    t.check(kinds[:1] == ["update"], "the state before it was remembered", kinds)
    said = t.guest("mochi-update")
    t.check("0.5.1: the newest there is" in said, "and in the terminal: the newest there is", said)


def stranger(t):
    source(t, "bad")
    said = page(t, "0.5.2 is there")

    def press():
        t.set("Install 0.5.2", 1)
        until(t, "true", lambda _w: any("It didn't work" in w for w in words(t)), 200)
        t.pause(2)
        t.shot("refused")
    t.step("Not from strangers", "Somebody else's package lies in the update source", press)
    said = words(t)
    t.check(any("It didn't work" in w for w in said), "it isn't accepted, and Settings says so", said[:12])
    t.check(version(t)[:2] == ["0.5.1", "0.5.1"], "nothing has changed", version(t))
    said = root(t, "dnf -y upgrade --refresh --repo=mochi 2>&1 | tail -6; rpm -q mochi-desktop")
    t.check("mochi-desktop-0.5.1" in said.splitlines()[-1], "dnf refuses it as well", said)
    source(t, "good")
    t.close_all()


def accident(t):
    root(t, "rm -f /usr/bin/mochi-settings; echo broken > /usr/share/mochi/python/mochishell/dock.py")
    look = "rpm -V mochi-desktop | grep -v ' c /etc/'; echo ok"             # (in /etc: what this test and "the person" have changed)
    before = root(t, look)
    t.check("mochi-settings" in before and "dock.py" in before, "two files of Mochi are broken", before)
    said = t.guest("mochi-update repair", 200)
    after = root(t, look)
    t.check("as it came" in said and after == "ok", "mochi-update repair puts them back", (said, after))
    t.check(root(t, "tail -1 /etc/mochi/lowram.conf") == "# mine", "and leaves the person's own settings alone")


def back(t):
    s = states(t)
    name = [x["name"] for x in s["states"] if x["kind"] == "update"][-1]               # the oldest: before the update
    said = root(t, f"mochi-earlier back {name}", 200)
    t.check(again(t), "the PC starts with the state from before the update", said)
    t.shot("the-old-one")
    t.check(version(t)[:2] == [t.first, t.first.replace("~", "-")], "the version from before is back, package and files", version(t))
    said = t.guest("cat ~/Documents/mine.txt; systemctl --failed --no-legend --plain; mochi-update")
    t.check(said.startswith("mine") and "0.5.1 is there" in said, "the person's file is there, and Mochi offers the update again", said)
    source(t, "good")
    said = t.guest("mochi-update install", 200)
    t.check("0.5.1: installed" in said, "in the terminal: mochi-update install", said)
    t.check(again(t), "after a restart the new version is there")
    t.check(version(t) == ["0.5.1"] * 3, "all of it", version(t))


PARTS = [("installed", "As installed", installed), ("message", "The message", message), ("install", "Install it", install), ("stranger", "A stranger", stranger),
         ("accident", "An accident", accident), ("back", "Go back, and forward", back)]


def scene(t):
    t.starts = 0
    t.close_all()
    for name, fn in chosen(PARTS):
        part(t, name, fn)
