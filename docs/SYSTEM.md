# What changes the system, and the way back

Drivers, Windows programs, updates, the language: whatever here touches the whole system says first what it does, and can be undone.

## NVIDIA's own driver

Settings > Display > Graphics. Command line: `mochi-drivers explain`, `size`, `install`, `remove`, `trust`.

| Card | Driver |
|---|---|
| GTX 16, RTX 20 and newer (Turing and later) | The current one (`akmod-nvidia`) |
| GTX 750 to GTX 10, Titan V (Maxwell, Pascal, Volta) | 580xx (`akmod-nvidia-580xx`): NVIDIA's newest driver has dropped these cards. This branch gets security repairs, nothing new |
| Older (Kepler and before) | None: the open driver (nouveau) stays |

Checked against Fedora 45 and RPM Fusion on 27 December 2026: 580.196.07 builds for kernel 7.3.11 (two and a half minutes on two cores). Which card needs
which driver was compared with NVIDIA's own lists (the README of 580.196.07 and of 620.85.02): 1178 chips, all the same.

What happens, in this order. Each step is shown while it runs, and goes on when the window is closed; the PC can't be switched off meanwhile without
being told (`systemd-inhibit`):

1. The real size is asked for, and everything is explained: what the card gets, what happens, the way back. Then the password.
2. The system is remembered as it is (below).
3. A key is made on this PC, and the driver will be signed with it (`kmodgenca`), also where Secure Boot is off: many switch it on later, and a driver that
   nobody signed would never start again. With **Secure Boot** on, the firmware is asked to trust the key (`mokutil`). At the next start a blue screen wants
   a number that Mochi shows. If somebody misses that screen, Settings says so and can ask again; a driver that was built without a key is then built once more
   first. Asked twice before the restart, the last number counts. If the firmware knows the key already, there is no blue screen, and no number.
4. The driver is installed, and built on this PC for its kernel. Fedora only keeps the parts for the newest kernel; if yours is older, the newest one comes
   along, and yours stays beside it.
