"""The audit after Phase 7: an update brings a Hyprland that doesn't get along with Mochi any more. On a Mochi that was installed on a disk.

  The key          an update of Hyprland's packages asks nobody anything
  The day after    the event that starts the desktop has another name now. Until 0.5-test8: a black screen, for ever, without a word
  Back             the state before the update: the full desktop
  Nothing comes    Hyprland runs, complains about nothing, and no desktop comes
  My own way       somebody's own setup that doesn't load Mochi's: nobody ends it, and logging out leads to the login screen"""
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from audit_live import root  # noqa: E402
from phase0 import part, say, seen  # noqa: E402
from phase7_recover import relogin, there  # noqa: E402

INSTALLED = True
SETUP, OWN, READY = "/usr/share/mochi/hypr/mochi.lua", "~/.config/hypr/hyprland.lua", "/usr/libexec/mochi/mochi-session-ready"
LOG = "~/.local/state/mochi/session.log"


def key(t):
    said = root(t, "rpmkeys --list | grep -c sdegler; systemd-run --quiet --wait --collect --pipe dnf -y reinstall hyprsunset 2>&1 | grep -iE 'import|key|complete|error|fail|reinstalling'", 100)
    t.check(said.startswith("1") and "mporting" not in said and "omplete" in said, "a package of Hyprland's is installed again: signature checked, no question about a key", said)
    said = root(t, "dnf -q repoquery --installed --qf '%{name} %{from_repo}\\n' 'hypr*' aquamarine kitty waybar 2>/dev/null | sort -u; dnf repoquery --available --latest-limit=1 --qf '%{name} %{reponame}\\n' kitty waybar 2>/dev/null")
    seen(t, "from where", said)
    t.check("kitty copr" not in said and "waybar copr" not in said, "and nothing that Fedora has itself would come from there")


def safe(t, words, picture):
    """The safe session came, and its first window says why."""
    said = t.guest(f"pgrep -a labwc; grep 'safe graphics session' {LOG}")
    t.check("labwc" in said and words in said, "the safe session comes instead of a black screen, and knows why", said)
    t.guest("pkill foot")                                # the test's own terminal stands in front of it
    time.sleep(3)
    t.shot(picture)
    t.check(t.guest("pgrep -f bin/mochi-shell || echo none") != "none" and t.guest("pgrep -f bin/mochi-welcome || echo none") != "none", "with bar and dock, and a window that says it")
    say(t, "the log", f"tail -8 {LOG}")


def day_after(t):
    root(t, f"cp {SETUP} {SETUP}.kept; sed -i 's/\"hyprland\\.start\"/\"desktop.start\"/' {SETUP}")
    t.check(relogin(t), "somebody logs in after the update: a desktop comes")
    t.helper()
    safe(t, "This version of Hyprland doesn't get along with Mochi", "day-after")


def back(t):
    root(t, f"mv {SETUP}.kept {SETUP}; restorecon {SETUP}")
    t.check(relogin(t), "the two get along again")
    t.helper()
    t.close_all()
    t.check(there(t), "and the full desktop is back")


def nothing_comes(t):
    # Under Hyprland the desktop never announces itself. (25 seconds of patience instead of 240, which it has in a PC without a graphics card.)
    root(t, f"mv {READY} {READY}.kept; printf '#!/bin/sh\\n[ -z \"$HYPRLAND_INSTANCE_SIGNATURE\" ] || exit 0\\nexec {READY}.kept\\n' > {READY}; chmod 755 {READY}; "
            "printf '#!/bin/sh\\nMOCHI_PATIENCE=25 exec /usr/bin/mochi-session\\n' > /usr/local/bin/mochi-session; chmod 755 /usr/local/bin/mochi-session")
    t.check(relogin(t), "somebody logs in, Hyprland shows nothing: after a while a desktop comes")
    t.helper()
    safe(t, "Hyprland started, but no desktop came", "nothing-comes")
    root(t, f"mv -f {READY}.kept {READY}; restorecon {READY}")


def own_way(t):
    t.guest(f"cp {OWN} ~/kept-own.lua; printf '%s\\n' 'hl.bind(\"SUPER + Return\", hl.dsp.exec_cmd(\"ptyxis --new-window\"))' > {OWN}")
    login = t.log_in.__globals__["login_there"] if hasattr(t.log_in, "__globals__") else None
    t.guest("(sleep 1; loginctl terminate-session $(loginctl list-sessions --no-legend | awk '$3 == \"" + t.login + "\" {print $1; exit}')) > /dev/null 2>&1 &")
    time.sleep(15)
    login(t)
    time.sleep(1.5)
    t.type(t.word + "\n", 1)
    time.sleep(45)                                       # longer than the patience
    t.shot("own-way")
    t.helper()
    said = t.guest("pgrep -c -x Hyprland; pgrep -c labwc; ls $XDG_RUNTIME_DIR/mochi | tr '\\n' ' '")
    t.check(said.splitlines()[:2] == ["1", "0"] and "own-way" in said, "somebody's own setup without Mochi's: after 45 seconds nobody has ended it", said)
    t.guest("(sleep 1; hyprctl dispatch 'hl.dsp.exit()') > /dev/null 2>&1 &")
    time.sleep(12)
    t.check(login(t, 60), "logging out of it leads to the login screen, not into the safe session")
    t.shot("own-way-out")


PARTS = (("The key", key), ("The day after", day_after), ("Back", back), ("Nothing comes", nothing_comes), ("My own way", own_way))


def scene(t):
    t.starts = 0
    t.close_all()
    for name, fn in PARTS:
        part(t, name, fn)
