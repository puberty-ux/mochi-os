"""The audit after Phase 7: the live ISO from the inside, on a PC with Secure Boot switched on.

  Secure Boot    is it really on, and does the kernel know?
  The files      everything in rootfs/: is it there, unchanged, root's, with clean rights and Fedora's SELinux labels? Is every package signed?
  The network    who listens, and what does the firewall let through?
  Memory         compressed memory, and Low-RAM mode twice in a row: does everything come back?
  The AI engine  where it listens, and what it leaves behind when a model goes and when it ends"""
import hashlib
import json
import os
import re
import shlex
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "../../.."))
sys.path[:0] = [HERE, os.path.join(HERE, "../laptop")]
from host import buds, hand_over, laptop, sudo  # noqa: E402
from phase0 import part, say, seen, share  # noqa: E402

FIRMWARE = "secure"
MODEL = "smollm2:135m"
LIVE_CHANGES = {"/etc/greetd/config.toml"}                # the live start writes its own (no password)
LOOK = r'''
import hashlib, os, stat
seen = set()
for line in open("/tmp/rootfs.list"):
    mode, sha, path = line.rstrip("\n").split(" ", 2)
    try:
        st = os.lstat(path)
    except OSError:
        print("missing", path)
        continue
    if stat.S_IMODE(st.st_mode) != int(mode, 8):
        print(f"rights {stat.S_IMODE(st.st_mode):o} instead of {mode}", path)
    if (st.st_uid, st.st_gid) != (0, 0):
        print(f"belongs to {st.st_uid}:{st.st_gid}", path)
    with open(path, "rb") as f:
        if hashlib.sha256(f.read()).hexdigest() != sha:
            print("changed", path)
    folder = os.path.dirname(path)
    while folder != "/" and folder not in seen:
        seen.add(folder)
        st = os.stat(folder)
        if st.st_uid != 0 or st.st_mode & 0o022:
            print(f"folder {stat.S_IMODE(st.st_mode):o} of {st.st_uid}:{st.st_gid}", folder)
        folder = os.path.dirname(folder)
'''


def root(t, script, seconds=100):
    t.guest("cat > /tmp/r.sh <<'ROOT'\n" + script + "\nROOT")
    said = t.guest(f"{sudo(t)} true 2> /dev/null; {sudo(t)} bash /tmp/r.sh 2>&1", seconds)          # the first time sudo lectures
    return re.sub(r"\[sudo\] password for \w+: ?", "", said).strip()


def is_on(t):
    said = say(t, "Secure Boot", "mokutil --sb-state; cat /sys/kernel/security/lockdown; cat /proc/cmdline; cat /sys/class/graphics/fb0/virtual_size; ls /dev/dri")
    t.check("SecureBoot enabled" in said, "Secure Boot is on", said.splitlines()[0])
    t.check("[integrity]" in said or "[confidentiality]" in said, "and the kernel guards itself accordingly", said.splitlines()[1:2])


