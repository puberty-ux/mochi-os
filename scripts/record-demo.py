#!/usr/bin/env python3
"""Record Mochi OS demo videos in a QEMU virtual PC (use KVM: it is ~50x faster).

    scripts/record-demo.py ISO OUTDIR [--slow 12] [--fps 10] [--skip-boot] [--skip-scenes]

1. Boot film: a normal boot from the ISO (boot menu, splash, desktop).
2. Animation films: boot with mochi.session=hyprland (Hyprland with software
   rendering, as the VM has no 3D GPU), then press the real Mochi shortcuts one
   by one. Animations run SLOW times slower (Hyprland's own speed setting, max
   100 = 10 s) so the slow software renderer still yields plenty of frames, and
   each clip is sped back up by SLOW so it plays at real speed.
3. Inside the VM a helper script measures memory, checks the desktop portal and
   uploads Hyprland's logs (to OUTDIR/guest/).

Outputs: OUTDIR/clips/*.mp4, OUTDIR/mochi-demo.mp4 (all clips), OUTDIR/guest/,
OUTDIR/steps/*.png (a screenshot per step), OUTDIR/serial-*.log, OUTDIR/scenes.json.
Needs: qemu-system-x86_64, xorriso, ffmpeg, python3. Stdlib only.
"""
import argparse
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
SHARE_PORT = 8765


# ---------------------------------------------------------------- QEMU control
class QMP:
    def __init__(self, path, timeout=60):
        deadline = time.time() + timeout
        while True:
            try:
                self.sock = socket.socket(socket.AF_UNIX)
                self.sock.connect(path)
                break
            except OSError:
                if time.time() > deadline:
                    raise
                time.sleep(0.5)
        self.f = self.sock.makefile("rwb")
        self.lock = threading.Lock()
        self._read()
        self.cmd("qmp_capabilities")

    def _read(self):
        while True:
            line = self.f.readline()
            if not line:
                raise EOFError("QMP closed")
            msg = json.loads(line)
            if "event" not in msg:
                return msg

    def cmd(self, name, **args):
        with self.lock:
            req = {"execute": name}
            if args:
                req["arguments"] = args
            self.f.write(json.dumps(req).encode() + b"\n")
            self.f.flush()
            reply = self._read()
        if "error" in reply:
            raise RuntimeError(f"{name}: {reply['error']}")
        return reply.get("return")

    def key(self, spec, hold_ms=40):
        keys = [{"type": "qcode", "data": k} for k in spec.split("-")]
        self.cmd("send-key", keys=keys, **{"hold-time": hold_ms})

    def type(self, text, delay=0.06):
        for ch in text:
            self.key(char_key(ch))
            time.sleep(delay)

    def mouse_corner(self):
        # Park the pointer in the top-left corner (absolute position via the virtio
        # tablet): Hyprland focuses whatever is under the mouse.
        self.cmd("input-send-event", events=[
            {"type": "abs", "data": {"axis": "x", "value": 0}},
            {"type": "abs", "data": {"axis": "y", "value": 0}}])

    def shot(self, path, fmt="png"):
        self.cmd("screendump", filename=os.path.abspath(path), format=fmt)


NAMES = {" ": "spc", "-": "minus", "=": "equal", ".": "dot", ",": "comma", "/": "slash",
         ";": "semicolon", "'": "apostrophe", "\\": "backslash", "[": "bracket_left",
         "]": "bracket_right", "`": "grave_accent", "\n": "ret"}
SHIFTED = {"|": "backslash", "_": "minus", "+": "equal", ":": "semicolon", '"': "apostrophe",
           "<": "comma", ">": "dot", "?": "slash", "~": "grave_accent", "!": "1", "@": "2",
           "#": "3", "$": "4", "%": "5", "^": "6", "&": "7", "*": "8", "(": "9", ")": "0",
           "{": "bracket_left", "}": "bracket_right"}


def char_key(ch):
    if ch.isascii() and ch.isalpha():
        return ("shift-" + ch.lower()) if ch.isupper() else ch
    if ch.isdigit():
        return ch
    if ch in NAMES:
        return NAMES[ch]
    if ch in SHIFTED:
        return "shift-" + SHIFTED[ch]
    raise ValueError(f"no key for {ch!r}")


def read_ppm(path):
    with open(path, "rb") as fh:
        data = fh.read()
    parts, pos = [], 0
    while len(parts) < 4:
        while data[pos:pos + 1].isspace():
            pos += 1
        end = pos
        while not data[end:end + 1].isspace():
            end += 1
        parts.append(data[pos:end])
        pos = end
    pos += 1
    return int(parts[1]), int(parts[2]), data[pos:]


class Recorder(threading.Thread):
    """Screenshots at a fixed rate into the current segment folder, with wall-clock stamps."""

    def __init__(self, sock, fps):
        super().__init__(daemon=True)
        self.q = QMP(sock)
        self.period = 1.0 / fps
        self.dir = None
        self.n = 0
        self.lock = threading.Lock()
        self.quit = False

    def start_segment(self, folder):
        os.makedirs(folder, exist_ok=True)
        with self.lock:
            self.dir, self.n = folder, 0

    def stop_segment(self):
        with self.lock:
            self.dir = None

    def run(self):
        while not self.quit:
            t0 = time.time()
            with self.lock:
                folder = self.dir
            if folder:
                name = f"f{self.n:06d}.png"
                try:
                    self.q.shot(os.path.join(folder, name))
                    with open(os.path.join(folder, "frames.txt"), "a") as log:
                        log.write(f"{name} {t0:.3f}\n")
                    self.n += 1
                except (RuntimeError, EOFError, OSError):
                    pass
            time.sleep(max(0.0, self.period - (time.time() - t0)))


