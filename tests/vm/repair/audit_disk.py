"""The audit after Phase 7: what the installer leaves on the disk, with Secure Boot on.

  Starting       from the disk, with Secure Boot
  Left over      nothing of the live session: its person, its login without a password, its rules
  The files      Mochi's own are all there, unchanged, root's, with the right labels"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [HERE]
from audit_live import files, is_on, memory, network, root  # noqa: E402
from phase0 import part, say, seen  # noqa: E402

INSTALLED, FIRMWARE = True, "secure"


def left_over(t):
    said = root(t, "getent passwd liveuser; ls -d /home/liveuser /etc/polkit-1/rules.d/49-mochi-live-installer.rules /run/mochi/live-no-password /.liveimg-configured /etc/sudoers.d/*live* 2>/dev/null; "
                   "grep -l initial_session /etc/greetd/config.toml; grep -rl liveuser /etc /usr/lib/systemd /var/lib/AccountsService 2>/dev/null | grep -v -E '/etc/(services|selinux)'; grep vartmp /etc/fstab; grep -rl NOPASSWD /etc/sudoers.d 2>/dev/null")
    t.check(not said, "nothing of the live session is on the disk", said)
    say(t, "accounts", "getent passwd | awk -F: '$3 == 0 || $3 >= 1000 {print}'; id; ls -la /home")
    said = root(t, "passwd -S root; passwd -S mochi; echo ---; systemctl show livesys livesys-late -p ConditionResult,ActiveState; echo ---; systemctl is-enabled sshd greetd ollama dnf-makecache.timer mochi-identity systemd-oomd 2>&1 | tr '\\n' ' '")
    accounts, live, on = (p.strip() for p in said.split("---"))
    t.check(accounts.splitlines()[0].split()[1] in ("L", "LK"), "root has no password to log in with", accounts)
    t.check("ConditionResult=yes" not in live, "the live setup isn't even started here", " ".join(live.split()))
    seen(t, "switched on: sshd greetd ollama dnf-makecache mochi-identity oomd", on)
    said = say(t, "the installer in the app list", "grep -E '^(NoDisplay|Name)=' /usr/share/applications/liveinst.desktop; rpm -qa 'anaconda*' livesys-scripts dracut-live --qf '%{NAME} %{SIZE}\\n'")
    t.check("NoDisplay=true" in said, "the app list doesn't offer to install Mochi again", said.splitlines()[:2])
    say(t, "the disk", "cat /etc/fstab; findmnt -no FSTYPE,OPTIONS /; cat /proc/cmdline; efibootmgr 2>/dev/null; ls /boot/efi/EFI /boot/loader/entries 2>&1; systemctl --failed --no-legend; hostnamectl | head -12")


PARTS = (("Secure Boot", is_on), ("Left over", left_over), ("The files", files), ("The network", network), ("Memory", memory))


def scene(t):
    t.close_all()
    for name, fn in PARTS:
        part(t, name, fn)
