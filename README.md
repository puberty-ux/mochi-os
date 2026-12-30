# Mochi OS

A calm glass desktop: Fedora 45 underneath, Hyprland on top, and Mochi's own
desktop in between. Monochrome by default, any colour you like in one click.

![The Mochi desktop, filmed in a virtual PC](docs/pictures/desktop.jpg)

**[Download Mochi OS 0.5](docs/DOWNLOAD.md)** · [What is new](docs/RELEASE-NOTES.md) · [Watch the film](docs/video/README.md)

> **0.5 is the first version that updates itself.** It has passed all its tests in virtual PCs; real PCs are still to come
> ([known issues](docs/KNOWN-ISSUES.md), [ten-minute list for your PC](docs/HARDWARE-CHECKLIST.md)).
> Something went wrong? [What helps](docs/RECOVERY.md)
>
> **Don't install builds older than commit `10fc5d0`** (2026-12-23): their system
> files belong to the wrong user, which is a security hole.

## Try it

1. Get the `.iso` from the **[download page](docs/DOWNLOAD.md)** (no login needed).
   Test builds, for people with a GitHub login: the **Actions** tab, the newest green
   **Build Mochi OS** run, **mochi-os-iso**.
2. Write the `.iso` to a USB stick (8 GB or more) with
   Fedora Media Writer or Rufus (pick "DD image" mode when Rufus asks). This wipes the USB stick, not your PC.
3. Boot your PC from the USB stick and pick **Start Mochi OS**.
   Nothing on the PC changes until you press **Install Mochi OS**.

If the screen goes black or looks wrong, reboot and pick the second line,
**Start Mochi OS (safe graphics, ...)**: 1280x720, on old PCs with BIOS 1024x768.

Boot options (press `e` on a boot-menu entry, add to the `linux` line):
`mochi.session=safe` always uses the safe session; `mochi.session=hyprland`
uses the full Hyprland desktop even without a 3D graphics driver (software
rendering: slow, but useful in virtual machines).

## What's inside