class VM:
    def __init__(self, workdir, iso, name, kernel=None, initrd=None, append=None, smp=4, mem=4096,
                 usb_image=None):
        self.dir = os.path.join(workdir, name)
        os.makedirs(self.dir, exist_ok=True)
        self.ctl_sock = os.path.join(self.dir, "ctl.sock")
        self.rec_sock = os.path.join(self.dir, "rec.sock")
        accel = ["-accel", "kvm", "-cpu", "host"] if os.access("/dev/kvm", os.W_OK) else ["-accel", "tcg"]
        self.kvm = accel[1] == "kvm"
        boot = ["-kernel", kernel, "-initrd", initrd, "-append", append] if kernel else ["-boot", "d"]
        # A sound card (no host audio needed) and, when given, a USB stick: Phase 1 checks
        # that Mochi sees both.
        usb = ["-device", "qemu-xhci,id=xhci"] if usb_image else []
        for n, img in enumerate(usb_image or []):
            usb += ["-drive", f"if=none,id=stick{n},format=raw,file={img}",
                    "-device", f"usb-storage,bus=xhci.0,drive=stick{n}"]
        cmd = ["qemu-system-x86_64", *accel, "-m", str(mem), "-smp", str(smp), "-cdrom", iso, *boot,
               "-vga", "std", "-display", "none", "-nic", "user,model=virtio-net-pci",
               "-device", "virtio-keyboard-pci", "-device", "virtio-tablet-pci",
               "-audiodev", "none,id=snd0", "-device", "ich9-intel-hda", "-device", "hda-duplex,audiodev=snd0",
               *usb,
               "-qmp", f"unix:{self.ctl_sock},server,nowait", "-qmp", f"unix:{self.rec_sock},server,nowait",
               "-serial", f"file:{os.path.join(self.dir, 'serial.log')}"]
        self.proc = subprocess.Popen(cmd, stdout=open(os.path.join(self.dir, "qemu.log"), "w"),
                                     stderr=subprocess.STDOUT)
        self.q = QMP(self.ctl_sock)
        self.started = time.time()

    def stats(self):
        """Mean brightness and number of distinct sampled colours of the current screen."""
        path = os.path.join(self.dir, "probe.ppm")
        self.q.shot(path, fmt="ppm")
        w, h, px = read_ppm(path)
        sample = [px[i:i + 3] for i in range(0, len(px) - 3, 3 * 997)]
        mean = sum(sum(s) for s in sample) / (3 * max(len(sample), 1))
        return mean, len(set(sample)), (w, h)

    def wait_for(self, check, timeout, label):
        self.seen_at = None
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"QEMU exited while waiting for {label}")
            t_probe = time.time()
            mean, distinct, size = self.stats()
            if check(mean, distinct, size):
                self.seen_at = t_probe
                log(f"  {label}: yes after {time.time() - self.started:.0f}s "
                    f"(mean {mean:.0f}, {distinct} colours, {size[0]}x{size[1]})")
                return True
            time.sleep(1)
        log(f"  {label}: NOT reached within {timeout}s")
        return False

    def screen_hash(self):
        path = os.path.join(self.dir, "hash.ppm")
        self.q.shot(path, fmt="ppm")
        with open(path, "rb") as fh:
            return hash(fh.read())

    def wait_change(self, before, timeout):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.screen_hash() != before:
                return True
            time.sleep(0.5)
        return False

    def wait_stable(self, seconds=3, timeout=60):
        """Wait until the screen stops changing for a few seconds."""
        path = os.path.join(self.dir, "stable.ppm")
        last, same_since, deadline = None, time.time(), time.time() + timeout
        while time.time() < deadline:
            self.q.shot(path, fmt="ppm")
            with open(path, "rb") as fh:
                cur = hash(fh.read())
            if cur != last:
                last, same_since = cur, time.time()
            elif time.time() - same_since >= seconds:
                return True
            time.sleep(0.5)
        return False

    def step_shot(self, outdir, name):
        os.makedirs(outdir, exist_ok=True)
        self.q.shot(os.path.join(outdir, name + ".png"))

    def stop(self):
        self.proc.terminate()
        try:
            self.proc.wait(20)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def desktop_visible(mean, distinct, size):
    # Mochi's pastel wallpaper: bright and colourful.
    return mean > 150 and distinct > 40


