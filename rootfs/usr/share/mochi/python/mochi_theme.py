"""Mochi Glass themes: every colour and glass value on the desktop.

A look is a list of numbers (docs/DESIGN.md). resolve(prefs) picks the look
for now (light, dark or automatic), mixes in the person's own choices, keeps
small text readable on the current wallpaper, and returns a Theme. The
shell's stylesheet, Mochi's apps, notifications, the lock screen and
Hyprland's look file are all written from that one Theme, so they always
match. Nothing here needs GTK, which keeps it easy to test.
"""

import datetime
import math
import os

BLACK, WHITE = (0, 0, 0), (255, 255, 255)
MIN_TEXT = 4.5       # WCAG AA for small text
MIN_SHAPE = 3.0      # WCAG for things that aren't text (switches, sliders)
MAX_ALPHA = 0.97


# ---------------------------------------------------------------- colours
def rgb(value):
    """'#rrggbb' or (r, g, b[, a]) -> (r, g, b)."""
    if isinstance(value, str):
        text = value.lstrip("#")
        if len(text) == 3:
            text = "".join(c * 2 for c in text)
        return tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
    return tuple(int(round(c)) for c in value[:3])


def is_colour(value):
    try:
        return isinstance(value, str) and value.startswith("#") and len(value) == 7 and len(rgb(value)) == 3
    except ValueError:
        return False


def hexa(colour):
    return "#%02x%02x%02x" % rgb(colour)


def css(colour, alpha=None):
    r, g, b = rgb(colour)
    if alpha is None:
        alpha = colour[3] if not isinstance(colour, str) and len(colour) > 3 else 1
    return f"rgba({r},{g},{b},{round(alpha, 3):g})"


def mix(a, b, part):
    """`part` of b in a (0 = a, 1 = b)."""
    a, b = rgb(a), rgb(b)
    return tuple(x + (y - x) * part for x, y in zip(a, b))


def light_of(value):
    """How much light a colour value (0 to 1) stands for."""
    return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4


def value_of(light):
    return light * 12.92 if light <= 0.0031308 else 1.055 * light ** (1 / 2.4) - 0.055


