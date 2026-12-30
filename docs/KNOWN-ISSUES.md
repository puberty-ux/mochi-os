# Known issues (Mochi OS 0.5)

What doesn't work, or hasn't been proven. Nothing in this list loses files.

## This version hasn't run on a real PC yet

0.4 has, on one, and what was wrong there is repaired. But every test of 0.5 ran in virtual PCs, with pretended radios, printers, phones and graphics
cards. What they can't say is on the [list for real PCs](HARDWARE-CHECKLIST.md). The most important points:

* **The picture and the speed** with a real graphics card. For NVIDIA's GTX 750 to GTX 10 with the open driver Mochi has special rules
  ([why](GRAPHICS.md)); whether they are the right ones only such a card can tell.
* **Sleeping and waking up.** That is where Linux stumbles most often, and with the open NVIDIA driver more than with others.
* **NVIDIA's own driver** was built, signed, loaded with Secure Boot and removed again, but it has never drawn a picture.
* **Installing beside a real Windows.** It worked with a disk that looks like one. Make a backup first, and switch off "Fast startup" and BitLocker in Windows.
* Real Wi-Fi and Bluetooth, real headphones, a laptop's battery, lid and brightness, two real screens.

## Graphics

* The open driver for GTX 750 to GTX 10 can't raise the card's clock (that is [the driver's limit](https://nouveau.freedesktop.org/PowerManagement.html)), so the
  desktop stays in *Balanced* there and games are slow. NVIDIA's own driver doesn't have this limit.
* Windows fly into the dock as they get smaller. The *genie* shape is there as an experiment (Settings > Motion): it is made of strips of a picture, not of the living window.
* A few programs draw a minimise button of their own that does nothing: Hyprland 0.57 doesn't pass it on. Super + M and the dock work with all of them.
* Of five or six windows side by side, one that was minimised comes back beside another neighbour in every fourth or fifth case.

## Files, programs, languages

* Mochi's own menus and Settings are in English only. Fedora's programs speak the language that you choose. Pashto is known to the system, but few programs are
  translated into it.
* Windows programs run with Wine, which knows many of them and not all. Games with anti-cheat software, Windows drivers and apps from Microsoft's store don't work.
* The page of Mochi Share isn't encrypted. In a Wi-Fi with strangers use "own network": that one is.
* AirDrop and Quick Share can't be spoken to; Apple and Google keep them closed. Phones use Mochi Share with their browser instead.
* There is no program on the ISO for fonts, torrents, e-books and e-mail. Software has some for each.
* The login screen of an installed Mochi is plain text.

## Installing and updating

* **The first package of an update is still to come.** The source at GitHub is there, and the whole way was tested, but its packages are signed, and the key has to be put at GitHub
  by the owner first. Until then Settings says "the newest there is", which is true, and `mochi-update repair` and the three lines for 0.5-test9 find nothing.
* In the installer the new size of Windows can only be pulled with the mouse, not typed. That is Fedora's installer.
* **Hyprland and the next Fedora wait for Mochi** ([why](UPDATES.md#what-the-package-may-do-and-what-not)). dnf then says "Skipping packages with conflicts"; that is meant so.
* The live USB stick can't be updated. It needs the new ISO.
* At the end of an update of Mochi itself, bar, dock and wallpaper start anew: for one to two seconds it is dark behind the windows.
* Mochi 0.4 can't be updated to 0.5: please install it anew.
* Earlier states need Fedora's usual disk format (Btrfs). Whoever chose another one in the installer has none, and Settings says so.
* The ISO's download goes through [nightly.link](https://nightly.link), a free service that nobody here runs. Without it a free GitHub account is needed.

## Small things

* An app that is opened from the dock while Settings is open comes up behind it.
* After a dialog of a floating app closes, the keyboard goes to the window below until the mouse moves.
* Fedora's program that looks for Windows PCs (`wsdd`) writes an error into the log when a network comes up, and goes on.
