# Phase 6, second half: Mochi Share, Windows programs, NVIDIA, first start, phones, earlier states

27 December 2026. Approved by the owner ([the plan](PHASE6-PLAN.md)), with one change of his: a small sharing app of Mochi's own instead of LocalSend.
Test version `0.5-test7`, built from commit `d9b46c5`; branch `repair`, from commit `e86c632` on. `main` is untouched. The way back: branch
`checkpoint-before-phase6b` (`e86c632`).

**In one sentence:** files go to any phone, tablet or PC and back without an app over there; Windows programs, NVIDIA's driver and other languages are
there for whoever wants them, each explained first and removed with one click; and when a change went wrong, the system goes back to how it was before.

## 1. What is new

| | What it does | Who does the work |
|---|---|---|
| **Mochi Share** | Files, folders and texts, both ways. The other device scans a code and uses its normal browser. In the same Wi-Fi, in a network that this PC makes itself (like Zapya), or over Bluetooth | A small server of Mochi's own, NetworkManager, BlueZ |
| **Windows programs** | A double click on an .exe or .msi asks: a Linux app that does the same, Windows App Support (Wine), or nothing. Wine says plainly that it is no cage. Bottles for tinkerers | Wine from Fedora, Bottles from Flathub; neither is on the ISO |
| **NVIDIA's driver** | Settings > Display > Graphics: which one fits this card, what will happen, its real size; then it installs and builds it, goes on when the window is closed, and leaves a line for emergencies in the boot menu. One click takes it away | RPM Fusion's packages |
| **First start** | Ten short steps, now with language, "This PC" (driver, firmware) and a tour that shines a light on the real desktop. Nothing has to be done, nothing needs the internet | |
| **Languages** | Settings > Keyboard & Language: Persian and Dari, Pashto, English and 52 others for the apps. Mochi's own menus stay English | glibc, Fedora's language packs |
| **Your phone** | Settings > Bluetooth & Devices: its files over a cable, its internet for this PC. It follows the cable | GVfs, NetworkManager |
| **Earlier states** | Before every installation and update the system is remembered. Settings > System > Updates goes back to it; your own files stay | Btrfs, which the installer uses anyway |
| **Backup** | The same page says when the last one was made, and has the switch for "by itself" | Déjà Dup (More Features) |

## 2. Found and repaired on the way

| | |
|---|---|
| B67 | **The ISO spoke nothing but English**, whatever language was chosen, since the first one. The container in which it is built leaves out every translation, and the installer that fills the ISO did the same. Now they are there |
| B68 | **A new app was in the launcher only after the next login.** The desktop had let go of the part that tells it. Now it is there at once, also when a Windows installer has put it into a folder below, which even Linux' own library overlooks ([test](../../tests/test_new_apps.py)) |
| B69 | **After NVIDIA's driver there was no way back.** Its package changes every line of the boot menu, also the ones of older kernels; with a black screen nothing in it would have helped. Now there is a line of its own for that |
| B70 | **A driver that couldn't be built was called installed.** The tool that builds it says "fine" also when it failed. Now Mochi looks, and takes a failed one away again |
| B71 | The PC could be switched off in the middle of a driver's installation without a word. Now it says so first |
| B72 | **150 MB on the ISO that nobody ever saw**: a second browser, only for the installer's window (which is Firefox on Mochi), and the wallpapers that Hyprland brings along. They are off the ISO now |

And in what was new in this half, found by the virtual PC before anybody else saw it: "Look around" never found a phone (the search was over too soon, and its result
was forgotten); files over Bluetooth had nowhere to go (BlueZ writes only into a folder of its own); "Remember it" and the driver's size asked for a password
(two permissions fitted, and the wrong one was taken); an `.msi` was opened by the archive program; Bottles was said to be half as big as it is; and while a
driver was being installed, the power menu only greyed its buttons out instead of saying why.

## 3. Different from the plan

* **Mochi Share instead of LocalSend**, the owner's wish. LocalSend is no longer in More Features; whoever has installed it keeps it.
* **Btrfs' own tools instead of Snapper.** The plan named Snapper. It can remember, but it can't go back on a disk as Fedora's installer makes it. The tools that can are on
  the ISO already, so nothing was added.
* **All languages are on the ISO** (B67). That is 138 MB, and what was thrown out (B72) made room for it. With only English, Persian/Dari and Pashto the ISO would be about 135 MB smaller, but then the
  other languages in Settings would do little.

## 4. How it was tested

