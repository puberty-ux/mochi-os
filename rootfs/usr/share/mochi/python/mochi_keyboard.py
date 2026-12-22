"""Keyboard layouts for the Hyprland session.

The list of layouts comes from xkeyboard-config (the same list every Linux
desktop uses). Choosing layouts applies them to Hyprland at once and saves
them to ~/.config/mochi/input.lua, which hyprland.lua reads at login.
With more than one layout, Alt + Shift switches between them.
"""

import os

import mochi_hypr

RULES = os.environ.get("MOCHI_XKB_RULES", "/usr/share/X11/xkb/rules/evdev.lst")
SWITCH_OPTION = "grp:alt_shift_toggle"
MAX_LAYOUTS = 4
COMMON = ["us", "gb", "de", "fr", "es", "it", "ru", "tr", "ir", "af", "ara", "pk", "in", "cn", "jp"]


def config_path():
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "mochi", "input.lua")


def layouts():
    """[(code, description)] for every layout xkeyboard-config knows."""
    out = []
    section = None
    try:
        with open(RULES, encoding="utf-8") as f:
            for line in f:
                if line.startswith("!"):
                    section = line[1:].strip()
                    continue
                if section == "layout" and line.strip():
                    code, _, desc = line.strip().partition(" ")
                    out.append((code, desc.strip()))
    except OSError:
        pass
    return out


def describe(code):
    return dict(layouts()).get(code, code)


def saved():
    """Layout codes in use, from the saved file (default: us)."""
    try:
        with open(config_path(), encoding="utf-8") as f:
            for line in f:
                if "kb_layout" in line and '"' in line:
                    value = line.split('"')[1]
                    codes = [c for c in value.split(",") if c]
                    if codes:
                        return codes
    except OSError:
        pass
    return ["us"]


def valid(codes):
    known = {c for c, _ in layouts()}
    return [c for c in codes if c in known] if known else codes


def lua(codes):
    layout = mochi_hypr.lua_string(",".join(codes))
    options = mochi_hypr.lua_string(SWITCH_OPTION if len(codes) > 1 else "")
    return f"hl.config({{ input = {{ kb_layout = {layout}, kb_options = {options} }} }})"


def apply(codes):
    """Save and (in Hyprland) switch now. Returns the layouts actually used."""
    codes = valid(list(dict.fromkeys(codes)))[:MAX_LAYOUTS] or ["us"]
    path = config_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        f.write("-- Keyboard layouts chosen in Mochi (read by hyprland.lua). Alt + Shift switches.\n")
        f.write(lua(codes) + "\n")
    os.replace(path + ".tmp", path)
    if mochi_hypr.available():
        mochi_hypr.evaluate(lua(codes))
    return codes
