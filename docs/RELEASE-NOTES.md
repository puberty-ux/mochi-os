# Mochi OS 0.5

30 December 2026 · Fedora 45, Linux 7.3, Hyprland 0.57 · [Download](DOWNLOAD.md) · [Film](video/README.md)

The desktop looks as it did in 0.4. Nearly everything below the surface was gone through, repaired and tested again.

## New

* **Mochi gets updates.** Settings > System > Updates shows a new version and installs it with one click: a few megabytes, signed, with a way back. Before, every better
  Mochi meant a new installation. [How that works](UPDATES.md)
* **Windows fly into the dock** and come back to where they were: the same workspace, tile and size.
* **Everything in the top bar.** Volume (one for each app, too), Wi-Fi with its password, new Bluetooth devices, brightness. No way through Settings.
* **Icons that move**, and switches that show what is really so.
* **Mochi Share:** files, folders and texts to and from any phone or PC. They scan a code and use their normal browser. In the same Wi-Fi, in a network that the PC makes itself, or over Bluetooth.
* **Earlier states:** before every installation and update Mochi remembers the system, and goes back to it when you want.
* **Graphics drivers** that fit the card, with Secure Boot, and with a line for emergencies in the boot menu.
* **Windows programs:** a double click on an `.exe` says first what Linux has instead, and offers Wine.
* **More Features:** printing, scanning, backup and others, with one click, only when you want them.
* **A first start** in ten short steps, in your language, and a tour of the desktop.
* **Settings** in eleven groups instead of 24 pages in a row.

## Repaired

117 mistakes, each with its proof: [the list](repair/BUGS.md). The ones that mattered most:

* The mouse pointer disappeared, the top bar had a bright strip, and icons shone through the glass.
* After sleeping, the desktop lay open without asking for the password.
* On old PCs (BIOS) "safe graphics" led nowhere.
* A crash of Hyprland, or a typo in one's own setup, left people without a desktop.
* The desktop's own program grew all day, from 70 to 660 MB.
* The key for Hyprland's updates was missing, so the first update would have asked a question that nobody can answer.

## Faster

In the same virtual PC the launcher moves with 52 pictures a second instead of 37, workspaces with 75 instead of 47,
and the mouse along the dock with 75 instead of 41. At rest nothing is drawn at all. [All numbers](PERFORMANCE.md)

## Before you install it

* **This version has only run in virtual PCs so far.** Try it from the USB stick first: that changes nothing on your PC. [What isn't known yet](KNOWN-ISSUES.md)
* **Install Mochi OS erases the disk that you choose**, or makes room beside Windows if you say so. Make a backup.
* From 0.4 there is no update: please install it anew. The last test version (0.5-test9) becomes this one with [three lines](UPDATES.md#an-older-mochi-05-test9), as soon as
  the first package is in the update source ([state](KNOWN-ISSUES.md#installing-and-updating)).
* Something went wrong? [What helps](RECOVERY.md)

## For the curious

[What has changed inside](ARCHITECTURE.md#what-has-changed-since-04) · [packages](PACKAGES.md) · [graphics cards](GRAPHICS.md) · [every phase of the repair, with its tests and films](repair/README.md)

| | |
|---|---|
| File | `mochi-os-0.5-x86_64.iso`, 2,484,289,536 bytes |
| SHA-256 | `6fcea4cec89f94094645637d0f9c64b7817e72ceb6e7deb5225a51d67c3ca7a2` |
| Built from | commit `04542b3`, by GitHub, run 52728416761 |
