"""Hand the look to every other program: Hyprland, mako, the lock screen, fuzzel
and other GTK apps. Each gets one generated file in the person's own config:

  ~/.config/mochi/look.lua        Hyprland: gaps, corners, blur, borders, movement
  ~/.config/mochi/mako.conf       notifications, when the shell isn't there to draw them
  ~/.config/mochi/hyprlock.conf   lock screen
  ~/.config/mochi/swaylock.conf   lock screen of the safe session (no graphics driver)
  ~/.config/mochi/fuzzel.ini      clipboard picker, and the launcher's fallback
  ~/.config/gtk-4.0/mochi.css     accent and corners of other GTK 4 apps
  ~/.config/gtk-3.0/mochi.css     accent of older apps

Hand-made settings stay in the usual files (hyprland.lua, mako/config,
gtk.css); those only load the generated one first.
"""

import json
import math
import os
import shutil
import subprocess

import mochi_graphics
import mochi_hypr
import mochi_theme
import mochi_wallpaper
from mochi_theme import ms

NOTE = "Written by Mochi from your settings. Changes here are overwritten"
SHELL_MODE = "mochi-shell"          # mako mode while the shell draws the notifications
WELCOME = "org.mochi.Welcome"


def config(*parts):
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, *parts)


def write(path, text):
    """Write only what changed; True when it did."""
    try:
        with open(path, encoding="utf-8") as fh:
            if fh.read() == text:
                return False
    except (OSError, ValueError):
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = f"{path}.{os.getpid()}.tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.replace(tmp, path)
    return True


def hex8(colour, alpha):
    """rrggbbaa, the way Hyprland, mako and fuzzel write colours."""
    return "%02x%02x%02x%02x" % (*mochi_theme.rgb(colour), round(max(0, min(1, alpha)) * 255))


# ---------------------------------------------------------------- Hyprland
def blur_steps(px):
    """(size, passes) that look like a CSS blur of `px`."""
    passes = 1 if px < 8 else 2 if px < 18 else 3 if px < 42 else 4
    return max(1, round(px / (0.42 * 2 ** passes))), passes


CONTRAST = .95
NIGHT = "/usr/share/mochi/hypr/night.frag"      # warm colours for the whole screen
MILK = "#eef5ff", 20 / 255      # Lens: a thin layer of icy white in the glass


def vibrancy(t):
    return max(0, min(.6, (t["sat"] - 1) * .6))


def frost(t):
    """(width, vibrancy, contrast, milk) for mochi_wallpaper.soft(): the bar's and the dock's glass looks as
    if Hyprland had softened it. The width of its blur follows from where blur1.glsl and blur2.glsl
    take their samples: each pass adds 5/6 of (size x 2^pass) squared. The milk: acrylicfinish.frag
    takes .34 of its thickness everywhere but at the edges of a surface."""
    size, passes = blur_steps(t.soft)
    milk = (MILK[0], 1 - (1 - MILK[1]) ** .34) if t.lens else None
    return size * math.sqrt((4 ** passes - 1) * 5 / 18), vibrancy(t), CONTRAST, milk


APPEAR = 80          # ms: a window that has flown in appears under its picture (mochishell/ghost.py)


def frame(t, wm_class="", front=True):
    """What Hyprland puts around a window: round corners, a fine line, a shadow."""
    w = t.parts["window"]
    if t.high_contrast:
        wide, line = 2, (t["acc"], 1) if front else (t["fg2"], .7)
    else:
        wide, line = 1, (mochi_theme.WHITE, min(1, w["line"] * 1.05 + .06) if front else w["line"] * .5)
    return {"corner": round(30 * t.round) if wm_class == WELCOME else w["r"], "wide": wide, "line": line,
            "shadow": 0 if t.low else w["sh"] * (.9 if front else .45)}


CURVES = {"mochiGlide": ((.22, 1), (.36, 1)), "mochiSettle": ((.32, .72), (0, 1)),
          "mochiLeave": ((.4, 0), (1, 1)), "mochiSwap": ((.65, 0), (.35, 1)), "mochiEven": ((0, 0), (1, 1))}