* **111** automatic checks on every change, all passed: here and at GitHub. Nine test files are new.
* **In a virtual PC, with a real mouse, on the finished ISO.** Four of the six new tests install Mochi on an empty disk first, with its own installer, and go on there.
  * [Mochi Share](../../tests/vm/repair/phase6_share.py): a reader of such codes reads the code from the picture of the screen, small and slanted. A Chrome that behaves like a Galaxy
    and one like an iPhone fetch a film and send files; every byte is compared; a broken upload goes on where it stopped. The own network is a real one (WPA2) in pretended air: a phone joins it with what
    the code says, on 2.4 and 5 GHz; when the program is killed its network is gone, and the PC is back in its Wi-Fi. Over Bluetooth a pretended phone pairs (both show the same code), sends and gets.
  * [Windows programs](../../tests/vm/repair/phase6_windows.py): real ones. PuTTY (64 and 32 bit) opens, 7-Zip's own installer runs, its program starts from Mochi's launcher, its `.msi` works, too. Everything is removed again.
  * [NVIDIA's driver](../../tests/vm/repair/phase6_nvidia.py): a pretended GTX 1050 Ti, everything else is real. A build that fails leaves nothing behind. Then 580.196.07 is installed and built, the PC restarts, is
    switched off in the middle, starts with the line for emergencies, and gets rid of the driver again.
  * [First start](../../tests/vm/repair/phase6_first.py): the whole guide without a network, the tour, then a session in Persian: Files, LibreOffice, the clock.
  * [Earlier states](../../tests/vm/repair/phase6_earlier.py): by hand, before dnf, and before the service that Software uses. Back, forward again; and back after the kernel itself was exchanged and the old one deleted.
  * [A phone on a cable](../../tests/vm/repair/phase6_phone.py): its files (MTP), and its internet with the parts of the kernel that Android itself uses.
* **Everything again on the finished ISO: 27 tests in virtual PCs, 657 checks, all passed.** The tour through the whole desktop: 57 checks, all passed. It starts with BIOS and with UEFI. ([The reports](phase6/logs))
  * On the first go 3 checks failed, and all three were the tests' own fault. After a quick second login two helpers of the test answered every question at once (2), and the test blamed Files for
    a stumble of `wsdd` (1). The tests were repaired, the ISO wasn't touched, and both ran again on it.

## 5. Numbers

| | 0.5-test6 | 0.5-test7 |
|---|---|---|
| ISO | 2,493.6 MB | 2,483.5 MB |
| Memory, desktop at rest | 982 to 993 MB for everything (8 measurements, 0.5-test5 and test6), 64 MB for the desktop's own program | 978 to 1001 MB for everything (3 measurements: 978, 989, 1001), 65 MB for the desktop's own program |

| | Download | On the disk |
|---|---|---|
| Windows App Support (Wine) | 626 MB | 2.1 GB as dnf counts it, 1.3 GB on Mochi's compressed disk; the Windows folder in your home 1.7 GB on top |
| Bottles, with its base system | 1.2 GB | 3.3 GB |
| NVIDIA 580xx | asked for each PC, and shown before it begins | |

* Building NVIDIA's driver: 2 min 38 s on two cores.
* Remembering the system: about a second. Going back: up to a minute (49 s with a kernel that had to be made anew).
* "Share with Mochi Share" in the menu of Files costs Files 17 to 20 MB of memory while it is open (84 instead of 65 MB). Nothing at rest.

## 6. Not tested, not done

* **NVIDIA's driver drawing a picture.** That needs the owner's GTX 1050 Ti. So does Secure Boot's blue screen.
* **Real phones**: a camera pointed at the screen, a real iPhone, a real Galaxy over Bluetooth, real Wi-Fi hardware as an access point. ([Checklist](../HARDWARE-CHECKLIST.md))
* **Mochi's own menus are in English only.**
* Pashto: the system knows it, but few apps are translated into it, and Fedora has no language pack for it.
* Windows games with anti-cheat, Windows drivers and Microsoft Store apps don't work with Wine. Mochi says so for the ones it knows.
* The page of Mochi Share isn't encrypted. In a network with strangers the own network is the better way: that one is.
* Going back doesn't touch `/home`, so settings that an app has changed in your home folder stay as they are.
* Seen, not Mochi's: `wsdd`, Fedora's program that looks for Windows PCs, trips over the IPv6 address of a network that has just come up, writes an error into the log, and goes on over IPv4.

## 7. Film

[The film of this half](../video/README.md): real recordings of the finished ISO in a virtual PC.
