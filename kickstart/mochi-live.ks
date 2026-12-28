# Mochi OS — live image (Fedora 45 + Hyprland)
#
# Built with livemedia-creator (see scripts/build-iso.sh). The finished ISO boots
# straight into a live Mochi session, and "Install Mochi" copies it to disk.

lang en_US.UTF-8
keyboard us
timezone UTC
selinux --enforcing
firewall --enabled --service=mdns
network --bootproto=dhcp --device=link --activate
services --enabled=NetworkManager,livesys,livesys-late,greetd,systemd-oomd --disabled=sshd,dnf-makecache.timer

# livemedia-creator settings
shutdown
bootloader --location=none
clearpart --all --initlabel
# No root password, account locked. (The old "--iscrypted locked" trick fails on
# Fedora 45: shadow-utils 4.20 rejects anything that isn't a real password hash.)
rootpw --lock
reqpart
part / --size=12288 --fstype=ext4

# Package sources
url --mirrorlist=https://mirrors.fedoraproject.org/mirrorlist?repo=fedora-45&arch=x86_64
# Repo names must not match the build machine's own repos ("fedora", "updates"...):
# Anaconda reuses a same-named system repo, which it has just switched off, and
# then silently installs nothing from it.
repo --name=mochi-updates --mirrorlist=https://mirrors.fedoraproject.org/mirrorlist?repo=updates-released-f45&arch=x86_64
# Hyprland is not in Fedora itself; it comes from this community (COPR) repository. That, and nothing else (rootfs/etc/yum.repos.d says the same).
repo --name=copr-hyprland --baseurl=https://download.copr.fedorainfracloud.org/results/sdegler/hyprland/fedora-45-x86_64/ --includepkgs=hypr*,aquamarine*,uwsm*,xdg-desktop-portal-hyprland*
# RPM Fusion: video and audio codecs Fedora can't ship (H.264, H.265/HEVC, AAC...)
# and hardware video decoding. Set up the way RPM Fusion documents it: the
# rpmfusion-*-release packages below install the signed repos and keys.
repo --name=mochi-rpmfusion-free --metalink=https://mirrors.rpmfusion.org/metalink?repo=free-fedora-45&arch=x86_64
repo --name=mochi-rpmfusion-free-updates --metalink=https://mirrors.rpmfusion.org/metalink?repo=free-fedora-updates-released-45&arch=x86_64
repo --name=mochi-rpmfusion-nonfree --metalink=https://mirrors.rpmfusion.org/metalink?repo=nonfree-fedora-45&arch=x86_64
repo --name=mochi-rpmfusion-nonfree-updates --metalink=https://mirrors.rpmfusion.org/metalink?repo=nonfree-fedora-updates-released-45&arch=x86_64

%packages
# ---- base system + hardware support (firmware for Wi-Fi, Bluetooth, GPUs...)
@core
@hardware-support
kernel
kernel-modules
kernel-modules-extra
mesa-dri-drivers
mesa-vulkan-drivers
zram-generator
zram-generator-defaults

# ---- boot loaders for USB/DVD boot (UEFI + legacy BIOS)
shim-x64
grub2-efi-x64
grub2-efi-x64-cdboot
grub2-pc
grub2-tools-extra
efibootmgr

# ---- the name and the pictures are Mochi's, so Fedora's trademarks stay out
generic-logos
-fedora-logos

# ---- boot splash (theme: rootfs/usr/share/plymouth/themes/mochi)
plymouth
plymouth-plugin-two-step
plymouth-theme-spinner

# ---- live session + installer
livesys-scripts
dracut-live
dracut-config-generic
glibc-all-langpacks
# Persian and Dari are there without the internet: LibreOffice's words, the spelling and the fonts (1.5 MB). Settings > Keyboard &
# Language fetches the same for other languages; Pashto has no such pack.
langpacks-fa
anaconda
anaconda-install-env-deps
anaconda-live
@anaconda-tools
# Since Fedora 42 the live installer is a web app (anaconda-webui) shown in a browser
# window. Firefox runs it here and doubles as Mochi's everyday browser.
firefox
-fcoe-utils
# A second browser, only for the installer's window (Qt WebEngine, 100 MB on the ISO): Fedora's tools bring it along, but on Mochi
# that window is Firefox.
-slitherer
-device-mapper-multipath
# Hyprland recommends kitty; Mochi's terminal is Ptyxis (foot in safe graphics).
-kitty
# LibreOffice needs a Java runtime (libjvm). Keep the normal one (~240 MB): with
# it excluded, dnf picked the 750 MB debug build instead (Phase 2 ISO).
-java-*-openjdk*-slowdebug
-java-*-openjdk*-fastdebug
# LibreOffice's offline help (51 MB): Help opens the online manual instead.
-libreoffice-help-en
# Mochi's Task Manager replaces GNOME System Monitor (owner's choice, Phase 3).
-gnome-system-monitor

