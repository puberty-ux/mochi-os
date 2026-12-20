# Networking, phones and sharing in Mochi OS

Status as of 2026-12-20 (Phase 1). "Verified" below means checked against the
Fedora 45 packages and kernel; nothing here has been tested on a physical PC
yet (see [HARDWARE-CHECKLIST.md](HARDWARE-CHECKLIST.md)).

## How it works

NetworkManager runs every connection. Mochi talks to it over D-Bus
(`rootfs/usr/share/mochi/python/mochi_net.py`, the `mochi-net` command and the
Mochi Connections window); it never edits network files or runs root commands.
NetworkManager's own polkit rules decide who may change what. Saved Wi-Fi
passwords are stored by NetworkManager in root-only files.

## USB Wi-Fi adapters

Fedora 45's kernel already includes drivers for the common USB Wi-Fi chips, so
most adapters need nothing extra. Verified in the Fedora 45 kernel module
packages (`kernel-modules`, `kernel-modules-core`, `kernel-modules-extra`):

| Chip family (examples of adapters) | Kernel driver |
|---|---|
| Realtek RTL8812AU / RTL8821AU (many AC600/AC1200 dongles) | `rtw88_8812au`, `rtw88_8821au` |
| Realtek RTL8814AU | `rtw88_8814au` |
| Realtek RTL8811CU / RTL8821CU | `rtw88_8821cu` |
| Realtek RTL8812BU / RTL8822BU | `rtw88_8822bu` |
| Realtek RTL8822CU | `rtw88_8822cu` |
| Realtek RTL8723DU | `rtw88_8723du` |
| Realtek RTL8851BU, RTL8852AU, RTL8852BU, RTL8852CU (Wi-Fi 6) | `rtw89_8851bu`, `rtw89_8852au`, `rtw89_8852bu`, `rtw89_8852cu` |
| Older Realtek (RTL8188EU/FU, RTL8192CU/EU, RTL8723BU) | `rtl8xxxu` |
| MediaTek MT7601U, MT7610U/MT76x0U, MT7612U, MT7663U | `mt7601u`, `mt76x0u`, `mt76x2u`, `mt7663u` |
| MediaTek MT7921AU, MT7925U (Wi-Fi 6/6E/7) | `mt7921u`, `mt7925u` |
| Atheros AR9271 / AR7010 | `ath9k_htc` |
| Ralink / MediaTek RT2800-family | `rt2800usb` |

Their firmware is on the ISO (`realtek-firmware`, `mt7xxx-firmware`,
`atheros-firmware`, `iwlwifi-mvm-firmware`, `brcmfmac-firmware`, from
`linux-firmware` 20261124). `usb_modeswitch` is on the ISO for adapters that
first pretend to be a USB stick with a Windows driver on it.

**Additional driver requirements.** An adapter that isn't in this table may need
an out-of-tree driver (DKMS or akmods). Those have to be signed to load with
Secure Boot on; Mochi already creates and enrolls a signing key for NVIDIA
drivers (`mochi-drivers`, `kmodgenca` + `mokutil`), and the same key can sign
other modules. No out-of-tree Wi-Fi driver is shipped or installed
automatically. When an adapter is recognised but not ready, `mochi-net status`
and the Mochi Connections window name its driver and say that the driver or
firmware may be missing.

No adapter is promised to work until it is tested on real hardware.

## Phone tethering

| Method | What to do on the phone | What Mochi uses | Shows up as |
|---|---|---|---|
| Android USB tethering | Settings → Hotspot & tethering → USB tethering | kernel `rndis_host` / `cdc_ncm` (verified in the kernel) | "Android phone (USB tethering)" |
| iPhone USB | Personal Hotspot on, plug in, tap **Trust** | kernel `ipheth` + `usbmuxd` + `libimobiledevice` (on the ISO) | "iPhone (USB tethering)" |
| Other USB network devices | — | `cdc_ether` / `cdc_ncm` | "Phone or USB network adapter" |
| Mobile broadband (built-in or USB modems) | Insert a SIM | `ModemManager` + `NetworkManager-wwan` (added in Phase 1) | "Mobile broadband" |
| Bluetooth tethering (PAN) | Bluetooth tethering on the phone | `NetworkManager-bluetooth` + BlueZ (added in Phase 1) | "Bluetooth network" |

NetworkManager connects USB tethering automatically, like a cable.

## Quick Share (Android nearby sharing)

Nothing is installed yet. Research findings:

| | RQuickShare | Packet |
|---|---|---|
| What | Rust/Tauri Quick Share client | GTK4 Quick Share client (fits Mochi's GTK apps) |
| Latest release | v0.11.5, February 2025 ([releases](https://github.com/Martichou/rquickshare/releases)) | Active in 2025 ([project](https://github.com/nozwock/packet)) |
| Ways to install | AppImage, .deb, .rpm, AUR, Nix ([README](https://github.com/Martichou/rquickshare)) | Flathub `io.github.nozwock.Packet`, AUR, nixpkgs |
| In Fedora 45 or the Hyprland COPR | No (checked) | No |
| Needs | Bluetooth on, same Wi-Fi network (LAN only) | Bluetooth on, same Wi-Fi network with mDNS |
| Extras | Tray icon | Nautilus "Send with Packet" plugin |
| License | GPL-3.0 | GPL-3.0 |

Compatibility, reported separately as asked:

- **Android:** both projects target Android's Quick Share over the same Wi-Fi.
  RQuickShare notes that Samsung's Quick Share may not work with its
  workaround. Not tested by Mochi yet.
- **Windows:** neither project documents Windows (Quick Share for Windows)
  support. Treated as unsupported until tested.

Plan: Packet through Flathub when Software and Flathub arrive (Phase 2), then
a real transfer test with an Android phone before calling it supported.
Two things to fix first:

- **AI Boost pauses `avahi-daemon`** (mDNS). Quick Share discovery needs it, so
  Quick Share must keep avahi running while it is open.
- **firewalld** blocks incoming connections in its default zone; receiving files
  needs the app's port opened while it runs.

Wi-Fi Direct and Bluetooth file transfer are not set up: they need hardware
that supports them and a tested app.
