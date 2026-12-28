# Apps in Mochi OS

Phase 2 of the UI master plan: the everyday apps, the Software store, and which
app opens which file. Hyprland stays the desktop: these are single GNOME and
LibreOffice apps, not the GNOME desktop.

## What's installed

| Area | App | Fedora package | Notes |
|---|---|---|---|
| Web | Firefox | `firefox` | Already on the ISO before Phase 2 |
| Office | LibreOffice Writer, Calc, Impress | `libreoffice-writer`, `-calc`, `-impress`, `-gtk3` | GTK 3 plug-in for the native look and file dialogs. The offline help (51 MB) is left out: Help opens the online manual. LibreOffice needs a Java runtime (`libjvm`); Phase 3 keeps the normal one and blocks the 750 MB debug build that the Phase 2 exclusion had pulled in instead |
| Files | Files (Nautilus), Archive Manager | `nautilus`, `file-roller` | Phones over USB: `gvfs-mtp` (Android), `gvfs-afc` (iPhone) |
| Software | Software | `gnome-software` | Fedora RPMs (through `dnf5daemon-server`) and Flatpak |
| System | Disks, Disk Usage Analyzer, Task Manager | `gnome-disk-utility`, `baobab`, Mochi's own | Task Manager (Phase 3) replaces GNOME System Monitor (owner's choice, 2026-12-22), removed after Task Manager passed on the booted ISO (run 51044993377) |
| Mochi | Mochi Settings, Task Manager, Mochi Commands | Mochi's own | See [SHELL.md](SHELL.md) |
| Settings | 5 pages of GNOME Settings | `gnome-control-center` | See below |
| Media | Showtime (videos), Rhythmbox (music), Image Viewer (Loupe), Papers (PDF), Camera (Snapshot) | `showtime`, `rhythmbox`, `loupe`, `papers`, `snapshot` | Approved swaps: Showtime for Totem, Papers for Evince, Snapshot for Cheese (Cheese is no longer in Fedora 45) |
| Utilities | Terminal (Ptyxis), Text Editor, Calendar, Contacts, Weather, Clocks, Calculator | `ptyxis`, `gnome-text-editor`, `gnome-calendar`, `gnome-contacts`, `gnome-weather`, `gnome-clocks`, `gnome-calculator` | |
| Virtual machines | Boxes | `gnome-boxes` | Needs hardware virtualization (VT-x / AMD-V) switched on in the PC's firmware |

Package names and sizes were checked against the Fedora 45 repositories on
2026-12-21. Together the apps add about 1.1 GB installed (after leaving out
Java and the offline help).

## GNOME Settings: only the pages that work here