# leaf, milliseconds as designed, curve, style, part of the movement settings
MOVES = [
    ("global", 300, "mochiSettle", None, None),
    ("windowsIn", 320, "mochiSettle", "popin {shrink}%", "windows"),
    ("windowsOut", 180, "mochiLeave", "popin {shrink}%", "windows"),
    ("windowsMove", 340, "mochiSettle", None, "windows"),
    ("fadeIn", 260, "mochiGlide", None, "windows"), ("fadeOut", 170, "mochiLeave", None, "windows"),
    ("fadeSwitch", APPEAR, "mochiEven", None, "windows"), ("fadeShadow", 200, "mochiGlide", None, "windows"),
    ("fadeDim", 260, "mochiGlide", None, "windows"), ("border", 200, "mochiGlide", None, "windows"),
    ("layers", 300, "mochiSettle", None, "panels"),
    ("layersIn", 300, "mochiSettle", "popin 96%", "panels"),
    ("layersOut", 170, "mochiLeave", "popin 96%", "panels"),
    ("fadeLayersIn", 200, "mochiGlide", None, "panels"), ("fadeLayersOut", 150, "mochiLeave", None, "panels"),
    ("fadePopupsIn", 140, "mochiGlide", None, "panels"), ("fadePopupsOut", 110, "mochiLeave", None, "panels"),
    ("workspaces", 420, "mochiSettle", "slide", "workspaces"),
    ("specialWorkspace", 300, "mochiSettle", "fade", "workspaces"),
    ("zoomFactor", 220, "mochiGlide", None, None),
]


def live_overview(t):
    """Does the overview soften the windows behind it? The whole screen, with every picture: only where the card has
    power to spare. Elsewhere it shows the wallpaper the shell has softened already (mochishell/overview.py)."""
    return t.blur_on and t.performance == "premium"


