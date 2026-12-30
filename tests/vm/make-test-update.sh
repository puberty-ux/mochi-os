#!/bin/bash
# make-test-update.sh FOLDER : a later version of Mochi for the scenes phase8_*, signed with a key that is made here and thrown away. In a Fedora 45 container.
#
#   FOLDER/good/45   version 0.5.1, as scripts/make-update.sh hands it out
#   FOLDER/bad/45    version 0.5.2, which nobody signed: somebody else got at the update source
#   FOLDER/test.pub  the public half of the key
set -euo pipefail
out=$1 src=$(cd "$(dirname "$0")/../.." && pwd)
dnf -y -q install rpm-build rpm-sign createrepo_c systemd-rpm-macros gnupg2 python3 > /dev/null
rm -rf "$out"; mkdir -p "$out"; work=$(mktemp -d); chmod 755 "$work"
export GNUPGHOME=$work/key; mkdir -m 700 "$GNUPGHOME"
gpg --batch --quiet --passphrase '' --quick-gen-key 'Only for tests' ed25519 sign never
gpg --batch --armor --export > "$out/test.pub"
MOCHI_UPDATE_KEY=$(gpg --batch --export-secret-keys | base64 -w0); export MOCHI_UPDATE_KEY
export MOCHI_PUBLIC_KEY=$out/test.pub

package() {  # VERSION NEWS...
    rm -rf "$work/src"; mkdir "$work/src"; cp -a "$src"/{rootfs,packaging,scripts,CHANGES.md} "$work/src/"
    echo "$1" > "$work/src/rootfs/usr/share/mochi/version"
    { printf '# What is new\n\n## %s (3 January 2027)\n\n' "$1"; printf -- '- %s\n' "${@:2}"; echo; sed -n '/^## /,$p' "$src/CHANGES.md"; } > "$work/src/CHANGES.md"
    # What the scene looks for: the new bar and dock really run, and a settings file is a new one, too.
    printf '\nwith open(__import__("os").environ["XDG_RUNTIME_DIR"] + "/mochi-shell-is", "w") as _fh:\n    _fh.write("%s")\n' "$1" >> "$work/src/rootfs/usr/share/mochi/python/mochishell/common.py"
    echo "# (as it comes with $1)" | tee -a "$work/src/rootfs/etc/mochi/lowram.conf" >> "$work/src/rootfs/etc/sysctl.d/90-mochi-memory.conf"
    bash "$work/src/scripts/build-rpm.sh" "$work/rpm" > /dev/null
}
package 0.5.1 "This is only a test: a version that nobody has published" "Bar and dock start anew by themselves"
( cd "$work/src" && bash scripts/make-update.sh "$work"/rpm/mochi-desktop-0.5.1-*.rpm "$out/good" )
package 0.5.2 "A present from a stranger"
mkdir -p "$out/bad/45"; cp "$work"/rpm/mochi-desktop-0.5.2-*.rpm "$out/bad/45/"
createrepo_c --quiet "$out/bad/45"
( cd "$work/src" && python3 scripts/news.py --json 6 > "$out/bad/45/news.json" )
chmod -R a+rX "$out"; rm -rf "$work"; find "$out" -name '*.rpm' -o -name news.json
