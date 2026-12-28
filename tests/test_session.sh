#!/usr/bin/env bash
# Tests for rootfs/usr/bin/mochi-session: which desktop starts on which machine.
# Runs the real script with fake Hyprland/labwc and a fake boot command line.
set -u
cd "$(dirname "$0")/.." || exit 1
session="$PWD/rootfs/usr/bin/mochi-session"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

mkdir -p "$work/bin" "$work/dri-yes" "$work/dri-no"
: > "$work/dri-yes/renderD128"
cat > "$work/bin/start-hyprland" << 'EOF'
#!/bin/sh
echo "hyprland${LIBVA_DRIVER_NAME:+ libva=$LIBVA_DRIVER_NAME}${GSK_RENDERER:+ gsk=$GSK_RENDERER}${MOCHI_POINTER:+ pointer=$MOCHI_POINTER}${MOCHI_GLASS:+ glass=$MOCHI_GLASS}${SHOW_LANG:+ lang=$LANG all=${LC_ALL:-none}}" >> "$OUT"
exit "${FAKE_HYPR_RC:-0}"
EOF
cat > "$work/bin/labwc" << 'EOF'
#!/bin/sh
echo "labwc reason=$MOCHI_SAFE_REASON renderer=$WLR_RENDERER gsk=$GSK_RENDERER" >> "$OUT"
EOF
cat > "$work/bin/xdg-user-dirs-update" << 'EOF'
#!/bin/sh
mkdir -p "$HOME/Documents"
EOF
chmod +x "$work/bin/start-hyprland" "$work/bin/labwc" "$work/bin/xdg-user-dirs-update"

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
    got=$(paste -sd'|' "$work/out" | sed 's/after 1s/after 0s/')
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
    "rd.live.image nomodeset mochi.safegfx=1" dri-yes 0 "labwc reason=nomodeset was set at boot renderer=pixman gsk=cairo"
run_case "Hyprland crashes at once -> falls back to safe session" \
    "quiet" dri-yes 1 "hyprland|labwc reason=Hyprland could not start (exit 1 after 0s) renderer=pixman gsk=cairo"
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
    "quiet" dri-yes 1 "hyprland gsk=gl pointer=desktop glass=light|labwc reason=Hyprland could not start (exit 1 after 0s) renderer=pixman gsk=cairo" sys-1050ti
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
env -u DISPLAY -u HYPRLAND_INSTANCE_SIGNATURE -u MOCHI_SAFE_GRAPHICS -u MOCHI_SAFE_REASON \
    PATH="$work/bin:$PATH" OUT="$work/out" WAYLAND_DISPLAY=wayland-1 XDG_CURRENT_DESKTOP=Hyprland \
    XDG_SESSION_TYPE=wayland sh "$ready" > /dev/null 2>&1
got=$(paste -sd'|' "$work/out" | sed 's/after 1s/after 0s/')
expect="dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE|systemctl --user start mochi-session.target"
if [ "$got" = "$expect" ]; then
    pass=$((pass + 1)); echo "ok   session-ready shares the display and announces the session"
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
echo "hyprlock $*" >> "$OUT"; : > "$OUT.runs"; sleep "${STAYS:-3}"; rm -f "$OUT.runs"
EOF3
chmod +x "$work/bin/hyprctl" "$work/bin/pidof" "$work/bin/hyprlock"
wait_case() {  # name, how often Hyprland says no first, how long the lock screen lives, expected
    local got rc
    rm -f "$work/out" "$work/out.asked" "$work/out.runs"
    env XDG_CONFIG_HOME="$work/fresh" PATH="$work/bin:$PATH" OUT="$work/out" MOCHI_LIVE_MARKER="$work/none" AFTER="$2" STAYS="$3" \
        HYPRLAND_INSTANCE_SIGNATURE=abc sh "$lock" --wait > /dev/null 2>&1
    rc=$?
    got="exit $rc, asked $(cat "$work/out.asked"), $(wc -l < "$work/out") started"
    if [ "$got" = "$4" ]; then
        pass=$((pass + 1)); echo "ok   mochi-lock --wait: $1"
    else
        fail=$((fail + 1)); echo "FAIL mochi-lock --wait: $1"; echo "     expected: $4"; echo "     got:      $got"
    fi
}
wait_case "until it is locked" 3 3 "exit 0, asked 4, 1 started"
wait_case "a lock screen that ends at once is not waited for" 99 .15 "exit 1, asked 2, 1 started"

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
