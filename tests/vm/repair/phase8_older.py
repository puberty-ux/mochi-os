"""Phase 8: a PC with an older Mochi (0.5-test9), whose files were copied and belong to no package, gets Mochi's updates with the three lines of
docs/UPDATES.md. (Needs an ISO from before the package, played as it is, and TEST_UPDATE: tests/vm/make-test-update.sh.)

With "parts": "real" in run.json nothing is replaced: the lines as they stand there, the project at GitHub, and the version that is published."""
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from phase0 import part, seen  # noqa: E402
from phase6_nvidia import reboot, root  # noqa: E402

INSTALLED = True
REPO = os.path.join(HERE, "../../..")
with open(os.path.join(HERE, "run.json"), encoding="utf-8") as file:
    REAL = json.load(file).get("parts") == "real"
with open(os.path.join(REPO, "rootfs/usr/share/mochi/version"), encoding="utf-8") as file:
    NEW = file.read().strip() if REAL else "0.5.1"


def lines(t):
    """The very lines of the document; only the addresses are those of this test."""
    with open(os.path.join(REPO, "docs/UPDATES.md"), encoding="utf-8") as fh:
        said = re.search(r"## An older Mochi.*?```sh\n(.*?)```", fh.read(), re.S)[1]
    if not REAL:
        main = "https://raw.githubusercontent.com/puberty-ux/mochi-os/main/rootfs/etc/"
        said = said.replace(main + "pki/rpm-gpg/RPM-GPG-KEY-mochi-os", f"{t.share}/update/test.pub").replace(main + "yum.repos.d/mochi.repo", f"{t.share}/update/mochi.repo")
        assert "githubusercontent" not in said, said
    return said.replace("sudo ", "").replace("dnf install", "dnf -y install")


def source(t):
    """The update source of this test, beside the PC."""
    shutil.copytree(os.path.join(REPO, "update"), os.path.join(t.serve, "update"))
    with open(os.path.join(REPO, "rootfs/etc/yum.repos.d/mochi.repo"), encoding="utf-8") as fh:
        repo = re.sub(r"(?m)^baseurl=.*", f"baseurl={t.share}/update/good/$releasever/", fh.read())
    with open(os.path.join(t.serve, "update", "mochi.repo"), "w", encoding="utf-8") as fh:
        fh.write(repo)


def older(t):
    if not REAL:
        source(t)
    said = root(t, "rpm -q mochi-desktop; cat /usr/share/mochi/version; echo '# mine' >> /etc/mochi/lowram.conf; echo '# mine too' >> /etc/greetd/config.toml; rpm -qf /usr/bin/mochi-shell")
    t.check("not installed" in said and "not owned" in said, "an older Mochi: its files belong to nobody", said)
    seen(t, "the lines", lines(t))
    said = root(t, f"set -e\n{lines(t)}", 600)
    seen(t, "dnf", said[-900:])
    said = root(t, "rpm -q mochi-desktop; cat /usr/share/mochi/version; rpm -V mochi-desktop; echo ---; tail -qn1 /etc/mochi/lowram.conf /etc/greetd/config.toml.before-mochi; echo ---; "
                   "rpm -qf /usr/bin/mochi-shell; grep PRETTY /etc/os-release; find /etc /usr -name '*.rpmnew' -o -name '*.rpmorig' -o -name '*.rpmsave'")
    seen(t, "afterwards", said)
    whole, mine, rest = (p.strip() for p in said.split("---"))
    t.check(whole.splitlines()[:2] == [f"mochi-desktop-{NEW}-1.fc45.noarch", NEW], "the new version is there, as a package", whole)
    t.check(not [w for w in whole.splitlines()[2:] if " c /etc/" not in w], "all its files are as they came", whole)
    t.check(mine.split("\n") == ["# mine", "# mine too"], "what the person changed in /etc stays; the login's file is Mochi's new one, and the old one lies beside it", mine)
    t.check(f"mochi-desktop-{NEW}-" in rest and f'"Mochi OS {NEW}"' in rest, "the programs belong to the package now", rest)
    t.check(reboot(t), "the PC starts with it")
    t.pause(4)
    t.shot("the-new-one")
    # The test's version leaves a note when bar and dock start. The published one doesn't: there the program that runs has to be younger than the package.
    young = "test $(stat -c %Y /proc/$(systemctl --user show -P MainPID mochi-shell)) -gt $(rpm -q --qf '%{INSTALLTIME}' mochi-desktop) && cat /usr/share/mochi/version"
    said = t.guest((young if REAL else "cat $XDG_RUNTIME_DIR/mochi-shell-is") + "; echo; systemctl --user is-active mochi-shell; systemctl --user is-enabled mochi-update.timer; systemctl --failed --no-legend --plain; "
                   "systemctl --user --failed --no-legend --plain; mochi-update")
    t.check(said.split()[:3] == [NEW, "active", "enabled"], "bar and dock are the new ones, and the daily look is on", said)
    t.check(f"{NEW}: the newest there is" in said, "and it knows that it is the newest", said)


def scene(t):
    t.starts = 0
    t.close_all()
    part(t, "An older Mochi", older)