# ------------------------------------------------------------- file exchange
def start_share_server(serve_dir, upload_dir):
    os.makedirs(upload_dir, exist_ok=True)

    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *a, **kw):
            super().__init__(*a, directory=serve_dir, **kw)

        def do_PUT(self):
            name = os.path.basename(self.path) or "upload.bin"
            data = self.rfile.read(int(self.headers.get("Content-Length", 0)))
            with open(os.path.join(upload_dir, name), "wb") as fh:
                fh.write(data)
            self.send_response(201)
            self.end_headers()

        def log_message(self, *args):
            pass

    server = http.server.ThreadingHTTPServer(("127.0.0.1", SHARE_PORT), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


GUEST_SCRIPT = r"""#!/bin/sh
# Runs inside the VM (Hyprland session). Measures, diagnoses, then turns on slow motion.
H=http://10.0.2.2:__PORT__
up() { curl -s -T "$1" "$H/up/" >/dev/null; }
used() { awk '/^MemTotal:/{t=$2} /^MemAvailable:/{a=$2} END {printf "%.0f", (t-a)/1024}' /proc/meminfo; }
{
echo "== memory, Hyprland session, $(date -Is), uptime $(cut -d' ' -f1 /proc/uptime)s"
grep -E "^(MemTotal|MemAvailable|Cached|Shmem|AnonPages|SUnreclaim|PageTables):" /proc/meminfo
echo "USED (MemTotal-MemAvailable): $(used) MiB"
echo "-- per-program memory (PSS, MiB), own user only:"
for p in /proc/[0-9]*; do
    s=$(awk '/^Pss:/{print $2}' "$p/smaps_rollup" 2>/dev/null)
    [ -n "$s" ] && echo "$s $(tr ' ' _ < "$p/comm")"
done | awk '{a[$2]+=$1} END {for (k in a) printf "%8.1f  %s\n", a[k]/1024, k}' | sort -rn | head -25
} > /tmp/mem-hyprland.txt 2>&1
up /tmp/mem-hyprland.txt

{
echo "== desktop portal check $(date -Is)"
echo "-- environment known to the systemd user manager:"
systemctl --user show-environment | grep -E "^(WAYLAND_DISPLAY|DISPLAY|XDG_CURRENT_DESKTOP|XDG_SESSION_TYPE|HYPRLAND_INSTANCE_SIGNATURE)=" || echo "(no WAYLAND_DISPLAY / XDG_CURRENT_DESKTOP)"
echo "-- graphical-session.target: $(systemctl --user is-active graphical-session.target)"
for u in xdg-desktop-portal xdg-desktop-portal-hyprland xdg-desktop-portal-gtk; do
    echo "-- $u: $(systemctl --user is-active $u.service)"
done
echo "-- try starting the portal now:"
timeout 20 busctl --user call org.freedesktop.portal.Desktop /org/freedesktop/portal/desktop org.freedesktop.DBus.Properties Get ss org.freedesktop.portal.Settings version 2>&1
echo "-- xdg-desktop-portal unit:"
systemctl --user cat xdg-desktop-portal.service 2>&1 | grep -E "^(Requisite|PartOf|After|Requires|BindsTo|Condition)"
echo "-- portal journal:"
journalctl --user -b --no-pager -n 25 -u xdg-desktop-portal -u xdg-desktop-portal-hyprland -u xdg-desktop-portal-gtk 2>&1 | cut -c1-240
echo "-- hyprland: $(hyprctl version 2>&1 | head -1)"
cat ~/.local/state/mochi/session.log 2>/dev/null | tail -5
} > /tmp/portal.txt 2>&1
up /tmp/portal.txt
for f in /run/user/$(id -u)/hypr/*/hyprland.log; do cp "$f" /tmp/hyprland.log; up /tmp/hyprland.log; done

# Step 3 on the real system: drivers, AI Boost, AI engine. (Before slow motion:
# AI Boost switches animations off and back on.)
{
echo "== graphics drivers"; mochi-drivers detect; mochi-drivers plan
echo; echo "== automatic AI Boost watcher: $(systemctl --user is-active mochi-aiboost-watch.service)"
pid=$(systemctl --user show -p MainPID --value mochi-aiboost-watch.service)
[ "${pid:-0}" -gt 0 ] && grep VmRSS "/proc/$pid/status"
echo; echo "== AI Boost"
echo "USED before: $(used) MiB"
mochi-lowram on; sleep 3
echo "USED with AI Boost on: $(used) MiB"
cat /run/mochi/lowram.result; echo
mochi-lowram status
mochi-lowram off; sleep 3
echo "USED after AI Boost off: $(used) MiB"
echo; echo "== AI engine"
mochi-ai status
echo "USED engine off: $(used) MiB"
mochi-ai start && echo "USED engine on, no model: $(used) MiB"
mochi-ai fit qwen3:1.7b
mochi-ai pull smollm2:135m | tail -2
t0=$(date +%s.%N); mochi-ai ask smollm2:135m "Say hello in five words."
echo "first answer took $(awk -v a="$t0" -v b="$(date +%s.%N)" 'BEGIN { printf "%.1f", b - a }') s (includes loading the model)"
echo "USED with a model loaded: $(used) MiB"
mochi-ai status
journalctl -b --no-pager -u ollama -n 40 | grep -iE "inference compute|vulkan|gpu|error" | cut -c1-220
mochi-ai unload && sleep 2 && echo "USED after unload: $(used) MiB"
} > /tmp/ai.txt 2>&1
up /tmp/ai.txt

# Every launcher entry that is still visible (local overrides win, like fuzzel does).
python3 - > /tmp/apps.txt 2>&1 <<'PYEOF'
import configparser, glob, os
seen = {}
for d in ("/usr/local/share/applications", "/usr/share/applications"):
    for f in sorted(glob.glob(d + "/*.desktop")):
        i = os.path.basename(f)
        if i in seen:
            continue
        c = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            c.read(f)
            e = dict(c["Desktop Entry"])
        except Exception:
            e = {}
        seen[i] = e
for i, e in seen.items():
    if e.get("nodisplay", "false").lower() != "true" and e.get("hidden", "false").lower() != "true":
        print(i, "|", e.get("name", "?"), "|", e.get("onlyshowin", ""), e.get("notshowin", ""))
PYEOF
up /tmp/apps.txt

# Phase 1 on the real system: network, Bluetooth, sound, USB stick, portals, memory.
{
echo "== packages"
rpm -q bluez ModemManager NetworkManager-wwan NetworkManager-bluetooth pipewire-utils usbmuxd \
    ptyxis cliphist nautilus gvfs-mtp gvfs-afc mate-polkit xdg-desktop-portal-wlr 2>&1
echo "-- removed in Phase 1 (should say 'not installed'):"; rpm -q kitty hyprpolkitagent 2>&1
for u in NetworkManager ModemManager bluetooth; do echo "-- $u: $(systemctl is-active $u.service) / $(systemctl is-enabled $u.service 2>&1)"; done
for u in pipewire wireplumber pipewire-pulse; do echo "-- user $u: $(systemctl --user is-active $u.service)"; done
echo; echo "== mochi-net status"; mochi-net status; echo "exit $?"
echo; echo "== mochi-net wifi"; mochi-net wifi; echo "exit $?"
echo; echo "== mochi-net status --json"; mochi-net status --json
echo; echo "== mochi-bt status"; mochi-bt status; echo "exit $?"
echo; echo "== mochi-sound status"; mochi-sound status; echo "exit $?"
out=$(mochi-sound status --json 2>/dev/null | python3 -c 'import json,sys; d=json.load(sys.stdin); print(next((o["id"] for o in d["outputs"] if o["default"]), ""))')
if [ -n "$out" ]; then
    echo "-- set volume of output $out to 40%, mute, unmute:"
    mochi-sound volume "$out" 40 && mochi-sound mute "$out" on && mochi-sound mute "$out" off
    mochi-sound status
fi
echo; echo "== USB sticks (FAT32, exFAT, NTFS)"
lsblk -o NAME,SIZE,TRAN,RM,FSTYPE,LABEL,MOUNTPOINTS
for dev in $(lsblk -nrpo NAME,TRAN,TYPE | awk '$2=="usb" && $3=="disk" {print $1}'); do
    echo "-- $dev: $(lsblk -nro FSTYPE,LABEL "$dev" | head -1)"
    udisksctl mount --no-user-interaction -b "$dev" 2>&1
    mnt=$(lsblk -nro MOUNTPOINTS "$dev" | head -1); echo "   mounted at: ${mnt:-nowhere}"
    if [ -n "$mnt" ]; then
        ls "$mnt"; [ -f "$mnt/hello.txt" ] && cat "$mnt/hello.txt"
        echo "written by Mochi" > "$mnt/from-mochi.txt" && echo "   write as $(id -un): ok"
        udisksctl unmount --no-user-interaction -b "$dev" 2>&1
        echo "   after unmount: $(lsblk -nro MOUNTPOINTS "$dev" | head -1)"
    fi
done
echo "-- Files (gvfs) sees:"; gio mount -l 2>&1 | grep -iE "drive|volume" | head -8
echo; echo "== portals"
ls /usr/share/xdg-desktop-portal/portals/ 2>&1
cat /usr/share/xdg-desktop-portal/hyprland-portals.conf 2>&1
busctl --user introspect org.freedesktop.portal.Desktop /org/freedesktop/portal/desktop 2>/dev/null | awk '/^org\.freedesktop\.portal\./ {print $1}'
rpm -q xdg-desktop-portal-gnome 2>&1 | tail -1
echo; echo "== system services and memory (all users, PSS MiB)"
printf '\n' | sudo -S true 2>/dev/null
sudo sh -c 'for p in /proc/[0-9]*; do s=$(awk "/^Pss:/{print \$2}" "$p/smaps_rollup" 2>/dev/null); [ -n "$s" ] && echo "$s $(cat "$p/comm")"; done' \
    | awk '{a[$2]+=$1} END {for (k in a) printf "%8.1f  %s\n", a[k]/1024, k}' | sort -rn | head -30
systemctl list-units --type=service --state=running --no-legend --plain | awk '{print $1}' | tr '\n' ' '; echo
grep -E "^(Shmem|Slab|SReclaimable|SUnreclaim|Buffers|Cached):" /proc/meminfo
echo; echo "== terminal, clipboard history, screenshot (Hyprland)"
for p in $(pgrep -x ptyxis) $(pgrep -f ptyxis-agent); do echo "running: $(tr '\0' ' ' < /proc/$p/cmdline | cut -c1-80) PSS $(awk '/^Pss:/ {printf "%.1f", $2/1024}' /proc/$p/smaps_rollup) MiB"; done
pgrep -af "wl-paste --watch" || echo "no clipboard watcher running"
cliphist list | head -3
shot=$(mochi-screenshot full); echo "screenshot: $shot"; ls -l "$shot"
[ -n "$shot" ] && cp "$shot" /tmp/hypr-screenshot.png
echo "polkit agent: $(pgrep -af 'polkit-mate-authentication-agent' | cut -c1-100)"
echo; echo "== memory with Mochi Connections open"
echo "USED before: $(used) MiB"
mochi-connections >/tmp/conn.log 2>&1 &
cpid=$!
sleep 12
echo "Connections PSS: $(awk '/^Pss:/ {printf "%.1f", $2/1024}' /proc/$cpid/smaps_rollup 2>/dev/null) MiB"
echo "USED with Connections open: $(used) MiB"
hyprctl clients | grep -E "class|title" | head -12
kill "$cpid" 2>/dev/null; sleep 2
cat /tmp/conn.log
echo "USED after closing: $(used) MiB"
} > /tmp/phase1.txt 2>&1
up /tmp/phase1.txt
[ -f /tmp/hypr-screenshot.png ] && up /tmp/hypr-screenshot.png

# Slow motion for filming: every animation lasts __SLOW__x longer (Hyprland caps speed at 100).
sed -i -E 's/speed = ([0-9.]+)/speed = \1*__SLOW__/' ~/.config/hypr/hyprland.lua
hyprctl reload >/dev/null 2>&1
# The lock screen (hyprlock) has its own animations: slow those too.
if [ -f ~/.config/hypr/hyprlock.conf ]; then
    awk -v k=__SLOW__ 'BEGIN { FS = OFS = "," } /^[[:space:]]*animation = / { $3 = " " ($3 + 0) * k } { print }' \
        ~/.config/hypr/hyprlock.conf > /tmp/hyprlock.conf && cp /tmp/hyprlock.conf ~/.config/hypr/hyprlock.conf
fi
sleep 2
echo "slow motion on: __SLOW__x" > /tmp/ready.txt
up /tmp/ready.txt
"""


POLKIT_SCRIPT = r"""#!/bin/sh
# Shows a real password prompt, then reports what pkexec said. $1 names the session.
# The live USB lets liveuser do admin things without asking; for this test only, a
# temporary rule makes pkexec ask for liveuser's own password (removed afterwards).
H=http://10.0.2.2:__PORT__
up() { curl -s -T "$1" "$H/up/" >/dev/null; }
s=${1:-session}
{
echo "== polkit in the $s session, $(date -Is)"
echo "agents running: $(pgrep -af 'polkit-mate-authentication-agent' | cut -c1-120 | tr '\n' ';')"
echo "-- rules that may answer for liveuser:"
grep -l "liveuser\|wheel" /etc/polkit-1/rules.d/*.rules /usr/share/polkit-1/rules.d/*.rules 2>/dev/null
id
} > "/tmp/pk-$s.txt" 2>&1
printf '\n' | sudo -S -v 2>/dev/null
# The live user's password is empty, and PAM accepts an empty password without
# asking: give it one for the test (the lock-screen scene sets the same one).
echo liveuser:mochi | sudo chpasswd
echo 'polkit.addRule(function (a, s) { if (a.id == "org.freedesktop.policykit.exec" && s.user == "liveuser") return polkit.Result.AUTH_SELF; });' \
    | sudo tee /etc/polkit-1/rules.d/00-mochi-test.rules >/dev/null
sleep 3
echo asking > "/tmp/pk-$s-start.txt"; up "/tmp/pk-$s-start.txt"
timeout 60 pkexec /usr/bin/true
echo "pkexec exit $? (126 = prompt shown and dismissed, 124 = still waiting after 60 s, 0 = allowed without a prompt, 127 = no agent)" >> "/tmp/pk-$s.txt"
sudo rm -f /etc/polkit-1/rules.d/00-mochi-test.rules
sudo passwd -d liveuser >/dev/null   # back to the live USB's empty password
up "/tmp/pk-$s.txt"
"""


APPS_SCRIPT = r"""#!/bin/sh
# Phase 2 inside the VM (Hyprland): open every launcher app, open one file of each
# common type with its default app, install one RPM and one Flatpak.
H=http://10.0.2.2:__PORT__
up() { curl -s -T "$1" "$H/up/" >/dev/null; }
used() { awk '/^MemTotal:/{t=$2} /^MemAvailable:/{a=$2} END {printf "%.0f", (t-a)/1024}' /proc/meminfo; }
pss() { awk '/^Pss:/ {printf "%.1f", $2/1024}' "/proc/$1/smaps_rollup" 2>/dev/null; }
R=/tmp/apps; mkdir -p "$R/shots"; L=$R/apps.txt
say() { echo "$*" >> "$L"; }
pkill -f mochi-welcome
cat > "$R/cl.py" <<'PY'
import json, subprocess
out = subprocess.run(["hyprctl", "clients", "-j"], capture_output=True, text=True).stdout or "[]"
for w in json.loads(out):
    if w.get("class"):
        print(w["address"], w["pid"], w["class"], " ".join(w.get("title", "").split())[:60], sep="\t")
PY
cat > "$R/apps.py" <<'PY'
import configparser, glob, os
desk = os.environ.get("XDG_CURRENT_DESKTOP", "").split(":")
seen = {}
for d in ("/usr/local/share/applications", "/usr/share/applications"):
    for f in sorted(glob.glob(d + "/*.desktop")):
        i = os.path.basename(f)
        if i in seen:
            continue
        c = configparser.ConfigParser(interpolation=None, strict=False)
        try:
            c.read(f)
            e = dict(c["Desktop Entry"])
        except Exception:
            e = {}
        seen[i] = (f, e)
for i, (f, e) in sorted(seen.items()):
    only = [x for x in e.get("onlyshowin", "").split(";") if x]
    never = [x for x in e.get("notshowin", "").split(";") if x]
    if e.get("nodisplay", "false").lower() == "true" or e.get("hidden", "false").lower() == "true":
        continue
    if (only and not set(only) & set(desk)) or set(never) & set(desk):
        continue
    # The command the launcher runs: Exec without its %f/%U placeholders.
    cmd = " ".join(w for w in e.get("exec", "").split() if not (len(w) == 2 and w[0] == "%"))
    print(f + "\t" + e.get("name", "?") + "\t" + cmd)
PY
# Wait for a window that wasn't there before; print "address<TAB>pid<TAB>class<TAB>title".
new_window() {  # $1 = file with the addresses from before, $2 = seconds
    i=0
    while [ "$i" -lt "$2" ]; do
        python3 "$R/cl.py" | while IFS="$(printf '\t')" read -r a p c t; do
            grep -qx "$a" "$1" || printf '%s\t%s\t%s\t%s\n' "$a" "$p" "$c" "$t"
        done | head -1 > "$R/new"
        [ -s "$R/new" ] && { cat "$R/new"; return 0; }
        sleep 1; i=$((i + 1))
    done
    return 1
}
close_new() {  # close the window and any extra ones it opened (tips, dialogs), then leftovers
    hyprctl dispatch closewindow "address:$1" >/dev/null
    sleep 3
    python3 "$R/cl.py" | while IFS="$(printf '\t')" read -r a p c t; do
        grep -qx "$a" "$R/base.addr" || hyprctl dispatch closewindow "address:$a" >/dev/null
    done
    sleep 2
    if ! grep -qx "$2" "$R/base.pid"; then kill "$2" 2>/dev/null; fi
    python3 "$R/cl.py" | while IFS="$(printf '\t')" read -r a p c t; do
        grep -qx "$p" "$R/base.pid" || kill "$p" 2>/dev/null
    done
    sleep 1
}
try_open() {  # $1 = name for the report, then the command that opens a window
    name=$1; shift
    python3 "$R/cl.py" | cut -f1 > "$R/before.addr"; python3 "$R/cl.py" > "$R/before"
    m0=$(used); t0=$(date +%s)
    "$@" >> "$R/launch.log" 2>&1 &
    if w=$(new_window "$R/before.addr" 60); then
        t1=$(date +%s); sleep 8
        addr=$(echo "$w" | cut -f1); pid=$(echo "$w" | cut -f2)
        grim -s 0.5 "$R/shots/$(echo "$name" | tr -c 'A-Za-z0-9.-' _).png" 2>/dev/null
        say "OK   $name | window in $((t1 - t0)) s | $(echo "$w" | cut -f3,4 | tr '\t' '|') | PSS $(pss "$pid") MiB | +$(( $(used) - m0 )) MiB used"
        close_new "$addr" "$pid"
    else
        say "FAIL $name | no window within 60 s"
    fi
}

{
echo "== Phase 2 apps, $(date -Is)"
echo "USED at start: $(used) MiB"; df -h / /tmp | tail -2
rpm -q libreoffice-writer libreoffice-calc libreoffice-impress libreoffice-gtk3 gnome-software gnome-control-center \
  gnome-disk-utility baobab gnome-system-monitor showtime rhythmbox loupe papers snapshot gnome-text-editor \
  gnome-calendar gnome-contacts gnome-weather gnome-clocks gnome-calculator gnome-boxes file-roller \
  fedora-third-party fedora-flathub-remote 2>&1
echo "-- left out on purpose (should be 'not installed'):"; rpm -q java-25-openjdk-headless libreoffice-help-en kitty totem evince cheese 2>&1
} >> "$L"

# What is open before the tests (this terminal): never closed or killed.
python3 "$R/cl.py" | cut -f1 > "$R/base.addr"; python3 "$R/cl.py" | cut -f2 | sort -u > "$R/base.pid"

# Test files: media from the FAT USB stick, documents made here with LibreOffice.
T=$HOME/Mochi-test; mkdir -p "$T"; cd "$T" || exit 1
stick=$(lsblk -nrpo NAME,LABEL | awk '$2=="MOCHIFAT" {print $1; exit}')
if [ -n "$stick" ]; then
    udisksctl mount --no-user-interaction -b "$stick" >/dev/null 2>&1
    mnt=$(lsblk -nro MOUNTPOINTS "$stick" | head -1)
    cp "$mnt"/media/* . 2>/dev/null
    udisksctl unmount --no-user-interaction -b "$stick" >/dev/null 2>&1
fi
printf 'Hello from Mochi OS.\nThis file was written in the test VM.\n' > test.txt
printf 'fruit,count\nmochi,3\ndango,5\n' > test.csv
python3 -c 'import zipfile; z = zipfile.ZipFile("test.zip", "w"); z.write("test.txt"); z.close()'
t0=$(date +%s)
soffice --headless --convert-to pdf test.txt >/dev/null 2>&1
soffice --headless --convert-to docx test.txt >/dev/null 2>&1
soffice --headless --convert-to xlsx test.csv >/dev/null 2>&1
soffice --headless --convert-to odp --infilter=impress_png_Import test.png >/dev/null 2>&1 || :
say "-- LibreOffice headless conversions took $(( $(date +%s) - t0 )) s"
ls -la "$T" >> "$L"

say ""; say "== every app in the launcher (started with its Exec line, as the launcher does)"
python3 "$R/apps.py" > "$R/launcher.txt"
say "$(wc -l < "$R/launcher.txt") launcher entries"
while IFS="$(printf '\t')" read -r f n c; do
    case "$f" in *liveinst*) say "SKIP $n (the installer)"; continue ;; esac
    # shellcheck disable=SC2086  # the Exec line is split into words on purpose
    try_open "$n" $c
done < "$R/launcher.txt"
up "$L"

say ""; say "== files open in their default app (gio open, like double-clicking in Files)"
for f in "$T"/test.*; do
    t=$(xdg-mime query filetype "$f"); d=$(xdg-mime query default "$t")
    say "-- $(basename "$f"): $t -> ${d:-NO DEFAULT APP}"
    try_open "$(basename "$f")" gio open "$f"
done
try_open "web link" gio open https://fedoraproject.org/
try_open "Files: Mochi-test folder" gio open "$T"
say "USED after the app tests: $(used) MiB"
up "$L"

say ""; say "== virtual machines (GNOME Boxes)"
{ ls -l /dev/kvm 2>&1; echo "CPU virtualization flags: $(grep -cE 'vmx|svm' /proc/cpuinfo) cores"
  virt-host-validate qemu 2>&1 | head -12; } >> "$L"

say ""; say "== RPM install (Fedora repositories, signatures checked)"
printf '\n' | sudo -S -v 2>/dev/null
grep -H "^gpgcheck" /etc/yum.repos.d/*.repo >> "$L" 2>&1
t0=$(date +%s)
timeout 900 sudo dnf -y -q install --setopt=install_weak_deps=False cowsay >> "$L" 2>&1; rc=$?
say "dnf install cowsay: exit $rc in $(( $(date +%s) - t0 )) s"
cowsay "Mochi installs RPMs" >> "$L" 2>&1
rpm -qi cowsay | grep -iE "^(Name|Version|Signature)" >> "$L" 2>&1
sudo dnf clean all -q >/dev/null 2>&1

say ""; say "== Flathub (Fedora's third-party switch, the same as Software's banner)"
flatpak remotes --show-details >> "$L" 2>&1; say "(remotes before)"
out=$(sudo fedora-third-party enable 2>&1); rc=$?
say "$out"; say "fedora-third-party enable: exit $rc"
fedora-third-party query >> "$L" 2>&1
flatpak remotes --show-details >> "$L" 2>&1
grep -A6 'remote "flathub"' /var/lib/flatpak/repo/config >> "$L" 2>&1
say "Flathub apps listed: $(timeout 300 flatpak remote-ls --app flathub 2>/dev/null | wc -l)"
# The live USB's writable layer is small (about 1.2 GB), too small for a Flatpak
# runtime. Install into a separate Flatpak folder in /tmp instead, from the same
# signed Flathub definition Fedora ships (an installed system has the room).
export FLATPAK_USER_DIR=/tmp/flatpak-test
flatpak --user remote-add --if-not-exists flathub /usr/lib/fedora-third-party/conf.d/fedora-flathub.flatpakrepo >> "$L" 2>&1
grep -A4 'remote "flathub"' "$FLATPAK_USER_DIR/repo/config" | grep gpg >> "$L" 2>&1
t0=$(date +%s)
timeout 900 flatpak --user install -y --noninteractive flathub io.mpv.Mpv >> "$R/flatpak.log" 2>&1; rc=$?
tail -6 "$R/flatpak.log" >> "$L"
say "flatpak install io.mpv.Mpv (from Flathub, signature checked): exit $rc in $(( $(date +%s) - t0 )) s"
flatpak --user run io.mpv.Mpv --version 2>&1 | head -1 >> "$L"
flatpak --user list --columns=application,version,origin >> "$L" 2>&1
du -sh "$FLATPAK_USER_DIR" >> "$L" 2>&1
rm -rf "$FLATPAK_USER_DIR"; unset FLATPAK_USER_DIR
df -h / | tail -1 >> "$L"; say "USED: $(used) MiB"

say ""; say "== GNOME Software, Flathub on"
try_open "Software (after Flathub)" gio launch /usr/share/applications/org.gnome.Software.desktop
say "== done $(date -Is)"
up "$L"; up "$R/launch.log"
for s in "$R"/shots/*.png; do up "$s"; done
echo finished > "$R/apps-done.txt"; up "$R/apps-done.txt"
"""


SAFE_SCRIPT = r"""#!/bin/sh
# Runs inside the VM in the safe-graphics session (labwc). Phase 1 checks there.
H=http://10.0.2.2:__PORT__
up() { curl -s -T "$1" "$H/up/" >/dev/null; }
used() { awk '/^MemTotal:/{t=$2} /^MemAvailable:/{a=$2} END {printf "%.0f", (t-a)/1024}' /proc/meminfo; }
pss() { awk '/^Pss:/ {printf "%.1f", $2/1024}' "/proc/$1/smaps_rollup" 2>/dev/null; }
pkill -f mochi-welcome
{
echo "== safe session $(date -Is), uptime $(cut -d' ' -f1 /proc/uptime)s"
cat ~/.local/state/mochi/session.log 2>/dev/null | tail -3
echo "XDG_CURRENT_DESKTOP=$XDG_CURRENT_DESKTOP GSK_RENDERER=${GSK_RENDERER:-unset}"
echo; echo "== polkit agent"
for p in $(pgrep -f 'polkit-mate-authentication-agent'); do echo "running: $(tr '\0' ' ' < /proc/$p/cmdline) PSS $(pss "$p") MiB"; done
journalctl -b --no-pager -u polkit 2>/dev/null | grep -i "authentication agent" | cut -c1-240
echo; echo "== clipboard history"
pgrep -af "wl-paste --watch" || echo "no clipboard watcher running"
printf 'copied in the safe session' | wl-copy; sleep 1
cliphist list | head -3
echo; echo "== screenshot"
f=$(mochi-screenshot full); echo "saved: $f"; ls -l "$f"
wl-paste --list-types | head -3
echo; echo "== portals"
busctl --user introspect org.freedesktop.portal.Desktop /org/freedesktop/portal/desktop 2>/dev/null | awk '/^org\.freedesktop\.portal\./ {print $1}'
journalctl --user -b --no-pager -u xdg-desktop-portal 2>/dev/null | grep -iE "choos|backend|no.*impl|warn" | tail -8 | cut -c1-200
echo; echo "== memory"
echo "USED: $(used) MiB"
for p in /proc/[0-9]*; do
    s=$(awk '/^Pss:/{print $2}' "$p/smaps_rollup" 2>/dev/null)
    [ -n "$s" ] && echo "$s $(tr ' ' _ < "$p/comm")"
done | awk '{a[$2]+=$1} END {for (k in a) printf "%8.1f  %s\n", a[k]/1024, k}' | sort -rn | head -20
} > /tmp/safe.txt 2>&1
up /tmp/safe.txt
[ -n "$f" ] && cp "$f" /tmp/safe-screenshot.png && up /tmp/safe-screenshot.png

# Password prompt: the host takes a picture of it and presses Esc.
curl -s "$H/pk.sh" | sh -s safe

# Files (Nautilus): open, measure, close.
nautilus --new-window >/dev/null 2>&1 &
sleep 15
{
echo "USED with Files open: $(used) MiB"
p=$(pgrep -x nautilus | head -1); echo "nautilus PSS: $(pss "$p") MiB"
gio mount -l 2>&1 | head -10
} > /tmp/files.txt 2>&1
up /tmp/files.txt
sleep 5
nautilus -q 2>/dev/null
echo "finished" > /tmp/safe-done.txt; up /tmp/safe-done.txt
"""


# --------------------------------------------------------------------- scenes
# (id, title, caption note, actions, slow-motion?) — actions: ("key", spec) | ("type", text) | ("wait", s)
def scene_list(slow):
    return [
        ("open-window", "Open a window", "Super + Enter: a soft spring pop-in",
         [("key", "meta_l-ret"), ("wait", 10)], True),
        ("tile-split", "Open another: windows make room", "Super + Enter again: tiles slide apart",
         [("key", "meta_l-ret"), ("wait", 10)], True),
        ("third-window", "A third window", "Super + Enter: the layout splits again",
         [("key", "meta_l-ret"), ("wait", 10)], True),
        ("focus", "Move focus", "Super + Left: the gradient border follows focus",
         [("key", "meta_l-left"), ("wait", 8)], True),
        ("float", "Float a window", "Super + V: the window lifts off the grid",
         [("key", "meta_l-v"), ("wait", 9)], True),
        ("close", "Close a window", "Super + Q: it shrinks away, the rest fill the gap",
         [("key", "meta_l-q"), ("wait", 8)], True),
        ("workspace", "Switch workspace", "Super + 2, then Super + 1: pages slide",
         [("key", "meta_l-2"), ("wait", 6), ("key", "meta_l-1"), ("wait", 6)], True),
        ("move-to-workspace", "Send a window to workspace 2", "Super + Shift + 2",
         [("key", "meta_l-shift-2"), ("wait", 8), ("key", "meta_l-2"), ("wait", 6), ("key", "meta_l-1"), ("wait", 6)], True),
        ("launcher", "App launcher", "Super + Space: fades in; Esc: fades out",
         [("key", "meta_l-spc"), ("wait", 8), ("type", "fire"), ("wait", 3), ("key", "esc"), ("wait", 5)], True),
        # -t 60000: notifications hide after 5 s; 60 s in 12x slow motion looks like 5 s.
        ("notification", "Notification", "A message fades in, then hides by itself after 5 s",
         [("type", "notify-send -t 60000 'Mochi' 'Hi! Your notifications look like this.'\n"), ("wait", 72)], True),
        ("welcome", "Welcome window", "The first-run window pops in and closes",
         [("type", "mochi-welcome --force 2>/dev/null &\n"), ("wait", 12), ("key", "meta_l-q"), ("wait", 6)], True),
        ("ai-panel", "Mochi AI", "Super + A: drivers, memory pool, models and chat in one window",
         [("key", "meta_l-a"), ("wait", 30), ("key", "meta_l-q"), ("wait", 8)], True),
        ("connections", "Mochi Connections", "Network, Bluetooth and sound in one window, showing the real state",
         [("type", "mochi-connections >/dev/null 2>&1 &\n"), ("wait", 36), ("key", "meta_l-q"), ("wait", 8)], True),
        ("polkit", "Password prompt", "An app asks for admin rights: the same small prompt as in safe graphics; Esc cancels",
         [("type", f"clear; curl -s 10.0.2.2:{SHARE_PORT}/pk.sh | sh -s hyprland\n"), ("wait", 16),
          ("shot", "hypr-polkit-prompt"), ("key", "esc"), ("wait", 6)], False),
        ("lowram", "AI Boost", "Super + Shift + R: frees memory, animations off, windows appear instantly",
         [("key", "meta_l-shift-r"), ("wait", 5), ("key", "meta_l-ret"), ("wait", 3), ("key", "meta_l-q"),
          ("wait", 3), ("key", "meta_l-shift-r"), ("wait", 5)], False),
        ("lock-live", "Lock screen on the live USB", "Super + L: no password here, so Mochi explains instead of locking you out",
         [("key", "meta_l-l"), ("wait", 12)], True),
        # Give the live user a password (as on an installed system), then lock for real.
        ("setup", None, None,
         [("type", "clear; printf '\\n' | sudo -S -v && sudo rm -f /run/mochi/live-no-password && "
                   "echo liveuser:mochi | sudo chpasswd && echo LOCK-SETUP-OK; ls -l /run/mochi\n"),
          ("wait", 8), ("shot", "lock-setup")], False),
        ("lock", "Lock screen", "Super + L locks; type the password, Enter unlocks",
         [("key", "meta_l-l"), ("wait", 20), ("type", "mochi"), ("key", "ret"), ("wait", 14)], True),
    ]


# ------------------------------------------------------------------ assembly
def esc(text):
    return text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "’").replace("%", "\\%")


