#!/usr/bin/env bash
# Tests for rootfs/usr/bin/mochi-session: which desktop starts on which machine.
# Runs the real script with fake Hyprland/labwc and a fake boot command line.
set -u
cd "$(dirname "$0")/.." || exit 1
session="$PWD/rootfs/usr/bin/mochi-session"
guide="$PWD/docs/RECOVERY.md"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

mkdir -p "$work/bin" "$work/dri-yes" "$work/dri-no"
: > "$work/dri-yes/renderD128"
# Hyprland's guard as it really behaves (0.57.2): whoever never got going has "ended cleanly", exit code 0; whoever crashed is started again, with --safe-mode,
# without end.
cat > "$work/bin/start-hyprland" << 'EOF'
#!/bin/sh
[ "$1" = --path ] || exit 9
program=$2
shift 2
rm -f "$XDG_RUNTIME_DIR/began"
"$program" --watchdog-fd 4 "$@"
rc=$?
while [ -e "$XDG_RUNTIME_DIR/began" ] && [ "$rc" -ne 0 ]; do
    rm -f "$XDG_RUNTIME_DIR/began"
    "$program" --watchdog-fd 4 --safe-mode "$@"
    rc=$?
done
exit 0
EOF
# Hyprland itself. FAKE_HYPR_RC=1: it can't start. FAKE_CRASHES=2: it comes up, and crashes twice. FAKE_HANGS=1: it runs, and no desktop comes.
# What it says about a file: FAKE_MISTAKE and FAKE_READS for one's own, FAKE_SETUP (mistake) and FAKE_SETUP_READS for Mochi's. FAKE_DUMB=1: it can't be asked.
cat > "$work/bin/Hyprland" << 'EOF'
#!/bin/sh
case " $* " in
    *" --version-json "*) echo '{"version": "0.57.2", "flags": []}'; exit ;;        # the real guard asks for it first
    *" --verify-config "*)
        echo "tried $(basename "$3")" >> "$OUT.tried"
        [ -z "${FAKE_DUMB:-}" ] || { echo "unknown option: --verify-config"; exit 1; }
        if [ "$(basename "$3")" = mochi.lua ]; then
            FAKE_MISTAKE=${FAKE_SETUP:-}
            [ -n "$FAKE_MISTAKE" ] && FAKE_READS=${FAKE_SETUP_READS:-} || FAKE_READS=1
        fi
        [ -z "${FAKE_READS:-}" ] || : > "$MOCHI_CHECK"
        printf 'some log\n======== Config parsing result:\n\n%s\n' "${FAKE_MISTAKE:-config ok}"
        [ -z "${FAKE_MISTAKE:-}" ]
        exit ;;
esac
config=$(printf '%s\n' "$*" | sed -n 's/.*--config .*\/\([^ ]*\).*/\1/p')
echo "hyprland${config:+ config=$config}${MOCHI_RESTARTED:+ again=$MOCHI_RESTARTED}${MOCHI_OWN_MISTAKE:+ mistake=$MOCHI_OWN_MISTAKE}${LIBVA_DRIVER_NAME:+ libva=$LIBVA_DRIVER_NAME}${GSK_RENDERER:+ gsk=$GSK_RENDERER}${MOCHI_POINTER:+ pointer=$MOCHI_POINTER}${MOCHI_GLASS:+ glass=$MOCHI_GLASS}${SHOW_LANG:+ lang=$LANG all=${LC_ALL:-none}}" >> "$OUT"
case " $* " in *" --safe-mode "*) echo "in Hyprland's emergency setup" >> "$OUT" ;; esac
[ "${FAKE_HYPR_RC:-0}" -eq 0 ] || exit "$FAKE_HYPR_RC"
[ -z "${FAKE_OWN_WAY:-}" ] || { sleep "$FAKE_OWN_WAY"; exit; }
[ -z "${FAKE_HANGS:-}" ] || { : > "$XDG_RUNTIME_DIR/began"; sleep 20 & nap=$!; trap 'kill $nap; exit' TERM; wait; exit; }
: > "$XDG_RUNTIME_DIR/mochi/ready"                          # mochi-session-ready does this
: > "$XDG_RUNTIME_DIR/began"
[ "$(grep -c ^hyprland "$OUT")" -gt "${FAKE_CRASHES:-0}" ] || exit 139
EOF
cat > "$work/bin/labwc" << 'EOF'
#!/bin/sh
echo "labwc reason=$MOCHI_SAFE_REASON renderer=$WLR_RENDERER gsk=$GSK_RENDERER" >> "$OUT"
[ -z "${FAKE_LABWC_UP:-}" ] || { mkdir -p "$XDG_RUNTIME_DIR/mochi" && : > "$XDG_RUNTIME_DIR/mochi/ready"; }       # mochi-session-ready does this
exit "${FAKE_LABWC_RC:-0}"
EOF
cat > "$work/bin/xdg-user-dirs-update" << 'EOF'
#!/bin/sh
mkdir -p "$HOME/Documents"
EOF
chmod +x "$work/bin/start-hyprland" "$work/bin/Hyprland" "$work/bin/labwc" "$work/bin/xdg-user-dirs-update"
export MOCHI_LIBEXEC="$PWD/rootfs/usr/libexec/mochi" MOCHI_SETUP=/usr/share/mochi/hypr/mochi.lua MOCHI_SKELETON="$PWD/rootfs/etc/skel/.config/hypr/hyprland.lua"
export XDG_RUNTIME_DIR="$work/run"
mkdir -p "$XDG_RUNTIME_DIR"

