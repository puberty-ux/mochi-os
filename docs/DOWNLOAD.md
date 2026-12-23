# Download Mochi OS 0.4 (test version)

![The Mochi desktop](pictures/desktop.jpg)

A calm glass desktop: Fedora 45 underneath, Hyprland on top, and Mochi's own desktop
in between. It runs from a USB stick without changing anything on the PC.
[Watch the film](video/README.md) (8 minutes).

> ⚠️ **This is a test version.** It passed all its checks in virtual PCs, and nobody has
> run it on a real PC yet. Try it from the USB stick. The button **Install Mochi OS
> erases the disk you choose**: only use it on a PC or disk whose contents you can lose.

## [Download mochi-os-0.4.zip](https://nightly.link/puberty-ux/mochi-os/actions/runs/51235361544/mochi-os-0.4.zip)

2.5 GB, no login needed, works until 22 March 2027. Unzip it: the `.iso` is inside.

The link goes through [nightly.link](https://nightly.link), a free service that forwards
you to GitHub's own copy. If it is busy, try again in a few minutes, or log in to GitHub
(a free account is enough) and take [the same file there](https://github.com/puberty-ux/mochi-os/actions/runs/51235361544/artifacts/17621049101).

SHA-256 of the `.iso`, if you want to check it:
`619f1709cbbfac6acd9c6cfdc94b026eae5010e2c709ad2fd34e69cc87bcfdef`

## Make the USB stick

1. Take a USB stick of 8 GB or more. **Everything on it will be erased.**
2. On Windows open [Rufus](https://rufus.ie), choose the stick and the `.iso`, press
   **Start**, and pick **DD image** when it asks. (Fedora Media Writer works too, on
   Windows, Mac and Linux.)
3. Restart the PC with the stick in, open its boot menu (often F12, F11, F9 or Esc right
   after power on) and choose the stick.
4. Choose **Start Mochi OS**. If the screen stays black, start again and choose the line
   with **safe graphics**.

You need a 64-bit Intel or AMD PC. It was tested with 4 GB of memory.

## Not tested yet

Real graphics cards, Wi-Fi, Bluetooth, batteries, sleep, two real screens, installing
next to Windows or on a UEFI PC. An installed Mochi asks for name and password on a
plain text screen; a proper login screen is planned.
[Everything that was tested, and how](ROADMAP.md).

Did it work on your PC, or not?
[Tell us](https://github.com/puberty-ux/mochi-os/issues), with the model of the PC and a
photo of the screen.

## Source code

Mochi's own parts are in this repository (this version: commit `10fc5d0`). All other
programs are unchanged packages from [Fedora 45](https://src.fedoraproject.org),
[RPM Fusion](https://rpmfusion.org) and the
[sdegler/hyprland](https://copr.fedorainfracloud.org/coprs/sdegler/hyprland/) COPR;
their source packages are there too (`dnf download --source NAME`). The ISO contains
video codecs from RPM Fusion that are covered by patents in some countries.
