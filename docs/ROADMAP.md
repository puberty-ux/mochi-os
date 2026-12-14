# Mochi OS roadmap

Base: **Fedora 45** (Linux 7.x kernel, well past the 6.12 minimum) +
**Hyprland 0.57** from the `sdegler/hyprland` COPR. Mochi's own tools use
**GTK4 + libadwaita** (Python).

| Step | What | Status |
|---|---|---|
| 1 | Repository + design audit | Done: repo was empty; designs live on the Mochi design canvas (tokens in [DESIGN.md](DESIGN.md)) |
| 2 | Live ISO, installer, low-RAM tuning, safe display fallback | **In progress** (this build) |
| 3 | GPU drivers (NVIDIA current + `580xx` for GTX 10-series and older, AMD amdgpu/ROCm/Vulkan) + Ollama memory pooling | Next |
| 4 | Wi-Fi/LAN, USB Wi-Fi dongles (DKMS), USB tethering (Android/iPhone), Bluetooth + dongles, Quick Share, Wi-Fi Direct, Bluetooth file transfer | |
| 5 | Default apps (Wine + Bottles, LibreOffice, VM app) + Mochi shell (top bar, dock, launcher, quick settings, settings panels incl. Low-RAM and AI) + Mochi branding (boot splash, installer name/logo, os-release) | |
| 6 | Full sandbox test pass, bug/UI audit, final report | |

## Step 2 details

- **Live USB**: `kickstart/mochi-live.ks`, built by `scripts/build-iso.sh` with
  `livemedia-creator --no-virt`. Boots into Mochi as `liveuser` (greetd
  autologin set up by `livesys-mochi`).
- **Installer**: Fedora's Anaconda (`liveinst`). Since Fedora 42 the live
  installer is a web app (anaconda-webui) shown in a Firefox window, so Firefox
  ships on the image and doubles as the everyday browser. It starts from the
  welcome window or the launcher. Live-session changes stay in RAM; the
  installer copies the clean image, so live-only settings (autologin) don't leak
  onto the installed system.
- **Safe display**:
  - USB boot menu (`boot/lorax/*.cfg`) and the installed system
    (`/etc/grub.d/01_mochi_gfx`) set `gfxmode` and `gfxpayload` to
    1280×720 → 1024×768 → keep, so the firmware framebuffer (simpledrm/efifb)
    runs at a readable fixed size until a GPU driver loads.
  - "Safe graphics" boot entries add `nomodeset mochi.safegfx=1`.
  - `mochi-session` starts Hyprland only when a GPU render device exists;
    otherwise (or if Hyprland fails within 20 s) it starts labwc with software
    rendering at 100% scale.
- **Low RAM**:
  - zram swap: `min(ram, 8 GB)`, zstd (`/etc/systemd/zram-generator.conf`).
  - `vm.swappiness=180`, `page-cluster=0`, `vfs_cache_pressure=50`,
    watermark tuning (`/etc/sysctl.d/90-mochi-memory.conf`).
  - Lean defaults: no GNOME indexer/online accounts stack at all; `dnf-makecache.timer`
    and `sshd` off; `systemd-oomd` on.
  - Low-RAM mode: `mochi-lowram on|off|toggle|status [--json]`
    (Super + Shift + R). Pauses services listed in `/etc/mochi/lowram.conf`,
    frees page cache, compacts memory, turns off animations/blur. The automatic
    trigger for big AI models and VMs arrives with Step 3.

## Honest notes

- Hyprland is not part of Fedora; it comes from a community COPR. If that repo
  stops building for a Fedora release, Mochi has to wait or switch repos.
- Exact idle RAM can only be measured on real hardware (see
  [HARDWARE-CHECKLIST.md](HARDWARE-CHECKLIST.md)). In a 4 GB virtual PC the
  live safe-graphics session idled at **0.9 GB**.
- The installer and boot splash still say "Fedora Linux 45" with Fedora's logo.
  Renaming the OS identity touches update channels and driver repos, so it is
  done properly in Step 5, not patched in early.

## Step 2 verification log

What actually ran, so the claims above are checkable:

- `tests/run-checks.sh`: 26 static checks, including a dry-run install of the
  whole package list and a repo-name clash guard.
- Full ISO build (`scripts/build-iso.sh`), then the image was opened up: Mochi
  files present with correct permissions and SELinux labels, root locked,
  greetd autologin, sshd off, zram config in place.
