# Repair plan, Phase 0: audit and bug reproduction

23 December 2026. Nothing in the product was changed in this phase: `rootfs/`,
`kickstart/` and `boot/` are identical to the checkpoint. Only tests, test tools and
this folder are new.

* Checkpoint: branch `checkpoint-before-repair` (`d84e0a3`). Work branch: `repair`.
* What was tested: the 0.4 ISO exactly as people download it (build 51219658045, commit `10fc5d0`),
  in a virtual PC with KVM; the desktop's code in a container; and nine photos and three
  short videos of the owner's PC. Five longer videos could not be opened (over 10 MB).
* Words used below: **confirmed** = seen happening *and* found in the code.
  **Hypothesis** = fits everything known, but not proven yet.

## 1. Baseline

| | |
|---|---|
| Commit / build | `10fc5d0`, build 51219658045: all checks, ISO, BIOS and UEFI boot, regression test passed |
| Fedora / kernel | 45 / 7.3.10-300.fc45 |
| Hyprland / aquamarine (its display library) | 0.57.2-4 / 0.16.0-1 |
| labwc (safe graphics) | 0.20.2-2 |
| GTK / libadwaita / gtk4-layer-shell | 4.24.2-2 / 1.10.0-2 / 1.3.0-3 |
| Mesa (open graphics drivers) | 26.3.2-2 |
| Python / PyGObject | 3.15.3 / 3.58.1 |
| NVIDIA driver on the ISO | none; the open `nouveau` driver of the kernel is used |
| ISO | 2,487,212,032 bytes |

| | Virtual PC of these tests | The owner's PC |
|---|---|---|
| Processor, memory | 4 cores, 6 GB | i7-2700K, 16 GB |
| Graphics card | QEMU standard VGA (`bochs-drm`), and virtio for the pointer | GTX 1050 Ti (GP107, Pascal) |
| Kernel driver | `bochs-drm`, `virtio_gpu` | `nouveau` |
| Screen | 1280x800, 75 Hz | Philips, HDMI; 1080p at 60 Hz not yet read out |
| Who draws GTK windows | cairo (the processor), chosen by `mochi-session` | not set by Mochi. GTK then takes Vulkan (NVK) when it works: likely, not yet read out |

Glass as delivered: blur size 8, 3 passes, `new_optimizations` on, X-ray off. Surfaces: bar 1280x40, dock
1280x164 (the whole width; the visible glass is 701x72), desktop 1280x800. The invisible sheet that catches
clicks beside an open panel is full-screen but has no blur.

## 2. What works

* Start on a real PC from USB, Hyprland session, sound switching, AirPods with battery level, the NTFS disk in
  Files, Bluetooth search (the owner's photos).
* In the virtual PC: 26/26 film scenes, 50/50 apps and files, 11/11 codecs, 65/65 desktop checks, 16/16
  installation checks (Phase 4). None of that was touched.
* All three ways GTK can draw (cairo, OpenGL, Vulkan) give the same correct picture when the *processor* plays the
  graphics card: rings are complete, shadows soft, corners round. OpenGL and Vulkan differ by at most 1 of 255 levels.
* Minimised windows come back with their size, place, floating, maximised or fullscreen state.
* The frosting covers exactly the glass and its round corners. Mochi already asks for it the way the research
  report recommends (`backdrop-filter`), with the shadow outside.

## 3. Bug table

| ID | Problem | Reproduced? | Root cause | Status |
|---|---|---|---|---|
| B01 | Pointer disappears | **Yes**, in the virtual PC and on the owner's video | **Confirmed**: aquamarine erases it (3.1) | Fix candidate tested |
| B02 | GTK rings incomplete | Only on the owner's card | **Hypothesis**: Vulkan driver NVK on Pascal (3.2) | Needs the real PC |
| B03 | Shadows render incorrectly | Only on the owner's card | **Hypothesis**: same as B02 | Needs the real PC |
| B04 | Bright bar halo | **Yes** | **Confirmed**: light of the window below the bar (3.3) | Ready to fix |
| B05 | Glass transparency issue | **Yes**, exactly as described | **Confirmed**: frosting switches off below 45% (3.4) | Ready to fix |
| B06 | GPU performance | Measured in the virtual PC only | Blur is by far the largest cost (5) | Needs the real PC |
| B07 | Genie animation | It doesn't exist yet | Today: a picture shrinks and fades; when minimising it is hardly visible | Phase 4 |
| B08 | Window restoration | **Yes** | **Confirmed**: comes back where you are, not where it was (3.5) | Phase 4 |
| B09 | A hint label covers the panel's title | **Yes** (sound page; video: calendar, notifications) | **Confirmed**: hints stay on while a panel is open | Ready to fix |
| B10 | Square corners stick out of a rounded card in Settings | **Yes** | **Confirmed**: the highlighted row has no rounding, the card doesn't clip it | Ready to fix |
| B11 | Sharp text shines through the Settings window | @B11@ | @B11C@ | Ready to fix |
| B12 | No volume control on the bar's sound page | **Yes** | Never built there; Quick Settings has one | Phase 6 |
| B13 | Bluetooth and Wi-Fi can't be searched from the bar | **Yes** (Bluetooth); Wi-Fi needs an adapter | Bluetooth opens another window for it. The code for searching and pairing exists in Connections | Phase 6 |
| B14 | Technical device names ("GP107GL High Definition Audio Controller Digital Stereo (HDMI)") | **Yes** | **Confirmed**: PipeWire's raw description is shown | Phase 6 |
| B15 | Older apps (Music) stay white in dark mode | **Yes** | **Confirmed**: the theme they are told to use, `Adwaita-dark`, isn't on the ISO | Phase 6 (1 small package) |
| B16 | Night Light may do nothing with the open NVIDIA driver | Not visible in a virtual PC | **Hypothesis**: the old display path has no colour control; the switch would say "on" all the same | Needs the real PC |

Known since Phase 4 and still open: text login screen, plain boot menu, the welcome guide appears before the
wallpaper on the first start, the installer's last page sends feedback to Fedora, the guide opens at every login in
safe graphics.

### 3.1 B01: the pointer

Hyprland talks to the graphics card through the library aquamarine. It has a new way ("atomic") and an old one
("legacy"). Kernel 7.3.10 offers no atomic mode for `nouveau` (`nouveau_atomic = 0` in `nouveau_drm.c`), so the
owner's PC uses the old way. There, `src/backend/drm/impl/Legacy.cpp` does this with **every new picture on the
screen in which the pointer neither moved nor changed**:

    } else if (drmModeSetCursor(connector->backend->gpu->fd, connector->crtc->id, 0, 0, 0))