def make_clip(framedir, out, slowdown, title, note, start=None, end=None):
    rows = []
    with open(os.path.join(framedir, "frames.txt")) as fh:
        for line in fh:
            name, t = line.split()
            t = float(t)
            if (start is None or t >= start) and (end is None or t <= end):
                rows.append((name, t))
    if len(rows) < 2:
        log(f"  skip {out}: only {len(rows)} frames")
        return False
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as lst:
        for (name, t), (_, t_next) in zip(rows, rows[1:] + [(None, rows[-1][1] + 1.0)]):
            lst.write(f"file '{os.path.abspath(os.path.join(framedir, name))}'\n")
            lst.write(f"duration {max((t_next - t) / slowdown, 0.001):.4f}\n")
        lst.write(f"file '{os.path.abspath(os.path.join(framedir, rows[-1][0]))}'\n")
        list_path = lst.name
    vf = ["fps=30", "scale=1280:800:force_original_aspect_ratio=decrease",
          "pad=1280:800:(ow-iw)/2:(oh-ih)/2:color=black",
          "drawbox=x=0:y=ih-70:w=iw:h=70:color=0x1c1830@0.6:t=fill",
          f"drawtext=fontfile={FONT_BOLD}:text='{esc(title)}':fontcolor=white:fontsize=28:x=24:y=h-58",
          f"drawtext=fontfile={FONT}:text='{esc(note)}':fontcolor=0xe8e2ff:fontsize=18:x=24:y=h-24"]
    tag = f"{slowdown:g}x slow motion, played at real speed" if slowdown > 1 else "real speed"
    vf.append(f"drawtext=fontfile={FONT}:text='{esc(tag)}':fontcolor=0xcfc6f5:fontsize=16:x=w-tw-24:y=h-24")
    vf.append("format=yuv420p")
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", list_path, "-vf", ",".join(vf), "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "22", "-r", "30", "-movflags", "+faststart", out], check=True)
    os.unlink(list_path)
    log(f"  clip {os.path.basename(out)}: {len(rows)} frames, {(rows[-1][1] - rows[0][1]) / slowdown:.1f}s")
    return True


