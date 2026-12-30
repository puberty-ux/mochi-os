# Phase 8: updates for Mochi itself, and the release

30 December 2026. Mochi OS **0.5**, built from commit `04542b3` (GitHub, run 52728416761). The way back: `3aebc69`, the end of the audit.

**In one sentence:** Mochi can be repaired from now on without installing it anew, everything was built and tested one last time, and 0.5 is out.

## 1. Mochi gets updates

The [audit](AUDIT-REPORT.md) had left one gap: an installed PC got Fedora's updates, but none of Mochi's own repairs. The owner's word was to close it.

| | Before | Now |
|---|---|---|
| Mochi's own files | copied onto the ISO, belonging to nobody | the package `mochi-desktop`, 3.2 MB. `rpm -V` can tell whether one of them is broken |
| A new version | a new ISO, a new installation | a message, a click, about a minute. Bar and dock are the new ones at once |
| Who vouches for it | – | Mochi's own key. Nothing else is accepted |
| It was a bad one | – | Earlier states, one click back |
| A file is broken | a new installation | `mochi-update repair` |
| A later Hyprland comes | dnf takes it; if it doesn't get along with Mochi, the safe session comes | it waits until a Mochi has been tested with it; everything else is updated |

How it works, how a version is made, and what to do about the key: [UPDATES.md](../UPDATES.md). What was decided on the way, and why:

* **A package of Fedora's own kind instead of a program that fetches files.** dnf, Software, the automatic updates, "Earlier states" and `rpm -V` all know what to do with it. No new
  service, no new program on the ISO.
