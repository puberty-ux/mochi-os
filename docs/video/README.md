# Films of Mochi OS

## Mochi OS 0.5: a tour of the release

| | |
|---|---|
| File | [`mochi-os-0.5_build-04542b3_2026-12-30_tour.mp4`](mochi-os-0.5_build-04542b3_2026-12-30_tour.mp4), 5:08, 1280 x 880, 8.2 MB (a smaller copy of `mochi-tour.mp4` from run 52736193554, 13.8 MB) |
| Build | `mochi-os-0.5-x86_64.iso`, commit `04542b3`, run 52728416761, SHA-256 `6fcea4cec89f94094645637d0f9c64b7817e72ceb6e7deb5225a51d67c3ca7a2`: the ISO that is published, as it is |
| Recorded | 2026-12-30, 11:23 UTC, run 52736193554 |
| Machine | Virtual PC (QEMU/KVM), no graphics card, 1280 x 800. **Not a real PC** |
| How | `scripts/record-tour.py`: real key presses and mouse moves on the ISO. After each action the script asks the system whether it really happened: 58 of 58 checks passed |
| Speed | Written on the picture. A virtual PC without a graphics card draws slowly, so movement was filmed slowed down and is shown at its normal speed; chapters that mostly wait are shown faster |

| Time | Chapter | Shows |
|---|---|---|
| 0:00 | Power on | Boot menu, the hand, the desktop's start |
| 0:12 | Welcome guide | Ten short steps; the look changes the desktop at once |
| 0:30 | The desktop | Pure Monochrome on First Light |
| 0:34 | Top bar | Mochi menu, app, Window, Go and Help menus, calendar |
| 0:49 | Dock | Icons grow under the pointer; one click opens Files, right-click for more |
| 1:00 | Dock that hides | It slides away, and back when the pointer touches the edge |
| 1:05 | Launcher | Super + Space: favourites, categories, search; Enter starts Calculator |
| 1:14 | Quick Settings | Opens from the top bar |
| 1:21 | Quick Settings at work | Do Not Disturb, Night Light, Dark style, AI Boost: each one checked in the system |
| 1:42 | Notifications | Cards slide in; Super + N shows the list |
| 1:49 | Windows | Tile, float, full screen, minimise into the dock and back |
| 2:00 | Workspaces and overview | Super + 1, 2 slides; Super + Tab shows everything |
| 2:08 | Looks | Settings, Appearance: monochrome, silver, graphite, colourful, your own |
| 2:29 | Wallpapers | Ten of them, or your own pictures |
| 2:46 | Glass | Opacity, blur and corners, for everything or for one part |
| 3:04 | Top bar and dock, your way | Drag modules in; dock size and place |
| 3:24 | Every Settings page | Network, sound, display, power, users and the rest |
| 3:44 | Accessibility | Bigger text, high contrast, magnifier |
| 3:59 | Mochi AI, quick panel | Super + A: the engine starts, the answer is made on this PC |
| 4:03 | Mochi AI, the app | Memory, AI Boost, drivers, models, chat |
| 4:10 | More Mochi apps | Task Manager, Commands, Connections |
| 4:21 | Lock screen | A wrong password is refused, the right one unlocks |
| 4:28 | Shut down | Session menu, confirm, power off |
| 4:39 | Safe graphics | The lighter session for a PC without a graphics driver: same bar and dock, no blur |

## Repair plan, Phase 8: updates for Mochi itself, and the release

| | |
|---|---|
| File | [`mochi-os-repair-phase8_build-04542b3_2026-12-30_updates-recovery-release.mp4`](mochi-os-repair-phase8_build-04542b3_2026-12-30_updates-recovery-release.mp4), 1:49, 1280 x 880, 1.7 MB |
| Build | `mochi-os-0.5-x86_64.iso`, commit `04542b3`, run 52728416761, SHA-256 `6fcea4cec89f94094645637d0f9c64b7817e72ceb6e7deb5225a51d67c3ca7a2`: the ISO that is published, as it is |
| Recorded | 2026-12-30, run 52736133631. In full: artifacts `mochi-preview-phase8_update` and `mochi-preview-phase8_recovery` of this run, 5 days |
| Machine | Virtual PC (QEMU/KVM), the processor draws. **Not a real PC.** Mochi was installed on its disk first. Pretended: the new version (0.5.1), its source (a small server beside the PC), its key, and that a day had passed. Real: the package, dnf, the signature that is refused, the desktops that were deleted, the restarts |
| How | Real clicks and key presses, cut with `scripts/phase-film.py`. The speed is written on the picture; what was cut out is said there, too |
| Not shown | An update from the real source at GitHub: there was no version newer than 0.5 yet |

