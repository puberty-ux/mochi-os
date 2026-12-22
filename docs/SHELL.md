# The Mochi desktop shell (Phase 3)

`mochi-shell` draws the Hyprland desktop: wallpaper, top bar, dock, launcher,
Quick Settings, the Today panel (calendar and notifications), the session
menu and the shortcuts sheet. It is one Python process (GTK 4 +
gtk4-layer-shell, the toolkit decided on 2026-12-20), started as the user
service `mochi-shell.service` when the Hyprland session starts, and restarted
by systemd if it ever crashes.

The safe-graphics session (labwc) keeps its minimal desktop on purpose:
wallpaper, notifications, fuzzel (Super + Space) and the welcome window.

## Where things live

| Part | File |
|---|---|
| Start-up (preloads gtk4-layer-shell, picks the renderer) | `rootfs/usr/bin/mochi-shell` |
| Keyboard shortcuts → shell (D-Bus, with fallbacks) | `rootfs/usr/bin/mochi-shell-ctl` |
| Service | `rootfs/usr/lib/systemd/user/mochi-shell.service` |
| Shell code | `rootfs/usr/share/mochi/python/mochishell/` (`app`, `bar`, `dock`, `launcher`, `quick`, `today`, `session`, `desktop`, `services`, `style`) |
| Shared modules | `mochi_apps`, `mochi_hypr`, `mochi_notify`, `mochi_power`, `mochi_prefs`, `mochi_keyboard`, `mochi_sysinfo`, `mochi_tips` (+ the Phase 1 `mochi_net`, `mochi_bt`, `mochi_sound`) |
| Mochi Settings | `rootfs/usr/bin/mochi-settings` |
| Task Manager | `rootfs/usr/bin/mochi-taskmanager` |
| Mochi Commands (command tips) | `rootfs/usr/bin/mochi-commands`, `rootfs/usr/share/mochi/tips.txt`, `rootfs/etc/profile.d/mochi-tips.sh` |
| Welcome guide | `rootfs/usr/bin/mochi-welcome` |
| Per-user settings | `~/.config/mochi/shell.json` (theme, dock, pinned apps, favourites, recent apps…), `monitors.lua`, `input.lua` |

## Every control and what it really talks to

| Control | Real source / action |
|---|---|
| Workspace dots, app name | Hyprland IPC (`.socket.sock` queries, `.socket2.sock` events); click = `hl.dsp.focus({ workspace = n })` |
| Clock | Local time; format follows GNOME's clock settings (24 h/12 h, weekday, date, seconds), which the Date & Time page changes |
| Network icon / Wi-Fi tile and list | NetworkManager over D-Bus (`mochi_net`), refreshed on its signals |
| Bluetooth icon / tile / devices | BlueZ over D-Bus (`mochi_bt`); hidden when the PC has no adapter |
| Volume, microphone | PipeWire (`pw-dump` state, `wpctl` changes), refreshed by `pw-dump --monitor` |
| Battery, power mode | UPower, power-profiles API (tuned-ppd); battery hidden on desktops |
| Brightness | `/sys/class/backlight` + logind `SetBrightness` (no root); hidden where the screen has no backlight control |
| Do Not Disturb | mako's `do-not-disturb` mode (critical notifications still show) |
| Notification centre | mako (`makoctl list/history -j`); new ones noticed through a session-bus monitor |
| Night Light | `hyprsunset` as a transient user service; disabled outside Hyprland |
| Dark style | `~/.config/mochi/shell.json` + `color-scheme`/`gtk-theme` (apps), mako's `dark` mode |
| Airplane mode | NetworkManager Wi-Fi + mobile radios and BlueZ power; disabled when there are no radios |
| AI Boost | `mochi-lowram on/off` (polkit) |
| Dock dots | Hyprland's window list, matched to desktop entries |
| Lock | `mochi-lock` (hyprlock; refuses on the live USB, where there is no password) |
| Sleep, restart, shut down | logind (`Suspend`/`Reboot`/`PowerOff`, polkit decides), after a confirmation |
| Log out | Hyprland `hl.dsp.exit()` (logind `Terminate` elsewhere), after a confirmation |
| Launcher apps | Installed desktop entries only (GLib already drops entries whose program is missing); started with `gio launch` in their own `app-mochi-<id>-….scope` |

## Keyboard

| Keys | What |
|---|---|
| Super + Space | Launcher (type to search, Enter starts, arrows move, Esc closes) |
| Super + S | Quick Settings |
| Super + N | Calendar and notifications |
| Super + D | Move keyboard focus into the dock (arrows, Enter, Esc) |
| Super + Shift + E | Session menu (lock, sleep, log out, restart, shut down) |
| Super + / | All shortcuts |
| Ctrl + Shift + Esc | Task Manager |
| Alt + Shift | Next keyboard layout (when more than one is chosen) |

If the shell isn't running, Super + Space opens fuzzel and Super + Shift + E a
plain session menu, so the keys never do nothing.

## Reduced motion and light/dark

`reduced_motion` switches off the shell's transitions, Hyprland's animations
(`hl.config({ animations = { enabled = false } })`) and GTK apps' animations
(`enable-animations`). "Automatic" style is dark from 19:00 to 07:00.

## Tests

* `tests/test_shell.py` — modules against fakes: desktop entries, a fake
  Hyprland IPC server, a fake `makoctl`, python-dbusmock UPower/power
  profiles/logind, real child processes for End task, autostart folders,
  keyboard layouts, the tips file, the CSS.
* `tests/test_shell_ui.py` — the real shell on headless labwc: every popup
  opens and closes, tiles change the real service, notifications and the
  badge, dark mode, Settings changes reaching the shell; then every Settings
  page, Task Manager tab, Commands topic and welcome step builds.
* `scripts/record-demo.py` `SHELL_SCRIPT` — on the booted ISO in a VM:
  layers, reserved space, popups, dock running state, workspaces, each tile
  against the service, notifications, reduced motion, keyboard layouts,
  crash recovery, fallbacks, Settings pages, Task Manager (End task and
  restart on real systemd scopes), command tips, codecs, memory.