# Fake /sys: a desktop with an NVIDIA card on the nvidia driver, and a laptop
# where Intel drives the screen and the NVIDIA card only helps out.
fake_gpu() {  # sysfs-name, card, pci-slot, driver, boot_vga
    local dev="$work/$1/devices/$3"
    mkdir -p "$dev" "$work/$1/drivers/$4" "$work/$1/class/drm/$2"
    ln -sfn "$work/$1/drivers/$4" "$dev/driver"
    echo "$5" > "$dev/boot_vga"
    ln -sfn "$dev" "$work/$1/class/drm/$2/device"
}
fake_gpu sys-nvidia card0 0000:01:00.0 nvidia 1
fake_gpu sys-hybrid card0 0000:00:02.0 i915 1
fake_gpu sys-hybrid card1 0000:01:00.0 nvidia 0
mkdir -p "$work/sys-none"

pass=0
fail=0
# A crash "after 0s" is one "after 1s" when the clock's second ends in between (seen once on a busy CI runner).
run_case() {  # name, cmdline, dri dir, hyprland exit code, expected output (lines joined by |), [fake sysfs]
    local name=$1 cmdline=$2 dri=$3 rc=$4 expect=$5 sysfs=${6:-sys-none} got
    printf '%s\n' "$cmdline" > "$work/cmdline"
    : > "$work/out"
    env -u GSK_RENDERER HOME="$work/home" XDG_STATE_HOME="$work/state" PATH="$work/bin:$PATH" OUT="$work/out" \
        MOCHI_CMDLINE="$work/cmdline" MOCHI_DRI_DIR="$work/$dri" FAKE_HYPR_RC="$rc" \
        MOCHI_SYSFS="$work/$sysfs" bash "$session" > /dev/null 2>&1
    got=$(paste -sd'|' "$work/out" | sed -E 's/after 1s/after 0s/; s/again \([0-9]s\)/again (0s)/')
    if [ "$got" = "$expect" ]; then
        pass=$((pass + 1))
        echo "ok   $name"
    else
        fail=$((fail + 1))
        echo "FAIL $name"
        echo "     expected: $expect"
        echo "     got:      $got"
    fi
}

run_case "GPU driver present -> Hyprland" \
    "BOOT_IMAGE=/vmlinuz quiet" dri-yes 0 "hyprland"
run_case "no 3D driver -> safe session" \
    "BOOT_IMAGE=/vmlinuz quiet" dri-no 0 "labwc reason=no 3D graphics driver is loaded yet renderer=pixman gsk=cairo"
run_case "mochi.session=hyprland without 3D driver -> Hyprland anyway" \
    "quiet mochi.session=hyprland" dri-no 0 "hyprland gsk=cairo"
run_case "nomodeset beats mochi.session=hyprland" \
    "mochi.session=hyprland nomodeset" dri-no 0 "labwc reason=nomodeset was set at boot renderer=pixman gsk=cairo"
run_case "mochi.session=safe with a GPU -> safe session" \
    "quiet mochi.session=safe" dri-yes 0 "labwc reason=safe graphics was picked at boot renderer=pixman gsk=cairo"
run_case "safe-graphics boot entry -> safe session" \
    "rd.live.image nomodeset mochi.safegfx=1" dri-yes 0 "labwc reason=safe graphics was picked at boot renderer=pixman gsk=cairo"
run_case "Hyprland can't start, and its guard says that all is well -> safe session" \
    "quiet" dri-yes 1 "hyprland|labwc reason=Hyprland could not start (exit 0 after 0s) renderer=pixman gsk=cairo"
