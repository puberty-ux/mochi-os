# Mochi's own files as one package: an installed PC gets new versions of them like those of everything else, can check them (rpm -V mochi-desktop), and
# repair them (dnf reinstall mochi-desktop). docs/UPDATES.md; built by scripts/build-rpm.sh, which knows the version and packs rootfs/.
Name:           mochi-desktop
Version:        %{mochi_version}
Release:        1%{?dist}
Summary:        The desktop, the settings and the tools of Mochi OS
License:        GPL-3.0-or-later
URL:            https://github.com/puberty-ux/mochi-os
Source0:        rootfs.tar
Source1:        changelog
Source2:        filelist.py
BuildArch:      noarch
BuildRequires:  python3
BuildRequires:  systemd-rpm-macros

# Nothing may change the files on their way: scripts/check-iso.sh compares them with rootfs/.
%global __os_install_post %{nil}
# Programs that are looked for by name find each other without RPM's help.
%global __requires_exclude ^(/usr/bin/mochi-|/bin/sh$)

# ---- What Mochi's programs need, so that an update can bring something new along. (Which apps are on the ISO: kickstart/mochi-live.ks.)
Requires:       system-release(%{fedora})
Requires:       python3 python3-gobject gtk4 libadwaita gtk4-layer-shell python3-psutil python3-pywayland
Requires:       hyprlock hypridle hyprsunset xdg-desktop-portal-hyprland xdg-desktop-portal-gtk
Requires:       labwc foot swaylock xdg-desktop-portal-wlr mate-polkit
Requires:       greetd tuigreet mako swaybg fuzzel dconf plymouth-plugin-two-step
Requires:       ptyxis nautilus nautilus-python xdg-user-dirs vercel-geist-vf-fonts
Requires:       wl-clipboard cliphist grim slurp swappy wf-recorder brightnessctl playerctl
Requires:       pipewire-utils wireplumber NetworkManager-wifi NetworkManager-bluetooth bluez bluez-obexd
Requires:       dnsmasq iw qrencode-libs btrfs-progs libdnf5-plugin-actions dnf5-plugin-automatic
Requires(post): systemd
# Hyprland and Mochi's setup for it belong together. Both sides are bound: a later Hyprland waits until a version of Mochi has been tested with it.
# (dnf leaves such an update out and installs the rest. Every Monday GitHub tries the newest one, so that it needn't wait for long.)
Requires:       hyprland >= 0.57
Conflicts:      hyprland >= 0.58

%description
Mochi OS is Fedora with a desktop of its own: top bar, dock, launcher and quick settings on Hyprland (or labwc, where there is no graphics driver),
Settings, a local AI assistant, file sharing with any phone, and helpers for drivers, memory and going back to an earlier state.

%prep
%setup -q -c

%install
cp -a . %{buildroot}
# Python's prepared form of the modules: every start is a tenth of a second quicker. "checked-hash": it never counts for a file that was changed.
python3 -m compileall -q --invalidation-mode checked-hash -s %{buildroot} %{buildroot}%{_datadir}/mochi/python
python3 %{SOURCE2} %{buildroot} > files

%files -f files

%post
%systemd_post mochi-identity.service
%systemd_user_post mochi-shell.service mochi-aiboost-watch.service mochi-idle.service mochi-update.timer

%preun
%systemd_preun mochi-identity.service
%systemd_user_preun mochi-shell.service mochi-aiboost-watch.service mochi-idle.service mochi-update.timer

%postun
# Who is logged in while it is updated: bar and dock start anew, and are the new ones.
%systemd_user_postun_with_restart mochi-shell.service mochi-aiboost-watch.service

%posttrans
%{_libexecdir}/mochi/mochi-setup || echo "mochi-setup had a problem (it runs again with the next update)"

%changelog
%include %{SOURCE1}