def hypr_lua(t, prefs):
    """The Hyprland part of the look, as Lua for this Hyprland version."""
    size, passes = blur_steps(t.blur)
    strength = t.motion["strength"]
    front, back = frame(t), frame(t, front=False)
    active, idle = (f"rgba({hex8(*look['line'])})" for look in (front, back))
    # Who draws the pointer: found out at the start (mochi.lua, mochi-graphics) unless a person chose.
    pointer = {"desktop": "1", "card": "0"}.get(prefs["pointer"], 'os.getenv("MOCHI_POINTER") == "desktop" and 1 or 2')
    out = [f"-- {NOTE};", "-- your own Hyprland settings belong in ~/.config/hypr/hyprland.lua.", "hl.config({",
           f"    general = {{ gaps_in = 7, gaps_out = 14, border_size = {front['wide']},",
           f"        col = {{ active_border = \"{active}\", inactive_border = \"{idle}\" }} }},",
           f"    decoration = {{ rounding = {front['corner']}, rounding_power = 2.4, dim_around = 0.26, dim_special = 0,",
           f"        shadow = {{ enabled = {_lua(not t.low)}, range = 34, render_power = 3, offset = {{0, 10}}, "
           f"color = \"rgba({hex8(mochi_theme.BLACK, front['shadow'])})\", "
           f"color_inactive = \"rgba({hex8(mochi_theme.BLACK, back['shadow'])})\" }},",
           # new_optimizations: a tiled window's glass shows the wallpaper, softened once and kept; with xray, all glass does.
           f"        blur = {{ enabled = {_lua(t.blur_on)}, size = {size}, passes = {passes}, new_optimizations = true, xray = {_lua(t.once)}, "
           f"vibrancy = {vibrancy(t):.2f}, contrast = {CONTRAST}, brightness = 1.0, noise = 0.012, "
           f"popups = {_lua(not t.once)}, popups_ignorealpha = 0.35, variant = \"{'acrylic' if t.lens else 'kawase'}\""
           + (f", acrylic = {{ refraction = 18, bulb = 30, clarity = 0, aberration = 0.02, tint = \"rgba({hex8(*MILK)})\" }}"
              if t.lens else "") + " },",
           "    },",
           f"    animations = {{ enabled = {_lua(t.motion['on'])} }},",
           f"    cursor = {{ zoom_factor = {1.0 if not prefs['magnifier'] else 2.0}, no_hardware_cursors = {pointer} }},",
           "})"]
    # Night Light, where the graphics card can't do it: see set_night_light() in mochishell/services.py. A filter that a person
    # chose in their own settings stays.
    if prefs["night_light"] and not mochi_graphics.tints():
        out.append(f"hl.config({{ decoration = {{ screen_shader = \"{NIGHT}\" }} }})")
    else:
        out.append(f"if hl.get_config(\"decoration.screen_shader\") == \"{NIGHT}\" then hl.config({{ decoration = {{ screen_shader = \"\" }} }}) end")
    for name, ((x1, y1), (x2, y2)) in CURVES.items():
        out.append(f"hl.curve(\"{name}\", {{ type = \"bezier\", points = {{ {{{x1}, {y1}}}, {{{x2}, {y2}}} }} }})")
    shrink = round(100 - 6 * strength)
    for leaf, base, curve, style, part in MOVES:
        time = ms(t, base, part) if part else ms(t, base)
        if not time:
            out.append(f"hl.animation({{ leaf = \"{leaf}\", enabled = false }})")
            continue
        out.append(f"hl.animation({{ leaf = \"{leaf}\", enabled = true, speed = {time / 100:.2f}, bezier = \"{curve}\""
                   + (f", style = \"{style.format(shrink=shrink)}\"" if style else "") + " })")

    def rule(name, match, **effects):
        """Every rule always says everything it ever said: Hyprland keeps what a new version doesn't mention."""
        body = ", ".join(f"{k} = {_lua(v)}" for k, v in effects.items())
        out.append(f"hl.layer_rule({{ name = \"mochi-{name}\", match = {{ namespace = \"^({match})$\" }}, {body} }})")
    grow = round(100 - 4 * strength)

    def clear(usual, *parts):
        """ignore_alpha: what is more see-through than this isn't blurred. GTK marks exactly the glass for
        blurring, but Hyprland doesn't scale that mark while a panel grows: then this keeps its shadow out.
        However thin a person makes the glass, it has to stay above the limit, or its frosting is gone."""
        thinnest = min(t.parts[part][at] for part in parts for at in ("alpha", "open_alpha"))
        return round(max(.05, min(usual, thinnest - .03)), 2)

    def live(part):
        return t.parts[part]["blur"] and not t.parts[part]["own"]

    def glass(name, match, *parts, limit=.45, popups=True, **effects):
        # xray only with blur: a surface that asks for the kept wallpaper makes Hyprland soften it anew with every
        # change of the wallpaper's surface, whether it has glass or not.
        blur = any(live(p) for p in parts)
        rule(name, match, blur=blur, xray=t.once and blur, blur_popups=popups and not t.once,
             ignore_alpha=clear(limit, *parts), **effects)
    dim = not t.low                             # darkening the whole screen is work for the whole screen
    for name, spaces, parts in (("menus", "mochi-menu", ("menu",)), ("notes", "mochi-notes", ("notifications",)),
                                # The notifications are part of the same surface as Quick Settings.
                                ("quick", "mochi-(quick|calendar|assistant)", ("quick", "notifications"))):
        glass(name, spaces, *parts, animation=f"popin {grow}%")
    glass("launcher", "mochi-launcher", "launcher", animation=f"popin {shrink}%", dim_around=dim)
    glass("sheets", "mochi-(session|confirm|shortcuts)", "menu", popups=False, animation=f"popin {grow}%", dim_around=dim)
    # These two show the soft wallpaper themselves; what they don't, Hyprland does.
    glass("bar", "mochi-bar", "bar", limit=.1, animation="fade")
    glass("dock", "mochi-dock", "dock", limit=.12, animation="fade")
    glass("toasts", "mochi-toasts", "notifications", limit=.3, popups=False, no_anim=True)
    rule("desktop", "mochi-desktop", blur_popups=not t.once, animation="fade")
    rule("still", "mochi-(catcher|ghost)", no_anim=True)
    rule("tour", "mochi-tour", animation="fade")
    rule("overview", "mochi-overview", blur=live_overview(t), animation="fade")
    rule("mako", "notifications", blur=t.blur_on, xray=t.once, ignore_alpha=.3, animation="slide right")
    out.append(f"hl.window_rule({{ name = \"mochi-welcome\", match = {{ class = \"^({WELCOME})$\" }}, "
               f"rounding = {frame(t, WELCOME)['corner']}, dim_around = true }})")
    return "\n".join(out) + "\n"