FAKE_CRASHES=1 run_case "Hyprland crashes -> it starts again as it was, not in its emergency setup" \
    "quiet" dri-yes 0 "hyprland|hyprland again=1"
FAKE_CRASHES=2 run_case "and crashes again -> without one's own file" \
    "quiet" dri-yes 0 "hyprland|hyprland again=1|hyprland config=mochi.lua again=2"
FAKE_CRASHES=9 run_case "and a third time -> safe session" \
    "quiet" dri-yes 0 "hyprland|hyprland again=1|hyprland config=mochi.lua again=2|labwc reason=Hyprland crashed again and again (0s) renderer=pixman gsk=cairo"

# A later Hyprland that doesn't get along with Mochi's setup any more: never a black screen, and never silently.
FAKE_SETUP="mochi.lua:91: attempt to call a nil value (field 'gesture')" run_case "Mochi's setup isn't read to its end -> safe session, and it says why" \
    "quiet" dri-yes 0 "labwc reason=This version of Hyprland doesn't get along with Mochi renderer=pixman gsk=cairo"
if grep -q "can't start the desktop with Mochi's setup: mochi.lua:91: attempt to call" "$work/state/mochi/session.log"; then
    pass=$((pass + 1)); echo "ok   and the line is in the log"
else
    fail=$((fail + 1)); echo "FAIL the line isn't in the log"; tail -5 "$work/state/mochi/session.log"
fi
FAKE_SETUP=" " run_case "it doesn't fit, and Hyprland doesn't say why -> the safe session all the same" \
    "quiet" dri-yes 0 "labwc reason=This version of Hyprland doesn't get along with Mochi renderer=pixman gsk=cairo"
FAKE_SETUP="mochi.lua:55: unknown config key 'misc.gone'" FAKE_SETUP_READS=1 run_case "an option is gone, and the desktop starts all the same -> Hyprland" \
    "quiet" dri-yes 0 "hyprland"
FAKE_DUMB=1 run_case "a Hyprland that can't be asked -> it is simply started" "quiet" dri-yes 0 "hyprland"
FAKE_HANGS=1 MOCHI_PATIENCE=1 run_case "Hyprland runs and no desktop comes -> safe session after a while" \
    "quiet" dri-yes 0 "hyprland|labwc reason=Hyprland started, but no desktop came renderer=pixman gsk=cairo"
MOCHI_PATIENCE=1 run_case "the desktop is there: nobody ends it later" "quiet" dri-yes 0 "hyprland"
sleep 1.5
if pgrep -f "sleep 20" > /dev/null || [ -e "$XDG_RUNTIME_DIR/mochi/hyprland-gave-up" ]; then fail=$((fail + 1)); echo "FAIL somebody is still waiting"; else pass=$((pass + 1)); fi

# One's own Hyprland file: tried out before, and only when somebody has changed it.
mkdir -p "$work/home/.config/hypr"
cp rootfs/etc/skel/.config/hypr/hyprland.lua "$work/home/.config/hypr/"
own_case() {  # name, whether Mochi's setup was read (1) or not, Hyprland's complaint, expected, how often it was tried out
    rm -f "$work/out.tried"
    FAKE_READS=$2 FAKE_MISTAKE=$3 run_case "$1" "quiet" dri-yes 0 "$4"
    local tried
    tried=$(grep -c 'tried hyprland.lua' "$work/out.tried" 2> /dev/null)
    if [ "$tried" = "$5" ]; then pass=$((pass + 1)); else fail=$((fail + 1)); echo "FAIL $1: tried out $tried times, not $5"; fi
}
own_case "one's own file as it came: not even looked at" "" "" "hyprland" 0
echo 'hl.config({ general = { gaps_out = 8 }' >> "$work/home/.config/hypr/hyprland.lua"
own_case "a bracket is missing in it -> Mochi's setup alone, and it is said where" "" "/h/hyprland.lua:13: '}' expected" \
    "hyprland config=mochi.lua mistake=/h/hyprland.lua:13: '}' expected" 1
own_case "a wrong word in it, further down -> the file counts, Hyprland says it itself" 1 "/h/hyprland.lua:12: unknown config key" "hyprland" 1
own_case "changed, and all is well" 1 "" "hyprland" 1
own_case "somebody's setup without Mochi's: that is a choice" "" "" "hyprland" 1
FAKE_OWN_WAY=2.2 MOCHI_PATIENCE=1 own_case "it never announces a desktop: nobody ends it, and logging out isn't \"could not start\"" "" "" "hyprland" 1
FAKE_OWN_WAY=0 own_case "it ends at once: that one really could not start" "" "" "hyprland|labwc reason=Hyprland could not start (exit 0 after 0s) renderer=pixman gsk=cairo" 1
rm -rf "$work/home/.config/hypr"

