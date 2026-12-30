# Phase 7: everything tested again

28 December 2026. Test version `0.5-test8`, built from commit `85a7856`; branch `repair`, from commit `6f94c19` on. `main` is untouched. The way back: `6f94c19`,
the end of Phase 6.

**In one sentence:** the whole list of the plan was gone through once more, this time with what nobody had tried before (restarts, sleeping, crashes, a full disk,
real files, a disk with Windows on it), and that brought 18 bugs to light, all of them repaired; what only a real PC can say is listed below, not hidden.

## 1. The list, point by point

"Again" means: the tests of the earlier phases, run once more on the finished ISO. "New" means: nobody had looked there before.

| | Tested how | Result |
|---|---|---|
| **Desktop** | | |
| Hyprland's start | Again; new: with a typo in one's own file, with every file of Mochi's filled with rubbish, on a disk without a free byte, after a crash | Works. It didn't after a typo (B78) and after a crash (B79) |
| labwc's start (safe session) | Again; new: when Hyprland can't start, when it crashes three times, with the same person's settings | Works. It didn't come any more when Hyprland couldn't start (B80) |
| Top bar | Again; new: 28 combinations of screen size, letters and parts | Fits everywhere now (B81) |
| Dock, launcher, notifications, Quick Settings, workspaces, window management | Again; new: one, four and nine windows; the mouse resting on each of them | Works. The dock never rested (B76) |
| **Graphics** | | |
| Pointer, GTK's drawing, round corners, shadows, blur, see-through | Again | Works. The bigger pointer was gone after a restart (B77) |
| NVIDIA | Again: a pretended GTX 1050 Ti, the real driver built and removed | Everything around the driver works. **The driver's own picture: only a real card can show it** |
| nouveau | Again: what Mochi chooses for such a card | Chosen right. **How it looks and how fast it is: only a real card can show it** |
| **Performance** | | |
| The graphics card at rest | New: the kernel counts the pictures while nothing moves, in 54 situations | 0.0 to 0.2 a second. Only Task Manager (1.2) and the system monitor on the desktop (0.5) draw more: they have new numbers |
| Pictures while something moves, panels, workspaces, minimising | Again | As before, see the numbers below |
| Many windows | New: 1, 4 and 9 | Works |
| Low-resource mode | Again | Works |
| **Applications** | | |
| Files, office | New: a double click, a new folder, copy, new name, bin; 3 archives; Word, Excel, PowerPoint, OpenDocument, RTF, CSV, PDF; a Word file is changed and saved | Works. A downloaded `.rpm` opened as an archive (B84) |
| Browser | New: four kinds of film in a page, a page from the internet | Works |
| Multimedia | New: 17 kinds of film, 18 of music and voices, 9 of pictures | All of them play or show. Ten had no app before (B85) |
| Settings | Again; new: 72 settings on 16 pages by hand | Works |
| Mochi AI, Ollama, AI Boost | Again | Works. The AI's window never rested (B86) |
| **System** | | |
| Boot, login | Again, with BIOS and with UEFI; new: a wrong password | Works |
| Wi-Fi, Bluetooth, sound, screen | Again, with pretended radios | Works. Bluetooth came back on by itself (B75) |
| Sleep, waking up | New: from the menu, by closing the lid, by itself, six times in a row, in the safe session | Works. **Nobody was asked for a password** (B73) |
| Shutting down, restarting | Again; new: the reset button two seconds after a change, and in the middle of a hundred changes a second | Works, and the settings are whole |
| Installer | Again; new: next to a disk with Windows, and on the one disk that Windows has all to itself | Works. Windows' files are the same afterwards, byte by byte |
| Recovery | New: the desktop's program, Hyprland and the lock screen crash; the disk is full; every update of Fedora is installed | Works, after B79, B80, B87, B88 |
| **Everything survives a restart** | | |
| Theme, wallpaper, glass, dock, bar, graphics, and all the rest | New: 72 settings, asked back from the system itself (Hyprland, NetworkManager, BlueZ, PipeWire, firewalld …), after a restart, after the reset button, in the safe session, and after "Restore defaults" | Works. Do Not Disturb (B74), Bluetooth (B75) and the bigger pointer (B77) didn't |

## 2. Found and repaired

| | |
|---|---|
| B73 | **After sleeping, the desktop lay open.** Whoever opened the laptop was in, without a password. Now the PC only falls asleep when the lock screen covers everything, whatever makes it sleep. In the first try it still showed the desktop for a moment after waking up; that is gone, too |
| B74 | **Do Not Disturb was off again after a restart** |
| B75 | **Bluetooth was on again after a restart**, though it had been switched off. BlueZ does that with every adapter. Now it stays as it was left, and nothing else on the PC is touched for it |
| B76 | **The dock never rested while the mouse lay on it**: 60% of a processor core in the virtual PC, for a picture that didn't change. Now nothing |
| B77 | The bigger pointer was small again after a restart |
| B78 | **A typo in one's own `hyprland.lua`, and there was no desktop after the next login.** Now the file is tried out first; if it can't be read, Mochi starts without it and says which line it is |
| B79 | **After a crash of Hyprland came its emergency setup**, without a single one of Mochi's shortcuts. Now it is Mochi again |
| B80 | **The safe session didn't come when Hyprland couldn't start at all.** The new Hyprland's own guard says "all is well" in that case. Mochi now looks whether a desktop has been there |
| B81 | **On a small screen or with big letters the end of the top bar was missing**, and with it the clock and the power button. Now the least important parts step aside |
| B82 | Clocks could be late after waking up |
| B83 | The lock screen's own file had a setting in the wrong place, and one that hyprlock refuses with "Reduce motion". It said so where nobody reads it. Now the real hyprlock reads the file in every check, in all looks |
| B84 | **A downloaded app (`.rpm`) opened as an archive**, a riddle for everybody who comes from Windows. Now Software opens it, and offers to install it |
| B85 | Voices from phones (AMR), Speex, AIFF, WavPack, TTA, AC-3, DTS, MP2, MKA, MXF, and scripts opened in no app at all, though Mochi can play and read them |
| B86 | **Task Manager and Mochi AI flickered under a resting mouse.** Every few seconds the list was thrown away and made again: the line under the mouse flashed, the scroll bar faded in and out for ever, whoever used the arrow keys lost their place. The whole desktop was drawn for it all the time. Now lines stay and only get new numbers |
| B87 | Nobody said that the disk was full. Now there is a message while something can still be done, with a button to where the room has gone |
| B88 | **If the lock screen crashed, nobody could get in any more.** (Graphics drivers do that to it after waking up.) Now it is there again after a moment, and still wants the password |
| B89 | "Restore defaults" wasn't offered when only the size of the text, the pointer or the clock had been changed; and its "Undo" could be about the page before |
| B90 | A power cut took the settings of the last half minute with it (the file system waits that long before it writes). Now it is a second |

