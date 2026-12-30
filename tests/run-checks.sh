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
    if out=$("$@" 2>&1); then
        pass "$name"
        [[ $out == note:* ]] && printf '%s\n' "$out" | sed 's/^/        /'
    else
        fail "$name"
        printf '%s\n' "$out" | sed 's/^/        /'
    fi
    return 0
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

package_is_made() {
    # Mochi's own files as a package, and a small source with it, so that the checks of the kickstart below find it like all others.
    rm -rf /mochi-repo && mkdir /mochi-repo || return 1
    bash scripts/build-rpm.sh /mochi-repo > /dev/null && createrepo_c -q /mochi-repo || return 1
    printf '[mochi-check]\nname=Mochi, as it is here\nbaseurl=file:///mochi-repo\ngpgcheck=0\nmetadata_expire=1\n' > /etc/yum.repos.d/mochi-check.repo
    # The two files that belong to other packages travel beside; everything in /etc is the people's, too; without the package there is no desktop.
    local p
    p=$(ls /mochi-repo/mochi-desktop-*.rpm)
    ! rpm -qpl "$p" | grep -xE '/etc/(greetd/config.toml|dnf/automatic.conf)' || return 1
    diff <(rpm -qpl "$p" | grep '^/etc/' | sort) <({ rpm -qpc "$p"; rpm -qp --qf '[%{FILEMODES:perms} %{FILENAMES}\n]' "$p" | sed -n 's/^d[^ ]* //p' | grep '^/etc/'; } | sort)
}

