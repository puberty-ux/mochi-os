#!/bin/bash
# Puts one version of Mochi into the update source, where installed PCs find it (docs/UPDATES.md).
#
#   scripts/make-update.sh PACKAGE.rpm FOLDER   sign it, put it into FOLDER/45, keep the two before it, write the lists anew
#   scripts/make-update.sh --check-key          only: is the key there, and is it the one that Mochi trusts?
#   scripts/make-update.sh --nothing-yet FOLDER a source without any package, before the first one: PCs learn that there is nothing newer. (Needs no key)
#
# MOCHI_UPDATE_KEY   the secret half of Mochi's key, in one line (base64). It lies at GitHub (Settings > Secrets and variables > Actions) and with the owner,
#                    nowhere else. Never written to the log, and to the disk only for as long as this runs.
# MOCHI_PUBLIC_KEY   the public half; without it the one that Mochi brings along
# Needs: gnupg2; for packages also rpm-sign, for every source createrepo_c.
set -euo pipefail
here=$(cd "$(dirname "$0")/.." && pwd)
public=${MOCHI_PUBLIC_KEY:-$here/rootfs/etc/pki/rpm-gpg/RPM-GPG-KEY-mochi-os}
no() { echo "ERROR: $*" >&2; exit 1; }

if [ "${1:-}" = --nothing-yet ]; then
    folder=${2:?into which folder?}/45
    [ ! -e "$folder" ] || no "there is an update source already"
    mkdir -p "$folder"
    createrepo_c --quiet "$folder"
    python3 "$here/scripts/news.py" --json 6 > "$folder/news.json"
    echo "The update source is there, without a package"
    exit 0
fi

[ -n "${MOCHI_UPDATE_KEY:-}" ] || no "the signing key isn't there (the secret MOCHI_UPDATE_KEY; docs/UPDATES.md)"
work=$(mktemp -d)
trap 'gpgconf --homedir "$work/home" --kill all 2>/dev/null; rm -rf "$work"' EXIT
export GNUPGHOME=$work/home
mkdir -m 700 "$GNUPGHOME"
{ tr -d '[:space:]' <<< "$MOCHI_UPDATE_KEY" | base64 -d 2>/dev/null | gpg --batch --quiet --import 2>/dev/null; } || no "MOCHI_UPDATE_KEY isn't a key: was the whole line copied?"
unset MOCHI_UPDATE_KEY
fingerprint() { awk -F: '$1 == "fpr" {print $10; exit}'; }
key=$(gpg --batch --list-secret-keys --with-colons | fingerprint)
trusted=$(gpg --batch --show-keys --with-colons "$public" 2>/dev/null | fingerprint)
[ -n "$key" ] && [ "$key" = "$trusted" ] || no "this is another key ($key) than the one that Mochi trusts ($trusted)"
echo "The key is there, and it is the one that Mochi trusts: $key"
[ "${1:-}" != --check-key ] || exit 0

package=${1:?which package?} folder=${2:?into which folder?}/45
name=$(rpm -qp --qf '%{NAME}' "$package" 2>/dev/null)
new=$(rpm -qp --qf '%{VERSION}-%{RELEASE}' "$package" 2>/dev/null)
[ "$name" = mochi-desktop ] || no "$package is no package of Mochi's"
case "$new" in *~*) [ -n "${MOCHI_TRY:-}" ] || no "$new is a version for trying things out, not for everybody" ;; esac
mkdir -p "$folder"
# Newer than all that are there? (Nobody's PC goes back to an older one.)
newer() { [ "$(rpm --eval "%{lua: print(rpm.vercmp('$1', '$2'))}")" = 1 ]; }
same() { rpm -qp --qf '%{SHA256HEADER}' "$1" 2>/dev/null; }          # (what a signature is made for; the signature itself isn't in it)
for old in "$folder/$name"-*.rpm; do
    [ -e "$old" ] || continue
    is=$(rpm -qp --qf '%{VERSION}-%{RELEASE}' "$old" 2>/dev/null)
    if [ "$new" = "$is" ] && [ "$(same "$old")" = "$(same "$package")" ]; then echo "$new is in the update source already, the very same package"; exit 0; fi
    newer "$new" "$is" || no "$new isn't newer than $is, which is there already"
done

file=$folder/$name-$new.noarch.rpm
cp "$package" "$file"
rpmsign --define '_openpgp_sign gpg' --define "_openpgp_sign_id $key" --define "_gpg_name $key" --addsign "$file" > /dev/null
# As an installed PC will look at it: does a system that knows only this one key accept it?
rpmkeys --define "_dbpath $work/db" --import "$public"
said=$(rpmkeys --define "_dbpath $work/db" --checksig --verbose "$file") || no "the signature isn't accepted: $said"
grep -qi "signature.*: OK" <<< "$said" || no "it isn't signed: $said"

# Three versions stay: whoever goes back can fetch the one before, too.
find "$folder" -name "$name-*.rpm" -printf '%f\n' | sort -V -r | tail -n +4 | while read -r gone; do rm -f "${folder:?}/$gone"; done
createrepo_c --quiet --update --retain-old-md 2 "$folder"
gpg --batch --yes --quiet --armor --local-user "$key" --detach-sign "$folder/repodata/repomd.xml"
python3 "$here/scripts/news.py" --json 6 > "$folder/news.json"
[ "$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))[0]["version"])' "$folder/news.json")" = "${new%-*}" ] || [ -n "${MOCHI_TRY:-}" ] || no "CHANGES.md doesn't begin with ${new%-*}"
echo "In the update source: $(basename "$file"), $(($(stat -c %s "$file") / 1024)) KB"
ls "$folder"/*.rpm