def files(t, allowed=()):
    """Everything in rootfs/ of the commit that this runs with."""
    lines = []
    for line in subprocess.run(["git", "-C", ROOT, "ls-files", "-s", "rootfs"], capture_output=True, text=True, check=True).stdout.splitlines():
        mode, _blob, rest = line.split(None, 2)
        path = rest.split("\t", 1)[1]
        with open(os.path.join(ROOT, path), "rb") as f:
            lines.append(f"{'755' if mode == '100755' else '644'} {hashlib.sha256(f.read()).hexdigest()} /{path.removeprefix('rootfs/')}")
    with open(os.path.join(t.serve, "rootfs.list"), "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(t.serve, "look.py"), "w") as f:
        f.write(LOOK)
    t.guest(f"cd /tmp; curl -s -O {t.share}/rootfs.list; curl -s -O {t.share}/look.py")
    found = [ln for ln in root(t, "python3 /tmp/look.py").splitlines() if not (ln.startswith("changed ") and ln.split(" ", 1)[1] in allowed)]
    t.check(not found, f"all {len(lines)} files of rootfs/ are there: unchanged, root's, 0644 or 0755", "; ".join(found[:8]))
    # Whose are they besides? What a package brings, its next update brings again, unless the package itself calls it a setting ("cn": config, noreplace).
    said = root(t, "while read -r _ _ p; do o=$(rpm -qf --qf '%{NAME}' \"$p\" 2>/dev/null) && echo \"$(rpm -q --qf '[%{FILENAMES} %{FILEFLAGS:fflags}\\n]' $o | awk -v p=\"$p\" '$1 == p {print $2; exit}') $o $p\"; done < /tmp/rootfs.list")
    mine = [ln for ln in said.splitlines() if ln.split(" ", 2)[1] == "mochi-desktop"]
    lost = [ln for ln in said.splitlines() if ln not in mine and not ln.startswith("cn")]
    seen(t, "Mochi's files that belong to its own package", f"{len(mine)} of {len(lines)}")
    seen(t, "that another package has, too", "; ".join(ln for ln in said.splitlines() if ln not in mine) or "none")
    t.check(not lost, "an update of Fedora's overwrites none of them", "; ".join(lost))
    wrong = root(t, "restorecon -nR -v /etc /usr /var /boot /root /opt /srv /home 2>/dev/null | grep -E '^Would relabel'").splitlines()
    print("\n".join(wrong[:60]), flush=True)
    t.check(not wrong, "every file has the SELinux label that Fedora's rules give it", f"{len(wrong)}: " + "; ".join(w.removeprefix("Would relabel ") for w in wrong[:4]))
    said = root(t, "getenforce; journalctl -b --no-pager -o cat _TRANSPORT=audit 2>/dev/null | grep -E 'avc: +denied' | sed -E 's/.*denied +(\\{[^}]*\\}).*comm=\"?([^\" ]*)\"?.*scontext=[^:]*:[^:]*:([^:]*).*tcontext=[^:]*:[^:]*:([^:]*).*tclass=([a-z_]*).*/\\2: \\1 \\3 -> \\4 \\5/' | sort | uniq -c | sort -rn | head -20").splitlines()
    t.check(said[:1] == ["Enforcing"], "SELinux is on", said[:1])
    seen(t, "what SELinux has refused since the start", "; ".join(said[1:]) or "nothing")
    said = root(t, "find / -xdev \\( -path /proc -o -path /sys -o -path /tmp \\) -prune -o -perm -0002 ! -type l ! -perm -1000 -print 2>/dev/null | head -20; echo ---; "
                   "find / -xdev -type f -perm /6000 -print0 2>/dev/null | xargs -0 rpm -qf 2>&1 | grep 'not owned' | head; echo ---; "
                   "rpm -Va --nomtime --nofiledigest --nosize --nolinkto --nordev --noscripts --nodeps 2>/dev/null | grep -vE '^missing' | head -30")
    parts = [p.strip() for p in said.split("---")]
    t.check(not parts[0], "nothing that everybody may write to, except the usual sticky folders", parts[0])
    t.check(not parts[1], "every program that runs with more rights comes from a package", parts[1])
    seen(t, "rights and owners that differ from what the packages say", parts[2] or "none")
    said = root(t, "rpm -qa --qf '%{NAME} %|RSAHEADER?{%{RSAHEADER:pgpsig}}:{%|OPENPGP?{%{OPENPGP}}:{(none)}|}|\\n' | grep -v ^gpg-pubkey | sed -E 's/.*Key ID //; s/.*[Ff]ingerprint:? //' | sort | uniq -c | sort -rn | head; echo ---; rpm -qa --qf '%{NAME} %|RSAHEADER?{y}:{%|OPENPGP?{y}:{%|SIGPGP?{y}:{NO}|}|}|\\n' | grep ' NO$' | grep -v ^gpg-pubkey; echo ---; rpmkeys --list 2>/dev/null || rpm -qa gpg-pubkey --qf '%{version} %{summary}\\n'")
    keys, unsigned, known = (p.strip() for p in said.split("---"))
    # (Mochi's own was made together with this ISO. It gets its signature when it goes out as an update.)
    t.check(unsigned in ("", "mochi-desktop NO"), "every package on the system is signed, except Mochi's own", unsigned)
    t.check("mochi" in known.lower().replace("puberty-ux/mochi-os", ""), "among the trusted keys is Mochi's, for its updates", "")
    seen(t, "by whom", keys)
    seen(t, "keys that the system trusts", known)
    t.check("sdegler" in known, "among them the one of the repository that Hyprland comes from", "")
    seen(t, "what comes from there", root(t, "rpm -qa --qf '%{NAME} %|RSAHEADER?{%{RSAHEADER:pgpsig}}:{-}|\\n' | grep -i c043104207862204 | cut -d' ' -f1 | sort | tr '\\n' ' '"))


def network(t):
    said = root(t, "ss -Hltnup | awk '{print $1, $5, $7}' | sort -u; echo ---; firewall-cmd --get-default-zone; firewall-cmd --list-all | grep -E 'services|ports|interfaces'")
    listen, wall = (p.strip() for p in said.split("---"))
    open_ones = [ln for ln in listen.splitlines() if not re.search(r" (127\.|\[::1\]|\[::ffff:127)", ln)]
    seen(t, "who listens for others", "; ".join(open_ones) or "nobody")
    seen(t, "what the firewall lets through", " ".join(wall.split()))


def software(t):
    """Software was opened once on the USB stick, and from then on it fetched updates into the memory and said that they were ready. (Found in the exam of 0.5's first ISO.)"""
    if "rd.live.image" not in t.guest("cat /proc/cmdline"):
        return
    said = t.guest("gsettings get org.gnome.software allow-updates; gsettings get org.gnome.software download-updates")
    t.check(said.split() == ["false", "false"], "on the USB stick Software fetches no updates by itself", said)


def memory(t):
    software(t)
    said = say(t, "compressed memory", "zramctl --noheadings --output NAME,ALGORITHM,DISKSIZE,DATA,COMPR; swapon --noheadings --show=NAME,PRIO,SIZE; sysctl vm.swappiness vm.page-cluster; free -m | sed -n 2p")
    t.check(re.search(r"zram0\s+zstd", said) and "vm.swappiness = 180" in said, "compressed memory: zstd, as set", " ".join(said.split())[:150])
    services = "systemctl list-units --state=active --plain --no-legend --type=service,socket,timer | awk '{print $1}' | sort > /tmp/{0}; systemctl --user list-units --state=active --plain --no-legend --type=service,socket | awk '{{print $1}}' | sort > /tmp/{0}.user"
    t.guest("systemctl --user start obex.service; sleep 1; " + services.replace("{0}", "before").replace("{{", "{").replace("}}", "}"))
    effects = "for o in animations:enabled decoration:blur:enabled decoration:shadow:enabled; do hyprctl getoption $o -j | python3 -c 'import json,sys; d=json.load(sys.stdin); print(int(d.get(\"int\", d.get(\"bool\", -1))), end=\" \")'; done"
    first = t.guest(effects)
    t.guest("mochi-lowram on; mochi-lowram on")
    boosted = t.guest(effects)
    t.guest("hyprctl reload config-only; sleep 1")                                   # what Settings does after every change
    after = t.guest(effects)
    t.guest("mochi-lowram off; sleep 3; " + services.replace("{0}", "after").replace("{{", "{").replace("}}", "}"))
    back = t.guest(effects)
    gone = t.guest("(comm -23 /tmp/before /tmp/after; comm -23 /tmp/before.user /tmp/after.user) | grep -vE '^(systemd-(hostnamed|localed|timedated)|fprintd|packagekit|dnf5daemon)'")     # those end by themselves when nobody asks them
    t.check(not gone, "Low-RAM mode, switched on twice and off once: every service is back", gone)
    t.check(boosted.split() == ["0", "0", "0"] and back == first, "its effects are off meanwhile, and back afterwards", (first, boosted, back))
    t.check(after == boosted, "and they stay off when something is changed in Settings meanwhile", (boosted, after))
    seen(t, "state", t.guest("mochi-lowram status | head -1"))


def tools(t):
    t.share_port = int(t.share.rpartition(":")[2])
    share(t, "ask_shell.py")
    say(t, "handed over", "true " + shlex.quote(hand_over(t)))
    laptop(t, "wifi", "/tmp/laptop/mac80211_hwsim.ko.xz")
    buds(t)
    time.sleep(6)
    ask = lambda cmd: json.loads(t.guest(cmd) or "{}")
    for state in ("off", "on"):
        t.guest(f"nmcli radio wifi {state}; sleep 2")
        st = ask("mochi-net status --json")
        t.check(st["wifi_enabled"] == (state == "on"), f"mochi-net knows that somebody else switched Wi-Fi {state}", t.guest("mochi-net status | head -2"))
        t.guest(f"bluetoothctl power {state} >/dev/null; sleep 1.5")
        st = ask("mochi-bt status --json")
        t.check([a["powered"] for a in st["adapters"]] == [state == "on"], f"mochi-bt knows that somebody else switched Bluetooth {state}", t.guest("mochi-bt status | head -2"))
    # A router that got its power just now: whoever asks has to hear of it. (Wi-Fi off held the pretend routers' radios off, too: they start anew.)
    for name in ("HomeNet", "Cafe", "Neighbours"):
        laptop(t, "router", name, "off")
    laptop(t, "router", "HomeNet", "on")
    before = t.guest("sleep 2; nmcli -t -f SSID dev wifi list --rescan yes; sleep 6; nmcli -t -f SSID dev wifi list --rescan no")
    laptop(t, "router", "Cafe", "on")
    # (The pretend router looks around itself for some seconds before it begins to send.)
    air = root(t, "for i in $(seq 80); do grep -q AP-ENABLED /run/mochi-laptop/Cafe.log && break; sleep .25; done; grep -o AP-ENABLED /run/mochi-laptop/Cafe.log")
    t.check("AP-ENABLED" in air, "the second pretend router sends", air)
    # A look around takes four seconds here. NetworkManager may be in the middle of one that has passed the router's channel already, and that one counts, too:
    # what mochi-net shows ended after the question, but may have begun shortly before. (A real router needs half a minute to start.)
    time.sleep(5)
    ms = "$(( ($(date +%s%N)-s)/1000000 ))"
    said = t.guest(f"echo \"known: $(nmcli -t -f SSID dev wifi list --rescan no | tr '\\n' ' ')\"; s=$(date +%s%N); mochi-net wifi; echo \"took {ms} ms\"; "
                   f"for i in $(seq 40); do nmcli -t -f SSID dev wifi list --rescan no | grep -q Cafe && break; sleep .1; done; echo \"NetworkManager's list has it after {ms} ms\"")
    seen(t, "in range before", before)
    known, answer = said.split("\n", 1)
    t.check("Cafe" in answer.split("took")[0], "mochi-net wifi finds a router that began to send five seconds ago", said)
    seen(t, "NetworkManager knew it before anybody asked", "yes, by chance" if "Cafe" in known else "no")
    t.guest("wpctl set-volume @DEFAULT_AUDIO_SINK@ 37%; wpctl set-mute @DEFAULT_AUDIO_SINK@ 1; sleep .5")
    out = ask("mochi-sound status --json")["outputs"][0]
    t.check((out["volume"], out["muted"]) == (37, True), "mochi-sound knows what somebody else did to the volume", (out["volume"], out["muted"]))
    t.guest("wpctl set-mute @DEFAULT_AUDIO_SINK@ 0")


# anon: what really is in memory and can't be thrown away. (The rest is a copy of what is on the disk: free, as soon as somebody wants it.)
ENGINE = ("echo procs $(pgrep -c -x ollama || true) $(pgrep -c -f 'ollama runner' || true); echo mem $(( $(sed -n 's/^anon //p' /sys/fs/cgroup/system.slice/ollama.service/memory.stat 2>/dev/null || echo 0) / 1048576 )); "
          "echo listen $(ss -Hltn 'sport = :11434' | awk '{print $4}')")


def engine(t):
    before = t.guest(ENGINE)
    t.check("procs 0 0" in before and before.endswith("listen"), "the engine is off until somebody wants it", before)
    say(t, "start", "mochi-ai start; systemctl show ollama -p Environment | tr ' ' '\\n' | grep -E 'HOST|KEEP|LOADED'")
    on = t.guest(ENGINE)
    t.check(re.search(r"listen 127\.0\.0\.1:11434$", on), "it listens on this PC only", on)
    t.guest(f"systemd-run --user --unit=pull --collect sh -c 'mochi-ai pull {MODEL} > /tmp/pull.log 2>&1; echo ended >> /tmp/pull.log'")
    for _ in range(80):
        if "ended" in t.guest("tail -1 /tmp/pull.log"):
            break
        time.sleep(4)
    say(t, "the model", "cat /tmp/pull.log | tail -4; mochi-ai status | tail -5")
    t.guest(f"systemd-run --user --unit=ask1 --collect sh -c 'mochi-ai ask {MODEL} \"Say hello.\" > /tmp/ask.log 2>&1; echo ended >> /tmp/ask.log'")
    for _ in range(60):
        if "ended" in t.guest("tail -1 /tmp/ask.log"):
            break
        time.sleep(3)
    seen(t, "it answers", t.guest("head -c 200 /tmp/ask.log"))
    full = t.guest(ENGINE)
    t.guest("mochi-ai unload; sleep 3")
    empty = t.guest(ENGINE)
    t.check("procs 1 1" not in on and " 0\n" in empty, "a model that is let go: its program ends", (full, empty))
    seen(t, "memory of the engine in MB: started, with the model, without it", [re.search(r"mem (\d+)", x)[1] for x in (on, full, empty)])
    t.guest("mochi-ai stop; sleep 2")
    end = t.guest(ENGINE)
    t.check("procs 0 0" in end and "mem 0" in end and end.endswith("listen"), "switched off: no program, no memory, nobody listens", end)


def fuzzel(t):
    said = t.guest("readlink /etc/xdg/fuzzel/fuzzel.ini; grep -c Geist /etc/xdg/fuzzel/fuzzel.ini")
    t.check(said.split() == ["/usr/share/mochi/fuzzel.ini", "1"], "a file that a package brings, too, is Mochi's again after every start", said)


PARTS = (("Secure Boot", is_on), ("The files", lambda t: files(t, LIVE_CHANGES)), ("A shared file", fuzzel), ("The network", network), ("Memory", memory), ("The AI engine", engine))


def scene(t):
    t.close_all()
    for name, fn in PARTS:
        part(t, name, fn)