system_files_belong_to_root() {
    # The package, made from a checkout that belongs to somebody else, once with strict rights (077) and once with careless ones (000): everything is root's,
    # 0755 or 0644, and unchanged. (Until 0.4, user 1001 of the build PC owned / and /etc of the finished system.)
    local t bad rights
    for rights in go= a+w; do
        t=$(mktemp -d) || return 1
        cp -a CHANGES.md packaging rootfs scripts "$t/" && chown -R 1001:1001 "$t" && chmod -R "$rights" "$t/rootfs" || return 1
        (umask 077; bash "$t/scripts/build-rpm.sh" "$t/out" > "$t/log" 2>&1) || { tail -5 "$t/log"; return 1; }
        mkdir "$t/got" && rpm2archive -n < "$(ls "$t"/out/*.rpm)" | tar x -C "$t/got"
        mv "$t/got/usr/share/mochi/etc/greetd/config.toml" "$t/got/etc/greetd/" 2> /dev/null || { mkdir -p "$t/got/etc/greetd" && mv "$t/got/usr/share/mochi/etc/greetd/config.toml" "$t/got/etc/greetd/"; }
        mv "$t/got/usr/share/mochi/etc/dnf/automatic.conf" "$t/got/etc/dnf/" && rm -r "$t/got/usr/share/mochi/etc"
        bad=$(rpm -qp --qf '[%{FILEMODES:perms} %{FILEUSERNAME}:%{FILEGROUPNAME} %{FILENAMES}\n]' "$t"/out/*.rpm | grep -vE '^(drwxr-xr-x|-rw-r--r--|-rwxr-xr-x|lrwxrwxrwx) root:root '
              rpm -qp --qf '[%{FILEMODES:perms} %{FILENAMES}\n]' "$t"/out/*.rpm | grep -qx -- '-rwxr-xr-x /usr/bin/mochi-shell' || echo "mochi-shell can't be started"
              diff -r --no-dereference --exclude=__pycache__ rootfs "$t/got" 2>&1)
        rm -rf "$t"
        [ -z "$bad" ] || { printf '%s\n' "$rights: $bad" | head -10; return 1; }
    done
}

files_are_clean() {
    # Every program can be started; nothing is everybody's to change, and nothing runs with more rights than whoever starts it; no home folder of
    # somebody in the system's settings; the AI engine is nowhere told to listen to the whole network.
    local bad
    bad=$(find rootfs/usr/bin rootfs/usr/libexec/mochi -name __pycache__ -prune -o -type f ! -executable -printf "can't be started: %p\n"
          find rootfs -name __pycache__ -prune -o ! -type l -perm /6002 -printf '%m: %p\n'
          grep -rnE '/home/[a-z_][a-z0-9_-]*' rootfs/etc --exclude-dir=skel
          grep -rnE '^[^#]*OLLAMA_HOST *= *"?(0\.0\.0\.0|\[?::|:)' rootfs scripts kickstart --exclude-dir=__pycache__)
    [ -z "$bad" ] || { echo "$bad" | head -20; return 1; }
}

labels_need_no_selinux() {
    # Where the building PC's kernel has no SELinux (GitHub's), restorecon does nothing and says that all is well. The kickstart mustn't count on it.
    ! grep -nE '^[^#]*\brestorecon\b' kickstart/mochi-live.ks || return 1
    grep -qE '^labels$' kickstart/mochi-live.ks && grep -q 'setfiles "\$@" -F ' kickstart/mochi-live.ks
}

copr_on_a_leash() {
    # The community repository may bring Hyprland and what belongs to it, nothing else; the ISO's build and the finished system say the same.
    # hyprland was just installed here through the system's own file, with its key: so the signature was checked, too.
    local here there other
    here=$(sed -n 's/^includepkgs=//p' rootfs/etc/yum.repos.d/_copr_sdegler-hyprland.repo)
    there=$(sed -n 's/^repo --name=copr-hyprland .*--includepkgs=\([^ ]*\).*/\1/p' kickstart/mochi-live.ks)
    [ -n "$here" ] && [ "$here" = "$there" ] || { echo "the system says '$here', the build '$there'"; return 1; }
    grep -qx 'gpgcheck=1' rootfs/etc/yum.repos.d/_copr_sdegler-hyprland.repo || { echo "signatures aren't checked"; return 1; }
    rpm -q --qf '%{RSAHEADER:pgpsig}\n' hyprland | grep -q c043104207862204 || { echo "hyprland isn't signed with the key in rootfs/etc/pki/rpm-gpg"; return 1; }
    other=$(dnf -q repoquery --qf '%{name} %{reponame}\n' --latest-limit 1 'kitty' 'waybar' 'mesa*' 'wayland*' 'libinput*' 2> /dev/null | grep -i copr)
    [ -z "$other" ] || { echo "would come from the community repository: $other"; return 1; }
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

terminal_defaults_valid() {
    # The dconf keyfile compiles, and the palette it names exists with every colour.
    local out
    out=$(mktemp) || return 1
    dconf compile "$out" rootfs/etc/dconf/db/local.d || { rm -f "$out"; return 1; }
    rm -f "$out"
    grep -q "^palette='mochi'$" rootfs/etc/dconf/db/local.d/20-mochi-ptyxis || return 1
    python3 - rootfs/etc/skel/.local/share/org.gnome.Ptyxis/palettes/mochi.palette << 'PYEOF'
import configparser, re, sys
c = configparser.ConfigParser(interpolation=None)
c.optionxform = str
c.read(sys.argv[1])
keys = ["Foreground", "Background", "Cursor"] + [f"Color{i}" for i in range(16)]
for part in ("Light", "Dark"):
    for k in keys:
        assert re.fullmatch(r"#[0-9a-f]{6}", c[part][k]), (part, k)
assert c["Palette"]["Name"] == "Mochi"
PYEOF
}

default_apps_valid() {
    python3 - rootfs/etc/xdg/mimeapps.list kickstart/mochi-live.ks << 'PYEOF'
import configparser, os, sys
c = configparser.ConfigParser(interpolation=None, strict=True, delimiters=("=",))
c.optionxform = str
c.read(sys.argv[1])
assert c.sections() == ["Default Applications", "Added Associations"], c.sections()
d = c["Default Applications"]
for mime, apps in c["Added Associations"].items():
    assert apps.endswith(".desktop;") and d.get(mime) == apps[:-1], (mime, apps)
# desktop file -> the package that ships it (must be in the kickstart)
owners = {"org.gnome.Papers": "papers", "org.gnome.Loupe": "loupe", "org.gnome.Showtime": "showtime",
          "org.gnome.Rhythmbox3": "rhythmbox", "libreoffice-writer": "libreoffice-writer",
          "libreoffice-calc": "libreoffice-calc", "libreoffice-impress": "libreoffice-impress",
          "org.mozilla.firefox": "firefox", "org.gnome.TextEditor": "gnome-text-editor",
          "gnome-disk-image-mounter": "gnome-disk-utility", "org.gnome.FileRoller": "file-roller", "gnome-software-local-file-packagekit": "gnome-software",
          "org.gnome.Nautilus": "nautilus", "org.gnome.Calendar": "gnome-calendar"}
pkgs = set()
with open(sys.argv[2]) as fh:
    inside = False
    for line in fh:
        w = line.split()
        if w[:1] == ["%packages"]: inside = True; continue
        if w[:1] == ["%end"]: inside = False
        if inside and w and not w[0].startswith(("#", "-")): pkgs.add(w[0])
for mime, app in d.items():
    assert "/" in mime and app.endswith(".desktop"), (mime, app)
    if app.startswith("org.mochi."):
        assert os.path.exists(f"rootfs/usr/share/applications/{app}"), f"{mime}: {app} doesn't exist"
        continue
    owner = owners.get(app[:-len(".desktop")])
    assert owner, f"{mime}: {app} is not one of Mochi's default apps"
    assert owner in pkgs, f"{app} needs package {owner} in the kickstart"
must = {"application/pdf": "org.gnome.Papers", "image/png": "org.gnome.Loupe", "image/jpeg": "org.gnome.Loupe",
        "video/mp4": "org.gnome.Showtime", "video/webm": "org.gnome.Showtime", "audio/mpeg": "org.gnome.Rhythmbox3",
        "audio/x-flac": "org.gnome.Rhythmbox3", "audio/flac": "org.gnome.Rhythmbox3",
        "audio/ogg": "org.gnome.Rhythmbox3", "audio/x-wav": "org.gnome.Rhythmbox3", "audio/AMR": "org.gnome.Showtime", "text/plain": "org.gnome.TextEditor", "text/html": "org.mozilla.firefox",
        "x-scheme-handler/https": "org.mozilla.firefox", "inode/directory": "org.gnome.Nautilus",
        "application/zip": "org.gnome.FileRoller", "application/x-rpm": "gnome-software-local-file-packagekit", "application/x-shellscript": "org.gnome.TextEditor",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "libreoffice-writer",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "libreoffice-calc",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation": "libreoffice-impress",
        "application/vnd.oasis.opendocument.text": "libreoffice-writer"}
for mime, app in must.items():
    assert d.get(mime) == app + ".desktop", f"{mime} opens with {d.get(mime)}, expected {app}"
PYEOF
}

gnome_settings_pages() {
    # Fake gnome-control-center: print what it was started with.
    local dir out rc=0
    dir=$(mktemp -d) || return 1
    # shellcheck disable=SC2016  # the fake script expands these, not this one
    printf '#!/bin/sh\necho "$XDG_CURRENT_DESKTOP $*"\n' > "$dir/gcc"; chmod +x "$dir/gcc"
    out=$(XDG_CURRENT_DESKTOP=Hyprland MOCHI_GCC="$dir/gcc" bash rootfs/usr/bin/mochi-gnome-settings users)
    [ "$out" = "GNOME system users" ] || { echo "users: got '$out'"; rc=1; }
    out=$(MOCHI_GCC="$dir/gcc" bash rootfs/usr/bin/mochi-gnome-settings online-accounts)
    [ "$out" = "GNOME online-accounts" ] || { echo "online-accounts: got '$out'"; rc=1; }
    # Pages that would show switches doing nothing outside GNOME are refused.
    for p in display mouse keyboard multitasking notifications; do
        if MOCHI_GCC="$dir/gcc" bash rootfs/usr/bin/mochi-gnome-settings "$p" > /dev/null 2>&1; then
            echo "page $p should be refused"; rc=1
        fi
    done
    # Every launcher entry uses an allowed page.
    grep -h '^Exec=mochi-gnome-settings' rootfs/usr/share/applications/org.mochi.Settings.*.desktop | while read -r line; do
        read -r -a cmd <<< "${line#Exec=}"
        MOCHI_GCC="$dir/gcc" bash "rootfs/usr/bin/${cmd[0]}" "${cmd[@]:1}" > /dev/null 2>&1 \
            || { echo "bad entry: $line"; exit 1; }
    done || rc=1
    rm -rf "$dir"
    return "$rc"
}

demo_guest_scripts_clean() {
    # The shell scripts record-demo.py runs inside the VM: shellcheck them too.
    local dir rc=0
    dir=$(mktemp -d) || return 1
    python3 - "$dir" << 'PYEOF' || { rm -rf "$dir"; return 1; }
import importlib.util, sys
spec = importlib.util.spec_from_file_location("rd", "scripts/record-demo.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
for name in ("GUEST_SCRIPT", "SAFE_SCRIPT", "POLKIT_SCRIPT", "APPS_SCRIPT", "SHELL_SCRIPT"):
    with open(f"{sys.argv[1]}/{name}.sh", "w") as fh:
        fh.write(getattr(m, name).replace("__SLOW__", "12").replace("__PORT__", "8099"))
PYEOF
    shellcheck -s sh -S warning "$dir"/*.sh || rc=1
    rm -rf "$dir"
    return "$rc"
}

safe_portals_valid() {
    # Every portal the safe session asks for must be one the image installs.
    local p
    for p in $(sed -n 's/^[a-zA-Z.]*=//p' rootfs/usr/share/xdg-desktop-portal/x-mochi-safe-portals.conf | tr ';' ' '); do
        [ "$p" = none ] && continue   # "none": no portal for that feature
        grep -qx "xdg-desktop-portal-$p" <(awk '/^%packages/{f=1;next} /^%end/{f=0} f {print $1}' kickstart/mochi-live.ks) \
            || { echo "portal '$p' is not in the kickstart"; return 1; }
    done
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
    # "Problem" with a transaction below it is only a remark: a newer version doesn't fit yet (its
    # repository is in the middle of an update), so an older one that fits is taken. The installer
    # that builds the ISO does the same (Fedora's best=False).
    if grep -q 'Transaction Summary' <<< "$out" && ! grep -qi 'Failed to resolve' <<< "$out"; then
        if grep -q '^ *Problem' <<< "$out"; then
            echo "note: newer versions that don't fit together yet are left out:"
            grep -A2 '^ *Problem' <<< "$out" | head -6 | cut -c1-180
        fi
        # What comes along by itself and is promised: Persian without the internet, and the tools that the driver's helper calls.
        for p in libreoffice-langpack-fa vazirmatn-vf-fonts firefox-langpacks mokutil grub2-tools-minimal; do
            grep -qE "^ +$p +(x86_64|noarch) " <<< "$out" || { echo "$p doesn't come along any more"; return 1; }
        done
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
    XDG_RUNTIME_DIR=$(mktemp -d) fuzzel --config rootfs/usr/share/mochi/fuzzel.ini --check-config
}

user_unit_valid() {
    # systemd-analyze needs a runtime dir to load the per-user unit paths.
    local rt rc
    rt=$(mktemp -d)
    # verify also checks that ExecStart programs exist
    mkdir -p /usr/libexec/mochi && cp -a rootfs/usr/libexec/mochi/. /usr/libexec/mochi/
    cp -a rootfs/usr/bin/mochi-shell rootfs/usr/bin/mochi-update /usr/bin/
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
    # The person's file, Mochi's own part of the setup (/usr/share/mochi/hypr) and the
    # generated look, in every look, with the lens and in low-resource mode.
    # Hyprland refuses to run as root, so verify as a normal user.
    id mochicheck >/dev/null 2>&1 || useradd -m mochicheck
    mkdir -p /usr/share/mochi/hypr
    install -m 0644 rootfs/usr/share/mochi/hypr/*.lua /usr/share/mochi/hypr/
    local home out rc=0
    home=$(mktemp -d)
    mkdir -p "$home/mochi" "$home/hypr"
    install -m 0644 rootfs/etc/skel/.config/hypr/hyprland.lua "$home/hypr/"
    python3 - "$home" << 'PYEOF' || return 1
import sys
sys.path.insert(0, "rootfs/usr/share/mochi/python")
import mochi_look, mochi_prefs, mochi_theme
for n, changes in enumerate([{}, *({"look": k} for k in mochi_theme.LOOK_NAMES), {"glass_style": "lens"},
                             *({"performance": k} for k in mochi_theme.PERFORMANCE),
                             {"high_contrast": True, "magnifier": True}, {"reduced_motion": True}, {"motion_speed": 0.5}]):
    p = mochi_prefs.clean({})
    if "look" in changes:
        p.update(mochi_prefs.choose_look(p, changes["look"]))
    else:
        p.update(changes)
    with open(f"{sys.argv[1]}/look-{n}.lua", "w") as fh:
        fh.write(mochi_look.hypr_lua(mochi_theme.resolve(p), p))
    with open(f"{sys.argv[1]}/lock-{n}.conf", "w") as fh:
        fh.write(mochi_look.hyprlock_conf(mochi_theme.resolve(p), p, "/usr/share/mochi/wallpapers"))
PYEOF
    chmod -R a+rX "$home"
    for look in "$home"/look-*.lua; do
        cp "$look" "$home/mochi/look.lua"; chmod a+r "$home/mochi/look.lua"
        out=$(runuser -u mochicheck -- env XDG_RUNTIME_DIR=/tmp XDG_CONFIG_HOME="$home" \
              Hyprland --verify-config -c "$home/hypr/hyprland.lua" 2>&1)
        if grep -qiE 'error|failed' <<< "$out" || ! grep -q 'config ok' <<< "$out"; then
            echo "$(basename "$look"):"; tail -15 <<< "$out"; rc=1
        fi
    done
    # hyprlock reads its file, says what it doesn't know, and then ends here, because there is no desktop to lock.
    for look in "$home"/lock-*.conf; do
        out=$(runuser -u mochicheck -- env -u WAYLAND_DISPLAY XDG_RUNTIME_DIR=/tmp hyprlock --config "$look" 2>&1)
        if grep -qi 'config.*error' <<< "$out" || ! grep -qi 'wayland' <<< "$out"; then
            echo "$(basename "$look"):"; head -8 <<< "$out"; rc=1
        fi
    done
    # mochi.lua goes on without this file when something is wrong in it, and says nothing.
    echo "dofile('/usr/share/mochi/hypr/windows.lua')" > "$home/windows-only.lua"; chmod a+r "$home/windows-only.lua"
    out=$(runuser -u mochicheck -- env XDG_RUNTIME_DIR=/tmp Hyprland --verify-config -c "$home/windows-only.lua" 2>&1)
    grep -q 'config ok' <<< "$out" || { echo "windows.lua:"; tail -5 <<< "$out"; rc=1; }
    rm -rf "$home"
    return "$rc"
}

boot_splash_complete() {
    # Every picture Plymouth asks for is in the theme or copied there by the kickstart,
    # and the installer's branding folder is the one os-release leads to.
    local p dir=rootfs/usr/share/plymouth/themes/mochi root
    for p in watermark throbber-0001 throbber-0036 animation-0001 lock entry bullet; do
        [ -s "$dir/$p.png" ] || { echo "missing: $p.png"; return 1; }
    done
    grep -q '^for picture in capslock keyboard keymap-render' rootfs/usr/libexec/mochi/mochi-setup || return 1
    root=$(mktemp -d)
    mkdir -p "$root/etc" "$root/usr/lib" "$root/usr/share/mochi"
    cp /usr/lib/os-release "$root/usr/lib/"
    ln -s ../usr/lib/os-release "$root/etc/os-release"
    cp rootfs/usr/share/mochi/version "$root/usr/share/mochi/"
    bash rootfs/usr/libexec/mochi/mochi-identity "$root" || return 1
    # shellcheck disable=SC1091,SC2153  # the file was just written; NAME is in it
    ( . "$root/etc/os-release" && [ "$NAME" = "Mochi OS" ] && [ "$ID-$VERSION_ID" = "fedora-45" ] \
        && [ -s "rootfs/usr/share/cockpit/branding/$ID-$VARIANT_ID/logo.png" ] && [ ! -L "$root/etc/os-release" ] ) || return 1
    grep -q '^Mochi OS release 45$' "$root/etc/system-release" || return 1
    rm -rf "$root"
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
    done < <(python3 tests/test_drivers.py --list-packages
             PYTHONPATH=rootfs/usr/share/mochi/python python3 -c 'import mochi_features as m; print(*[p for f in m.FEATURES.values() for p in f.get("packages", ())], sep="\n")')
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
    # It listens on this PC only: Mochi's word comes after the package's, and the settings file (which comes last) doesn't say anything else.
    out=$(cat /usr/lib/systemd/system/ollama.service "$d/10-mochi.conf" | sed -nE 's/^Environment="?OLLAMA_HOST=([^"]*)"?$/\1/p' | tail -1)
    [ "$out" = 127.0.0.1:11434 ] || { echo "the engine would listen on '$out'"; return 1; }
    ! grep -q '^OLLAMA_HOST' /etc/mochi/ollama.env || return 1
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
    pipewire wireplumber pipewire-utils pipewire-pulseaudio pulseaudio-utils \
    labwc grim wl-clipboard cliphist dconf gtk4-layer-shell python3-psutil mako libnotify wtype xkeyboard-config \
    util-linux dbus-tools foot wlr-randr swaylock python3-pywayland python3-cairo vercel-geist-vf-fonts \
    adwaita-icon-theme procps-ng qrencode-libs \
    rpm-build rpm-sign createrepo_c systemd-rpm-macros gnupg2 >/dev/null
# Hyprland through the same file, with the same key, as on the finished system.
rm -f /etc/yum.repos.d/_copr*sdegler*hyprland*.repo
install -m 0644 rootfs/etc/yum.repos.d/_copr_sdegler-hyprland.repo /etc/yum.repos.d/
rpmkeys --import rootfs/etc/pki/rpm-gpg/RPM-GPG-KEY-copr-sdegler-hyprland
# Mochi ships RPM Fusion (codecs): the kickstart checks need its packages too.
dnf -y -q install https://mirrors.rpmfusion.org/free/fedora/rpmfusion-free-release-45.noarch.rpm \
    https://mirrors.rpmfusion.org/nonfree/fedora/rpmfusion-nonfree-release-45.noarch.rpm >/dev/null
dnf -y -q install --setopt=install_weak_deps=False hyprland hyprlock hypridle >/dev/null

echo "==> kickstart"
check "ksvalidator mochi-live.ks" ksvalidator kickstart/mochi-live.ks
check "kickstart repo names don't clash with the build machine's repos" kickstart_repo_names_unique
check "Mochi's own files make a package: what is in /etc is the people's, two files of others travel beside" package_is_made
check "the finished system's files belong to root, whoever built it" system_files_belong_to_root
check "files in rootfs/: programs can be started, nothing is everybody's, nobody's home folder, no open AI engine" files_are_clean
check "SELinux labels are written where the building PC has no SELinux, too" labels_need_no_selinux
check "the community repository brings Hyprland, signed, and nothing else" copr_on_a_leash
check "every package/group in the kickstart exists (Fedora 45 + Hyprland COPR)" kickstart_packages_exist
check "the whole package list installs together (no dependency clashes)" kickstart_packages_resolve

echo "==> shell scripts"
is_shell='^#!.*[/ ](ba)?sh'               # in the first line; a Python test may have a script inside
mapfile -t shell_files < <(grep -rIlE "$is_shell" rootfs scripts tests | sort |
    while read -r f; do head -1 "$f" | grep -qE "$is_shell" && echo "$f"; done)
for f in "${shell_files[@]}" rootfs/usr/share/mochi/labwc/autostart rootfs/etc/profile.d/mochi-tips.sh; do
    shell="sh"
    { head -1 "$f" | grep -q bash || [[ $f == *profile.d* ]]; } && shell=bash
    check "shellcheck $f" shellcheck -s "$shell" "$f"
done

echo "==> python tools"
mapfile -t python_files < <({ grep -rIlE '^#!.*python' rootfs scripts tests artwork; find rootfs scripts tests artwork -name '*.py' -not -path '*/__pycache__/*'; } | sort -u)
check "pyflakes: all ${#python_files[@]} Python files" python3 -m pyflakes "${python_files[@]}"
check "unit tests (Low-RAM mode)" python3 tests/test_lowram.py
check "session choice tests (Hyprland vs safe graphics)" bash tests/test_session.sh
check "driver tool tests (fake NVIDIA/AMD/Intel PCs)" python3 tests/test_drivers.py
check "graphics tests (who draws the pointer and the apps, crashes, the picture test)" python3 tests/test_graphics.py
check "AI engine tests (fake Ollama, fake model library)" python3 tests/test_ai.py
check "new versions of Mochi: the message, the installation, the signature, and what isn't accepted" python3 -W ignore tests/test_update.py
check "network tests (fake NetworkManager on a private bus)" python3 tests/test_net.py
check "Bluetooth tests (fake BlueZ, pairing agent)" python3 tests/test_bt.py
check "nobody at the PC: hypridle's file, and when it runs" python3 tests/test_idle.py
check "the screen is locked before the PC sleeps (dbusmock's logind)" python3 tests/test_sleep.py
check "airplane mode: every radio off, and only what was on comes back (fake NetworkManager and BlueZ)" python3 tests/test_radio.py
check "sound tests (real PipeWire with pretend devices)" python3 tests/test_sound.py
check "screenshot, clipboard history and polkit agent tests (fake tools + real headless labwc)" \
    python3 tests/test_desktop_tools.py
check "shell modules: apps, prefs, Hyprland IPC, mako, power (dbusmock), processes, startup apps, keyboard, tips, CSS" \
    python3 tests/test_shell.py
check "More Features, firewall, updates and crash reports (pretend package manager and services, dnf5's real words)" python3 tests/test_features.py
check "Mochi Share: the page, the two ways in, files in both directions and broken connections (real HTTP)" python3 tests/test_share.py
check "Mochi Share without a network: its own, Bluetooth, and the code for the camera (fake NetworkManager and obexd)" dbus-run-session -- python3 tests/test_share_radio.py
check "Windows programs: who they are, what Linux has instead, what they are asked before" python3 tests/test_windows_apps.py
check "phones and cameras on a cable (pretend GIO)" python3 tests/test_phone.py
check "a new app is noticed at once, a Windows program's, too (real GIO)" python3 tests/test_new_apps.py
check "backup: what its clock says, and its switch (pretend gsettings)" python3 tests/test_backup.py
check "earlier states of the system, on a real Btrfs disk where that is possible" python3 tests/test_earlier.py
check "the language of the apps: choosing, reading, and the packs for it" python3 tests/test_language.py
check "the look: themes, glass, wallpapers, icons, generated files, calendar, Settings' own logic" python3 tests/test_look.py
check "files for new users (/etc/skel) match what Mochi generates" python3 scripts/update-skel.py --check
check "Mochi shell and apps on headless labwc: every panel and menu, Settings changing the desktop, windows, pretend services, pretend Hyprland" \
    dbus-run-session -- python3 tests/test_shell_ui.py
check "Mochi shell over time: nothing stays behind, surfaces keep their size, screens come and go" \
    dbus-run-session -- python3 tests/test_shell_life.py
check "windows that refresh themselves rest under a resting mouse: Task Manager, Mochi AI" dbus-run-session -- python3 tests/test_rest.py
check "minimised windows come back where they were: thousands of layouts in a pretend Hyprland" python3 tests/test_windows.py
check "windows fly into the dock and back, whatever happens on the way" dbus-run-session -- python3 tests/test_flight.py
for renderer in cairo gl; do
    check "icons move from one state to the other and rest as they always were ($renderer)" dbus-run-session -- python3 tests/test_symbol.py "$renderer"
done
check "dconf defaults compile (Ptyxis look)" terminal_defaults_valid
check "safe-session portal config names installed portals" safe_portals_valid
check "shellcheck the demo's in-VM scripts" demo_guest_scripts_clean
for f in rootfs/usr/lib/systemd/user/*.service rootfs/usr/lib/systemd/user/*.target; do
    check "systemd user unit: $(basename "$f")" user_unit_valid "$f"
done
check "AI Boost watcher tests (fake memory pressure)" bash tests/test_aiboost_watch.sh
mkdir -p /usr/libexec/mochi && cp -a rootfs/usr/libexec/mochi/. /usr/libexec/mochi/
check "systemd unit: mochi-identity.service" systemd-analyze verify --man=no rootfs/usr/lib/systemd/system/mochi-identity.service

echo "==> config files"
for f in rootfs/usr/share/polkit-1/actions/*.policy; do
    check "xml: polkit action $(basename "$f")" xmllint --noout "$f"
done
check "systemd: ollama.service settings for Mochi" ollama_dropin_valid
check "xml: labwc rc.xml" xmllint --noout rootfs/usr/share/mochi/labwc/rc.xml
check "desktop entry: mochi.desktop" desktop-file-validate rootfs/usr/share/wayland-sessions/mochi.desktop
for f in rootfs/usr/share/applications/*.desktop; do
    check "desktop entry: $(basename "$f")" desktop-file-validate "$f"
done
check "default apps list (mimeapps.list) is complete and names Mochi's apps" default_apps_valid
check "mochi-gnome-settings opens only the pages that work outside GNOME" gnome_settings_pages
check "Mochi Connections opens and draws (headless, no services running)" connections_opens
mapfile -t pictures < <(find rootfs -name '*.svg')
check "icons: all ${#pictures[@]} drawings are valid SVG" xmllint --noout "${pictures[@]}"
check "boot splash, system name and installer branding" boot_splash_complete
check "Mochi AI panel opens and draws (headless, engine off)" panel_opens
for f in rootfs/usr/local/share/applications/*.desktop; do
    check "desktop entry: $(basename "$f") (launcher override)" desktop-file-validate "$f"
done
check "launcher config (fuzzel --check-config)" fuzzel_config_valid
check "polkit actions: what needs no password, and only one that fits each command" python3 tests/test_permissions.py
check "documents: every link inside the project leads to something that is there" python3 tests/test_docs.py
check "polkit rules decide correctly (Low-RAM, AI engine, live installer)" polkit_rules_behave
check "sysctl keys exist in this kernel" sysctl_keys_exist
check "Hyprland and its lock screen understand Mochi's setup in every look" hyprland_config_valid
check "the way into the desktop: this Hyprland gets along with Mochi's setup, a later one that doesn't leads to the safe session (real Hyprland)" bash tests/test_hypr_setup.sh

echo "==> graphics drivers"
check "every package that mochi-drivers and mochi-features can install exists (Fedora 45 + RPM Fusion)" driver_packages_exist

echo "==> boot menus"
for f in boot/lorax/grub2-efi.cfg boot/lorax/grub2-bios.cfg; do
    check "grub2-script-check $f" grub_cfg_valid "$f"
done
check "grub2-script-check 01_mochi_gfx output" grub_gfx_snippet_valid
check "the boot menus keep their word: every line with safe graphics leads to the picture that it promises" python3 tests/test_boot_menus.py

echo
if [ "$failures" -eq 0 ]; then echo "All checks passed."; else echo "$failures check(s) failed."; fi
exit "$failures"
