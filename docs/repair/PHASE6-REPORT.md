# Phase 6, first half: Settings, sound, Bluetooth, small helpers, More Features

27 December 2026. Approved by the owner ([the plan](PHASE6-PLAN.md)). Test version `0.5-test6`, built from commit `6ec8963`; branch `repair`, from commit `038aa91` on.
`main` is untouched. The way back: branch `checkpoint-before-phase6` (`91d03ec`).

**In one sentence:** Settings has eleven names instead of 24 and has lost no page; every app that plays has a volume of its own; new
Bluetooth devices are paired in the panel; and what not everybody needs (printing, scanning, backup, files from the phone) is one click away
instead of on the stick.

![Settings before and after](phase6/settings-before-after.jpg)

## 1. What is new

| | What it does | Where the truth comes from |
|---|---|---|
| **Settings in groups** | Eleven names on the left. Every old page is a tab of its group; search and `mochi-settings --page dock` go straight to it | |
| **A volume for each app** | In Quick Settings (arrow beside the volume) and in Settings > Sound. An app with several tabs is one line; a click on its picture mutes it | PipeWire |
| **Pair a new device** | In the Bluetooth list of Quick Settings. It searches for half a minute, asks the device's question right there (compare a code, type a code), pairs and connects | BlueZ |
| **Firewall** | A switch, and in plain words what it lets through | firewalld |
| **Hotel and café Wi-Fi** | A message when the network wants a sign-in first; one click opens its page. Can be switched off | NetworkManager |
| **OpenVPN** | "Add a VPN" takes `.ovpn` files, too, and asks for the user name and password | NetworkManager |
| **Folders of Windows PCs** | Type `\\PC\Folder`, Files opens it | GVFS |
| **Updates** | A switch for updates that install themselves (**off** until somebody wants it); newer firmware for the parts of the PC | dnf, fwupd |
| **Crash reports and logs** | Which program crashed, and when. Nothing is sent anywhere | systemd |
| **Draw on it** | A button in the message of every screenshot | Swappy |
| **More Features** | Printing, drivers for older printers, scanning, backup, LocalSend. First the real size, then the password, then a bar that tells the truth; removed again with one click | dnf, Flathub |
| Small ones | Cameras in Files, Persian spelling, a window for logs | |

## 2. Found and repaired on the way

| | |
|---|---|
| B60 | **The home folder had no Documents, Downloads, Music, Pictures and Videos**, live and installed. The small Fedora program that makes them at the first login was missing |
| B61 | **The window for choosing a file was higher than the screen**: on a small screen (1280x800) its buttons "Open" and "Cancel" were behind the top bar. Now it fits between bar and dock |
| B62 | **A click could go nowhere.** When a window opened under a mouse that rests, and somebody clicked without moving it first (a tap on a touchpad does that), the click never reached the new window: 0 of 10. Now 10 of 10 ([test](../../tests/vm/repair/phase6_click.py)) |
| B63 | The print window offered "Print to LPR", a command that Mochi doesn't have |
| B64 | **AI Boost didn't wake everything up again.** It stops some services and starts them afterwards, one by one. The one that finds PCs and printers by name stayed off after that; and when Files had its Network place open, it crashed on the way. Found by the new list of crashes itself. Now they stop and start in one go ([test](../../tests/vm/repair/phase6_boost.py)) |
| B65 | **A program that was opened from Settings came up behind Settings**, so "Open" seemed to do nothing. Now it is in front, as big as Settings. Programs opened any other way are placed as before |
| B66 | The new message "… wants you to sign in" could stay after the sign-in, when the PC was slow. Found by GitHub's machine, repaired before the ISO was built |

## 3. How it was tested

