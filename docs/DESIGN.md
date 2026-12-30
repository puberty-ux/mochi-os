# Mochi Glass: the official design

Approved by the owner on 2026-12-22 ("Everything was great so start"), with all
ten wallpapers and the hand logo. This file is the reference for the code. The
pictures are in [design/pictures](design/pictures), the clickable prototype in
[design/prototype](design/prototype).

What must stay true everywhere:

* Monochrome is the default. Colour is one click away, never forced.
* The wallpaper stays visible behind panels, and text stays readable on it.
* Wallpaper, interface colours and glass are independent settings.
* Every control does something real. No sample values.
* Movement explains where something came from. Nothing bounces, and nothing goes on for longer than what it
  shows: the arcs of the Wi-Fi go round only while a network is being joined.

## Looks

A look is only a list of numbers, so all of them live in one place:
`rootfs/usr/share/mochi/python/mochi_theme.py`. Colours are `r,g,b`; `fg` is
main text, `fg2` small text, `sel` the selected item, `trk` slider tracks.

| Token | Pure Monochrome (default) | Soft Silver | Dark Graphite | Colourful Glass |
|---|---|---|---|---|
| Panel tint, opacity | 216,218,222 at 74% | 248,249,251 at 80% | 24,25,28 at 70% | 58,30,92 at 60% |
| `fg` / `fg2` | `#0f1012` / `#34363a` | `#101113` / `#4a4d53` | `#f4f5f6` / `#bcbfc5` | `#ffffff` / `#e4d6f2` |
| Card | white 36% | 20,21,24 at 6.5% | white 8.5% | white 13% |
| Border, highlight, shadow | 52%, 62%, 36% | 80%, 90%, 24% | 15%, 18%, 50% | 28%, 34%, 38% |
| Blur, saturation | 28, 1.15 | 30, 1.1 | 30, 1.2 | 32, 1.55 |
| Corner | 24 | 24 | 24 | 26 |
| `sel` = accent / text on it | `#1b1c1f` / `#ffffff` | `#2a2b2f` / `#ffffff` | `#eceef0` / `#111214` | `#ffb38a` / `#2b0f1c` |
| Top bar | 16,17,19 at 46%, white text | 246,247,249 at 74%, dark text | 14,15,17 at 56%, white text | 46,24,82 at 48%, white text |
| Dock | 176,179,185 at 38% | 250,251,253 at 52% | 40,42,46 at 52% | 255,190,190 at 26% |
| Window | 226,228,231 at 86% | 246,247,249 at 90% | 26,27,30 at 86% | 52,28,84 at 84% |
| Icons | Monochrome | Monochrome | Monochrome | Colour |
| Suggested wallpaper | First Light | Silver Forms | Eclipse | First Light, Dusk |

**Custom** starts from any look and changes glass tint, accent and icons.

* Accents: Graphite `#1b1c1f`, Silver `#eceef0`, Blue `#8db8ff`, Green
  `#7fe3c0`, Violet `#c6b0ff`, Orange `#ffb38a`, Red `#ff9a94`, Yellow
  `#ffd97a`, or any colour. Text on the accent is picked for contrast.
* Glass tints: Clear silver, Graphite, Blue 16,30,58, Green 12,40,36, Purple
  44,26,84, Orange 66,34,18, Red 64,16,20.
* Ready palettes: Blue and silver, Green and graphite, Purple and blue, Orange
  and charcoal, Red and black, and Mochi Hills (the first Mochi look).

**High contrast** makes panels 97% to 99% solid with strong borders.

## Glass

One recipe for every surface: a soft light from the top edge that fades out at
38% of the height, over the tint; a 1 px border; a 1 px inner highlight on the
top edge; one wide soft shadow and one close one. Each part (top bar, dock,
launcher, Quick Settings, notifications, widgets) can have its own opacity,
border, highlight, reflection, shadow and corner, and can switch blur off.
Blur strength is one value for the screen.

