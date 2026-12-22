# Phase 4 audit (2026-12-22)

Read before the Mochi Glass design was drawn. No desktop code was changed.
State audited: `main` at `c6224b5`. Checkpoint branch: `checkpoint-before-phase4`.

## How Mochi is built today

| Layer | What | Language |
|---|---|---|
| Base | Fedora 45, kernel 7.x, `kickstart/mochi-live.ks` → live ISO with Anaconda | kickstart, bash |
| Compositor | Hyprland 0.57.2 (default), labwc (safe graphics), chosen by `mochi-session` | Lua, XML, bash |
| Desktop | `mochi-shell`: one process draws wallpaper, bar, dock, launcher, Quick Settings, Today, session menu, shortcuts | Python, GTK 4, gtk4-layer-shell |
| Apps | Settings, Task Manager, Commands, Connections, Mochi AI, Welcome | Python, GTK 4, libadwaita |
| Services | NetworkManager, BlueZ, PipeWire, UPower, power profiles, logind, polkit, mako, hyprlock, hyprsunset, cliphist | Fedora's own |
| AI | Ollama + `mochi-ai`, AI Boost (`mochi-lowram`), drivers (`mochi-drivers`) | Python, bash |
| Settings store | `~/.config/mochi/shell.json`, `monitors.lua`, `input.lua`, gsettings | JSON, Lua |
| CI | static checks → ISO → BIOS + UEFI boot tests; separate filmed tour | GitHub Actions |

## What works (evidence)

* 133 static, unit and headless checks; 72 of 72 checks in the filmed tour of
  build 51105815145 (virtual PC). BIOS and UEFI boot tests pass.
* Not tested on a real PC: Wi-Fi, Bluetooth, webcam, battery, suspend, real
  graphics cards, sound from speakers, installation to a real disk.

## What Phase 4 can reuse

| Existing part | Reuse |
|---|---|
| `style.py`: one stylesheet made from tokens | Becomes the glass theme engine; tokens grow, call sites stay |
| `mochi_prefs.py`: validated JSON + file watcher | Theme, glass, dock, bar and motion settings; changes already apply live |
| `services.py`, `mochi_net`, `mochi_bt`, `mochi_sound`, `mochi_power`, `mochi_notify` | Unchanged: every new panel shows the same real state |
| `mochi_hypr.py` (IPC) | Workspaces, window menu, overview, minimise |
| `desktop.py` | Base of the wallpaper engine |
| Settings: 17 pages | All kept; Appearance and Dock split into Appearance, Glass, Wallpaper, Icons, Top bar, Dock, Motion, Accessibility |
| `record-tour.py` | Films Phase 4 with the same checks |

## Missing for the new design

Theme presets and custom colours; wallpaper gallery, fit, blur, dim, rotation,
per-workspace and lock-screen pictures; glass sliders; bar module order; dock
position, spacing and real magnification; icon tiles; workspace overview;
minimise; high contrast, magnifier, bigger pointer, screen reader; VPN tile;
screen recording; desktop icons and widgets.

## Problems found during the audit

1. The stylesheet asks for the font Nunito, but the ISO never shipped it, so
   the whole desktop has been showing Noto Sans.
2. The lock screen clock is always 24-hour.
3. `gaps_out = 16` and other look values are written in `hyprland.lua`, which
   is copied to each user. Updates can't reach users who already have a copy.
   Phase 4 needs a system file for the look and a small user file for changes.
4. The installer and boot splash still say Fedora.

## Limits checked against the Hyprland manual and our version

* Blur strength is one value for the whole screen; layers can only turn blur on
  or off (`layer_rule` has `blur`, `ignore_alpha`, `xray`, `animation`).
* 0.57 has blur variants. `acrylic` ("similar to liquid glass") with
  refraction, edge width and clarity is accepted by our 0.57.2
  (`--verify-config`). It has not been seen running: no graphics card here.
* There is no minimise. The manual's way is a special workspace.
* Global menus (File, Edit, View) are not available for most apps on Wayland.
* `grim -T` can capture one window, enough for still previews in an overview.

## Risks

| Risk | Plan |
|---|---|
| Blur is slow on old or missing graphics cards | Low-resource mode, automatic solid panels in safe graphics, measured on real hardware |
| Text unreadable on bright or busy wallpapers | Opacity floor calculated from the wallpaper behind each panel (4.5:1) |
| One Python process grows (57 to 88 MiB today) | Memory measured after every step; thumbnails cached at small size |
| Updates break people's own config | Versioned theme file, migration from today's `shell.json`, Restore Defaults |
| Old Mochi Hills look lost | Kept as wallpapers and as a preset |
| Phase 4 now replaces the earlier "OS essentials" phase | Firewall, updates, firmware, backups, printers and languages have no phase in the new plan: owner to decide |

## Dependencies the design would add

`vercel-geist-vf-fonts` (160 KB, free licence, in Fedora) and Mochi's own icon
symbols (from Phosphor Icons, MIT licence, about 30 KB). New wallpapers: about
5 MB. Nothing else; no second toolkit and no GNOME Shell.
