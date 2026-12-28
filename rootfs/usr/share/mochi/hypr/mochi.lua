-- Mochi OS: the system part of the Hyprland setup (Lua, Hyprland 0.57+).
--
-- Every user's ~/.config/hypr/hyprland.lua loads this file first, so updates to
-- Mochi reach everyone while personal changes stay in personal files.
--   look.lua, monitors.lua, input.lua in ~/.config/mochi are written by Mochi
--   Settings; the shell (mochi-shell) draws the desktop and is reached through
--   mochi-shell-ctl, which falls back to fuzzel if the shell isn't running.

local config_dir = (os.getenv("XDG_CONFIG_HOME") or (os.getenv("HOME") .. "/.config")) .. "/mochi/"

-- Run one of the files Mochi Settings writes; a broken one is skipped, not fatal.
local function settings_file(name)
    local path = config_dir .. name
    local file = io.open(path, "r")
    if not file then return false end
    file:close()
    local ok, err = pcall(dofile, path)
    if not ok then print("mochi: ignoring " .. path .. ": " .. tostring(err)) end
    return ok
end

---------------------------------------------------------------- screens
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = "auto" })
settings_file("monitors.lua")

---------------------------------------------------------------- start
local starts = hl.on("hyprland.start", function ()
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

hl.env("XCURSOR_SIZE", "24")
hl.env("HYPRCURSOR_SIZE", "24")

---------------------------------------------------------------- pointer
-- Some graphics drivers still take changes of the screen one by one (the open NVIDIA
-- driver, old AMD cards). With them, Hyprland's display library erases a pointer that the
-- card draws whenever something else on the screen changes. mochi-session finds that out
-- before the start (mochi-graphics); then Hyprland draws the pointer into the picture.
-- It has to be set from the start: later it only counts when the pointer changes its shape.
hl.config({ cursor = { no_hardware_cursors = os.getenv("MOCHI_POINTER") == "desktop" and 1 or 2 } })
-- Its size belongs to the person (Settings > Accessibility). Left alone, Hyprland writes its own 24 px into GNOME's settings at every start, and a
-- bigger pointer is gone after each login. Mochi tells it the right size once the desktop is there.
hl.config({ cursor = { sync_gsettings_theme = false } })

---------------------------------------------------------------- look
-- Until Mochi has written look.lua once: the same values as its default look.
hl.config({
    general = {
        gaps_in = 7, gaps_out = 14, border_size = 1,
        col = { active_border = "rgba(ffffff9b)", inactive_border = "rgba(ffffff42)" },
        resize_on_border = true, extend_border_grab_area = 10, allow_tearing = false, layout = "dwindle",
        -- Floating windows stick to screen edges and to each other.
        snap = { enabled = true, window_gap = 14, monitor_gap = 14, respect_gaps = true },
    },
    decoration = {
        rounding = 18, rounding_power = 2.4, dim_around = 0.26, dim_special = 0,
        shadow = { enabled = true, range = 34, render_power = 3, offset = {0, 10}, color = "rgba(00000053)" },
        blur = { enabled = true, size = 8, passes = 3, vibrancy = 0.09, popups = true, popups_ignorealpha = 0.35 },
    },
    dwindle = { preserve_split = true },
    misc = {
        force_default_wallpaper = 0, disable_hyprland_logo = true, disable_splash_rendering = true,
        -- Shown only while the shell (which draws the wallpaper) isn't running.
        background_color = 0xff17181a,
        animate_manual_resizes = true,
        -- If the lock screen crashes, the screen stays locked, and a new lock screen may take over (mochi-lock starts it).
        allow_session_lock_restore = true,
    },
    -- Hyprland opens windows of its own after updates and twice a year (to ask for
    -- donations; Mochi's README has that link). Updates are Mochi's to announce.
    ecosystem = { no_update_news = true, no_donation_nag = true },
})
settings_file("look.lua")

-- AI Boost (Low-RAM mode) is on: nothing moves and nothing is blurred, unless /etc/mochi/lowram.conf says otherwise. Settings has all of this read again
-- after every change, and that must not bring the effects back.
local function says(path, what)
    local file = io.open(path, "r")
    local text = file and "\n" .. (file:read("a") or "") or ""
    if file then file:close() end
    return text:find(what) ~= nil
end
if says(os.getenv("MOCHI_LOWRAM_STATE") or "/run/mochi/lowram.state", "^\non") and not says("/etc/mochi/lowram.conf", '\nREDUCE_EFFECTS="?no') then
    hl.config({ animations = { enabled = false }, decoration = { blur = { enabled = false }, shadow = { enabled = false } } })
end

---------------------------------------------------------------- keyboard, mouse, touchpad
hl.config({
    input = {
        kb_layout = "us", follow_mouse = 1, sensitivity = 0,
        touchpad = { natural_scroll = true },
    },
})
settings_file("input.lua")
hl.gesture({ fingers = 3, direction = "horizontal", action = "workspace" })

---------------------------------------------------------------- minimised windows
-- Hyprland has no minimise. windows.lua puts windows away and brings them back to where they were.
local ok, why = pcall(dofile, "/usr/share/mochi/hypr/windows.lua")
if not ok then print("mochi: windows.lua: " .. tostring(why)) end

---------------------------------------------------------------- keys
local super = "SUPER"
local function run(keys, command, flags) hl.bind(keys, hl.dsp.exec_cmd(command), flags) end
local function shell(keys, action) run(keys, "mochi-shell-ctl " .. action) end

run(super .. " + Return", "ptyxis --new-window")
shell(super .. " + Space", "launcher")
shell(super .. " + Tab", "overview")
shell(super .. " + S", "quick-settings")
shell(super .. " + N", "notifications")
shell(super .. " + A", "assistant")
shell(super .. " + D", "dock-focus")
shell(super .. " + slash", "shortcuts")
shell(super .. " + M", "minimise")
shell(super .. " + SHIFT + P", "record")
-- Session menu with confirmation (lock, sleep, log out, restart, shut down).
shell(super .. " + SHIFT + E", "session")
run(super .. " + I", "mochi-settings")
run(super .. " + L", "mochi-lock")
run(super .. " + SHIFT + A", "mochi-ai-panel")
run(super .. " + SHIFT + R", "mochi-lowram toggle")
run("CTRL + SHIFT + Escape", "mochi-taskmanager")
-- Clipboard history and screenshots (saved to Pictures/Screenshots and copied).
run(super .. " + SHIFT + V", "mochi-clipboard")
run("Print", "mochi-screenshot region")
run("SHIFT + Print", "mochi-screenshot full")
run(super .. " + SHIFT + S", "mochi-screenshot region")

-- windows
hl.bind(super .. " + Q", hl.dsp.window.close())
hl.bind(super .. " + V", hl.dsp.window.float({ action = "toggle" }))
hl.bind(super .. " + F", hl.dsp.window.fullscreen({ mode = "fullscreen", action = "toggle" }))
hl.bind(super .. " + J", hl.dsp.layout("togglesplit"))
hl.bind("ALT + Tab", function ()                 -- to the window before this one (not to one that is minimised)
    if mochi and mochi.last then mochi.last() else hl.dispatch(hl.dsp.focus({ last = true })) end
end)
for _, d in ipairs({ "left", "right", "up", "down" }) do
    hl.bind(super .. " + " .. d, hl.dsp.focus({ direction = d }))
    hl.bind(super .. " + SHIFT + " .. d, hl.dsp.window.move({ direction = d }))
end
hl.bind(super .. " + mouse:272", hl.dsp.window.drag(), { mouse = true })
hl.bind(super .. " + mouse:273", hl.dsp.window.resize(), { mouse = true })

-- workspaces
for i = 1, 10 do
    local key = i % 10
    hl.bind(super .. " + " .. key, hl.dsp.focus({ workspace = i }))
    hl.bind(super .. " + SHIFT + " .. key, hl.dsp.window.move({ workspace = i }))
end
hl.bind(super .. " + mouse_down", hl.dsp.focus({ workspace = "e+1" }))
hl.bind(super .. " + mouse_up", hl.dsp.focus({ workspace = "e-1" }))

-- magnifier: Super + plus and minus, 0.5 steps up to 6 times
local function zoom(by)
    return function ()
        local now = tonumber(hl.get_config("cursor.zoom_factor")) or 1
        hl.config({ cursor = { zoom_factor = math.max(1, math.min(6, now + by)) } })
    end
end
hl.bind(super .. " + equal", zoom(0.5), { repeating = true })
hl.bind(super .. " + KP_Add", zoom(0.5), { repeating = true })
hl.bind(super .. " + minus", zoom(-0.5), { repeating = true })
hl.bind(super .. " + KP_Subtract", zoom(-0.5), { repeating = true })
run(super .. " + ALT + S", "mochi-screen-reader toggle")

-- media keys
local locked, held = { locked = true }, { locked = true, repeating = true }
run("XF86AudioRaiseVolume", "wpctl set-volume -l 1 @DEFAULT_AUDIO_SINK@ 5%+", held)
run("XF86AudioLowerVolume", "wpctl set-volume @DEFAULT_AUDIO_SINK@ 5%-", held)
run("XF86AudioMute", "wpctl set-mute @DEFAULT_AUDIO_SINK@ toggle", held)
run("XF86AudioMicMute", "wpctl set-mute @DEFAULT_AUDIO_SOURCE@ toggle", held)
run("XF86MonBrightnessUp", "brightnessctl -c backlight -e4 -n2 set 5%+", held)
run("XF86MonBrightnessDown", "brightnessctl -c backlight -e4 -n2 set 5%-", held)
run("XF86AudioNext", "playerctl next", locked)
run("XF86AudioPause", "playerctl play-pause", locked)
run("XF86AudioPlay", "playerctl play-pause", locked)
run("XF86AudioPrev", "playerctl previous", locked)

---------------------------------------------------------------- windows
hl.window_rule({ name = "suppress-maximize-events", match = { class = ".*" }, suppress_event = "maximize" })
hl.window_rule({
    name = "fix-xwayland-drags",
    match = { class = "^$", title = "^$", xwayland = true, float = true, fullscreen = false, pin = false },
    no_focus = true,
})
-- The welcome guide and password prompts float in the middle.
hl.window_rule({
    name = "mochi-float",
    match = { class = "^(org.mochi.Welcome|org.mochi.Windows|polkit-mate-authentication-agent-1)$" },
    float = true, center = true,
})
-- The installer: as big as fits between bar and dock (it would open tiny otherwise).
hl.window_rule({
    name = "mochi-installer", match = { class = "^(anaconda|liveinst)$" },
    float = true, center = true, size = "min(1400,monitor_w*0.94) monitor_h*0.8",
})
-- Mochi Settings: 1140 x 712 as designed, or 90% of a smaller screen.
hl.window_rule({
    name = "mochi-settings", match = { class = "^(org.mochi.Settings)$" },
    float = true, center = true, size = "min(1140,monitor_w*0.9) min(712,monitor_h*0.8)",
})
hl.window_rule({
    name = "mochi-apps", match = { class = "^(org.mochi.TaskManager|org.mochi.Commands|org.mochi.Share)$" },
    float = true, center = true, size = "min(1040,monitor_w*0.8) monitor_h*0.8",
})
-- Tall Mochi windows: 80% of the height fits between bar and dock on 1366x768 too.
hl.window_rule({
    name = "mochi-ai", match = { class = "^(org.mochi.AI|org.mochi.Connections)$" },
    float = true, center = true, size = "760 monitor_h*0.8",
})
-- GNOME Settings pages (Users, Date & Time…): narrow, so the page itself fills
-- the window (under 550 it hides its sidebar). Calculator floats too.
hl.window_rule({
    name = "mochi-settings-pages", match = { class = "^(org.gnome.Settings)$" },
    float = true, center = true, size = "520 monitor_h*0.8",
})
-- Windows for choosing a file (and the other questions that apps ask through the portal): never higher than the room between bar
-- and dock. Their buttons are at the top, and would be behind the bar.
hl.window_rule({
    name = "mochi-portal", match = { class = "^(xdg-desktop-portal-gtk)$" },
    float = true, center = true, max_size = "monitor_w*0.9 monitor_h*0.8",
})
hl.window_rule({ name = "mochi-calculator", match = { class = "^(org.gnome.Calculator)$" }, float = true })

-- A window list that asks for a window to be minimised: it goes the same way as Super + M. (An app that asks for
-- itself isn't heard: Hyprland 0.57 drops that request, which is why apps show no minimise button here.)
pcall(hl.on, "window.minimize", function (window, away)
    if window then
        hl.exec_cmd("mochi-shell-ctl " .. (away and "minimise" or "restore") .. " " .. tostring(window.address or ""))
    end
end)

---------------------------------------------------------------- read to the end
-- For mochi-hyprland, which tries this out before the desktop starts with it. Without the start event (a later Hyprland may call it something else) there
-- would be no desktop, however far this was read.
local mark = os.getenv("MOCHI_CHECK")
if mark and starts then
    local file = io.open(mark, "w")
    if file then file:close() end
end
