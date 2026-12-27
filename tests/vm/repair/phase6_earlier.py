"""Phase 6, second half: earlier states of the system, on a Mochi that was installed on a disk (Btrfs, the installer's own choice).

  Remember       by hand in Settings; and by itself, when dnf and when Software's own service install something
  Go back        with the mouse: the program is gone, the person's file is still there
  And forward    to the state before going back
  A kernel       the system starts with another kernel, and the old one is gone from /boot: going back makes it anew"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from phase0 import part, say, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase5_truth import chosen  # noqa: E402
from phase6_care import until  # noqa: E402
from phase6_nvidia import again, password, root  # noqa: E402

INSTALLED = True
OLD = "7.2.11-300.fc45"                                  # the kernel that Fedora 45 came with: in the repository "fedora" for good


def states(t):
    return json.loads(root(t, "mochi-earlier list --json"))


def page(t):
    tour(t, "open_settings")(t, "updates")
    until(t, "true", lambda _w: any("Remember by itself" in s or "Not on this PC" in s or "next start" in s for s in t.settings_say("look:")["says"]), 30)
    return t.settings_say("look:")


def remember(t):
    say(t, "the disk", "lsblk -f; findmnt -no SOURCE,FSTYPE,OPTIONS / /home /boot; rpm -q libdnf5-plugin-actions; cat /etc/dnf/libdnf5-plugins/actions.d/mochi.actions | tail -1; df -h / /boot | cat")
    s = page(t)
    t.shot("updates")
    t.check(any("Remember by itself" in w for w in s["says"]), "the installer's disk can do it", s["says"][:40])

    def by_hand():
        t.set("Remember it", 1)
        until(t, "true", lambda _w: any("Remembered by hand" in w for w in t.settings_say("look:")["says"]), 25)
        t.pause(1.5)
    t.step("Earlier states", "Remember the system as it is. It takes a second, and asks for no password", by_hand)
    now = states(t)
    t.check([s["kind"] for s in now["states"]] == ["hand"], "remembered by hand", now)
    t.hand = now["states"][0]["name"]
    t.guest("echo mine > ~/Documents/mine.txt")
    said = root(t, "time dnf -y install cowsay 2>&1 | tail -3; rpm -q cowsay; echo changed > /etc/mochi-test", 200)
    now = states(t)
    t.check([s["kind"] for s in now["states"]] == ["update", "hand"], "dnf installs something: the state before it is remembered by itself", (now, said))
    first = now["states"][0]["name"]
    said = root(t, f"mochi-earlier forget {first}; dnf -y install dnf5daemon-client > /dev/null 2>&1; mochi-earlier forget $(mochi-earlier list | awk '/Before an installation or update/{{print $1; exit}}'); "
                "dnf5daemon-client --assumeyes install sl 2>&1 | tail -2; rpm -q sl", 200)
    now = states(t)
    t.check([s["kind"] for s in now["states"]] == ["update", "hand"], "so does the service that Software uses", (now, said))
    seen(t, "how much room they take", root(t, "df -h / | tail -1; btrfs filesystem du -s /run 2>/dev/null | tail -1"))


def go_back(t):
    s = page(t)
    t.shot("states")
    name = [n for n in s["names"] if n.startswith("Go back to")]
    seen(t, "what can be pressed", name)

    def ask():
        t.set(next(n for n in name if "by hand" in n), 1.5)      # the one from before everything
        t.pause(1.5)
        t.shot("asks")
        t.set("Go back", 1)
        password(t, 3)
        until(t, "true", lambda _w: any("Restart now?" in w for w in t.settings_say("look:")["dialog"]), 150)
        t.pause(1)
        t.shot("ready")
    t.step("Going back", "What it undoes, what stays, and the way back from there", ask)
    here = t.guest("rpm -q cowsay; cat /etc/mochi-test")
    t.check("changed" in here and "not installed" not in here, "the running system isn't touched", here)
    t.set("Restart", 2)
    t.check(again(t), "the PC starts with the earlier state")
    said = t.guest("rpm -q cowsay sl; cat /etc/mochi-test; cat ~/Documents/mine.txt; systemctl --failed --no-legend --plain; findmnt -no SOURCE /")
    t.check("cowsay is not installed" in said and "sl is not installed" in said and "No such file" in said, "what was installed and set since then is gone", said)
    t.check("mine" in said, "the person's own file is there", said)
    now = states(t)
    t.check([s["kind"] for s in now["states"]][:1] == ["back"] and not now["restart"], "the state before going back is remembered, too", now)


def forward(t):
    name = states(t)["states"][0]["name"]
    said = root(t, f"mochi-earlier back {name}", 200)
    s = page(t)
    t.shot("waits-for-restart")
    t.check(any("next start" in w for w in s["says"]), "Settings says that it waits for a restart", (said, s["says"]))
    t.guest("(sleep 1; systemctl reboot) > /dev/null 2>&1 &")
    t.check(again(t), "it starts again")
    said = t.guest("rpm -q cowsay; cat /etc/mochi-test; cat ~/Documents/mine.txt")
    t.check("changed" in said and "not installed" not in said and "mine" in said, "forward again: everything is back", said)


def kernel(t):
    now = t.guest("uname -r")
    before = [s["name"] for s in states(t)["states"] if s["kind"] == "hand"][0]
    say(t, "another kernel", f"echo {t.word} | sudo -S -p '' dnf -y install kernel-{OLD} kernel-core-{OLD} kernel-modules-{OLD} 2>&1 | tail -3", 400)
    root(t, f"grub2-set-default $(basename /boot/loader/entries/*{OLD}*.conf .conf); sed -i '/^options/{{/mochi.session/!s/$/ mochi.session=hyprland/}}' /boot/loader/entries/*{OLD}*.conf; (sleep 1; systemctl reboot) > /dev/null 2>&1 &")
    t.check(again(t), "it starts with the other kernel")
    t.check(OLD in t.guest("uname -r"), "it runs with the kernel that Fedora 45 came with", t.guest("uname -r"))
    gone = root(t, f"dnf -y remove 'kernel*-{now.rsplit('.', 1)[0]}' 2>&1 | tail -2; ls /boot /boot/loader/entries", 300)
    t.check(f"vmlinuz-{now}" not in gone, "the kernel from before is gone from /boot", gone)
    said = root(t, f"time mochi-earlier back {before} 2>&1; ls /boot/loader/entries /boot; grep -h ^options /boot/loader/entries/*.conf; grub2-editenv - list", 400)
    t.check(f"vmlinuz-{now}" in said and f"{OLD}.x86_64.conf" not in said, "going back made its files and its line in the menu anew, and took the other one out", said)
    t.guest("(sleep 1; systemctl reboot) > /dev/null 2>&1 &")
    t.check(again(t), "it starts with the state from the very beginning")
    said = t.guest("uname -r; rpm -q cowsay; cat ~/Documents/mine.txt; systemctl --failed --no-legend --plain")
    t.check(now in said and "cowsay is not installed" in said and "mine" in said, "with its own kernel, without the programs, and with the person's file", said)
    s = states(t)
    seen(t, "what is remembered in the end", [(x["kind"], x["kernels"]) for x in s["states"]])
    root(t, "for s in $(mochi-earlier list | awk '{print $1}'); do mochi-earlier forget $s; done")
    left = root(t, "mochi-earlier list; ls /boot | grep vmlinuz")
    t.check(OLD not in left, "all forgotten: nothing is left of the kernel that nobody has any more", left)


PARTS = (("Remember", remember), ("Go back", go_back), ("And forward", forward), ("A kernel", kernel))


def scene(t):
    t.starts, t.hand = 0, None
    t.close_all()
    for name, fn in chosen(PARTS):
        part(t, name, fn)
