-- Mochi OS — Hyprland configuration (Lua, Hyprland 0.57+)
--
-- Look: soft pastel "Mochi" colors, round corners, gentle Mac-like motion.
-- The wallpaper, top bar, dock, launcher and panels are mochi-shell (a user
-- service, mochi-shell.service). Shortcuts reach it through mochi-shell-ctl,
-- which falls back to fuzzel if the shell isn't running.

------------------
---- MONITORS ----
------------------
hl.monitor({
    output   = "",
    mode     = "preferred",
    position = "auto",
    scale    = "auto",
})

-- Resolution, refresh rate and scale chosen in Mochi Settings → Display.
local mochi_monitors = (os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")) .. "/mochi/monitors.lua"
local saved = io.open(mochi_monitors, "r")
if saved then
    saved:close()
    local ok, err = pcall(dofile, mochi_monitors)
    if not ok then print("mochi: ignoring " .. mochi_monitors .. ": " .. tostring(err)) end
end

---------------------
---- MY PROGRAMS ----
---------------------
-- Ptyxis (GNOME's terminal, GTK4): --new-window opens a fresh window every time.
local terminal = "ptyxis --new-window"
local launcher = "mochi-shell-ctl launcher"

-------------------
---- AUTOSTART ----
-------------------
hl.on("hyprland.start", function ()
    -- Announce the desktop to background services first (portals need it).
    -- (This also starts mochi-shell: wallpaper, bar, dock, launcher.)
    hl.exec_cmd("/usr/libexec/mochi/mochi-session-ready")
    -- Password prompts (polkit): the same small agent as the safe session.
    hl.exec_cmd("/usr/libexec/mochi/mochi-polkit-agent")
    hl.exec_cmd("mako")
    -- Clipboard history (Super + Shift + V), kept by cliphist.
    hl.exec_cmd("mochi-clipboard watch")
    hl.exec_cmd("mochi-welcome")
end)

-------------------------------
---- ENVIRONMENT VARIABLES ----
-------------------------------
hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")

-----------------------
---- LOOK AND FEEL ----
-----------------------
hl.config({
    general = {
        gaps_in  = 6,
        gaps_out = 16,
        border_size = 2,
        col = {
            active_border   = { colors = {"rgba(a690ffee)", "rgba(ff9bbdee)"}, angle = 45 },
            inactive_border = "rgba(d9cff7aa)",
        },
        resize_on_border = true,
        allow_tearing = false,
        layout = "dwindle",
    },

    decoration = {
        rounding       = 18,
        rounding_power = 2,
        active_opacity   = 1.0,
        inactive_opacity = 1.0,
        shadow = {
            enabled      = true,
            range        = 18,
            render_power = 3,
            color        = 0x33402a80,
        },
        blur = {
            enabled  = true,
            size     = 6,
            passes   = 2,
            vibrancy = 0.17,
        },
    },

    animations = {
        enabled = true,
    },
})

-- Mochi motion: windows pop in with a soft spring and slip away quickly,
-- workspaces slide like pages.
hl.curve("mochiOut", { type = "bezier", points = { {0.22, 1},   {0.36, 1}    } })
hl.curve("mochiIn",  { type = "bezier", points = { {0.55, 0},   {0.85, 0.35} } })
hl.curve("linear",   { type = "bezier", points = { {0, 0},      {1, 1}       } })
hl.curve("squish",   { type = "spring", mass = 1, stiffness = 260, damping = 22 })

hl.animation({ leaf = "global",        enabled = true, speed = 8,   bezier = "default" })
hl.animation({ leaf = "border",        enabled = true, speed = 5,   bezier = "mochiOut" })
hl.animation({ leaf = "windows",       enabled = true, speed = 4.5, spring = "squish" })
hl.animation({ leaf = "windowsIn",     enabled = true, speed = 4,   spring = "squish",  style = "popin 80%" })
hl.animation({ leaf = "windowsOut",    enabled = true, speed = 2,   bezier = "mochiIn", style = "popin 70%" })
hl.animation({ leaf = "fade",          enabled = true, speed = 3,   bezier = "mochiOut" })
hl.animation({ leaf = "layers",        enabled = true, speed = 3.5, bezier = "mochiOut" })
hl.animation({ leaf = "layersIn",      enabled = true, speed = 3.5, bezier = "mochiOut", style = "fade" })
hl.animation({ leaf = "layersOut",     enabled = true, speed = 1.5, bezier = "linear",   style = "fade" })
hl.animation({ leaf = "workspaces",    enabled = true, speed = 3,   bezier = "mochiOut", style = "slide" })

hl.config({
    dwindle = {
        preserve_split = true,
    },
})

----------------
----  MISC  ----
----------------
hl.config({
    misc = {
        force_default_wallpaper = 0,
        disable_hyprland_logo   = true,
        -- Shown only if the shell (which draws the wallpaper) isn't running.
        background_color        = 0xffd9cfff,
    },
})

---------------
---- INPUT ----
---------------
hl.config({
    input = {
        kb_layout  = "us",
        follow_mouse = 1,
        sensitivity = 0,
        touchpad = {
            natural_scroll = true,
        },
    },
})

-- Keyboard layouts chosen in the welcome guide or Mochi Settings → Keyboard.
local mochi_input = (os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")) .. "/mochi/input.lua"
local saved_input = io.open(mochi_input, "r")
if saved_input then
    saved_input:close()
    local ok, err = pcall(dofile, mochi_input)
    if not ok then print("mochi: ignoring " .. mochi_input .. ": " .. tostring(err)) end
end

hl.gesture({
    fingers = 3,
    direction = "horizontal",
    action = "workspace"
})

---------------------
---- KEYBINDINGS ----
---------------------
local mainMod = "SUPER"

hl.bind(mainMod .. " + Return", hl.dsp.exec_cmd(terminal))
hl.bind(mainMod .. " + Space",  hl.dsp.exec_cmd(launcher))
hl.bind(mainMod .. " + Q",      hl.dsp.window.close())
hl.bind(mainMod .. " + V",      hl.dsp.window.float({ action = "toggle" }))
hl.bind(mainMod .. " + L",      hl.dsp.exec_cmd("mochi-lock"))
hl.bind(mainMod .. " + SHIFT + R", hl.dsp.exec_cmd("mochi-lowram toggle"))
hl.bind(mainMod .. " + A",      hl.dsp.exec_cmd("mochi-ai-panel"))
-- Session menu with confirmation (lock, sleep, log out, restart, shut down).
hl.bind(mainMod .. " + SHIFT + E", hl.dsp.exec_cmd("mochi-shell-ctl session"))
hl.bind(mainMod .. " + S",      hl.dsp.exec_cmd("mochi-shell-ctl quick-settings"))
hl.bind(mainMod .. " + N",      hl.dsp.exec_cmd("mochi-shell-ctl today"))
hl.bind(mainMod .. " + D",      hl.dsp.exec_cmd("mochi-shell-ctl dock-focus"))
hl.bind(mainMod .. " + slash",  hl.dsp.exec_cmd("mochi-shell-ctl shortcuts"))
hl.bind("CTRL + SHIFT + Escape", hl.dsp.exec_cmd("mochi-taskmanager"))
hl.bind(mainMod .. " + J",      hl.dsp.layout("togglesplit"))
-- Clipboard history and screenshots (saved to Pictures/Screenshots and copied).
hl.bind(mainMod .. " + SHIFT + V", hl.dsp.exec_cmd("mochi-clipboard"))
hl.bind("Print",                   hl.dsp.exec_cmd("mochi-screenshot region"))
hl.bind("SHIFT + Print",           hl.dsp.exec_cmd("mochi-screenshot full"))
hl.bind(mainMod .. " + SHIFT + S", hl.dsp.exec_cmd("mochi-screenshot region"))

hl.bind(mainMod .. " + left",  hl.dsp.focus({ direction = "left" }))
hl.bind(mainMod .. " + right", hl.dsp.focus({ direction = "right" }))
hl.bind(mainMod .. " + up",    hl.dsp.focus({ direction = "up" }))
hl.bind(mainMod .. " + down",  hl.dsp.focus({ direction = "down" }))

for i = 1, 10 do
    local key = i % 10
    hl.bind(mainMod .. " + " .. key,         hl.dsp.focus({ workspace = i }))
    hl.bind(mainMod .. " + SHIFT + " .. key, hl.dsp.window.move({ workspace = i }))
end

hl.bind(mainMod .. " + mouse_down", hl.dsp.focus({ workspace = "e+1" }))
hl.bind(mainMod .. " + mouse_up",   hl.dsp.focus({ workspace = "e-1" }))
hl.bind(mainMod .. " + mouse:272", hl.dsp.window.drag(),   { mouse = true })
hl.bind(mainMod .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })

hl.bind("XF86AudioRaiseVolume", hl.dsp.exec_cmd("wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+"), { locked = true, repeating = true })
hl.bind("XF86AudioLowerVolume", hl.dsp.exec_cmd("wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-"),      { locked = true, repeating = true })
hl.bind("XF86AudioMute",        hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle"),     { locked = true, repeating = true })
hl.bind("XF86AudioMicMute",     hl.dsp.exec_cmd("wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle"),   { locked = true, repeating = true })
hl.bind("XF86MonBrightnessUp",  hl.dsp.exec_cmd("brightnessctl -e4 -n2 set 5%+"),                  { locked = true, repeating = true })
hl.bind("XF86MonBrightnessDown",hl.dsp.exec_cmd("brightnessctl -e4 -n2 set 5%-"),                  { locked = true, repeating = true })
hl.bind("XF86AudioNext",  hl.dsp.exec_cmd("playerctl next"),       { locked = true })
hl.bind("XF86AudioPause", hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
hl.bind("XF86AudioPlay",  hl.dsp.exec_cmd("playerctl play-pause"), { locked = true })
hl.bind("XF86AudioPrev",  hl.dsp.exec_cmd("playerctl previous"),   { locked = true })

--------------------------------
---- WINDOWS AND WORKSPACES ----
--------------------------------
hl.window_rule({
    name  = "suppress-maximize-events",
    match = { class = ".*" },
    suppress_event = "maximize",
})

hl.window_rule({
    name  = "fix-xwayland-drags",
    match = {
        class      = "^$",
        title      = "^$",
        xwayland   = true,
        float      = true,
        fullscreen = false,
        pin        = false,
    },
    no_focus = true,
})

-- Small Mochi windows (welcome screen, installer) float in the middle.
hl.window_rule({
    name  = "mochi-float",
    match = { class = "^(org.mochi.Welcome|anaconda|liveinst|polkit-mate-authentication-agent-1)$" },
    float = true,
})

-- Mochi Settings, Task Manager and Commands: floating, centred, sized to fit
-- small laptop screens too.
hl.window_rule({
    name   = "mochi-apps",
    match  = { class = "^(org.mochi.Settings|org.mochi.TaskManager|org.mochi.Commands)$" },
    float  = true,
    size   = "monitor_w*0.62 monitor_h*0.8",
    center = true,
})

-- Frosted glass behind the bar and dock (only where they are see-through).
hl.layer_rule({
    name  = "mochi-glass",
    match = { namespace = "^(mochi-bar|mochi-dock)$" },
    blur  = true,
    ignore_alpha = 0.5,
})

-- Mochi AI: a settings-style window, floating in the middle at a readable size
-- (80% of the screen's height: fits between the bar and dock on 1366x768 too).
hl.window_rule({
    name   = "mochi-ai",
    match  = { class = "^(org.mochi.AI|org.mochi.Connections)$" },
    float  = true,
    size   = "760 monitor_h*0.8",
    center = true,
})

-- GNOME Settings pages (Users, Date & Time…): narrow and floating, so the page
-- itself fills the window. Calculator floats like a pocket calculator.
hl.window_rule({
    name   = "mochi-settings-pages",
    match  = { class = "^(org.gnome.Settings)$" },
    float  = true,
    size   = "520 monitor_h*0.8",   -- under 550: GNOME Settings hides its sidebar
    center = true,
})
hl.window_rule({
    name   = "mochi-calculator",
    match  = { class = "^(org.gnome.Calculator)$" },
    float  = true,
})