def _lua(value):
    if isinstance(value, bool):
        return "true" if value else "false"
    return mochi_hypr.lua_string(value) if isinstance(value, str) else str(value)


# ---------------------------------------------------------------- mako
def mako_conf(t, bar_height=40):
    p = t.parts["notifications"]
    return f"""# {NOTE}.
font=Geist 10
background-color=#{hex8(p['tint'], max(p['open_alpha'], .86))}
text-color={mochi_theme.hexa(t['fg'])}
border-color=#{hex8(mochi_theme.WHITE if not p.get('hard') else p['fg'], p['line'])}
progress-color=over #{hex8(t['acc'], .35)}
border-size=1
border-radius={p['r']}
padding=14,16
margin=10,14
width=336
height=160
anchor=top-right
max-visible=4
icon-path=/usr/share/mochi/icons/hicolor
default-timeout=5000
# Notifications that timed out stay in the list (up to this many).
max-history=60

[urgency=critical]
default-timeout=0

# The Mochi shell draws the cards itself while it runs, and takes its time.
[mode={SHELL_MODE}]
invisible=1
default-timeout=15000

# Do Not Disturb: nothing pops up; everything still reaches the list.
# Critical notifications (e.g. battery almost empty) still show.
[mode=do-not-disturb]
invisible=1

[mode=do-not-disturb urgency=critical]
invisible=0

# Important ones stay until the person reacts (the last matching rule counts, so it is said again).
[mode={SHELL_MODE} urgency=critical]
invisible=1
default-timeout=0
"""


# ---------------------------------------------------------------- lock screen
def hyprlock_conf(t, prefs, picture, twelve_hour=False, face=""):
    """Clock 148 px, date, picture, password field, as in the design."""
    light = "255, 255, 255"
    fade = ms(t, 500), ms(t, 450)                # hyprlock takes nothing under 1 (100 ms), also where nothing moves
    fmt = '%-I:%M' if twelve_hour else '%H:%M'
    solid = t.solid
    field = f"rgba({light}, {0.34 if solid else 0.16})"
    face_part = f"""
image {{
    monitor =
    path = {face}
    size = 88
    rounding = -1
    border_size = 0
    position = 0, 206
    halign = center
    valign = bottom
}}
""" if face else ""
    return f"""# {NOTE}.
general {{
    hide_cursor = true
    ignore_empty_input = true
    fail_timeout = 2500
}}

animations {{
    enabled = {_lua(t.motion['on'])}
    bezier = glide, 0.22, 1, 0.36, 1
    bezier = settle, 0.32, 0.72, 0, 1
    animation = fadeIn, 1, {max(100, fade[0]) / 100:.1f}, glide
    animation = fadeOut, 1, {max(100, fade[1]) / 100:.1f}, glide
    animation = inputFieldDots, 1, 2, settle
    animation = inputFieldColors, 1, 3, glide
}}

background {{
    monitor =
    path = {picture}
    blur_passes = {0 if t.low or not t.blur_on else 2}
    blur_size = 5
    brightness = 0.72
    contrast = 0.95
    vibrancy = 0.12
}}

label {{
    monitor =
    text = cmd[update:1000] date +"{fmt}"
    color = rgba({light}, 1.0)
    font_size = 111
    font_family = Geist SemiBold
    shadow_passes = 2
    shadow_size = 6
    shadow_boost = 0.5
    position = 0, -104
    halign = center
    valign = top
}}

label {{
    monitor =
    text = cmd[update:30000] date +"%A %-d %B"
    color = rgba({light}, 0.94)
    font_size = 17
    font_family = Geist Medium
    shadow_passes = 2
    shadow_size = 4
    shadow_boost = 0.4
    position = 0, -290
    halign = center
    valign = top
}}
{face_part}
label {{
    monitor =
    text = $DESC
    color = rgba({light}, 1.0)
    font_size = 13
    font_family = Geist SemiBold
    shadow_passes = 2
    shadow_size = 3
    position = 0, 166
    halign = center
    valign = bottom
}}

input-field {{
    monitor =
    size = 300, 48
    outline_thickness = 1
    dots_size = 0.24
    dots_spacing = 0.34
    outer_color = rgba({light}, {.85 if t.high_contrast else .42})
    inner_color = {field}
    font_color = rgba({light}, 1.0)
    check_color = rgba({light}, 0.85)
    fail_color = rgba(255, 143, 134, 0.95)
    capslock_color = rgba(255, 217, 122, 0.95)
    fade_on_empty = false
    rounding = 24
    font_family = Geist
    placeholder_text = Password
    fail_text = $PAMFAIL
    position = 0, 100
    halign = center
    valign = bottom
}}

label {{
    monitor =
    text = $LAYOUT
    color = rgba({light}, 0.8)
    font_size = 9
    font_family = Geist Medium
    position = 0, 66
    halign = center
    valign = bottom
}}
"""


