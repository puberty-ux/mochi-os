"""Mochi shell CSS, built from the design tokens in docs/DESIGN.md.

One stylesheet for light and dark (the tokens change), with transitions
switched off entirely in reduced-motion mode.
"""

TOKENS = {
    "light": {
        "glass": "rgba(255,255,255,0.72)", "glass_strong": "rgba(252,250,255,0.96)",
        "surface": "#fcfaff", "elevated": "#f4f0ff", "text": "#2b2341", "muted": "#6b6385",
        "border": "#e3dbf8", "outline": "#c9bcf5", "accent": "#6a4be0", "accent_soft": "#e8e1ff",
        "accent_grad": "linear-gradient(150deg, #a690ff, #7658ec)", "on_accent": "#ffffff",
        "shadow": "0 12px 30px rgba(90,60,170,0.18)", "shadow_small": "0 3px 8px rgba(90,60,170,0.12)",
        "hover": "rgba(106,75,224,0.10)", "pressed": "rgba(106,75,224,0.18)",
        "scrim": "rgba(43,35,65,0.28)",
        "success_fg": "#1d6b3a", "success_bg": "#dff6e6", "warning_fg": "#7a5300", "warning_bg": "#fff3d6",
        "danger_fg": "#9b1c33", "danger_bg": "#fbe0e4", "focus": "#6a4be0",
    },
    "dark": {
        "glass": "rgba(34,27,54,0.78)", "glass_strong": "rgba(34,27,53,0.97)",
        "surface": "#221b35", "elevated": "#2c2443", "text": "#eeeaff", "muted": "#aaa2c8",
        "border": "#342b4f", "outline": "#4d3f78", "accent": "#b09cff", "accent_soft": "#3a2f63",
        "accent_grad": "linear-gradient(150deg, #9c86ff, #6a4be0)", "on_accent": "#ffffff",
        "shadow": "0 12px 30px rgba(0,0,0,0.45)", "shadow_small": "0 3px 8px rgba(0,0,0,0.35)",
        "hover": "rgba(176,156,255,0.12)", "pressed": "rgba(176,156,255,0.22)",
        "scrim": "rgba(8,6,16,0.45)",
        "success_fg": "#7ddc9f", "success_bg": "#1f3a2c", "warning_fg": "#ffc266", "warning_bg": "#3d3020",
        "danger_fg": "#ff8f9e", "danger_bg": "#42222b", "focus": "#b09cff",
    },
}

