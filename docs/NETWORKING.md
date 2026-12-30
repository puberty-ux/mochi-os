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

## Hotel and café Wi-Fi

Every five minutes, and whenever a connection changes, NetworkManager asks for a small page of fedoraproject.org. When
something else comes back, the network wants a sign-in first: Mochi says so in a message and in the Wi-Fi list, and one
click opens the network's own page. Whoever doesn't want that asking switches it off in Settings → Users & Privacy → Privacy.

## VPN

Settings → Wi-Fi & Network → Add a VPN takes the file that the provider gives out: WireGuard (`.conf`) or OpenVPN (`.ovpn`,
with `NetworkManager-openvpn`). When an OpenVPN file wants a user name and a password, Mochi asks for them once and
NetworkManager keeps them where only root can read. A VPN that wants a new code every time isn't supported yet.

## Shared folders of other PCs

Settings → Wi-Fi & Network → Open a shared folder takes the address as Windows writes it (`\\PC\Folder`) or as Linux does
(`smb://PC/Folder`) and opens it in Files (`gvfs-smb`). Mochi itself shares nothing.

## Mochi Share: files between this PC and anything with a browser

`mochi-share`, in the launcher, in the menu of Files ("Share with Mochi Share") and on Settings > Bluetooth & Devices. The other
device needs **no app**: its camera reads a code, and its normal browser opens a page where it can fetch files and send some.

| Way | What happens | Good for |
|---|---|---|
| Same Wi-Fi | The code holds the address of this PC | Phones, tablets, other PCs, TVs in the same network |
| Own network | This PC becomes a small Wi-Fi network; the first code joins it, the second opens the page | No Wi-Fi around, or one that keeps its devices apart (hotels) |
| Bluetooth | Object Push, as Android's own "Share > Bluetooth" | Old phones, no Wi-Fi at all. Slow, and iPhones can't do it |

What it can do: any kind and size of file, whole folders (as a ZIP that is made while it is sent), texts and links in both directions, many devices at
once, and a "common table" where everybody gets what one of them sends. Downloads and uploads go on where they stopped when the connection breaks.
What arrives lands in Downloads/Mochi Share.

Who can come in: whoever has the code. It holds a random key; without a camera there is the address and six digits, and after a few wrong tries that
device has to wait. "New code" shuts everybody out. The page is not encrypted (plain HTTP: a browser accepts nothing else from a PC without a
name in the internet), so in a network with strangers the own network is the better way: its Wi-Fi is encrypted (WPA2/WPA3).

What it does to the PC: while the window is open, one port (5050, or 5051 or 5052 when another program has it) is opened in the firewall, for a
quarter of an hour at a time and never saved (`mochi-share-door`, polkit action `org.mochi.share`). Closing the window shuts it. The own network is a
NetworkManager connection that is never saved either and ends with the program, even if that is killed; afterwards the PC goes back to
its Wi-Fi by itself. It needs a Wi-Fi adapter that can be an access point (most can; the window says so if not), and uses 5 GHz where the country
allows it.

Parts: `mochi_share.py` (the server, Python's own), `share/page.html` (the page, in English, Persian/Dari and Pashto, also for old browsers),
`mochi_share_window.py`, `mochi_net.OwnNetwork`, `mochi_obex.py` (BlueZ's `obexd`), `mochi_qr.py` (`libqrencode`). New on the ISO: only
`nautilus-python` (31 KB) for the entry in Files' menu.

Not Wi-Fi Direct: phones ask for an app there, and iPhones don't have it. Not LocalSend, Quick Share or KDE Connect either: each wants its own app on the
other device. LocalSend was in More Features in 0.5-test6; whoever has it keeps it (Software can remove it).