# The same with Hyprland's real guard, where it is installed: does it still behave like the one above?
guard=$(PATH=/usr/bin:/usr/local/bin command -v start-hyprland || true)
if [ -n "$guard" ]; then
    mv "$work/bin/start-hyprland" "$work/guard"
    mv "$work/bin/Hyprland" "$work/bin/Hyprland.off"
    # Hyprland tells it "vax" when it is up, and "end" when it goes on purpose.
    # shellcheck disable=SC2016
    { echo '#!/bin/bash'; sed -e 1d -e 's|^: > "$XDG_RUNTIME_DIR/began"$|echo vax >\&"$2"; sleep .3|' -e 's/exit 139/kill -SEGV $$/' "$work/bin/Hyprland.off"; echo 'echo end >&"$2"'; } > "$work/bin/Hyprland"
    chmod +x "$work/bin/Hyprland"
    run_case "the real guard: Hyprland can't start -> safe session" \
        "quiet" dri-yes 1 "hyprland|labwc reason=Hyprland could not start (exit 0 after 0s) renderer=pixman gsk=cairo"
    FAKE_CRASHES=1 run_case "the real guard: Hyprland crashes -> it starts again as it was" "quiet" dri-yes 0 "hyprland|hyprland again=1"
    FAKE_CRASHES=9 run_case "the real guard: three times -> safe session" \
        "quiet" dri-yes 0 "hyprland|hyprland again=1|hyprland config=mochi.lua again=2|labwc reason=Hyprland crashed again and again (0s) renderer=pixman gsk=cairo"
    FAKE_SETUP="mochi.lua:91: attempt to call a nil value" run_case "the real guard: Mochi's setup doesn't fit -> safe session" \
        "quiet" dri-yes 0 "labwc reason=This version of Hyprland doesn't get along with Mochi renderer=pixman gsk=cairo"
    # Up, but no desktop, and it dies when it is told to go. The guard takes that for a crash, and must not bring it back.
    # shellcheck disable=SC2016
    sed -e 's|^\[ -z "${FAKE_HANGS:-}" \].*|[ -z "${FAKE_HANGS:-}" ] \|\| { echo vax >\&"$2"; sleep 20 \& nap=$!; trap "kill $nap; kill -KILL $$" TERM; wait; }|' -i "$work/bin/Hyprland"
    grep -qF 'kill -KILL $$' "$work/bin/Hyprland" || { fail=$((fail + 1)); echo "FAIL the stand-in wasn't changed"; }
    FAKE_HANGS=1 MOCHI_PATIENCE=1 run_case "the real guard: Hyprland runs and no desktop comes -> safe session" \
        "quiet" dri-yes 0 "hyprland|labwc reason=Hyprland started, but no desktop came renderer=pixman gsk=cairo"
    mv "$work/guard" "$work/bin/start-hyprland"; mv "$work/bin/Hyprland.off" "$work/bin/Hyprland"
fi
run_case "NVIDIA driver on the main screen -> NVIDIA video decoding" \
    "quiet" dri-yes 0 "hyprland libva=nvidia" sys-nvidia
run_case "laptop: Intel screen + NVIDIA helper -> no NVIDIA settings" \
    "quiet" dri-yes 0 "hyprland" sys-hybrid

if [ -d "$work/home/Documents" ]; then
    pass=$((pass + 1)); echo "ok   the home folder gets its usual folders at login"
else
    fail=$((fail + 1)); echo "FAIL the home folder gets its usual folders at login"
fi