def swaylock_conf(t, picture):
    """The safe session's lock screen: the same picture, a plain ring to type into."""
    ring = {"ring": (mochi_theme.WHITE, .42), "ring-ver": (mochi_theme.WHITE, .85), "ring-clear": (mochi_theme.WHITE, .42),
            "ring-wrong": ("#ff8f86", .95), "ring-caps-lock": ("#ffd97a", .95), "key-hl": (mochi_theme.WHITE, 1),
            "bs-hl": ("#ff8f86", 1)}
    plain = ("line", "line-ver", "line-clear", "line-wrong", "line-caps-lock", "separator", "layout-bg", "layout-border")
    inside = ("inside", "inside-ver", "inside-clear", "inside-wrong", "inside-caps-lock")
    text = ("text", "text-ver", "text-clear", "text-wrong", "text-caps-lock", "layout-text")
    lines = [f"# {NOTE}.", f"image={picture}", "scaling=fill", "color=17181a", "font=Geist", "font-size=22",
             "indicator-radius=74", "indicator-thickness=6", "indicator-idle-visible", "ignore-empty-password",
             "show-keyboard-layout"]
    lines += [f"{name}-color={hex8(colour, alpha)}" for name, (colour, alpha) in ring.items()]
    lines += [f"{name}-color=00000000" for name in plain]
    lines += [f"{name}-color={hex8(mochi_theme.BLACK, .46)}" for name in inside]
    lines += [f"{name}-color=ffffffff" for name in text]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------- fuzzel
def fuzzel_ini(t):
    p = t.parts["menu"]
    return f"""# {NOTE}.
[main]
font=Geist:size=11
placeholder=Search
lines=9
width=40
horizontal-pad=18
vertical-pad=14
inner-pad=10
icon-theme=Adwaita
fields=filename,name,generic,keywords,categories

[colors]
background={hex8(p['tint'], max(p['open_alpha'], .9))}
text={hex8(t['fg'], 1)}
prompt={hex8(t['fg2'], 1)}
placeholder={hex8(t['fg2'], 1)}
input={hex8(t['fg'], 1)}
match={hex8(t['fg'], 1)}
selection={hex8(t['acc'], 1)}
selection-text={hex8(t['onacc'], 1)}
selection-match={hex8(t['onacc'], 1)}
border={hex8(mochi_theme.WHITE if not p.get('hard') else p['fg'], p['line'])}

[border]
width=1
radius={p['r']}
"""


