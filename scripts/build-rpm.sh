#!/bin/bash
# Packs rootfs/ into the package mochi-desktop (docs/UPDATES.md). In a Fedora 45 container; needs rpm-build and python3.
#
#   scripts/build-rpm.sh [OUTPUT FOLDER]        the version is the one in rootfs/usr/share/mochi/version
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
out=${1:-$here/out}
version=$(< "$here/rootfs/usr/share/mochi/version")
python3 "$here/scripts/news.py" --check "$version"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/SOURCES" "$out"

# Two files belong to other packages (greetd, dnf5-plugin-automatic), and no two packages may have the same one: they travel beside, and mochi-setup puts them
# into their place. Folders and programs 0755, everything else 0644, whatever the umask of the checkout was.
tar -C "$here/rootfs" --exclude=__pycache__ --mode='u=rwX,go=rX' --owner=root:0 --group=root:0 \
    --transform='s,^\./etc/greetd/config.toml$,./usr/share/mochi/etc/greetd/config.toml,' \
    --transform='s,^\./etc/dnf/automatic.conf$,./usr/share/mochi/etc/dnf/automatic.conf,' \
    --sort=name -cf "$work/SOURCES/rootfs.tar" .
python3 "$here/scripts/news.py" --rpm > "$work/SOURCES/changelog"
cp "$here/packaging/filelist.py" "$work/SOURCES/"
# 0.5-rc1 comes before 0.5: RPM writes that with a tilde.
rpmbuild -bb --quiet --define "_topdir $work" --define "mochi_version ${version//-/\~}" "$here/packaging/mochi-desktop.spec"
rm -f "$out"/mochi-desktop-*.rpm
cp "$work"/RPMS/noarch/mochi-desktop-*.rpm "$out/"
( cd "$out" && sha256sum mochi-desktop-*.rpm > mochi-desktop.sha256 && ls -l mochi-desktop-*.rpm )
