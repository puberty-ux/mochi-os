# Phase 6: what Mochi has, what is missing, and the plan

26 December 2026. Only checked and measured, nothing in the system was changed. The way back: branch `checkpoint-before-phase6` (`91d03ec`).

Sizes are the real ones: asked on the finished test ISO `0.5-test5` itself with [this scene](../../tests/vm/repair/phase6_sizes.py),
with exactly the packages it has (runs 51965140882 and 51965703065). "Download / on the disk", what comes along included.

## 1. What is there

| | Has | Missing |
|---|---|---|
| **6.1 Windows apps** | nothing: a double click on an `.exe` opens the archive manager | the question (find a Linux app / install Windows support / cancel), Wine, the warning that it is no sandbox |
| **6.2 NVIDIA** | `mochi-drivers`: finds the card, picks 580xx for GTX 750 to 10xx, shows its commands, installs, makes the Secure Boot key. Settings > Graphics says when a driver is missing | an explanation before it starts, a way back to nouveau with one click, a check that the old kernel is still there. **Never tried on a real card** |
| **6.3 First start** | Welcome with look, Wi-Fi (can be skipped), keyboard, privacy, apps. The installer makes the account | language, driver hint, firmware updates, a short tour |
| **6.4 Phones** | Android files over USB (MTP), iPhone photos (usbmuxd, libimobiledevice, GVFS), internet from the phone over USB, Wi-Fi and Bluetooth | cameras and phones in photo mode (PTP), sending files without a cable |
| **6.5 Quick Settings** | Wi-Fi list with strength, lock, password, progress and clear errors; Bluetooth list with battery; output and microphone, volume, mute | volume for each app, finding and pairing a new Bluetooth device in the panel (now it opens a window) |
| **6.6 Settings** | 24 pages | 11 groups, see section 2 |

**6.7, the list of essentials:**

| Has | Has, but hidden or half | Missing |
|---|---|---|
| Firewall (on), WireGuard VPN, disk health (Disks), archives, screenshots, screen recording, screen sharing, clipboard history, Night Light, keyboards for Persian, Dari and Pashto and fonts for them | Firmware updates (only inside Software, the daily look for them is off), crashes (kept by the system, shown nowhere), logs (no window), updates (Software fetches them, nothing installs them) | Backup, going back to an earlier state, printing, scanning, OpenVPN, Windows shares, drawing on screenshots, the sign-in page of hotel Wi-Fi |

Mochi's own texts are English only. The language choice can translate Fedora's apps; translating Mochi itself (and turning it from right to left) is a job of its own, and not in this plan.

## 2. Settings: 24 pages become 11 groups

The groups are those of the master plan. **No page is deleted.** Each old page becomes a part of its group, search still finds every setting, and `mochi-settings --page dock` still opens the dock's part. Home stays the start page.

| Group | Today's pages in it | New in it |
|---|---|---|
| Wi-Fi & Network | Network | |
| Bluetooth & Devices | Bluetooth | phones, printers |
| Sound | Sound | volume for each app |
| Display | Display, Graphics | driver, way back |
| Appearance | Appearance, Glass, Wallpaper, Icons | |
| Desktop | Top bar, Dock, Motion, Notifications | |
| Accessibility | Accessibility | |
| Keyboard & Language | Keyboard, Date and time | language |
| Users & Privacy | Users | firewall, crash reports |
| Apps & Storage | Apps, Storage | More Features |
| System | Power, Mochi AI, AI Boost, About | updates, firmware, backup, logs |

## 3. Into the ISO: about 5 MB

Windows shares (42 KB / 96 KB), hotel Wi-Fi sign-in (11 KB / 0.3 KB), cameras (2 MB / 11 MB), OpenVPN (1 MB / 4 MB), automatic updates (120 KB / 294 KB, off until somebody switches it on), drawing on
screenshots with Swappy (46 KB / 127 KB), a window for logs (723 KB / 1 MB), Persian spelling (749 KB / 7 MB).

## 4. More Features: only when somebody wants it

A new part of Apps & Storage. Each one says what it is, how big, and can be removed again.

| | Download | On the disk | |
|---|---|---|---|
| Windows apps: Fedora's Wine | 629 MB | 2 GB | no 32-bit packages needed any more |
| Windows apps, for tinkerers: Bottles from Flathub | 195 MB | 595 MB | plus its base system, not measured yet |
| NVIDIA driver 580xx | 525 MB | 1 GB | only offered on cards it is made for |
| Printing, printers of the last ten years or so | 32 MB | 109 MB | |
| Printing, older ones too | 128 MB | 286 MB | |
| Scanning | 11 MB | 38 MB | |
| Backup: Déjà Dup | 83 MB | 495 MB | |
| Send files between phone and PC: LocalSend from Flathub | 23 MB | 58 MB | plus its base system, not measured yet |

**Not chosen:** KDE Connect (62 MB / 239 MB, 92 lines of KDE packages): it does LocalSend's work, too, and can show the phone's messages; only one of the two, else there are two apps for one thing. Valent and Pika Backup: neither
in Fedora 45, Valent not on Flathub either. ABRT (5 MB / 18 MB): the system keeps crashes already.

**Going back to an earlier state** needs the disk format Btrfs. Fedora's installer uses it for its desktop version; whether Mochi's does is the first thing to check there. The tool itself is small (Snapper, 1 MB / 3 MB).

## 5. Order of work

Every part is small, tested by itself, and has its own way back. After each half there is a test ISO, a film and a report.

| Half | Part |
|---|---|
| 1 | A. Settings in 11 groups |
| | B. Quick Settings: volume for each app, pairing Bluetooth in the panel |
| | C. The 5 MB of small helpers, each with its place in Settings |
| | D. More Features |
| 2 | E. Windows apps: the question on a double click, Wine |
| | F. NVIDIA: explain, install, go back. The virtual PC can test everything but the driver itself; that needs the owner's GTX 1050 Ti |
| | G. First start: language, driver hint, firmware, tour |
| | H. Phones, backup, going back to an earlier state |