* **The source is a branch of the project at GitHub**, 3 small files and three packages. No server that somebody has to pay for or look after.
* **What was tested is what goes out.** The update isn't built once more for that: it is the very package that lay on the ISO that passed every test. Only the signature is added.
* **No password**, as with Fedora's own updates: nothing can be chosen. The helper knows two words, one package, one source, and dnf refuses what isn't signed.
* **What the person changed in `/etc` stays.** Two files belong to other packages (the login's, and the one of the automatic updates); Mochi only puts its own there while nobody has changed them.
* Mochi's programs also start a little faster: Python's prepared form of its modules is in the package (Settings 122 to 39 ms, the desktop 148 to 42 ms, of what Python needs for reading them).

## 2. The last exam, and why there was a second ISO

The first ISO of 0.5 passed all automatic checks, the five boot tests and 1,147 of 1,151 checks in 45 virtual PCs. The four others, and a measurement that stopped before its end:

| | What it was |
|---|---|
| "A click on it opens Settings" | **A mistake in Mochi (B114).** Looking for its reason, and at the pictures of the update that is refused, led to two more in the new code: **B115** and **B117** |
| "Nothing is drawn while nothing moves" | Not Mochi's drawing: a message came at that moment, "Updates Ready to Install". But why does Software fetch updates on a USB stick? **B116** |
| "An update of Fedora's overwrites none of Mochi's files" (twice) | The test was out of date: the files belong to Mochi's own package now, and that is what it is for |
| A summary that stopped | My own order: that run was for the speed alone, and the summary wanted the memory, too |

B115 would have been the worst one: the first Mochi for the next Hyprland would never have come with a click, and nobody would have said why. The [list](BUGS.md) has all four.

Two more things came of it: when no desktop comes at all, the text on the screen knows the way back to the state before an update; and the [recovery guide](../RECOVERY.md) is a
test of its own now, typed word by word on an installed Mochi.

## 3. What failed before that

* The first build with the package was refused by two of the 131 checks, and rightly: whoever adds something that needs no password has to write it into a list (`tests/test_permissions.py`)
  and say why; and one check didn't know the new program yet. Both are repaired; the limits of the helper have a test of their own now.
* My first scenes for "an older Mochi" and "go back" had forgotten to restart the PC. Repaired in the scenes.

## 4. The final ISO

| | |
|---|---|
| File | `mochi-os-0.5-x86_64.iso`, 2,484,289,536 bytes |
| SHA-256 | `6fcea4cec89f94094645637d0f9c64b7817e72ceb6e7deb5225a51d67c3ca7a2` |
| Built | by GitHub from commit `04542b3`, run 52728416761, nothing added by hand |
| Automatic checks | 133, all passed |
| Its packages | 1,647, in the very same versions as on the first ISO |
| The finished ISO, looked into | Mochi's 519 files are the ones of the source, belong to root, have the right permissions and SELinux labels; both boot menus have "safe graphics" |
| Boot | five virtual PCs: BIOS, UEFI, UEFI with Secure Boot, and "safe graphics" with BIOS and UEFI. All passed |
| Installation | 16 of the tests below install Mochi first, with the mouse and the keyboard, as a person would: 12 with BIOS, 3 with UEFI (two of them beside Windows), 1 with Secure Boot on |
| Everything else | **45 tests in virtual PCs, 1,152 checks: all passed**, one of the tests in its second go (below) |
| The tour | 58 checks, all passed, on film |

In the first go one of the 45 tests stopped early, Mochi Share's (4 checks): its robot typed `/home/liveuser/…` faster than GTK's window for files could open the line for it, and
`/e/liveuser/…` arrived. The robot waits now, and that test and the only other one that types there ran once more on the same ISO: 47 of 47, 30 of 30. No check was made easier for
it, and the ISO is the same. [The reports](phase8/logs), those of the first ISO included.

## 5. How the updates were tested

| | Where | Result |
|---|---|---|
| A message, a click, what is new, "Install", less than 20 seconds later it is there; bar and dock are the new ones; windows, settings and files stay | an installed 0.5, from a small server beside it | 35 of 35 |
| A package that a stranger has signed | the same | refused, and Settings says why |
| Files of Mochi deleted and broken, then `mochi-update repair` | the same | whole again |
| Back to the state before the update, and forward again | the same | works |
| The recovery guide, typed word by word: a black screen, no desktop at all, the files with the USB stick | an installed 0.5 | 19 of 19 |
| The last test version (0.5-test9), which has no package yet, with the three lines of [UPDATES.md](../UPDATES.md#an-older-mochi-05-test9) | an installed 0.5-test9, on 30 December with the package of the first ISO | 13 of 13 |
| A later Hyprland waits; the next one comes together with the Mochi for it; the same version twice; every reason in words | the real dnf, 19 tests, at every build | passed |
| Making a version: signing with the real key, putting it into a source, fetching it from there | here, with a copy of the project | works |
| **The real source at GitHub**, before the key was there | an installed 0.5 | 8 of 8: "the newest there is", in the terminal and in Settings, and dnf has nothing to complain about |
| **The real source with the first signed package**: a program of Mochi is deleted, `mochi-update repair` fetches it from GitHub and checks the signature | an installed 0.5 | 10 of 10 |
| **The three lines for 0.5-test9**, as they stand in the guide, with the real source | an installed 0.5-test9 | 13 of 13, in the second go: the first asked for a note that only the test's own version leaves |

## 6. What the plan asked for

| | |
|---|---|
| Bug-fix report | [BUGS.md](BUGS.md): 117, each with its reason and its proof |
| Architecture changes | [ARCHITECTURE.md](../ARCHITECTURE.md) |
| Graphics compatibility | [GRAPHICS.md](../GRAPHICS.md) |
| Package changes | [PACKAGES.md](../PACKAGES.md): 30 new, 8 gone, the ISO 2.9 MB smaller |
| Performance comparison | [PERFORMANCE.md](../PERFORMANCE.md): 0.4 and 0.5, each measured twice on the same kind of machine |
| Known issues | [KNOWN-ISSUES.md](../KNOWN-ISSUES.md) |
| Recovery instructions | [RECOVERY.md](../RECOVERY.md) |
| Release notes | [RELEASE-NOTES.md](../RELEASE-NOTES.md) |
| Run CI, verify the ISO, record its checksum, test boot and installation | section 4 |

## 7. The phase in one table

| | |
|---|---|
| **Completed** | Updates for Mochi itself; the way back; the recovery guide; the last build, its checksum, its boot tests and installations; all documents of the plan; both films |
| **Failed** | Nothing on the ISO that is published. What failed on the way is in the sections 2, 3 and 4 |
| **Blocked** | Nothing any more. The first signed package had to wait until the owner had put the secret half of Mochi's key at GitHub ([UPDATES.md](../UPDATES.md#the-key)). That happened on the evening of the same day; a minute later the package was out |
| **Untested** | A real PC: 0.5 hasn't run on one yet. [The eleven points](../HARDWARE-CHECKLIST.md#the-eleven-that-count-most-what-no-virtual-pc-can-say) |
| **Performance** | Against 0.4 in the same virtual PC, pictures a second: launcher 37 to 52, dock 41 to 75, workspaces 47 to 75, overview 41 to 58. Memory at rest the same (982 and 992 before, 965 and 994 MiB now), after a long day 246 to 80 MiB for the desktop's own program. [All of it](../PERFORMANCE.md) |
| **Regressions** | None found. New: at the end of an update of Mochi itself it is dark behind the windows for one to two seconds, while bar, dock and wallpaper start anew |
| **Video** | [The updates, the way back and the recovery guide](../video/README.md#repair-plan-phase-8-updates-for-mochi-itself-and-the-release), 1:49; [a tour of the release](../video/README.md#mochi-os-05-a-tour-of-the-release), 5:08. Both show the ISO that is published |
| **Next** | The plan ends here. What the real PC says becomes 0.5.1, as an update |

## 8. For 0.5.1

* Bar, dock and wallpaper could start anew without the dark moment.
* Everything that the real PC brings to light.
