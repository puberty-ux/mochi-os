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

- [ ] One theme module: five looks, light/dark/automatic, accent, glass tint, high contrast
- [ ] Settings file: new keys, migration from the old ones, validation, Restore defaults
- [ ] One stylesheet for all panels; per-part glass values; text scaling
- [ ] Readability guard: opacity rises when the wallpaper would make text hard to read
- [ ] Mochi's own apps and other GTK apps follow the look
- [ ] Hyprland look values move from each user's file to a system file; blur, corners, gaps follow Settings live
- [ ] Geist font shipped
- [ ] Icon glyphs and the hand logo shipped as real icons

## 3. Wallpapers

- [ ] Ten wallpapers, sources and licences on record
- [ ] Fill, fit, stretch, crop with position, blur, dim
- [ ] Your own pictures; full-screen preview
- [ ] Changes by itself: daily or at set times
- [ ] One per screen, one per workspace, its own for the lock screen
- [ ] Kept after a restart

## 4. Top bar

- [ ] Logo menu, app menu, Window, Go and Help, all with real actions
- [ ] Workspaces as numbers, dots or names
- [ ] Modules can be moved, hidden and reordered
- [ ] Clock and date formats
- [ ] Every status icon shows the real service

## 5. Dock

- [ ] Glass, tiles, running marks, launcher and Trash
- [ ] Magnifies under the pointer
- [ ] Bottom, left or right; size; spacing; hide by itself; every screen
- [ ] Drag to reorder, pin, unpin; menus
- [ ] Minimise and restore

## 6. Launcher, Quick Settings, notifications, calendar

- [ ] Launcher: favourites, categories, recent, apps + files + settings search, user and power
- [ ] Quick Settings: every tile from Phase 3 plus VPN where there is one
- [ ] Notifications: grouping, per-app switches, Do Not Disturb, clear all, same look
- [ ] Calendar and clock panel

## 7. Windows, workspaces, movement

- [ ] Window menu actions, snapping, full screen, minimise
- [ ] Overview with still pictures
- [ ] Movement table from the design; speed, strength, per-part switches, reduce motion
- [ ] Lock screen
- [ ] Safe session (labwc): the same bar and dock as solid panels

## 8. Mochi Settings

- [ ] Appearance, Glass, Wallpaper, Icons, Top bar, Dock, Motion, Accessibility
- [ ] Every earlier page still there
- [ ] Restore defaults on each new page
- [ ] Text size, high contrast, pointer size, magnifier, screen reader, low-resource mode

## 9. Tools, AI and branding

- [ ] Desktop icons, system monitor widget, weather only if it works
- [ ] Screen recording
- [ ] Mochi AI quick panel with engine and AI Boost state
- [ ] Boot splash, installer, welcome guide and lock screen carry the hand logo

## 10. Gate

- [ ] Part 19 table: PASS, FAIL, BLOCKED or NOT TESTED for every item
- [ ] Memory, start-up time and ISO size compared with Phase 3
- [ ] Phase 4 video, recorded from the running desktop
- [ ] Report to the owner, wait for approval

## Log

| Date | Stage | Commit | Files | Dependencies | Tests | Problems |
|---|---|---|---|---|---|---|
| 2026-12-22 | 1 | (this one) | `docs/` | none | none needed | none |
