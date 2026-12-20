#!/usr/bin/env bash
# shellcheck disable=SC2329  # check functions are called indirectly through check()
# Static checks for Mochi OS. Runs inside a Fedora 45 container:
#   docker run --rm -v "$PWD":/src -w /src registry.fedoraproject.org/fedora:45 bash tests/run-checks.sh
set -uo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$SRC" || exit 1
failures=0
pass() { printf '  ok    %s\n' "$*"; }
fail() { printf '  FAIL  %s\n' "$*"; failures=$((failures + 1)); }
check() {
    local name="$1" out
    shift
    if out=$("$@" 2>&1); then pass "$name"; else fail "$name"; printf '%s\n' "$out" | sed 's/^/        /'; fi
}

# ---- compound checks -------------------------------------------------------

kickstart_repo_names_unique() {
    # Anaconda reuses (and leaves disabled) a system repo with the same name as a
    # kickstart repo, so a clash means that repo silently installs nothing.
    local name clash=""
    local system_ids
    system_ids=$(dnf repo list --all 2>/dev/null | awk 'NR > 1 {print $1}')
    while read -r name; do
        grep -qx "$name" <<< "$system_ids" && clash="$clash $name"
    done < <(sed -nE 's/^repo .*--name=([^ ]+).*/\1/p' kickstart/mochi-live.ks)
    [ -z "$clash" ] || { echo "kickstart repo name(s) clash with system repos:$clash"; return 1; }
}

kickstart_packages_exist() {
    local missing="" p
    while read -r p; do
        if [[ $p == @* ]]; then
            dnf -q group info "${p#@}" >/dev/null 2>&1 || missing="$missing $p"
        else
            [ -n "$(dnf -q repoquery --latest-limit 1 "$p" 2>/dev/null)" ] || missing="$missing $p"
        fi
    done < <(awk '/^%packages/{f=1;next} /^%end/{f=0} f && $0 !~ /^[[:space:]]*(#|$|-)/ {print $1}' kickstart/mochi-live.ks)
    [ -z "$missing" ] || { echo "missing:$missing"; return 1; }
}

kickstart_packages_resolve() {
    # Dry-run the whole %packages list (with its exclusions) into an empty root, so a
    # dependency clash shows up here instead of 20 minutes into an ISO build.
    local p root out
    local -a opts=() pkgs=()
    while read -r p; do
        if [[ $p == -* ]]; then opts+=("--exclude=${p#-}"); else pkgs+=("$p"); fi
    done < <(awk '/^%packages/{f=1;next} /^%end/{f=0} f && $0 !~ /^[[:space:]]*(#|$)/ {print $1}' kickstart/mochi-live.ks)
    root=$(mktemp -d)
    # dnf5 wants every option before the first package name.
    out=$(dnf --installroot="$root" --use-host-config --releasever=45 install --assumeno "${opts[@]}" "${pkgs[@]}" 2>&1)
    rm -rf "$root"
    if grep -q 'Transaction Summary' <<< "$out" && ! grep -qiE 'Failed to resolve|^ *Problem' <<< "$out"; then
        grep -iE 'total size|after this operation' <<< "$out" | head -3
        return 0
    fi
    grep -iE -A8 'Failed to resolve|Problem' <<< "$out" | head -30
    return 1
}

polkit_rules_behave() {
    # Runs every rule (including the one livesys-mochi writes at live boot)
    # against a fake polkit: who gets what without a password.
    local tmp
    tmp=$(mktemp --suffix=.js)
    sed -n "/<< 'POLKIT_EOF'/,/^POLKIT_EOF/p" rootfs/usr/libexec/livesys/sessions.d/livesys-mochi | sed '1d;$d' > "$tmp"
    [ -s "$tmp" ] || { echo "rule not found in livesys-mochi"; return 1; }
    node tests/test_polkit.js "$tmp"
}

fuzzel_config_valid() {
    XDG_RUNTIME_DIR=$(mktemp -d) fuzzel --config rootfs/etc/xdg/fuzzel/fuzzel.ini --check-config
}

