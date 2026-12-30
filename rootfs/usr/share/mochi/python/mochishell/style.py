"""The shell's stylesheet, written from a Theme (mochi_theme) as in docs/DESIGN.md.

Blur: GTK asks the compositor to blur what is behind a surface wherever a
widget has `backdrop-filter: blur()` (ext-background-effect), following its
round corners exactly. How strong the blur is, is Hyprland's own setting; the
number here only has to be at least 10 px for GTK to pass the request on.
"""

import re

from mochi_look import live_overview
from mochi_theme import css as rgba
from mochi_theme import ms
from mochi_tiles import tiles

BACKDROP = "backdrop-filter: blur(12px);"
FONT = '"Geist", "Vazirmatn", "Noto Sans", sans-serif'
GLIDE = "cubic-bezier(.22,1,.36,1)"
SETTLE = "cubic-bezier(.32,.72,0,1)"
LEAVE = "cubic-bezier(.4,0,1,1)"
SWAP = "cubic-bezier(.65,0,.35,1)"
TILE_SIZES = (22, 26, 28, 32, 38, 40, 44, 48, 54, 56, 64, 84)


def points(sheet):
    """font-size in px -> pt: only points follow the text-size setting."""
    return re.sub(r"font-size:\s*([\d.]+)px", lambda m: f"font-size: {float(m.group(1)) * .75:g}pt", sheet)


def white(alpha):
    return rgba((255, 255, 255), alpha)


def black(alpha):
    return rgba((0, 0, 0), alpha)


def edge(p):
    """The thin border of a glass surface; dark on light panels in high contrast."""
    return rgba(p["fg"], .62) if p.get("hard") else white(p["line"])


def material(p, alpha, stop=38, radius=None):
    """One glass surface: tint, light from the top, border, inner edge, shadows."""
    r = p["r"] if radius is None else radius
    shadows = [f"inset 0 1px 0 {white(p['hl'])}"]
    if p["sh"] > 0:
        shadows += [f"0 20px 48px {black(p['sh'])}", f"0 4px 14px {black(p['sh'] * .45)}"]
    return (f"color: {p['fg']}; background-color: {rgba(p['tint'], alpha)}; "
            f"background-image: linear-gradient(180deg, {white(p['rf'])}, {white(0)} {stop}%); "
            f"border: 1px solid {edge(p)}; border-radius: {r}px; box-shadow: {', '.join(shadows)}; "
            + (BACKDROP if p["blur"] and not p["own"] else ""))


