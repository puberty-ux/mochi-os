#!/usr/bin/env bash
# Build the Mochi OS live ISO.
#
# Runs inside a privileged Fedora 45 container (loop devices are needed):
#   docker run --rm --privileged -v /dev:/dev -v "$PWD":/src -w /src \
#       registry.fedoraproject.org/fedora:45 bash scripts/build-iso.sh
#
# Output: out/mochi-os-<version>-x86_64.iso (+ .sha256) and out/logs/.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${OUT:-$SRC/out}"
VERSION="${MOCHI_VERSION:-$(cat "$SRC/rootfs/usr/share/mochi/version")}"
RELEASEVER=45
ISO_NAME="mochi-os-${VERSION}-x86_64.iso"
VOLID="MOCHI-OS-${VERSION//./-}"
VOLID="${VOLID^^}"                       # a disc label: capitals only
WORK=/var/tmp/mochi-build

log() { printf '\n==> %s\n' "$*"; }

log "Installing build tools"
# policycoreutils: Anaconda calls load_policy on the build host when it exits.
dnf -y -q install lorax-lmc-novirt pykickstart dbus-daemon policycoreutils tar rpm-build systemd-rpm-macros createrepo_c

# Anaconda's helper services talk over the system D-Bus, which a plain
# container doesn't run. Start one for the build.
if [ ! -S /run/dbus/system_bus_socket ]; then
    mkdir -p /run/dbus
    dbus-daemon --system --fork
fi

# Fedora's container keeps only the English part of every program, and Anaconda, which runs in it, would do the same on the ISO: until 0.5-test6
# Files and all the others spoke nothing but English, whatever language was chosen.
rm -f /etc/rpm/macros.image-language-conf
[ "$(rpm --eval '%_install_langs')" = all ] || { echo "RPM would leave translations out: $(rpm --eval '%_install_langs')"; exit 1; }

log "Checking the kickstart"
ksvalidator "$SRC/kickstart/mochi-live.ks"

log "Staging Mochi files and boot menus"
rm -rf /mochi-overlay "$WORK"
mkdir -p "$WORK" "$OUT/logs"
cp -a "$SRC/rootfs" /mochi-overlay
# Root's, whoever cloned the repository. (scripts/build-rpm.sh packs them as root's, and scripts/check-iso.sh compares the finished ISO with this copy.)
chown -R 0:0 /mochi-overlay
# Python caches left over from running the tests don't belong in the OS.
find /mochi-overlay -name __pycache__ -prune -exec rm -rf {} +
log "Packing them (mochi-desktop)"
bash "$SRC/scripts/build-rpm.sh" "$OUT"
rm -rf /mochi-repo
mkdir /mochi-repo
cp "$OUT"/mochi-desktop-*.noarch.rpm /mochi-repo/
createrepo_c --quiet /mochi-repo
cp -a /usr/share/lorax/templates.d/99-generic "$WORK/templates"
install -m 0644 "$SRC/boot/lorax/grub2-efi.cfg"  "$WORK/templates/live/config_files/x86/grub2-efi.cfg"
install -m 0644 "$SRC/boot/lorax/grub2-bios.cfg" "$WORK/templates/live/config_files/x86/grub2-bios.cfg"

# Keep Anaconda's own logs if the build fails. Anaconda writes them admin-only
# (0600), which stops CI (running as a normal user) from uploading them.
save_logs() {
    cp -a /tmp/*.log "$OUT/logs/" 2>/dev/null || :
    chmod -R a+rX "$OUT" 2>/dev/null || :
}
trap save_logs EXIT

log "Building the ISO (this takes a while)"
proxy_args=()
if [ -n "${MOCHI_BUILD_PROXY:-}" ]; then
    proxy_args=(--proxy "$MOCHI_BUILD_PROXY")
fi
livemedia-creator \
    --ks "$SRC/kickstart/mochi-live.ks" \
    --no-virt \
    --make-iso \
    --iso-only \
    --iso-name "$ISO_NAME" \
    --project "Mochi OS" \
    --releasever "$RELEASEVER" \
    --volid "$VOLID" \
    --lorax-templates "$WORK/templates" \
    --resultdir "$WORK/result" \
    --logfile "$OUT/logs/livemedia-creator.log" \
    --tmp "$WORK" \
    --compression xz \
    --compress-arg="-Xbcj x86" --compress-arg="-b 1M" --compress-arg="-Xdict-size 100%" \
    "${proxy_args[@]}"

log "Looking into the finished ISO"
bash "$SRC/scripts/check-iso.sh" "$WORK/result/$ISO_NAME" /mochi-overlay

mv "$WORK/result/$ISO_NAME" "$OUT/$ISO_NAME"
cp -a "$WORK/result"/*.log "$OUT/logs/" 2>/dev/null || :
( cd "$OUT" && sha256sum "$ISO_NAME" > "$ISO_NAME.sha256" )
log "Done: $OUT/$ISO_NAME ($(du -h "$OUT/$ISO_NAME" | cut -f1))"
log "SHA-256: $(cut -d' ' -f1 "$OUT/$ISO_NAME.sha256")"