# The same with the real mochi-graphics: who draws the pointer and the apps. The fake
# cards can't answer the question about "atomic", so the open NVIDIA driver counts as old
# (test_graphics.py has the other answers).
fake_card() {  # sysfs-name, driver, device id, vendor
    fake_gpu "$1" card0 0000:01:00.0 "$2" 1
    echo "$4" > "$work/$1/devices/0000:01:00.0/vendor"
    echo "$3" > "$work/$1/devices/0000:01:00.0/device"
}
fake_card sys-1050ti nouveau 0x1c82 0x10de
fake_card sys-4090-open nouveau 0x2684 0x10de
fake_card sys-1050ti-nvidia nvidia 0x1c82 0x10de
fake_card sys-amd amdgpu 0x73bf 0x1002
: > "$work/dri-yes/card0"
with_tool() {  # like run_case, with mochi-graphics and a fresh memory
    rm -rf "${work:?}/state" "${work:?}/home"
    mkdir -p "$work/home/.config/mochi"
    [ -z "${prefs:-}" ] || printf '%s' "$prefs" > "$work/home/.config/mochi/shell.json"
    PATH="$PWD/rootfs/usr/bin:$PATH" MOCHI_PYDIR="$PWD/rootfs/usr/share/mochi/python" run_case "$@"
}
with_tool "GTX 1050 Ti, open driver -> Hyprland draws the pointer, OpenGL the apps, light glass" \
    "quiet" dri-yes 0 "hyprland gsk=gl pointer=desktop glass=light" sys-1050ti
if grep -q "Pointer drawn by the desktop: this graphics driver (nouveau)" "$work/state/mochi/session.log" &&
        grep -q "Apps and panels drawn with OpenGL: the open NVIDIA driver" "$work/state/mochi/session.log"; then
    pass=$((pass + 1)); echo "ok   both reasons are in the log"
else
    fail=$((fail + 1)); echo "FAIL the reasons are missing in the log"; cat "$work/state/mochi/session.log"
fi
with_tool "RTX 4090, open driver -> only the pointer" \
    "quiet" dri-yes 0 "hyprland pointer=desktop" sys-4090-open
with_tool "GTX 1050 Ti, NVIDIA's own driver -> the usual way" \
    "quiet" dri-yes 0 "hyprland libva=nvidia pointer=card" sys-1050ti-nvidia
with_tool "AMD -> the usual way" \
    "quiet" dri-yes 0 "hyprland pointer=card" sys-amd
with_tool "no 3D driver, Hyprland anyway -> the processor draws" \
    "quiet mochi.session=hyprland" dri-no 0 "hyprland gsk=cairo pointer=card"
# A chosen pointer is in look.lua, which Hyprland reads last (tests/test_look.py). Here comes what the
# card needs, so that "Automatic" is right again without a new login.
prefs='{"version": 2, "drawing": "cairo", "pointer": "card"}' with_tool "a person's own choice wins; what the card needs is still known" \
    "quiet" dri-yes 0 "hyprland gsk=cairo pointer=desktop glass=light" sys-1050ti
with_tool "Hyprland crashes at once -> the safe session draws with the processor" \
    "quiet" dri-yes 1 "hyprland gsk=gl pointer=desktop glass=light|labwc reason=Hyprland could not start (exit 0 after 0s) renderer=pixman gsk=cairo" sys-1050ti
with_tool "safe graphics -> nothing is asked" \
    "nomodeset" dri-yes 0 "labwc reason=nomodeset was set at boot renderer=pixman gsk=cairo" sys-1050ti
cat > "$work/bin/mochi-graphics" << 'EOF2'
#!/bin/sh
echo "MOCHI_POINTER=desktop"
echo "PATH=/nowhere"
echo "rm -rf something"
exit 1
EOF2
chmod +x "$work/bin/mochi-graphics"
run_case "a broken mochi-graphics -> only what is known is taken, the desktop starts" \
    "quiet" dri-yes 0 "hyprland pointer=desktop"
printf '#!/bin/sh\nsleep 90\n' > "$work/bin/mochi-graphics"
began=$(date +%s)
run_case "a mochi-graphics that hangs -> after 15 seconds the desktop starts without it" \
    "quiet" dri-yes 0 "hyprland"
[ $(($(date +%s) - began)) -lt 25 ] || { fail=$((fail + 1)); echo "FAIL it took too long"; }
rm "$work/bin/mochi-graphics"

# mochi-session-ready: shares only the variables that are set, then announces the session.
ready="$PWD/rootfs/usr/libexec/mochi/mochi-session-ready"
cat > "$work/bin/dbus-update-activation-environment" << 'EOF2'
#!/bin/sh
echo "dbus-update-activation-environment $*" >> "$OUT"
EOF2
cat > "$work/bin/systemctl" << 'EOF2'
#!/bin/sh
echo "systemctl $*" >> "$OUT"
EOF2
chmod +x "$work/bin/dbus-update-activation-environment" "$work/bin/systemctl"
: > "$work/out"
env -u DISPLAY -u GSK_RENDERER -u LANG -u HYPRLAND_INSTANCE_SIGNATURE -u MOCHI_SAFE_GRAPHICS -u MOCHI_SAFE_REASON \
    PATH="$work/bin:$PATH" OUT="$work/out" WAYLAND_DISPLAY=wayland-1 XDG_CURRENT_DESKTOP=Hyprland \
    XDG_SESSION_TYPE=wayland sh "$ready" > /dev/null 2>&1