| Piece | What it does |
|---|---|
| Live USB (`kickstart/mochi-live.ks`) | Fedora 45 + Hyprland, boots straight into a Mochi session, firmware for common Wi-Fi/Bluetooth/GPUs included |
| Installer | Fedora's installer (Anaconda), started from the welcome window or the app launcher |
| Safe display | Boot menu and early screen at a fixed 1280×720 (or 1024×768) before any GPU driver loads; a software-rendered fallback session (labwc) with the same bar and dock when no driver is available |
| Low RAM | zram compressed swap (zstd), tuned memory settings, lean services |
| AI Boost | Makes room for big AI models, games and VMs: pauses optional services, squeezes idle memory into zram, turns off animations, says how much it freed. Switches itself on when memory runs low (`mochi-lowram on/off/status`, Super + Shift + R, settings in `/etc/mochi/lowram.conf`) |
| Graphics drivers | Settings > Display > Graphics (`mochi-drivers`) finds your graphics card, explains what a driver changes before it installs it, leaves a way back in the boot menu, and takes it away again: NVIDIA's current driver (GTX 16 / RTX 20 and newer) or the 580xx legacy driver (GTX 750 to GTX 10, Titan V), Secure Boot signing included; full video decoding for AMD and Intel; the ROCm add-on for AMD cards it supports |
| Mochi AI | A local AI engine (Ollama, off until you need it). Super + A asks something without opening a window; Super + Shift + A opens the app: memory pool (graphics card, RAM, compressed RAM, disk), "will it fit?" before you download a model, downloads, chat, driver install, AI Boost. Command line: `mochi-ai status / fit / pull / ask / unload` |
| Quick Settings | Everything in one panel under the top bar: Wi-Fi with passwords, new Bluetooth devices paired right there, outputs, a volume for each app that plays, brightness, Night Light, airplane mode |
| Mochi Settings | Eleven groups with every page as a tab, and a search. Look, desktop, sound, network (OpenVPN and WireGuard files, folders of Windows PCs), privacy (firewall, crash reports), updates and firmware |
| More Features | What not everybody needs, installed with one click and removed again (`mochi-features`): printing, drivers for older printers, scanning, backup, Windows programs (Wine, Bottles). The real size is shown first |
| Mochi Share | Files, folders and texts to phones, tablets and other PCs and from them. They scan a code and use their normal browser: no app over there. In the same Wi-Fi, in a network that this PC makes itself, or over Bluetooth. See [docs/NETWORKING.md](docs/NETWORKING.md) |
| Updates | Fedora's, and Mochi's own: a small signed package, installed with one click in Settings > System > Updates, or with `sudo dnf upgrade`. See [docs/UPDATES.md](docs/UPDATES.md) |
| Earlier states | Before every installation and update Mochi remembers the system, and Settings > System > Updates goes back to it. Your own files stay. See [docs/SYSTEM.md](docs/SYSTEM.md) |
| Windows programs | A double click on an .exe or .msi asks first: what Linux has instead, or Wine, which is only installed when somebody wants it. See [docs/SYSTEM.md](docs/SYSTEM.md) |
| First start | A guide in ten short steps (language, look, Wi-Fi, drivers, keyboard…) and a tour of the real desktop. Nothing has to be done, and nothing needs the internet |
| Mochi Connections | One window for Wi-Fi, Ethernet, phone tethering, Bluetooth (pairing included) and sound (output, input, volume, mute). Every switch shows what the system really reports. Command line: `mochi-net`, `mochi-bt`, `mochi-sound`. See [docs/NETWORKING.md](docs/NETWORKING.md) |
| Clipboard, pictures and films of the screen | Clipboard history (Super + Shift + V, kept by cliphist). Print or Super + Shift + S picks an area, Shift + Print takes the whole screen; saved to Pictures/Screenshots and copied, with a button to draw on it. Super + Shift + P records the screen to Videos/Recordings |
| Files | Nautilus, with USB sticks, Android phones (MTP) and iPhones; Archive Manager for zip/7z/tar |
| Apps | LibreOffice (Writer, Calc, Impress), Software (Fedora RPMs + Flathub, opt-in), Showtime, Rhythmbox, Image Viewer, Papers, Camera, Text Editor, Calendar, Contacts, Weather, Clocks, Calculator, Disks, Disk Usage, Boxes, and four working GNOME Settings pages. Each file type opens in the right app; every common video and audio format plays (RPM Fusion codecs). See [docs/APPS.md](docs/APPS.md) |
| Desktop | Top bar with menus, dock that grows under the pointer, launcher (apps, files, settings), Quick Settings, notifications, calendar, overview of windows and workspaces, widgets, lock screen. Task Manager, Mochi Commands (command tips), welcome guide. See [docs/SHELL.md](docs/SHELL.md) |
| Look | Mochi Glass: five looks (monochrome, silver, graphite, colourful, your own), light, dark or automatic, ten wallpapers or your own pictures, three icon styles. Glass, bar, dock and movement each have their own page in Mochi Settings, all with Restore defaults. Four modes from Premium to Solid decide how much work it is for the graphics card; Automatic picks one ([docs/GRAPHICS.md](docs/GRAPHICS.md)). The design: [docs/DESIGN.md](docs/DESIGN.md) |
| Accessibility | Bigger text, high contrast, solid panels, no blur, reduced motion, magnifier (Super + plus), bigger pointer, screen reader (Orca, Super + Alt + S), low-resource mode |
| Films | `scripts/record-tour.py` boots an ISO in a virtual PC, uses it with real clicks and keys, checks what happened and films it (branch `tour-video`). `scripts/record-demo.py` tests every app, file type and service of the booted ISO (`[demo]` in a commit message) |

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
rootfs/      Mochi's files, as they lie on the PC (/etc, /usr...)
packaging/   the package mochi-desktop, which is made of them
artwork/     where the wallpapers, icons, logo and boot splash come from
scripts/     building, boot tests, handing out updates
tests/       checks and unit tests
docs/        how everything works, and what was tested
```

How the parts belong together: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). How a new version is made and published: [docs/UPDATES.md](docs/UPDATES.md#how-a-new-version-is-made).

## Credits and license

Mochi OS is GPL-3.0-or-later. It stands on Fedora, Hyprland (via the
[sdegler/hyprland](https://copr.fedorainfracloud.org/coprs/sdegler/hyprland/)
COPR), labwc, greetd and many other free projects. Hyprland lives from
[donations](https://hypr.land/support/); Mochi only hides its reminder window. The project was inspired by
[Bruteon](https://github.com/Darkkal44/Bruteon) by Darkkal (GPL-3.0); any code
borrowed from it keeps its copyright notice.
