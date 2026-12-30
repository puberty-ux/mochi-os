# Download Mochi OS 0.5

![The Mochi desktop](pictures/desktop.jpg)

A calm glass desktop: Fedora 45 underneath, Hyprland on top, and Mochi's own desktop
in between. It runs from a USB stick without changing anything on the PC.
[What is new](RELEASE-NOTES.md) · [Watch the film](video/README.md)

> ⚠️ **This version has only run in virtual PCs so far**, where it passed all its tests. (0.4
> ran on one real PC; what was wrong there is repaired.) Try it from the USB stick first. The button **Install Mochi OS
> erases the disk you choose** (or makes room beside Windows, if you say so): make a backup
> before you press it.

## [Download mochi-os.zip](https://nightly.link/puberty-ux/mochi-os/actions/runs/52750692488/mochi-os.zip)

2.5 GB, no login needed. Unzip it: `mochi-os-0.5-x86_64.iso` is inside.

It goes through [nightly.link](https://nightly.link), a free service that forwards you to GitHub's own copy. If it doesn't work:

* try [the other link](https://nightly.link/puberty-ux/mochi-os/workflows/publish/main/mochi-os.zip). It always leads to the newest version, but the service has to look for that first, and at times it only says "Error 500" then.
* with a free GitHub account the file is also here, without that service: [the run that published it](https://github.com/puberty-ux/mochi-os/actions/runs/52750692488), at the bottom, `mochi-os`.

SHA-256 of the `.iso`, if you want to check it:
`6fcea4cec89f94094645637d0f9c64b7817e72ceb6e7deb5225a51d67c3ca7a2`

An installed Mochi 0.5 doesn't need this page any more: it [updates itself](UPDATES.md).

## Make the USB stick

1. Take a USB stick of 8 GB or more. **Everything on it will be erased.**
2. On Windows open [Rufus](https://rufus.ie), choose the stick and the `.iso`, press
   **Start**, and pick **DD image** when it asks. (Fedora Media Writer works too, on
   Windows, Mac and Linux. On a [Ventoy](https://www.ventoy.net) stick you just copy the `.iso`.)
3. Restart the PC with the stick in, open its boot menu (often F12, F11, F9 or Esc right
   after power on) and choose the stick.
4. Choose **Start Mochi OS**. If the screen stays black, start again and choose the line
   with **safe graphics**.

You need a 64-bit Intel or AMD PC. It was tested with 4 GB of memory.

## Good to know

* [Known issues](KNOWN-ISSUES.md), above all what no virtual PC can tell: real graphics cards, Wi-Fi, Bluetooth, batteries, sleep.
* [When something goes wrong](RECOVERY.md).
* Did it work on your PC, or not? [Tell us](https://github.com/puberty-ux/mochi-os/issues), with the model of the PC and a photo of the screen.
  [This list](HARDWARE-CHECKLIST.md) says what we'd like to know most.

## Source code

Mochi's own parts are in this repository (this version: commit `04542b3`). All other
programs are unchanged packages from [Fedora 45](https://src.fedoraproject.org),
[RPM Fusion](https://rpmfusion.org) and the
[sdegler/hyprland](https://copr.fedorainfracloud.org/coprs/sdegler/hyprland/) COPR;
their source packages are there too (`dnf download --source NAME`). The ISO contains
video codecs from RPM Fusion that are covered by patents in some countries.
