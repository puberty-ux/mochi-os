# Films of Mochi OS

## Repair plan, Phase 0: the bugs

| | |
|---|---|
| File | [`mochi-os-repair-phase0_build-10fc5d0_2026-12-23_bugs.mp4`](mochi-os-repair-phase0_build-10fc5d0_2026-12-23_bugs.mp4), 2:31, 1280 x 880, 3.5 MB |
| Build | Mochi OS 0.4, commit `10fc5d0`, the ISO as people download it. **Nothing is fixed in it** |
| Recorded | 2026-12-23, runs 51355259542 and 51360687916 |
| Machine | Virtual PC (QEMU/KVM). For the pointer it has a graphics card with a pointer chip (virtio) and uses the old display path. **Not a real PC** |
| How | Real key presses and mouse moves on the booted ISO, cut with `scripts/phase-film.py`. The speed is written on the picture |
| Drawn into the picture | In the two pointer chapters the arrow and the label "pointer chip" come from the virtual card's own log, because a screenshot can't contain a pointer drawn by the card |
| Not shown | B02, B03 (rings, shadows), B06 (speed) and B16 (Night Light) need the real graphics card |

| Time | Chapter | Shows |
|---|---|---|
| 0:07 | B01 The pointer disappears | A menu opens without moving the mouse: erased. The mouse moves: back |
| 0:22 | B01 The pointer flickers | Slow movement while something small keeps changing: erased 3.3 times a second, gone 94% of the time |
| 0:34 | B01 The planned fix, tried out | One Hyprland setting at start-up: the pointer stays |
| 0:58 | B04 Bright strip at the bottom of the bar | Five opacities, then enlarged |
| 1:14 | B05 Desktop icons show through the menu | Glass opacity 0, -30, -60, -100 |
| 1:28 | B11 Sharp text behind Settings | Frosted, then Lens |
| 1:41 | B09, B12, B18 The sound page of the bar | Slow motion: a piece of Quick Settings flashes first, the hint covers the title, no volume slider, squashed letters on the way back |
| 1:53 | B13 Bluetooth from the bar | Searching opens another window |
| 1:57 | B07 Minimise as it is today | No genie |
| 2:05 | B08 Bringing a window back | From workspace 1 it comes back on 2 |
| 2:16 | B10, B15 | Square corners; Music stays white |
| 2:23 | Only the real PC can answer | |

## Phase 4: the glass desktop

| | |
|---|---|
| File | [`mochi-os-0.4-phase4.mp4`](mochi-os-0.4-phase4.mp4), 8:30, 1280 x 880, 8.4 MB (a smaller copy of `mochi-tour.mp4` from run 51225052525, 18 MB) |
| Build | Mochi OS 0.4, commit `10fc5d0`, CI run 51219658045, `mochi-os-0.4-x86_64.iso` with SHA-256 `619f1709cbbfac6acd9c6cfdc94b026eae5010e2c709ad2fd34e69cc87bcfdef` |
| Recorded | 2026-12-23, 02:39 UTC |
| Desktop | Hyprland 0.57.2 with the Mochi shell; the last chapter labwc (safe graphics) |
| Machine | Virtual PC (QEMU/KVM), no graphics card, 1280 x 800, 6 GB memory. **Not a real PC** |
| How | `scripts/record-tour.py`: real key presses and mouse moves on the booted ISO, screen pictures 12 times a second. After each action the script asks the system whether it really happened: 56 of 56 checks passed |
| Speed | Written on the picture. A virtual PC without a graphics card draws slowly, so movement was filmed slowed down and is shown at its normal speed; chapters that mostly wait are shown 2, 3 or 8 times faster; empty screens during start-up are shortened (it took 95 seconds there) |
| Known issues in the film | No failed check. Seen by eye: single torn frames (the pictures aren't in step with the screen), and at the first start the welcome guide appears a moment before the wallpaper |

| Time | Chapter | Shows |
|---|---|---|
| 0:00 | Power on | Boot menu, hand splash, desktop start |
| 0:15 | Welcome guide | Eight steps; a look changes the whole desktop |
| 0:45 | The desktop | Main appearance: Pure Monochrome on First Light |
| 0:52 | Top bar | Menus, calendar |
| 1:24 | Dock | Icons grow under the pointer, open an app, menu |
| 1:56 | Dock that hides | Slides away and back |
| 2:02 | Launcher | Categories, search, Enter starts an app |
| 2:20 | Quick Settings | Opens from the bar |
| 2:35 | Quick Settings at work | Do Not Disturb, Night Light, Dark style, AI Boost, checked in the system |
| 3:14 | Notifications | Cards, count, list |
| 3:24 | Windows | Tile, float, full screen, minimise and back |
| 3:37 | Workspaces and overview | Slide between workspaces, overview |
| 3:44 | Looks | Monochrome, silver, graphite, colourful, custom |
| 4:20 | Wallpapers | Switching, blur, Restore defaults |
| 4:49 | Glass | Opacity, blur, corners |
| 5:25 | Top bar and dock, your way | Drag a module in, dock size and place |
| 5:59 | Every Settings page | 24 pages |
| 6:25 | Accessibility | Bigger text, high contrast, magnifier |
| 6:46 | Mochi AI, quick panel | The engine starts, a model on this PC answers |
| 7:05 | Mochi AI, the app | Memory, AI Boost, drivers, models |
| 7:14 | More Mochi apps | Task Manager, Commands, Connections |
| 7:28 | Lock screen | A wrong password is refused, the right one unlocks |
| 7:35 | Shut down | Session menu, question, power off |
| 8:01 | Safe graphics | The same desktop without a graphics card |
