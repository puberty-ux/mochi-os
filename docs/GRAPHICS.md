# Graphics: which card gets what

Mochi's desktop needs a graphics driver that can calculate pictures ("3D"). Three more things depend on the card
and its driver, and Mochi finds them out at every start:

* **Who draws the mouse pointer.** Usually the graphics card, which costs nothing. Some drivers still take
  changes of the screen one by one instead of all in one go ("atomic"). With them, Hyprland's display library
  erases the card's pointer whenever something else changes. There Hyprland draws the pointer. A pointer drawn by
  Hyprland is part of every picture of the screen, so `mochi-screenshot` hides it for about a second. Other programs that
  take a picture of the whole screen will have it in there.
* **How apps and panels are drawn.** Usually GTK chooses by itself: Vulkan where the card has it, else OpenGL.
  On older NVIDIA cards with the open driver Mochi asks for OpenGL.
* **How strongly the glass is softened.** That is Hyprland's hardest work. The open NVIDIA driver
  [can't raise the clock](https://nouveau.freedesktop.org/PowerManagement.html) of cards before the GTX 16 series, so there
  Hyprland gets 8 px in two passes instead of 28 to 32 px in three. The top bar and the dock look the same everywhere: the shell
  softens the wallpaper for them itself.

| Graphics card, driver | Pointer | Apps and panels | Glass | Tested |
|---|---|---|---|---|
| NVIDIA GTX 750 to GTX 10, open driver (`nouveau`) | the desktop (kernel 7.3), by itself the card again from kernel 7.4 on | OpenGL | light | pointer, glass: virtual PC. Drawing, speed: need a real card |
| NVIDIA GTX 16 / RTX 20 and newer, open driver | as above | usual way | as designed | no |
| NVIDIA, NVIDIA's own driver | the card | usual way | as designed | no |
| AMD, `amdgpu` | the card | usual way | as designed | same display method as the virtual PC |
| Old AMD cards, `radeon` | the desktop | usual way | as designed | pointer: virtual PC |
| Intel | the card | usual way | as designed | same display method as the virtual PC |
| No 3D driver | safe graphics: everything by the processor | the processor | solid, nothing to soften | virtual PC |

## When something looks wrong

**Settings > Graphics** says who draws what right now, and why.

* *Mouse pointer*: Automatic, the desktop, or the graphics card. Counts at once.
* *Apps and panels*: Automatic, Vulkan, OpenGL, or the processor. "Switch now" restarts the bar and the dock;
  other programs follow when they are opened the next time.
* *Picture test*: draws the same rings, shadows and round corners all three ways, compares each picture with
  the processor's (which no graphics driver can spoil), and shows them side by side.
* *Restore defaults* goes back to Automatic.

**Settings > Glass**, *Blur, whole desktop*, shows the strength in use, and why it is less than designed. A value chosen there counts
on every card.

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
| `rootfs/usr/share/mochi/python/mochi_theme.py` | The strength of the blur: `soft` for what the shell softens, `blur` for Hyprland |
| `rootfs/usr/share/mochi/python/mochisettings/drawing.py` | The page |
| `tests/test_graphics.py`, `tests/test_session.sh`, `tests/test_shell_ui.py`, `tests/vm/repair/phase1_*.py` | Tests |

A change for one kind of card is tied to the condition that needs it, never switched on for everyone. The pointer's
condition is the question the display library itself asks the driver (`DRM_CLIENT_CAP_ATOMIC`), not a driver's name.