| Time | Chapter | Shows |
|---|---|---|
| 0:09 | Once a day Mochi looks for a new version of itself | One message for each version, and no second one |
| 0:11 | A click on the message opens Settings | What is new, and a button. In the first build of 0.5 this click opened nothing |
| 0:16 | Install it: a few megabytes, no password | Nothing is cut. At the end bar, dock and wallpaper start anew by themselves, windows stay open |
| 0:30 | The new version runs | Your settings and files are as they were. The state before it is remembered |
| 0:35 | Somebody else's package lies in the update source | Mochi takes only what is signed with its own key |
| 0:42 | The recovery guide, word by word: a black screen | The key E in the boot menu, a word at the end of the line, F10 |
| 0:47 | The safe session, this one time | Drawn by the processor, without a graphics driver |
| 0:52 | An accident: no desktop comes any more | Hyprland and labwc were both deleted for this test. The screen says what helps |
| 0:57 | Going back without a desktop | Ctrl + Alt + F3, the name, the password, and three lines. (A pause of the test is cut out) |
| 1:06 | After the restart everything is as it was before | The person's own files were never touched |
| 1:11 | And if all else fails: the files, with the USB stick | The PC was started from the stick. Its own disk is in Files; what is in "home" can be copied |
| 1:28 | 0.4 against 0.5 | The same virtual PC without a graphics card, pictures a second: the mouse along the dock: 41 before, 75 now from one workspace to another: 47 before, 75 now the launcher: 37 before, 52 now The desktop's memory after a long day: 246 MiB before, 80 now |

## Repair plan, Phase 7: everything tested again

| | |
|---|---|
| File | [`mochi-os-repair-phase7_build-85a7856_2026-12-28_restarts-sleep-crashes-windows-apps.mp4`](mochi-os-repair-phase7_build-85a7856_2026-12-28_restarts-sleep-crashes-windows-apps.mp4), 4:19, 1280 x 880, 9.5 MB |
| Build | "Now": test ISO `mochi-os-0.5-test8-x86_64.iso`, commit `85a7856`, run 52276653466, as it is. "Before": `mochi-os-0.5-test7-x86_64.iso`, commit `d9b46c5`, run 52135698548, as it is |
| Recorded | 2026-12-28, run 52284212258; before: runs 52267975414 and 52280481478. In full: artifacts `mochi-preview-phase7_*` of these runs, 5 days |
| Machine | Virtual PC (QEMU/KVM), the processor draws. **Not a real PC.** Pretended: the lid of the laptop, and Windows (its partitions, its boot loader's files and somebody's photos, no Windows). Real: the PC sleeps (S3), the crashes, the installer, the partitions that are made smaller, the restarts |
| How | Real clicks, mouse moves and key presses, cut with `scripts/phase-film.py`. The speed is written on the picture |
| Not shown | Sleeping and waking up with a real graphics card, a real Windows starting from Mochi's boot menu: that needs the real PC |

