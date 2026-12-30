# How Mochi is built

Fedora 45 underneath, Hyprland on top, Mochi's own desktop in between. This page is the map; each part has its own page.

## From the button to the desktop

```
Fedora's signed start (shim, GRUB with Mochi's menu, kernel)
└─ systemd
   └─ greetd            the live stick logs in by itself; an installed Mochi asks for name and password
      └─ mochi-session  asks the graphics driver who may draw what, tries Hyprland's setup, then starts
         ├─ Hyprland    the normal desktop. mochi-hyprland watches over it and starts it again after a crash
         └─ labwc       the safe session, drawn by the processor: no 3D driver, or Hyprland can't start, or it crashed three times
            └─ mochi-session.target (systemd, for this person)
               ├─ mochi-shell           wallpaper, bar, dock, launcher, panels, overview: one program
               ├─ mako                  receives messages; mochi-shell draws them
               ├─ mochi-aiboost-watch   notices when memory gets short
               ├─ mochi-idle            screen off, lock, sleep. Only when somebody chose a time
               └─ mochi-update.timer    once a day: is there a new Mochi?
```

Settings, Task Manager, Mochi AI, Connections, Share and the others are programs of their own, which run only while they are open.
Everything is Python with GTK 4, libadwaita and gtk4-layer-shell; the small tools are Bash, Hyprland's setup is Lua.

## Who is asked

Mochi has no services of its own for what Fedora already has. It asks and tells the real ones over D-Bus or with their own tools, and shows what they answer:

NetworkManager (networks, VPN, tethering), BlueZ (Bluetooth), PipeWire and WirePlumber (sound), systemd and logind (services, sleep), UPower (battery), the kernel
(brightness, airplane mode, memory), firewalld, dnf5 (packages), fwupd (firmware), Btrfs (earlier states), Ollama (the AI's engine), CUPS and Déjà Dup (only when
installed with More Features).

## Rights

Nothing of Mochi's runs as root all the time. Six small helpers do one thing each, and polkit asks who may:

| Helper | What it can do, and nothing else | Asks for the password |
|---|---|---|
| `mochi-drivers` | install and remove graphics drivers from a fixed list | yes |
| `mochi-features` | install and remove what is on the list of More Features; the firewall's and the automatic updates' switch | yes |
| `mochi-earlier` | remember the system; go back, forget | only to go back or forget |
| `mochi-lowram-helper` | stop and start the services on a list, squeeze memory | yes, then not for some minutes |
| `mochi-share-door` | open one port for Mochi Share and close it again | no |
| `mochi-update-helper` | install the package `mochi-desktop`, signed with Mochi's key, from Mochi's source | no |

## How it gets onto a PC

`rootfs/` holds all of Mochi's files as they lie on the PC. `scripts/build-rpm.sh` makes the package `mochi-desktop` of them; the ISO installs that package, and so do
installed PCs later ([UPDATES.md](UPDATES.md)). `mochi-setup`, which the package calls, does what a list of files can't: it enables services and puts two files into the
place of other packages'. `kickstart/mochi-live.ks` says which of Fedora's packages come along, and `scripts/build-iso.sh` makes the ISO.

## What has changed since 0.4

The design, the programs and the toolkit are the same. Below them:

| | 0.4 | 0.5 | Why |
|---|---|---|---|
| Mochi's own files | copied onto the ISO, belonging to nobody | a package with a signed source of its own | an installed Mochi could never get a better one ([UPDATES.md](UPDATES.md)) |
| Who draws the pointer, and how apps draw | the same for every card | found out at every start, with a memory of what went wrong | cards differ ([GRAPHICS.md](GRAPHICS.md)) |
| The glass of bar and dock | softened by the graphics card with every picture | the wallpaper, softened once by the shell | by far the largest cost; and it can't be seen through any more |
| Effects | on or off | four modes, one chosen to fit the card | the same |
| What bar and switches show | looked up every few seconds | the services say when something changes | wrong for up to half a minute |
| Lists (networks, processes, models) | made anew with every change | lines stay and change where they are | they moved under the mouse |
| Pictures of windows | grim, a program of its own | the shell takes them (the overview still uses grim) | it crashed |
| A crash of Hyprland | its own emergency setup, or none | Mochi again, then without the person's own file, then the safe session | nobody could work with it |
| Before a change of the system | nothing | Btrfs remembers the state | a way back ([SYSTEM.md](SYSTEM.md)) |
| Sleep | the lock came at the same time | the PC waits until the lock screen covers everything | the desktop lay open |
| Drivers | installed | installed, checked, signed for Secure Boot, with a line for emergencies in the boot menu | a black screen without a way back |
| Safe graphics on old PCs | led nowhere | the kernel gets a picture from the firmware (`vga=792`) | Fedora's boot loader for BIOS goes back to text |

Left as it was, on purpose: Hyprland is the normal desktop and labwc the safe one. No second toolkit, no GNOME Shell, no KDE. Ollama is the AI's engine, off until
somebody wants it. No program was exchanged for another.

## Where to read on

[SHELL.md](SHELL.md) the desktop and its rules · [DESIGN.md](DESIGN.md) colours and glass · [GRAPHICS.md](GRAPHICS.md) cards ·
[SYSTEM.md](SYSTEM.md) drivers, sleep, trouble, languages · [NETWORKING.md](NETWORKING.md) · [APPS.md](APPS.md) ·
[repair/](repair/README.md) every phase with its proofs