That call removes the pointer. A menu opens: new picture, pointer gone. The mouse moves: pointer back. The line is
there since June 2024 and still in the newest code (19 December 2026).

Reproduced in a virtual PC with a pointer chip, told to use the old way. The card's own log says:

| | old way | new way |
|---|---|---|
| Mouse at rest | visible | the pointer is drawn into the picture, always visible |
| A menu opens, mouse not moved | **erased** | visible |
| Mouse moves 4 px | visible | visible |
| The menu closes, mouse not moved | **erased** | visible |

It isn't an NVIDIA fault, so the condition for the fix should be "no atomic mode", not the name of a driver. Old AMD
cards with the `radeon` driver are in the same position. Hyprland's own protections for NVIDIA don't apply: it only
counts a driver whose name contains "nvidia".

@FIX@

### 3.2 B02 and B03: rings and shadows

GTK builds a ring, and every soft shadow, from eight pieces with the same small program on the graphics card
(`border_get_position` in `gsk/gpu/shaders/common.glsl`). Piece 0 is "top left". On the photos exactly the quarter
from 9 to 12 o'clock is missing, and shadows are wrong in the same places. The same program works on the processor
and on other cards, so the likely culprit is what the driver makes of it: Mesa 26.3 runs its Vulkan driver NVK on
Pascal by default, and GTK prefers Vulkan. Nothing in the release notes up to 26.3.3 mentions it.

To be tried on the real card, in this order: `GSK_RENDERER=gl`, then `cairo`.

### 3.3 B04: the strip

The bar has **no shadow**, so the report's explanation doesn't fit Mochi. Brightness of the bar at 12% opacity, with a
white window 14 px below it (0 = black, 255 = white):

| | middle of the bar | its last 7 rows |
|---|---|---|
| Frosted | 60 | 89 |
| Frosted, blur 16 px | 32 | 62 |
| Frosted, blur 8 px | 26 | 33 |
| **Lens** | 68 | **136** |
| Frosted, no window below | 26 | 26 |

The frosting takes in light from beyond its edge, and the "Lens" style bends 18 px of it into the rim. The picture
with Lens matches the owner's photo: a strip of about 7 px.

### 3.4 B05: seeing through

`mochi_look.py` tells Hyprland not to frost pixels below 45% opacity (panels) or 10% (bar). Those limits keep shadows
clean while a panel grows. But the opacity sliders go down to 0, and below the limit the frosting is simply off: with
"Everything" at -30 the menu is clear glass and the desktop icons stand between its words. At -100 the menu has no
glass at all. The default look is not affected. GTK already limits frosting to the glass, so the limits can be lower.

### 3.5 B08: windows

`show_window()` brings a window to the workspace you are on, and to the screen you are on. It never stored where the
window was. That was a decision, not an accident (macOS does the same); the repair plan asks for the original place.
@WINDOWS@