user_unit_valid() {
    # systemd-analyze needs a runtime dir to load the per-user unit paths.
    local rt rc
    rt=$(mktemp -d)
    # verify also checks that ExecStart programs exist
    mkdir -p /usr/libexec/mochi && cp -a rootfs/usr/libexec/mochi/. /usr/libexec/mochi/
    XDG_RUNTIME_DIR="$rt" systemd-analyze verify --user --man=no "$1"
    rc=$?
    rm -rf "$rt"
    return "$rc"
}

sysctl_keys_exist() {
    local key
    while read -r key; do
        [ -e "/proc/sys/${key//.//}" ] || { echo "unknown sysctl: $key"; return 1; }
    done < <(grep -E '^[a-z]' rootfs/etc/sysctl.d/90-mochi-memory.conf | cut -d= -f1 | tr -d ' ')
}

hyprland_config_valid() {
    # Hyprland refuses to run as root, so verify as a normal user.
    id mochicheck >/dev/null 2>&1 || useradd -m mochicheck
    install -m 0644 rootfs/etc/skel/.config/hypr/hyprland.lua /tmp/mochi-hyprland.lua
    local out
    out=$(runuser -u mochicheck -- env XDG_RUNTIME_DIR=/tmp Hyprland --verify-config -c /tmp/mochi-hyprland.lua 2>&1)
    echo "$out"
    ! grep -qiE 'error|failed' <<< "$out"
}

grub_cfg_valid() {
    local tmp
    tmp=$(mktemp)
    sed -e 's/@ISOLABEL@/MOCHI/' -e 's#@KERNELPATH@#/images/pxeboot/vmlinuz#' \
        -e 's#@INITRDPATH@#/images/pxeboot/initrd.img#' -e 's/@ROOT@/root=live:CDLABEL=MOCHI/' \
        -e 's/@EXTRA@//' "$1" > "$tmp"
    grub2-script-check "$tmp"
}

driver_packages_exist() {
    # mochi-drivers installs from Fedora + RPM Fusion; every name it can plan must exist.
    # (Runs after the kickstart checks: it adds RPM Fusion to this container.)
    dnf -y -q install https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-45.noarch.rpm \
        https://mirrors.rpmfusion.org/nonfree/fedora/rpmfusion-nonfree-release-45.noarch.rpm >/dev/null || return 1
    local p missing="" n=0
    while read -r p; do
        n=$((n + 1))
        [ -n "$(dnf -q repoquery --latest-limit 1 "$p" 2>/dev/null)" ] || missing="$missing $p"
    done < <(python3 tests/test_drivers.py --list-packages)
    [ "$n" -gt 5 ] || { echo "only $n packages listed"; return 1; }
    [ -z "$missing" ] || { echo "missing:$missing"; return 1; }
}

ollama_dropin_valid() {
    # Verify Fedora's ollama.service together with Mochi's drop-in: any unknown
    # or invalid setting makes systemd-analyze print a warning, which fails this.
    dnf -y -q install ollama-base >/dev/null || return 1
    local d=/etc/systemd/system/ollama.service.d out
    mkdir -p "$d" /etc/mochi
    cp rootfs/etc/systemd/system/ollama.service.d/10-mochi.conf "$d/"
    cp rootfs/etc/mochi/ollama.env /etc/mochi/
    out=$(systemd-analyze verify ollama.service 2>&1) || { echo "$out"; return 1; }
    if grep -iE "unknown|invalid|ignoring|fail" <<< "$out"; then return 1; fi
    systemd-analyze cat-config systemd/system/ollama.service.d/10-mochi.conf >/dev/null 2>&1 || :
    # the settings file must only contain comments or VAR=value lines
    ! grep -vE '^(#.*|[A-Z_][A-Z0-9_]*=.*|)$' /etc/mochi/ollama.env
}