# ---- Mochi desktop: Hyprland + helpers
hyprland
hyprlock
hypridle
xdg-desktop-portal-hyprland
xdg-desktop-portal-gtk
greetd
tuigreet
swaybg
mako
fuzzel
# Terminal: Ptyxis (GTK 4); the safe session uses foot.
ptyxis
wl-clipboard
# Clipboard history (Super + Shift + V); screenshots use grim + slurp.
cliphist
grim
slurp
# Documents, Downloads, Music, Pictures and Videos in every home folder (made by mochi-session).
xdg-user-dirs
# Drawing on a screenshot (the button in its message); the symbols on its buttons are letters of that font.
swappy
fontawesome4-fonts
# Files: Nautilus; gvfs-mtp/afc open Android phones and iPhones plugged in by USB,
# gvfs-gphoto2 cameras, gvfs-smb the shared folders of Windows PCs.
nautilus
nautilus-python
gvfs-mtp
gvfs-afc
gvfs-gphoto2
gvfs-smb
# Archives (zip, 7z, tar…) in Files.
file-roller

# ---- Phase 2 apps (docs/APPS.md). Approved swaps: Showtime for Totem,
# Papers for Evince, Snapshot for Cheese (Cheese is no longer in Fedora).
libreoffice-writer
libreoffice-calc
libreoffice-impress
# Native GTK look and file dialogs for LibreOffice.
libreoffice-gtk3
gnome-software
# Flathub the way Fedora documents it: signed, opt-in from Software's banner.
fedora-third-party
fedora-flathub-remote
# GNOME Settings: only the pages that work outside GNOME get launcher entries.
gnome-control-center
gnome-disk-utility
baobab
showtime
rhythmbox
loupe
papers
snapshot
gnome-text-editor
gnome-calendar
gnome-contacts
gnome-weather
gnome-clocks
gnome-calculator
gnome-boxes
# What the system and its programs wrote down (Settings > Privacy, About).
gnome-logs
# System-wide settings defaults (compiled in %post with dconf update).
dconf
brightnessctl
playerctl
pipewire
pipewire-pulseaudio
wireplumber
NetworkManager-wifi
NetworkManager-tui
# VPN: WireGuard is built in; this adds OpenVPN (Settings > Network > Add a VPN).
NetworkManager-openvpn
# Hotels and cafés: notices that a network wants a sign-in (switch: Settings > Privacy).
NetworkManager-config-connectivity-fedora
# Updates that install themselves: off until somebody switches it on (Settings > Updates).
dnf5-plugin-automatic
# Tells mochi-earlier before anything is installed, updated or removed: then the system can go back (144 KB)
libdnf5-plugin-actions
# Phones and modems (Phase 1): mobile broadband; USB tethering uses kernel
# drivers, iPhones also usbmuxd + libimobiledevice (already pulled in).
ModemManager
NetworkManager-wwan
# Bluetooth (BlueZ), Bluetooth tethering, and pw-dump for Mochi's sound controls.
bluez
NetworkManager-bluetooth
pipewire-utils
google-noto-sans-fonts
# Letters for the languages the keyboard page offers (Persian, Arabic, Hebrew,
# Hindi, Thai...) and colour emoji: about 9 MB. Without them text is empty boxes.
# Chinese/Japanese/Korean (31 MB more) is left out: google-noto-sans-cjk-vf-fonts.
default-fonts-other-sans
default-fonts-core-emoji
# Spelling in Persian, for all apps that check it (0.7 MB).
hunspell-fa
adwaita-icon-theme

# ---- Codecs: every common video and audio format (docs/APPS.md)
rpmfusion-free-release
rpmfusion-nonfree-release
# Fedora's ffmpeg libraries + RPM Fusion's full decoder library (H.264, HEVC,
# AAC...), used by Showtime/Rhythmbox (GStreamer libav), Firefox and others.
libavcodec-freeworld
gstreamer1-plugin-libav
gstreamer1-plugins-ugly
gstreamer1-plugins-bad-freeworld
# Hardware video decoding: AMD (H.264/HEVC) and Intel (newer chips).
mesa-va-drivers-freeworld
intel-media-driver
libva-utils