## 4. The research report against this code

| The report says | What was found |
|---|---|
| The pointer picture isn't shown by nouveau's pointer plane | It is shown, and erased again by aquamarine. The proposed setting still helps, see 3.1 |
| Unclear whether "auto" counts nouveau as NVIDIA | It doesn't (`Renderer.cpp`: the name must contain "nvidia") |
| Set `no_hardware_cursors = 1` with `hl.config` | Must be there at start-up. Typed into the running desktop it is accepted and has no effect until the pointer's picture changes |
| `hyprctl monitors` shows whether hardware pointers are in use | Not reliable: it says "true" on a screen that has no pointer chip |
| The halo is the bar's shadow | The bar has no shadow. It is the bright window below, and Lens |
| `misc:vfr = true` | Gone in 0.57.2. Pictures are only drawn when something changes anyway: 0.33% of a core at rest |
| Kernel 7.3 enables atomic mode for nouveau (from a source found later) | Not in 7.3.10. It comes with 7.4 and was reported to crash on exactly this chip, so `nouveau.atomic=1` is no shortcut |
| Wine: 773 MB download, 3 GB on disk | Fedora 45 today: `wine-core` 125 MB / 694 MB, `wine-mono` 78 MB / 311 MB, plus libraries. To be measured on the ISO in Phase 6 |
| `akmod-nvidia-580xx` for the GTX 1050 Ti | Exists (580.196.07). @NV@ |

## 5. Performance baseline (for Phase 3)

Virtual PC, the processor draws everything, so only comparisons count. While a 4 px dot keeps changing on the
screen:

| | delivered glass | blur 8 px | low resource | solid |
|---|---|---|---|---|
| Hyprland, nothing else happens | 169% of a core | 68% | 21% | 25% |
| Launcher opens and closes: slowest 5% of pictures | 80 ms | 55 ms | 27 ms | 27 ms |
| Pointer along the dock: slowest 5% | 53 ms | 28 ms | 14 ms | 14 ms |
| Changing workspaces: slowest 5% | 50 ms | 53 ms | 14 ms | 14 ms |

At rest (Phase 4): shell 0.03%, Hyprland 0.33% of a core. Memory: shell 69 MiB, Hyprland 233 MiB (it draws in
software here), whole system 1.1 GB.

On a real card nothing is measured yet. `tests/vm/repair/fps_probe.py` measures the same there.

## 6. Hardware profiles

| Graphics | Tested so far | Still needed |
|---|---|---|
| NVIDIA, open driver (GTX 1050 Ti) | Pointer: reproduced with the old display path. Rest: photos and videos | Phase 1 build on the owner's PC |
| NVIDIA's own driver, 580xx | The driver builds for the ISO's kernel | Installation on the owner's disk; can't run from the USB stick |
| AMD (`amdgpu`) and Intel | Same display path as the virtual PC | A PC with such a card. The i7-2700K has Intel graphics of its own: if the mainboard has a video socket, the same PC can test Intel |
| No driver at all | Safe session (labwc) in the virtual PC | nothing |

Workarounds are tied to the condition that needs them, never switched on for everyone.

## 7. What each fix needs

| By configuration | By code | By package | By testing on real hardware |
|---|---|---|---|
| B01 software pointer; B02/B03 `GSK_RENDERER`; B04 Lens values; B05 frosting limits; blur strength | detection for B01 and B02; opacity floor; B07 to B14; B16 | B15 (`adw-gtk3-theme`, 1.1 MB) | B02, B03, B06, B16, the 580xx driver, sleep and wake |

## 8. Risks

| Fix | Risk | Answer |
|---|---|---|
| Software pointer | A little more work for the card under the glass | Only where the old display path is used; measured before and after |
| `GSK_RENDERER=gl` on nouveau | May not cure the rings, or bring other faults | A drawing test in Settings > Graphics with all three; `cairo` as the safe choice; one click back |
| `cairo` on nouveau | The processor draws; the flying picture is off today without a "graphics card" | Separate the two questions in the code |
| Lower frosting limits | Shadows could get a halo while a panel grows | Filmed frame by frame at several opacities |
| Opacity floor | People who chose 0% see a change | 0% then means "the thinnest glass that still works" |
| Weaker blur | The approved look must stay | Comparison pictures; only the slow open driver gets the light profile |
| Restoring to the old workspace | Different from today | The screen follows the window, as asked in the plan |
| NVIDIA 580xx | Black screen if the build fails or Secure Boot refuses | Wait for the build, check the module, keep the old kernel and `nouveau`, one command to undo (missing today) |

## 9. Evidence

`docs/repair/phase0/`: reports and pictures. Tests: `tests/vm/repair/`. Film: see `docs/video/README.md`.
Runs: @RUNS@
