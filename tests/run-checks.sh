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

polkit_rules_parse() {
    local tmp
    tmp=$(mktemp --suffix=.js)
    cp rootfs/etc/polkit-1/rules.d/50-mochi-lowram.rules "$tmp"
    node --check "$tmp"
}

live_installer_rule_parses() {
    # livesys-mochi writes this polkit rule at live boot; check the embedded JavaScript.
    local tmp
    tmp=$(mktemp --suffix=.js)
    sed -n "/<< 'POLKIT_EOF'/,/^POLKIT_EOF/p" rootfs/usr/libexec/livesys/sessions.d/livesys-mochi | sed '1d;$d' > "$tmp"
    [ -s "$tmp" ] || { echo "rule not found in livesys-mochi"; return 1; }
    node --check "$tmp"
}

fuzzel_config_valid() {
    XDG_RUNTIME_DIR=$(mktemp -d) fuzzel --config rootfs/etc/xdg/fuzzel/fuzzel.ini --check-config
}

user_unit_valid() {
    # systemd-analyze needs a runtime dir to load the per-user unit paths.
    local rt rc
    rt=$(mktemp -d)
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

grub_gfx_snippet_valid() {
    sh rootfs/etc/grub.d/01_mochi_gfx > /tmp/mochi-gfx.cfg && grub2-script-check /tmp/mochi-gfx.cfg
}

# ---- run -------------------------------------------------------------------

echo "==> installing check tools"
dnf -y -q install dnf5-plugins pykickstart ShellCheck python3-pyflakes python3-gobject gtk4 libadwaita \
    libxml2 desktop-file-utils grub2-tools nodejs polkit fuzzel systemd >/dev/null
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
         rootfs/usr/share/mochi/labwc/autostart; do
    shell="sh"
    head -1 "$f" | grep -q bash && shell=bash
    check "shellcheck $f" shellcheck -s "$shell" "$f"
done

echo "==> python tools"
for f in rootfs/usr/bin/mochi-lowram rootfs/usr/bin/mochi-welcome rootfs/usr/libexec/mochi/mochi-lowram-helper \
         scripts/ppm2png.py scripts/record-demo.py tests/test_lowram.py; do
    check "pyflakes $f" python3 -m pyflakes "$f"
done
check "unit tests (Low-RAM mode)" python3 tests/test_lowram.py
check "session choice tests (Hyprland vs safe graphics)" bash tests/test_session.sh
check "systemd user unit: mochi-session.target" user_unit_valid rootfs/usr/lib/systemd/user/mochi-session.target

echo "==> config files"
check "xml: polkit action" xmllint --noout rootfs/usr/share/polkit-1/actions/org.mochi.lowram.policy
check "xml: labwc rc.xml" xmllint --noout rootfs/usr/share/mochi/labwc/rc.xml
check "desktop entry: mochi.desktop" desktop-file-validate rootfs/usr/share/wayland-sessions/mochi.desktop
for f in rootfs/usr/local/share/applications/*.desktop; do
    check "desktop entry: $(basename "$f") (hidden from launcher)" desktop-file-validate "$f"
done
check "launcher config (fuzzel --check-config)" fuzzel_config_valid
check "polkit rules parse (JavaScript)" polkit_rules_parse
check "live-USB installer rule parses (JavaScript)" live_installer_rule_parses
check "sysctl keys exist in this kernel" sysctl_keys_exist
check "hyprland.lua passes Hyprland --verify-config" hyprland_config_valid

echo "==> boot menus"
for f in boot/lorax/grub2-efi.cfg boot/lorax/grub2-bios.cfg; do
    check "grub2-script-check $f" grub_cfg_valid "$f"
done
check "grub2-script-check 01_mochi_gfx output" grub_gfx_snippet_valid

echo
if [ "$failures" -eq 0 ]; then echo "All checks passed."; else echo "$failures check(s) failed."; fi
exit "$failures"