- Boot tests in QEMU (software emulation, no GPU), **BIOS and UEFI**: both show
  the same 1280×720 Mochi boot menu, then kernel → live session in ~5 min
  (emulated), safe graphics detected automatically, welcome window shown.
  **Install Mochi OS** (one key press: it has focus) shows "Opening the
  installer…", starts Anaconda without a password prompt and reaches the
  installer's first screen. zram swap active; idle RAM 0.6–0.9 GB.
- Bugs this caught, and their fixes:
  - Fedora 45's live installer requires the web installer → ship Firefox, stop
    excluding `anaconda-webui`.
  - `rootpw --iscrypted locked` rejected by shadow-utils 4.20 → `rootpw --lock`.
  - Kickstart repo named `updates` was silently ignored (clash with the build
    machine's own repo) → 356 packages would have shipped outdated. Renamed to
    `mochi-updates`, plus a check.
  - Legacy-BIOS boot menu fell back to plain text (font only in the UEFI
    folder) → load the UEFI copy first, so no "error: … not found" line is
    left on screen while the kernel loads.
  - Live user would face a password box to install (it has no password) →
    live-USB-only polkit rule.
  - Welcome window vanished on "Install" while the installer took its time →
    "Opening the installer…" state and a clear error if it fails to start.

Sandbox-only workarounds (never part of Mochi, never committed): this build
sandbox's kernel has no `/proc/modules` and no FAT/ISO filesystems, so the
throwaway build container got two local shims (blivet's module check, and
lorax's FAT image builder via `mtools`). GitHub's builders don't need them.

## Animation + RAM testing round (after Step 2)

`scripts/record-demo.py` boots the ISO on GitHub's KVM runners, starts Hyprland
with software rendering (`mochi.session=hyprland`; the runners have no GPU),
presses the real shortcuts and films every animation in 12× slow motion
(Hyprland caps an animation at 10 s), then speeds each clip back up.

Memory, measured as MemTotal − MemAvailable in a 4 GB virtual PC (the same
metric and VM size as ComputingForGeeks' October 2026 desktop comparison):

| Session | Used |
|---|---|
| Live USB, safe graphics (labwc), welcome window open | 627 MB |
| Live USB, Hyprland, welcome window + a terminal, **software rendering** | 1,021–1,084 MB (the upper end with the desktop portals running) |

Software rendering inflates the Hyprland number: GTK's default renderer made
the welcome window 218 MB with software 3D vs 46 MB with the cairo renderer;
Hyprland itself was 156 MB and the terminal ~147 MB. Real GPUs should land
well below this; the real figure comes from the hardware checklist.

Found and fixed:
- **Desktop portal never started** (no file dialogs, dark-mode setting or
  screen sharing): xdg-desktop-portal 1.22 requires `graphical-session.target`,
  which nothing activated. Now `mochi-session-ready` announces the session via
  `mochi-session.target`. Cost: ~45 MB (portals + PipeWire waking up).
- **Super + L did nothing**: hyprlock has no default config. Mochi lock screen added.
- **Locking the live USB would lock you out**: the live user has no password
  and hyprlock's password check never succeeds for it. `mochi-lock` (Super + L)
  now explains instead of locking on the live USB, and locks normally elsewhere.
- **Notifications never disappeared** (mako's default): 5 s timeout, Mochi look.
- Terminal was plain black, launcher cream with clutter: Mochi colours, clutter hidden.
- Super + Shift + R gave no feedback: Low-RAM mode now shows a notification.

Found, for later steps:
- **Low-RAM mode saves ~0 MB today.** The services it pauses mostly aren't
  running on the live system, and dropping caches doesn't change "used". It
  must target what really uses memory: AI models (Step 3: unload Ollama),
  heavy app renderers, and optional services. Redesign in Step 3.
- Mochi's own GTK apps (Step 5) should use a light renderer; measure on real GPUs.
- `stratisd` (8 MB) and `firewalld` (36 MB) are the biggest idle system services.
- Fedora 45 draws text consoles with kmscon, which keeps the display: starting
  Hyprland from a text-console login fails. Mochi starts it through greetd,
  so normal use is unaffected.
- Branding: installer, boot splash and console still say Fedora (Step 5).
- The launcher still lists a "uxterm" entry from another package; hide it in Step 5.