| Time | Chapter | Shows |
|---|---|---|
| 0:09 | Sleeping: the desktop lay open afterwards | Before, 0.5-test7. Nobody is asked for a password |
| 0:31 | Now the PC waits until it is locked | Now, 0.5-test8. Then the password, and all is as before |
| 0:57 | Nobody is there: the screen goes off, and it is locked | New, and off until you choose it. The password brings the desktop back |
| 1:04 | One missing bracket in your own hyprland.lua | Before, 0.5-test7. After the next login there is no desktop |
| 1:15 | Now there is one, and it says which line it is | Now, 0.5-test8. Mochi started without the file, and a button opens it |
| 1:23 | Hyprland crashes: its emergency setup comes | Before, 0.5-test7. None of Mochi's shortcuts work there |
| 1:33 | Now it is Mochi again after a moment | Now, 0.5-test8. And it says what happened. (The terminal at the end belongs to the test) |
| 1:47 | The lock screen crashes: nobody gets in any more | Before, 0.5-test7. What to do is written there, for people who know what a tty is |
| 1:58 | Now it is there again, and still wants the password | Now, 0.5-test8. Killed twice |
| 2:08 | The disk gets full: now somebody says it | While something can still be done. The button leads to where the room has gone |
| 2:13 | Task Manager under a mouse that lies still | Left the scroll bar comes and goes for ever, and the desktop is drawn for it. Right only the numbers change |
| 2:22 | The graphics card at rest | Pictures that are drawn in a second while nothing moves, counted by the kernel: The mouse lies on the dock's lower edge: 75 before, 0 now. Task Manager: 1.2 now, 7 to 10 before.   Mochi AI: 0.2 now, 11 before. The other windows, all panels, all kinds of glass: 0 to 0.2. |
| 2:31 | 72 settings on 16 pages, then a restart | The first five pages |
| 2:48 | The same desktop comes back | Every setting is asked back from the system itself: Hyprland, NetworkManager, BlueZ, PipeWire |
| 3:01 | One disk, and Windows has all of it | The installer keeps Windows, and asks how much smaller it may become |
| 3:16 | Before anything is written, it says what will happen | And it wants a tick for it. Every file of Windows was the same afterwards, byte by byte |
| 3:22 | Both can be started | Windows itself is pretended: its partitions, its boot loader's files, somebody's photos |
| 3:31 | Its files, with a click | The password is asked for once |
| 3:41 | Word, Excel, PowerPoint, OpenDocument, PDF | Each opened as Files does it; one is changed, saved, and is still a Word file |
| 3:58 | A downloaded app opens in Software, which installs it | It opened as an archive before |

## Repair plan, Phase 6, second half: Mochi Share, Windows programs, NVIDIA's driver, first start, a phone on a cable, earlier states

| | |
|---|---|
| File | [`mochi-os-repair-phase6b_build-d9b46c5_2026-12-27_share-windows-nvidia-first-start-earlier.mp4`](mochi-os-repair-phase6b_build-d9b46c5_2026-12-27_share-windows-nvidia-first-start-earlier.mp4), 4:46, 1280 x 880, 7.5 MB |
| Build | Test ISO `mochi-os-0.5-test7-x86_64.iso`, commit `d9b46c5`, run 52135698548, as it is |
| Recorded | 2026-12-27, run 52140478872. In full: artifacts `mochi-preview-phase6_share`, `_windows`, `_nvidia`, `_first`, `_phone` and `_earlier` of this run, 5 days |
| Machine | Virtual PC (QEMU/KVM), the processor draws. **Not a real PC.** Pretended: the graphics card, the Wi-Fi's air, the Bluetooth phone, the phone on the cable. The phones beside the PC are a Chrome that behaves like a Galaxy and one like an iPhone. Real: the network Mochi makes, BlueZ, NetworkManager, Wine and the Windows programs, NVIDIA's driver being built, the installed system and its restarts |
| How | Real clicks, mouse moves and key presses, cut with `scripts/phase-film.py`. The speed is written on the picture; where the waiting was cut out, it says so |
| Not shown | NVIDIA's driver drawing a picture, a camera in front of the screen, a real iPhone or Galaxy: that needs the real PC |

