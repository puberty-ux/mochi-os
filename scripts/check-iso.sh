#!/usr/bin/env bash
# check-iso.sh ISO FOLDER : is everything in FOLDER (rootfs/) on the finished ISO as it should be? Content, owner, rights, SELinux labels, both boot menus.
#
# build-iso.sh calls it at the end, as root: what the kickstart promises is looked up in what people really download. An ISO with a mistake isn't handed over.
set -euo pipefail

iso=$1 want=$2
work=$(mktemp -d)
trap 'umount "$work/root/usr/lib/sysimage/rpm" 2> /dev/null || :; umount "$work/root" 2> /dev/null || :; umount "$work/iso" 2> /dev/null || :; rm -rf "$work"' EXIT
mkdir "$work/iso" "$work/root"
mount -o loop,ro "$iso" "$work/iso"
image=$(find "$work/iso/LiveOS" -type f -size +10M | head -1)
[ -n "$image" ] || { echo "ERROR: there is no system on this ISO" >&2; exit 1; }
mount -o loop,ro "$image" "$work/root"

bad=$(
    while IFS= read -r file; do
        there=$work/root/$file
        [ -f "$there" ] || { echo "missing: /$file"; continue; }
        cmp -s "$want/$file" "$there" || echo "changed: /$file"
        right=0644
        [ -x "$want/$file" ] && right=0755
        [ "$(stat -c '0%a %u:%g' "$there")" = "$right 0:0" ] || echo "is $(stat -c '0%a %u:%g' "$there"), not $right 0:0: /$file"
    done < <(find "$want" -type f -printf '%P\n')
    # Folders: root's, and nobody else may write there. (/, /etc and /usr belonged to user 1001 until 0.4.)
    { echo .; find "$want" -mindepth 1 -type d -printf '%P\n'; } | while IFS= read -r folder; do
        find "$work/root/$folder" -maxdepth 0 \( ! -uid 0 -o ! -gid 0 -a ! -path '*/polkit-1/rules.d' -o -perm /0022 \) -printf 'folder %m %U:%G: /%P\n'
    done
    chroot "$work/root" setfiles -n -v -F -e /proc -e /sys -e /dev -e /run -e /tmp /etc/selinux/targeted/contexts/files/file_contexts / 2>&1 |
        sed -n 's/^Would relabel/wrong SELinux label:/p'
    # The package that they came in agrees: later it is what repairs them and brings new ones. (Its list needs a place that can be written to.)
    cp -a "$work/root/usr/lib/sysimage/rpm" "$work/rpmdb" && mount --bind "$work/rpmdb" "$work/root/usr/lib/sysimage/rpm"
    chroot "$work/root" rpm -V mochi-desktop 2>&1 | sed 's/^/rpm -V mochi-desktop: /'
    umount "$work/root/usr/lib/sysimage/rpm"
    # The word that gives the kernel a picture without a driver: tests/test_boot_menus.py says why.
    grep -qs 'nomodeset vga=792 mochi.safegfx=1' "$work/iso/boot/grub2/grub.cfg" || echo "no line for safe graphics in the boot menu for BIOS"
    grep -qs 'nomodeset bochs.modeset=1 mochi.safegfx=1' "$work/iso/EFI/BOOT/grub.cfg" || echo "no line for safe graphics in the boot menu for UEFI"
)
if [ -n "$bad" ]; then
    echo "ERROR: the finished ISO isn't as it should be:" >&2
    printf '%s\n' "$bad" | head -30 >&2
    exit 1
fi
echo "$(find "$want" -type f | wc -l) files of Mochi are on the ISO: unchanged, root's, 0644 or 0755; every SELinux label is right; both boot menus have safe graphics."
