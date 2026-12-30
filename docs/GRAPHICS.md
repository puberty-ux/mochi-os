# Graphics: which card gets what

Mochi's desktop needs a graphics driver that can calculate pictures ("3D"). Three more things depend on the card
and its driver, and Mochi finds them out at every start (how much work the desktop asks of the card can also be
[chosen](#four-modes)):

* **Who draws the mouse pointer.** Usually the graphics card, which costs nothing. Some drivers still take
  changes of the screen one by one instead of all in one go ("atomic"). With them, Hyprland's display library
  erases the card's pointer whenever something else changes. There Hyprland draws the pointer. A pointer drawn by
  Hyprland is part of every picture of the screen, so `mochi-screenshot` hides it for about a second. Other programs that
  take a picture of the whole screen will have it in there.
* **How apps and panels are drawn.** Usually GTK chooses by itself: Vulkan where the card has it, else OpenGL.
  On older NVIDIA cards with the open driver Mochi asks for OpenGL.
* **How strongly the glass is softened.** That is Hyprland's hardest work. The open NVIDIA driver
  [can't raise the clock](https://nouveau.freedesktop.org/PowerManagement.html) of cards before the GTX 16 series, so there
  Automatic is Balanced, and Hyprland gets 8 px in two passes instead of 28 to 32 px in three. The top bar and the dock look the
  same everywhere: the shell softens the wallpaper for them itself.

| Graphics card, driver | Pointer | Apps and panels | Automatic is | Tested |
|---|---|---|---|---|
| NVIDIA GTX 750 to GTX 10, open driver (`nouveau`) | the desktop (kernel 7.3), by itself the card again from kernel 7.4 on | OpenGL | Balanced, 8 px | pointer, glass: virtual PC. Drawing, speed: need a real card |
| NVIDIA GTX 16 / RTX 20 and newer, open driver | as above | usual way | Premium | no |
| NVIDIA, NVIDIA's own driver | the card | usual way | Premium | found, installed, built, signed, loaded with Secure Boot, taken away again: virtual PC. **It has never drawn a picture** |
| AMD, `amdgpu` | the card | usual way | Premium | same display method as the virtual PC |
| Old AMD cards, `radeon` | the desktop | usual way | Premium | pointer: virtual PC |
| Intel | the card | usual way | Premium | same display method as the virtual PC |
| No 3D driver | safe graphics: everything by the processor | the processor | Solid | virtual PC, with BIOS, UEFI and Secure Boot |

**No real card has been tried yet.** What only a real one can tell is on [the list](HARDWARE-CHECKLIST.md) (HW-2 to HW-8).

## Which driver Mochi offers

Settings > Display > Graphics. Nothing is installed without being asked for, and each one can be taken away again.

| Card | Offered | For |
|---|---|---|
| NVIDIA GTX 16, RTX 20 and newer | the current driver | speed, films, AI |
| NVIDIA GTX 750 to GTX 10, Titan V | 580xx, which gets security repairs only | the same. The open driver can't raise the clock of these cards |
| NVIDIA, older | nothing: the open driver stays | |
| AMD | full decoding of films; ROCm for the cards that it knows | films, AI |
| Intel since Broadwell (2014) | `intel-media-driver` | films |
| Intel before that | `libva-intel-driver` | films |

## Four modes

**Settings > Graphics > Speed and effects.** Colours, shapes and places are the same in all of them; each asks less of the
graphics card than the one above it. Automatic picks one for the card (the table above) and says which, and why. A choice
counts at once and stays.

| | Premium | Balanced | Low resource | Solid |
|---|---|---|---|---|
| Glass of panels and windows | what is behind it, softened 28 to 32 px in three passes | what is behind it, 14 px in two passes (8 px on slow cards) | the wallpaper, softened once and kept; menus are 90% solid | hardly see-through, nothing is softened |
| Bar and dock | the wallpaper, softened once by the shell | same | same | hardly see-through |
| Overview | the windows, softened with every picture | the shell's soft wallpaper | same | dark |
| Lens style | yes | yes | Frosted is shown | Frosted is shown |
| Movement | as chosen in Motion | same | 1.6 times as fast, 40% as far; dock icons keep their size | as chosen in Motion |
| Shadows, darkening around the launcher | yes | yes | no | yes |
| Quick Settings, when a page has another height | the glass glides there | it has the new height at once | same | same |

A blur strength, a style or a speed chosen on another page still counts where the mode has a use for it; the page says so
where it hasn't. *Low-resource mode* on the Accessibility page is the same thing as Low resource here.

What costs how much was measured ([Phase 3](repair/PHASE3-REPORT.md#4-how-smooth-it-is)). Fewer passes save little: most of the work
is the first and the last one. What counts is how much of the screen is softened, and how often:

* A panel over windows: its own area, with every picture while it opens. Nothing once it is there.
* The overview: the whole screen. That is why only Premium does it live.
* The kept wallpaper (glass of tiled windows, and all glass in Low resource): Hyprland softens it again with every picture
  in which the surface of the wallpaper changes, however little. So nothing on it may move while windows move; Mochi's mark waits
  until they are there.

## When something looks wrong

**Settings > Graphics** says who draws what right now, and why.

* *Mouse pointer*: Automatic, the desktop, or the graphics card. Counts at once.
* *Apps and panels*: Automatic, Vulkan, OpenGL, or the processor. "Switch now" restarts the bar and the dock;
  other programs follow when they are opened the next time.
* *Picture test*: draws the same rings, shadows and round corners all three ways, compares each picture with
  the processor's (which no graphics driver can spoil), and shows them side by side.
* *Restore defaults* goes back to Automatic.

**Settings > Glass**, *Blur, whole desktop*, shows the strength in use, and which mode makes it less than designed. A value chosen
there counts on every card.

In a terminal, `mochi-graphics` prints the same for a photo or a bug report, `mochi-graphics test` runs the
picture test.

## What happens by itself

| When | Then |
|---|---|
| A way of drawing can't start | GTK takes the next one (Vulkan, OpenGL, processor); Settings says so |
| The desktop crashes twice within two minutes while drawing | It starts again with a safer way and shows a message with a button to Settings, which stays until you react. The way is left out until the driver, Mesa, GTK or the kernel changes |
| Mochi uses OpenGL because of a known fault | The picture test runs once per driver version, half a minute after login; a wrong picture leads to a message |
| Hyprland itself can't start | Safe graphics (labwc), as before |

Reasons are written into `~/.local/state/mochi/session.log` (this start) and `graphics.json` (the last 20 changes).

## For developers

| File | Does |
|---|---|
| `rootfs/usr/share/mochi/python/mochi_graphics.py` | Detection, decision, memory, picture test |
| `rootfs/usr/bin/mochi-graphics` | The command; `start` for `mochi-session`, `stopped` for `mochi-shell.service` |
| `rootfs/usr/bin/mochi-session` | Asks before Hyprland starts, sets `MOCHI_POINTER`, `MOCHI_GLASS` (what this card needs) and `GSK_RENDERER` |
| `rootfs/usr/share/mochi/hypr/mochi.lua`, `mochi_look.py` | `cursor:no_hardware_cursors` from `MOCHI_POINTER` or the person's choice |
| `rootfs/usr/share/mochi/python/mochi_theme.py` | The modes (`performance`, `once`) and the strength of the blur: `soft` for what the shell softens, `blur` for Hyprland |
| `rootfs/usr/share/mochi/python/mochi_look.py` | What Hyprland is told. A rule always says everything it ever said: Hyprland keeps what a new version of a rule doesn't mention |
| `rootfs/usr/share/mochi/python/mochisettings/drawing.py` | The page |
| `tests/test_graphics.py`, `tests/test_session.sh`, `tests/test_look.py`, `tests/test_shell_ui.py`, `tests/vm/repair/phase1_*.py`, `phase3_*.py` | Tests |

A change for one kind of card is tied to the condition that needs it, never switched on for everyone. The pointer's
condition is the question the display library itself asks the driver (`DRM_CLIENT_CAP_ATOMIC`), not a driver's name.
