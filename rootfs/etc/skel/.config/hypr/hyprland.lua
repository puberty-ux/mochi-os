-- Your Hyprland settings (Lua). Hyprland reads this file again as soon as you save it.
--
-- Mochi's own setup comes first and gets better with system updates. Most things
-- can be changed without touching this file, in Mochi Settings (Super + I).
dofile("/usr/share/mochi/hypr/mochi.lua")

-- Your own changes go below; they win over Mochi's. Examples:
--
-- hl.config({ general = { gaps_out = 8 } })
-- hl.bind("SUPER + B", hl.dsp.exec_cmd("firefox"))
-- hl.window_rule({ match = { class = "^(org.gnome.TextEditor)$" }, float = true })
