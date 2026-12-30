"""Phase 8, after the release: an installed Mochi and the real update source at GitHub. Nothing is pretended here, neither the key nor the address."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from phase0 import part, seen  # noqa: E402
from phase1_drawing import tour  # noqa: E402
from phase6_care import until  # noqa: E402
from phase6_nvidia import root  # noqa: E402

INSTALLED = True


def real(t):
    seen(t, "where it looks", t.guest("grep -v '^#' /etc/yum.repos.d/mochi.repo; rpm -q --qf '%{NAME}-%{EVR} %|OPENPGP?{signed}:{not signed: from the ISO}|\\n' mochi-desktop"))
    said = t.guest("mochi-update; cat /usr/share/mochi/version", 60)
    t.check("the newest there is" in said, "it knows that it is the newest: the list at GitHub can be read", said)
    tour(t, "open_settings")(t, "updates")
    until(t, "true", lambda _w: any("newest" in s for s in t.settings_say("look:")["says"]), 40)
    t.shot("the-newest")
    t.check(any("newest" in s for s in t.settings_say("look:")["says"]), "Settings says so, too", t.settings_say("look:")["says"][:10])
    t.close_all()
    said = root(t, "dnf -y upgrade --refresh --repo=mochi 2>&1 | tail -5")
    t.check("Nothing to do" in said and not re.search("(?i)error|fail|404", said), "dnf reads the source, too, and has nothing to complain about", said)
    have = root(t, "dnf -q --repo=mochi repoquery --qf '%{full_nevra}\\n' mochi-desktop")
    seen(t, "what is in the source", have or "no package yet: the signing key isn't at GitHub")
    if not have:
        return
    root(t, "rm -f /usr/bin/mochi-settings")
    look = "rpm -V mochi-desktop; echo ok"
    broken = root(t, look)

    def repair():
        t.key("meta_l-ret", 5)
        t.type("mochi-update repair\n", 2)
        until(t, "ls /usr/bin/mochi-settings", lambda w: "No such" not in w, 120)
        t.pause(3)
    t.step("Repair", "A part of Mochi is gone. It is fetched from GitHub, and its signature is checked", repair)
    after = root(t, look)
    t.check("mochi-settings" in broken and after == "ok", "a missing file is fetched from GitHub, and everything is as it came", (broken, after))
    said = root(t, "rpm -q --qf '%|OPENPGP?{%{OPENPGP:pgpsig}}:{no signature}|\\n' mochi-desktop; dnf -y upgrade --refresh --repo=mochi 2>&1 | tail -3")
    t.check("no signature" not in said, "the package that is there now has Mochi's signature", said)


def scene(t):
    t.close_all()
    part(t, "The real source", real)
