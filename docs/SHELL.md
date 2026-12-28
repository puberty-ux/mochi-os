# The Mochi desktop shell

`mochi-shell` draws the desktop: wallpaper, desktop icons, top bar, dock,
launcher, Quick Settings, notifications, calendar, overview, Mochi AI at hand,
session sheet and the list of shortcuts. It is one Python process (GTK 4 +
gtk4-layer-shell, the toolkit decided on 2026-12-20), started as the user
service `mochi-shell.service` when the session starts, and restarted by systemd
if it ever crashes. How it should look is in [DESIGN.md](DESIGN.md).

Both sessions use the same shell:

| | Hyprland (normal) | labwc (safe graphics) |
|---|---|---|
| Needs a graphics driver | yes | no |
| Panels | real frosted glass (blur) | solid, same shapes and colours |
| Movement | all of it | none (plain cuts) |
| Windows | tiled, floating, pinned, overview | floating, minimise, maximise |
| Greyed out, with the reason | – | overview, tile/float, move to a workspace, screen settings |

## Where things live

| Part | File |
|---|---|
| Start-up (preloads gtk4-layer-shell, picks the renderer) | `rootfs/usr/bin/mochi-shell` |
| Keyboard shortcuts → shell (D-Bus, with fallbacks) | `rootfs/usr/bin/mochi-shell-ctl` |
| Service | `rootfs/usr/lib/systemd/user/mochi-shell.service` |
| Shell code | `rootfs/usr/share/mochi/python/mochishell/` |
| Every colour and glass value | `mochi_theme.py` |
| The soft wallpaper behind the bar's and the dock's glass | `Frost` in `mochishell/desktop.py` |
| The person's settings: defaults, checks, old files translated | `mochi_prefs.py` → `~/.config/mochi/shell.json` |
| Files handed to other programs (Hyprland, mako, lock screens, fuzzel, GTK apps) | `mochi_look.py` |
| Wallpapers | `mochi_wallpaper.py`, `rootfs/usr/share/mochi/wallpapers/` (sources in `artwork/wallpapers`) |
| What happens to freed memory | `mochi_memory.py` |
| Icons and the hand logo | `mochi_icons.py`, `mochi_tiles.py`, `rootfs/usr/share/mochi/icons`, `…/logo`, icon themes `Mochi` and `Mochi-Colour` |
| Mochi Settings | `rootfs/usr/bin/mochi-settings`, code in `mochisettings/` (`app`, `look`, `desk`, `system`, `care`); its pages and their eleven groups in `mochi_pages.py` |
| More Features | `mochi_features.py` (the fixed list), `rootfs/usr/bin/mochi-features` (the part that runs as root) |
| Drivers, earlier states, Windows programs, language | [SYSTEM.md](SYSTEM.md) |
| Mochi Share | [NETWORKING.md](NETWORKING.md) |
| The tour of the desktop (`mochi-shell-ctl tour`) | `mochishell/tour.py` |
| The glass window Mochi's own apps share | `mochi_ui.py` |
| Other Mochi apps | `mochi-taskmanager`, `mochi-commands`, `mochi-connections`, `mochi-ai-panel`, `mochi-welcome`, `mochi-share`, `mochi-windows` |
| Hyprland's setup | `rootfs/usr/share/mochi/hypr/mochi.lua` (Mochi's), then `~/.config/mochi/look.lua`, `input.lua`, `monitors.lua` (written by Settings), then `~/.config/hypr/hyprland.lua` (yours, wins) |
| Safe session's setup | `rootfs/usr/share/mochi/labwc/` |

A Hyprland, lock-screen or notification file from an earlier Mochi that you
never touched makes way for the new setup (kept as `….before-glass`); one you
changed is left alone and wins.

## Every control and what it really talks to