TEMPLATE = """
* { font-family: "Nunito", "Noto Sans", sans-serif; }
window.mochi-layer, window.mochi-layer > * { background: transparent; }
.mochi-text { color: @text; }

/* ---- top bar */
.bar {
  margin: 6px 10px 0 10px; padding: 2px 6px; min-height: 30px;
  border-radius: 14px; background: @glass; color: @text;
  border: 1px solid alpha(@outline, 0.55); box-shadow: @shadow_small;
}
.bar button, .dock button, .panel button.flat {
  background: none; border: none; box-shadow: none; color: @text;
  border-radius: 10px; padding: 3px 8px; min-height: 22px; TRANSITION
}
.bar button:hover, .dock button:hover, .panel button.flat:hover { background: @hover; }
.bar button:active, .dock button:active, .panel button.flat:active { background: @pressed; }
.bar button:focus-visible, .dock button:focus-visible, .panel button:focus-visible,
.panel entry:focus-within, .launcher-tile:focus-visible, row:focus-visible {
  outline: 2px solid @focus; outline-offset: 1px;
}
.bar .app-name { font-weight: 800; }
.bar .clock { font-weight: 700; font-feature-settings: "tnum"; }
.bar .logo { font-weight: 900; color: @accent; }
.ws-dot {
  min-width: 8px; min-height: 8px; padding: 0; margin: 0 2px; border-radius: 99px;
  background: alpha(@muted, 0.45); TRANSITION
}
.ws-dot.has-windows { background: @muted; }
.ws-dot.active { min-width: 22px; background: @accent; }
.ws-button { padding: 4px 2px; min-height: 0; min-width: 0; }
.badge {
  min-width: 15px; min-height: 15px; padding: 0 4px; border-radius: 99px;
  background: @accent; color: @on_accent; font-size: 8pt; font-weight: 800;
}
.state-off { opacity: 0.55; }
.state-error { color: @danger_fg; }

/* ---- dock */
.dock {
  margin-bottom: 8px; padding: 6px 8px; border-radius: 22px;
  background: @glass; border: 1px solid alpha(@outline, 0.55); box-shadow: @shadow;
}
.dock button { padding: 4px; border-radius: 14px; }
.dock button image { TRANSITION }
.dock button:hover image { transform: translateY(-4px) scale(1.12); }
.dock .running-dot { min-width: 5px; min-height: 5px; border-radius: 99px; background: @muted; margin-top: 1px; }
.dock .running-dot.focused { min-width: 14px; background: @accent; }
.dock .no-dot { min-height: 5px; margin-top: 1px; }
.dock separator { background: alpha(@muted, 0.35); min-width: 1px; margin: 8px 4px; }
.dock-hotspot { min-height: 6px; background: transparent; }

/* ---- panels (quick settings, today, launcher, session) */
.catcher { background: transparent; }
.catcher.dim { background: @scrim; }
.panel {
  background: @glass_strong; color: @text; border-radius: 24px; padding: 14px;
  border: 1px solid alpha(@outline, 0.7); box-shadow: @shadow;
}
.panel label.title { font-weight: 800; font-size: 13pt; }
.panel label.heading { font-weight: 800; }
.panel label.dim, .dim-label { color: @muted; }
.panel label.caption { color: @muted; font-size: 9pt; }
.panel .error { color: @danger_fg; background: @danger_bg; border-radius: 12px; padding: 8px 10px; }
.panel .note { color: @warning_fg; background: @warning_bg; border-radius: 12px; padding: 8px 10px; }
.panel .ok { color: @success_fg; background: @success_bg; border-radius: 12px; padding: 8px 10px; }
.panel button {
  border-radius: 14px; padding: 6px 12px; background: @elevated; color: @text;
  border: 1px solid @border; box-shadow: none; TRANSITION
}
.panel button:hover { background: mix(@elevated, @accent, 0.08); }
.panel button.primary { background: @accent_grad; color: @on_accent; border: none; font-weight: 800; }
.panel button.danger { background: @danger_bg; color: @danger_fg; border: 1px solid alpha(@danger_fg, 0.4); font-weight: 800; }
.panel entry, .panel spinbutton {
  border-radius: 14px; background: @elevated; color: @text; border: 1px solid @border;
  min-height: 34px; padding: 0 10px;
}
.panel scale trough { background: @elevated; border-radius: 99px; min-height: 8px; }
.panel scale highlight { background: @accent_grad; border-radius: 99px; }
.panel scale slider { background: @surface; border: 2px solid @accent; min-width: 18px; min-height: 18px; border-radius: 99px; }
.panel list, .panel listview, .panel scrolledwindow, .panel viewport { background: transparent; }
.panel row { border-radius: 12px; padding: 2px; TRANSITION }
.panel row:hover { background: @hover; }
.panel row:selected, .panel .launcher-tile:selected { background: @accent_soft; }

/* quick settings tiles: the whole tile is a toggle with its state written on it */
.tile {
  border-radius: 18px; padding: 8px 10px; min-height: 44px; background: @elevated;
  border: 1px solid @border;
}
.tile.on { background: @accent_grad; color: @on_accent; border-color: transparent; }
.tile.on label.dim { color: alpha(@on_accent, 0.85); }
.tile.unavailable { opacity: 0.5; }
.tile label.tile-title { font-weight: 800; }
.tile-more { border-radius: 14px; padding: 4px; min-width: 26px; }

/* launcher */
.launcher { padding: 16px; }
.launcher entry.search { min-height: 42px; font-size: 13pt; border-radius: 16px; }
.launcher .category {
  border-radius: 99px; padding: 3px 12px; background: transparent; border: 1px solid @border; font-weight: 700;
}
.launcher .category:checked { background: @accent_soft; border-color: @accent; color: @accent; }
.launcher-tile { border-radius: 16px; padding: 8px 4px; background: transparent; border: none; }
.launcher-tile:hover { background: @hover; }
.launcher-tile:selected, .launcher-tile:selected label { background: @accent_soft; color: @text; }
.launcher-tile:selected label { background: none; }
.launcher-tile label { font-size: 9.5pt; }
.launcher .section { font-weight: 800; color: @muted; font-size: 9pt; margin-top: 6px; }

/* notifications */
.note-card { background: @surface; border: 1px solid @border; border-radius: 18px; padding: 10px 12px; }
.note-card.critical { border-color: @danger_fg; }
.note-card label.app { font-weight: 800; font-size: 9pt; color: @muted; }
.note-card label.summary { font-weight: 800; }
.count-pill { border-radius: 99px; background: @accent_soft; color: @accent; padding: 0 7px; font-weight: 800; font-size: 8.5pt; }

/* calendar */
calendar { background: transparent; color: @text; border: none; border-radius: 16px; padding: 4px; }
calendar > grid > label.day-number:selected { background: @accent; color: @on_accent; border-radius: 10px; }
calendar > grid > label.today { color: @accent; font-weight: 900; }
calendar > header { color: @text; }
calendar > header > button { background: none; border: none; color: @text; }
calendar > grid > label.day-name { color: @muted; }
calendar > grid > label.other-month { color: alpha(@muted, 0.5); }
.big-clock { font-size: 24pt; font-weight: 900; font-feature-settings: "tnum"; }

/* session menu */
.session-card { padding: 22px; }
.session-button { min-width: 92px; min-height: 92px; border-radius: 22px; padding: 10px; }
.session-button image { -gtk-icon-size: 28px; }
.session-button.confirm { background: @danger_bg; color: @danger_fg; border-color: @danger_fg; }

/* keyboard shortcuts sheet */
.key { border-radius: 8px; padding: 1px 7px; background: @elevated; border: 1px solid @border; font-weight: 800; font-size: 9pt; }

popover > contents { background: @glass_strong; color: @text; border-radius: 16px; border: 1px solid alpha(@outline, 0.7); }
popover modelbutton:hover { background: @hover; border-radius: 10px; }
tooltip { background: @glass_strong; color: @text; border-radius: 10px; border: 1px solid alpha(@outline, 0.6); }
tooltip label { color: @text; }
"""


def css(dark=False, reduced_motion=False):
    tokens = TOKENS["dark" if dark else "light"]
    out = []
    for name, value in tokens.items():
        if value.startswith(("#", "rgba", "rgb")):
            out.append(f"@define-color {name} {value};")
    body = TEMPLATE
    # Non-colour tokens (gradients, shadows) are substituted directly.
    for name, value in tokens.items():
        if not value.startswith(("#", "rgba", "rgb")):
            body = body.replace(f"@{name};", f"{value};").replace(f"@{name} ", f"{value} ")
    transition = "transition: none;" if reduced_motion else \
        "transition: all 160ms cubic-bezier(0.22, 1, 0.36, 1);"
    body = body.replace("TRANSITION", transition)
    if reduced_motion:
        body += "\n.dock button:hover image { transform: none; }\n"
    return "\n".join(out) + body
