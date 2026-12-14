# Mochi OS

A soft, squishy desktop OS: Fedora 45 underneath, Hyprland on top, and a pastel
"clay × Mac × Windows" look on the outside.

> Status: **Step 2 of 6** — the live USB, the installer, low-RAM tuning and the
> safe-graphics fallback are in. The Mochi top bar, dock and launcher come in
> Step 5. See [docs/ROADMAP.md](docs/ROADMAP.md).

## Try it

1. Open the **Actions** tab on GitHub, pick the newest green **Build Mochi OS**
   run, and download **mochi-os-iso** (a zip with the `.iso` inside).
2. Write the `.iso` to a USB stick (8 GB or more) with
   Fedora Media Writer or Rufus (pick "DD image" mode when Rufus asks). This wipes the USB stick, not your PC.
3. Boot your PC from the USB stick and pick **Start Mochi OS**.
   Nothing on the PC changes until you press **Install Mochi OS**.

If the screen goes black or looks wrong, reboot and pick
**Start Mochi OS (safe graphics, 1280x720)**.

Boot options (press `e` on a boot-menu entry, add to the `linux` line):
`mochi.session=safe` always uses the safe session; `mochi.session=hyprland`
uses the full Hyprland desktop even without a 3D graphics driver (software
rendering: slow, but useful in virtual machines).

## What's inside so far

| Piece | What it does |
|---|---|
| Live USB (`kickstart/mochi-live.ks`) | Fedora 45 + Hyprland, boots straight into a Mochi session, firmware for common Wi-Fi/Bluetooth/GPUs included |
| Installer | Fedora's installer (Anaconda), started from the welcome window or the app launcher |
| Safe display | Boot menu and early screen at a fixed 1280×720 (or 1024×768) before any GPU driver loads; a software-rendered fallback session (labwc) when no driver is available |
| Low RAM | zram compressed swap (zstd), tuned memory settings, lean services, and **Low-RAM mode** (`mochi-lowram on/off/status`, Super + Shift + R) |
| Look | Mochi wallpapers (light/dark), round corners, soft spring animations; Mochi-coloured terminal (kitty), app launcher (fuzzel), notifications (mako) and lock screen (hyprlock, Super + L) |
| Demo videos | `scripts/record-demo.py` films the boot and every animation in a VM; on GitHub run the workflow by hand or put `[demo]` in a commit message, then download **mochi-demo** |

## Build it yourself

You need Docker (or Podman) on Linux. The build runs in a Fedora 45 container:

```sh
docker run --rm --privileged -v /dev:/dev -v "$PWD":/src -w /src \
    registry.fedoraproject.org/fedora:45 bash scripts/build-iso.sh
```

The ISO lands in `out/`. Check everything with `bash tests/run-checks.sh` (same
container) and boot-test with `bash scripts/boot-test.sh out/*.iso bios`.

## Layout

```
kickstart/   the recipe for the live image
boot/lorax/  boot menus for the USB (UEFI + BIOS)
rootfs/      Mochi files copied into the image as-is (/etc, /usr...)
artwork/     source artwork (wallpaper SVGs)
scripts/     build + boot-test helpers
tests/       checks and unit tests
docs/        roadmap, design tokens, hardware test checklist
```

## Credits and license

Mochi OS is GPL-3.0-or-later. It stands on Fedora, Hyprland (via the
[sdegler/hyprland](https://copr.fedorainfracloud.org/coprs/sdegler/hyprland/)
COPR), labwc, greetd and many other free projects. The project was inspired by
[Bruteon](https://github.com/Darkkal44/Bruteon) by Darkkal (GPL-3.0); any code
borrowed from it keeps its copyright notice.