def luminance(colour):
    r, g, b = (light_of(max(0, min(255, c)) / 255) for c in (colour if not isinstance(colour, str) else rgb(colour))[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = luminance(a), luminance(b)
    return (max(la, lb) + 0.05) / (min(la, lb) + 0.05)


def over(top, alpha, below):
    """What `top` at `alpha` looks like over `below` (compositors blend in sRGB)."""
    return tuple(t * alpha + b * (1 - alpha) for t, b in zip(rgb(top), below))


def readable_alpha(tint, alpha, text, backs, shine=0.0, target=MIN_TEXT):
    """The lowest opacity, from `alpha` up, at which `text` stays readable on
    `tint` glass over every colour in `backs` (`shine`: white light on top)."""
    a = alpha
    while a < MAX_ALPHA:
        worst = min(contrast(text, mix(over(tint, a, b), WHITE, s)) for b in backs for s in (0, shine))
        if worst >= target:
            return round(a, 3)
        a += 0.01
    return max(alpha, MAX_ALPHA)


def ink_for(colour):
    """Black-ish or white text, whichever reads better on `colour`."""
    dark = mix(colour, BLACK, 0.86)
    return hexa(dark) if contrast(dark, colour) >= contrast(WHITE, colour) else "#ffffff"


# ---------------------------------------------------------------- looks
LOOKS = {
    "pure": dict(
        name="Pure Monochrome", dark=False, icons="mono", wallpaper="first-light",
        tint=(216, 218, 222), pa=.74, fg="#0f1012", fg2="#34363a", card=(255, 255, 255, .36),
        line=.52, hl=.62, sh=.36, blur=28, sat=1.15, r=24, acc="#1b1c1f", onacc="#ffffff",
        trk=(20, 21, 24, .34), trk2=(20, 21, 24, .12), btint=(16, 17, 19), ba=.46, bfg="#ffffff",
        bhov=(255, 255, 255), binv=(16, 17, 19), dtint=(176, 179, 185), da=.38, dfg="#ffffff",
        wtint=(226, 228, 231), wa=.86, sheet=(250, 250, 251, .80), grp=(255, 255, 255, .72), hair=(15, 16, 18, .10)),
    "silver": dict(
        name="Soft Silver", dark=False, icons="mono", wallpaper="silver-forms",
        tint=(248, 249, 251), pa=.80, fg="#101113", fg2="#4a4d53", card=(20, 21, 24, .065),
        line=.80, hl=.90, sh=.24, blur=30, sat=1.1, r=24, acc="#2a2b2f", onacc="#ffffff",
        trk=(20, 21, 24, .30), trk2=(20, 21, 24, .08), btint=(246, 247, 249), ba=.74, bfg="#101113",
        bhov=(20, 21, 24), binv=(255, 255, 255), dtint=(250, 251, 253), da=.52, dfg="#101113",
        wtint=(246, 247, 249), wa=.90, sheet=(255, 255, 255, .84), grp=(20, 21, 24, .045), hair=(15, 16, 18, .09)),
    "graphite": dict(
        name="Dark Graphite", dark=True, icons="mono", wallpaper="eclipse",
        tint=(24, 25, 28), pa=.70, fg="#f4f5f6", fg2="#bcbfc5", card=(255, 255, 255, .085),
        line=.15, hl=.18, sh=.50, blur=30, sat=1.2, r=24, acc="#eceef0", onacc="#111214",
        trk=(255, 255, 255, .26), trk2=(255, 255, 255, .09), btint=(14, 15, 17), ba=.56, bfg="#ffffff",
        bhov=(255, 255, 255), binv=(16, 17, 19), dtint=(40, 42, 46), da=.52, dfg="#ffffff",
        wtint=(26, 27, 30), wa=.86, sheet=(17, 18, 20, .72), grp=(255, 255, 255, .065), hair=(255, 255, 255, .10)),
    "colour": dict(
        name="Colourful Glass", dark=True, icons="colour", wallpaper="first-light-dusk",
        tint=(58, 30, 92), pa=.60, fg="#ffffff", fg2="#e4d6f2", card=(255, 255, 255, .13),
        line=.28, hl=.34, sh=.38, blur=32, sat=1.55, r=26, acc="#ffb38a", onacc="#2b0f1c",
        trk=(255, 255, 255, .30), trk2=(255, 255, 255, .12), btint=(46, 24, 82), ba=.48, bfg="#ffffff",
        bhov=(255, 255, 255), binv=(46, 24, 82), dtint=(255, 190, 190), da=.26, dfg="#ffffff",
        wtint=(52, 28, 84), wa=.84, sheet=(32, 16, 56, .66), grp=(255, 255, 255, .09), hair=(255, 255, 255, .13)),
}
LOOK_NAMES = {**{k: v["name"] for k, v in LOOKS.items()}, "custom": "Custom"}

# id -> (name, colour, text on it)
ACCENTS = {
    "graphite": ("Graphite", "#1b1c1f", "#ffffff"), "silver": ("Silver", "#eceef0", "#111214"),
    "blue": ("Blue", "#8db8ff", "#0b1c3a"), "green": ("Green", "#7fe3c0", "#06241c"),
    "violet": ("Violet", "#c6b0ff", "#1e1140"), "orange": ("Orange", "#ffb38a", "#2b0f1c"),
    "red": ("Red", "#ff9a94", "#3a0a0a"), "yellow": ("Yellow", "#ffd97a", "#2e2100"),
}
# id -> (name, glass colour)
TINTS = {
    "clear": ("Clear silver", (216, 218, 222)), "graphite": ("Graphite", (24, 25, 28)),
    "blue": ("Blue", (16, 30, 58)), "green": ("Green", (12, 40, 36)), "purple": ("Purple", (44, 26, 84)),
    "orange": ("Orange", (66, 34, 18)), "red": ("Red", (64, 16, 20)),
}
# Ready mixes for the Custom look: id -> (name, custom settings)
PALETTES = {
    "green-graphite": ("Green and graphite", {"base": "graphite", "tint": "green", "accent": "green"}),
    "blue-silver": ("Blue and silver", {"base": "silver", "tint": "", "accent": "#2f66d0"}),
    "purple-blue": ("Purple and blue", {"base": "graphite", "tint": "purple", "accent": "blue"}),
    "orange-charcoal": ("Orange and charcoal", {"base": "graphite", "tint": "", "accent": "orange"}),
    "red-black": ("Red and black", {"base": "graphite", "tint": "#0c0c0e", "accent": "#ff6b62"}),
    "mochi-hills": ("Mochi Hills", {"base": "pure", "tint": "#e4dcfb", "accent": "#6a4be0"}),
}
DEFAULT_CUSTOM = {"base": "graphite", "tint": "green", "accent": "green"}

# Parts of the desktop that can have their own glass; "all" is the shared value.
PARTS = ("bar", "dock", "launcher", "quick", "notifications", "widgets")
PART_NAMES = {"all": "Everything", "bar": "Top bar", "dock": "Dock", "launcher": "Launcher",
              "quick": "Quick Settings", "notifications": "Notifications", "widgets": "Widgets"}
# -100 … 100: how far from the look's own value towards none or full.
SHIFTS = ("opacity", "border", "highlight", "reflection", "shadow")
THINNEST = .15       # opacity of glass at 0%: any thinner, and what lies behind it reads like part of it
# How much the desktop asks of the graphics card (Settings, Graphics). Each asks less than the one before it; colours,
# shapes and places stay. Prefs["performance"] can also be "auto": this module then picks by the card.
PERFORMANCE = {"premium": "Premium", "balanced": "Balanced", "low": "Low resource", "solid": "Solid"}
MODERATE = 14        # px that Hyprland softens with in Balanced: two passes instead of three, half as far
LIGHT = 8            # ... for a card that can't run at full speed (with one pass, text shows through)
SOLID = {"panel": .97, "bar": .95, "dock": .92, "window": .99}
NO_BLUR = {"panel": .90, "bar": .84, "dock": .80, "window": .97}


def shift(base, amount):
    """Move `base` (0-1) by -100…100 towards 0 or 1."""
    amount = max(-100, min(100, amount)) / 100
    return base + (1 - base) * amount if amount >= 0 else base * (1 + amount)


def unshift(base, value):
    """The amount that turns `base` into `value` (the inverse of shift)."""
    value = max(0.0, min(1.0, value))
    if value >= base:
        return round(100 * (value - base) / (1 - base)) if base < 1 else 0
    return round(100 * (value / base - 1)) if base > 0 else 0


def left_of_icon(blur, size=54):
    """How much of a desktop icon's colour is left in its middle after a blur of `blur` px."""
    return math.erf(size / 2 / (blur * math.sqrt(2))) ** 2 if blur > 0 else 1.0


def solidity(alpha):
    """Where an opacity stands between the thinnest glass (0) and none of it see-through (1):
    what the opacity sliders show."""
    return max(0.0, min(1.0, (alpha - THINNEST) / (1 - THINNEST)))


def opacity(base, amount):
    """The opacity `amount` (-100…100) away from the look's own: there is always some glass."""
    return THINNEST + (1 - THINNEST) * shift(solidity(base), amount)


def dark_hours(now=None):
    """Automatic mode is dark from 7 pm to 7 am."""
    hour = (now or datetime.datetime.now()).hour
    return hour >= 19 or hour < 7


def dark_now(mode, now=None):
    return mode == "dark" or (mode == "auto" and dark_hours(now))


def look_now(prefs, now=None):
    """Which look applies: a light one by day, a dark one by night, or the chosen mode."""
    return prefs["look_dark"] if dark_now(prefs["mode"], now) else prefs["look_light"]


def tint_colour(tint):
    if tint in TINTS:
        return TINTS[tint][1]
    return rgb(tint) if is_colour(tint) else None


def custom_tokens(custom):
    """A Custom look: the tokens of its base, with the glass and accent swapped."""
    base = custom.get("base") if custom.get("base") in LOOKS else "graphite"
    tok = dict(LOOKS[base], name="Custom", icons="accent", wallpaper="drift-mono")
    tint = tint_colour(custom.get("tint") or "")
    if tint is not None:
        light = luminance(tint) > 0.35
        if light != (not tok["dark"]):
            tok.update({k: v for k, v in LOOKS["pure" if light else "graphite"].items()
                        if k not in ("name", "icons", "wallpaper")})
        tok["tint"] = tint
        if light:
            tok["wtint"] = tuple(mix(tint, WHITE, .25))
            tok["dtint"] = tuple(mix(tint, BLACK, .14))
        else:
            peak = max(max(tint), 1)
            hue = tuple(c * 255 / peak for c in tint)
            tok.update(
                btint=tuple(c * .74 for c in tint), wtint=tuple(c * .96 for c in tint),
                dtint=tuple(min(255, c * 2.1 + 4) for c in tint), sheet=(*(c * .62 for c in tint), .70),
                fg2=hexa(mix("#c9cdd3", hue, .14)), binv=tuple(c * .74 for c in tint), pa=.62, sat=1.3)
    accent = custom.get("accent") or ""
    if accent in ACCENTS:
        tok["acc"], tok["onacc"] = ACCENTS[accent][1:]
    elif is_colour(accent):
        tok["acc"], tok["onacc"] = accent, ink_for(accent)
    return tok


def visible_accent(acc, onacc, tint, dark):
    """Keep switches and sliders visible on the glass (3:1), changing the accent
    only as much as that needs."""
    if contrast(acc, tint) >= MIN_SHAPE:
        return acc, onacc
    towards = WHITE if dark else BLACK
    for step in range(1, 20):
        new = mix(acc, towards, step / 20)
        if contrast(new, tint) >= MIN_SHAPE:
            return hexa(new), ink_for(new)
    return acc, onacc


class Theme:
    """Plain values, ready to be written into any program's settings."""

    def __init__(self, look, tok, prefs):
        self.look = look
        self.name = tok["name"]
        self.dark = tok["dark"]
        self.tok = tok
        self.prefs = prefs
        self.parts = {}

    def __getitem__(self, key):
        return self.tok[key]


def tokens_for(look, prefs):
    return custom_tokens(prefs["custom"]) if look == "custom" else dict(LOOKS[look])


def resolve(prefs, now=None, wall=None, safe=False, look=None, slow=None):
    """The Theme for these preferences.

    wall(part) gives the darkest and brightest colour of the wallpaper behind
    a part (None: assume the worst, black and white). safe: the safe-graphics
    session, where every panel is solid. slow: this graphics card can't run at
    full speed (None: what mochi-graphics found out at the start)."""
    look = look or look_now(prefs, now)
    tok = tokens_for(look, prefs)
    t = Theme(look, tok, prefs)
    tok["acc"], tok["onacc"] = visible_accent(tok["acc"], tok["onacc"], tok["tint"], tok["dark"])
    t.high_contrast = prefs["high_contrast"]
    t.slow = os.environ.get("MOCHI_GLASS") == "light" if slow is None else slow
    t.performance = "solid" if safe else prefs["performance"] if prefs["performance"] in PERFORMANCE else \
        "balanced" if t.slow else "premium"
    t.low = t.performance == "low" or safe
    t.safe = safe
    t.blur_on = not (prefs["blur_off"] or t.performance == "solid")
    t.solid = prefs["reduce_transparency"] or t.high_contrast or t.performance == "solid"
    # once: glass shows the wallpaper, which Hyprland softens once and keeps, not what is really behind it. A window
    # that moves behind a panel then costs nothing.
    t.once = t.low and t.blur_on
    glass = prefs["glass"]
    common = glass.get("all", {})
    # soft: what the shell softens itself, once per wallpaper. blur: what Hyprland softens, with every picture.
    t.soft = t.blur = prefs["blur"] if prefs["blur"] is not None else tok["blur"]
    if prefs["blur"] is None and t.performance == "balanced":
        t.blur = min(t.soft, LIGHT if t.slow else MODERATE)
    if t.blur <= 0:
        t.blur_on = t.once = False
    radius = common.get("radius")
    t.round = (radius if radius is not None else tok["r"]) / tok["r"]     # one slider, every corner follows
    t.icons = prefs["icons"] if prefs["icons"] != "auto" else tok["icons"]
    t.lens = prefs["glass_style"] == "lens" and t.blur_on and not t.once       # (it always softens what is there now)

    backs = [BLACK, WHITE]
    kinds = {"bar": ("bar", "btint", "ba", "bfg", "bfg", 0), "dock": ("dock", "dtint", "da", "dfg", None, 26),
             "menu": ("panel", "tint", "pa", "fg", "fg2", 16), "window": ("window", "wtint", "wa", "fg", "fg2", 18)}
    for part in (*PARTS, "menu", "window"):
        kind, tint, alpha, fg, fg2, corner = kinds.get(part, ("panel", "tint", "pa", "fg", "fg2", tok["r"]))
        own = glass.get(part, {})

        def value(key, base, own=own):
            return shift(base, own.get(key, common.get(key, 0)))
        # Menus are little windows of their own: Hyprland can't show them a picture it kept.
        blur = t.blur_on and own.get("blur", True) and not (t.once and part == "menu")
        want = opacity(tok[alpha], own.get("opacity", common.get("opacity", 0))) if part != "window" else tok[alpha]
        if not blur:
            want = max(want, NO_BLUR[kind])
        if t.solid:
            want = max(want, SOLID[kind])
        if safe:
            want = 1.0
        # A darker or lighter wallpaper can wash small text out: raise the
        # opacity until it reads. `icon_alpha` is for panels over the desktop's
        # icons, `open_alpha` for panels over windows, which can be any colour.
        small = tok[fg2] if fg2 else None
        hl = 0 if part == "bar" else value("highlight", tok["hl"])
        shine = value("reflection", tok["hl"]) * .30 if part not in ("bar", "window") else 0
        behind = list(wall(part)) if wall else backs
        share = left_of_icon(t.blur if blur else 0)
        icons = [mix(b, c, share) for b in behind for c in backs]

        def readable(colours, want=want, small=small, shine=shine):
            return readable_alpha(tok[tint], want, small, colours, shine if t.dark else 0) if small and want < 1 else want
        low, middle, high = readable(behind), readable(icons), readable(icons if t.once and blur else backs)
        line = value("border", tok["line"])
        t.parts[part] = {
            "tint": tok[tint], "fg": tok[fg], "fg2": tok[fg2] if fg2 else tok[fg], "wanted": round(want, 3),
            "alpha": low, "icon_alpha": max(low, middle), "open_alpha": max(low, high), "blur": blur, "own": False,
            "line": line, "hl": hl, "rf": shine,
            "sh": 0 if t.low else value("shadow", tok["sh"]),
            "r": round((own.get("radius", corner * t.round) if corner else 0)),
        }
    # Behind the bar and the dock is only the wallpaper: the shell shows it to them itself, already soft
    # (Frost in mochishell/desktop.py). A dock that hides comes out over windows: that takes Hyprland.
    for part, alone in (("bar", True), ("dock", not prefs["dock_autohide"])):
        t.parts[part]["own"] = t.parts[part]["blur"] and alone
    if t.high_contrast:
        for p in t.parts.values():
            p["line"], p["hard"] = .9, True
    m = {"windows": True, "workspaces": True, "launcher": True, "dock": True, "panels": True, "notifications": True, "icons": True,
         **prefs["motion_parts"]}
    still = prefs["reduced_motion"]
    t.motion = {"on": not still, "speed": 1.6 if t.low else prefs["motion_speed"],
                "strength": (40 if t.low else prefs["motion_strength"]) / 100,
                "parts": {k: v and not still for k, v in m.items()}}
    t.magnify = 0 if t.low or still or not m["dock"] else prefs["dock_magnify"]
    return t


def ms(theme, base, part=None):
    """A duration in milliseconds after the person's speed setting (1 = as designed)."""
    if not theme.motion["on"] or (part and not theme.motion["parts"].get(part, True)):
        return 0
    return max(1, round(base / theme.motion["speed"]))