def join_clips(clips, out):
    with tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False) as lst:
        for c in clips:
            lst.write(f"file '{os.path.abspath(c)}'\n")
        list_path = lst.name
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", list_path, "-c", "copy", "-movflags", "+faststart", out], check=True)
    os.unlink(list_path)


# ---------------------------------------------------------------------- main
T0 = time.time()


def log(msg):
    print(f"[{time.time() - T0:6.1f}s] {msg}", flush=True)


def iso_extract(iso, workdir):
    k, i, cfg = (os.path.join(workdir, n) for n in ("vmlinuz", "initrd.img", "grub.cfg"))
    subprocess.run(["xorriso", "-osirrox", "on", "-indev", iso,
                    "-extract", "/images/pxeboot/vmlinuz", k,
                    "-extract", "/images/pxeboot/initrd.img", i,
                    "-extract", "/boot/grub2/grub.cfg", cfg],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    args = None
    with open(cfg) as fh:
        for line in fh:
            parts = line.split()
            if parts and parts[0] in ("linux", "linux16", "linuxefi"):
                args = " ".join(p for p in parts[2:] if p not in ("quiet", "rhgb"))
                break
    if not args:
        raise RuntimeError("no linux line in the ISO's grub.cfg")
    return k, i, args


def make_usb_sticks(work, media=None):
    """64 MB USB stick images: FAT32 (with hello.txt, and media/ when given), exFAT and NTFS."""
    made = []
    for fs, cmd in (("fat32", ["mkfs.fat", "-F", "32", "-n", "MOCHIFAT"]),
                    ("exfat", ["mkfs.exfat", "-L", "MOCHIEXFAT"]),
                    ("ntfs", ["mkfs.ntfs", "-F", "-Q", "-L", "MOCHINTFS"])):
        if not shutil.which(cmd[0]):
            log(f"  no {cmd[0]}: no {fs} stick")
            continue
        path = os.path.join(work, f"usb-{fs}.img")
        with open(path, "wb") as fh:
            fh.truncate(64 * 1024 * 1024)
        if subprocess.run(cmd + [path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode:
            log(f"  {cmd[0]} failed: no {fs} stick")
            continue
        if fs == "fat32" and shutil.which("mcopy"):
            hello = os.path.join(work, "hello.txt")
            with open(hello, "w") as fh:
                fh.write("Hello from the USB stick\n")
            subprocess.run(["mcopy", "-i", path, hello, "::hello.txt"], check=False)
            if media and os.listdir(media):
                subprocess.run(["mcopy", "-i", path, "-s", media, "::media"], check=False)
        made.append(path)
    return made


def wait_file(path, seconds):
    deadline = time.time() + seconds
    while not os.path.exists(path) and time.time() < deadline:
        time.sleep(1)
    return os.path.exists(path)


def safe_session_checks(vm, out, work):
    """Phase 1 in the safe-graphics session: polkit prompt, clipboard, screenshot, Files."""
    log("safe session checks")
    serve = os.path.join(work, "serve-safe")
    os.makedirs(serve, exist_ok=True)
    with open(os.path.join(serve, "s.sh"), "w") as fh:
        fh.write(SAFE_SCRIPT.replace("__PORT__", str(SHARE_PORT)))
    with open(os.path.join(serve, "pk.sh"), "w") as fh:
        fh.write(POLKIT_SCRIPT.replace("__PORT__", str(SHARE_PORT)))
    guest = os.path.join(out, "guest-safe")
    server = start_share_server(serve, guest)
    steps = os.path.join(out, "steps")
    try:
        vm.q.mouse_corner()
        before = vm.screen_hash()
        vm.q.key("meta_l-ret")
        if not vm.wait_change(before, 60):
            log("  safe session: terminal did not appear")
        vm.wait_stable(2, 30)
        vm.q.type("curl -s 10.0.2.2:%d/s.sh | sh\n" % SHARE_PORT)
        if not wait_file(os.path.join(guest, "pk-safe-start.txt"), 240):
            log("  safe session: checks did not finish")
            vm.step_shot(steps, "safe-stuck")
            return
        time.sleep(10)
        vm.step_shot(steps, "safe-polkit-prompt")
        vm.q.key("esc")
        if not wait_file(os.path.join(guest, "pk-safe.txt"), 30):
            log("  safe session: no answer from pkexec; pressing Esc again")
            vm.q.key("esc")
            wait_file(os.path.join(guest, "pk-safe.txt"), 40)
        if wait_file(os.path.join(guest, "files.txt"), 60):
            vm.step_shot(steps, "safe-files")
        wait_file(os.path.join(guest, "safe-done.txt"), 30)
        log("  safe session checks done")
    finally:
        server.shutdown()
        server.server_close()


def make_media(work):
    """Small test media for the app checks (they ride along on the FAT USB stick)."""
    media = os.path.join(work, "media")
    os.makedirs(media, exist_ok=True)
    if not shutil.which("ffmpeg"):
        log("  no ffmpeg: no test media")
        return media
    src = ["-f", "lavfi", "-i", "testsrc2=size=640x360:rate=25", "-f", "lavfi", "-i", "sine=frequency=440"]
    jobs = {"test.webm": src + ["-t", "4", "-c:v", "libvpx-vp9", "-b:v", "300k", "-c:a", "libopus"],
            "test.mp4": src + ["-t", "4", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"],
            "test.ogg": ["-f", "lavfi", "-i", "sine=frequency=440", "-t", "4", "-c:a", "libvorbis"],
            "test.flac": ["-f", "lavfi", "-i", "sine=frequency=523", "-t", "4"],
            "test.mp3": ["-f", "lavfi", "-i", "sine=frequency=660", "-t", "4"],
            "test.wav": ["-f", "lavfi", "-i", "sine=frequency=330", "-t", "2"],
            "test.png": ["-f", "lavfi", "-i", "testsrc2=size=800x500", "-frames:v", "1"],
            "test.jpg": ["-f", "lavfi", "-i", "testsrc2=size=800x500", "-frames:v", "1"]}
    for name, args in jobs.items():
        r = subprocess.run(["ffmpeg", "-v", "error", "-y", *args, os.path.join(media, name)])
        if r.returncode:
            log(f"  ffmpeg could not make {name}")
    return media


def check_apps(iso, out, work):
    """Phase 2: boot Hyprland, run APPS_SCRIPT, collect its report and screenshots."""
    log("app checks: Hyprland, every launcher app and file type")
    kernel, initrd, args = iso_extract(iso, work)
    append = f"{args} quiet mochi.session=hyprland console=tty0 console=ttyS0,115200"
    serve = os.path.join(work, "serve-apps")
    os.makedirs(serve, exist_ok=True)
    with open(os.path.join(serve, "apps.sh"), "w") as fh:
        fh.write(APPS_SCRIPT.replace("__PORT__", str(SHARE_PORT)))
    guest = os.path.join(out, "guest-apps")
    server = start_share_server(serve, guest)
    steps = os.path.join(out, "steps")
    vm = VM(work, iso, "vm-apps", kernel=kernel, initrd=initrd, append=append, mem=6144,
            usb_image=make_usb_sticks(work, media=make_media(work)))
    result = {"id": "apps", "ok": False}
    try:
        if not vm.wait_for(desktop_visible, 900 if vm.kvm else 1500, "Hyprland desktop (apps)"):
            vm.step_shot(steps, "apps-no-desktop")
            return result
        vm.wait_stable(4, 90)
        if vm.wait_change(vm.screen_hash(), 45):
            vm.wait_stable(3, 60)
        vm.q.mouse_corner()
        before = vm.screen_hash()
        vm.q.key("meta_l-ret")
        vm.wait_change(before, 90)
        vm.wait_stable(2, 60)
        vm.q.type("curl -s 10.0.2.2:%d/apps.sh | sh\n" % SHARE_PORT)
        done = os.path.join(guest, "apps-done.txt")
        if wait_file(done, 45 * 60):
            result["ok"] = True
            log("  app checks finished")
        else:
            log("  app checks did not finish in 45 minutes")
            vm.step_shot(steps, "apps-stuck")
    finally:
        vm.stop()
        server.shutdown()
        server.server_close()
        shutil.copy(os.path.join(vm.dir, "serial.log"), os.path.join(out, "serial-apps.log"))
    return result


def film_boot(iso, out, work):
    log("boot film: normal boot from the ISO")
    vm = VM(work, iso, "vm-boot")
    rec = Recorder(vm.rec_sock, 4)
    rec.start()
    frames = os.path.join(work, "frames-boot")
    rec.start_segment(frames)
    ok = vm.wait_for(desktop_visible, 900 if vm.kvm else 1500, "desktop")
    vm.wait_stable(3, 60)
    time.sleep(3)
    rec.stop_segment()
    vm.step_shot(os.path.join(out, "steps"), "boot-desktop")
    took = time.time() - vm.started
    rec.quit = True
    if ok:
        safe_session_checks(vm, out, work)
    vm.stop()
    shutil.copy(os.path.join(vm.dir, "serial.log"), os.path.join(out, "serial-boot.log"))
    clip = os.path.join(out, "clips", "00-boot.mp4")
    if ok:
        speed = 2.0 if took > 60 else 1.0
        make_clip(frames, clip, speed, "Booting Mochi OS",
                  f"Boot menu, splash, then the desktop: {took:.0f}s in a virtual PC",)
    return {"id": "boot", "seconds_to_desktop": round(took), "reached_desktop": ok}


def film_scenes(iso, out, work, slow, fps):
    log("animation films: Hyprland with software rendering")
    kernel, initrd, args = iso_extract(iso, work)
    append = f"{args} quiet mochi.session=hyprland console=tty0 console=ttyS0,115200"
    serve = os.path.join(work, "serve")
    os.makedirs(serve, exist_ok=True)
    with open(os.path.join(serve, "g.sh"), "w") as fh:
        fh.write(GUEST_SCRIPT.replace("__SLOW__", str(slow)).replace("__PORT__", str(SHARE_PORT)))
    with open(os.path.join(serve, "pk.sh"), "w") as fh:
        fh.write(POLKIT_SCRIPT.replace("__PORT__", str(SHARE_PORT)))
    guest_dir = os.path.join(out, "guest")
    server = start_share_server(serve, guest_dir)
    steps = os.path.join(out, "steps")
    vm = VM(work, iso, "vm-hypr", kernel=kernel, initrd=initrd, append=append,
            usb_image=make_usb_sticks(work))
    rec = Recorder(vm.rec_sock, fps)
    rec.start()
    results = []

    # Session start: Hyprland's first frames and the welcome window, at real speed.
    start_frames = os.path.join(work, "frames-start")
    rec.start_segment(start_frames)
    if not vm.wait_for(desktop_visible, 900 if vm.kvm else 1500, "Hyprland desktop"):
        rec.stop_segment()
        vm.step_shot(steps, "no-desktop")
        vm.stop()
        server.shutdown()
        return [{"id": "session-start", "ok": False}]
    vm.wait_stable(4, 90)
    # The welcome window starts a few seconds after the wallpaper: wait for it.
    if vm.wait_change(vm.screen_hash(), 45):
        vm.wait_stable(3, 60)
    rec.stop_segment()
    vm.step_shot(steps, "hypr-desktop")
    make_clip(start_frames, os.path.join(out, "clips", "01-session-start.mp4"), 1,
              "Mochi desktop starts", "Hyprland draws the wallpaper, the welcome window pops in",
              start=(vm.seen_at or 0) - 3.0)

    # Hyprland focuses the window under the pointer; park it out of the way so
    # the welcome window can't grab the keyboard (its default button is Install).
    vm.q.mouse_corner()
    time.sleep(1)
    # Terminal + helper script: measurements, logs, then slow motion.
    before = vm.screen_hash()
    vm.q.key("meta_l-ret")
    if not vm.wait_change(before, 90):
        log("  terminal did not appear")
    vm.wait_stable(2, 60)
    vm.step_shot(steps, "terminal-open")
    vm.q.type("curl -s 10.0.2.2:%d/g.sh | sh\n" % SHARE_PORT)
    ready = os.path.join(guest_dir, "ready.txt")
    deadline = time.time() + 360
    while not os.path.exists(ready) and time.time() < deadline:
        time.sleep(1)
    vm.step_shot(steps, "helper-done")
    if not os.path.exists(ready):
        log("  helper script did not finish; filming at normal speed")
        slow = 1
    else:
        log(f"  helper finished: {open(ready).read().strip()}")
    vm.q.type("pkill -f mochi-welcome; clear\n")
    time.sleep(4)
    vm.wait_stable(2, 30)

    n = 1
    for sid, title, note, actions, slowmo in scene_list(slow):
        factor = slow if slowmo else 1
        if title is None:   # a setup step: run it, don't film it
            for kind, value in actions:
                if kind == "type":
                    vm.q.type(value)
                elif kind == "key":
                    vm.q.key(value)
                elif kind == "wait":
                    time.sleep(value)
                elif kind == "shot":
                    vm.step_shot(steps, value)
            continue
        n += 1
        folder = os.path.join(work, f"frames-{sid}")
        rec.start_segment(folder)
        time.sleep(1.0)
        t_start = time.time()
        for kind, value in actions:
            if kind == "key":
                vm.q.key(value)
            elif kind == "type":
                vm.q.type(value)
            elif kind == "shot":
                vm.step_shot(steps, value)
            elif kind == "wait":
                # Waits are written for 12x slow motion; scale them, but leave apps time to start.
                time.sleep(max(value * factor / 12, 3.0) if slowmo and factor > 1 else value)
        time.sleep(0.5)
        rec.stop_segment()
        vm.step_shot(steps, f"{n:02d}-{sid}")
        clip = os.path.join(out, "clips", f"{n:02d}-{sid}.mp4")
        ok = make_clip(folder, clip, factor, title, note)
        results.append({"id": sid, "title": title, "slow": factor, "ok": ok,
                        "seconds_filmed": round(time.time() - t_start, 1)})
        log(f"  scene {sid}: done")

    rec.quit = True
    vm.stop()
    server.shutdown()
    shutil.copy(os.path.join(vm.dir, "serial.log"), os.path.join(out, "serial-hyprland.log"))
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("iso")
    ap.add_argument("out")
    ap.add_argument("--slow", type=int, default=12)
    ap.add_argument("--fps", type=float, default=10)
    ap.add_argument("--skip-boot", action="store_true")
    ap.add_argument("--skip-scenes", action="store_true")
    ap.add_argument("--skip-apps", action="store_true")
    a = ap.parse_args()
    os.makedirs(os.path.join(a.out, "clips"), exist_ok=True)
    work = tempfile.mkdtemp(prefix="mochi-demo-", dir=os.environ.get("RUNNER_TEMP"))
    log(f"work dir {work}; KVM: {os.access('/dev/kvm', os.W_OK)}")
    summary = []
    if not a.skip_boot:
        summary.append(film_boot(a.iso, a.out, work))
    if not a.skip_scenes:
        summary.extend(film_scenes(a.iso, a.out, work, a.slow, a.fps))
    if not a.skip_apps:
        summary.append(check_apps(a.iso, a.out, work))
    clips = sorted(os.path.join(a.out, "clips", c) for c in os.listdir(os.path.join(a.out, "clips")))
    if clips:
        join_clips(clips, os.path.join(a.out, "mochi-demo.mp4"))
    with open(os.path.join(a.out, "scenes.json"), "w") as fh:
        json.dump(summary, fh, indent=2)
    log(f"done: {len(clips)} clips")
    return 0 if clips else 1


if __name__ == "__main__":
    sys.exit(main())