got=$(paste -sd'|' "$work/out" | sed 's/after 1s/after 0s/')
old="HYPRLAND_INSTANCE_SIGNATURE MOCHI_SAFE_GRAPHICS MOCHI_SAFE_REASON GSK_RENDERER MOCHI_POINTER MOCHI_GLASS MOCHI_RESTARTED MOCHI_OWN_MISTAKE"
expect="systemctl --user unset-environment $old|dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE|systemctl --user start mochi-session.target"
if [ "$got" = "$expect" ]; then
    pass=$((pass + 1)); echo "ok   session-ready forgets the session before, shares the display and announces the session"
else
    fail=$((fail + 1)); echo "FAIL session-ready"; echo "     expected: $expect"; echo "     got:      $got"
fi

# mochi-lock: explains on the live USB, locks on an installed system with the
# right locker and the right file for the session.
lock="$PWD/rootfs/usr/bin/mochi-lock"
cat > "$work/bin/fake" << 'EOF2'
#!/bin/sh
name=${0##*/}
case $name in
    pidof) exit "${LOCKED:-1}" ;;
    notify-send) echo notify-send >> "$OUT" ;;
    *) echo "$name $*" >> "$OUT" ;;
esac
EOF2
chmod +x "$work/bin/fake"
for name in notify-send hyprlock swaylock pidof; do ln -sf fake "$work/bin/$name"; done
mkdir -p "$work/live" "$work/fresh/mochi" "$work/own/hypr" "$work/own/mochi"
: > "$work/live-marker"
: > "$work/fresh/mochi/hyprlock.conf"; : > "$work/fresh/mochi/swaylock.conf"
: > "$work/own/hypr/hyprlock.conf"; : > "$work/own/mochi/hyprlock.conf"
lock_case() {  # name, config folder, marker, Hyprland's signature (or nothing), already locked (0) or not (1), expected
    local got
    : > "$work/out"
    env XDG_CONFIG_HOME="$work/$2" PATH="$work/bin:$PATH" OUT="$work/out" MOCHI_LIVE_MARKER="$work/$3" \
        HYPRLAND_INSTANCE_SIGNATURE="$4" LOCKED="$5" sh "$lock" > /dev/null 2>&1
    got=$(paste -sd'|' "$work/out" | sed 's/after 1s/after 0s/')
    if [ "$got" = "$6" ]; then
        pass=$((pass + 1)); echo "ok   mochi-lock: $1"
    else
        fail=$((fail + 1)); echo "FAIL mochi-lock: $1"; echo "     expected: $6"; echo "     got:      $got"
    fi
}
lock_case "the live USB explains instead of locking" live live-marker abc 1 "notify-send"
lock_case "Hyprland: hyprlock with the file Mochi Settings writes" fresh none abc 1 \
    "hyprlock --config $work/fresh/mochi/hyprlock.conf"
lock_case "Hyprland: your own hyprlock.conf wins" own none abc 1 "hyprlock --config $work/own/hypr/hyprlock.conf"
lock_case "safe session: swaylock with the file Mochi Settings writes" fresh none "" 1 \
    "swaylock --daemonize --config $work/fresh/mochi/swaylock.conf"
lock_case "already locked: nothing more" fresh none abc 0 ""

