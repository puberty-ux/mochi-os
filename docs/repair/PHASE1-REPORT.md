# Phase 1: pointer, rings and shadows, fallback

23 December 2026. Approved by the owner with both recommended choices of the [audit](PHASE0-AUDIT.md#9-decisions-for-phase-1).
Test version `0.5-test1`, branch `repair`, from commit `4e84145` on. `main` is untouched. The way back: `50a9abc` (before
this phase), `checkpoint-before-repair` (0.4 as published).

**In one sentence:** the pointer is repaired and proven in a virtual PC with the same old display method as the owner's
card; rings and shadows are changed to the most promising way, which only the owner's own card can confirm; and when
drawing goes wrong, Mochi now notices, says so and has a way out.

## 1. The pointer (B01)

| | 0.4 | now |
|---|---|---|
| 14 s of slow movement while a 4 px dot keeps changing | erased 45 times, **gone 94% of the time** | **erased 0 times** |
| The same with the setting turned back by hand | | erased 45 times: the repair is what cures it |

What changed: `mochi-session` asks every graphics card before Hyprland starts whether it takes changes in one go
("atomic"), with the same question Hyprland's display library uses. Only where a card with a screen says no, Hyprland draws
the pointer itself (`cursor:no_hardware_cursors = 1`). Everybody else keeps the old value. The rule asks for the fault's
cause, not for a driver's name: when kernel 7.4 gives `nouveau` the new display method, the card's own pointer comes back
by itself. `WLR_NO_HARDWARE_CURSORS` isn't used.

Looked for in the picture, pixel by pixel (all 121 pixels of the arrow, three pictures each time):

| Situation from the plan | Pointer in the picture |
|---|---|
| Resting, button held down, clicking | yes, 100% |
| Launcher opens and closes, mouse not moved | yes, 100% |
| Menu opens under it and closes, mouse not moved | yes, 100% |
| Resting on the clock until its hint appears; a click opens the calendar | yes, 100% |
| Resting on the dock while the icons grow | yes, 100% |
| Changing workspaces and back, mouse not moved | yes, 100% |
| Another shape (text mark), another size, and back | yes |
| Over to a second screen and back, second screen unplugged | yes, 100% at three places, and nothing left behind on the first screen |
| Settings: "The graphics card", "Automatic", with and without a new login | takes effect at once, checked in Hyprland |

![The pointer in five situations, and a screenshot without it](phase1/pointer-stays.jpg)

Checked with `hyprctl getoption`, Hyprland's log ("falling back to legacy") and the virtual card's own record of orders.

## 2. Rings and shadows (B02, B03)

**What is known:** GTK chooses Vulkan by itself ([its own words](phase1/logs/gtk-renderer.txt)). On the owner's photos exactly
the pieces are missing that a small program on the graphics card should draw. Mochi now asks GTK for **OpenGL**, before
Hyprland starts, but only on `nouveau` with an NVIDIA card older than the GTX 16 series. NVIDIA's own driver, AMD and Intel
keep GTK's choice. Zink isn't forced anywhere.

**What isn't known:** whether OpenGL cures it on a GTX 1050 Ti. A virtual PC has no such card. There is a precedent with
another card's Vulkan driver (Intel's old one, 2025): GTK apps came out corrupted, and
["any GSK_RENDERER other than vulkan"](https://bugzilla.redhat.com/show_bug.cgi?id=2370693) was the way out. About exactly this
NVIDIA generation nothing was found.

![The same rings drawn three ways](phase1/three-ways.jpg)

Compared pixel by pixel in the test container (Settings, the bar, the dock, Quick Settings, the launcher and
`gtk4-widget-factory`, each drawn by the processor, with OpenGL and with Vulkan): no pixel of the colour buttons, rings, look
cards, switches and window corners is clearly off. The differences are the edges of letters, and the outermost pixel column
of dock icons whose edge lies between two pixels; neither can be seen.

That is why there is a **picture test** (Settings > Graphics, "Draw it"): it draws rings, shadows and corners all three ways on
the PC it runs on, compares each with the processor's picture and shows them next to each other. With nine kinds of faults put
in on purpose, each at two screen scales, it found all of them, and raised no false alarm. The owner's fault, imitated:

![A fault put in on purpose, recognised](phase1/fault-recognised.jpg)

## 3. When drawing goes wrong

| The plan asks for | Now |
|---|---|
| Detect the failure | Two crashes of the desktop within two minutes; a wrong picture in the picture test (runs once by itself per driver version where Mochi changed the way of drawing); a way that can't start |
| Log the problem | `~/.local/state/mochi/session.log` and "What Mochi noticed" in Settings, each with its reason |
| Offer the supported fallback | After crashes the next safer way (Vulkan, OpenGL, processor) and a message that stays until you react, with a button to Settings; there "Use this" under each picture and "Switch now", without a new login |
| Preserve the previous working configuration | A person's choice is never overwritten. What crashed is only left out until the driver, Mesa, GTK or the kernel changes. "Restore defaults" |
| Never prevent the start | Tests with a missing, hanging, crashing tool, a full disk and a broken memory file: the desktop starts every time. If Hyprland can't start: safe graphics, as before |

![The message after two crashes](phase1/message.jpg)

## 4. What it costs

Virtual PC, the processor draws everything there, 6 seconds each:

| Moving the mouse | pointer by the card | pointer by Hyprland |
|---|---|---|
| over the desktop: work of Hyprland | 89% of one core | 90% |
| pictures a second; the slowest 5% take | 59.2; 16.7 ms | 59.1; 16.8 ms |
| along the dock, icons growing: work of Hyprland | 149% of one core | 152% |
| pictures a second; the slowest 5% take | 42.3; 33.7 ms | 41.7; 34.9 ms |

Memory, both ISOs measured the same way (`tests/vm/repair/at_rest.py`):

| | 0.4 | now |
|---|---|---|
| A minute after the start, whole system | 989 MiB | 987 MiB |
| of that the desktop's program / Hyprland | 66 / 200 MiB | 67 / 199 MiB |
| After opening the launcher, Quick Settings, the calendar and Settings once | 994 MiB | 1001 MiB |

Not measured yet: anything on a real graphics card. The question before the start takes 0.03 seconds. No new package, no new
program that keeps running.

## 5. Tests

The virtual PC ran the finished test ISO as it is, nothing added.

| Where | What | Result |
|---|---|---|
| Virtual PC | [Pointer](phase1/logs/test-pointer.txt): everything in the table above | 44 of 44 |
| Virtual PC | [Drawing and fallback](phase1/logs/test-drawing.txt): picture test, "Switch now", new login, two crashes, message, a fault on purpose | 18 of 18 |
| Virtual PC | The message's button pressed ten times | 10 of 10 |
| Virtual PC | The big tour through the whole desktop, the same 56 checks as for 0.4 | 56 of 56. 65 of its 71 pictures are the same as in 0.4 (less than 1% of the pixels differ); the other six show another time, another answer of the AI, or a movement caught a moment earlier or later |
| Virtual PC | Starts from the ISO with BIOS and with UEFI | both |
| Container and GitHub | The whole check suite: programs, settings, session start, interface test with a real mouse, packages, scripts | all passed |
| Internet | The ISO downloaded without a login, checksum compared | right |

**On a real PC: nothing yet.**

## 6. Found on the way

* A mistake of this phase, found by the virtual PC and corrected: after choosing "The graphics card", logging out and in, and
  going back to "Automatic", the pointer flickered again until the next login.
* The page said "Not on this card" and with that hid a fault it had found. Corrected.
* A side effect of the repair: a pointer drawn by Hyprland is part of every picture of the screen, so screenshots would
  suddenly have contained it. `mochi-screenshot` now hides it for the moment of the shot (between 0.4 and 1.6 seconds in the
  virtual PC's runs), and it comes back even if the tool is killed. Recordings always had the pointer in them; the window
  overview never.
* The message after a crash left after 5 seconds, the longer one was cut off. Now they stay until you react, and fit.
* **B21, B22 (old faults of 0.4, repaired here because the message needs them).** One press on the message's button got lost
  in one of three runs. Pressing it again and again in the virtual PC showed two reasons. The notification service forgot
  *important* messages after 15 seconds too, also "battery almost empty": one line in its settings, now they stay. And the
  buttons on notification cards could stay deaf on a slow PC or with slow animations, because the clickable area was
  measured by the clock instead of when the card had unfolded; now it follows the card, as the panels already did.
* **B19 (new, not from this phase):** when a second screen is plugged in, the wallpaper, bar and dock of the *first* screen are
  built again as well; it was black for about 3 seconds in the virtual PC. Belongs to Phase 3.
* **B20 (new, not from this phase):** the desktop's own program grows from about 70 MB to 660 MB during the film tour, in
  0.4 too. Belongs to Phase 3.
* Today the package source of Hyprland is in the middle of an update (a new library is there, Hyprland itself isn't rebuilt
  yet). The ISO takes the last set that fits together, the same versions as 0.4. The check that stopped at this now only
  mentions it, and still stops when something really can't be installed.

## 7. Result

| | |
|---|---|
| Completed | 1.1 pointer: detection, repair, setting, tests. 1.2 the change to OpenGL and the comparisons. 1.3 fallback, message, picture test |
| Failed | Nothing left. On the way: the two mistakes above, and three tests that measured in the wrong place |
| Blocked | The effect on B02 and B03: needs a GTX 750 to GTX 10 with the open driver |
| Untested | Every real graphics card. Two real monitors |

**Test ISO** `mochi-os-0.5-test1-x86_64.iso`, 2.49 GB, 50 kilobytes more than 0.4, commit `459735d`:
[download without login](https://nightly.link/puberty-ux/mochi-os/actions/runs/51407768739/mochi-os-iso.zip) (a zip, until
6 January 2027), SHA-256 of the ISO `ba02781452b24a64b97f38e3d87d914a640e6c1520a203ae442d4b3eb1842318`. The same 1625 packages as
0.4 with the same Hyprland, kernel and graphics drivers; only ordinary Fedora updates are newer (Firefox 162.0.2 and others).

## 8. For the owner: five minutes at the PC

1. Copy the ISO onto the Ventoy stick, start it like the last one.
2. Right-click on the desktop, open menus and Quick Settings, move the mouse slowly. Does the pointer ever disappear?
3. Settings > Appearance: is the ring around the chosen colour whole?
4. Settings > Graphics, "Draw it": a photo of the three pictures and the words below them.
5. Only if the rings are still broken: "Use this" under "The processor", then "Switch now". Better?

Whatever the answer is, it settles B02 and B03: OpenGL is right and stays, or the processor draws on this card until the
driver is repaired.
