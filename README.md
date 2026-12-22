# Mochi OS

A soft, squishy desktop OS: Fedora 45 underneath, Hyprland on top, and a pastel
"clay × Mac × Windows" look on the outside.

> Status: **Phase 3 of the UI master plan** (Phases 0–5). Done and tested in
> virtual machines: the OS core (live USB, installer, low-RAM tuning, safe
> graphics, drivers, local AI, AI Boost), networking and devices (Phase 1),
> apps (Phase 2). Phase 3 (the Mochi desktop: bar, dock, launcher, Quick
> Settings, Settings, Task Manager) is being built. Real-PC checks are still
> to come. See [docs/ROADMAP.md](docs/ROADMAP.md).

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
| Low RAM | zram compressed swap (zstd), tuned memory settings, lean services |
| AI Boost | Makes room for big AI models, games and VMs: pauses optional services, squeezes idle memory into zram, turns off animations, says how much it freed. Switches itself on when memory runs low (`mochi-lowram on/off/status`, Super + Shift + R, settings in `/etc/mochi/lowram.conf`) |
| Graphics drivers | `mochi-drivers` finds your graphics card and installs what it needs: NVIDIA's current driver (GTX 16 / RTX 20 and newer) or the 580xx legacy driver (GTX 750 to GTX 10, Titan V), Secure Boot signing included; full video decoding for AMD and Intel; the ROCm add-on for AMD cards it supports |
| Mochi AI (Super + A) | A local AI engine (Ollama, off until you need it) and one window for it: memory pool (graphics card, RAM, compressed RAM, disk), "will it fit?" before you download a model, downloads, quick chat, driver install, AI Boost. Command line: `mochi-ai status / fit / pull / ask / unload` |
| Mochi Connections | One window for Wi-Fi, Ethernet, phone tethering, Bluetooth (pairing included) and sound (output, input, volume, mute). Every switch shows what the system really reports. Command line: `mochi-net`, `mochi-bt`, `mochi-sound`. See [docs/NETWORKING.md](docs/NETWORKING.md) |
| Clipboard and screenshots | Clipboard history (Super + Shift + V, kept by cliphist). Screenshots: Print or Super + Shift + S picks an area, Shift + Print takes the whole screen; saved to Pictures/Screenshots and copied (`mochi-screenshot`) |
| Files | Nautilus, with USB sticks, Android phones (MTP) and iPhones; Archive Manager for zip/7z/tar |
| Apps | LibreOffice (Writer, Calc, Impress), Software (Fedora RPMs + Flathub, opt-in), Showtime, Rhythmbox, Image Viewer, Papers, Camera, Text Editor, Calendar, Contacts, Weather, Clocks, Calculator, Disks, Disk Usage, Boxes, and four working GNOME Settings pages. Each file type opens in the right app; every common video and audio format plays (RPM Fusion codecs). See [docs/APPS.md](docs/APPS.md) |
| Desktop | Mochi shell: top bar, dock, launcher, Quick Settings, calendar and notification centre, session menu, light/dark, reduced motion. Mochi Settings, Task Manager, Mochi Commands (command tips), welcome guide. See [docs/SHELL.md](docs/SHELL.md) |
| Look | Mochi wallpapers (light/dark), round corners, soft spring animations; Mochi-coloured terminal (Ptyxis, Super + Enter), app launcher (fuzzel), notifications (mako) and lock screen (hyprlock, Super + L) |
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