GNOME Settings refuses to start outside GNOME, and several pages only work
inside GNOME Shell (Displays, Mouse, Keyboard, Multitasking, Notifications,
Appearance's wallpaper…): there, switches would change nothing. So the
launcher gets one entry per page that talks to system services directly:

| Launcher entry | Page | Works through |
|---|---|---|
| Users | System → Users | AccountsService |
| Date & Time | System → Date & Time | systemd-timedated |
| About This PC | Mochi Settings → About Mochi (Phase 3) | os-release, hardware info; no more Fedora branding or "Support GNOME" |
| Online Accounts | Online Accounts | GNOME Online Accounts (used by Calendar, Contacts, Files) |
| Default Apps & Permissions | Apps | mimeapps.list, the Flatpak permission store |

`mochi-gnome-settings PAGE` starts the page with `XDG_CURRENT_DESKTOP=GNOME`
for that one process only. Hyprland shows it narrow and floating, so the page
fills the window (under 550 pixels wide GNOME Settings hides its sidebar). **Known limit:** the back arrow still leads to
GNOME Settings' full sidebar, where the GNOME-only pages are listed. Everything
else is in Mochi Settings, the one place to set up the desktop; its Users, Date
and time and Apps pages open these pages for what only they can do.

## Default apps

`/etc/xdg/mimeapps.list`, made by `scripts/gen-mimeapps.py` from each app's own
list of file types (339 types). A user's choice (Files → Open With, or "Default
Apps & Permissions") is saved in `~/.config/mimeapps.list` and wins.

| Files | Open in |
|---|---|
| Web links, .html | Firefox |
| PDF, comic books | Papers |
| Pictures | Image Viewer (Loupe) |
| Videos | Showtime |
| Music (MP3, FLAC, Ogg, M4A) | Rhythmbox |
| .docx, .odt, .rtf · .xlsx, .ods, .csv · .pptx, .odp | Writer · Calc · Impress |
| Plain text, code, scripts | Text Editor |
| .zip, .7z, .tar… | Archive Manager |
| Downloaded apps (.rpm, .flatpakref) | Software, which offers to install them |
| Disk images (.iso) | Disks (mount) |
| Folders | Files |
| Calendar invites (.ics) | Calendar |

WAV, Opus and AAC aren't listed by Rhythmbox itself, so Mochi adds them
("Added Associations") and Rhythmbox plays them; scripts (.sh) the same way with
Text Editor. `tests/vm/repair/phase7_apps.py` opens real files of 53 kinds in a
virtual PC, and asks for every kind that the system knows whether somebody opens it.
No app on the ISO opens fonts, torrents, e-books (.epub opens as an archive),
RealMedia, Photoshop files, 3D models or MIDI; Software has some for each.

## Software, RPMs and Flathub

- **Fedora RPMs**: Software installs and updates them through `dnf5daemon-server`;
  every Fedora repository keeps `gpgcheck=1` (signed packages only).
- **Flathub**: added the way Fedora documents it, with `fedora-third-party` and
  `fedora-flathub-remote`. It's **off until you turn it on**: Software shows a
  banner "Enable third-party repositories", or run
  `pkexec fedora-third-party enable`. The Flathub remote carries Flathub's
  signing key, so Flatpak checks every download's signature.
- **On the live USB** only about 1.2 GB is writable, too little for most
  Flatpak runtimes; install Flatpaks after installing Mochi OS.
- **AI Boost** never pauses Software's backend (`dnf5daemon-server`), and it
  leaves PackageKit running while rpm is installing something.

## Launcher

The launcher searches app names *and* what apps are for (desktop categories and
keywords): typing "office", "video", "music" or "settings" finds the right apps.
It also finds Settings pages, files by name and command tips, and groups apps
by category. Foot (the safe-graphics terminal) only shows in safe graphics.

## Quick Share

Not installed in Phase 2. Research in [NETWORKING.md](NETWORKING.md): the
candidate is Packet (`io.github.nozwock.Packet`) from Flathub, which needs
Bluetooth, the same Wi-Fi network as the phone, and avahi (which AI Boost
pauses). It won't be called working until a real file transfer with an
Android phone has been tested. Windows Quick Share compatibility is
undocumented and treated as unsupported.

## Tools that came with the new desktop (Phase 4)

| Package | For |
|---|---|
| `wf-recorder` | Screen recording (Super + Shift + P), in both sessions |
| `swaylock` | Lock screen of the safe session (hyprlock needs a graphics driver) |
| `orca` | Screen reader (Super + Alt + S). Off until you switch it on |
| `python3-pywayland` | The safe session's list of windows and workspaces for bar and dock |
| `vercel-geist-vf-fonts` | Mochi's typeface |
| `generic-logos` | Neutral stand-in for Fedora's logo package; Mochi's own hand is on the boot splash, installer and lock screen |

## Codecs: every common video and audio format (Phase 3)

Fedora leaves out patented codecs. Mochi adds them from **RPM Fusion**, set up
the way RPM Fusion documents it: the signed `rpmfusion-free-release` and
`rpmfusion-nonfree-release` packages install the repositories and their keys
(imported in the kickstart, `gpgcheck=1`), so updates keep coming.

| Package | Gives |
|---|---|
| `libavcodec-freeworld` | Full FFmpeg decoders next to Fedora's: H.264, H.265/HEVC, AAC, MPEG-2/4… for GStreamer's libav plug-in (Showtime, Rhythmbox) and Firefox |
| `gstreamer1-plugin-libav`, `gstreamer1-plugins-ugly`, `gstreamer1-plugins-bad-freeworld` | GStreamer plug-ins that use them (and a few extra formats) |
| `mesa-va-drivers-freeworld` | AMD hardware video decoding for H.264/HEVC |
| `intel-media-driver` | Intel hardware video decoding (Broadwell and newer) |

`mochi-drivers` no longer adds RPM Fusion or these two decoders when the ISO
already has them (NVIDIA's driver still comes from RPM Fusion nonfree).

Note: shipping patented codecs on an ISO is legal in most places but not
everywhere; RPM Fusion's own terms apply.