| Time | Chapter | Shows |
|---|---|---|
| 0:09 | Mochi Share: files for the others | Real speed. Chosen in the usual window, or dropped there |
| 0:18 | A phone scans the code: its normal browser, no app | Real speed. Right: that phone, a Chrome that behaves like a Galaxy |
| 0:25 | The phone sends two files and a link | Real speed. They land in Downloads, in Mochi Share |
| 0:29 | A text for the others | Real speed |
| 0:35 | A common table: an iPhone gets what the Galaxy has sent | Real speed |
| 0:41 | No Wi-Fi around? The PC makes a network | Real speed. The first code joins it, the second opens the page |
| 0:50 | Afterwards the PC is back in its Wi-Fi by itself | Real speed |
| 0:55 | Bluetooth: the two pair once, then the PC asks | Real speed. Both show the same code. Nothing is taken without a yes |
| 1:11 | Looking around, and sending to somebody new | Twice as fast |
| 1:19 | A double click on a Windows program | Real speed. What it is, and what Linux has instead |
| 1:28 | Windows App Support, for whoever wants it | First the real size, then the password. The waiting is shortened |
| 1:42 | And the program runs | Twice as fast |
| 1:49 | 7-Zip's own installer for Windows | Twice as fast |
| 2:02 | Its program is in Mochi's launcher at once | Real speed |
| 2:09 | NVIDIA's driver: what happens, how big, and the way back | Real speed. Only the card is pretended. "It didn't work" below is from the test before: a build that fails on purpose |
| 2:32 | Built on this PC, for its kernel | Two and a half minutes of building, not shown |
| 2:38 | Black screen? The last line of the boot menu helps | The boot menu of the installed system. That line starts the open driver |
| 2:44 | And back to the open driver | Real speed. The waiting is shortened |
| 2:56 | The first start: ten short steps, without a network | Twice as fast |
| 3:12 | A tour of the real desktop | Real speed |
| 3:32 | Another language, from the next login on | Real speed |
| 3:44 | Files in Persian | Mochi's own menus stay in English |
| 3:50 | A phone on a cable: Settings sees it at once | Real speed |
| 3:55 | Its files, with one click | Real speed |
| 4:02 | Its internet for this PC: nothing to set up | Real speed |
| 4:12 | Earlier states: remember the system as it is | Real speed |
| 4:18 | And go back to it | Real speed. The waiting is shortened. Your own files stay |

## Repair plan, Phase 6, first half: Settings in groups, a volume for each app, pairing in the panel, More Features

| | |
|---|---|
| File | [`mochi-os-repair-phase6a_build-6ec8963_2026-12-27_settings-sound-bluetooth-features.mp4`](mochi-os-repair-phase6a_build-6ec8963_2026-12-27_settings-sound-bluetooth-features.mp4), 3:42, 1280 x 880, 5.8 MB |
| Build | Test ISO `mochi-os-0.5-test6-x86_64.iso`, commit `6ec8963`, run 52092103994, as it is. The left half of the first picture: the last test ISO, `0.5-test5` |
| Recorded | 2026-12-27, between 10:45 and 11:45 UTC, runs 52096263773 (Settings, sound, Bluetooth, privacy, network, updates) and 52101966569 (More Features). In full: artifacts `mochi-preview-phase6_panel`, `mochi-preview-phase6_care` and `mochi-preview-phase6_features` of these runs, 5 days |
| Machine | Virtual PC (QEMU/KVM), the processor draws. **Not a real PC.** Bluetooth devices, the hotel, the printer and the scanner are pretended; BlueZ, PipeWire, NetworkManager, OpenVPN, Samba, CUPS, SANE, dnf and Flathub are real |
| How | Real clicks, mouse moves and key presses, cut with `scripts/phase-film.py`. The black signs in the picture show what the service itself answers. The speed is written on the picture; where the waiting was cut out, it says so |
| Not shown | A real printer, scanner, phone, headphones or hotel: that needs the real PC |

| Time | Chapter | Shows |
|---|---|---|
| 0:08 | Settings: 24 names before, eleven now | Every old page is still there, as a tab of its group |
| 0:15 | Settings in groups | Real speed |
| 0:38 | Search still finds every page | Real speed. "firewall", Enter |
| 0:45 | A volume for every app that plays | Real speed. The black sign shows what PipeWire says |
| 0:57 | A new Bluetooth speaker, paired in the panel | Real speed. The black sign shows what BlueZ says |
| 1:12 | A keyboard: the panel shows the code to type on it | Real speed |
| 1:18 | Headphones: one click is enough | Real speed |
| 1:23 | The firewall's switch: cancelled | Real speed. Nothing changes, and the switch says so |
| 1:30 | The same with the password | Real speed. This time the service is really off |
| 1:39 | A hotel's Wi-Fi wants a sign-in first | Twice as fast. Mochi notices, one click opens the hotel's page |
| 1:47 | A VPN from an OpenVPN file | Real speed. The name and password are asked for once |
| 2:04 | Then one switch in Quick Settings | Real speed |
| 2:14 | A folder of a Windows PC | Twice as fast. Its address as Windows writes it |
| 2:22 | "Draw on it" in the message of a screenshot | Real speed |
| 2:34 | Updates that install themselves: off until somebody wants them | Twice as fast |
| 2:42 | More Features: Printing | First the real size, then the password. The waiting is shortened |
| 3:05 | The printer in the network is simply there | Twice as fast |
| 3:10 | Scanning: the scanner is found, and a page arrives | Twice as fast. A pretend scanner in the network that speaks like a real one |
| 3:18 | LocalSend: files from the phone, without a cable | The waiting is shortened |
| 3:29 | And removed again | The waiting is shortened |

