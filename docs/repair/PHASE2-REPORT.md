# Phase 2: the glass

24 December 2026. Approved by the owner with a lowest opacity of about 15%. Test version `0.5-test2`, branch `repair`, from
commit `df0c331` on. `main` is untouched. The way back: `3339ee2` (before this phase), `checkpoint-before-repair` (0.4 as
published).

**In one sentence:** no bright strip, nothing sharp behind the glass at any opacity, the five looks as they were designed, and
the desktop gets quicker, because its most expensive piece of glass is now softened once per wallpaper instead of with every
picture.

"Before" is always the last test version (`0.5-test1`), "after" the new files, the same steps one after the other in the same
virtual PC. Brightness goes from 0 (black) to 255 (white).

## 1. The bright strip (B04)

| Light that a white window throws into the glass | before | after |
|---|---|---|
| Top bar, 15% solid, Frosted | +66 | **0** |
| Top bar, 15% solid, Lens | +47, and its lower edge glows by +39 even without any window | **0** |
| Top bar as designed, Frosted / Lens | +34 / +24, the edge by +20 | **0** |
| Dock, 15% solid, Frosted / Lens | +51 / +25 | **below 1** |

Dark windows did the same in black: the Welcome window took a fifth of the light out of the dock below it. Now the dock has its designed
colours with and without a window.

![The bar and the dock before and after](phase2/b04-bright-strip.jpg)

**Why it happened.** Not the shadow (the bar has none), as the research report supposed. Hyprland softens the finished screen, and
softening takes in what is next to the glass: the light of a window 14 px below the bar. The Lens style bends some more of it
into the edge. The setting meant for this (`xray`) was tried: it cures Frosted, but Lens ignores it.

**What changed.** Behind the top bar and the dock there is only the wallpaper. So Mochi shows it in them itself, already
softened. Nothing from outside can get in, whatever the style. A dock that hides comes out over windows; there Hyprland still
does it. One thing is different now: a floating window that is pushed under the bar or the dock doesn't shine through them any
more.

## 2. Seeing through (B05)

![The menu over the icons, before and after](phase2/b05-see-through.jpg)

| The sharpest edge behind the open Mochi menu | before | after |
|---|---|---|
| Opacity as designed | 2 | 1 |
| Half | **113** | 2 |
| 0% | **164** | 2 |

* **0% is the thinnest glass, not none**: 15% solid, the value the plan proposed. The sliders go from there to a solid panel. The looks
  themselves keep their values; only the numbers on the sliders read a little lower.
* **Thin glass stays frosted.** Hyprland was told not to frost anything below 45%. That limit now follows the slider. It was
  measured first: without any limit no shadow gets frosted, neither at rest nor in slowed-down pictures of a panel that opens.
* **Text stays readable.** Panels already got more solid over windows. Now they also do over the desktop's icons and the big
  "Mochi OS", as far as their text needs it. That is why the menu above doesn't look like 0%.
* Top bar, dock, launcher, Quick Settings, notifications and widgets have their own opacity, as before.

## 3. Sharp text behind Settings (B11), and behind everything else

Lens mixed 35% of the sharp picture into the glass. Now nothing: the lines of text behind the Settings window show with 0.05 of 255
instead of 0.37, the same as with Frosted.

It wasn't only Settings. To see what shines through a panel without its own words getting in the way, the same panel was opened over
a page of text and over an empty page, and one picture was taken away from the other. What is left came through the glass:

![What shines through three panels, 12 times stronger](phase2/panels-through.jpg)

| Sharp spots inside the panel, everything at 0% opacity | Lens before | now, both styles | the same place without a panel |
|---|---|---|---|
| Launcher | 13,130 | **0** | 85,836 |
| Quick Settings | 3,058 | **0** | 10,879 |
| Notifications / one that pops up | 650 / 572 | **0** | 2,281 / 939 |
| Calendar | 4,427 | **0** | 9,825 |
| Assistant | 1,096 | **0** | 4,280 |
| Power menu | 2,985 | **0** | 23,219 |
| List of shortcuts | 14,847 | **0** | 90,815 |

The menus of the right mouse button are another kind of surface (popups, 2.3). They need no rule of their own (`blur_popups`): GTK tells
Hyprland itself which part of them is glass. Over the desktop's icons the sharpest edge went from 19 and 24 to 5 and 6 with Lens;
Frosted had 7 to 8 before and has it now, and that is only the menu's own words on a soft light:

![What shines through the desktop's menu, 12 times stronger](phase2/menus.jpg)

What makes Lens *Lens* stayed: a thin layer of icy white, like milk glass, in every panel, the bar and the dock; and what is behind
Mochi's windows bends at their edges. At the edge of a surface Hyprland takes three times as much of that white, which was
the glow at the foot of the bar. The bar and the dock now get the thin layer only.

| Lens, how light it is (0 to 255) | before | after |
|---|---|---|
| Green and graphite: bar / dock | 35.5 / 60.4 | 36.0 / 60.6 |
| Pure Monochrome: bar / dock | 57.9 / 140.8 | 58.3 / 141.1 |

![Frosted and Lens, before and after](phase2/two-styles.jpg)

![Settings with Lens over a page of text](phase2/b11-sharp-through.jpg)

## 4. How strong the blur is (2.3)

The research report's starting values were measured before choosing, on the last test version, each strength with the same steps:

| Blur | Launcher opens and closes | Mouse along the dock | Seen through a menu |
|---|---|---|---|
| As designed (size 9, 3 passes) | 30 pictures a second | 29 | nothing |
| Size 4, 2 passes: the report's value for everybody | 42 | 44 | icons as soft spots |
| Size 3, 1 pass: the report's value for nouveau | 45 | 45 | **letters and icons** |
| **As designed, but bar and dock not softened by Hyprland** | **43** | **72** | nothing |

So it wasn't the strength that cost so much, but softening the bar and the dock again with every change near them:

* **Every ordinary card keeps the approved softness.** It costs no more than the weaker blur did.
* **NVIDIA cards before the GTX 16 series with the open driver get size 5, 2 passes** (8 px). That driver
  [can't run them at full speed](https://nouveau.freedesktop.org/PowerManagement.html). One pass isn't enough to hide text.
  Settings > Glass says so, and a value chosen there wins. Bar and dock look the same there too: the processor softens them once.

![Settings, Glass, on such a card](phase2/light-glass.jpg)

`new_optimizations` was and stays on. What GTK 4.24 asks for (`ext-background-effect-v1`) goes before the rules of
Hyprland 0.57.2, as the report supposed: read in its source and seen in the pictures.

## 5. Five small faults

| | Before | Now |
|---|---|---|
| B09 | A bar icon's hint lies on the title of the panel it opens | It makes way, and comes back when the panel is closed |
| B10 | Square corners stick out of a rounded card in Settings | The highlighted row follows the card |
| B17 | The open page's name is cut off at the end of Settings' list | Always whole, also when the window gets smaller |
| B18 | A page opened from the bar slides in over a piece of Quick Settings | It is there at once. (The squashed letters on the way back belong to Phase 3) |

![Before and after, enlarged](phase2/small-faults.jpg)

## 6. The design stays

Five looks, the bar and the dock compared pixel by pixel with Hyprland's own glass (red, green and blue):

| Look | average difference | the worst pixel |
|---|---|---|
| Green and graphite, Dark Graphite | below 1 of 255 | 2 |
| Pure Monochrome | below 1 | 4 |
| Soft Silver | below 1 | 3 |
| Colourful Glass | 1 | 6 |

![The dock in five looks, before and after](phase2/same-design.jpg)

The first try was up to 22 off on Colourful Glass. Now the width of the softening is calculated from the numbers in Hyprland's own
program for the graphics card, and colours change by the same formula.

**Only the glass is frosted** (2.1, 2.4): with Quick Settings open, a page of text is as sharp as before right beside the panel, in its
shadow, and everywhere else (99%). The bar's surface is 1280 x 40, the dock's 1280 x 164, a panel's as big as the panel and its
shadow. The invisible sheet that notices a click elsewhere covers the screen, but isn't softened.

## 7. What it costs

Virtual PC, the processor draws everything there. Three runs on three different machines, twice 6 seconds each, the old files
measured before and after the new ones:

| | before | after | with the lighter blur for old NVIDIA cards |
|---|---|---|---|
| Launcher opens and closes, pictures a second | 29 / 44 / 31 | **53 / 59 / 54** | 58 / 60 / 57 |
| Mouse along the dock, pictures a second | 30 / 45 / 30 | **74 / 75 / 74** | 74 / 75 / 74 |
| Hyprland's work while something small blinks | 200% / 142% / 200% of one core | **40% / 28% / 39%** | 32% / 24% / 30% |
| Hyprland's work, launcher | 222% / 197% / 223% | **117% / 97% / 109%** | 99% / 91% / 103% |
| Softening the wallpaper, once | by the graphics card, with every picture | 6 to 14 ms by the processor | the same |

Memory, both ISOs measured the same way (`tests/vm/repair/at_rest.py`):

| | 0.5-test1 | 0.5-test2 |
|---|---|---|
| A minute after the start, whole system | 987 MiB | 991 MiB |
| of that the desktop's program / Hyprland | 67 / 199 MiB | 68 / 200 MiB |
| After opening the launcher, Quick Settings, the calendar and Settings once | 1001 MiB | 1003 MiB |

Not measured: any real graphics card. No new package, no new program that keeps running.

## 8. Tests

The virtual PC ran the finished test ISO as it is, nothing added. The comparisons before and after are from the last test ISO, which got
the new files in the middle of the run ([glass](phase2/logs/before-and-after.txt),
[panels and menus](phase2/logs/before-and-after-panels-menus.txt)). The three FAIL lines in these two files are mistakes of the tests, not
of the glass, and were corrected before the runs below: one expected a word where Hyprland answers with a number, two had the mouse
pointer inside the piece of the picture they measured.

| Where | What | Result |
|---|---|---|
| Virtual PC | [The glass](phase2/logs/test-glass.txt): strip, seeing through, both styles, Settings, panels, shadows, a dock that hides, a second screen, other wallpapers, the lighter blur | 58 of 58 |
| Virtual PC | [Every panel and the menus of the right mouse button at 0%](phase2/logs/test-panels-menus.txt) | 46 of 46 |
| Virtual PC | [The opacity sliders, dragged from end to end with the mouse](phase2/logs/test-sliders.txt) | 15 of 15 |
| Virtual PC | Phase 1's tests again: [pointer](phase2/logs/test-pointer.txt), [drawing and fallback](phase2/logs/test-drawing.txt), a message's button pressed ten times | 44 of 44, 18 of 18, 10 of 10 |
| Virtual PC | [The big tour through the whole desktop](phase2/logs/tour.txt), 56 checks | 56 of 56. 65 of its 71 pictures are the same as with `0.5-test1` (less than 1% of the pixels differ). The other six: another answer of the AI, other tips in two terminals, another time on the lock screen, the Graphics page with its facts already filled in, and the dock under the Welcome window, no longer darkened by it |
| Virtual PC | Starts from the ISO with BIOS and with UEFI | both |
| Internet | The ISO downloaded without a login, checksum compared | right |
| Container and GitHub | The whole check suite, 88 checks; the interface test (235 steps with a real mouse pointer) also with the processor kept busy on purpose | all passed |

**On a real PC: nothing yet.**

## 9. Found on the way

* **Repaired:** on a slow start the bar can be drawn before the desktop has a size. Its glass would have stayed empty for good.
* **Repaired:** with the notifications set thinner than Quick Settings, they would have lost their frosting: both are on one surface.
* **Repaired, old:** with the dock at the side, a minimised window flew 40 px too high.
* **A test tool that lost clicks.** On a busy PC the assistant's Stop button didn't react, but only in the test: its tool plugged in a new
  mouse for every single click. The test now has a mouse of its own that stays (`tests/mouse.py`).
* **B23, new, an old fault:** hold a slider for a second before you move it, and it follows only a quarter of the way, as if it were
  stuck. That is GTK's fine adjustment, the same in every GTK app. The film tour ran into it, because its drags began in slow motion and
  the virtual PC was busy; its check was too soft to complain. The tour sets off at once now, its check asks for more, and the opacity
  sliders have a test of their own. Proposal for Phase 5: fine adjustment only with the Shift key.
* While the assistant answers, its panel grows and the Stop button moves down with it. Belongs to Phase 3 (panels that keep their size).
* The source of the Hyprland package is in the middle of a rebuild for a newer library: `0.57.2-5` is there, a part that fits it
  (`hyprtoolkit`) isn't yet. So the ISO has the same Hyprland as the last one (`0.57.2-4`).
* Fedora's new `ntfs-3g`, which reads Windows disks, brings two small packages along (`hwinfo-libs`, `libx86emu`). Mochi added none.

## 10. Result

| | |
|---|---|
| Completed | 2.1 to 2.5, B04, B05, B09, B10, B11, B17, the first half of B18 |
| Failed | Nothing left. On the way: the first try at the dock's colours; a version in which Lens looked just like Frosted (seen before the ISO was built); several tests that measured in the wrong place, each found by looking at the pictures |
| Blocked | Nothing |
| Untested | Every real graphics card: speed, and whether 8 px of blur is pretty enough on a GTX 1050 Ti |

**Test ISO** `mochi-os-0.5-test2-x86_64.iso`, 2.49 GB, 3 MB more than `0.5-test1`, commit `482d2ae`:
[download without login](https://nightly.link/puberty-ux/mochi-os/actions/runs/51508564959/mochi-os-iso.zip) (a zip, until
7 January 2027), SHA-256 of the ISO `5b0ecdcf5fe9d0c4fd57ecb0620a72dec538a1a0c99299aeb923c83227dcd4e4`. The same Hyprland, kernel and
graphics drivers as in `0.5-test1`; ordinary Fedora updates are newer (NTFS disks, virtual machines, SELinux rules and others).

## 11. For the owner: five minutes at the PC

1. Copy the ISO onto the Ventoy stick, start it like the last one.
2. Settings > Glass, "Top bar", Opacity to 0%, with a white window open. No strip at the bar's foot? The same with "Lens".
3. "Everything", Opacity to 0%, then click the hand at the top left. Are the words easy to read?
4. Settings > Glass says "Blur, whole desktop: 8 px" and that this card is slow with its open driver. Open the launcher, move along the
   dock. Then set the blur to 30 px and do it again. Which one do you want to keep?
5. Still open from Phase 1: is the ring around the chosen colour in Settings > Appearance whole? Settings > Graphics, "Draw it":
   a photo, please.