* **97** automatic checks on every change, all passed: here and at GitHub. One test file is new, eleven have grown; the interface test alone looks at 349 things now.
* **In a virtual PC, with a real mouse, on the finished ISO** ([panel](../../tests/vm/repair/phase6_panel.py),
  [privacy, network, updates](../../tests/vm/repair/phase6_care.py), [More Features](../../tests/vm/repair/phase6_features.py)):
  * Firefox and Video Player play at once. Firefox' slider changes only Firefox, says PipeWire; the other one is muted with a click.
  * Three new Bluetooth devices, pretended below the driver; BlueZ is real. A speaker shows the same code as the panel. A keyboard gets the code that
    the panel shows typed on it. Headphones need nothing. All three end up paired and connected.
  * The firewall's switch, with a real password: cancelled, nothing changes and the switch says so; confirmed, the service stops and stays off.
  * A pretended hotel answers instead of the internet: the message comes, Firefox opens the hotel's page, and after signing in the message goes away by itself.
  * A real OpenVPN server outside the virtual PC: the file is taken, the sign-in is kept, one switch, and the other end answers through the tunnel.
  * A real Samba server: `\\127.0.0.1\Music` opens in Files, and the file in it can be read.
  * Printing: really installed; a printer in the network (CUPS' own pretended one) shows up by itself without a driver, and has the page afterwards.
    With the drivers for older printers CUPS knows 17,134 models. Removed again: nothing stays.
  * Scanning: a [pretended scanner in the network](../../tests/vm/repair/escl_scanner.py) that speaks the language of real ones (eSCL) shows up by itself in Document Scanner, and a page arrives.
  * Backup opens. LocalSend is installed from Flathub, answers in the network, and closes its door in the firewall when it is removed.
* **Everything again on the finished ISO: 21 tests in virtual PCs, 505 checks, all passed** (88 of them are new in this phase, the others are the tests of Phases 1 to 5). **The tour through the whole desktop: 57 checks, all passed.** It starts with BIOS and with UEFI. The ISO was downloaded like a stranger would do it, without a login: the first try got an error from the download service (it isn't ours), the second one, four minutes later, took 101 seconds, and the checksum was right. ([The reports](phase6/logs))

## 4. Numbers

| | 0.5-test5 | 0.5-test6 |
|---|---|---|
| ISO | 2,490.4 MB | 2,493.6 MB |
| Memory, desktop at rest | 986 MB for everything, 64 MB for the desktop's own program | 987 MB for everything, 64 MB for the desktop's own program |

More Features, asked on the ISO: download / on the disk.

| Printing | Older printers, with Printing | Scanning | Backup | LocalSend |
|---|---|---|---|---|
| 32 / 109 MB | 121 / 259 MB | 6 to 11 / 20 to 38 MB | 83 / 495 MB | 623 MB / 1.3 GB the first time, 23 / 58 MB after that |

## 5. What the owner has to decide

**LocalSend is much bigger than the plan said.** The app is 23 MB, but the first app from Flathub brings a base system of 600 MB (1.2 GB on the disk)
along. The plan called that "not measured yet". Mochi says the whole size before it installs. Three ways:

1. Keep it like this. Good for people who use other apps from Flathub as well.
2. KDE Connect instead: 62 / 239 MB from Fedora itself. It can do more (the phone's messages, its battery), and looks like KDE, not like Mochi.
3. A small sender and receiver of Mochi's own that speaks LocalSend's language: nothing to download on the PC, Mochi's look; the phone uses the LocalSend app.
   It has to be built and tested first (second half, part H).

## 6. Not tested, not done

* **Real hardware**: a real printer, scanner, camera, phone, real headphones, a real hotel. ([Checklist](../HARDWARE-CHECKLIST.md))
* Newer firmware: the virtual PC has no part that fwupd knows, so only "nothing newer" was seen.
* Updates that install themselves: the timer is switched for real and `dnf5 automatic` accepts its settings; a whole night's update was not waited for.
* A VPN that wants a new code at every sign-in isn't supported.
* A program that is opened from the dock or the launcher while Settings is open still comes up behind Settings, as before: Hyprland keeps floating windows above the others.
* The second half of Phase 6 has not begun: Windows apps, NVIDIA driver, first start, phones, backup by itself, going back to an earlier state.

## 7. Film

[The film of this half](../video/README.md), 27 December 2026: real recordings of the finished ISO in a virtual PC.