# ---------------------------------------------------------------- GTK apps
# Round corners are for windows that lie free. Of all others an app draws square ones: Hyprland cuts them itself, and
# while a window grows it repeats the app's last row and column, where a round corner would leave a notch.
FREE = ":root" + "".join(f":not(.{state})" for state in (
    "maximized", "fullscreen", "tiled", "tiled-top", "tiled-right", "tiled-bottom", "tiled-left"))


def gtk4_css(t):
    """Other GTK 4 apps: the accent, and corners like Mochi's."""
    on_view = mochi_theme.visible_accent(t["acc"], t["onacc"], (30, 30, 32) if t.dark else (250, 250, 250), t.dark)[0]
    return f"""/* {NOTE}. */
:root {{
  --accent-bg-color: {mochi_theme.hexa(t['acc'])};
  --accent-fg-color: {mochi_theme.hexa(t['onacc'])};
  --accent-color: {mochi_theme.hexa(on_view)};
}}
{FREE} {{ --window-radius: {t.parts['window']['r']}px; }}
"""


def gtk3_css(t):
    return f"""/* {NOTE}. */
@define-color accent_bg_color {mochi_theme.hexa(t['acc'])};
@define-color accent_fg_color {mochi_theme.hexa(t['onacc'])};
@define-color theme_selected_bg_color {mochi_theme.hexa(t['acc'])};
@define-color theme_selected_fg_color {mochi_theme.hexa(t['onacc'])};
"""


def app_css(t):
    """Mochi's own apps: a window of the same glass as the desktop."""
    k, w = t.tok, t.parts["window"]
    css = mochi_theme.css
    sheet, group, hair = css(k["sheet"]), css(k["grp"]), css(k["hair"])
    if t.solid or not w["blur"]:
        sheet = css(mochi_theme.over(k["sheet"][:3], k["sheet"][3], k["wtint"]))
    solid = css(mochi_theme.mix(k["tint"], mochi_theme.WHITE if not t.dark else mochi_theme.BLACK, .25))
    return f"""
:root {{
  --window-bg-color: {css(w['tint'], w['alpha'])}; --window-fg-color: {mochi_theme.hexa(k['fg'])};
  --view-bg-color: {sheet}; --view-fg-color: {mochi_theme.hexa(k['fg'])};
  --headerbar-bg-color: transparent; --headerbar-fg-color: {mochi_theme.hexa(k['fg'])};
  --headerbar-backdrop-color: transparent; --headerbar-shade-color: transparent; --headerbar-border-color: {hair};
  --sidebar-bg-color: transparent; --sidebar-fg-color: {mochi_theme.hexa(k['fg'])};
  --sidebar-backdrop-color: transparent; --sidebar-border-color: transparent; --sidebar-shade-color: transparent;
  --card-bg-color: {group}; --card-fg-color: {mochi_theme.hexa(k['fg'])}; --card-shade-color: {hair};
  --popover-bg-color: {css(k['tint'], max(.9, t.parts['menu']['open_alpha']))}; --popover-fg-color: {mochi_theme.hexa(k['fg'])};
  --dialog-bg-color: {solid}; --dialog-fg-color: {mochi_theme.hexa(k['fg'])};
  --accent-bg-color: {mochi_theme.hexa(k['acc'])}; --accent-fg-color: {mochi_theme.hexa(k['onacc'])};
  --accent-color: {mochi_theme.hexa(k['acc'])};
  --mochi-track: {css(k['trk'])}; --mochi-soft: {css(k['trk2'])}; --mochi-hair: {hair}; --mochi-dim: {mochi_theme.hexa(k['fg2'])};
  --mochi-group: {group}; --mochi-sheet: {sheet}; --mochi-card: {css(k['card'])};
}}
{FREE} {{ --window-radius: {w['r']}px; }}
window.mochi-app {{ font-family: "Geist", "Vazirmatn", "Noto Sans", sans-serif; {'backdrop-filter: blur(12px);' if w['blur'] else ''} }}
window.mochi-app .dim-label, window.mochi-app .subtitle, window.mochi-app .caption {{ color: var(--mochi-dim); opacity: 1; }}
"""