connections_opens() {
    # The window with NetworkManager, BlueZ and PipeWire all absent: it must
    # open and say so, not crash.
    dnf -y -q install weston google-noto-sans-fonts >/dev/null || return 1
    local rt shot rc
    rt=$(mktemp -d); chmod 700 "$rt"; shot="$rt/conn.png"
    XDG_RUNTIME_DIR="$rt" weston --backend=headless --socket=wayland-8 --width=900 --height=1600 \
        --idle-time=0 >/dev/null 2>&1 &
    local weston=$!
    sleep 2
    XDG_RUNTIME_DIR="$rt" WAYLAND_DISPLAY=wayland-8 GDK_BACKEND=wayland \
        MOCHI_PYDIR="$SRC/rootfs/usr/share/mochi/python" MOCHI_PW_DUMP=/nonexistent \
        DBUS_SYSTEM_BUS_ADDRESS=unix:path=/nonexistent \
        timeout 60 python3 scripts/screenshot-gtk.py rootfs/usr/bin/mochi-connections "$shot" 4 720x1400 \
        > "$rt/log" 2>&1
    rc=$?
    kill "$weston" 2>/dev/null
    grep -v "frame_timings\|session bus\|portal" "$rt/log"
    [ "$rc" -eq 0 ] && [ -s "$shot" ] && ! grep -q Traceback "$rt/log"
}

panel_opens() {
    # Open the real panel on a headless Wayland screen with the engine off and
    # render it to a PNG: catches crashes in the window code.
    dnf -y -q install weston google-noto-sans-fonts >/dev/null || return 1
    local rt shot rc
    rt=$(mktemp -d); chmod 700 "$rt"; shot="$rt/panel.png"
    XDG_RUNTIME_DIR="$rt" weston --backend=headless --socket=wayland-9 --width=900 --height=2400 \
        --idle-time=0 >/dev/null 2>&1 &
    local weston=$!
    sleep 2
    XDG_RUNTIME_DIR="$rt" WAYLAND_DISPLAY=wayland-9 GDK_BACKEND=wayland \
        MOCHI_PYDIR="$SRC/rootfs/usr/share/mochi/python" MOCHI_OLLAMA_URL=http://127.0.0.1:9 \
        MOCHI_REGISTRY=http://127.0.0.1:9 MOCHI_LOWRAM="$SRC/rootfs/usr/bin/mochi-lowram" \
        MOCHI_DRIVERS="$SRC/rootfs/usr/bin/mochi-drivers" \
        timeout 60 python3 scripts/screenshot-gtk.py rootfs/usr/bin/mochi-ai-panel "$shot" 5 760x2200 \
        > "$rt/log" 2>&1
    rc=$?
    kill "$weston" 2>/dev/null
    grep -v "frame_timings\|session bus" "$rt/log"
    [ "$rc" -eq 0 ] && [ -s "$shot" ] && ! grep -q Traceback "$rt/log"
}

grub_gfx_snippet_valid() {
    sh rootfs/etc/grub.d/01_mochi_gfx > /tmp/mochi-gfx.cfg && grub2-script-check /tmp/mochi-gfx.cfg
}

# ---- run -------------------------------------------------------------------

echo "==> installing check tools"
dnf -y -q install dnf5-plugins pykickstart ShellCheck python3-pyflakes python3-gobject gtk4 libadwaita \
    libxml2 desktop-file-utils grub2-tools nodejs polkit fuzzel systemd python3-dbusmock dbus-daemon \
    pipewire wireplumber pipewire-utils pipewire-pulseaudio pulseaudio-utils >/dev/null
dnf -y -q copr enable sdegler/hyprland >/dev/null
dnf -y -q install --setopt=install_weak_deps=False hyprland >/dev/null

echo "==> kickstart"
check "ksvalidator mochi-live.ks" ksvalidator kickstart/mochi-live.ks
check "kickstart repo names don't clash with the build machine's repos" kickstart_repo_names_unique
check "every package/group in the kickstart exists (Fedora 45 + Hyprland COPR)" kickstart_packages_exist
check "the whole package list installs together (no dependency clashes)" kickstart_packages_resolve

echo "==> shell scripts"
for f in scripts/build-iso.sh scripts/boot-test.sh tests/run-checks.sh tests/test_session.sh \
         rootfs/usr/bin/mochi-session rootfs/usr/libexec/mochi/mochi-session-ready rootfs/usr/bin/mochi-lock \
         rootfs/etc/grub.d/01_mochi_gfx rootfs/usr/libexec/livesys/sessions.d/livesys-mochi \
         rootfs/usr/share/mochi/labwc/autostart rootfs/usr/libexec/mochi/mochi-aiboost-watch \
         tests/test_aiboost_watch.sh; do
    shell="sh"
    head -1 "$f" | grep -q bash && shell=bash
    check "shellcheck $f" shellcheck -s "$shell" "$f"
