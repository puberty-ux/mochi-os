# Phase 4 checklist: building Mochi Glass

Design: [DESIGN.md](DESIGN.md). Checkpoint before the work: branch
`checkpoint-before-phase4`. Work happens on branch `phase4`; `main` gets it when
a stage is worth an ISO.

A box is ticked when the thing works **and** a test or a look at the running
desktop shows it. "Unit" means `tests/test_*.py`; "screen" means the real shell
on a test screen; "VM" means the booted system in a virtual PC. Real hardware is
always listed apart.

## 1. Design on record

- [x] Approved design, pictures and prototype saved in `docs/design`
- [x] Official specification (`docs/DESIGN.md`)
- [x] This checklist, roadmap updated, git checkpoint

## 2. Glass foundation and themes

- [x] One theme module: five looks, light/dark/automatic, accent, glass tint, high contrast (unit, screen, VM)
- [x] Settings file: new keys, migration from the old ones, validation, Restore defaults (unit, screen, VM)
- [x] One stylesheet for all panels; per-part glass values; text scaling (unit, screen, VM)
- [x] Readability guard: opacity rises when the wallpaper would make text hard to read (unit: every look on every wallpaper)
- [x] Mochi's own apps and other GTK apps follow the look (screen, VM)
- [x] Hyprland look values move from each user's file to a system file; blur, corners, gaps follow Settings live (VM)
- [x] Geist font shipped (VM)
- [x] Icon glyphs and the hand logo shipped as real icons (unit, screen, VM)

## 3. Wallpapers

- [x] Ten wallpapers, sources and licences on record (all drawn for Mochi, `artwork/wallpapers`)
- [x] Fill, fit, stretch, crop with position, blur, dim (unit, screen)
- [x] Your own pictures; full-screen preview (screen)
- [x] Changes by itself: daily or at set times (unit with a pretend clock)
- [x] One per screen, one per workspace, its own for the lock screen (unit, screen; two real monitors not tested)
- [x] Kept after a restart (VM, installed system)

## 4. Top bar

- [x] Logo menu, app menu, Window, Go and Help, all with real actions (screen, VM)
- [x] Workspaces as numbers, dots or names (screen, VM)
- [x] Modules can be moved, hidden and reordered (screen, VM)
- [x] Clock and date formats (unit, screen)
- [x] Every status icon shows the real service (screen with pretend services, VM)

## 5. Dock

- [x] Glass, tiles, running marks, launcher and Trash (screen, VM)
- [x] Magnifies under the pointer (VM)
- [x] Bottom, left or right; size; spacing; hide by itself; every screen (screen, VM)
- [x] Drag to reorder, pin, unpin; menus (screen; menus also VM)
- [x] Minimise and restore (screen, VM)

## 6. Launcher, Quick Settings, notifications, calendar

- [x] Launcher: favourites, categories, recent, apps + files + settings search, user and power (screen, VM)
- [x] Quick Settings: every tile from Phase 3 plus VPN where there is one (screen with pretend services, VM)
- [x] Notifications: grouping, per-app switches, Do Not Disturb, clear all, same look (screen, VM)
- [x] Calendar and clock panel (unit, screen, VM)

## 7. Windows, workspaces, movement

- [x] Window menu actions, snapping, full screen, minimise (screen, VM)
- [x] Overview with still pictures (screen, VM)
- [x] Movement table from the design; speed, strength, per-part switches, reduce motion (unit, VM)
- [x] Lock screen: wrong password refused, right one unlocks (VM)
- [x] Safe session (labwc): the same bar and dock as solid panels (screen, VM)

## 8. Mochi Settings

- [x] Appearance, Glass, Wallpaper, Icons, Top bar, Dock, Motion, Accessibility (screen: every control pressed; VM)
- [x] Every earlier page still there (24 pages, VM)
- [x] Restore defaults on each new page, with Undo (screen, VM)
- [x] Text size, high contrast, pointer size, magnifier, screen reader, low-resource mode (screen, VM; the screen reader runs without errors there, nobody has listened to it yet)

## 9. Tools, AI and branding