# ---- safe-graphics fallback session (runs without any GPU driver)
labwc
foot
# Password prompts in both sessions (mochi-polkit-agent).
mate-polkit
# Screenshots and screen sharing for apps in labwc (see x-mochi-safe-portals.conf).
xdg-desktop-portal-wlr

# ---- Mochi tools (Python + GTK4)
python3
python3-gobject
gtk4
libadwaita
# What Mochi's own tools call. All of it came along with something else already; named here, so that it stays.
# Mochi Share: its own Wi-Fi network (addresses for the others, which channels are allowed), the square codes, files over Bluetooth.
dnsmasq
iw
qrencode-libs
bluez-obexd
# Earlier states of the system (mochi-earlier).
btrfs-progs
# Mochi shell (top bar, dock, launcher, panels): GTK 4 on the layer-shell protocol.
gtk4-layer-shell
# Task Manager: processes and usage.
python3-psutil
# Night Light in Quick Settings (warmer screen colours, Hyprland only).
hyprsunset
# Mochi's typeface (SIL Open Font License).
vercel-geist-vf-fonts
# Screen recording, from Quick Settings or Super + Shift + P.
wf-recorder
# The safe session: its lock screen, and the window list for bar and dock.
swaylock
python3-pywayland
# Screen reader (Settings, Accessibility).
orca

# ---- Mochi AI: local AI engine (Ollama) using the graphics card through Vulkan.
# The ROCm add-on (ollama-rocm, up to 2 GB) is installed later by mochi-drivers,
# only on AMD cards it supports. Fedora has no CUDA build; NVIDIA uses Vulkan.
ollama-base
ollama-vulkan
%end

# Copy the Mochi files (rootfs/ in the repo) into the image.
# scripts/build-iso.sh stages them at /mochi-overlay before the build starts.
%post --nochroot --erroronfail
set -eo pipefail
if [ ! -d /mochi-overlay ]; then
    echo "ERROR: /mochi-overlay is missing; run scripts/build-iso.sh" >&2
    exit 1
fi
# As root, whoever checked the repository out: with the builder's user id on / and
# /etc, systemd refuses to work there and a user with that id would own the system.
# Folders and programs 0755, everything else 0644, however strict or careless the umask
# of the checkout was (with 077 nobody but root could have read a single one of them).
# Folders that packages made keep their own owner and rights.
tar -C /mochi-overlay --mode='u=rwX,go=rX' --owner=root:0 --group=root:0 -cf - . | tar -C "$ANA_INSTALL_PATH" -xpf - --no-overwrite-dir --keep-directory-symlink
%end

%post --erroronfail
set -e

# --- the system belongs to root (services own a few folders of theirs), and every file to somebody
strays=$({ find / -xdev \( -nouser -o -nogroup \); find / -maxdepth 0 ! -uid 0; find /etc /usr -xdev -uid +999; } | sort -u)
if [ -n "$strays" ]; then
    echo "ERROR: system files with a wrong owner:" >&2
    echo "$strays" | head -20 >&2
    exit 1
fi

# --- Mochi scripts must be executable
chmod 0755 /usr/bin/mochi-* /usr/libexec/mochi/mochi-* /etc/grub.d/01_mochi_gfx

# --- live session: autologin into Mochi via greetd (see livesys-mochi)
sed -i 's/^livesys_session=.*/livesys_session="mochi"/' /etc/sysconfig/livesys
systemctl enable livesys.service livesys-late.service
systemctl enable greetd.service
systemctl set-default graphical.target

# --- lean defaults: keep idle RAM low (Low-RAM mode can pause more on demand)
for unit in dnf-makecache.timer dnf5-automatic.timer sshd.service; do
    systemctl disable "$unit" 2>/dev/null || :
done
systemctl enable systemd-oomd.service 2>/dev/null || :
# Reading what the firewall lets through asks for no password, changing it does: Fedora's rules for its desktops.
ln -sf org.fedoraproject.FirewallD1.desktop.policy.choice /usr/share/polkit-1/actions/org.fedoraproject.FirewallD1.policy
# The AI engine starts only when Mochi AI needs it (no memory used until then).
systemctl disable ollama.service 2>/dev/null || :
# Automatic AI Boost, in every desktop session (settings: /etc/mochi/lowram.conf).
systemctl --global enable mochi-aiboost-watch.service
# The Mochi desktop shell (both sessions; restarts itself if it crashes).
systemctl --global enable mochi-shell.service

# --- trust the Hyprland community repo on the installed system too. From a file: nothing here can reach the internet. (Until 0.5-test8 the key was
# asked for there. That failed at every build, and nobody was told.)
rpmkeys --import /etc/pki/rpm-gpg/RPM-GPG-KEY-copr-sdegler-hyprland

