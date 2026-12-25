# Phase 4: windows into the dock and back

24 December 2026. Approved by the owner. Test version `0.5-test4`, branch `repair`, from commit `2661be1` on. `main` is untouched.
The way back: `201b636` (before this phase), `checkpoint-before-repair` (0.4 as published).

**In one sentence:** a window you minimise flies into its icon and comes back to exactly the place it had, on its workspace and its
screen, also when three of them share the screen; and the genie is there for whoever wants it, as an experiment and without a plugin.

"Before" is always the last test version (`0.5-test3`), "after" the new one, the same steps one after the other in the same
virtual PC. There the processor draws what a graphics card would draw, so only comparisons count.

## 1. Where windows come back (B08)

![One of three windows side by side, away and back](phase4/b08-one-of-three.jpg)

How far the worst edge is off, in pixels:

| Minimised, and brought back | before | after |
|---|---|---|
| A window alone on its workspace, a floating one, a maximised one, full screen, an older one (X11) | 0 | 0 |
| A pinned one (it stays on every workspace) | couldn't be minimised | 0 |
| One of three side by side | 332, and the others moved too | **0** |
| Each of the three, one after the other | 633 every time | **0** |
| All three, back in another order | 633 | **0** |
| All three within a quarter of a second, and all back at once | 633 | **0** |
| Minimised while it still grows into the place of another one | not tried | **0** |
| Minimised on workspace 1, brought back from workspace 2 | on workspace 2 | **0**, and the screen goes back to 1 |
| Two on workspace 1 and two on 3, brought back from 4 | all four on 4 | **0**, two on 1 and two on 3 |
| Minimised on the second screen, brought back from the first | on the first, spread over all of it | **0**, on the second |
| Its screen is unplugged meanwhile | on the other screen | on the other screen, all of it in sight |
| The desktop's program starts anew meanwhile | on the wrong workspace | **0** |
| Hyprland reads its setup again meanwhile | not tried | **0** |
| The desktop's program doesn't run at all | not tried | Super + M still works, and back: **0** |
| 16 changes of mind within two seconds | not tried | **0**, and nothing stays on the window |

