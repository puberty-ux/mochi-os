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
echo "hyprland${LIBVA_DRIVER_NAME:+ libva=$LIBVA_DRIVER_NAME}${GSK_RENDERER:+ gsk=$GSK_RENDERER}" >> "$OUT"
exit "${FAKE_HYPR_RC:-0}"
EOF
cat > "$work/bin/labwc" << 'EOF'
#!/bin/sh
echo "labwc reason=$MOCHI_SAFE_REASON renderer=$WLR_RENDERER gsk=$GSK_RENDERER" >> "$OUT"
EOF
chmod +x "$work/bin/start-hyprland" "$work/bin/labwc"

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
run_case() {  # name, cmdline, dri dir, hyprland exit code, expected output (lines joined by |), [fake sysfs]
    local name=$1 cmdline=$2 dri=$3 rc=$4 expect=$5 sysfs=${6:-sys-none} got
    printf '%s\n' "$cmdline" > "$work/cmdline"
    : > "$work/out"
    env -u GSK_RENDERER HOME="$work/home" XDG_STATE_HOME="$work/state" PATH="$work/bin:$PATH" OUT="$work/out" \
        MOCHI_CMDLINE="$work/cmdline" MOCHI_DRI_DIR="$work/$dri" FAKE_HYPR_RC="$rc" \
        MOCHI_SYSFS="$work/$sysfs" bash "$session" > /dev/null 2>&1
    got=$(paste -sd'|' "$work/out")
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
got=$(paste -sd'|' "$work/out")
expect="dbus-update-activation-environment --systemd WAYLAND_DISPLAY XDG_CURRENT_DESKTOP XDG_SESSION_TYPE|systemctl --user start mochi-session.target"
if [ "$got" = "$expect" ]; then
    pass=$((pass + 1)); echo "ok   session-ready shares the display and announces the session"
else
    fail=$((fail + 1)); echo "FAIL session-ready"; echo "     expected: $expect"; echo "     got:      $got"
fi

# mochi-lock: explains on the live USB, locks on an installed system.
lock="$PWD/rootfs/usr/bin/mochi-lock"
cat > "$work/bin/notify-send" << 'EOF2'
#!/bin/sh
echo "notify-send" >> "$OUT"
EOF2
cat > "$work/bin/hyprlock" << 'EOF2'
#!/bin/sh
echo "hyprlock $*" | sed 's/ $//' >> "$OUT"
EOF2
cat > "$work/bin/gsettings" << 'EOF2'
#!/bin/sh
echo "${SCHEME:-'default'}"
EOF2
cat > "$work/bin/pidof" << 'EOF2'
#!/bin/sh
exit 1
EOF2
chmod +x "$work/bin/notify-send" "$work/bin/hyprlock" "$work/bin/pidof" "$work/bin/gsettings"
for case_ in live installed; do
    : > "$work/out"
    marker="$work/no-marker"
    [ "$case_" = live ] && { marker="$work/live-marker"; : > "$marker"; }
    PATH="$work/bin:$PATH" OUT="$work/out" MOCHI_LIVE_MARKER="$marker" sh "$lock" > /dev/null 2>&1
    got=$(paste -sd'|' "$work/out")
    expect=hyprlock
    [ "$case_" = live ] && expect=notify-send
    if [ "$got" = "$expect" ]; then
        pass=$((pass + 1)); echo "ok   mochi-lock on $case_ system -> $expect"
    else
        fail=$((fail + 1)); echo "FAIL mochi-lock on $case_ system"; echo "     expected: $expect"; echo "     got:      $got"
    fi
done

# Dark style locks with the night lock screen.
: > "$work/out"; : > "$work/dark.conf"
PATH="$work/bin:$PATH" OUT="$work/out" MOCHI_LIVE_MARKER="$work/no-marker" SCHEME="'prefer-dark'" \
    MOCHI_LOCK_DARK_CONF="$work/dark.conf" sh "$lock" > /dev/null 2>&1
got=$(paste -sd'|' "$work/out"); expect="hyprlock --config $work/dark.conf"
if [ "$got" = "$expect" ]; then
    pass=$((pass + 1)); echo "ok   mochi-lock in dark style -> night lock screen"
else
    fail=$((fail + 1)); echo "FAIL mochi-lock in dark style"; echo "     expected: $expect"; echo "     got:      $got"
fi

echo "$pass passed, $fail failed"
[ "$fail" -eq 0 ]
