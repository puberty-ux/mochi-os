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