**How.** Hyprland has no "minimise". A minimised window waits on a hidden workspace, as before. New is that Hyprland itself writes on the
window where it belongs, at the moment it goes: workspace, screen, place, size, full screen, pinned, and beside which windows it was tiled.
(The plan asked for the window's address, workspace, monitor and state. It is all there.) The note goes with the window: the desktop's
program can start anew, Hyprland can read its setup again, and when an app closes, its note is gone too.

**Tiles** are the difficult part. Hyprland decides by the mouse and the keyboard where a new tile goes, and nobody can ask it how the
tiles belong together. So Mochi reads that from the places of all windows before one leaves, and takes it along.

* Up to four side by side come back exactly, in any order (in a pretend Hyprland: 400 of 400 layouts each; with four whose sizes were changed
  by hand, 398 of 400).
* Of five on one workspace every fifth comes back beside another neighbour, of six every fourth. Hyprland can put a window beside one other
  window, not beside a group of them.
* The app inside notices one change of its size instead of six: it isn't made as big as the screen any more while nobody sees it.

## 2. How it looks (B07, B30)

![A window into the dock, picture by picture](phase4/b30-seen-twice.jpg)

Before, the window was there twice: its picture flew off, while the window itself still stood there and faded. Now its picture lies down exactly
over the window first. When it is on the screen, the window goes, and the picture gets smaller, flies into its icon and is gone there.
On the way back the window goes to its place first, unseen, so the others make room; the picture flies there, and the window appears under
it. Nobody sees the change: round corners, the fine line, the shadow and the glass are on the picture, too.

* **380 milliseconds** into the dock, **360** back (the plan: 300 to 450), slower or faster with the speed in Settings > Motion.
* Clicked again while it flies, it **turns round where it is**.
* It is a picture, not a plugin. If there is no picture, no graphics card, or movement is off (Reduce motion, Low resource), the window
  fades, and comes back to its place all the same.
* Super + M, the dock, the Window menu and the buttons of Mochi's own apps all go this way.

## 3. The genie, an experiment

![The genie, picture by picture](phase4/genie.jpg)

**Settings > Motion > Minimise > Genie.** The same picture, cut into 48 strips that are bent into a funnel, in 440 milliseconds. It works with the
dock at the bottom, at the left, at the right and hidden. Fly is what everybody gets.

The plan names two ways: a plugin for Hyprland, or a picture that is bent. A plugin has to be built for exactly the installed version of Hyprland.
With every update of Fedora it can stop working, and a faulty one takes the whole desktop with it. This is the second way: it needs only GTK, nothing has
to match, and it never touches the window itself. If bending fails, windows fly the plain way from then on (tested).

## 4. Corners with notches (B29)

![The lower right corner while a window gets smaller](phase4/b29-corners.jpg)

Mochi's own stylesheet told apps to round their corners in tiles, too. While the window was still bigger than the app's new picture, that round
corner stood in the middle, with the wallpaper behind it. Now apps round only windows that float; Hyprland rounds the others, as it did anyway.

## 5. Found on the way

* **B31, new:** Alt + Tab after minimising opened the hidden workspace with everything minimised over the screen. Now it goes to
  the window before. A minimised one stays where it is, unless it is the only other one: then it comes back.
* **B32, new:** an app with a single window (Settings) that was opened again while it was minimised, or on another workspace: nothing
  happened. Now it comes to the front. Only right after a person opened it; an app can't push itself forward.
* **B33, new:** grim, the program that takes pictures of windows, crashes when a window changes its size at that moment (three or four times in
  every test run). The desktop takes the picture itself now, and tells a window that is still growing to keep still. The overview still
  uses grim.
* **B34, new, an old one:** a click on the dock that brings a window threw the mouse pointer off the dock, into the middle of that window.
  The next click went there, too: a second click on the dock without moving the mouse was lost. That is Hyprland's habit. Now the
  pointer stays where your hand left it. Only when it would lie over *another* window it still goes along, because that window would take the
  keyboard back with the next movement. Alt + Tab is as it was.
* **B35, new, an old one:** a double click on the dock started an app twice, for example two terminals. Now it starts once, and after a double
  click the app is there, whatever it was before: not running, minimised, behind others or in front.
* A window that was minimised with two others side by side was given the size of the whole screen while nobody saw it, and drew itself anew.
* **Not possible:** the minimise button that some apps draw themselves (for example Discord). Hyprland 0.57 drops that request, it never reaches
  anybody. That is why GTK apps show only Close. Super + M, the dock and the Window menu work for every app.

## 6. Speed and memory

Three times there and back, 6 seconds, twice in each of eight runs that had both versions in the same virtual PC. The middle value, and from
where to where they went. The measuring program asks for 75 pictures a second:

| | before | Fly | Genie |
|---|---|---|---|
| The slowest twentieth of the pictures took, in milliseconds | 40 (27 to 52) | **27** (26 to 29) | **27** (26 to 29) |
| Pictures a second | 60 (50 to 65) | 60 (53 to 66) | 62 (47 to 69) |
| Work for one flight, milliseconds of a processor core: Hyprland + the desktop's program | 2,290 to 2,520 + 430 to 480 | 1,630 to 1,840 + 1,000 to 1,230 | |

* The finished ISO alone, two runs on slower machines at GitHub: 48 to 55 pictures a second, the slowest twentieth 27 to 40 ms.
* **The work is the same**, 2.6 to 3 seconds of a processor core, because the processor plays the graphics card here. A part of it moved from
  Hyprland to Mochi's own program. A real card does nearly all of it.
* **From the key to the first movement** it takes 60 to 95 ms in the virtual PC (before: 75 to 120). On the way back it is 90 to 120 instead of
  about 15, because the picture is taken first now.
* **A picture of a window** takes 19 to 25 ms, with grim it was 23 to 30, and that had to be unpacked. While a window still grows, Hyprland refuses.
  Asking again and again took up to 283 ms and gave a half-grown picture. Now the window gets its new size at once, and it takes 25 to 84 ms.
* **The first genie of a session** comes later: its programs have to be loaded onto the graphics card (0.65 seconds on the test bench, where the
  processor plays the card). At first Mochi gave up after 0.7 seconds, and the window just faded. Now it waits.

**Memory: nothing stays behind.** What only the desktop's program holds, in MB, with everything OpenGL keeps, half a minute after the last flight,
both versions in the same virtual PC ([log](phase4/logs/test-memory.txt)):

| Times there and back | 0 | 12 | 24 | 48 | 96 | 144 | 192 |
|---|---|---|---|---|---|---|---|
| before | 127 | 161 | 160 | 166 | 167 | 166 | 166 |
| after | 126 | 147 | 162 | 163 | 136 | 146 | 148 |

After 384 times it is 141 ([log](phase4/logs/test-memory-384.txt); for that test the program also wrote down what the C library has really given out:
184 MB after 12 times, 156 after 384).

## 7. The design stays

Bar, dock, panels, colours and icons weren't touched. New to see are the flight, the row "Minimise" in Settings > Motion, and corners that are whole.
Nobody sees the change from a window to its picture: in the same places of Settings, a window of glass, the colours of both differ by less than half a
step of 255 (measured with Premium, with Balanced and 8 px as on the owner's PC, and with Solid).

## 8. Tests

The virtual PC ran the finished test ISO as it is, nothing added. The comparison before and after is from the last test ISO, which got the new
files in the middle of the run ([log](phase4/logs/before-and-after.txt)).

| Where | What | Result |
|---|---|---|
| Virtual PC | [Windows](phase4/logs/test-windows.txt): one, two and three side by side, two workspaces, two screens, unplugged, restarts, quick hands, clicks and double clicks, the pointer, the genie at every side, Settings, a sharp screen (1.25), the modes, speed, memory | 84 of 84 |
| Virtual PC | [Before and after](phase4/logs/before-and-after.txt), the same scene, and what the old version did | 132 of 132 |
| Virtual PC | [Memory](phase4/logs/test-memory.txt): 192 times there and back, both versions, and [384 times](phase4/logs/test-memory-384.txt) the new one | nothing stays behind |
| Virtual PC | [A laboratory](phase4/logs/laboratory.txt) at the start of this phase, with real Hyprland: what it answers, when a window can be seen, what an app notices | 37 of 37 |
| Virtual PC | Phase 3's tests again: [speed and memory](phase4/logs/test-speed.txt), [three days with OpenGL](phase4/logs/test-opengl.txt), [movement](phase4/logs/test-motion.txt), [the four modes](phase4/logs/test-modes.txt) | 127 checks, all passed |
| Virtual PC | Phase 2's tests again: [the glass](phase4/logs/test-glass.txt), [every panel at 0%](phase4/logs/test-panels-menus.txt), [the opacity sliders](phase4/logs/test-sliders.txt) | 119 checks, all passed |
| Virtual PC | Phase 1's tests again: [pointer](phase4/logs/test-pointer.txt), [drawing and fallback](phase4/logs/test-drawing.txt), [a message's button pressed ten times](phase4/logs/test-press-often.txt) | 66 checks, all passed |
| Virtual PC | [The big tour through the whole desktop](phase4/logs/tour.txt), 71 pictures compared with the last version's | 56 of 56. The only difference in the design is the new row in Settings > Motion |
| Virtual PC | Starts from the ISO with BIOS and with UEFI | both |
| Internet | The ISO downloaded from GitHub, which needs a login, checksum compared | right |
| Internet | The same without a login, through nightly.link | right on 25 December, 09:15 UTC. The evening before, that service was down |
| Container and GitHub | The whole check suite, 91 checks, twice here and once on GitHub. New in it: a pretend Hyprland that tries thousands of layouts of windows, and 84 checks of flying windows with the real desktop program, however busy the PC is | all passed |

**On a real PC: nothing yet.**

**Wrong turns**, each found by measuring again:

* The first genie was drawn with straight strips: its edges had teeth. Now every strip is bent like a piece of a perspective drawing, and the next
  one begins where it ends (0.0004 pixels apart).
* The first genie of a session just faded: Mochi gave up before the graphics card's programs were loaded.
* An older timer could end a newer flight, when somebody changed his mind twice within a second.
* The see-through sheet on which windows fly stayed in memory for good, 28 MB. It goes after ten seconds now.
* grim crashed in every run, before and after. That led to B33.
* On the finished ISO [one check of 83 failed at first](phase4/logs/test-windows-first.txt): a window was missing. It was the calculator's little hint, which is a window of its own for an
  X11 app, and it goes when the app goes. The test had left the pointer on a button. Now it rests beside the app (B36, for Phase 6).
* The first long memory test said that 26 MB stay behind. The virtual PC stops every command after 90 seconds, so the desktop was weighed eight
  seconds after the last flight instead of thirty, with the sheet still there. After a real rest nothing stays.
* Two clicks on the dock were lost in one of the runs. My test had not moved the mouse in between. Looking for the reason led to B34, which is as old as Mochi.
* I first believed that the old version sent a minimised app off again after a double click. It didn't; this phase's quicker way back would have. Now
  nothing does.

## 9. Result

| | |
|---|---|
| Completed | 4.1 the default flight, 4.2 minimise and restore with every case of the plan, 4.3 the genie as an experiment. B07, B08, B29 to B35 |
| Failed | Nothing left. Of five or six windows side by side, every fifth or fourth comes back beside another neighbour (section 1) |
| Blocked | The minimise button that an app draws itself: Hyprland 0.57 doesn't pass it on |
| Untested | Every real graphics card: is it smooth on a GTX 1050 Ti with the open driver? |

**Test ISO** `mochi-os-0.5-test4-x86_64.iso`, 2.49 GB, 20 KB more than `0.5-test3`, commit `2a1b77c`:
[download without login](https://nightly.link/puberty-ux/mochi-os/actions/runs/51649413011/mochi-os-iso.zip) (a zip, until
7 January 2027), SHA-256 of the ISO `231540ef0a24f51ed011f16c8b60bd8595b6d8c9ae47bb303aafacf4dbbfc140`. All 1,627 Fedora packages have the same
version as in `0.5-test3`: only Mochi's own files are different.
That service was down on the evening of 24 December and works again since. The same file from GitHub itself, with a login: open
[the build](https://github.com/puberty-ux/mochi-os/actions/runs/51649413011), go down to "Artifacts", `mochi-os-iso`.

## 10. For the owner: five minutes at the PC

1. Copy the ISO onto the Ventoy stick, start it like the last one.
2. Open the terminal (Super + Enter) and press Super + M. It should fly into its icon. Click the icon: it flies back. Smooth? Does anything flash?
3. Open three windows side by side, minimise the middle one, bring it back. Is everything where it was?
4. Minimise a window, go to workspace 2 (Super + 2), click its icon. The screen should go back to workspace 1.
5. Does the mouse pointer stay on the dock when you click an icon there?
6. Settings > Motion > Minimise > Genie, then Super + M. Which one do you keep, Fly or Genie?
7. Still open from Phase 3: what does Settings > Graphics say under "Automatic", and which mode is the prettiest one that feels smooth?
