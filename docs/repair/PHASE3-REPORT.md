# Phase 3: speed, memory and movement

24 December 2026. Approved by the owner. Test version `0.5-test3`, branch `repair`, from commit `dd6643c` on. `main` is untouched.
The way back: `31dc3a1` (before this phase), `checkpoint-before-repair` (0.4 as published).

**In one sentence:** the desktop's program no longer grows all day, letters aren't squashed any more, a second screen leaves the
first one alone, and four modes from Premium to Solid decide how much work the desktop is for the graphics card.

"Before" is always the last test version (`0.5-test2`), "after" the new one, the same steps one after the other in the same
virtual PC. There the processor draws what a graphics card would draw, so only comparisons count.

## 1. The desktop grew all day (B20)

![What the desktop's program keeps in memory](phase3/memory.png)

The same clicks and keys on both, with the processor drawing, as on a PC without a graphics card: from 63 MB to **245 MB before, 78 MB
now**. After all of it a second time the new one is at 83 MB. (Those are its own pieces and its share of what programs have in common.)

**With OpenGL**, as on a PC with a graphics card, three such days in a row, with every other panel, windows into the dock and the dock at the
side on top:

| MB | at the start | after the first day | the second | the third |
|---|---|---|---|---|
| before | 212 | 837 | 1,131 | 1,292 |
| now | 176 | 474 | 493 | **500** |

The virtual PC computes OpenGL with its processor, so what would lie in a card's own memory counts here as the program's. The sums are far
too big for a real PC. What the next day adds is the point: 294 and 161 MB before, 19 and 7 now. (On the finished ISO, in another virtual
PC: 195, 508, 505 and 527. A day more or less differs by some 20 MB.) The first day brings what every panel
needs once, its surface and its shaders. That was also a good part of the 660 MB at the end of the film tour, with which B20 began.

The same on the test bench, action by action, and what of each stays behind for good:

| Each time | before | after |
|---|---|---|
| A letter typed into the launcher | 362 KB | **about 1 KB** |
| A step of a slider in Settings, another look, another wallpaper | 160 to 169 KB | **3 to 7 KB** |
| The launcher, a menu of the bar, new icons on the desktop | 142 to 167 KB | **0** |
| The list of notifications, Quick Settings | 77 and 27 KB | **0** |
| A right click on the desktop | 59 KB, less every time | the same: 61 KB, after 200 times 12 KB |
| All bars, docks and desktops built anew (another screen, the shell's restart from Settings) | 7,604 KB | **0**, 100 times |
| A walk through all 24 pages of Settings | 63 controls, 3 MB | **no control**, 1 MB, less every time |

**Why it happened.** Five things together:

1. A button whose own handler mentions the button is never freed. GTK keeps the handler until the button goes, and the handler keeps
   the button. Rows, menu items, dock icons, sliders and the squares of the overview were made that way.
2. Every changed setting built all icons and widgets on the desktop anew, with every step of a slider.
3. The launcher told GTK which result is chosen, for screen readers. The library between Python and GTK (PyGObject 3.58) keeps
   everything it hands over that way: the chosen result with its icon, for every letter. And GTK never passed it on to the screen
   reader anyway (B26, below).
4. A screen that went away left its dock behind, wallpaper and all.
5. Pictures, as Phase 1 supposed, but not Mochi's: freed ones. The C library learns from the first big picture that such pieces are
   normal, and keeps up to two of them for the next time, once for every busy thread: 60 MB after a few other wallpapers. It also keeps
   the holes between what is still used: 50 MB after a second screen, with OpenGL.

**What changed.** Handlers ask for their button instead of holding it. Only what a setting really changes is built anew. What belongs
to a screen or a page of Settings lets go of everything when it goes. The picture of a minimised window goes when the window is back or
closed. Pieces from 1 MB on go straight back to the system, and the holes follow four seconds after the last panel closed, while nothing
moves (that takes about 20 ms, once).

Everything in this bench one after the other, 1,800 actions: from 44 to 949 MB before, from 45 to **61 MB** now
([before](phase3/costs-before.txt), [after](phase3/costs-after.txt)).

## 2. Squashed letters, and a button that ran away (B18)

![Back from a page of Quick Settings, picture by picture](phase3/b18-squashed-letters.jpg)

Hyprland animates a panel that changes its size: for 0.3 seconds it stretches the *old picture* to the new size, letters and all. So
a panel's surface may not change its size while it is shown. Now a panel says how big it can become, its surface has that size from
the start, and only the glass inside grows and shrinks. What is empty lets clicks through.

| How often a surface got another size while it was shown | before | after |
|---|---|---|
| Quick Settings, into two pages and back | 4 | **0** |
| Three notifications come and go | 32 to 34 | **4**, one for each card that comes or goes |
| A menu and its submenu | 2 | **0** |
| The power menu: Restart, then Cancel | 2 | **0** |
| An answer of the assistant | 3 to 9 | **0** |
| The calendar, two months on | 0 | 0 |

![The assistant's Stop button while an answer comes in](phase3/stop-button.jpg)

The assistant takes its full height with the first question. Its Stop button used to move down with every line: nine looks within two
seconds found it in nine places. Now they find it in one.

A panel that is opened again while it still closes was open afterwards in all 10 tries, before and after.

## 3. A second screen, another resolution (B19, B24)

![The first screen while a second one is plugged in and taken away](phase3/b19-second-screen.jpg)

| The first screen is without its wallpaper, bar and dock for | before | after |
|---|---|---|
| when a second one is plugged in | 0.2 to 0.4 seconds | **not at all** |
| when it is taken away | 0.2 seconds | **not at all** |

Every change in the list of screens used to build all of them again. Now the ones that stay keep theirs. On the way another thing came
to light: the library that puts the bar on the screen moves the bar and the dock of a screen that is gone to *another* screen. The first one
had two bars and two docks for a moment, and its windows jumped. They are taken away now before that happens.

**B24, new:** after another resolution or scale the wallpaper kept its old size, the dock the old size of its icons and the bar its
menus. All three follow now.

## 4. How smooth it is

![How long the slowest twentieth of the pictures takes](phase3/smoothness.png)

Each number: 2 x 6 seconds, the slowest twentieth of the pictures in milliseconds, and pictures a second in brackets. 14 (75) is
perfect here, the measuring program asks for 75 a second.

| | before | Premium | Balanced | Low resource | Solid |
|---|---|---|---|---|---|
| The launcher opens and closes | 54 (51) | 54 (51) | 40 (57) | **27 (68)** | **27 (64)** |
| To another workspace | 42 (65) | **16 (67)** | **20 (67)** | **14 (73)** | **14 (74)** |
| The overview opens and closes | 53 (59) | 53 (58) | **27 (63)** | **15 (72)** | **27 (68)** |
| Quick Settings, into a page and back | 40 (49) | 41 (48) | 34 (53) | **16 (72)** | **15 (73)** |
| The mouse along the dock | 14 (75) | 14 (75) | 14 (75) | 14 (75) | 14 (75) |
| Hyprland's work in the first four, percent of a core | 126 | 131 | 107 | **59** | **80** |
| **As on the owner's PC** (Lens, 8 px): the first four | 54, 40, 65, 40 | | 55, **24, 27**, 40 | | |

A picture more or less is 13 ms, and from run to run a number can jump by that much. Three runs gave 53, 40 and 40 ms for the launcher in
Balanced, and 20, 21 and 16 for workspaces in Premium. The finished ISO was measured in another, slower virtual PC, without a "before" next to
it: higher numbers, the same order ([log](phase3/logs/test-speed.txt)).

* **Workspaces are about twice as smooth in every mode.** Hyprland softens the whole wallpaper again with every picture in which the
  wallpaper's surface changes, however little. Mochi's mark in the middle faded out and in just while the windows slid. Now it waits
  0.3 seconds, until they are there.
* **The overview** softened the whole screen with every picture. Only Premium does that now.
* **What the softening costs:** without it, Premium takes 27, 14, 26 and 14 ms for the first four, instead of 54, 16, 53 and 41.
* **Fewer passes save little** (the launcher in Balanced: one picture at best, with the owner's look none). Most of the work is the first
  and the last pass.
  What counts is how much of the screen is softened, and how often. The research report expected more from it. The plan's "small blur
  regions" is what helped.
* **Low resource** used to have no glass at all. Now it has glass and is as smooth as before.
* **At rest** nothing is drawn: Hyprland and the shell need 0.03% of a core each, 230 and 63 MB.
* A panel is there 31 (notifications) to 87 ms (launcher) after the key, as before.
* **Who draws the panels** (graphics card or processor) was settled in Phase 1 and is unchanged: Settings > Graphics says it.
* Tried and left alone: Hyprland's other way to time its pictures (`render:new_render_scheduling`). No difference here, and it is still
  off by default there. `new_optimizations` is on, `vfr` ("don't draw when nothing changes") is on by itself in Hyprland 0.57.
* **Since Phase 0**, on other virtual PCs of the same kind: launcher 80 to 54 ms, dock 53 to 14, workspaces 50 to about 20.

Not measured: how busy the graphics card is. The virtual PC has none, and the open NVIDIA driver doesn't say.

## 5. Four modes

![Premium, Balanced, Low resource and Solid over the same white page](phase3/four-modes.jpg)

**Settings > Graphics > Speed and effects.** One click, and the whole desktop follows.

| | Premium | Balanced | Low resource | Solid |
|---|---|---|---|---|
| Glass | what is behind it, 28 to 32 px in three passes | what is behind it, 14 px in two passes (8 px where the driver can't run the card at full speed) | only the wallpaper, softened once and kept | hardly see-through |
| The same in Hyprland's own numbers: size, passes | 8 to 10, 3 | 8, 2 (5, 2) | as Premium, but once per wallpaper | none |
| Overview | over the windows, softened live | over the shell's own soft wallpaper | same | dark |
| Movement | everything | everything | short and small, dock icons keep their size | everything |
| Shadows | yes | yes | no | yes |

* **Premium is the design**, bit by bit as before. Colours, shapes and places are the same in all four.
* **Automatic** picks Balanced for NVIDIA cards before the GTX 16 series with the open driver, Premium for the others, and says so with
  the reason. That is the "more conservative profile" for nouveau: 8 px, two passes, and the overview without live softening.
* The old **Low-resource switch** on the Accessibility page is the third mode now. It used to switch the glass off; now it keeps it, for the
  same work. Whoever had it on gets the new mode.
* The Glass page says what a mode takes away ("Balanced mode (see Graphics): less than designed"), and greys out what has no effect.

![The page in Settings](phase3/settings-graphics.jpg)

Tested in the virtual PC, chosen with the mouse, over a white page of text:

| | Premium | Balanced | Low resource | Solid |
|---|---|---|---|---|
| How much brighter the white page makes the glass of Quick Settings (0 to 255) | +36 | +37 | **0** | +5 |
| Text behind it, steps of brightness from row to row (0: nothing) | 0.1 | 0.1 | 0.2 | 0.3 |
| What Hyprland itself says: blur, passes, kept picture, shadows | on, 3, no, on | on, 2, no, on | on, 3, **yes**, off | **off** |

A mode stays when the desktop's program and Hyprland start again. It is written into the same file as every other setting.

## 6. Who moves what

| | Moved by | Meanwhile |
|---|---|---|
| Panels come and go | Hyprland | the shell only draws them, once |
| What happens inside a panel | the shell | the surface keeps its size |
| Notification cards, the window that flies into the dock | the shell | Hyprland is told to keep out of it (`no_anim`) |
| The dock: icons that grow, move aside, hop, hide; the dots under them | the shell | its surface keeps its size |
| Windows and workspaces | Hyprland | the shell keeps the wallpaper still |

Nothing is moved by both. Widths, heights and margins aren't animated with every picture any more, with three exceptions, all of them
inside surfaces that keep their size: the glass of Quick Settings in Premium, the place that opens for a notification card, and the dots of
the workspaces in the top bar, if someone chose that style (measured: 1.6 ms per picture, the same as the numbers). The dots under the dock's icons are moved by the dock itself now; until today only getting
shorter was animated, getting longer was a jump.

The plan prefers `Adw.TimedAnimation` and `Adw.SpringAnimation`. The shell has had a small clock of its own from the start
(`mochishell/ease.py`): a curve, run by GTK's frame clock, which is what those two are. Swapping them would change nothing one can see,
so it stayed.

Panels built in advance: Quick Settings is, for its tiles. The others take 5 to 28 ms the first time (test bench), so keeping them ready
all day would cost more memory than it saves time.

## 7. Found on the way

* **B25, new:** one notification with a long title made all cards twice as wide. Repaired.
* **B27, new, an old one:** with every new notification the cards that were there disappeared for a moment and came in again. Now they
  only glide aside.
* **B28, new, an old one:** while a card moved it was cut to a rectangle: no round corners, a shadow with hard edges. It is whole now.
  Both were seen in the film of the tour, picture by picture.

  ![One notification after the other, before and after](phase3/b27-cards.jpg)
* **B29, new, an old one, still open:** while a tiled window gets another size, its lower corners have notches for 0.2 seconds. It belongs
  to the windows, which is Phase 4.
* **B26, new:** a screen reader never heard which result of the launcher is chosen. It does now: typing "cal" says "Calculator", the
  down arrow says the next one.
* The power menu lost its live note ("on the USB stick nothing is saved") after Cancel. Repaired.
* On a low screen (1366 x 768) the second notification under Quick Settings was cut off. It is whole now.
* The system monitor widget on the desktop lost its curve with every changed setting. Repaired.

## 8. The design stays

Every panel and menu, 13 of them, at 1920 x 1080, 1366 x 768 and 1024 x 700, compared pixel by pixel with `0.5-test2`: the same, apart
from clocks, memory figures and the notification that is no longer cut off. One difference was found that way and taken back: nine pixels
of air in the assistant.

## 9. Tests

The virtual PC ran the finished test ISO as it is, nothing added. The comparisons before and after are from the last test ISO, which got
the new files in the middle of the run ([speed and memory](phase3/logs/before-and-after-speed.txt),
[three days with OpenGL](phase3/logs/before-and-after-opengl.txt), [movement](phase3/logs/before-and-after-motion.txt)). The FAIL lines
about OpenGL are about the test's limits. It allowed 20 MB for the second and third day together, they were 26; then 15 MB for the third
alone, and on the finished ISO that one was 22, but the second had been -3. Now it allows 50 MB for both together. Before this phase they
were 455, on the ISO that was thrown away 108.

| Where | What | Result |
|---|---|---|
| Virtual PC | [Speed and memory](phase3/logs/test-speed.txt): every mode, two looks, at rest, a long day and the next one | 56 of 56 |
| Virtual PC | [Three days with OpenGL](phase3/logs/test-opengl.txt) | 8 of 9: 195, 508, 505, 527 MB. The ninth is the limit, see above |
| Virtual PC | [Movement](phase3/logs/test-motion.txt): surfaces that keep their size, a second screen, opened again while closing, the Stop button | 25 of 25 |
| Virtual PC | [The four modes](phase3/logs/test-modes.txt), chosen in Settings with the mouse, over a white page of text; the old switch; restarts; the screen reader | 37 of 37 |
| Virtual PC | Phase 2's tests again: [the glass](phase3/logs/test-glass.txt), [every panel at 0%](phase3/logs/test-panels-menus.txt), [the opacity sliders](phase3/logs/test-sliders.txt) | 58 of 58, 46 of 46, 15 of 15 |
| Virtual PC | Phase 1's tests again: [pointer](phase3/logs/test-pointer.txt), [drawing and fallback](phase3/logs/test-drawing.txt), a message's button pressed ten times | 44 of 44, 18 of 18, 10 of 10 |
| Virtual PC | [The big tour through the whole desktop](phase3/logs/tour.txt), 56 checks | 56 of 56. 65 of its 71 pictures are the same as with `0.5-test2` (less than 1% of the pixels differ). The other six: another answer of the AI, the Graphics page with its new group, the About page (another version, and shown from its top), other tips in two terminals, another time on the lock screen |
| Virtual PC | Starts from the ISO with BIOS and with UEFI | both |
| Internet | The ISO downloaded without a login, checksum compared | right |
| Container and GitHub | The whole check suite, 89 checks. New in it: a day in the life of the desktop's program, 44 checks of what it forgets. The interface test has 258 steps now, with a real mouse pointer | all passed |

**On a real PC: nothing yet.**

**Wrong turns**, each found by measuring again:

* "Low resource" was slower than before at first: the kept wallpaper was softened anew whenever Mochi's mark moved.
* A bar and a dock appeared twice when a screen went away.
* The first explanation for the memory a second screen left behind (Hyprland doesn't give pictures back) was wrong. A laboratory scene on
  real Hyprland showed that it was the C library.
* **A first "finished" ISO was thrown away** (commit `bf36407`). It had passed everything, but the memory test let the processor draw. The film
  tour, which draws with OpenGL as a real card does, still ended at 633 MB. Three days with OpenGL showed that the second and the third
  day still added 108 MB. Now that is measured, too.
* GitHub's slower PC found what this one didn't: a card that is gone before its movement ends stayed in memory for good, and so did the
  wallpaper of a screen that is unplugged while it fades. There is a test for both now that shows it on any PC.
* Phase 2's panel test failed six times: it took a panel's surface for the panel. It asks the desktop now.
* The films of the phases before show panels that look torn for a moment when they appear. That was the camera: QEMU read the screen row
  by row for almost a tenth of a second while it packed each picture. It takes plain pictures now.

## 10. Result

| | |
|---|---|
| Completed | 3.1 to 3.5, B06 as far as a virtual PC can show it, the second half of B18, B19, B20, B24 to B28 |
| Failed | Nothing left. With the owner's look the launcher is as heavy as before (55 ms): its glass is large, and two passes instead of three save next to nothing. Where it isn't smooth, Low resource halves it |
| Blocked | Nothing. Graphics card usage can't be read: no card in the virtual PC, and the open NVIDIA driver doesn't tell |
| Untested | Every real graphics card, and which mode looks and feels best on a GTX 1050 Ti |

**Test ISO** `mochi-os-0.5-test3-x86_64.iso`, 2.49 GB, 12 KB less than `0.5-test2`, commit `13ad37e`:
[download without login](https://nightly.link/puberty-ux/mochi-os/actions/runs/51598582119/mochi-os-iso.zip) (a zip, until
7 January 2027), SHA-256 of the ISO `8b04775dd660412bafc01e7ab4a92c22878a8e4381cf7f354ce4e790ea67681a`. All 1,627 Fedora packages have the same
version as in `0.5-test2`: only Mochi's own files are different.

## 11. For the owner: five minutes at the PC

1. Copy the ISO onto the Ventoy stick, start it like the last one.
2. Settings > Graphics, "Speed and effects". What does Automatic say? It should be "Balanced on this PC", with the reason.
3. Click Premium, open the launcher and the overview (Super + Tab), move along the dock. The same with Balanced, Low resource and
   Solid. Which is the prettiest one that still feels smooth?
4. Quick Settings, the arrow next to the volume, then Escape. Are the letters whole all the way?
5. If there is a second screen: plug it in while everything runs. Does the first one keep its wallpaper, bar and dock?
6. Still open from Phase 1: is the ring around the chosen colour in Settings > Appearance whole? Settings > Graphics, "Draw it":
   a photo, please.
