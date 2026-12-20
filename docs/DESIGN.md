# Mochi design tokens

From the final "Mochi — Clay × Mac × Windows" design (light + dark). Clay
effects are deliberately soft: light inner highlights, low-opacity shadows.

## Colors

| Token | Light | Dark |
|---|---|---|
| Sky (top → bottom) | `#d6caff` `#ece5ff` `#ffe8de` `#ffdccc` | `#100c20` `#1c1533` `#2e2148` `#432b52` |
| Surface | `#fcfaff` | `#221b35` |
| Surface 2 (inputs, chips) | `#f4f0ff` | `#2c2443` |
| Sidebar | `rgba(240,234,255,0.92)` | `rgba(38,31,60,0.95)` |
| Glass (bars, dock, panels) | `rgba(255,255,255,0.60)` | `rgba(34,27,54,0.68)` |
| Ink (text) | `#2b2341` | `#eeeaff` |
| Muted text | `#6b6385` | `#aaa2c8` |
| Accent | `#6a4be0` | `#b09cff` |
| Accent gradient | `#a690ff → #7658ec` | `#9c86ff → #6a4be0` |
| Divider | `#ece6fa` | `#342b4f` |

## Semantic tokens

The names Mochi's own apps and shell use. Existing colours keep their values;
status colours were added for the master plan. Every text/background pair below
passes WCAG AA (4.5:1) — lowest is 5.4:1. Status is never shown by colour
alone: each status also has a word or an icon.

| Token | Light | Dark | Use |
|---|---|---|---|
| `background` | Sky gradient (above) | Sky gradient (above) | Desktop, window backdrop |
| `surface` | `#fcfaff` | `#221b35` | Cards, panels, windows |
| `surface-elevated` | `#f4f0ff` | `#2c2443` | Inputs, chips, popovers |
| `text` | `#2b2341` | `#eeeaff` | Main text |
| `text-secondary` | `#6b6385` | `#aaa2c8` | Hints, captions (5.4:1 / 6.8:1) |
| `border` | `#ece6fa` | `#342b4f` | Dividers, outlines |
| `accent` | `#6a4be0` | `#b09cff` | Buttons, focus, selection (5.5:1 / 7.1:1) |
| `success` | `#1d6b3a` on `#dff6e6` | `#7ddc9f` on `#1f3a2c` | Connected, done, fits (5.7:1 / 7.4:1) |
| `warning` | `#7a5300` on `#fff3d6` | `#ffc266` on `#3d3020` | Needs attention, tight fit (6.2:1 / 8.0:1) |
| `danger` | `#9b1c33` on `#fbe0e4` | `#ff8f9e` on `#42222b` | Errors, failed, destructive actions (6.5:1 / 6.5:1) |

Contrast was computed with the WCAG relative-luminance formula for each
text-on-background pair, including each colour on plain `surface`.

App icon gradients (both modes): files `#cfeaff→#86c0f2`, browser
`#d9cfff→#9a83f5`, terminal `#574a7c→#2b2341`, music `#ffdccd→#ffa486`,
photos `#ffd8e6→#ff9bbd`, notes `#fff3c4→#ffd36a`, chat `#d2f6e6→#74d6ae`,
settings `#eeeaf8→#bdb4da`.

## Shape and depth

- Radii: windows 24, cards/widgets 26, tiles 18, icons 30% of size, pills full.
- Shadow (light): `0 18px 40px rgba(90,60,170,0.16)`; small `0 4px 10px rgba(90,60,170,0.10)`.
- Clay inner light (light): `inset 2px 2px 4px rgba(255,255,255,0.55), inset -2px -3px 6px rgba(90,60,170,0.05)`.
- Dark mode uses black-based shadows (`rgba(0,0,0,0.4)`).

## Type

Nunito (500–900) for UI, Fredoka for big numbers. Noto Sans is the fallback
until the fonts are packaged.

## Motion

Dock: magnify (52 → 78 px hovered, 64 / 57 neighbours), bounce on launch.
Windows: pop in with a spring (~80% → 100%), genie-style squash toward the dock
on minimize, quick fade on close. Launcher: zoom in from 108%. Panels: slide
down 10 px + fade.