**Who softens what.** Hyprland blurs what is behind windows and panels. Behind
the top bar and the dock there is only the wallpaper, so the shell shows it in
them itself, softened once per wallpaper: no bright window can shine in, and the
graphics card has less to do. (A dock that hides comes out over windows; there
Hyprland does it.) The width, the contrast and the colours follow Hyprland's own
formulas, so all glass looks like one kind (`frost()` in `mochi_look.py`). This is
the design, called Premium in Settings. Three more modes ask less of the graphics
card and change nothing but the softness, the shadows and how much moves
([GRAPHICS.md](GRAPHICS.md#four-modes)); the bar and the dock keep the full
softness in all but Solid. Cards that their driver can't run at full speed start in
Balanced, with 8 px of blur, unless a person chose otherwise.

**Two styles.** Frosted is the plain one. Lens is lighter, like milk glass (a thin
layer of `#eef5ff`, mixed in as light), and bends what is behind Mochi's windows at
their edges. Neither lets anything sharp through.

**0% is the thinnest glass**, not none: 15% solid. 100% is a solid panel. Thinner,
and what lies behind the glass would read like a part of it.

**Readability.** Small text needs 4.5:1 against the panel over the brightest or
darkest part of the wallpaper behind it. Mochi measures the wallpaper and raises
the opacity when the chosen value would fail, for panels over the desktop's
icons and over windows by as much more as their text needs. The lowest values on
the worst wallpaper are 73% (Pure), 76% (Silver), 77% (Graphite), 75%
(Colourful).

## Sizes (px at 100%)

| Part | Size | Place | Corner | Inside |
|---|---|---|---|---|
| Top bar | 40 high, full width | Top edge | none | Buttons 32, corner 10; icons 18; text 13.5 |
| Workspaces | 40 × 26 each | Middle of the bar | 9 | A 4 px dot under spaces with windows |
| Launcher | 720 × 636 | 126 from the left, 104 from the bottom | 24 | Search 52; categories 164 wide; icons 56, five in a row |
| Quick Settings | 336 wide | 14 from the right, 50 from the top | 24 | Tiles 84, corner 15, gap 8; slider line 6, knob 20 |
| Notifications | 336 wide | Under the panel above | 24 | Icon 38; at most three lines |
| Calendar | 322 wide | Under the clock | 24 | Clock 40 |
| Dock | Icons 52 (36 to 72), gap 10 | 12 from the edge | 26 | Icon corner 27%; dot 4; active app 16 × 4 |
| Desktop icons | 54, column 88 | 20 from the left, 66 from the top | 27% | Label 12.5 with a soft shadow |
| Windows | Title bar 46 | 14 from the edges and between | 18 | Buttons 28: minimise, maximise, close |
| Menus | 228 wide or more | 8 under the bar | 16 | Rows 34, icon 16, shortcut on the right |
| Settings | 1140 × 712 | Middle | 18 | Side list 224; rows 50 or more; switch 46 × 27 |
| Lock screen | Clock 148 | 118 from the top | Field 24 | Password field 300 × 48, picture 88 |

Small screens: at 1366 × 768 the launcher is 560 high, Settings takes 90% of
the width and the dock uses 44 px icons. A dock that is too long shrinks to 36,
then shows a "more" button. Under 1180 px the Window, Go and Help menus move
into the app menu.

Several screens: the bar on every screen, the dock on the main one or all,
panels where the pointer is, one wallpaper for all or one per screen, and the
lock screen on all of them.

## Type

Geist for everything, Vazirmatn for Persian, Pashto and Arabic, Noto for other
scripts, Adwaita Mono in the terminal. Sizes 148 / 40 / 25 / 16 / 14 / 13.5 /
12.5 px, weights 400 to 600. Text follows the text-size setting (100 to 200%).

## Icons

Glyphs come from Phosphor Icons (MIT). An app icon is a rounded tile (corner
27%, glyph 54%) in three styles: **Monochrome** (dark, light and steel tiles),
**Colour** (each app's own colours) and **Accent**. Apps that Mochi has no glyph
for keep their own icon. Any other installed icon theme can be used instead,
and a single app's icon can be changed.

## Logo

A hand drawn as one line: three straight fingers and a thumb, turned 13°. It is
stroke only, so it works in one colour at every size:

```svg
<svg viewBox="0 0 100 100" fill="none" stroke="currentColor" stroke-width="8"
     stroke-linecap="round" stroke-linejoin="round">
  <g transform="rotate(13 50 52)">
    <path d="M43 55V22M56 55V17.5M69 54V27"/>
    <path d="M30 35V60C30 79 39 89 53 89C67 89 74.5 79 79 66C81 60 84 55 88.5 49"/>
  </g>
</svg>
```

Stroke 9.5 under 32 px and 10.5 at 16 px. Versions: white, black, silver,
accent, app icon (dark tile `#45474d` to `#101113`, light tile `#fdfdfe` to
`#c6c9ce`), boot, installer, lock screen.

## Movement

Curves: *glide* `.22,1,.36,1` for things that appear, *settle* `.32,.72,0,1` for
things that move, *leave* `.4,0,1,1` for things that go, *swap* `.65,0,.35,1`
for colour changes, *draw* `.3,.2,.3,1` for the parts of an icon.

| What | Time (ms) | How |
|---|---|---|
| Launcher | 300 in, 170 out | Grows from 94%, 18 px up, screen dims 26% |
| Menus, Quick Settings, calendar | 300 in, 170 out | Open from their own corner, from 96% |
| Notification | 380 in, 220 out | Slides in from the right |
| Dock magnify | 90 | Up to +45% over 2.4 icons |
| App start | 520 | The icon lifts 13 px once; the window follows after 180 |
| Window open / close | 320 / 180 | From and to 94% |
| Minimise, restore | 380 / 360 | A picture of the window flies into its dock icon and back; whole until it is nearly there |
| Genie (an experiment, Settings → Motion) | 440 | The same picture, bent into a funnel |
| Workspace | 420 | Slides |
| Look change | 500 | Everything fades together; text stays readable |
| Settings page | 260 | 14 px slide |
| Dock hide, show | 300 | Slides over the edge |
| Lock / unlock | 500 / 450 | Blurs in, clock settles |
| Hover | 140 | Background only |
| A status icon turns into another one | 160 to 520 | Only its parts move: the Wi-Fi fills up from its foot, a slash is drawn from left to right, the battery's charge glides, the sound's waves spread, the sun's rays are as long as the screen is bright |
| Its switch goes on or off | 520 to 1050 | The airplane takes off and lands, the moon rises and sets, the rocket starts, the disc of light and dark turns over once |
| A new message | 1000 | The bell swings 17 degrees, less and less, once |
| A network is being joined, headphones are being connected | 1250 and 1000 a round | The arcs fill and fade, the Bluetooth sign sends something out: only as long as it takes |

One speed setting and one strength setting apply to all of them, and seven parts
can be switched off on their own. Reduce motion turns them into plain cuts.
Animations never block input.

An icon that stands still is always GTK's own picture of it, to the last pixel:
the moving ones are put together from the same drawings (`mochishell/symbol.py`).

## What the pictures can't promise

These limits were shown to the owner and approved with the design.

| Wish | What Linux allows | What Mochi does |
|---|---|---|
| File, Edit, View menus in the bar | Most apps don't share their menus | Window, Go and Help menus that work with every app |
| A different blur strength per panel | Hyprland has one | One strength; per part on/off, opacity, tint, border |
| Glass that bends light | Hyprland 0.57 has a lens effect, untested on a real graphics card | Optional "Lens" style for what is behind windows, Frosted by default |
| Minimise into the dock | Hyprland has no minimise | The window goes to a side space; a picture of it flies into the dock, or pours into it like a genie |
| Live previews in the overview | Too heavy | Fresh still pictures |
| Glass inside every app | Apps draw themselves | They follow light or dark, accent and corners |
| All of this without a graphics card | Blur is too slow | The safe session gets the same bar and dock as solid panels |

## The first Mochi look

Before Phase 4 Mochi used a soft clay look in lavender and peach. Its wallpaper
stays in the gallery (Mochi Hills, light and dark) and its colours stay as the
*Mochi Hills* palette under Custom.
