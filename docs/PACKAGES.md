# What has changed among the packages, 0.4 to 0.5

The rule was: nothing that isn't needed, nothing exchanged, and the ISO doesn't grow. It is 2.9 MB smaller than 0.4 (2,484.3 MB), with 30 packages more and 8 fewer:
1,642 instead of 1,620. The numbers are the ones that the installer of each ISO wrote down.

## New on the ISO

| Package | What it is for | Comes with it |
|---|---|---|
| **`mochi-desktop`** | Mochi's own files, so that they can be updated ([UPDATES.md](UPDATES.md)) | |
| `langpacks-fa`, `hunspell-fa` | Persian and Dari: menus, spelling, a font for reading. (The translations of all other languages were there on paper, but had been left out by mistake: B67) | `langpacks-core-fa`, `langpacks-fonts-fa`, `libreoffice-langpack-fa`, `autocorr-fa`, `hyphen-fa`, `google-noto-naskh-arabic-vf-fonts` |
| `xdg-user-dirs` | makes Documents, Downloads, Music, Pictures and Videos at the first login (B60) | |
| `swappy` | "Draw on it", after a screenshot | `fontawesome4-fonts` |
| `nautilus-python` | "Share with Mochi Share" in the menu of Files | |
| `gvfs-gphoto2` | photos from cameras, and from phones that say they are one | `libgphoto2`, `libexif`, `gd`, `libimagequant`, `libXpm`, `lockdev` |
| `gvfs-smb` | shared folders of Windows PCs | |
| `gnome-logs` | the system's log, readable (Settings > System) | |
| `NetworkManager-openvpn` | VPN files (`.ovpn`) | `openvpn`, `pkcs11-helper` |
| `NetworkManager-config-connectivity-fedora` | notices that a café's Wi-Fi wants a sign-in, and offers the page | |
| `dnf5-plugin-automatic` | security updates by themselves, when somebody switches that on | |
| `libdnf5-plugin-actions` | remembers the system before every change ([SYSTEM.md](SYSTEM.md#earlier-states-of-the-system)) | |

`hwinfo-libs` and `libx86emu` came by themselves: Fedora's NTFS tools use them now. `dnsmasq`, `iw`, `qrencode-libs`, `bluez-obexd` and `btrfs-progs` were on the ISO already. Mochi
uses them itself now, so they are in its own list, too, and can't get lost.

## No longer on the ISO

| Package | Why |
|---|---|
| `slitherer`, and with it `qt6-qtwebengine`, `qt6-qtpdf`, `qt6-qtwebview`, `qt6-qtwebchannel`, `qt6-qtpositioning`, `qt6-qtserialport`, `minizip-ng-compat` | a second browser, only for the installer's window. On Mochi that is Firefox, which is there anyway: 150 MB (B72) |
| Hyprland's own wallpapers (files, not a package) | nobody ever saw them |

## Only when somebody wants it

Nothing of this is on the ISO. **More Features** and **Settings > Display > Graphics** say how big it is before they fetch it, and take it away again:

printing, drivers for older printers, scanning, backup (Déjà Dup), Windows programs (Wine, Bottles), NVIDIA's driver (the current one, or 580xx), films on the graphics card
(AMD, Intel, older Intel), ROCm.

## Repositories

| | 0.4 | 0.5 |
|---|---|---|
| Fedora 45, RPM Fusion | yes | the same |
| `sdegler/hyprland` (COPR) | everything in it, and its key was missing (B93, B94) | only Hyprland and what belongs to it, with its key |
| `mochi` | – | Mochi's own updates, signed |
| Flathub | when switched on | the same |