- [x] Desktop icons, system monitor widget, weather only if it works (screen, VM: a city's weather came from the network)
- [x] Screen recording (VM: the file is a video of the whole screen; the red light starts and stops with it)
- [x] Mochi AI quick panel with engine and AI Boost state (VM, with a real model)
- [x] Boot splash, installer, welcome guide and lock screen carry the hand logo (VM)

## 10. Gate

- [x] Part 19 table: PASS, FAIL, BLOCKED or NOT TESTED for every item ([ROADMAP.md](ROADMAP.md), Phase 4 log)
- [x] Memory, start-up time and ISO size compared with Phase 3 (same place)
- [x] Phase 4 video, recorded from the running desktop ([video/README.md](video/README.md))
- [ ] Report to the owner, wait for approval

## Log

What changed in each stage, its tests and its problems. "Unit" is
`tests/test_look.py` + `tests/test_shell.py`, "screen" `tests/test_shell_ui.py`.

| Stage | Commit | Main files | Dependencies added | Tests | Problems found, and what became of them |
|---|---|---|---|---|---|
| 1 Design on record | `f213ffd` | `docs/` | none | none needed | none |
| Tool: preview on real Hyprland | `ea2977c` | `scripts/preview-vm.py`, `tests/vm`, `preview.yml` | none | 29 checks in a virtual PC | Hyprland blurs only where GTK asks: Phase 3's "frosted" panels had no real blur. Fixed in the next stage |
| 2–7 Glass, themes, wallpapers, bar, dock, launcher, panels, windows | `60142bf` | `mochi_theme`, `mochi_look`, `mochi_prefs`, `mochi_wallpaper`, `mochi_icons`, `mochi_tiles`, `mochishell/*`, `hypr/mochi.lua`, `labwc/*` | `vercel-geist-vf-fonts`, `python3-pywayland`, `swaylock` | unit 57 + 36, screen, Hyprland's own check of every look | Phase 3 asked for a font it never shipped. Fixed |
| 8 Settings, accessibility | `3dd6d69` | `mochisettings/*`, `mochi_ui`, `mochi-screen-reader` | `orca` | screen: a remote control presses every control; VM 29 passed, 1 failed | "Restore defaults" missed icons and opacities; hidden modules landed in the wrong place. Fixed. Escape in the launcher failed in the VM: see below |
| 9 Welcome, other apps, icon files | `f3aad16` | `mochi-welcome`, `mochi-taskmanager`, `mochi-commands`, `mochi-connections`, `mochi-ai-panel`, icon themes | none | screen, VM 38 passed, 1 failed | Overview pictures too big on small screens; dock menus vanished on Hyprland. Fixed in `db30044` |
| 9 Boot splash, installer, name | `2036ca2` | `plymouth/themes/mochi`, `cockpit/branding`, `mochi-identity` | `wf-recorder`, `generic-logos` (for `fedora-logos`), Plymouth packages named | real Plymouth on a test screen | An old test expected the old lock file. Updated |
| Panels on Hyprland | `860d44b` | `mochi_hover`, `common.py` | none | whole suite passed; VM 48 passed, 2 failed | Tooltips took the keyboard (Escape and typing lost); the sheet behind panels never appeared, so clicks elsewhere did nothing and 20 messages a second went back and forth; the installer opened at 552 × 304. Fixed |
| Launcher menu, title bars | `bf38587` | `launcher.py`, `mochi_prefs`, `branding.css` | none | unit, screen | After an app's menu typing was lost; other apps showed buttons that do nothing on Hyprland. Fixed |
| Click areas, dock, installer test | `97adedb` | `common.py`, `dock.py`, `scripts/install-test.py` | none | unit, screen | Found by the film rehearsal: buttons that appear after a panel opened ("Start the engine", "Shut down") let the click through. Fixed |
| Installation test | `0c716a6` | `scripts/install-test.py`, docs | none | VM: 11 passed, 3 failed | On the installed system three services failed and the welcome guide came back; the lost settings were the test's own mistake |
| Owners, rest, edges of panels | `db838ae` | `kickstart/mochi-live.ks`, `mochi_sound.py`, `common.py`, `mochi.lua`, `mochi-welcome` | none | unit, screen; VM: desktop frozen after minutes | System files belonged to the build PC's user 1001 in every ISO so far; the sound state was looked up six times a second since Phase 3; the lower and right edge of panels let clicks through. Fixed. New and worse: the watcher for the recording light asked systemd without end |
| Recorder | `e7ec415` | `mochi-record`, `app.py` | none | whole suite passed; VM 56 passed, 1 failed (the test's mistake); film 1 failed (it read another start's answers) | The recorder tells the desktop itself; nothing listens to systemd |
| Mochi AI: Stop | `86ab35c` | `mochi_ai.py`, `assistant.py`, `mochi-ai-panel`, `quick.py` | none | unit (AI 32), screen, whole suite passed | Seen in the film: a small model talked for three minutes and could not be stopped |
| Gate build | `10fc5d0` | none (tests and docs) | none | whole suite, both boot tests, regression test 26 of 26 scenes and 50 of 50 apps and files, scene 65 of 65, installation 16 of 16, film 56 of 56 | No failed check left. Open points are in the Phase 4 log |