## 3. New

* **Settings > System > Power, "When nobody is at the PC":** switch the screen off, sleep, ask for the password afterwards. The first two are **Never**, as it was before; the password is on. Films and video calls
  keep the screen on. The program that waits only runs when somebody has chosen a time.
* Three messages: the disk is almost full; the desktop has crashed and started again; your own Hyprland file has a mistake.

## 4. How it was tested

* **116** automatic checks on every change, here and at GitHub, all passed. Three test files are new.
* **Nine new tests in virtual PCs**, with a real mouse: [settings](../../tests/vm/repair/phase7_persist.py), [sleeping](../../tests/vm/repair/phase7_sleep.py), [nobody at the PC](../../tests/vm/repair/phase7_nobody.py),
  [crashes](../../tests/vm/repair/phase7_recover.py), [apps](../../tests/vm/repair/phase7_apps.py), [rest](../../tests/vm/repair/phase7_idle.py), [many windows](../../tests/vm/repair/phase7_many.py),
  [a second disk with Windows](../../tests/vm/repair/phase7_neighbour.py), [one disk with Windows](../../tests/vm/repair/phase7_onedisk.py). Six of them install Mochi first.
* Windows itself isn't there: its partitions, its boot loader's files, somebody's photos and documents are. Every file is compared before and after.
* **Everything on the finished ISO: 36 tests in virtual PCs, 886 checks, all passed.** The tour through the whole desktop: 57 checks, all passed. ([The reports](phase7/logs))
  * Nothing failed on the finished ISO, on the first go. Before that, the new tests were wrong a dozen times themselves: a pretended lid that closed again by itself, a LibreOffice
    that was ended before it could close, a full disk on which the test couldn't write its own notes. Those were repaired in the tests, not in Mochi, and no check was made easier for it.
  * In the exam the voice message from a phone was missing: nothing there could make such a file. It was made by hand then, and the test of the apps ran once more on the finished ISO.

## 5. Numbers

| | 0.5-test7 | 0.5-test8 |
|---|---|---|
| ISO | 2,483.5 MB | 2,483.5 MB |
| Memory, desktop at rest | 978 to 1001 MB for everything, 65 MB for the desktop's own program | 989 MB for everything, 66 MB for the desktop's own program |
| **Pictures a second while nothing moves:** the mouse at the dock's lower edge | 75 | 0.0 |
| ... Task Manager open, the mouse on it | 7 to 10 | 1.2 |
| ... Mochi AI open, the mouse on it | 11 | 0.2 |
| **Pictures a second while something moves**, the middle of four measurements (slowest to fastest); what the slowest 5% took: the launcher comes and goes | 54 (52 to 56); 54 ms | 55 (47 to 57); 47 ms |
| ... along the dock | 75 (74 to 75); 14 ms | 75 (73 to 75); 14 ms |
| ... from workspace to workspace | 74 (72 to 75); 15 ms | 75 (64 to 75); 14 ms |
| ... the overview | 63 (62 to 64); 27 ms | 63 (60 to 66); 28 ms |
| ... from workspace to workspace with nine windows (measured once) | 71 (26 ms) | 67 (27 ms) |
| From the key until the panel is there: launcher, Quick Settings, notifications, calendar | 104, 51, 40, 44 ms | 105, 52, 45, 44 ms |

A virtual PC without a graphics card: its processor draws everything. The numbers are there to be compared with each other, not with a real PC.

In the exam the new ISO looked a tenth slower (workspaces: 64 pictures a second instead of 72). So both were measured three times more, side by side: it was the machine, not Mochi. That slow measurement is one of the four.

## 6. What only the owner's PC can say

* Sleeping and waking up with a real graphics card. That is where Linux stumbles most often, and with nouveau more than with others.
* The picture and the speed of nouveau and of NVIDIA's driver on the GTX 1050 Ti.
* Whether the screen's light really goes off, not only its picture.
* A real lid, a real Windows beside it, real Wi-Fi and Bluetooth hardware.

They are at the top of [the checklist](../HARDWARE-CHECKLIST.md).

## 7. Left as it is

* **In the installer the new size of Windows can't be typed, only pulled with the mouse.** That is Fedora's installer; Mochi doesn't change it.
* No app on the ISO opens fonts, torrents, e-books (they open as an archive), RealMedia, Photoshop files, 3D models or MIDI, and there is no mail program for "mailto:" links. Software has some for each.
* An app that is opened from the dock while Settings is open comes up behind it; after a dialog of a floating app closes, the keyboard goes to the window below until the mouse moves. Both known since Phase 6.