# mochi-lock --wait comes back when Hyprland says that it is locked, and not before; and it doesn't wait for a lock screen that is gone.
rm -f "$work/bin/pidof" "$work/bin/hyprlock"               # links to the stand-in above
cat > "$work/bin/hyprctl" << 'EOF3'
#!/bin/sh
n=$(cat "$OUT.asked" 2> /dev/null || echo 0); echo $((n + 1)) > "$OUT.asked"
[ "$n" -ge "${AFTER:-3}" ] && echo '{ "locked": true }' || echo '{ "locked": false }'
EOF3
cat > "$work/bin/pidof" << 'EOF3'
#!/bin/sh
[ -e "$OUT.runs" ]
EOF3
cat > "$work/bin/hyprlock" << 'EOF3'
#!/bin/sh
echo "hyprlock $*" >> "$OUT"; : > "$OUT.runs"
[ -z "${COVERS:-}" ] || { sleep "$COVERS"; echo "[LOG] onLockLocked called"; }
sleep "${STAYS:-3}"; rm -f "$OUT.runs"
[ "$(wc -l < "$OUT")" -gt "${CRASHES:-0}" ]                  # not yet: it has crashed
EOF3
chmod +x "$work/bin/hyprctl" "$work/bin/pidof" "$work/bin/hyprlock"
wait_case() {  # name, how often Hyprland says no first, how long the lock screen lives, expected, after how long it covers the screen ("": it never says so)
    local got rc began took
    rm -f "$work/out" "$work/out.asked" "$work/out.runs"
    began=$(date +%s%N)
    env XDG_CONFIG_HOME="$work/fresh" PATH="$work/bin:$PATH" OUT="$work/out" MOCHI_LIVE_MARKER="$work/none" AFTER="$2" STAYS="$3" COVERS="${5:-}" \
        HYPRLAND_INSTANCE_SIGNATURE=abc sh "$lock" --wait > /dev/null 2>&1
    rc=$?
    began=$(( ($(date +%s%N) - began) / 1000000 ))
    if [ "$began" -lt 700 ]; then took="at once"; elif [ "$began" -lt 1500 ]; then took="after a second"; else took="after more than that"; fi
    got="exit $rc, $(wc -l < "$work/out") started, $took"
    if [ "$got" = "$4" ]; then
        pass=$((pass + 1)); echo "ok   mochi-lock --wait: $1"
    else
        fail=$((fail + 1)); echo "FAIL mochi-lock --wait: $1"; echo "     expected: $4"; echo "     got:      $got"
    fi
}
wait_case "until it covers the screen, not only until Hyprland says yes" 0 3 "exit 0, 1 started, after a second" .9
wait_case "a lock screen that doesn't say so: a moment after Hyprland's yes" 0 4 "exit 0, 1 started, after more than that"
wait_case "one that ends at once is not waited for" 99 .15 "exit 1, 1 started, at once"
rm -f "$work/out" "$work/out.runs"
if env XDG_CONFIG_HOME="$work/fresh" PATH="$work/bin:$PATH" OUT="$work/out" MOCHI_LIVE_MARKER="$work/none" STAYS=.1 CRASHES=2 HYPRLAND_INSTANCE_SIGNATURE=abc sh "$lock" && [ "$(wc -l < "$work/out")" = 3 ]; then
    pass=$((pass + 1)); echo "ok   mochi-lock: a lock screen that crashes comes back, until somebody has typed the password"
else
    fail=$((fail + 1)); echo "FAIL mochi-lock: a lock screen that crashes: started $(wc -l < "$work/out") times"
fi

# Nobody can draw, not even labwc: what the person reads then. On a real terminal, with somebody who presses Enter as soon as he is asked to.
cat > "$work/reader.py" << 'EOF'
import os, pty, select, sys, time
child, screen = pty.fork()
if child == 0:
    os.execvp(sys.argv[1], sys.argv[1:])
text, pressed, began = b"", False, time.time()
while time.time() - began < 20:
    if select.select([screen], [], [], .5)[0]:
        try:
            piece = os.read(screen, 4096)
        except OSError:
            break
        if not piece:
            break
        text += piece
    if b"Press Enter" in text and not pressed:
        os.write(screen, b"\n")
        pressed = True
else:
    print("IT NEVER ENDED")