| Control | Real source / action |
|---|---|
| Workspaces, app name, window menus | Hyprland IPC (`.socket.sock` queries, `.socket2.sock` events); labwc: `ext-workspace` and `wlr-foreign-toplevel-management` |
| Clock | Local time; 12 or 24 h, weekday, date and seconds are Settings → Top bar |
| Calendar's events | The files Calendar (Evolution Data Server) saved; read only |
| Weather (off until you add it) | GNOME's weather library, for the first city in the Weather app; greyed out with the reason while there is no city or no network |
| Network icon, Wi-Fi tile and list | NetworkManager over D-Bus (`mochi_net`), refreshed on its signals. The icon in the bar shows the connection that NetworkManager sends everything through; the tile always shows the Wi-Fi |
| VPN tile | VPN connections NetworkManager knows; left out when there are none |
| Bluetooth icon, tile, devices | BlueZ over D-Bus (`mochi_bt`); left out when the PC has no adapter. When the kernel itself holds Bluetooth off (after an airplane key, or another system), the tile unlocks it (`/dev/rfkill`, open to the person at the PC) |
| Volume, microphone, outputs | PipeWire (`pw-dump` state, `wpctl` changes), refreshed when `pw-dump --monitor` reports a device or a new default (not for every program that asks PipeWire something: asking is such a program too) |
| Apps that play | Their streams in PipeWire. An app with several (a browser's tabs) is one line; short sounds don't count. A line stays while the mouse or the keyboard is on the list, also when the app has just stopped. PipeWire remembers how loud each app was |
| Pair a new device | BlueZ: 30 seconds of searching, then its own pairing questions (`mochi_bt.Agent`), asked in the panel. Closing the panel means no. The agent is only there while a device is being paired |
| Sign-in pages (hotel, café) | NetworkManager's connectivity check with Fedora's address (`NetworkManager-config-connectivity-fedora`); the message opens that address in the browser, and the network answers with its own page |
| Battery, power mode | UPower, power-profiles API (tuned-ppd); battery left out on desktops |
| Brightness | `/sys/class/backlight` + logind `SetBrightness` (no root), refreshed when the kernel says that it changed; left out where the screen has no backlight control |
| Notifications | mako stays the one notification service. While the shell runs, a mako mode hides mako's own popups and the shell draws them; if the shell stops, mako draws them again |
| Do Not Disturb, apps that may not interrupt | mako's `do-not-disturb` mode, also when somebody else switches it, and again after the next login (`do_not_disturb` in `shell.json`); per-app switches in Settings → Notifications |
| Picture of a notification | The app that sent it, the picture it brought, or what it is about (its icon name): battery, printer, network, Bluetooth, sound, a USB drive, a warning; a bell when nothing says more |
| Night Light | `hyprsunset` as a transient user service, which tints the screen in the graphics card. Where the card or its driver can't (nouveau on older NVIDIA cards, virtual PCs), Hyprland tints the picture while it draws (`hypr/night.frag`). Greyed out in the safe session |
| Light, dark, automatic | `shell.json` + `color-scheme`/`gtk-theme` (all apps), the generated files (mako, lock screens, fuzzel) |
| Airplane mode | NetworkManager Wi-Fi + mobile radios and BlueZ power (`mochi_radio`); what was on before is written down and comes back, nothing else; greyed out when there are no radios |
| AI Boost | `mochi-lowram on/off` (polkit); its state is read from `/run/mochi/lowram.state`, also when a key or the memory watcher switched it |
| Screen recording | `wf-recorder` through `mochi-record`; saved to Videos/Recordings; the bar shows a red stop button while it runs, also when it was started in a terminal (`mochi-record` tells the shell) |
| Dock marks | The real window list, matched to desktop entries; a window without a known name counts for the app whose program opened it. The menus and hints of X11 apps are no windows, though Hyprland lists them. A question of the system (your password, may an app use the camera) gets no icon, unless it is minimised |
| Minimise (Hyprland has none) | The window waits on a hidden workspace; the dock shows it and brings it back to its place ([below](#minimised-windows)) |
| Trash in the dock and on the desktop | The Trash of the home folder; "Empty" asks first |
| Overview | Fresh still pictures, taken with grim when it opens |
| Mochi AI at hand | The local engine (Ollama) of the Mochi AI app; Stop ends the answer and the engine's work |
| Lock | `mochi-lock`: hyprlock, or swaylock in the safe session; refuses on the live USB, where there is no password. Before the PC sleeps, too ([SYSTEM.md](SYSTEM.md#sleeping-and-who-may-come-back)) |
| Sleep, restart, shut down | logind (`Suspend`/`Reboot`/`PowerOff`, polkit decides), after a confirmation |
| Log out | Hyprland `hl.dsp.exit()` (logind `Terminate` elsewhere), after a confirmation |
| Launcher apps | Installed desktop entries only (GLib already drops entries whose program is missing); started with `gio launch` in their own `app-mochi-<id>-….scope` |
| Launcher files, settings, commands | File names in the home folder (nothing inside files), Mochi Settings' pages, the command tips |

## Keyboard

| Keys | What |
|---|---|
| Super + Space | Launcher (type to search, arrows, Enter, Esc) |
| Super + Tab | Overview of windows and workspaces (safe session: next window) |
| Super + S | Quick Settings |
| Super + N | Notifications |
| Super + A · Super + Shift + A | Mochi AI at hand · the Mochi AI app |
| Super + D | Keyboard into the dock (arrows, Enter, Esc) |
| Super + I | Mochi Settings |
| Super + Enter | Terminal |
| Super + L | Lock |
| Super + Shift + E | Lock, sleep, log out, restart, shut down |
| Super + / | All shortcuts |
| Super + Q · M · F · V · J | Close · minimise · full screen · float (safe session: maximise) · other split |
| Super + arrows · Shift | Go to a window · move the window |
| Super + 1…0 · Shift | Go to a workspace · send the window there |
| Alt + Tab | The window you used before |
| Super + drag · right drag | Move · resize a window |
| Print, Super + Shift + S · Shift + Print | Picture of an area · of the whole screen |
| Super + Shift + P | Record the screen (again: stop) |
| Super + Shift + V | Clipboard history |
| Super + Shift + R | AI Boost |
| Super + plus, minus | Magnifier |
| Super + Alt + S | Screen reader (Orca) |
| Ctrl + Shift + Esc | Task Manager |
| Alt + Shift | Next keyboard layout (when more than one is chosen) |

If the shell isn't running, Super + Space opens fuzzel and Super + Shift + E a
plain session menu, so the keys never do nothing.

## Reduce motion, the four modes, automatic style

*Reduce motion* switches off the shell's movement, Hyprland's animations and
GTK apps' animations (`enable-animations`). *Premium*, *Balanced*, *Low
resource* and *Solid* decide how much the desktop asks of the graphics card
([GRAPHICS.md](GRAPHICS.md)). The safe session is always solid, with movement
off. *Automatic* style is dark from 19:00 to 07:00.

## Minimised windows

Hyprland has no minimise. Four files do it together:

* `hypr/windows.lua` runs inside Hyprland. It puts a window on the hidden
  workspace `special:mochi-minimised` and writes on the window, as a tag, where it
  belongs: workspace, screen, place, size, tiled beside which windows, full
  screen, pinned. So it is still known when the desktop or Hyprland's setup starts
  anew, and it is gone when the window is. A tiled window keeps its size while it
  is away: the app inside notices nothing.
* `mochi_still.py` takes a picture of the window: straight from Hyprland over
  Wayland's `ext-image-copy-capture`, without starting a program. Hyprland refuses it as
  long as the window's size changes; then `mochi.hold` gives the window its new
  size at once, and it is asked again. Where Wayland can't be asked directly, grim is.
* `mochishell/ghost.py` lets the picture fly. *Away:* it lies down exactly over the
  window; when it is on the screen the window goes, and the picture flies into the
  icon (380 ms). *Back:* the window goes to its place, unseen, so the others make
  room; the picture flies there (360 ms); the window appears under it. A change of
  mind turns the picture round where it is. No picture, no graphics card, movement
  off, Low resource: the window just fades.
* `mochishell/flight.py` draws the way. *Fly* is what everybody gets. *Genie*
  (Settings → Motion → Minimise) is an experiment: the same picture, cut into 48
  strips that are bent into a funnel. It is **not** a plugin for Hyprland, so
  there is nothing that has to match Hyprland's version. If it ever fails, windows
  fly the plain way.

What follows from it: Super + M, the dock, the Window menu and Mochi apps' own
button all go this way. Alt + Tab leaves minimised windows alone while there is
another window. An app that is opened again while its window is minimised, or on
another workspace, comes to the front. After a double click on an icon the app is
there, whatever it was before: the second half within 0.4 seconds starts nothing
and sends nothing away. If the desktop isn't running, Super + M and
`mochi-shell-ctl restore` still work, without the flight.

Hyprland puts the pointer into the middle of a window that gets the keyboard.
`mochi.front` and `mochi.back` put it back to where the hand left it, for example
on the dock. Only when it would lie over another window it goes along: that one
would take the keyboard back with the next movement (`follow_mouse`). Alt + Tab
is Hyprland's own.

Two limits:

* Up to four tiled windows come back exactly where they were (with four whose sizes
  were changed by hand: 398 of 400). Of five or six on one workspace about every
  fourth comes back beside another neighbour, because Hyprland can put a window
  only beside one other window, not beside a group of them.
* An app that draws a minimise button of its own can't be helped: Hyprland 0.57
  drops its request (`CWindow::onUpdateState`). That is why GTK apps show only
  Close here, and Mochi's own apps ask the desktop instead.

## Seven rules for whoever changes the shell

* **A panel's surface keeps its size while it is shown.** Hyprland stretches the
  old picture of a surface that gets another size, for 300 ms: letters are
  squashed. A panel says how big it can become (`most()`), its surface has that
  size from the start, and the panel moves inside it (`Room`, `Popup` in
  `common.py`). A notification card gets its room once, not picture by picture.
* **One mover per thing.** Hyprland moves surfaces in and out (`layersIn`,
  `layersOut`); the shell moves what is inside them. Where the shell moves the
  surface's whole content itself (cards, the flying window), Hyprland's rule says
  `no_anim`.
* **A handler doesn't hold the widget it belongs to.** GTK frees a widget's
  handlers with the widget, so the two would keep each other forever. Ask the
  gesture (`g.get_widget()`), or connect a function that gets the button.
  `tests/test_shell_life.py` does everything a dozen times and counts.
* **What is free goes back.** The C library keeps freed memory for the next
  time. `mochi_memory.py` makes big pieces go at once, and `Shell.tidy()` gives
  back the rest four seconds after the last panel closed. Call it when something
  big goes.
* **A word from GTK about the pointer isn't a movement.** After every layout it
  says where the pointer is, also when it rests. Whoever answers that with another
  layout never comes to an end: the dock was drawn sixty times a second while the
  mouse lay on it. Compare with where it was. `tests/vm/repair/phase7_idle.py`
  counts the pictures while nothing moves.
* **Timers sleep when the PC sleeps.** What shows the time or waits for one is asked
  again in `Shell.awake()`.
* **No movement that comes from a stylesheet's `animation`.** GTK starts it anew
  when something about the widget's style changes. Use a `transition`, or a
  `Tween` with the frame clock (`Place` in `notes.py`). And a `Gtk.Revealer` cuts
  off shadows and round corners while it moves.

## What it can't do, and why

* File, Edit and View menus of apps: most Linux apps don't share them, so the
  bar has Window, Go and Help menus that work with every app.
* GNOME and other apps hide their own minimise button on Hyprland (it has no
  minimise to offer). Use Super + M, the Window menu or the dock; Mochi's own
  apps have a working button.
* On a small screen, with big letters or many parts, not all of the bar fits. The
  parts in `GIVES_WAY` (`bar.py`) step aside one after the other, weather and
  numbers first; the clock, the network, the sound and the way to switch off never do.
* Blur strength is one value for the whole screen. Each panel can switch blur
  off and has its own opacity, tint, border and corner. A window moved under the
  top bar or the dock doesn't show through them: they show only the wallpaper.
* Orca's own keyboard commands need GNOME; it still reads what gets the focus.

## Tests

* `tests/test_look.py`: themes and contrast on every wallpaper, settings file
  (defaults, broken values, old files), wallpapers, icons, the generated files,
  calendar files, Settings' own logic.
* `tests/test_shell.py`: modules against fakes: desktop entries, a fake
  Hyprland IPC server, a fake `makoctl`, python-dbusmock UPower/power
  profiles/logind, real child processes for End task, autostart folders,
  keyboard layouts, the tips file.
* `tests/test_sleep.py`, `tests/test_idle.py`: locked before it sleeps (a pretend
  logind), and hypridle's file (read by the real one). `tests/test_session.sh`: which
  desktop comes when Hyprland can't start, crashes, or somebody's own file has a
  mistake, also with Hyprland's real guard.
* `tests/test_shell_life.py`: the shell driven from inside: nothing stays behind,
  surfaces keep their size, screens come, go and change without the others
  noticing.
* `tests/test_rest.py`: Task Manager and Mochi AI with the mouse resting on them: how
  many pictures a second, and whether the lines stay the same widgets.
* `tests/test_windows.py`: `windows.lua` in a pretend Hyprland with the same tiles
  (`windows_sim.lua`): thousands of random layouts, minimised and brought back.
* `tests/test_flight.py`: the flight in the real shell: changes of mind, no
  picture, a late picture, a slow Hyprland, a window or a screen that goes
  meanwhile, the genie. `test_flight.py gl` draws it with OpenGL.
* `tests/test_shell_ui.py`: the real shell and the real Settings window on
  headless labwc: every panel and menu opens and closes, tiles change the real
  service, notifications, windows, minimise, wallpapers, looks, dock and bar
  settings; the same with pretend network, battery and power services; the same
  with a pretend Hyprland (`tests/fake_hyprland.py`); then every page of every
  Mochi app builds. `tests/drive_settings.py` presses the buttons in Settings.
* `scripts/preview-vm.py` + `tests/vm/scene.py`: this branch's desktop laid over
  an existing ISO in a virtual PC with real Hyprland, about 10 minutes, with
  pictures of everything.
* `scripts/record-tour.py`: the film. Boots an ISO in a virtual PC, uses it with
  real key presses and clicks, checks what happened and films it.
* `scripts/install-test.py`: installs an ISO on an empty disk through the installer,
  starts the installed system, logs in, locks and unlocks, changes the look, restarts
  and checks what stayed; also that no service failed and every system file is root's.

Two rules the tests taught us. **Asking must not be news:** a watcher that reacts to a
signal must not cause that signal by looking (PipeWire clients, systemd units), or the
PC never rests. **Click areas are measured with `compute_bounds()`:** `get_width()`
leaves out the padding, and the edges of the panel let clicks through.

The tests ask the running shell through one extra D-Bus action, `test`: what is
on screen (`state`), where a button is (`where:`), or press it (`press:`). Only
programs of the same person can reach it, and those can press keys anyway.