def sheet(t, dock_size=52, bar_height=40, extra_sizes=()):
    """The whole stylesheet for Theme `t`."""
    def r(px):
        return round(px * t.round)

    def move(what, base, curve=GLIDE, part=None):
        """transition for `what`, at the person's speed (none when movement is off)."""
        d = ms(t, base, part)
        return ", ".join(f"{w} {d}ms {curve}" for w in what.split()) if d else "none"

    k = t.tok
    bar, dock, menu = t.parts["bar"], t.parts["dock"], t.parts["menu"]
    acc, onacc = k["acc"], k["onacc"]
    card, line2 = rgba(k["card"]), rgba(k["fg"], .14)
    hover = f"transition: {move('background-color color', 140)};"
    hard = t.high_contrast
    inner = f"box-shadow: inset 0 1px 0 {white(t.parts['quick']['hl'] * .55)};"
    ring = f"outline: 2px solid {acc if not t['dark'] else acc}; outline-offset: 2px;"
    glass = []
    for name, part in (("launcher", "launcher"), ("quick", "quick"), ("notes", "notifications"),
                       ("widget", "widgets"), ("menu", "menu")):
        p = t.parts[part]
        glass.append(f".glass.{name} {{ {material(p, p['alpha'])} }}")
        for below, alpha in (("icons", p["icon_alpha"]), ("over", p["open_alpha"])):
            if alpha > p["alpha"]:
                glass.append(f".glass.{name}.{below} {{ background-color: {rgba(p['tint'], alpha)}; }}")

    body = f"""
* {{ font-family: {FONT}; }}
window.mochi-layer {{ background: none; }}
/* Not quite see-through: GTK sends no picture at all for a window with nothing in it,
   and a surface without a picture never appears (Hyprland then asks for it forever). */
.catcher {{ background-color: rgba(0,0,0,.005); }}
window.mochi-layer {{ font-size: 14px; color: {k['fg']}; -gtk-icon-style: symbolic; font-feature-settings: "tnum"; }}
button {{ all: unset; -gtk-icon-size: 16px; {hover} }}
button:focus-visible, entry:focus-visible, .focus-ring:focus-visible, switch:focus-visible {{ {ring} }}
button:disabled {{ opacity: .5; }}
flowbox, flowboxchild {{ padding: 0; background: none; outline: none; }}
.own-icon {{ -gtk-icon-style: regular; }}

/* ---- glass surfaces */
{chr(10).join(glass)}
.card {{ background-color: {card}; border-radius: {r(15)}px; {inner} {'border: 1px solid ' + rgba(k['fg'], .5) + ';' if hard else ''} }}
.dim {{ color: {k['fg2']}; }}
.small {{ font-size: 12.5px; }}
.body {{ font-size: 13px; }}
.strong {{ font-weight: 600; }}
.title {{ font-size: 15px; font-weight: 600; }}
.page-title {{ font-size: 17px; font-weight: 600; }}
.huge {{ font-size: 40px; font-weight: 600; letter-spacing: -1px; line-height: .95; }}
.error {{ color: {k['fg']}; background-color: {rgba('#d8323c', .24)}; border-radius: {r(12)}px; padding: 8px 12px; }}
.chip {{ min-height: 30px; padding: 0 13px; border-radius: 99px; font-size: 12.5px; font-weight: 500; background-color: {card}; }}
.chip:hover, .chip:checked, .chip.on {{ background-color: {acc}; color: {onacc}; }}
.chip.danger, .chip.danger:hover {{ background-color: #d8323c; color: #ffffff; font-weight: 600; }}
.round {{ min-width: 38px; min-height: 38px; border-radius: 99px; background-color: {card}; -gtk-icon-size: 18px; }}
.round:hover, .round.on {{ background-color: {acc}; color: {onacc}; }}
.round.tiny {{ min-width: 30px; min-height: 30px; -gtk-icon-size: 14px; }}
.bare {{ min-width: 26px; min-height: 26px; border-radius: 8px; -gtk-icon-size: 13px; }}
.bare:hover {{ background-color: {rgba(k['fg'], .12)}; }}
.key {{ font-size: 12px; font-weight: 600; padding: 3px 8px; border-radius: 7px; background-color: {card}; }}
.line {{ min-height: 1px; background-color: {line2}; }}
.avatar {{ border-radius: 99px; background-color: {acc}; color: {onacc}; }}
.avatar picture {{ border-radius: 99px; }}
.frost.dock {{ border-radius: {dock['r']}px; }}

/* ---- top bar */
.bar {{ min-height: {bar_height - 1}px; padding: 0 10px; font-size: 13.5px; font-weight: 500; color: {bar['fg']};
  background-color: {rgba(bar['tint'], bar['alpha'])}; border-bottom: 1px solid {edge(bar) if hard else white(bar['line'] * .5)};
  {BACKDROP if bar['blur'] and not bar['own'] else ''} }}
.bar button.bb {{ min-height: {bar_height - 8}px; min-width: 12px; padding: 0 10px; border-radius: {r(10)}px; -gtk-icon-size: 18px; }}
.bar button.bb.k {{ padding: 0 7px; min-width: 18px; }}
.bar button.bb:hover, .bar button.bb.on {{ background-color: {rgba(k['bhov'], .16)}; }}
.bar .app-name {{ font-weight: 600; }}
.bar .problem {{ color: #ff8f86; }}
.bar .off {{ opacity: .55; }}
.bar .avatar {{ min-width: 26px; min-height: 26px; -gtk-icon-size: 15px; background-color: {rgba(k['bhov'], .9)}; color: {rgba(k['binv'])}; }}
.bar .badge {{ min-width: 9px; min-height: 17px; padding: 0 4px; border-radius: 99px; font-size: 11px; font-weight: 600;
  background-color: {rgba(k['bhov'], .92)}; color: {rgba(k['binv'])}; }}
.bar .rec {{ background-color: #d8323c; color: #ffffff; }}
.ws {{ padding: 3px; border-radius: {r(12)}px; background-color: {rgba(k['bhov'], .10)}; }}
.bar .ws button {{ min-width: 40px; min-height: 26px; border-radius: {r(9)}px;
  transition: {move('background-color min-width', 320, SETTLE, 'workspaces')}, {move('color', 200)}; }}
.bar .ws button:hover {{ background-color: {rgba(k['bhov'], .12)}; }}
.bar .ws button.on {{ background-color: {rgba(k['bhov'], .92)}; color: {rgba(k['binv'])}; font-weight: 600; }}
.bar .ws.names button {{ padding: 0 10px; }}
.ws .dot {{ min-width: 4px; min-height: 4px; margin-bottom: 3px; border-radius: 9px; background-color: currentColor; }}
.ws.dots {{ padding: 0 4px; }}
.bar .ws.dots button {{ min-width: 8px; min-height: 8px; margin: 9px 5px; border-radius: 99px; background-color: {rgba(k['bhov'], .30)}; }}
.bar .ws.dots button.has {{ background-color: {rgba(k['bhov'], .62)}; }}
.bar .ws.dots button.on {{ min-width: 24px; background-color: {rgba(k['bhov'], .95)}; }}

/* ---- dock */
.dock-glass {{ {material(dock, dock['alpha'], 46)} }}
.dock-dot {{ border-radius: 9px; background-color: transparent; transition: {move('background-color', 200)}; }}
.dock-dot.run {{ background-color: {dock['fg']}; }}
.dock-line {{ background-color: {rgba(dock['fg'], .28)}; }}
.dock-item:focus-visible {{ outline: 2px solid {dock['fg']}; outline-offset: 3px; border-radius: {round(dock_size * .27) + 3}px; }}
.tip {{ padding: 5px 11px; border-radius: 10px; font-size: 12.5px; font-weight: 500; color: #ffffff;
  background-color: rgba(18,19,21,.90); }}

/* ---- menus */
.glass.menu {{ padding: 6px; }}
button.mi {{ min-height: 34px; padding: 0 11px; border-radius: {r(10)}px; font-size: 13.5px; font-weight: 500; }}
button.mi:hover, button.mi:focus, button.mi.on {{ background-color: {acc}; color: {onacc}; outline: none; }}
button.mi .hint {{ font-size: 12px; opacity: .8; font-weight: 400; }}
.menu .line {{ margin: 5px 10px; }}
popover.menu > contents, popover > contents {{ {material(menu, menu['open_alpha'])} padding: 6px; }}
popover > arrow {{ background: none; border: none; }}
popover modelbutton {{ min-height: 34px; padding: 0 11px; border-radius: {r(10)}px; font-size: 13.5px; font-weight: 500; }}
popover modelbutton:hover, popover modelbutton:focus, popover modelbutton:selected {{ background-color: {acc}; color: {onacc}; }}
popover separator {{ background-color: {line2}; margin: 5px 10px; min-height: 1px; }}
popover label.title {{ font-size: 12px; font-weight: 600; opacity: .8; padding: 6px 11px 4px; }}
tooltip, tooltip.background {{ background-color: rgba(18,19,21,.92); color: #ffffff; border-radius: 10px; border: none; box-shadow: none; }}
tooltip > box {{ padding: 5px 11px; border-spacing: 0; }}
tooltip label {{ font-size: 12.5px; color: #ffffff; }}

/* ---- launcher */
.glass.launcher {{ padding: 12px; }}
entry.search {{ all: unset; font-size: 16px; min-height: 52px; caret-color: {acc}; }}
entry.search > text > placeholder {{ color: {k['fg2']}; opacity: 1; }}
entry.search image {{ min-width: 0; }}
.search-box {{ padding: 0 16px; -gtk-icon-size: 18px; }}
button.cat {{ min-height: 38px; padding: 0 12px; border-radius: {r(11)}px; font-weight: 500; -gtk-icon-size: 18px; }}
button.cat:hover {{ background-color: {card}; }}
button.cat.on {{ background-color: {acc}; color: {onacc}; }}
.section {{ font-size: 13px; font-weight: 600; }}
.app {{ padding: 12px 1px 9px; border-radius: {r(16)}px; font-size: 12.5px; font-weight: 500; letter-spacing: -.2px; {hover} }}
.app:hover, .app:focus, .app:selected {{ background-color: {card}; color: inherit; outline: none; }}
.app:selected, .app:focus {{ box-shadow: inset 0 0 0 2px {rgba(acc, .85)}; }}
.app .icon-tile, .app .own-icon {{ transition: {move('transform', 180, GLIDE, 'launcher')}; }}
.app:hover .icon-tile, .app:hover .own-icon {{ transform: scale(1.05); }}
.result {{ padding: 7px 10px; border-radius: {r(12)}px; }}
.result:hover, .result:focus, .result.on {{ background-color: {card}; outline: none; }}
.result:focus, .result.on {{ box-shadow: inset 0 0 0 2px {rgba(acc, .85)}; }}
.mono {{ font-family: "Adwaita Mono", monospace; font-size: 12px; }}

/* ---- Quick Settings, notifications, calendar */
.glass.quick, .glass.notes {{ padding: 12px; }}
button.qs-tile {{ min-height: 60px; padding: 12px 14px; border-radius: {r(15)}px; background-color: {card}; color: {t.parts['quick']['fg']}; {inner} -gtk-icon-size: 20px;
  transition: {move('background-color color', 220, GLIDE, 'panels')}; }}
button.qs-tile:hover {{ background-color: {rgba((*k['card'][:3], min(1, k['card'][3] * 1.45)))}; }}
button.qs-tile.on, button.qs-tile.on:hover {{ background-color: {acc}; color: {onacc}; }}
button.qs-tile .sub {{ font-size: 12px; font-weight: 400; color: {k['fg2']}; }}
button.qs-tile.on .sub {{ color: {onacc}; opacity: .82; }}
button.qs-tile .name {{ font-weight: 600; }}
button.qs-more {{ min-width: 24px; min-height: 24px; border-radius: 99px; -gtk-icon-size: 12px; }}
button.qs-more:hover {{ background-color: {rgba(k['fg'], .14)}; }}
button.qs-more.on-tile {{ color: {onacc}; }}
.sliders {{ padding: 6px 14px; }}
.question {{ padding: 12px 14px; }}
.hushed {{ opacity: .4; }}
scale {{ min-height: 24px; padding: 0; margin: 0; }}
scale > trough {{ min-height: 6px; padding: 0 11px; border-radius: 9px; border: none; background-color: {rgba(k['trk'])}; box-shadow: none; }}
scale > trough > highlight {{ min-width: 22px; min-height: 6px; margin: 0 -11px; border-radius: 9px; border: none; background: {acc}; box-shadow: none; }}
scale > trough > slider {{ min-width: 20px; min-height: 20px; margin: -7px -11px; border-radius: 99px; background: #ffffff;
  border: 1px solid rgba(0,0,0,.18); box-shadow: 0 2px 6px rgba(0,0,0,.30); transition: {move('transform', 140)}; }}
scale > trough > slider:active {{ transform: scale(1.14); }}
scale:disabled {{ opacity: .45; }}
switch {{ all: unset; min-width: 46px; min-height: 27px; border-radius: 99px; background-color: {rgba(k['trk'])};
  transition: {move('background-color', 220)}; }}
switch > slider {{ all: unset; min-width: 21px; min-height: 21px; margin: 3px; border-radius: 99px; background-color: #ffffff;
  box-shadow: 0 1px 4px rgba(0,0,0,.35); }}
switch:checked {{ background-color: {acc}; }}
switch:checked > slider {{ background-color: {onacc}; }}
switch image {{ opacity: 0; min-width: 0; }}
.note {{ padding: 12px; border-radius: {r(15)}px; }}
.note .name {{ font-weight: 600; }}
.count {{ min-height: 18px; padding: 0 7px; border-radius: 99px; font-size: 11.5px; font-weight: 600; background-color: {rgba(k['fg'], .14)}; }}
.day {{ min-width: 32px; min-height: 32px; border-radius: 99px; font-size: 13px; }}
.day.name {{ min-height: 26px; color: {k['fg2']}; }}
.day.other {{ opacity: .62; }}
.day.today {{ background-color: {acc}; color: {onacc}; font-weight: 600; }}
.day.picked {{ box-shadow: inset 0 0 0 2px {acc}; }}
.day-dot {{ min-width: 4px; min-height: 4px; border-radius: 9px; background-color: currentColor; }}
.panel-entry, .glass entry.field, .glass entry.password {{ min-height: 36px; padding: 0 12px; border-radius: {r(11)}px;
  background-color: {rgba(k['trk2'])}; border: none; box-shadow: none; outline: none; color: {k['fg']}; }}
.glass entry.password:focus-within {{ outline: 2px solid {acc}; outline-offset: -2px; }}
.glass entry.password > text > placeholder {{ color: {k['fg2']}; opacity: 1; }}
.glass entry.password > text > selection {{ background-color: {rgba(acc, .30)}; color: {k['fg']}; }}
.glass list, .glass row, .glass scrolledwindow, .glass viewport {{ background: transparent; }}
.glass row {{ border-radius: {r(12)}px; padding: 0; }}
.glass row:hover {{ background-color: {card}; }}
.glass checkbutton {{ min-height: 34px; padding: 0 6px; }}
.glass check, .glass radio {{ color: {onacc}; }}
.glass radio:checked, .glass check:checked {{ background-color: {acc}; border-color: {acc}; }}
scrollbar {{ background: transparent; border: none; }}
scrollbar slider {{ min-width: 5px; min-height: 5px; border-radius: 99px; background-color: {rgba(k['trk'])}; border: none; }}

/* ---- Mochi AI at hand */
.ask-box {{ padding: 4px 6px 4px 14px; }}
entry.ask {{ all: unset; min-height: 40px; font-size: 14px; caret-color: {acc}; }}
entry.ask > text > placeholder {{ color: {k['fg2']}; opacity: 1; }}
.bubble {{ padding: 9px 13px; border-radius: {r(15)}px; font-size: 13.5px; }}
.bubble.me {{ background-color: {acc}; color: {onacc}; border-bottom-right-radius: 5px; }}
.bubble.ai {{ background-color: {card}; border-bottom-left-radius: 5px; }}
.bubble label:selected, .bubble selection {{ background-color: {rgba(acc, .30)}; color: {k['fg']}; }}

/* ---- overview */
.overview {{ color: #ffffff; background-color: rgba(10,11,13,{.62 if t.blur_on else .90}); {BACKDROP if live_overview(t) else ''} }}
.overview-text {{ color: #ffffff; font-size: 13.5px; text-shadow: 0 1px 6px rgba(0,0,0,.6); }}
.overview-search {{ color: #ffffff; font-size: 25px; font-weight: 600; }}
.space {{ border-radius: 14px; box-shadow: 0 6px 20px rgba(0,0,0,.34); transition: {move('box-shadow', 140)}; }}
.space.on {{ box-shadow: 0 0 0 3px #ffffff, 0 6px 20px rgba(0,0,0,.34); }}
button:hover > box > .space:not(.on) {{ box-shadow: 0 0 0 2px rgba(255,255,255,.6), 0 6px 20px rgba(0,0,0,.34); }}
button.drop > box > .space, button.space-new.drop {{ box-shadow: 0 0 0 3px {acc if t['dark'] else '#ffffff'}, 0 0 26px rgba(255,255,255,.5); }}
button.space-new {{ min-width: 60px; min-height: 124px; border-radius: 14px; color: #ffffff; background-color: rgba(255,255,255,.17); }}
button.space-new:hover {{ background-color: rgba(255,255,255,.30); }}
.mini-window {{ border-radius: 5px; background-color: {rgba(k['tint'], .84)}; box-shadow: inset 0 0 0 1px rgba(255,255,255,.45); }}
.glass.window-card {{ padding: 0; border-radius: {r(18)}px; transition: {move('transform box-shadow', 180)}; }}
.glass.window-card:hover {{ transform: scale(1.015); }}
.glass.window-card:focus {{ outline: 3px solid #ffffff; outline-offset: 2px; }}

/* ---- session menu, shortcuts, confirmation */
.glass.sheet-panel {{ padding: 22px; }}
button.power {{ min-width: 96px; min-height: 96px; border-radius: {r(20)}px; background-color: {card}; font-weight: 600; font-size: 13px; -gtk-icon-size: 26px; }}
button.power:hover, button.power:focus {{ background-color: {acc}; color: {onacc}; }}

/* ---- the tour: a hole of light in a dark sheet, and a card beside it */
.tour-light {{ border-radius: {r(15)}px; box-shadow: 0 0 0 2px {rgba('#ffffff', .95)}, 0 0 0 8px {rgba('#ffffff', .22)}, 0 0 0 6000px {black(.56)}; }}
.tour-light.dock {{ border-radius: {dock['r'] + 6}px; }}
.tour-card {{ color: {t.parts['menu']['fg']}; background-color: {rgba(t.parts['menu']['tint'], 1)}; border-radius: {r(22)}px; padding: 18px 18px 16px 22px;
  box-shadow: 0 20px 48px {black(.34)}, inset 0 0 0 1px {edge(t.parts['menu'])}; }}
.tour-card .title {{ font-size: 17px; }}
.tour-dots > box {{ min-width: 6px; min-height: 6px; border-radius: 9px; background-color: alpha(currentColor, .28); }}
.tour-dots > box.on {{ min-width: 18px; background-color: currentColor; }}

/* ---- desktop */
.desk-icon {{ padding: 6px 4px; border-radius: {r(14)}px; font-size: 12.5px; font-weight: 500; color: #ffffff; text-shadow: 0 1px 5px rgba(0,0,0,.75); }}
.desk-icon:hover {{ background-color: rgba(255,255,255,.12); }}
.desk-mark {{ color: #ffffff; text-shadow: 0 2px 14px rgba(0,0,0,.35); -gtk-icon-shadow: 0 2px 14px rgba(0,0,0,.30);
  transition: {move('opacity', 300, GLIDE) if not t.low else 'none'}; }}
.desk-mark .word {{ font-size: 42px; font-weight: 500; letter-spacing: -.5px; }}
.desk-mark .line-two {{ font-size: 16px; }}
.desk-mark.away {{ opacity: 0; }}
.glass.widget {{ padding: 14px 16px; }}
"""
    return points(body + tiles(t, (*TILE_SIZES, dock_size, *extra_sizes)))


def swap(t, text):
    """While the look changes, every colour glides to its new value together. (A sheet of its own, above `text`, the new look.)

    Letters take their colour from what they stand on, so only what has one of its own may glide. Else a name begins anew
    with every picture of the glide below it: it stays as it was until that is over, white on white for half a second."""
    d = ms(t, 500)
    if not d:
        return ""
    glide = ", ".join(f"{w} {d}ms {SWAP}" for w in ("background-color", "background-image", "border-color", "box-shadow", "outline-color"))
    rules = re.findall(r"([^{}]+)\{([^{}]*)\}", re.sub(r"/\*.*?\*/", "", text, flags=re.S))
    own = ", ".join(who.strip() for who, what in rules if re.search(r"(?<![-\w])color: (?!inherit)", what))
    return f"* {{ transition: {glide}; }}\n{own} {{ transition: {glide}, color {d}ms {SWAP}; }}\n"