done

echo "==> python tools"
for f in rootfs/usr/bin/mochi-lowram rootfs/usr/bin/mochi-welcome rootfs/usr/libexec/mochi/mochi-lowram-helper \
         rootfs/usr/bin/mochi-drivers scripts/ppm2png.py scripts/record-demo.py tests/test_lowram.py \
         tests/test_drivers.py rootfs/usr/bin/mochi-ai rootfs/usr/share/mochi/python/mochi_ai.py tests/test_ai.py \
         rootfs/usr/bin/mochi-ai-panel scripts/screenshot-gtk.py \
         rootfs/usr/bin/mochi-net rootfs/usr/share/mochi/python/mochi_net.py tests/test_net.py \
         rootfs/usr/bin/mochi-bt rootfs/usr/share/mochi/python/mochi_bt.py tests/test_bt.py \
         rootfs/usr/bin/mochi-sound rootfs/usr/share/mochi/python/mochi_sound.py tests/test_sound.py \
         rootfs/usr/bin/mochi-connections; do
    check "pyflakes $f" python3 -m pyflakes "$f"
done
check "unit tests (Low-RAM mode)" python3 tests/test_lowram.py
check "session choice tests (Hyprland vs safe graphics)" bash tests/test_session.sh
check "driver tool tests (fake NVIDIA/AMD/Intel PCs)" python3 tests/test_drivers.py
check "AI engine tests (fake Ollama, fake model library)" python3 tests/test_ai.py
check "network tests (fake NetworkManager on a private bus)" python3 tests/test_net.py
check "Bluetooth tests (fake BlueZ, pairing agent)" python3 tests/test_bt.py
check "sound tests (real PipeWire with pretend devices)" python3 tests/test_sound.py
for f in rootfs/usr/lib/systemd/user/*.service rootfs/usr/lib/systemd/user/*.target; do
    check "systemd user unit: $(basename "$f")" user_unit_valid "$f"
done
check "AI Boost watcher tests (fake memory pressure)" bash tests/test_aiboost_watch.sh

echo "==> config files"
for f in rootfs/usr/share/polkit-1/actions/*.policy; do
    check "xml: polkit action $(basename "$f")" xmllint --noout "$f"
done
check "systemd: ollama.service settings for Mochi" ollama_dropin_valid
check "xml: labwc rc.xml" xmllint --noout rootfs/usr/share/mochi/labwc/rc.xml
check "desktop entry: mochi.desktop" desktop-file-validate rootfs/usr/share/wayland-sessions/mochi.desktop
check "desktop entry: org.mochi.AI.desktop" desktop-file-validate rootfs/usr/share/applications/org.mochi.AI.desktop
check "desktop entry: org.mochi.Connections.desktop" desktop-file-validate rootfs/usr/share/applications/org.mochi.Connections.desktop
check "Mochi Connections opens and draws (headless, no services running)" connections_opens
for f in rootfs/usr/share/icons/hicolor/scalable/apps/*.svg; do
    check "icon: $(basename "$f") is valid SVG" xmllint --noout "$f"
done
check "Mochi AI panel opens and draws (headless, engine off)" panel_opens
for f in rootfs/usr/local/share/applications/*.desktop; do
    check "desktop entry: $(basename "$f") (hidden from launcher)" desktop-file-validate "$f"
done
check "launcher config (fuzzel --check-config)" fuzzel_config_valid
check "polkit rules decide correctly (Low-RAM, AI engine, live installer)" polkit_rules_behave
check "sysctl keys exist in this kernel" sysctl_keys_exist
check "hyprland.lua passes Hyprland --verify-config" hyprland_config_valid

echo "==> graphics drivers"
check "every package mochi-drivers can install exists (Fedora 45 + RPM Fusion)" driver_packages_exist

echo "==> boot menus"
for f in boot/lorax/grub2-efi.cfg boot/lorax/grub2-bios.cfg; do
    check "grub2-script-check $f" grub_cfg_valid "$f"
done
check "grub2-script-check 01_mochi_gfx output" grub_gfx_snippet_valid

echo
if [ "$failures" -eq 0 ]; then echo "All checks passed."; else echo "$failures check(s) failed."; fi
exit "$failures"