## Repair plan, Phase 5: icons that move, switches that tell the truth

| | |
|---|---|
| File | [`mochi-os-repair-phase5_build-34b7834_2026-12-25_icons.mp4`](mochi-os-repair-phase5_build-34b7834_2026-12-25_icons.mp4), 5:04, 1280 x 880, 7.1 MB |
| Build | Right halves and what is shown alone: test ISO `mochi-os-0.5-test5-x86_64.iso`, commit `34b7834`, run 51802746892, as it is. Left halves: the last test ISO, `0.5-test4`, commit `2a1b77c`, as it is |
| Recorded | 2026-12-25. Right: between 15:35 and 16:06 UTC, run 51807680782. Left: between 13:12 and 15:05 UTC, runs 51790288657 (icons), 51795422432 (switches) and 51802868281 (AI Boost). In full: artifacts `mochi-preview-phase5_icons`, `mochi-preview-phase5_truth` and `mochi-preview-phase5_boost` of these runs, 5 days |
| Machine | Virtual laptop (QEMU/KVM), the processor draws. **Not a real PC.** Battery, dimmable screen, Wi-Fi with three routers and Bluetooth headphones are pretended below the drivers; NetworkManager, BlueZ, UPower, PipeWire and the kernel are real. For AI Boost a virtual PC without them |
| How | Real clicks, mouse moves and key presses, the same steps in both, cut with `scripts/phase-film.py`. The black signs in the picture show what the service itself answers. The speed is written on the picture |
| Not shown | How smooth it is on a GTX 1050 Ti, and real headphones: that needs the real PC |

| Time | Chapter | Shows |
|---|---|---|
| 0:08 | Wi-Fi | Off, and on again. Half as fast as it is |
| 0:14 | Bluetooth | Off, and on again: it sends something out. Half as fast as it is |
| 0:21 | Night Light | The moon rises and sets. Half as fast as it is |
| 0:28 | Do Not Disturb | The bell is crossed out, and rings again. Half as fast as it is |
| 0:35 | Power mode | Lightning, leaf, gauge. Half as fast as it is |
| 0:44 | Airplane mode | It takes off and lands. Half as fast as it is |
| 0:51 | Dark style | It turns over once. Half as fast as it is |
| 0:58 | AI Boost | The rocket starts; off, it only sinks a little. Half as fast as it is |
| 1:08 | VPN | Its check mark is drawn when it is connected. Half as fast as it is |
| 1:15 | All of them, picture by picture | Cut out of the film. At rest every icon is the same as before |
| 1:23 | Every switch, at real speed | The finished test ISO, nothing added |
| 1:44 | In the top bar: a message arrives | The bell swings once. Half as fast, five times bigger |
| 1:52 | In the top bar: the battery | 100, 64, 30 and 7 percent, then the charger. Five times bigger |
| 2:00 | In the top bar: the sound | 80, 30, 0 and 60 percent, muted and not. Five times bigger |
| 2:06 | B16 Night Light, the whole screen | Half as fast as it is. Before, the switch said "Warm colours", and nothing happened |
| 2:13 | B59 Dark and light change places | A quarter of the speed. Look at the names |
| 2:26 | B41 Do Not Disturb, switched somewhere else | Real speed. The black sign shows what the notification service says |
| 2:36 | B41 The brightness keys of a laptop | Real speed. The black sign shows what the screen says |
| 2:44 | B39 Airplane mode on and off; Bluetooth was off before | Real speed. The black sign shows what the services say |
| 2:51 | B37 Joining a network | Real speed. The black sign shows what NetworkManager says |
| 3:10 | B37 The same, the sign in the top bar | Real speed, five times bigger |
| 3:16 | B52 A mistyped Wi-Fi password | The reason as soon as the router says no, and a field for another one. Before: "Connecting…" for half a minute |
| 3:24 | B56 The list of networks, under the pointer | Real speed. Somebody points at HomeNet, then Cafe gets stronger, then a click. The black sign shows what is connected |
| 3:48 | Headphones | Real speed. The black sign shows what BlueZ says |
| 4:06 | The same, the sign in the top bar | Real speed, five times bigger |
| 4:10 | B53 The knob stays under the hand | Real speed, the sliders bigger. Dragged from 20 to 80 |
| 4:15 | B45 A click between two icons of the dock | Half as fast as it is. The terminal is minimised |
| 4:21 | B58 After AI Boost: Super + I opens Settings | Real speed, while the mouse goes round in circles. On the left it stands still again and again |
| 4:33 | B46 What a message is about | The same messages, before and after |
| 4:41 | B36 An older app opens a menu | In the overview. Before, the menu counted as a window |
| 4:49 | Settings, Motion, Icons: off | Real speed: then the pictures change at once, as before |
| 4:55 | Only the real PC can answer | |

