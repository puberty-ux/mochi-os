# Films of Mochi OS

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
