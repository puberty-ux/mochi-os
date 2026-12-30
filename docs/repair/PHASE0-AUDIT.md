# Repair plan, Phase 0: audit and bug reproduction

23 December 2026. Nothing in the product was changed in this phase: `rootfs/`, `kickstart/` and `boot/`
are identical to the checkpoint. New are only tests, test tools and this folder.

* Checkpoint: branch `checkpoint-before-repair` (`d84e0a3`). Work branch: `repair`.
* Tested: the 0.4 ISO exactly as people download it, in a virtual PC; the desktop's code in a container;
  nine photos and three short videos of the owner's PC.
* **Confirmed** = seen happening *and* found in the code. **Hypothesis** = fits everything known, not proven.

Contents: [1 Baseline](#1-baseline), [2 What works](#2-what-works), [3 What is broken](#3-what-is-broken),
[4 What each fix needs](#4-what-each-fix-needs), [5 Risks](#5-risks), [6 The research report](#6-the-research-report-against-this-code),
[7 Speed](#7-speed-the-numbers-to-beat), [8 Hardware](#8-hardware-profiles), [9 Decisions](#9-decisions-for-phase-1),
[10 Result](#10-result-of-this-phase)

## 1. Baseline

| | |
|---|---|
| Commit / build | `10fc5d0`, build 51219658045: checks, ISO, BIOS and UEFI boot, regression test all passed. The full check suite was run again on this branch: passed after one correction in a new test |
| Fedora / kernel | 45 / 7.3.10-300.fc45 |
| Hyprland / aquamarine (its display library) | 0.57.2-4 / 0.16.0-1 |
| labwc (safe graphics) | 0.20.2-2 |
| GTK / libadwaita / gtk4-layer-shell | 4.24.2-2 / 1.10.0-2 / 1.3.0-3 |
| Mesa (open graphics drivers) | 26.3.2-2 |
| Python / PyGObject | 3.15.3 / 3.58.1 |
| NVIDIA driver on the ISO | none; the kernel's open driver `nouveau` is used |

| | Virtual PC of these tests | The owner's PC |
|---|---|---|
| Processor, memory | 4 cores, 6 GB | i7-2700K, 16 GB |
| Graphics card | QEMU standard VGA; virtio for the pointer | GTX 1050 Ti (GP107, Pascal) |
| Kernel driver | `bochs-drm`, `virtio_gpu` | `nouveau` |
| Screen | 1280x800, 75 Hz | HDMI monitor, 1080p; refresh rate not read out yet |
| Who draws GTK windows | cairo (the processor), chosen by `mochi-session` | Mochi doesn't choose. GTK then takes Vulkan (NVK) when it works: likely, not read out yet |

What was inspected:

| Area | Where | Worth knowing |
|---|---|---|
| Start-up | `usr/bin/mochi-session`, `mochi-session-ready` | Hyprland, or labwc without a 3D driver. Knows `nvidia`, has no rule for `nouveau` |
| Shell (bar, dock, launcher, Quick Settings, notifications, overview, desktop) | `python/mochishell/`, 6479 lines | One GTK 4 program, one small surface per part. The dock's surface is as wide as the screen (1280x164), its glass 701x72 |
| Looks: colours, glass, blur, CSS | `mochi_theme.py`, `mochi_look.py`, `mochishell/style.py`, `mochi_ui.py` | Writes Hyprland's settings and the CSS. Blur as delivered: size 8, 3 passes |
| Hyprland, labwc | `share/mochi/hypr/mochi.lua`, `share/mochi/labwc/` | No pointer setting |
| Window animations | Hyprland, plus `ghost.py` for minimising | A still picture flies for 340 ms |
| Icons | `mochi_icons.py`, `mochi_tiles.py`, own SVG symbols | Drawn by GTK; no icon animations yet |
| Graphics detection | `mochi-drivers` | Finds the card, knows which NVIDIA driver fits, Secure Boot. No way back |
| Settings | `python/mochisettings/`, 24 pages | |
| Packages, CI, tests | `kickstart/mochi-live.ks`, 4 workflows, 44 checks, unit and UI tests, virtual-PC tests | |

## 2. What works

* On the real PC (photos): start from USB, the Hyprland session, sound switching, Bluetooth headphones with
  battery level, an NTFS disk in Files.
* In the virtual PC: 26/26 film scenes, 50/50 apps and files, 11/11 codecs, 65/65 desktop checks, 16/16
  installation checks (Phase 4). None of that was touched.
* cairo, OpenGL and Vulkan draw the same correct picture when the *processor* plays the graphics card: rings
  complete, shadows soft, corners round. OpenGL and Vulkan differ by at most 1 of 255 levels.
* Minimised windows: three at once, a floating, a maximised and a fullscreen window, an app that closes while
  minimised, a restart of the desktop with a minimised window. All come back right on the same workspace.
* The frosting covers exactly the glass and its round corners; Mochi already asks for it the way the research
  report recommends (`backdrop-filter`), with the shadow outside.

## 3. What is broken

| ID | Problem | Reproduced? | Root cause | Status |
|---|---|---|---|---|
| B01 | Pointer disappears | **Yes** | **Confirmed**: aquamarine erases it ([3.1](#31-b01-the-pointer)) | [Phase 1](PHASE1-REPORT.md): repaired in the virtual PC, to be confirmed on the real one |
| B02 | GTK rings incomplete | Only on the owner's card | **Hypothesis**: Vulkan driver NVK on Pascal ([3.2](#32-b02-and-b03-rings-and-shadows)) | [Phase 1](PHASE1-REPORT.md): OpenGL instead, needs the real PC |
| B03 | Shadows render incorrectly | Only on the owner's card | **Hypothesis**: same as B02 | as B02 |
| B04 | Bright bar halo | **Yes** | **Confirmed**: light of the window below, doubled by the Lens style ([3.3](#33-b04-and-b11-the-strip-and-the-sharp-text)) | [Phase 2](PHASE2-REPORT.md): repaired |
| B05 | Glass transparency issue | **Yes**, as described | **Confirmed**: the frosting switches off below 45% ([3.4](#34-b05-seeing-through)) | [Phase 2](PHASE2-REPORT.md): repaired |
| B06 | GPU performance | Virtual PC only | Blur is by far the largest cost ([7](#7-speed-the-numbers-to-beat)) | [Phase 2](PHASE2-REPORT.md#7-what-it-costs) took the largest part away, [Phase 3](PHASE3-REPORT.md) added four modes. Needs the real PC |
| B07 | Genie animation | Didn't exist | The window mostly faded | [Phase 4](PHASE4-REPORT.md): windows fly into their icon and out of it. The genie is there as an experiment, without a plugin |
| B08 | Window restoration | **Yes** | **Confirmed**: comes back where you are, not where it was ([3.5](#35-b08-windows)); one of several tiled windows comes back in another tile even on the same workspace | [Phase 4](PHASE4-REPORT.md): repaired |

Found on the way:

| ID | Problem | Reproduced? | Root cause | Status |
|---|---|---|---|---|
| B09 | The hint label of a bar icon covers the panel's title | **Yes** | **Confirmed**: nothing switches a button's hint off while its panel is open | [Phase 2](PHASE2-REPORT.md): repaired |
| B10 | Square corners stick out of a rounded card in Settings | **Yes** | **Confirmed**: the highlighted row has no rounding and the card doesn't clip it (`mochi_ui.py`) | [Phase 2](PHASE2-REPORT.md): repaired |
| B11 | Sharp text shines through Settings | **Yes**, with the Lens style | **Confirmed**: Lens mixes 35% of the sharp picture into the glass | [Phase 2](PHASE2-REPORT.md): repaired |
| B12 | No volume slider on the bar's sound page | **Yes** | Never built there; Quick Settings has one | Phase 6 |
| B13 | No searching for Bluetooth devices from the bar | **Yes** | The page opens another window for it. The code for searching and pairing exists (`mochi_bt.py`) | Phase 6 |
| B14 | Technical names of sound devices | **Yes** (owner's photo, same code in the virtual PC) | **Confirmed**: PipeWire's raw description is shown | Phase 6 |
| B15 | Older apps (Music) stay white in dark mode | **Yes** | **Confirmed**: they are told to use the theme `Adwaita-dark`, which isn't on the ISO | Phase 6 |
| B16 | Night Light says "On" and may change nothing with the open NVIDIA driver | **Yes**, in Phase 5: the virtual PC's card can't tint a screen either, and there it said "Warm colours" over unchanged colours | **Confirmed in the source code**: the old display path never passes colours to the card (`Legacy.cpp`: "TODO: gamma") | [Phase 5](PHASE5-REPORT.md): where the card can't, Hyprland does it while it draws. To be confirmed on the real PC |
| B17 | The chosen page at the end of Settings' list is cut off | **Yes** | **Confirmed**: the list scrolls to its place before the window has its real size | [Phase 2](PHASE2-REPORT.md): repaired |
| B18 | A page opened from the bar flashes a piece of Quick Settings first; going back squashes the letters for a moment | **Yes** | **Confirmed**: `open_page()` opens the main page and slides afterwards; Hyprland stretches the old picture while the size changes | Repaired: the flash in [Phase 2](PHASE2-REPORT.md), the letters in [Phase 3](PHASE3-REPORT.md) |
| B19 | Plugging in a second screen takes wallpaper, bar and dock of the *first* away for a moment (3 s in the virtual PC). Found in Phase 1 | **Yes** | **Confirmed**: every change in the list of screens builds all of them again (`build_monitors()` in `mochishell/app.py`) | [Phase 3](PHASE3-REPORT.md): repaired |
| B20 | The desktop's own program grows from about 70 MB after the start to 660 MB during the film tour (every page, look and wallpaper). Found in Phase 1, the same in 0.4 | **Yes**, in six tours | **Confirmed** in Phase 3: buttons and rows whose handlers hold themselves are never freed, every changed setting built all of them anew, and the C library kept what was free. A part of the 660 MB was the test's: the tour draws with OpenGL, which the virtual PC computes with the processor ([how much](PHASE3-REPORT.md#1-the-desktop-grew-all-day-b20)) | [Phase 3](PHASE3-REPORT.md): repaired |
| B21 | Important notifications ("battery almost empty") were forgotten after 15 seconds. Found in Phase 1 | **Yes** | **Confirmed**: a later rule in mako's settings overruled the one that keeps them | [Phase 1](PHASE1-REPORT.md): repaired |
| B22 | Buttons on notification cards didn't react when the card unfolded slowly (slow PC, slow animations). Found in Phase 1 | **Yes** | **Confirmed**: the clickable area was measured after a fixed time (`mochishell/notes.py`) | [Phase 1](PHASE1-REPORT.md): repaired |
| B23 | A slider that is held for a second before the mouse moves follows only a quarter of the way, as if it were stuck. Found in Phase 2 | **Yes** | **Confirmed**: GTK's fine adjustment (`gtkrange.c`), in every GTK app; a very busy PC can bring it on by itself | [Phase 5](PHASE5-REPORT.md): off in all of Mochi's own sliders, still there with Shift. Other apps keep it |
| B24 | After another resolution or scale the wallpaper keeps its old size, the dock its icon size and the bar its menus. Found in Phase 3 | **Yes** | **Confirmed**: they looked at the screen only when they were built | [Phase 3](PHASE3-REPORT.md): repaired |
| B25 | One notification with a long title makes all cards twice as wide. Found in Phase 3 | **Yes** | **Confirmed**: the surface took the title's full length as its width | [Phase 3](PHASE3-REPORT.md): repaired |
| B26 | The screen reader doesn't hear which result of the launcher is chosen. Found in Phase 3 | **Yes** | **Confirmed**: GTK's Linux code ignores the relation Mochi used for it | [Phase 3](PHASE3-REPORT.md): it is announced now |
| B27 | With every new notification the cards that are there disappear for a moment and come in again. Found in Phase 3 | **Yes**, in the film of every tour | **Confirmed**: their movement was in the stylesheet, and GTK starts it anew when a card's style changes | [Phase 3](PHASE3-REPORT.md): repaired |
| B28 | While a notification moves it is cut to a rectangle: no round corners, a shadow with hard edges. Found in Phase 3 | **Yes**, in the film of every tour | **Confirmed**: `Gtk.Revealer` cuts what it shows while it moves | [Phase 3](PHASE3-REPORT.md): repaired |
| B29 | While a tiled window gets another size, its lower corners have notches for a moment (0.2 seconds). Found in Phase 3 | **Yes**, in the film of every tour | **Confirmed** in Phase 4: Mochi's stylesheet told GTK apps to round their own corners in tiles, too; the app has drawn its smaller picture already, and Hyprland continues that picture's last line down to where the window still is | [Phase 4](PHASE4-REPORT.md): repaired |
| B30 | A window on its way into the dock is seen twice: its picture flies off while the window itself still stands there and fades. Found in Phase 4 | **Yes** | **Confirmed**: the picture and Hyprland's fading knew nothing of each other | [Phase 4](PHASE4-REPORT.md): repaired |
| B31 | Alt + Tab after minimising opens the hidden workspace with the minimised windows over everything. Found in Phase 4 | **Yes** | **Confirmed**: Hyprland's "window before this one" can be a minimised one, and it opens the workspace that one is on | [Phase 4](PHASE4-REPORT.md): repaired |
| B32 | An app with a single window (Settings) that is opened again while it is minimised or on another workspace: nothing seems to happen. Found in Phase 4 | **Yes** | **Confirmed**: the app asks to be in front, Hyprland only marks it as urgent, and nobody listened | [Phase 4](PHASE4-REPORT.md): it comes to the front |
| B33 | grim, the program that takes the pictures of windows, crashes when a window changes its size just then. Three or four crash reports in every test run, and the window goes without its picture. Found in Phase 4 | **Yes** | **Confirmed**: grim 1.5 doesn't survive Hyprland's "no" (`ext_image_copy_capture_frame_handle_failed`) | [Phase 4](PHASE4-REPORT.md): the desktop takes the picture itself. The overview still uses grim |
| B34 | A click on the dock that brings a window throws the pointer into the middle of that window, and the next click goes there, too. Found in Phase 4, in every version so far | **Yes**, picture by picture | **Confirmed**: Hyprland does that with every window that gets the keyboard (`CWindow::warpCursor`) | [Phase 4](PHASE4-REPORT.md): the pointer stays, unless it lies over another window |
| B35 | A double click on a dock icon starts the app twice, for example the terminal with two windows. Found in Phase 4, in every version so far | **Yes** | **Confirmed**: the second half counted as a new click | [Phase 4](PHASE4-REPORT.md): it starts once, and after a double click the app is there |
| B36 | The little windows of an X11 app, its hints and menus, count as windows of that app: in the dock's menu and in the overview. Found in Phase 4 with a calculator | **Yes**: an open menu is a window of its own in the overview | **Confirmed**: Hyprland lists them like every other window, and Mochi believed that list | [Phase 5](PHASE5-REPORT.md): repaired, Mochi asks the list that Hyprland makes for docks |
| B37 | While a network is being joined the top bar says "Not connected", with a cross. Found in Phase 5 | **Yes** | **Confirmed**: only finished connections counted | [Phase 5](PHASE5-REPORT.md): repaired |
| B38 | With a cable plugged in, the Wi-Fi switch shows the picture of a cable. Found in Phase 5 | **Yes** | **Confirmed**: it took the picture of the top bar | [Phase 5](PHASE5-REPORT.md): repaired |
| B39 | Airplane mode off switches everything on, also what was off before. Found in Phase 5 | **Yes** | **Confirmed**: nobody remembered it | [Phase 5](PHASE5-REPORT.md): repaired |
| B40 | Bluetooth that the kernel holds off (after an airplane key, or another system) can't be switched on. Found in Phase 5 | **Yes** | **Confirmed**: BlueZ alone can't take that lock away | [Phase 5](PHASE5-REPORT.md): repaired |
| B41 | Do Not Disturb, the brightness or AI Boost, changed by Mochi Settings, a key or a script: bell, slider and switch are wrong for up to half a minute, or until the panel is opened again. Found in Phase 5 | **Yes** | **Confirmed**: the desktop only looked now and then | [Phase 5](PHASE5-REPORT.md): repaired, it is told |
| B42 | On a PC whose screen can't be dimmed the brightness keys switch the keyboard's Num Lock light. Found in Phase 5 | **Yes** | **Confirmed**: the program behind them takes the first light it finds | [Phase 5](PHASE5-REPORT.md): repaired |
| B43 | After a click a switch says "Working…", then its old state again, and only then the new one. Found in Phase 5 | **Yes** | **Confirmed**: the answer was read 0.4 seconds late, and everything else painted over it | [Phase 5](PHASE5-REPORT.md): repaired |
| B44 | On a laptop Quick Settings are up to a third wider, and change their width with the battery's words; with an error message they get twice as wide. Found in Phase 5 | **Yes** | **Confirmed**: those words stood in one long line | [Phase 5](PHASE5-REPORT.md): repaired |
| B45 | A click between two icons of the dock does nothing. The icons grow and move apart under the mouse, so that happens. Found in Phase 5 | **Yes** | **Confirmed**: only the icons took clicks | [Phase 5](PHASE5-REPORT.md): it counts for the icon whose name is shown |
| B46 | Most notifications show a bell, whatever they are about. Found in Phase 5 | **Yes** | **Confirmed**: only installed apps and picture files were known | [Phase 5](PHASE5-REPORT.md): repaired |
| B47 | LibreOffice's first dialog, and the system's questions (your password, may the camera be used), get icons of their own in the dock, with technical names. Found in Phase 5 | **Yes** | **Confirmed**: every window without an app counted as one | [Phase 5](PHASE5-REPORT.md): repaired |
| B48 | When headphones can't be connected the panel shows the system's raw words, like `br-connection-page-timeout`, and only for half a second. Found in Phase 5 | **Yes** | **Confirmed**: that kind of answer wasn't translated, and the next look at Bluetooth painted over it | [Phase 5](PHASE5-REPORT.md): repaired |
| B49 | Volume and brightness change only when the hand rests, not while it drags the knob. Found in Phase 5 | **Yes**, with a steady hand: 3 steps in 2 seconds | **Confirmed**: every movement started the wait for the next order anew | [Phase 5](PHASE5-REPORT.md): repaired, about 25 steps a second |
| B50 | In a long list of notifications the time of a message is cut to "n…". Found in Phase 5, in the pictures of its own tests | **Yes** | **Confirmed**: a title that nearly fits on one line took the time's room | [Phase 5](PHASE5-REPORT.md): repaired, the title uses its second line |
| B51 | Let go of the volume knob in the middle of a quick movement, and it can jump back for a moment, in 0.5-test4 as far as where it began. Found in Phase 5 | **Yes**, in a test that makes the answer late | **Confirmed**: an answer from before the last order put the knob where it had been | [Phase 5](PHASE5-REPORT.md): repaired, older answers don't move a knob any more |
| B52 | Wi-Fi in Quick Settings: after a mistyped password the list says "Connecting…" for half a minute; a network that is saved with a wrong password says nothing at all; and once a password field was open, the list stays as it was until the next login. Found in Phase 5 | **Yes** | **Confirmed**: Mochi waited for a word that NetworkManager says only for a blink, wrote the reason into a line that had been replaced meanwhile, and never let go of an open field | [Phase 5](PHASE5-REPORT.md): repaired. The reason is there as soon as NetworkManager gives up, with a field for another password, and a password that is wrong isn't saved any more |
| B53 | The knob of a slider falls behind the mouse: dragged from 20 to 80 it ends at 74, and for 100 one has to pull beyond the end. In every slider of Mochi. Found in Phase 5 | **Yes** | **Confirmed**: GTK reckons with a knob that takes no room on its line, as in GTK's own style; Mochi's took 22 pixels | [Phase 5](PHASE5-REPORT.md): repaired in the style, the picture at rest is the same |
| B54 | The field for the Wi-Fi password in Quick Settings is white with a blue frame, whatever the look. Found in Phase 5 | **Yes** | **Confirmed**: the design has a style for it, but it was written for a name that GTK doesn't use | [Phase 5](PHASE5-REPORT.md): repaired, the field has Mochi's own colours |
| B55 | Leaf quickly through the months in the calendar of the top bar, and the dots under the days can be those of another month. Found in Phase 5, looking for more of B51's kind | **Yes**, in a test that makes the answer late | **Confirmed**: the answer that came last counted, not the newest one | [Phase 5](PHASE5-REPORT.md): repaired |
| B56 | The list of Wi-Fi networks in Quick Settings is made anew whenever a signal gets stronger or weaker, sorted by strength. Under the mouse one network becomes another: a click can join a stranger's open network, or get lost. The keyboard lands on another line, too. Found in Phase 5, by two test runs that ended up in the wrong Wi-Fi | **Yes** | **Confirmed**: all lines were thrown away and made again, in the lists of Bluetooth, VPN, power modes and sound devices, too | [Phase 5](PHASE5-REPORT.md): repaired, lines stay and change where they are; nothing moves while the mouse or the keyboard is in the list |
| B57 | AI Boost switches itself on, with 77 to 85 % of the memory free, after somebody has switched it off. Found in Phase 5, in the system's log | **Yes** | **Confirmed**: its watcher takes the memory that comes back after AI Boost for a shortage, and respected "off by hand" only when it had switched it on itself | [Phase 5](PHASE5-REPORT.md): repaired, it stays off for half an hour, and never comes while more than 60 % is free |
| B58 | After AI Boost the whole desktop stands still for seconds, once for more than ten, when something is needed that wasn't used for a while. Found in Phase 5, hunting for a check of the icon test that failed now and then | **Yes**, in the virtual PC | **Confirmed**: AI Boost also threw the programs' own files out of the memory. They count as free memory anyway, and were read from the ISO and unpacked again when they were needed | [Phase 5](PHASE5-REPORT.md): repaired, only what programs have put into memory is squeezed. AI Boost frees more than before |
| B59 | When dark and light change places, everything that is written on the desktop's glass can't be read for a quarter to half a second: white on white, black on black. Since the first version of the glass; found in Phase 5, looking at the film | **Yes** | **Confirmed**: every colour glides to its new value, but letters take theirs from what they stand on. With every picture of that glide they began one of their own anew | [Phase 5](PHASE5-REPORT.md): repaired, only what has a colour of its own glides, and what is written on it goes along |

Known since Phase 4 and still open: text login screen, plain boot menu, the welcome guide appears before the
wallpaper on the first start, the installer's last page sends feedback to Fedora, the guide opens at every login in
safe graphics.

### 3.1 B01: the pointer

Hyprland talks to the graphics card through the library aquamarine, in a new way ("atomic") or an old one
("legacy"). Kernel 7.3.10 offers no atomic mode for `nouveau` (`nouveau_atomic = 0` in `nouveau_drm.c`), so the
owner's PC uses the old way. There, `src/backend/drm/impl/Legacy.cpp` does this with **every new picture on the
screen in which the pointer neither moved nor changed**:

    } else if (drmModeSetCursor(connector->backend->gpu->fd, connector->crtc->id, 0, 0, 0))

That removes the pointer. The line is there since June 2024 and still in the newest code (19 December 2026).

Reproduced in a virtual PC whose card has a pointer chip and writes down every order it gets:

| | old way, as delivered | old way, with the fix | new way |
|---|---|---|---|
| Mouse at rest | visible | visible | visible |
| A menu opens, mouse not moved | **erased** | visible | visible |
| Mouse moves 4 px | visible | visible | visible |
| The menu closes, mouse not moved | **erased** | visible | visible |
| 14 s of slow movement while a 4 px dot keeps changing | **erased 45 times, gone 94% of the time** | erased 0 times | erased 0 times |

The fix that was tried: `cursor = { no_hardware_cursors = 1 }` in Hyprland's configuration *at start-up*. Hyprland then
draws the pointer into the picture. Typed into the running desktop it is accepted but does nothing until the
pointer's picture is loaded again (`hyprctl setcursor Adwaita 24`).

It isn't an NVIDIA fault, so the condition for the fix should be "no atomic mode", not the name of a driver. Old AMD
cards with the `radeon` driver are in the same position. Hyprland's own protections for NVIDIA don't apply here: it
only counts a driver whose name contains "nvidia".

### 3.2 B02 and B03: rings and shadows

GTK builds a ring, and every soft shadow, from eight pieces with the same small program on the graphics card
(`border_get_position` in `gsk/gpu/shaders/common.glsl`). Piece 0 is "top left". On the photos exactly the quarter
from 9 to 12 o'clock is missing, and shadows are wrong in the same places. The same program works on the processor,
so the likely culprit is what the driver makes of it: Mesa 26.3 runs its Vulkan driver NVK on Pascal by default, and
GTK prefers Vulkan.

NVK got a repair on the day of this audit ("Invalidate instruction cache in case the shader heap is dirty"): the
card could run old program code. It isn't in any release yet, and whether it is this bug is not known.

To be tried on the real card, in this order: `GSK_RENDERER=gl`, then `cairo`. Both were checked to take effect.

### 3.3 B04 and B11: the strip and the sharp text

The bar has **no shadow**, so the report's explanation doesn't fit Mochi. Brightness of the bar at 12% opacity, with a
white window 14 px below it (0 = black, 255 = white):

| | middle of the bar | its last 7 rows |
|---|---|---|
| Frosted, no window below | 26 | 26 |
| Frosted | 60 | 89 |
| Frosted, blur 16 px | 32 | 62 |
| Frosted, blur 8 px | 26 | 33 |
| **Lens** | 68 | **136** |

The frosting takes in light from beyond its edge, and the Lens style bends 18 px of it into the rim. Lens also mixes
35% of the sharp picture into the glass (`clarity = 0.35` in `mochi_look.py`), which is why text behind Settings can be
read. Both match the owner's photos.

![The bar at 12% with nothing below, frosted, Lens, and at 5%](phase0/b04-bright-strip.jpg)

![Settings with Frosted and Lens, below made brighter](phase0/b11-sharp-through.jpg)

### 3.4 B05: seeing through

`mochi_look.py` tells Hyprland not to frost pixels below 45% opacity (panels) or 10% (bar). Those limits keep shadows
clean while a panel grows. But the opacity sliders go down to 0, and below the limit the frosting is simply off: with
"Everything" at -30 the menu is clear glass and the desktop icons stand between its words. At -100 the menu has no
glass at all. The default look is not affected. GTK already limits frosting to the glass, so the limits can be lower.

![The menu at 0, -30, -60 and -100](phase0/b05-see-through.jpg)

### 3.5 B08: windows

`show_window()` brings a window to the workspace and the screen you are on; it never stored where the window was. That
was a decision, not an accident (macOS does the same); the repair plan asks for the original place. A tiled window
from a second screen also comes back in the other screen's size.

**Since Phase 4** the place is written on the window itself (workspace, screen, place, size, tile, full screen, pinned):
[the report](PHASE4-REPORT.md).

### 3.6 B09, B10, B12, B13, B15

![The sound page: hint over the title, no slider. Bluetooth page](phase0/b09-b12-b13-bar-pages.jpg)

![Square corners](phase0/b10-square-corners.jpg)

![Music stays white](phase0/b15-white-in-dark-mode.jpg)

## 4. What each fix needs

| Bug | Configuration | Code | Package | The real PC |
|---|---|---|---|---|
| B01 pointer | one Hyprland setting | find out before start-up whether there is an atomic mode | | to confirm |
| B02, B03 rings, shadows | `GSK_RENDERER=gl` or `cairo` | detection, log, a picture test in Settings > Graphics, one click back | | **the only place to test** |
| B04, B11 strip, sharp text | values of the Lens style, blur edge | | | a look |
| B05 see-through | lower frosting limits | lowest opacity above 0 | | a look |
| B06 speed | lighter blur for slow drivers | fixed sizes, four modes | | **the only place to test** |
| B07, B08 genie, windows | | yes | | a look |
| B09, B10, B17, B18 small faults | | yes | | |
| B12, B13, B14 sound and Bluetooth | | yes | | a real adapter |
| B15 white apps | | one line | `adw-gtk3-theme`, 0.2 MB download | |
| B16 Night Light | | colours through Hyprland where the card can't | | **the only place to test** |

## 5. Risks

| Fix | Risk | Answer |
|---|---|---|
| Software pointer | A little more work for the card, above all over glass | Only where the old display path is used; measured before and after |
| `GSK_RENDERER=gl` on nouveau | May not cure the rings, or bring other faults | A picture test with all three ways side by side; `cairo` as the safe choice; one click back |
| `cairo` on nouveau | The processor draws everything; the flying picture is switched off today when "cairo" is on | Separate the two questions in the code (`app.py`, `has_gpu`) |
| Lower frosting limits | Shadows could get a halo while a panel grows | Filmed frame by frame at several opacities |
| Lowest opacity | People who chose 0% see a change | 0% then means "the thinnest glass that still works" |
| Weaker blur | The approved look must stay | Comparison pictures; only slow drivers get the light profile |
| Restoring to the old workspace | Different from today | The screen follows the window, as the plan asks |
| NVIDIA 580xx | Black screen if the build fails or Secure Boot refuses | Wait for the build, check the module, keep the old kernel and `nouveau`, one command to undo (missing today) |

## 6. The research report against this code

| The report says | What was found |
|---|---|
| nouveau doesn't show the pointer picture | It is shown, and erased again by aquamarine. The proposed setting still helps |
| Unclear whether "auto" counts nouveau as NVIDIA | It doesn't (`Renderer.cpp`: the name must contain "nvidia") |
| Set `no_hardware_cursors = 1` with `hl.config` | Works at start-up; typed into the running desktop only together with `setcursor` |
| `hyprctl monitors` shows whether hardware pointers are in use | Not reliable: it says "true" on a screen that has no pointer chip |
| The halo is the bar's shadow | The bar has no shadow. It is the bright window below, and Lens |
| `misc:vfr = true` | Gone in Hyprland 0.57.2. Pictures are only drawn when something changes anyway: 0.33% of a core at rest |
| Wine: 773 MB download, 3 GB on disk | Fedora 45 today: `wine-core` 125 MB / 694 MB, `wine-mono` 78 MB / 311 MB, plus libraries. To be measured on the ISO in Phase 6 |
| `akmod-nvidia-580xx` for the GTX 1050 Ti | Exists (580.196.07) and builds for the ISO's kernel in about two minutes, in NVIDIA's closed variant as this card needs. Not installed, not run |

Not in the report: kernel 7.4 switches the atomic mode on for `nouveau`
([the change](https://ratatoskr.run/lkml/2026/08/17409811/t)). A crash at start-up was
[reported with it on exactly this chip](https://github.com/juv4uk/gp107-nvidia-re/issues/6) and repaired in 7.4-rc3, so
`nouveau.atomic=1` is no shortcut on today's 7.3.10. It also means that the owner's PC will change to the new display path
with a later update: the condition for B01 has to be checked at every start.

Other sources: [aquamarine's `Legacy.cpp`](https://github.com/hyprwm/aquamarine/blob/main/src/backend/drm/impl/Legacy.cpp),
[GTK's renderer setting](https://docs.gtk.org/gtk4/running.html), and the source code of Hyprland 0.57.2, GTK 4.24.2, Linux 7.3.10
and Mesa 26.3.3.

## 7. Speed: the numbers to beat

Virtual PC, the processor draws everything, so only comparisons count. While a 4 px dot keeps changing on the
screen (`tests/vm/repair/fps_probe.py`, 6 seconds each):

| | delivered glass | blur 8 px | low resource | solid |
|---|---|---|---|---|
| Hyprland, nothing else happens | 169% of a core | 68% | 21% | 25% |
| Launcher opens and closes: slowest 5% of pictures | 80 ms | 55 ms | 27 ms | 27 ms |
| Pointer along the dock: slowest 5% | 53 ms | 28 ms | 14 ms | 14 ms |
| Changing workspaces: slowest 5% | 50 ms | 53 ms | 14 ms | 14 ms |

At rest (Phase 4): shell 0.03%, Hyprland 0.33% of a core. Memory: shell 69 MiB, Hyprland 233 MiB (it draws in
software here), whole system 1.1 GB. **Nothing is measured on a real graphics card yet.**

## 8. Hardware profiles

| Graphics | Tested so far | Still needed |
|---|---|---|
| NVIDIA, open driver (GTX 1050 Ti) | Pointer: reproduced on the same display path. The rest: photos and videos | Phase 1 build on the owner's PC |
| NVIDIA's own driver, 580xx | The driver builds for the ISO's kernel | Installation on the owner's disk; can't run from the USB stick |
| AMD (`amdgpu`), Intel | Same display path as the virtual PC | A PC with such a card. The i7-2700K has Intel graphics of its own: if the mainboard has a video socket, the same PC can test Intel |
| No driver at all | Safe session (labwc) in the virtual PC | nothing |

A workaround is tied to the condition that needs it, never switched on for everyone.

## 9. Decisions for Phase 1

1. **Pointer.** (a) Recommended: Hyprland draws it wherever there is no atomic mode. (b) A corrected copy of
   aquamarine: cures the fault itself, but Mochi would have to maintain and rebuild a library with every update.
   (c) `nouveau.atomic=1`: not recommended, see 6.
2. **Rings and shadows.** (a) Recommended: `gl` by itself on `nouveau` only, plus a picture test in Settings > Graphics
   that shows the three ways side by side, stores the choice and explains it. (b) `cairo` at once: certainly correct
   pictures, but the processor does all the drawing. (c) Change nothing before the test on the real PC.

## 10. Result of this phase

| | |
|---|---|
| Completed | Baseline, inspection, 14 of the 18 entries reproduced or confirmed in the code, performance baseline in the virtual PC, driver build, checkpoint, film |
| Failed | Three of the new tests at first: a wrong field name, a wrong expectation about the pointer setting, a time-out while the test machine fetched its tools. Corrected and run again: all pass. One style error in a new test, corrected |
| Blocked | Five longer videos of the owner (over 10 MB, the limit of the connection to the online drive) |
| Untested | B02, B03, B06, B16 on the real card (B07 isn't a fault but a missing function); 580xx on a real PC; AMD and Intel cards |

Evidence: [`phase0/`](phase0/) (pictures, [logs](phase0/logs/)), tests in [`tests/vm/repair/`](../../tests/vm/repair/), film in
[`docs/video/`](../video/README.md). Runs: 51355259542 (bar, glass, windows, speed), 51357723980 (three ways to switch the
pointer setting on), 51360687916 (pointer with flicker measurement; Lens, windows).