## Repair plan, Phase 4: windows into the dock and back

| | |
|---|---|
| File | [`mochi-os-repair-phase4_build-2a1b77c_2026-12-24_windows.mp4`](mochi-os-repair-phase4_build-2a1b77c_2026-12-24_windows.mp4), 2:19, 1280 x 880, 3.4 MB |
| Build | What is shown alone (the genie, Settings): test ISO `mochi-os-0.5-test4-x86_64.iso`, commit `2a1b77c`, run 51649413011, as it is. Left halves: the last test ISO, `0.5-test3`, commit `13ad37e`, as it is. Right halves: the same virtual PC a moment later, with Mochi's own files from commit `2a1b77c`, the ones in the new ISO |
| Recorded | 2026-12-24. Side by side: between 20:09 and 20:42 UTC, run 51658800697. Alone: between 19:44 and 20:04 UTC, run 51655166941. In full: artifact `mochi-preview-phase4_windows` of each run, 5 days |
| Machine | Virtual PC (QEMU/KVM), the processor draws. **Not a real PC** |
| How | Real key presses and mouse moves, the same steps in both, cut with `scripts/phase-film.py`. Movement was filmed four times slower than it is, so that there are enough pictures of it. The speed is written on the picture |
| Not shown | Whether it is smooth on a GTX 1050 Ti: needs that card. The tests with two screens, restarts and quick double clicks: not filmed, only measured ([log](../repair/phase4/logs/test-windows.txt)) |

| Time | Chapter | Shows |
|---|---|---|
| 0:08 | B07, B30 Super + M, then a click on the icon | A third of the speed. Before, the window was there twice, and its picture faded on the way |
| 0:18 | B30 The same, picture by picture | 60 to 190 ms |
| 0:26 | A window of glass: Mochi Settings | A third of the speed: glass, line and shadow fly along |
| 0:32 | B08 One of three windows side by side | A third of the speed. Before, it comes back below, afterwards where it was |
| 0:38 | B08 The same, picture by picture | Away 0 to 270 ms, back 85 to 560 ms |
| 0:46 | Three windows, back in another order | Half speed |
| 0:54 | Super + M three times in half a second | Half speed |
| 1:01 | B08 Minimised on workspace 1, brought back from workspace 2 | Real speed. Before, it lands on workspace 2 |
| 1:07 | A change of mind while it flies | Half speed: it turns round where it is |
| 1:16 | B29 Full screen and back: the lower right corner | A quarter of the speed, four times bigger |
| 1:21 | B29 The same corner, picture by picture | 42 to 83 ms, made brighter |
| 1:29 | B34 A click on the dock, and the mouse pointer | Half speed. Before, the pointer jumps into the window |
| 1:34 | The genie, an experiment | A third of the speed |
| 1:41 | The genie, picture by picture | 85 to 210 ms |
| 1:49 | The genie, with the dock at the left | Half speed |
| 1:53 | The genie, with a hidden dock | Half speed |
| 1:58 | Chosen in Settings | Real speed. Settings itself goes into the dock and comes back |
| 2:10 | Only the real PC can answer | |

