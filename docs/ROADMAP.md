# Mochi OS roadmap

Base: **Fedora 45** (Linux 7.x kernel, well past the 6.12 minimum) +
**Hyprland 0.57** from the `sdegler/hyprland` COPR, with **labwc** as the
safe-graphics fallback. Mochi's own UI uses **GTK4 + libadwaita** (Python); the
desktop shell will use GTK4 + gtk4-layer-shell (decided 2026-12-20).

## Where it stands: 0.5 (30 December 2026)

After 0.4 the owner tried Mochi on a real PC. What was wrong there became the [repair plan](repair/README.md): phases 0 to 8, each one tested, filmed and
approved, and an audit before the last. 0.5 is its result ([release notes](RELEASE-NOTES.md)).

Next, when the owner wants it:

1. **Real PCs.** [The list](HARDWARE-CHECKLIST.md): graphics cards, sleep, a real Windows beside it. What they find is repaired with small updates (0.5.1 …).
2. **Hyprland 0.58**, as soon as it is out: try it, then let it through ([why it waits](UPDATES.md#what-the-package-may-do-and-what-not)).
3. **Fedora 46** in spring 2027.
4. Wishes that are open: Mochi's own menus in more languages, a login screen with pictures instead of text.

What follows is the history up to 0.4.

## The plan: Phases 0–6

Adopted 2026-12-20 after the audit report. It replaces the old Steps 4–6:
networking (old Step 4) is Phase 1; apps and the desktop shell (old Step 5) are
Phases 2 and 3. Every phase ends at a gate that needs the owner's approval.

| Phase | What | Gate | Status |
|---|---|---|---|
| 0 | Audit and baseline: checkpoint, docs, safe cleanups, fresh build | Owner's OK on plan and cleanups; all checks green; BIOS + UEFI boot | Done (2026-12-20, see log below) |
| 1 | Core plumbing: Wi-Fi/LAN, USB Wi-Fi adapters, Android/iPhone tethering, Bluetooth, sound, portals and screen sharing, clipboard, screenshots, USB drives, Quick Share research | Works in VM tests where possible; radios checked on a real PC | **Gate reached** (2026-12-20): VM-verified, waiting for the owner's OK and real-PC checks (log below) |
| 2 | Applications: Part C apps, Software with Flatpak/Flathub, default apps, launcher categories | Every app opens from the launcher and from a file; ISO size accepted | **Gate reached** (2026-12-21): VM-verified, waiting for the owner's OK, the ISO size decision and the video-codec decision (log below) |
| 3 | Mochi desktop shell: top bar, dock, launcher, Quick Settings, notification centre, session menu, workspaces, welcome guide, Mochi Settings, light/dark, reduced motion. Owner's additions (2026-12-22): Task Manager (replaces System Monitor), command tips, smaller ISO, codecs for every format | Every control does something real; keyboard works; idle RAM measured | **Gate reached** (2026-12-22): VM-verified, waiting for the owner's OK and real-PC checks (log below, [SHELL.md](SHELL.md)) |
| 4 | **Mochi Glass**: the premium glass desktop. Looks, wallpapers, top bar, dock, launcher, panels, windows, motion, Mochi Settings, widgets, hand logo ([DESIGN.md](DESIGN.md), [PHASE4-CHECKLIST.md](PHASE4-CHECKLIST.md)) | Every item in Part 19 of the owner's Phase 4 prompt classified PASS, FAIL, BLOCKED or NOT TESTED; a real video of the running desktop; owner's approval | **Gate reached** (2026-12-23): all 22 items PASS in virtual PCs, none tested on a real PC; filmed ([video](video/README.md)); waiting for the owner's OK (log below) |
| 5 | Polish, validation and release: the owner's change requests, installer, real hardware, sleep and resume, monitors, memory, speed and security review, second video | Mochi 0.1 release: ISO, checksum, final report | After Phase 4 is approved |
| 6 | OS essentials (moved here by the owner on 2026-12-22, was Phase 4): firewall, updates, firmware, disks, backups, languages, printers, virtual machines, help | Settings sections show real state | After Phase 5 |

Adopted 2026-12-22: the owner's "Phase 4 and Phase 5" prompt replaced the last
two rows above. Accessibility and branding moved into the new Phase 4.

### Decisions (2026-12-20)

- Shell toolkit: GTK4 + gtk4-layer-shell; no Quickshell or second toolkit.
- Main terminal: Ptyxis; foot stays as the no-graphics fallback.
- Apps: Showtime instead of Totem, Papers instead of Evince, Snapshot instead
  of Cheese (no longer in Fedora 45).
- Cleanups C1–C7 approved, each only once its replacement is verified:

| # | Cleanup | Status |
|---|---|---|
| C1 | One polkit agent for both sessions, after it is proven in the labwc safe session | Done in Phase 1: MATE's agent in both sessions. hyprpolkitagent was tried first and can't start in labwc (needs Hyprland-only protocols), so it was removed after MATE's prompt was seen in both sessions |
| C2 | Ptyxis as main terminal; kitty default removed once Ptyxis is confirmed | Done in Phase 1: Ptyxis (Mochi palette) in Hyprland, foot in safe graphics; kitty removed after Ptyxis ran on the booted ISO |
| C3 | fuzzel replaced by the Mochi launcher once its tests pass | Phase 3: the Mochi launcher is Super + Space in Hyprland; fuzzel stays as its fallback and in safe graphics |
| C4 | Hide the stray "uxterm" launcher entry | Done in Phase 0; verified gone on the booted ISO (run 50571948612) |
| C5 | Super + Shift + E opens the session menu with confirmation | Phase 3: done (fallback menu when the shell isn't running) |
| C6 | Docs and roadmap on the Phase 0–5 plan, history kept | Done in Phase 0 |
| C7 | Semantic success / warning / danger tokens | Done in Phase 0 ([DESIGN.md](DESIGN.md)) |

Checkpoint before Phase 0: branch `checkpoint-before-phase0` (commit
`a316637`), the state the audit report describes.

## History: Steps 1–3 (before the master plan)

| Step | What | Status |
|---|---|---|
| 1 | Repository + design audit | Done: repo was empty; designs live on the Mochi design canvas (tokens in [DESIGN.md](DESIGN.md)) |
| 2 | Live ISO, installer, low-RAM tuning, safe display fallback | Done |
| 3 | GPU drivers (NVIDIA current + `580xx` for GTX 10-series and older, AMD amdgpu/ROCm/Vulkan) + Ollama memory pooling | Done in VMs; waiting for real-hardware checks |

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
    frees page cache, compacts memory, turns off animations/blur. Redesigned in
    Step 3 as AI Boost (below).

## Step 3 details

- **Graphics drivers** — `mochi-drivers detect | plan | install` (also the
  "Graphics drivers" card in Mochi AI):
  - NVIDIA, picked by PCI device ID: Turing (GTX 16 / RTX 20) and newer →
    `akmod-nvidia` + `xorg-x11-drv-nvidia-cuda`; Maxwell, Pascal, Volta (GTX 750
    to GTX 10, Titan V) → `akmod-nvidia-580xx` (NVIDIA dropped these after 580);
    Kepler and older → keeps nouveau. Plus `libva-nvidia-driver` for video
    decoding. From RPM Fusion; akmods builds the driver for each new kernel.
  - Secure Boot: the signing key is made (`kmodgenca`) and queued for the
    firmware (`mokutil --import` with a hash file, since a pipe can't feed it a
    password) *before* the driver arrives, so its first build is signed. A short
    one-time code is shown for the blue MOK screen at the next restart.
  - AMD and Intel: the open drivers already work. Added: full video decoding
    (`mesa-va-drivers-freeworld`, `intel-media-driver`, both from RPM Fusion;
    they install next to Fedora's and libva prefers them).
  - AMD ROCm (optional, up to 2 GB): only for targets Ollama supports
    (gfx908/90a/942/950, gfx1030, gfx1100–1102, gfx1150/1151, gfx1200/1201) or close relatives
    with `HSA_OVERRIDE_GFX_VERSION` (gfx1031–1036 → 10.3.0, gfx1103 → 11.0.0),
    written to `/etc/mochi/ollama.env`.
  - When NVIDIA's driver runs the main screen, `mochi-session` sets
    `LIBVA_DRIVER_NAME=nvidia`, `NVD_BACKEND=direct` and
    `__GLX_VENDOR_LIBRARY_NAME=nvidia` (not on laptops where Intel/AMD drive the
    screen).
  - Refuses to install on the live USB (it would vanish at restart).
- **AI engine** — Fedora's Ollama 0.24 (`ollama-base` + `ollama-vulkan`, ~95 MB;
  the 1 GB ROCm part only when wanted). Off at boot, started by Mochi AI or
  `mochi-ai start` (polkit lets admins at the PC start/stop it without a
  password). Mochi settings (`ollama.service.d/10-mochi.conf`): Vulkan on, KV
  cache at q8_0 (half the memory), one model loaded at a time, unload after 5
  min, `OOMScoreAdjust=300` so the AI engine goes before your apps. Fedora has
  no CUDA build, so NVIDIA cards run it through Vulkan.
- **Memory pool** — `mochi-ai status / fit`: graphics card memory, RAM,
  compressed RAM and disk as one picture; before a download it reads the
  model's size from the Ollama library and predicts where it will run
  (graphics card / card + RAM / RAM / tight / too big). Ollama does the
  actual split. The estimate (weights + KV cache + working space) was checked
  against the real engine: smollm2:135m predicted 386 MB, really used 347 MB
  (11% on the safe side; memory in "box" units, 1 GB = 1024³ bytes).
- **AI Boost** (was Low-RAM mode) — pauses optional services that are
  actually running, squeezes idle memory of services and sessions into zram
  with cgroup v2 `memory.reclaim` (never the AI engine), compacts memory, turns
  off animations, and measures what it freed. A ~4 MB bash watcher (4.4 MB measured on the booted ISO)
  (`mochi-aiboost-watch`, a user service) switches it on when memory pressure
  (`/proc/pressure/memory`) or free RAM says memory is tight, off again after 5
  calm minutes, and backs off for 30 minutes if you switch it off yourself.
  Dropping the file cache is now off by default: it slowed apps and freed
  nothing that counts.
- **Mochi AI** (Super + A, `mochi-ai-panel`, GTK4/libadwaita) — memory pool,
  AI Boost, graphics drivers (with a plain list of what the button installs),
  models with fit badges, downloads with progress, delete, quick chat. Light
  and dark. Uses GTK's cairo renderer on software rendering (VMs, safe graphics).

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

## Step 3 verification log

Sandbox (no GPU, no KVM):
- Real Ollama 0.24 from Fedora in a container: `mochi-ai` status / fit / pull /
  ask / unload against the real engine; the registry gives model sizes before
  download (qwen3:4b 2.5 GB, qwen3:32b too big for 8 GB).
- Ollama skips the CPU-based Vulkan driver (lavapipe), so a PC without a GPU is
  never mistaken for one. Fedora's build shows `OLLAMA_VULKAN:false` unless set,
  so Mochi sets `OLLAMA_VULKAN=1` explicitly.
- RPM Fusion F45: both NVIDIA package sets (current and 580xx) and the ROCm
  add-on resolve; the codec packages install next to Fedora's.
- Mochi AI rendered headlessly (Weston + GTK's cairo renderer) on this
  sandbox, in dark mode with a real chat, and on a pretend AMD RX 6600 XT PC
  (fake /sys): gfx1032 → ROCm with 10.3.0, fit badges, "card + RAM" for 14B.
  Caught: a crash in the label helper, dark mode leaving text unreadable,
  memory shown in decimal GB (8 GB card as "8.6 GB"), a Secure Boot note on an
  AMD-only PC, and an unclear install button.
- Tests: drivers 24, AI 31, AI Boost watcher 11, Low-RAM/AI Boost 16, session 12,
  polkit behaviour, headless panel; 55 checks in `run-checks.sh`.

GitHub CI, booted ISO (KVM, 4 GB, software rendering), run 49496092963:
- Build, BIOS boot, UEFI boot, demo: all passed; desktop after 52 s.
- Idle with Hyprland + terminal + welcome window: **902 MiB** used (was
  1,021–1,084 MiB): the welcome window now uses GTK's cairo renderer on
  software rendering (45 MB instead of ~218 MB).
- `mochi-drivers` on QEMU graphics: nothing to install (was labelled
  "Unknown graphics device"; now "virtual machine graphics").
- AI Boost on a freshly booted PC freed **0 MB**: there is no idle memory to
  squeeze yet. It has to prove itself on a real PC with apps open (checklist).
  Fixed from this run: sockets stop before their services (systemd warned),
  and "freed 0 B" now reads "nothing much to free right now".
- AI engine on with no model: used memory barely moved (936 → 937 MiB).
- On the live USB only ~800 MB is free for models: qwen3:1.7b was refused;
  the message now says it is the USB stick and to install Mochi.
- Mochi AI opened with Super + A but tiled into a quarter of the screen; it
  now floats, centred, 760 wide; on the 800-pixel-high CI screen an 860-high
  window ran off the top, so its height is now 88% of the screen.

Follow-up CI runs 49501923513 and 49508349421 (both all green):
- QEMU graphics now reads "Virtual machine graphics: nothing to install".
- A real question to a real model on the booted ISO: smollm2:135m answered in
  1.4–1.5 s including loading it. Memory: 947 MiB with the engine off → ~1,560
  MiB with the model loaded → ~1,240 MiB after unloading (the 271 MB download
  stays, because on the USB stick downloads live in RAM).
- AI Boost again found nothing to free on a fresh boot and now says so.
- Mochi AI fits the 800-pixel CI screen (704 px tall = 88%).

## Phase 0 verification log (2026-12-20)

- Checkpoint: branch `checkpoint-before-phase0` = commit `a316637` (tags are
  not accepted by this session's Git proxy, so a branch holds it).
- Phase 0 commit: `239042e`. Changed: `README.md`, `docs/ROADMAP.md`,
  `docs/DESIGN.md`, `scripts/record-demo.py`,
  `rootfs/usr/local/share/applications/uxterm.desktop` (new).
- Checks: 56 of 56 passed (55 before, plus validation of the new hide file).
- Fresh ISO build, GitHub run 50571948612: all 5 jobs passed (checks 2 min,
  ISO build 14 min, BIOS boot 10 min, UEFI boot 9 min, demo 11 min).
- ISO download (zip with the ISO and its checksum): 2,060,530,066 bytes, up
  5.6 MB from run 49508349421; the difference is Fedora package updates.
- Booted ISO: desktop after 58 s; idle 913 MiB (Hyprland, software graphics,
  welcome window + terminal, 4 GB virtual PC).
- Launcher entries still visible on the ISO: Foot, kitty, Install Mochi OS,
  Mochi AI, Firefox, and a stray **uuctl** (a developer tool) to hide in
  Phase 1.
- Cleanups done: C4, C6, C7. Deferred with reasons: C1, C2 (Phase 1, need a
  booted test first), C3, C5 (Phase 3, need the new launcher and session menu).

## Phase 1 verification log (2026-12-20)

Gate build: commit `21a658f`, CI run 50608662103. All jobs green: static checks
(81/81), ISO build, BIOS boot, UEFI boot, booted-ISO demo (18/18 scenes).
Earlier Phase 1 runs: 50595849096, 50597686562, 50601247083, 50604824864.

**What Phase 1 added**

| Area | How | Where |
|---|---|---|
| Wi-Fi, Ethernet, tethering | NetworkManager over D-Bus; phone tethering named by driver (rndis_host, cdc_ncm/ether, ipheth); ModemManager + NetworkManager-wwan for modems | `mochi_net.py`, `mochi-net`, Mochi Connections |
| USB Wi-Fi adapters | Research only: in-kernel drivers listed; out-of-tree drivers would use the existing akmods + MOK signing | [NETWORKING.md](NETWORKING.md) |
| Bluetooth | BlueZ over D-Bus, own pairing agent (confirm / PIN / passkey) | `mochi_bt.py`, `mochi-bt` |
| Sound | PipeWire: `pw-dump` for state, `wpctl` for changes | `mochi_sound.py`, `mochi-sound` |
| Portals | Hyprland: hyprland + GTK (unchanged). Safe session: GTK + wlr; Hyprland's portal kept out | `mochi-safe-portals.conf` |
| Clipboard history | cliphist, one `wl-paste --watch` per session, Super + Shift + V | `mochi-clipboard` |
| Screenshots | grim + slurp; Print / Super + Shift + S area, Shift + Print whole screen | `mochi-screenshot` |
| USB drives, phones | udisks2 (polkit), Nautilus, gvfs-mtp (Android), gvfs-afc (iPhone) | kickstart |
| Password prompts (C1) | MATE's polkit agent in both sessions | `mochi-polkit-agent` |
| Terminal (C2) | Ptyxis with the Mochi palette (dconf defaults), foot in safe graphics | dconf, skel |
| AI Boost | Keeps ModemManager running while mobile internet is in use | `mochi-lowram-helper` |
| Quick Share | Research only; nothing installed | [NETWORKING.md](NETWORKING.md) |

**Verified in virtual machines** (QEMU/KVM in CI, plus local containers)

| Check | Result |
|---|---|
| NetworkManager tests (fake NetworkManager on a private bus) | 15/15: list, connect new/known, wrong-password rules, WPA3, enterprise refused, forget, disconnect, tethering names, no adapter, adapter not ready, service missing |
| Bluetooth tests (fake BlueZ) | 10/10: power, discovery, pairing agent (confirm, reject), connect, disconnect, forget, no adapter, service missing |
| Sound tests | 9/9, against a real PipeWire + WirePlumber with pretend devices |
| Screenshot / clipboard / polkit-agent tests | 23/23 including real cliphist, grim and wl-clipboard in a headless labwc |
| Booted ISO: network | `mochi-net`: cable connected with address, "Wi-Fi: no adapter" (VM has none) |
| Booted ISO: Bluetooth | "No Bluetooth adapter found" (VM has none); no switch shown |
| Booted ISO: sound | Emulated Intel HDA card found; volume 40%, mute on/off really applied |
| Booted ISO: USB sticks | FAT32, exFAT and NTFS sticks each mounted, written to and unmounted as the live user |
| Booted ISO: password prompt | Shown in Hyprland and in safe graphics; Esc cancels (pkexec exit 126) |
| Booted ISO: clipboard, screenshot | History kept in both sessions; screenshot saved and copied in both |
| Booted ISO: portals | FileChooser, Screenshot, ScreenCast present in both sessions; no GNOME portal installed |
| Booted ISO: Ptyxis | Opens with Super + Enter, Mochi light palette, 29 MiB |

**Memory and size** (4 GB VM, software rendering)

| | Phase 0 | Phase 1 gate |
|---|---|---|
| Hyprland session, idle | 913 MiB | 779 MiB (Ptyxis 29 MiB instead of kitty's 123 MiB; MATE agent 10 MiB) |
| Safe-graphics session, idle | not measured | 664 MiB |
| Mochi Connections open | – | +4 to +9 MiB used, 44 MiB PSS |
| Files (Nautilus) open | – | +59 MiB used, 45 MiB PSS |
| ISO (CI artifact) | 2,060,530,066 bytes | 2,055,092,626 bytes (−5.4 MB) |
| Boot to desktop | 58 s | 56 s |

**Not verified: needs a real PC** (see [HARDWARE-CHECKLIST.md](HARDWARE-CHECKLIST.md),
"Phase 1"): Wi-Fi connect/disconnect on real radios, USB Wi-Fi dongles,
Android/iPhone tethering, modems, Bluetooth pairing and audio, real speakers and
microphones, screen sharing in a video call, phones in Files, Secure Boot with
an out-of-tree dongle driver. Quick Share is research only.

**Known issues / notes**
- The MATE password dialog uses plain GTK 3 styling, not Mochi's look (Phase 3).
- No automatic opening of USB sticks: they show in Files' sidebar and mount on
  click. An "inserted" notification belongs to the Phase 3 shell.
- Ptyxis needs the software (cairo) renderer on PCs without a 3D driver;
  `mochi-session` now sets it for every GTK 4 app in that case.
- Both terminals (Terminal and Foot) show in the launcher; launcher
  categories come in Phase 2.
- AI Boost pauses avahi (mDNS), which Quick Share-style apps need; to be
  handled when such an app is added (Phase 2). PackageKit vs AI Boost: Phase 2.

## Phase 2 verification log (2026-12-21)

Gate build: commit `d8ccbf0`, CI run 50758485978. All jobs green: static
checks (93/93), ISO build, BIOS boot, UEFI boot, booted-ISO demo (19/19
including the new app check). First Phase 2 run: 50748874673. Details of what
was added: [APPS.md](APPS.md).

**Verified in a virtual machine** (booted ISO, Hyprland, 6 GB RAM, software rendering)

| Check | Result |
|---|---|
| Every launcher entry started with its own command, as the launcher does | 33/33 opened a window (the installer was skipped on purpose) |
| One file of each type opened with its default app (`gio open`, like double-clicking) | 14/14: .csv .docx .xlsx (LibreOffice), .pdf (Papers), .png .jpg (Image Viewer), .webm .mp4 (Showtime), .mp3 .flac .ogg .wav (Rhythmbox), .txt (Text Editor), .zip (Archive Manager); plus a web link (Firefox) and a folder (Files) |
| RPM install from the Fedora repositories | `dnf install cowsay`: Fedora 45 signing key imported and checked, installed in 22 s |
| Flathub | Turned on with Fedora's `fedora-third-party enable` (the same switch as Software's banner); remote has `gpg-verify=true`; 3,598 apps listed |
| Flatpak install from Flathub | `io.mpv.Mpv` + its runtime (1.4 GB) installed and ran. Done into /tmp: the live USB's writable layer is only 1.2 GB |
| GNOME Settings pages | All 5 open as a single page (no GNOME-only sidebar at 520 px) |
| Boxes | `/dev/kvm` usable, `virt-host-validate qemu` passes (nested KVM in CI) |
| Left out on purpose | Java, LibreOffice offline help, Totem, Evince, Cheese, kitty: not installed |

**Memory and size**

| | Phase 1 gate | Phase 2 gate |
|---|---|---|
| Hyprland session, idle | 779 MiB | 844 MiB (+65: new background services that came with the apps, e.g. Online Accounts' goa-daemon 9 MiB, accounts-daemon, systemd-machined for Boxes) |
| Safe-graphics session, idle | 664 MiB | 705 MiB |
| ISO (CI artifact) | 2,055,092,626 bytes | 2,719,916,434 bytes (+665 MB) |

Memory per app when opened (PSS, software rendering): Firefox 410 MiB,
LibreOffice 160–200 MiB, Showtime 120–165 MiB, Calendar 104 MiB, Boxes
101 MiB, Software 88 MiB (its first metadata load also fills ~300–700 MiB of
cache on the live USB), most other apps 20–60 MiB.

**Not verified: needs a real PC**: playing video with real GPU drivers, real
cameras (Snapshot), Boxes running a VM on real hardware, Flatpak installs on an
installed system (more room than the live USB), Online Accounts sign-ins.

**Decisions for the owner**
1. ISO size: 2.72 GB (was 2.06 GB). Biggest parts: LibreOffice (~420 MB
   installed), GNOME Settings with Online Accounts and Evolution Data Server
   (~425 MB, shared with Calendar/Contacts), Boxes with QEMU/libvirt (~430 MB).
2. Video codecs: H.264 MP4 videos show "Missing Plugin" in Showtime (Fedora
   can't ship H.264). Options: Fedora's openh264 (installed from Cisco on first
   need), or RPM Fusion (full codecs, third-party repository).

**Known issues**
- GNOME Settings pages: the Users page shows "Automatic Login" and "Language",
  and Date & Time shows top-bar clock options; under Mochi these don't do
  anything yet (the Phase 3 top bar can read the clock options).
- About This PC says "Fedora Linux 45" with a "Support GNOME" button:
  Mochi branding of the OS name is a later phase.
- Installing Flatpaks on the live USB fails for big runtimes (1.2 GB writable
  layer); fine on an installed system.

## Phase 4 verification log (2026-12-23)

Gate build: commit `10fc5d0`, CI run 51219658045. All five jobs green: static
checks (86), ISO build, BIOS boot, UEFI boot, regression test on the booted ISO.
On the same ISO: scene test 65 of 65 (run 51225059817), installation test 16 of 16
(run 51225055849), film 56 of 56 checks (run 51225052525,
[video/README.md](video/README.md)). ISO SHA-256
`619f1709cbbfac6acd9c6cfdc94b026eae5010e2c709ad2fd34e69cc87bcfdef`.
Before the work: branch `checkpoint-before-phase4`. What each stage changed, its
tests and its problems: [PHASE4-CHECKLIST.md](PHASE4-CHECKLIST.md).

**What Phase 4 added**

| Area | What |
|---|---|
| Looks | Pure Monochrome, Silver, Graphite, Colourful, Custom; light, dark, automatic; accent and glass colour; high contrast. One theme module feeds the shell, Mochi's apps, GTK apps, notifications, lock screen, Hyprland and labwc |
| Glass | Real blur by Hyprland; opacity, blur, corners, edges, shadow for everything or for one part; opacity rises by itself where the wallpaper would make text hard to read |
| Wallpapers | Ten, all drawn for Mochi (`artwork/wallpapers`); own pictures, fill modes, change by time, one per screen, workspace or for the lock screen |
| Top bar, dock | Menus, movable modules; dock that grows under the pointer, any edge, hides, drag to reorder, minimise into it |
| Panels | Launcher, Quick Settings, notifications, calendar, Mochi AI, overview, session menu, shortcuts, screen recording |
| Windows, movement | Tile, float, snap, full screen, minimise; speed, strength and a switch per part |
| Settings | Eight new pages (Appearance, Glass, Wallpaper, Icons, Top bar, Dock, Motion, Accessibility), each with Restore defaults and Undo; 24 pages in all |
| Accessibility | Text size, high contrast, magnifier, pointer size, screen reader (Orca), low-resource mode |
| Branding | Hand logo on the boot splash, installer, welcome guide, lock screen and menus; the system calls itself Mochi OS |

**Part 19 of the owner's prompt.** Tested in virtual PCs (QEMU/KVM on GitHub,
software graphics) with the booted ISO; "film" is the Phase 4 video, which also
checks what it shows. Nothing here has run on a real PC yet, so that column says
NOT TESTED for every row.

| Item | Virtual PC | Real PC | Evidence |
|---|---|---|---|
| Desktop startup | PASS | NOT TESTED | Boot tests with BIOS and UEFI; film "Power on": boot menu, hand splash, desktop with the welcome guide; the installed system starts from its own disk |
| Hyprland default behavior | PASS | NOT TESTED | 15 session-choice tests; Hyprland and the shell come up by themselves with a 3D driver (virtual PCs have none: there Hyprland is asked for in the boot menu line) |
| labwc fallback | PASS | NOT TESTED | Film "Safe graphics": without a graphics card Mochi picks labwc by itself; same bar and dock as solid panels, launcher, minimise, workspaces, Settings |
| Monochrome theme | PASS | NOT TESTED | Default look, Silver and Graphite, each switched and photographed |
| Colourful theme | PASS | NOT TESTED | Film "Looks", scene test, dark style in Quick Settings |
| Custom theme | PASS | NOT TESTED | Film: ready palette, accent and glass colour, icons in the accent colour |
| Wallpaper selection | PASS | NOT TESTED | Film: three wallpapers by mouse in Settings, blur slider, Restore defaults; one workspace with its own wallpaper |
| Wallpaper persistence | PASS | NOT TESTED | Installation test: Eclipse, Graphite and a dock of 64 px are still there after a restart |
| Glass customization | PASS | NOT TESTED | Film: the dock's opacity slider moves the real glass; whole-desktop blur, corners, Restore defaults |
| Top bar functionality | PASS | NOT TESTED | Every menu, calendar, a module dragged from Hidden into the bar, workspaces, status icons against the real services |
| Dock functionality | PASS | NOT TESTED | Grows under the pointer, starts apps, running marks, menus, hides, left edge, minimise and back |
| Launcher functionality | PASS | NOT TESTED | Search, categories, app menu, Enter starts the app; typing works wherever the pointer is |
| Quick Settings | PASS | NOT TESTED | Do Not Disturb, Night Light, Dark style, AI Boost, power mode: each compared with the service itself |
| Notifications | PASS | NOT TESTED | Cards, count on the bell, list, clear all, Do Not Disturb |
| Window management | PASS | NOT TESTED | Tile, float, full screen, minimise, close; a second (virtual) screen gets its own bar and dock |
| Workspace transitions | PASS | NOT TESTED | Slide between workspaces, bar follows, overview with pictures of the windows |
| Animation settings | PASS | NOT TESTED | Half speed doubles Hyprland's own times; one part switched off; Reduce motion stops everything |
| Icon customization | PASS | NOT TESTED | Coloured icons also reach other apps; own symbol for one app; film: monochrome, colour, accent |
| Mochi Settings | PASS | NOT TESTED | 24 pages open and say something; a remote control presses every control (test screen); minimise, maximise, close |
| Existing Mochi AI | PASS | NOT TESTED | Engine start, model download, answer on the PC, Stop, AI Boost, unload; the app |
| Existing system functionality | PASS | NOT TESTED | Regression test on the booted ISO: 26 of 26 scenes, 50 of 50 apps and files, 11 of 11 codecs, password prompts, USB sticks, Flathub and dnf with signature checks, crash recovery, no failed service on the installed system |
| CI | PASS | (not a PC test) | Static checks, ISO build, BIOS boot, UEFI boot, regression test: all green |

**Memory, start-up and size**

| | Phase 3 | Phase 4 |
|---|---|---|
| ISO | 2,475,968,914 bytes | 2,487,212,032 bytes (+0.5%, with ten wallpapers, a font, the screen reader and its voice) |
| Used memory, Hyprland, about 100 s after login, welcome guide open | 945 MiB | 950 MiB |
| Used memory, safe graphics | 747 MiB | 797 MiB (it now has the full Mochi bar, dock and panels) |
| `mochi-shell` alone, at start / after every panel was opened once | 63 / 88 MiB | 60 / 80 MiB |
| Processor at rest (percent of one core) | not measured; the sound watcher never rested | shell 0.03, Hyprland 0.33 |
| Live USB: power on to desktop (virtual PC, three runs each) | 57, 64, 74 s | 61, 66, 74 s |
| Installed system: kernel to login (`systemd-analyze`) | not measured | 6.1 s |

**Found while testing, and fixed**

* **System files belonged to the wrong user.** Since the first ISO, `/`, `/etc`,
  `/usr/bin` and all Mochi files had the number of GitHub's build user (1001) as
  their owner: the build copied the repository with its owners. On an installed PC a
  user with that number could have changed the system, and systemd refused to start
  three services there. The build now makes everything root's and stops if anything
  isn't. **ISOs of Phases 0–3 still have it: don't install those.**
* **The PC never rested** (since Phase 3): asking PipeWire for the sound state counted
  as news from PipeWire, so the shell asked again, six times a second, and redrew the
  bar. At rest it now uses 0.03% of one processor core, and Hyprland 0.3 to 0.4%.
* Clicks on the lower and right edge of every panel went through the glass and closed
  it; half of the "Shut down" button was dead.
* Tooltips took the keyboard on Hyprland: Escape and typing stopped working when the
  pointer rested on something.
* The invisible sheet behind panels never appeared: clicks elsewhere didn't close them.
* The installer opened in a window of 552 × 304.
* Other apps showed minimise and maximise buttons that do nothing on Hyprland; they
  are hidden there (safe graphics has them, and they work).
* Hyprland showed its own donation window at login.
* My own mistake on the way: a first version of the recording light asked systemd
  without end and froze the desktop after minutes. One ISO was built with it (run
  51192734001) before the test in the virtual PC showed it; that run was cancelled and
  its ISO deleted.

**Not tested, or limited**

* **Nothing has run on a real PC yet**: graphics cards (how smooth the blur is, NVIDIA),
  Wi-Fi, Bluetooth, battery, brightness, touchpad, two real monitors, sleep, printers.
* Installation was tested on a BIOS PC with an empty disk. Not tested: installing on
  UEFI, beside Windows, or with encryption.
* The installed system still asks for name and password on a plain text screen, and
  the boot menu is plain text. Proposed for Phase 5.
* The installer's last page still asks for feedback at Fedora's forum.
* Orca speaks and follows the focus; its own keyboard commands need GNOME.
* On Hyprland other apps show only a Close button; minimise with Super + M or the
  Window menu.

## Phase 3 verification log (2026-12-22)

Gate build: commit `12b0116`, CI run 51058955014. All jobs
green: static checks (133), ISO build, BIOS boot, UEFI boot, booted-ISO demo
(24/24 scenes + shell check + app check). Earlier Phase 3 runs: 51038922822
(PipeWire test race, fixed), 51041017632 (compression argument, fixed),
51044993377 (first full booted test).

**What Phase 3 added**

| Area | How |
|---|---|
| Desktop shell | `mochi-shell` (GTK 4 + gtk4-layer-shell, one process, user service with restart): wallpaper + right-click menu, top bar, dock, launcher, Quick Settings, Today (calendar + notification centre), session menu (C5), shortcuts sheet |
| Apps | Mochi Settings (17 sections, real state), Task Manager (replaces GNOME System Monitor), Mochi Commands (command tips + terminal tip), 8-step welcome guide |
| Look | Light / dark / automatic for the shell, GTK apps, notifications and the lock screen; reduced motion for the shell, Hyprland and GTK |
| Input | Keyboard layouts (Alt + Shift), display resolution/refresh/scale with automatic revert |
| Codecs | RPM Fusion (signed): libavcodec-freeworld, GStreamer libav/ugly/bad-freeworld, AMD and Intel VA drivers |
| Size | Normal Java runtime instead of the 750 MB debug build; squashfs xz with 1 MiB blocks (7.8% smaller on a test /usr) |
| Startup apps | XDG autostart now runs in Mochi sessions (only the Geoclue agent at idle) |

**Verified in virtual machines** (QEMU/KVM in CI; headless labwc locally)

| Check | Result |
|---|---|
| Unit tests (`test_shell.py`) | 36/36 |
| Shell on headless labwc (`test_shell_ui.py`) | 38/38, every Settings page, Task Manager tab, Commands topic and welcome step builds |
| Booted ISO: shell running, layers, reserved space | bar 42 px + dock 84 px reserved; D-Bus name owned |
| Booted ISO: every popup | launcher, Quick Settings, Today, session, shortcuts open and close; one at a time |
| Booted ISO: dock | Calculator started from the shell runs in `app-mochi-org.gnome.Calculator-….scope`, dock shows it running and focused, then stopped after closing |
| Booted ISO: workspaces, second monitor | bar follows workspace 3 and back; a second (virtual) monitor gets its own wallpaper, bar and dock; unplugging it leaves one |
| Booted ISO: Quick Settings vs services | Do Not Disturb ↔ mako mode; power mode ↔ power-profiles API; Night Light ↔ hyprsunset running; AI Boost ↔ mochi-lowram; dark ↔ color-scheme, gtk-theme, mako dark; Wi-Fi/Bluetooth/airplane disabled with "No adapter"/"No radios" (VM has none) |
| Booted ISO: notifications | badge counted 3, cleared after opening the centre; grouping and critical card shown |
| Booted ISO: reduced motion, keyboard | Hyprland animations off/on, GTK enable-animations off; layouts us,de applied live and saved |
| Booted ISO: crash and fallback | SIGSEGV → systemd restarted the shell (restarts 1, bar back); shell stopped → Super + Space opened fuzzel |
| Booted ISO: session menu | lock disabled on the live USB (no password); sleep/log out/restart/shut down enabled (logind says yes) |
| Booted ISO: Settings | 17 pages, 0 tracebacks, PSS 45 MiB |
| Booted ISO: Task Manager | 4 tabs, 0 tracebacks, PSS 44–47 MiB; End task closed Calculator in < 5 s; started again; ending PID 1 refused |
| Booted ISO: codecs | GStreamer decoded H.264, HEVC, AV1, MPEG-2, MPEG-4, AAC, MP3, FLAC, Ogg, Opus/WebM, WAV: 11/11; Showtime played H.264, HEVC and AV1 (screenshots) |
| Booted ISO: app check (Phase 2 test again) | 50/50 launcher apps and files open; System Monitor gone, Java debug build gone |
| Terminal tip | shown in the first terminal (screenshot); the scripted fresh-shell check didn't capture it (test method, not the feature) |

**Memory and size**

| | Phase 2 | Phase 3 |
|---|---|---|
| ISO | 2,719,916,434 bytes | 2,470,996,370 bytes (−249 MB, with codecs and the shell added) |
| Hyprland idle, ~100 s after login (welcome open) | 844 MiB | 945 MiB |
| Hyprland idle, 4 GB VM, welcome closed | – | 923 MiB |
| Safe graphics idle | 705 MiB | 747 MiB |
| mochi-shell PSS | – | 57–63 MiB at start, 88 MiB after every popup was opened once |

**Not tested on a real PC yet**

Wi-Fi/Bluetooth tiles and lists with real adapters, battery and brightness
(tested with dbusmock only), Night Light's visible colour change, hardware
video decoding (`vainfo` has no driver in the VM), display changes on real
monitors, keyboard layouts on a real keyboard, sleep from the session menu.

**Known limits**

* The safe-graphics session keeps its minimal desktop (no Mochi shell).
* Notification times are known only for notifications the shell saw arrive;
  "Clear all" hides earlier ones in the centre (mako has no delete).
  Per-app notification settings: Phase 4.
* The dock is bottom-only; pin with right-click (no drag and drop).
* System language: the installer sets it; changing it later is Phase 4.
* Updates, privacy, accessibility, printers, firewall pages: Phase 4.

### Found by the filmed tour (2026-12-22) and fixed

The tour (`scripts/record-tour.py`, run 51077393379) used real key presses and
clicks and found bugs the Phase 3 checks had missed; the gate build has them:

* Esc did not close the launcher (the search entry kept the key).
* "Hide the dock" left the dock on screen, and the dock kept empty space after
  an app closed (GTK windows don't shrink by themselves).
* Apps started through D-Bus sometimes didn't open (short-lived `gio launch`).
* Buttons and switches in apps were blue, not Mochi's purple (the log above
  had claimed purple); the Today clock ignored the 12-hour setting.

Second film (build 51084944980, run 51095117813, virtual PC): 71 of 71 checks
passed, and the five bugs above are gone in the booted system. Looking at the
frames still showed two bugs the checks missed:

* Persian text was empty boxes: the ISO had no fonts for non-Latin scripts and
  no emoji. Added Fedora's default font set (about 9 MB; no Chinese, Japanese or
  Korean, which is 31 MB more). The tour now checks the fonts, not just the layout.
* Mochi AI, Connections and the GNOME Settings pages slid under the top bar on an
  800-pixel-high screen. They now use 80% of the height; the tour checks this.

Third film (build 51105815145, run 51116093078, virtual PC): 72 of 72 checks
passed, and the frames show both fixes working. ISO 2,475,968,914 bytes (5 MB
more, for the fonts). Real hardware is still untested.

Known and left: the lock screen clock is always 24-hour.