# --- trust RPM Fusion's signing keys (shipped by the signed release packages)
rpmkeys --import /usr/share/pki/rpm-gpg/RPM-GPG-KEY-rpmfusion-free-fedora-45 \
                 /usr/share/pki/rpm-gpg/RPM-GPG-KEY-rpmfusion-nonfree-fedora-45

# --- system settings defaults (Ptyxis look: /etc/dconf/db/local.d)
dconf update

# --- Terminal in the launcher opens a new window, like Super + Enter (Ptyxis'
# own entry only brings an open terminal to the front). A copy keeps its translations.
sed -e 's/^Exec=ptyxis$/Exec=ptyxis --new-window/' -e '/^DBusActivatable=/d' \
    /usr/share/applications/org.gnome.Ptyxis.desktop > /usr/local/share/applications/org.gnome.Ptyxis.desktop
grep -qx 'Exec=ptyxis --new-window' /usr/local/share/applications/org.gnome.Ptyxis.desktop

# --- the system's name, in the boot menu, the installer and Settings
/usr/libexec/mochi/mochi-identity
systemctl enable mochi-identity.service

# --- boot splash: the Mochi hand (docs/DESIGN.md, "Logo"). Its small keyboard
# pictures come from Fedora's own theme.
for picture in capslock keyboard keymap-render; do
    cp /usr/share/plymouth/themes/spinner/$picture.png /usr/share/plymouth/themes/mochi/
done
plymouth-set-default-theme mochi

# --- icon cache, so the launcher finds the Mochi AI icon
gtk4-update-icon-cache -f -t /usr/share/icons/hicolor 2>/dev/null || gtk-update-icon-cache -f -t /usr/share/icons/hicolor 2>/dev/null || :

# --- standard Fedora live-image cleanup
systemctl enable tmp.mount
cat >> /etc/fstab << EOF
vartmp   /var/tmp    tmpfs   defaults   0  0
EOF
rm -f /var/lib/rpm/__db*
# Fedora 45 keeps its signing keys under /usr/share/pki. Trusting them here means
# the first update doesn't have to ask.
releasever=$(rpm -q --qf '%{version}\n' --whatprovides system-release)
rpmkeys --import /usr/share/pki/rpm-gpg/RPM-GPG-KEY-fedora-$releasever-primary
# Every package here is signed with one of the keys that the system trusts. Otherwise its first update would ask a question that nobody can answer.
known=$(rpmkeys --list | awk '{print tolower(substr($1, length($1) - 15))}' | tr '\n' ' ')
strangers=$(rpm -qa --qf '%{NAME} %|RSAHEADER?{%{RSAHEADER:pgpsig}}:{%|OPENPGP?{%{OPENPGP}}:{unsigned}|}|\n' |
    awk -v known="$known" 'BEGIN {split(known, k, " "); for (i in k) ok[k[i]] = 1} $1 != "gpg-pubkey" && !(tolower($NF) in ok) {print $1, $NF}')
if [ -n "$strangers" ]; then
    echo "ERROR: packages that nobody signed whom this system trusts:" >&2
    echo "$strangers" | head -20 >&2
    exit 1
fi
echo "Packages within this live image (largest first)"
rpm -qa --qf '%{size}\t%{name}-%{version}-%{release}.%{arch}\n' | sort -rn | head -40
rm -f /var/lib/rpm/__db*
rm -f /core*
# Hyprland's own three wallpapers, 49 MB that Mochi never shows (mochi.lua: disable_hyprland_logo).
rm -f /usr/share/hypr/wall[0-9].png
rm -f /var/lib/systemd/random-seed
echo 'File created by kickstart. See systemd-update-done.service(8).' | tee /etc/.updated >/var/.updated
rm -f /boot/*-rescue*
rm -f /etc/machine-id
touch /etc/machine-id

# --- SELinux labels for everything, last of all. (restorecon does nothing where the building PC's kernel has no SELinux, as on GitHub, and says that all is
# well. setfiles writes the labels there, too. lorax calls it once more at the very end, but only warns when that fails.)
labels() {
    setfiles "$@" -F -e /proc -e /sys -e /dev -e /run -e /tmp -e /boot/efi /etc/selinux/targeted/contexts/files/file_contexts /
}
labels
wrong=$(labels -n -v | grep '^Would relabel' || :)
if [ -n "$wrong" ]; then
    echo "ERROR: files with a wrong SELinux label:" >&2
    echo "$wrong" | head -20 >&2
    exit 1
fi
%end