## Repair plan, Phase 3: speed, memory, movement

| | |
|---|---|
| File | [`mochi-os-repair-phase3_build-13ad37e_2026-12-24_speed.mp4`](mochi-os-repair-phase3_build-13ad37e_2026-12-24_speed.mp4), 2:55, 1280 x 880, 8.3 MB |
| Build | Right halves and single pictures: test ISO `mochi-os-0.5-test3-x86_64.iso`, commit `13ad37e`, run 51598582119, as it is. Left halves: the last test ISO, `0.5-test2`, commit `482d2ae`, as it is |
| Recorded | 2026-12-24. Right: between 14:30 and 14:40 UTC, run 51604857933. Left: between 13:53 and 14:00 UTC, run 51598539783. In full: artifacts `mochi-preview-phase3_motion` and `mochi-preview-phase3_modes`, 5 days |
| Machine | Virtual PC (QEMU/KVM), the processor draws. **Not a real PC** |
| How | Real key presses and mouse moves, the same steps in both, cut with `scripts/phase-film.py`. The speed is written on the picture. The answer of the assistant comes from a pretend AI that always says the same |
| Calculated | The two charts: runs 51589382073 (smoothness, memory) and 51588782507 (three days with OpenGL), before and after in the same virtual PC |
| Not shown | Which mode is smooth enough on a GTX 1050 Ti: needs that card |

| Time | Chapter | Shows |
|---|---|---|
| 0:07 | B18 Into a page of Quick Settings and back | Half speed. Before, the letters are squashed on the way back |
| 0:18 | B18 The same, picture by picture | 0 to 267 ms |
| 0:25 | The assistant's Stop button | Before, it moves down with every line |
| 0:38 | B19 A second screen is plugged in | A quarter of the speed: before, the first screen loses wallpaper, bar and dock |
| 0:45 | B19 And taken away again | A quarter of the speed: before, two bars and two docks for a moment |
| 0:52 | B19 The same, picture by picture | The emptiest moment of each |
| 0:59 | To an empty workspace and back | Half speed: first the window, then Mochi's mark |
| 1:07 | B27, B28 A second notification | Half speed: before, the first card blinks and the second one is cut |
| 1:16 | B27, B28 The same, picture by picture | 0 to 67 ms |
| 1:23 | Opened again while it closes | The launcher, then Quick Settings: open afterwards, before and after |
| 1:29 | Premium | One click in Settings, then Quick Settings, launcher and overview over a white page of text |
| 1:42 | Balanced | One click in Settings, then the same |
| 1:55 | Low resource | One click in Settings, then the same |
| 2:08 | Solid | One click in Settings, then the same |
| 2:21 | The four modes side by side |  |
| 2:30 | How smooth it is | Before and after, every mode |
| 2:39 | B20 What the desktop's own program keeps in memory | One long day, before and after |
| 2:48 | Only the real PC can answer |  |

## Repair plan, Phase 2: the glass

| | |
|---|---|
| File | [`mochi-os-repair-phase2_build-482d2ae_2026-12-24_glass.mp4`](mochi-os-repair-phase2_build-482d2ae_2026-12-24_glass.mp4), 1:48, 1280 x 880, 2.4 MB |
| Build | Right halves and single pictures: test ISO `mochi-os-0.5-test2-x86_64.iso`, commit `482d2ae`, run 51508564959, as it is. Left halves: the last test ISO, `0.5-test1`, commit `459735d` |
| Recorded | 2026-12-24. Right: between 05:25 and 05:35 UTC, run 51517292698. Left: between 04:02 and 04:22 UTC, run 51505323028. In full: artifacts `mochi-preview-phase2_glass`, 5 days |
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
| Recorded | 2026-12-23, 19:12 to 19:17 UTC, run 51414428569 (both recordings in full: artifacts `mochi-preview-phase1_pointer` and `mochi-preview-phase1_drawing`, 5 days) |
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