print(text.decode().replace("\r", "").split("\033[2J")[-1])
EOF
mkdir -p "$work/sys-efi/firmware/efi" "$work/dri-simple"
: > "$work/dri-simple/card0"
read_case() {  # name, cmdline, dri dir, fake sysfs, what has to be there, what must not be there
    local name=$1 fault=""
    printf '%s\n' "$2" > "$work/cmdline"
    env -u GSK_RENDERER HOME="$work/home" XDG_STATE_HOME="$work/home/.local/state" PATH="$work/bin:$PATH" OUT="$work/out" MOCHI_CMDLINE="$work/cmdline" \
        MOCHI_DRI_DIR="$work/$3" MOCHI_SYSFS="$work/$4" FAKE_LABWC_RC=1 python3 "$work/reader.py" bash "$session" > "$work/read"
    grep -qF -- "$5" "$work/read" || fault="it doesn't say: $5"
    [ -z "${6:-}" ] || ! grep -qF -- "$6" "$work/read" || fault="it says: $6"
    # A bare text screen has 80 columns and 25 lines.
    awk 'length($0) > 80 { long = 1 } END { exit !(long || NR > 24) }' "$work/read" && fault="it doesn't fit on a text screen"
    if [ -z "$fault" ]; then
        pass=$((pass + 1)); echo "ok   nobody can draw: $name"
    else
        fail=$((fail + 1)); echo "FAIL nobody can draw: $name: $fault"; cat "$work/read"
    fi
}
stick="BOOT_IMAGE=/images/pxeboot/vmlinuz root=live:CDLABEL=MOCHI rd.live.image"
read_case "the USB stick, normal line -> the line with safe graphics" "$stick quiet" dri-no sys-none "Start Mochi OS (safe graphics ...)" "nomodeset"
read_case "the USB stick, nomodeset written by hand -> the line with safe graphics" "$stick quiet nomodeset" dri-no sys-none "Start Mochi OS (safe graphics ...)" "fewer colours"
read_case "the USB stick in an old PC, safe graphics -> the line with fewer colours" "$stick nomodeset vga=792 mochi.safegfx=1 quiet" dri-no sys-none "(safe graphics, 1024x768, fewer colours)" "second line"
read_case "the USB stick in an old PC, that one too -> nothing is left to try" "$stick nomodeset vga=791 mochi.safegfx=1 quiet" dri-no sys-none "Safe graphics is on already" "What helps"
read_case "the USB stick, safe graphics, UEFI -> nothing is left to try" "$stick nomodeset mochi.safegfx=1 quiet" dri-no sys-efi "Safe graphics is on already" "fewer colours"
read_case "installed in an old PC -> both words" "root=UUID=1 ro quiet" dri-no sys-none "      nomodeset vga=792" "stick"
read_case "installed in an old PC, one word is there already" "root=UUID=1 ro nomodeset quiet" dri-no sys-none "      nomodeset vga=792"
read_case "installed in an old PC, both are there, in any order" "root=UUID=1 ro vga=792 quiet nomodeset" dri-no sys-none "Safe graphics is on already" "What helps"
read_case "installed, UEFI -> one word" "root=UUID=1 ro quiet" dri-no sys-efi "      nomodeset" "vga="
read_case "there is a picture, but labwc fails" "root=UUID=1 ro quiet" dri-simple sys-efi "gave up at once" "nothing to draw on"
read_case "it says where the report is" "root=UUID=1 ro quiet" dri-simple sys-efi "/.local/state/mochi/session.log"
read_case "installed -> the way back to the state before an update" "root=UUID=1 ro quiet" dri-simple sys-none "      sudo mochi-earlier back NAME"
while read -r line; do                                    # the same lines as in the guide
    read_case "installed, as docs/RECOVERY.md says: $line" "root=UUID=1 ro quiet" dri-no sys-none "      $line"
done < <(grep -oE '^ *sudo .*' "$guide" | sed 's/^ *//')
read_case "the USB stick has no state before" "$stick quiet" dri-no sys-none "Start Mochi OS (safe graphics ...)" "mochi-earlier"
FAKE_LABWC_UP=1 read_case "the desktop was there, and ended with an error -> not a word" "root=UUID=1 ro quiet" dri-simple sys-efi "" "Mochi cannot"

# The language that the person chose in Settings; without a choice it stays the system's.
export SHOW_LANG=1 LANG=de_DE.UTF-8
unset LC_ALL
run_case "no language chosen -> the system's" "quiet" dri-yes 0 "hyprland lang=de_DE.UTF-8 all=none|systemctl --user stop mochi-session.target"
mkdir -p "$work/home/.config"
printf '# Chosen in Mochi\nLANG=fa_IR.UTF-8\n' > "$work/home/.config/locale.conf"
LC_ALL=C run_case "Persian chosen -> the session speaks it" "quiet" dri-yes 0 "hyprland lang=fa_IR.UTF-8 all=none|systemctl --user stop mochi-session.target"
printf 'LANG="ps_AF.UTF-8"\n' > "$work/home/.config/locale.conf"
run_case "written by another program, with quotes" "quiet" dri-yes 0 "hyprland lang=ps_AF.UTF-8 all=none|systemctl --user stop mochi-session.target"
# shellcheck disable=SC2016  # that is the point
printf 'LANG=$(touch %s)\n' "$work/bad" > "$work/home/.config/locale.conf"
run_case "something else in that file is not run" "quiet" dri-yes 0 "hyprland lang=de_DE.UTF-8 all=none|systemctl --user stop mochi-session.target"
if [ -e "$work/bad" ]; then echo "FAIL it was run"; fail=$((fail + 1)); fi
unset SHOW_LANG

echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