# ---------------------------------------------------------------- everything at once
def clock_is_12h():
    try:
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "clock-format"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return "12h" in out


GTK_LINK = '@import url("mochi.css");'
GTK_FILE = f"{GTK_LINK}\n/* Your own changes can go below this line. */\n"
MAKO_LINK = "include=~/.config/mochi/mako.conf"
MAKO_FILE = f"# Mochi's look comes from the next line. Your own changes can go below it.\n{MAKO_LINK}\n"


def link_user_files():
    """The person's own files load the generated ones first (added once, never rewritten)."""
    for toolkit in ("gtk-4.0", "gtk-3.0"):
        path = config(toolkit, "gtk.css")
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            text = ""
        if GTK_LINK not in text:
            if "--accent-bg-color: #7658ec" in text:        # the old Mochi accent, nothing of the person's
                text = ""
            write(path, GTK_FILE + text)
    path = config("mako", "config")
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except OSError:
        text = ""
    if MAKO_LINK not in text:
        if text.startswith("# Mochi OS notifications (mako).") and "#a690ff" in text:
            text = ""                                        # the old shipped file, unchanged
        write(path, MAKO_FILE + text)


def apply(t, prefs, face="", live=True):
    """Write every file; tell the programs whose file changed. Runs on a worker thread."""
    changed = []
    look = config("mochi", "look.lua")
    if write(look, hypr_lua(t, prefs)):
        changed.append("hyprland")
    if write(config("mochi", "mako.conf"), mako_conf(t)):
        changed.append("mako")
    picture = mochi_wallpaper.file_for(mochi_wallpaper.for_lock(prefs))
    if write(config("mochi", "hyprlock.conf"), hyprlock_conf(t, prefs, picture, clock_is_12h(), face)) | \
            write(config("mochi", "swaylock.conf"), swaylock_conf(t, picture)):
        changed.append("lock")
    if write(config("mochi", "fuzzel.ini"), fuzzel_ini(t)):
        changed.append("fuzzel")
    if write(config("gtk-4.0", "mochi.css"), gtk4_css(t)) | write(config("gtk-3.0", "mochi.css"), gtk3_css(t)):
        changed.append("gtk")
    link_user_files()
    if live and "hyprland" in changed and mochi_hypr.available():
        mochi_hypr.run_file(look)
    if live and "mako" in changed and shutil.which("makoctl"):
        subprocess.run(["makoctl", "reload"], capture_output=True, check=False, timeout=5)
    return changed


# Config files older Mochi versions copied into every home. A copy that was never
# touched makes way for today's setup; a changed one is left alone and wins.
def update_old_configs(skeleton="/etc/skel/.config/hypr/hyprland.lua", known=None):
    """True when Hyprland should read its setup again. Replaced files stay beside the new ones."""
    import hashlib
    if known is None:
        try:
            with open("/usr/share/mochi/hypr/old-configs.json", encoding="utf-8") as fh:
                known = json.load(fh)
        except (OSError, ValueError):
            known = {}

    def untouched(path, name):
        try:
            with open(path, "rb") as fh:
                return hashlib.sha256(fh.read()).hexdigest() in known.get(name, ())
        except OSError:
            return False
    lock = config("hypr", "hyprlock.conf")
    if untouched(lock, "hyprlock.conf"):
        os.replace(lock, lock + ".before-glass")      # mochi-lock then uses ~/.config/mochi/hyprlock.conf
    path = config("hypr", "hyprland.lua")
    if not untouched(path, "hyprland.lua"):
        return False
    try:
        with open(skeleton, "rb") as fh:
            new = fh.read()
    except OSError:
        return False
    os.replace(path, path + ".before-glass")
    with open(path, "wb") as fh:
        fh.write(new)
    return True