5. Mochi looks whether the driver was really built (akmods says "fine" also when it wasn't). If not, everything goes away again.
6. The boot menu gets a line at its end: **Mochi OS with the open graphics driver**. If the screen stays black after the restart: switch the PC off and on,
   and choose that line. It is in GRUB's `custom.cfg` and not beside the others, because updates of the driver rewrite those. A new kernel
   renews it (`95-mochi-open-driver.install`). Whoever had to install Mochi with safe graphics has the word `nomodeset` in the boot menu; NVIDIA's package takes it
   out of the normal lines, and Mochi keeps it in this one, because the open driver shows nothing on such a PC.

"Back to the open driver…" takes the packages, the words for the kernel and that line away again (and puts `nomodeset` back where it was).

**Video decoding.** AMD: `mesa-va-drivers-freeworld`, on the ISO. Intel since Broadwell (2014): `intel-media-driver`, on the ISO. Older Intel chips and Cherry Trail
have a driver of their own, `libva-intel-driver`; Settings offers it on such a PC.

Only a PC with such a card can show whether the driver itself draws well. Everything around it is tested on an installed Mochi with a pretend
GTX 1050 Ti (`tests/vm/repair/phase6_nvidia.py`).

## Earlier states of the system

Settings > System > Updates. Command line: `mochi-earlier list`, `make`, `back`, `forget`, `switch`.

Fedora's installer puts the system on a Btrfs disk, in a part called `root`; the people's files are in another one, `home`. Btrfs can keep a copy of
such a part in no time, and it only takes room for what changes afterwards.

- **When:** before every installation, update and removal, whoever does it: dnf in the Terminal, Software and the automatic updates all use the same
  library, which tells Mochi first (`libdnf5-plugin-actions`). At most once in half an hour. And whenever you press "Remember it".
- **How many:** the last six that were made by themselves, fewer when the disk gets full. What you made by hand stays until you delete it.
- **Going back** makes that copy the system, from the next start on. What was installed, updated or set for the whole system since then is undone; your
  own files and settings in your home folder stay. The present state is kept, too, so there is a way back from the way back.
- **The kernel:** `/boot` isn't on that disk. What the boot menu said is remembered with each copy and put back with it, and a kernel that is missing there is
  made anew.
- An update that was waiting for the restart is forgotten when you go back: perhaps it was the reason.
- **Not a backup.** The copies are on the same disk. For your files there is More Features > Backup (Déjà Dup). Once the first one is made,
  the same page shows when that was, and has the switch that lets it work by itself every week.
- Without Btrfs (somebody chose another format in the installer) Settings says so. It isn't there on the live USB either.

Not Snapper: remembering is three commands of btrfs-progs, which is on the ISO anyway, and the part that is hard, going back on a disk as Fedora's
installer makes it, Snapper itself doesn't do.

## Sleeping, and who may come back

Settings > System > Power, "When nobody is at the PC". Mochi's own values are "Never" for both times, and "On" for the password.

- **Before it sleeps, the screen is locked**, whatever makes it sleep: the menu, the lid of a laptop, the battery. The system (logind) waits for that: Mochi's
  desktop holds one of its "delay" locks and gives it back when the lock screen really covers the screen, not when it has only been started
  (`mochi_power.Guard`, `mochi-lock --wait`). logind waits five seconds at most.
- **Switch the screen off / Sleep** after a while: hypridle waits for that. It hears from the desktop when mouse and keyboard rest, and from films and video
  calls that somebody is there all the same. It only runs when one of the two times was chosen (`mochi_idle.py`, `mochi-idle.service`).
- The live USB has no password, so it doesn't lock. The safe session locks too (swaylock), but it can't switch the screen off, and Settings says so.
- What comes back by itself after a restart: every setting of Mochi's, and also Do Not Disturb (mako forgets it, the desktop remembers it), Bluetooth when it was switched
  off (BlueZ switches every adapter on at the start; Mochi locks it below BlueZ, as airplane keys do, and systemd remembers that), and a bigger pointer.

## When the desktop itself has trouble

`mochi-session` starts Hyprland through its own guard (`start-hyprland`), and that starts `mochi-hyprland`, a small script in Hyprland's place:

| What happens | What Mochi does |
|---|---|
| A later Hyprland doesn't get along with Mochi's setup | Mochi asks it before every start (0.03 s). An option that is gone is skipped. If the setup couldn't be read to its end, or the event that starts the desktop has another name, the safe session comes; its first window says why and leads to Settings > Updates |
| Hyprland runs, but no desktop comes | After a minute Mochi ends it, and the safe session comes. (Not with your own `hyprland.lua` that doesn't load Mochi's setup: that is your choice) |
| Hyprland can't start at all | The safe session comes by itself. What counts is whether the desktop has announced itself; the guard's exit code is 0 in this case, too |
| Hyprland crashes | It starts again as it was, without a login, and a message says so. (The guard alone would start an emergency setup without any of Mochi's shortcuts.) What was open is closed |
| It crashes a second time within two minutes | Once more, but without your own `hyprland.lua` |
| And a third time | The safe session |
| A typo in your own `~/.config/hypr/hyprland.lua` | While the desktop runs, Hyprland says it in a red line and goes on. At the next login the file is tried out first; if Mochi's setup wouldn't be read because of the mistake, Mochi starts without the file, and a message says which line it is and opens it |
| The desktop's own program (bar, dock, panels) crashes | It is back after three seconds, the windows stay. See [GRAPHICS.md](GRAPHICS.md) |
| Not even the safe session can draw (no driver, and no picture from the firmware) | A text says why, and which line of the boot menu helps; Enter leads to the login screen. See [Safe graphics](#safe-graphics-a-picture-without-a-driver) |
| One of Mochi's own files is broken | It is skipped, and written anew |

## Where updates come from, and what they may do

| From | What | Who vouches for it |
|---|---|---|
| Fedora 45 | The system | Fedora's key |
| RPM Fusion | Codecs, NVIDIA's driver | RPM Fusion's two keys |
| `sdegler/hyprland` (a community repository, COPR) | Hyprland and what belongs to it, nothing else: `includepkgs` in `/etc/yum.repos.d/_copr_sdegler-hyprland.repo` | Its own key, which comes with Mochi (`/etc/pki/rpm-gpg/`) |
| `mochi` (the branch `updates` of this project) | Mochi's own parts: the package `mochi-desktop`, nothing else | Mochi's key, which comes with Mochi |
| Flathub | Apps, when you switch it on | Flathub's key |

- **A library that no longer fits:** Hyprland is made of about a dozen packages that must fit together. If the repository has only half of a change, dnf leaves all of it out
  until the rest is there. (Really happened on 23 December 2026: hyprgraphics 0.9 came half an hour before the Hyprland that was built for it.)
- **A Hyprland that no longer fits to Mochi:** the package `mochi-desktop` says which one it was tested with, and dnf leaves a later one out until there is a Mochi for it.
  Should one get in all the same, there is the table above. Before each update the system was remembered, so the way back is Settings > System > Updates > Earlier states.
- **Before anybody hears of it:** every Monday GitHub tries Mochi's setup with whatever Hyprland and Fedora are by then (`.github/workflows/build.yml`).
- **Mochi itself:** how its updates are made, signed, found and taken back is in [UPDATES.md](UPDATES.md).

## Safe graphics: a picture without a driver

The second line of the USB stick's menu starts without any driver for the graphics card (`nomodeset`). Then the picture that the PC's own firmware offers is all there is, and
Mochi draws the safe session into it:

| | The second line | Troubleshooting |
|---|---|---|
| A PC with UEFI | 1280x720 (the menu's own size, which the kernel takes over) | 1024x768 |
| An old PC (BIOS) | 1024x768 (the kernel's word `vga=792`) | 1024x768 with fewer colours (`vga=791`), for a card that doesn't know the first |

On an old PC `nomodeset` alone is not enough: Fedora's boot loader goes back to the text screen before it starts the kernel, and nothing can draw there. If that happens, or if a
card really offers nothing, Mochi says so on the text screen, with the line that helps.

**Installed from there**, the disk gets the same: Fedora's installer keeps `nomodeset` and `vga=...`. That is right for a card whose open driver shows nothing. NVIDIA's own driver
takes `nomodeset` out by itself. To try the normal graphics by hand:

    sudo grubby --update-kernel=ALL --remove-args="nomodeset vga"

and restart. If the screen stays black: in the boot menu press `e`, go to the end of the line that begins with `linux`, write `nomodeset` there (on an old PC with BIOS
`nomodeset vga=792`), and press F10.

## Windows programs

A double click on an `.exe`, `.msi` or `.lnk` opens a small window (`mochi-windows`):

- what the file is, read from the file itself;
- **a Linux app that does the same**, for some forty programs that people download most;
- **Windows App Support**: Wine from Fedora, only installed when somebody asks for it (about 640 MB to download). The real size is shown first;
- Cancel, which changes nothing.

With Wine there, it asks before it opens anything, once per file if you like. **Wine is no cage**: a Windows program can read and change all your files, as
on Windows. Games with anti-cheat, drivers and Microsoft Store apps don't work; the window says so for the ones it knows.

Taking the support away (More Features) leaves the Windows folder in your home, because it is yours; `mochi-windows` without a file shows how big
it is and can delete it. Bottles, also in More Features, keeps every Windows program in a box of its own; it is for tinkerers.

## Language

Settings > Keyboard & Language > Language, and the second step of the welcome guide. It counts from the next login on: Files, LibreOffice, Firefox and the
others follow it as far as they are translated. The choice is in `~/.config/locale.conf`, and `mochi-session` reads it.

Persian and Dari are complete on the ISO (`langpacks-fa`: LibreOffice, spelling, the Vazirmatn font). For other languages Settings fetches the same
pack. There is no Dari of its own in the C library that every Linux is built on, so Dari and Persian share one; Pashto is there, but few apps are
translated into it. Mochi's own menus are in English, and keep their direction in a Persian system.

## The first start

The welcome guide opens at the first login: language, look, Wi-Fi, **this PC** (does the graphics card want a driver, is there newer firmware?), keyboard, privacy,
apps, Mochi AI. Nothing has to be done, and nothing needs the internet. At its end, or with `mochi-shell-ctl tour`, a light goes over the
real desktop and says what is where.
