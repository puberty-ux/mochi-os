# Films of Mochi OS

## Repair plan, Phase 2: the glass

| | |
|---|---|
| File | [`mochi-os-repair-phase2_build-482d2ae_2026-12-24_glass.mp4`](mochi-os-repair-phase2_build-482d2ae_2026-12-24_glass.mp4), 1:48, 1280 x 880, 2.4 MB |
| Build | Right halves and single pictures: test ISO `mochi-os-0.5-test2-x86_64.iso`, commit `482d2ae`, run 51508564959, as it is. Left halves: the last test ISO, `0.5-test1`, commit `459735d` |
| Recorded | 2026-12-24. Right: between 05:25 and 05:35 UTC, run 51517292698. Left: between 04:02 and 04:22 UTC, run 51505323028. In full: artifacts `mochi-preview-phase2_glass`, 14 days |
| Machine | Virtual PC (QEMU/KVM), the processor draws. **Not a real PC** |
| How | Real key presses and mouse moves, the same steps in both, cut with `scripts/phase-film.py`. Speed and enlargement are written on the picture |
| Calculated | "Every other panel" shows no screenshots but what comes through the glass: the picture over a page of text minus the picture over an empty page, 12 times stronger. Runs 51512753374 (before) and 51514966487 (after) |
| Not shown | Speed and softness on a GTX 1050 Ti: needs that card |

| Time | Chapter | Shows |
|---|---|---|
| 0:07 | B04 The bright strip | Bar and dock get thinner, down to 15% solid, with a white window between them |
| 0:14 | The same, enlarged | Lens glowed even without any window |
| 0:21 | B05 Seeing through | The Mochi menu over the desktop's icons: as designed, half the opacity, 0% |
| 0:30 | B11, B10 Settings over a page of text | First Frosted, then Lens; then the mouse on the last row |
| 0:39 | B11 Every other panel | Launcher, Quick Settings, power menu |
| 0:47 | B09 The hint and the title | The mouse rests on the bell, then clicks |
| 0:52 | B18 A page opened from the bar | Five times slower: before, another page flashes |
| 0:58 | B09, B10, B17 Enlarged | The hint, the corners of a row, the last page in the list |
| 1:04 | A dock that hides | It comes out over a window; the text behind it is soft |
| 1:08 | The glass follows the wallpaper | Bar and dock fade over together with it |
| 1:11 | The design stays | Five looks, then both styles, before and after |
| 1:25 | What it costs | Pictures a second, before and after |
| 1:34 | Less blur for old NVIDIA cards | What Settings says on such a card |
| 1:40 | Only the real PC can answer | |

## Repair plan, Phase 1: pointer, drawing, fallback

| | |
|---|---|
| File | [`mochi-os-repair-phase1_build-459735d_2026-12-23_pointer-graphics.mp4`](mochi-os-repair-phase1_build-459735d_2026-12-23_pointer-graphics.mp4), 2:31, 1280 x 880, 3.5 MB |
| Build | Test ISO `mochi-os-0.5-test1-x86_64.iso`, commit `459735d`, run 51407768739, as it is. The left halves marked "0.4" are 0.4 (commit `10fc5d0`), from the recordings of Phase 0 |
| Recorded | 2026-12-23, 19:12 to 19:17 UTC, run 51414428569 (both recordings in full: artifacts `mochi-preview-phase1_pointer` and `mochi-preview-phase1_drawing`, 14 days) |
| Machine | Virtual PC (QEMU/KVM) with a virtio graphics card. For the pointer its driver answers "no" to the question about the new display method, as the open NVIDIA driver does. **Not a real PC** |
| How | Real key presses and mouse moves on the booted ISO, cut with `scripts/phase-film.py`. The speed is written on the picture, cuts are named |
| Drawn into the picture | Where the card draws the pointer (left halves), the arrow and the label "pointer chip" come from the virtual card's own log. Everywhere else the arrow is Hyprland's own |
| Done on purpose | One chapter puts the owner's fault into the OpenGL pictures, one lets the desktop crash twice; the film says so |
| Not shown | Whether OpenGL cures the rings and shadows on a GTX 1050 Ti: needs that card |

| Time | Chapter | Shows |
|---|---|---|
| 0:08 | B01 Slow movement over the desktop | 0.4: erased 3.3 times a second. Now: 0 times |
| 0:18 | B01 Right-click without moving the mouse | 0.4: the menu opens, the pointer is gone. Now: it stays |
| 0:23 | B01 Everything a mouse does | Launcher, menu, hint, calendar, dock, workspaces, text mark, another size |
| 0:50 | B01 The setting turned back by hand | The fault is back at once, and gone again with "Automatic" |
| 0:58 | B02, B03 The same rings drawn three ways | A still picture, enlarged |
| 1:06 | Settings, Graphics: the picture test | Who draws what and why, three pictures compared |
| 1:26 | Another way of drawing | "Switch now", without a new login |
| 1:35 | A fault put in on purpose | The test names it, one click takes a way that is right |
| 1:58 | The desktop crashes twice while drawing | It comes back, drawn by the processor, and says so |
| 2:11 | The message stays until you react | Its button opens Settings |
| 2:23 | Only the real PC can answer | |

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
