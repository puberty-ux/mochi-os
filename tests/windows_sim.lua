-- A pretend Hyprland in Lua for tests/test_windows.py: windows, workspaces, screens, focus, tags, timers, and its
-- tiles (dwindle), written after Hyprland 0.57.2's DwindleAlgorithm.cpp, DefaultFloatingAlgorithm.cpp and
-- ConfigActions.cpp. It loads Mochi's windows.lua and tries thousands of layouts.
--
-- run(PATH_OF_WINDOWS_LUA, SEED) returns a report: one line per check, "ok …" or "BAD …".

local GAP_IN, GAP_OUT = 7, 14
local world, report

---------------------------------------------------------------- the world
local function round(v) return math.floor(v + .5) end

local function fresh(screens)
    world = { windows = {}, spaces = {}, screens = {}, history = {}, timers = {}, now = 0, handlers = {}, ran = {}, cursor = { x = 0, y = 0 },
              count = 0, rules = {}, active = nil }
    for i, s in ipairs(screens or { { name = "ONE", x = 0, y = 0, width = 1920, height = 1080 } }) do
        s.id, s.scale, s.transform = i - 1, s.scale or 1, s.transform or 0
        s.reserved = s.reserved or { top = 40, right = 0, bottom = 92, left = 0 }
        world.screens[i] = s
    end
end

local function logical(s)
    local w, h = s.width / s.scale, s.height / s.scale
    if s.transform % 2 == 1 then w, h = h, w end
    return round(w), round(h)
end

local function work_area(space)
    local s = space.screen
    local w, h = logical(s)
    return { x = s.x + s.reserved.left + GAP_OUT, y = s.y + s.reserved.top + GAP_OUT,
             w = w - s.reserved.left - s.reserved.right - 2 * GAP_OUT, h = h - s.reserved.top - s.reserved.bottom - 2 * GAP_OUT }
end

local function space_named(name)
    for _, s in ipairs(world.spaces) do if s.name == name then return s end end
end

local function make_space(name, screen)
    local s = { name = name, screen = screen, nodes = {}, special = name:sub(1, 8) == "special:" }
    world.spaces[#world.spaces + 1] = s
    return s
end

local function visible(space) return space.screen.active == space or space.screen.open == space end

local function clean()                       -- an empty workspace that nobody sees is gone
    for i = #world.spaces, 1, -1 do
        local s, used = world.spaces[i], false
        for _, w in ipairs(world.windows) do used = used or w.space == s end
        if not used and not visible(s) then table.remove(world.spaces, i) end
    end
end

---------------------------------------------------------------- tiles, as in DwindleAlgorithm.cpp
local function put(w, b)                     -- CWindowTarget::updatePos for a tiled window
    local a = work_area(w.space)
    local l, t, r, d = round(b.x), round(b.y), round(b.x + b.w) - round(b.x), round(b.y + b.h) - round(b.y)
    w.node_box = { x = b.x, y = b.y, w = b.w, h = b.h }
    if w.full > 0 then return end
    local left, right = math.abs(l - a.x) < 2, math.abs(l + r - a.x - a.w) < 2
    local top, bottom = math.abs(t - a.y) < 2, math.abs(t + d - a.y - a.h) < 2
    local gl, gt, gr, gb = left and 0 or GAP_IN, top and 0 or GAP_IN, right and 0 or GAP_IN, bottom and 0 or GAP_IN
    w.box = { x = l + gl, y = t + gt, w = r - gl - gr, h = d - gt - gb }
end

local function recalc(node)
    if node.children then
        local b = node.box
        if not node.top then
            local size = b.w / 2 * node.ratio
            node.children[1].box = { x = b.x, y = b.y, w = size, h = b.h }
            node.children[2].box = { x = b.x + size, y = b.y, w = b.w - size, h = b.h }
        else
            local size = b.h / 2 * node.ratio
            node.children[1].box = { x = b.x, y = b.y, w = b.w, h = size }
            node.children[2].box = { x = b.x, y = b.y + size, w = b.w, h = b.h - size }
        end
        recalc(node.children[1]); recalc(node.children[2])
    else
        put(node.window, node.box)
    end
end

local function calculate(space)
    for _, n in ipairs(space.nodes) do
        if not n.parent then n.box = work_area(space); recalc(n) end
    end
end

local function node_of(w)
    for _, n in ipairs(w.space.nodes) do if n.window == w then return n end end
end

local function closest(space, x, y, skip)
    local best, off
    for _, n in ipairs(space.nodes) do
        if n.window and n.window ~= skip then
            local b = n.box
            local dx, dy = math.max(b.x - x, 0, x - b.x - b.w), math.max(b.y - y, 0, y - b.y - b.h)
            if not off or dx * dx + dy * dy < off then best, off = n, dx * dx + dy * dy end
        end
    end
    return best
end

local SIDES = { u = 0, t = 0, r = 1, d = 2, b = 2, l = 3 }

local function add_tile(w)
    local space = w.space
    local node = { window = w }
    space.nodes[#space.nodes + 1] = node
    local a, on = world.active, nil
    if a and not a.floating and a ~= w and a.space == space then on = node_of(a) end
    on = on or closest(space, world.cursor.x, world.cursor.y, w)
    if not on then node.box = work_area(space); put(w, node.box); return end
    local up = { box = on.box, parent = on.parent, ratio = 1, children = {} }
    space.nodes[#space.nodes + 1] = up
    local beside = up.box.w > up.box.h
    up.top = not beside
    local way = space.preselect
    if way then
        up.top = way % 2 == 0
        if way % 3 == 0 then up.children = { node, on } else up.children = { on, node } end
        space.preselect = nil
    elseif (beside and world.cursor.x < up.box.x + up.box.w / 2) or (not beside and world.cursor.y < up.box.y + up.box.h / 2) then
        up.children = { node, on }
    else
        up.children = { on, node }
    end
    if on.parent then
        local i = on.parent.children[1] == on and 1 or 2
        on.parent.children[i] = up
    end
    on.parent, node.parent = up, up
    calculate(space)
end

local function remove(list, what)
    for i, v in ipairs(list) do if v == what then table.remove(list, i); return end end
end

local function remove_tile(w)
    local space, node = w.space, node_of(w)
    local up = node.parent
    remove(space.nodes, node)
    if not up then return end
    local other = up.children[1] == node and up.children[2] or up.children[1]
    other.parent = up.parent
    if up.parent then
        local i = up.parent.children[1] == up and 1 or 2
        up.parent.children[i] = other
    end
    remove(space.nodes, up)
    calculate(space)
end

local function layout_message(text)
    local words = {}
    for word in text:gmatch("%S+") do words[#words + 1] = word end
    local screen = world.focused
    local space = screen.open or screen.active
    local node = world.active and world.active.space == space and not world.active.floating and node_of(world.active) or nil
    if words[1] == "preselect" then
        space.preselect = SIDES[words[2]:sub(1, 1)]
    elseif words[1] == "togglesplit" then
        if node and node.parent then node.parent.top = not node.parent.top; recalc(node.parent) end
    elseif words[1] == "swapsplit" then
        if node and node.parent then
            local c = node.parent.children
            c[1], c[2] = c[2], c[1]
            recalc(node.parent)
        end
    elseif words[1] == "splitratio" then
        assert(words[3] == "exact")
        if node and node.parent then
            node.parent.ratio = math.max(.1, math.min(1.9, tonumber(words[2])))
            recalc(node.parent)
        end
    elseif words[1] == "movetoroot" then
        if not node or not node.parent or not node.parent.parent then return end
        local up, before = node.parent, node
        while up.parent do before, up = up, up.parent end
        local mine, theirs = node.parent, up
        local i, j = mine.children[1] == node and 1 or 2, theirs.children[1] == before and 2 or 1
        local other = theirs.children[j]
        mine.children[i], theirs.children[j] = other, node
        node.parent, other.parent = theirs, mine
        theirs.children[1], theirs.children[2] = theirs.children[2], theirs.children[1]          -- "stable"
        recalc(up)
    else
        error("unknown layout message " .. text)
    end
end

local function add_float(w, was_tiling)      -- DefaultFloatingAlgorithm::movedTarget
    local size = w.last_float
    if was_tiling then
        if math.abs(size.w - w.node_box.w) < 5 and math.abs(size.h - w.node_box.h) < 5 then size = { w = size.w + 10, h = size.h + 10 } end
        local b = w.node_box
        w.box = { x = round(b.x + b.w / 2 - size.w / 2), y = round(b.y + b.h / 2 - size.h / 2), w = size.w, h = size.h }
    else
        w.box = { x = w.box.x, y = w.box.y, w = size.w, h = size.h }
    end
end

---------------------------------------------------------------- focus and movement
local change_space, focus

local function remember(w)
    remove(world.history, w)
    world.history[#world.history + 1] = w
end

local function last_of(space)
    for i = #world.history, 1, -1 do if world.history[i].space == space then return world.history[i] end end
end

local function window_at(x, y, but)
    for i = #world.windows, 1, -1 do
        local w = world.windows[i]
        if w ~= but and visible(w.space) and x >= w.box.x and x < w.box.x + w.box.w and y >= w.box.y and y < w.box.y + w.box.h then return w end
    end
end

local function tell(event, ...) for _, fn in ipairs(world.handlers[event] or {}) do fn(...) end end

function focus(w)
    if not w then world.active = nil; return end
    if not visible(w.space) then
        remember(w)
        change_space(w.space, w.space.special and world.focused or w.space.screen)
        world.active = w
        remember(w)
        return
    end
    world.active = w
    world.focused = w.space.screen
    remember(w)
end

function change_space(space, screen)
    if space.special then
        if screen.open == space then return end
        space.screen = screen
        screen.open = space
        focus(last_of(space))
        tell("workspace.special_active", HL_SPACE(space), HL_SCREEN(screen))
        return
    end
    world.focused = screen
    if screen.active == space then return end
    screen.active = space
    world.active = nil
    focus(last_of(space))
end

local function to_space(w, space)            -- GlobalWindowController::moveWindowToWorkspace
    if w.pinned and space.special or w.space == space then return end
    local full, screen = w.full, w.space.screen
    if full > 0 then FULL(w, 0) end
    local x, y = w.box.x - screen.x, w.box.y - screen.y
    if not w.floating then remove_tile(w) end
    w.space = space
    w.last_float = { w = w.geometry.w, h = w.geometry.h }
    if w.floating then
        w.box = { x = x + space.screen.x, y = y + space.screen.y, w = w.last_float.w, h = w.last_float.h }
    else
        add_tile(w)
    end
    if full > 0 then FULL(w, full) end
end

function FULL(w, mode)
    if mode == 0 then
        w.full = 0
        if w.floating then w.box = w.before_full else put(w, w.node_box) end
        return
    end
    for _, o in ipairs(world.windows) do if o ~= w and o.space == w.space and o.full > 0 then FULL(o, 0) end end
    w.before_full = w.box
    w.full = mode
    local s = w.space.screen
    local wide, high = logical(s)
    w.box = mode == 2 and { x = s.x, y = s.y, w = wide, h = high } or work_area(w.space)
end

---------------------------------------------------------------- what windows.lua sees
local function lookup(what)
    if type(what) == "table" then return what.real end
    if what == nil then return world.active end
    local address = what:match("^address:(.+)$")
    for _, w in ipairs(world.windows) do if w.address == address then return w end end
end

function HL_SCREEN(s)
    if not s then return nil end
    return setmetatable({ real_screen = s, set_special_workspace = function (_, to) assert(to == nil); s.open = nil; focus(last_of(s.active)) end },
                        { __index = function (_, k)
                            if k == "width" or k == "height" or k == "scale" or k == "transform" or k == "name" or k == "x" or k == "y" or k == "reserved" then return s[k] end
                            error("no such field of a screen: " .. k)
                        end })
end

function HL_SPACE(s)
    if not s then return nil end
    return setmetatable({}, { __index = function (_, k)
        if k == "addressable_name" then return s.name end
        error("no such field of a workspace: " .. k)
    end })
end

local function HL_WINDOW(w)
    if not w then return nil end
    return setmetatable({ real = w }, { __index = function (_, k)
        if w.gone then return nil end
        if k == "address" then return w.address
        elseif k == "at" then return { x = w.box.x, y = w.box.y }
        elseif k == "size" then return { x = w.box.w, y = w.box.h }
        elseif k == "workspace" then return HL_SPACE(w.space)
        elseif k == "monitor" then return HL_SCREEN(w.space.screen)
        elseif k == "floating" then return w.floating
        elseif k == "fullscreen" then return w.full
        elseif k == "pinned" then return w.pinned
        elseif k == "hidden" then return false
        elseif k == "group" then return nil
        elseif k == "active" then return world.active == w
        elseif k == "focus_history_id" then
            for i, h in ipairs(world.history) do if h == w then return #world.history - i end end
            return -1
        elseif k == "tags" then
            local list = {}
            for t in pairs(w.tags) do list[#list + 1] = t end
            table.sort(list)
            return list
        end
        if k == "title" then return w.title or "A window" end
        error("no such field of a window: " .. k)
    end })
end

local function on(action, now) if action == "on" then return true elseif action == "off" then return false end return not now end

hl = {
    window_rule = function (rule)
        if rule.enabled == nil then rule.enabled = true end
        rule.set_enabled = function (self, on) self.enabled = on end
        world.rules[rule.name] = rule
        return rule
    end,
    dispatch = function (fn) assert(type(fn) == "function", "dispatch needs what hl.dsp gave"); fn() end,
    get_window = function (what) return HL_WINDOW(lookup(what)) end,
    get_windows = function () local out = {}; for i, w in ipairs(world.windows) do out[i] = HL_WINDOW(w) end return out end,
    get_cursor_pos = function () return { x = world.cursor.x, y = world.cursor.y } end,
    get_active_window = function () return HL_WINDOW(world.active) end,
    get_active_workspace = function () return HL_SPACE(world.focused.active) end,
    get_workspaces = function () clean(); local out = {}; for i, s in ipairs(world.spaces) do out[i] = HL_SPACE(s) end return out end,
    get_monitors = function () local out = {}; for i, s in ipairs(world.screens) do out[i] = HL_SCREEN(s) end return out end,
    timer = function (fn, o) assert(o.type == "oneshot"); world.timers[#world.timers + 1] = { at = world.now + o.timeout, fn = fn } end,
    on = function (event, fn) world.handlers[event] = world.handlers[event] or {}; table.insert(world.handlers[event], fn) end,
    exec_cmd = function (text) world.ran[#world.ran + 1] = text end,
}
hl.dsp = {
    cursor = { move = function (a)
        return function ()                   -- and the window under the pointer takes the keyboard
            world.cursor = { x = a.x, y = a.y }
            local found
            for _, w in ipairs(world.windows) do
                local b = w.box
                if visible(w.space) and a.x >= b.x and a.y >= b.y and a.x < b.x + b.w and a.y < b.y + b.h
                    and (not found or w.floating or w.full > 0) then found = w end
            end
            if found and found ~= world.active then focus(found) end
        end
    end },
    layout = function (text) return function () layout_message(text) end end,
    focus = function (a)
        return function ()
            if a.window then
                local w = lookup(a.window)
                if not w then return end
                if world.stubborn and not w.space.special then world.cursor = { x = w.box.x + w.box.w / 2, y = w.box.y + w.box.h / 2 }; if not visible(w.space) then change_space(w.space, w.space.screen) end return end
                focus(w)
                world.cursor = { x = w.box.x + w.box.w / 2, y = w.box.y + w.box.h / 2 }
            elseif a.monitor then
                world.focused = a.monitor.real_screen
                focus(last_of(world.focused.active))
            elseif a.workspace then
                local name = tostring(a.workspace)
                local s = space_named(name) or make_space(name, world.focused)
                change_space(s, s.special and world.focused or s.screen)
                clean()
            end
        end
    end,
    window = {
        tag = function (a)
            return function ()
                local w, sign, text = lookup(a.window), a.tag:sub(1, 1), a.tag:sub(2)
                assert(sign == "+" or sign == "-")
                w.tags[text] = sign == "+" or nil
                w.said = (w.said or "") .. " " .. a.tag:sub(1, 13)
            end
        end,
        pin = function (a) return function () local w = lookup(a.window); w.pinned = on(a.action, w.pinned) end end,
        fullscreen = function (a)
            return function ()
                local w, mode = lookup(a.window), a.mode == "maximized" and 1 or 2
                if a.action == "unset" then if w.full > 0 then FULL(w, 0) end elseif a.action == "set" then if w.full ~= mode then FULL(w, mode) end else error("toggle") end
            end
        end,
        float = function (a)
            return function ()
                local w = lookup(a.window)
                local want = on(a.action, w.floating)
                if want == w.floating then return end
                if want then
                    remove_tile(w)
                    w.floating = true
                    add_float(w, true)
                else
                    w.last_float = { w = w.box.w, h = w.box.h }
                    w.floating = false
                    add_tile(w)
                end
                w.asked = (w.asked or 0) + 1
            end
        end,
        resize = function (a)
            return function ()
                local w = lookup(a.window)
                assert(w.floating, "only floating windows are resized by windows.lua")
                w.box = { x = w.box.x - (a.x - w.box.w) / 2, y = w.box.y - (a.y - w.box.h) / 2, w = a.x, h = a.y }
            end
        end,
        move = function (a)
            return function ()
                local w = lookup(a.window)
                if a.workspace then
                    assert(a.follow == false)
                    local name = tostring(a.workspace)
                    local s = space_named(name) or make_space(name, world.focused)
                    local mx, my, from, was = w.box.x + w.box.w / 2, w.box.y + w.box.h / 2, w.space, world.active == w
                    to_space(w, s)
                    if was and w.space ~= from then focus(window_at(mx, my, w) or last_of(from)) end
                    clean()
                else
                    assert(w.floating)
                    w.box.x, w.box.y = a.x, a.y
                end
            end
        end,
    },
}

---------------------------------------------------------------- what the tests do to it
local function open(name, floating)
    world.count = world.count + 1
    local screen = world.focused
    local space = space_named(name) or make_space(name, screen)
    local w = { address = ("0x%x"):format(0x5500 + world.count * 16), space = space, floating = false, full = 0, pinned = false, tags = {},
                box = { x = 0, y = 0, w = 640, h = 400 }, last_float = { w = 640, h = 400 }, geometry = { w = 640, h = 400 } }
    world.windows[#world.windows + 1] = w
    if floating then w.floating = true; w.box = floating else add_tile(w) end
    w.geometry = { w = w.box.w, h = w.box.h }
    focus(w)
    return w
end

local function close(w)
    if not w.floating then remove_tile(w) end
    remove(world.windows, w); remove(world.history, w)
    if world.active == w then world.active = nil; focus(last_of(w.space)) end
    w.gone = true
end

local function draw()                        -- the apps have drawn themselves in their new sizes
    for _, w in ipairs(world.windows) do w.geometry = { w = w.box.w, h = w.box.h } end
end

local function advance(ms)
    local until_ = world.now + ms
    while true do
        local best
        for i, t in ipairs(world.timers) do if t.at <= until_ and (not best or t.at < world.timers[best].at) then best = i end end
        if not best then break end
        local t = table.remove(world.timers, best)
        world.now = t.at
        t.fn()
    end
    world.now = until_
end

local function boxes(but)
    local out = {}
    for _, w in ipairs(world.windows) do if w ~= but then out[w.address] = ("%s %d,%d %dx%d %s%d"):format(w.space.name, w.box.x, w.box.y, w.box.w, w.box.h, w.floating and "f" or "t", w.full) end end
    return out
end

local function far(a, b)                     -- how many px the worst edge is off (1000: another workspace or state)
    local worst = 0
    for k, v in pairs(a) do
        local o = b[k]
        if not o then return 1000 end
        local s1, x1, y1, w1, h1, k1 = v:match("(%S+) (%-?%d+),(%-?%d+) (%d+)x(%d+) (%S+)")
        local s2, x2, y2, w2, h2, k2 = o:match("(%S+) (%-?%d+),(%-?%d+) (%d+)x(%d+) (%S+)")
        if s1 ~= s2 or k1 ~= k2 then return 1000 end
        worst = math.max(worst, math.abs(x1 - x2), math.abs(y1 - y2), math.abs(w1 - w2), math.abs(h1 - h2))
    end
    return worst
end

local function check(good, text, detail) report[#report + 1] = (good and "ok  " or "BAD ") .. text .. (detail and "  [" .. tostring(detail) .. "]" or "") end
local function random_from(list) return list[math.random(#list)] end

local function start(screens, path)
    fresh(screens)
    world.focused = world.screens[1]
    for i, s in ipairs(world.screens) do s.active = make_space(tostring(i), s) end
    mochi = nil
    dofile(path)
end

local function random_layout(n, plain)       -- plain: opened one after the other, sizes never touched
    local list = {}
    for i = 1, n do
        if #list > 0 then
            focus(random_from(list))
            world.cursor = { x = math.random(0, 1919), y = math.random(0, 1079) }
        end
        list[i] = open("1")
    end
    for _, node in ipairs(plain and {} or world.screens[1].active.nodes) do
        if node.children and math.random() < .5 then node.ratio = .5 + math.random() end
        if node.children and math.random() < .15 then node.top = not node.top end
    end
    calculate(world.screens[1].active)
    draw()
    return list
end

local function shuffled(list)
    local out = { table.unpack(list) }
    for i = #out, 2, -1 do local j = math.random(i); out[i], out[j] = out[j], out[i] end
    return out
end

function run(path, seed)
    math.randomseed(seed)
    report = {}

    -- One of n tiled windows goes and comes back, from wherever the pointer and the focus are.
    for turn = 1, 12 do
        local n, plain = (turn - 1) % 6 + 1, turn > 6
        local exact, worst, tries, lost = 0, 0, 400, 0
        for _ = 1, tries do
            start(nil, path)
            local list = random_layout(n, plain)
            local w, before = random_from(list), boxes()
            focus(random_from(list))
            local size = w.box.w .. "x" .. w.box.h
            mochi.away(w.address, true)
            if size ~= w.box.w .. "x" .. w.box.h then lost = lost + 1 end
            draw()
            if #list > 1 then focus(random_from(list) ~= w and list[1] ~= w and list[1] or last_of(world.screens[1].active)) end
            world.cursor = { x = math.random(0, 1919), y = math.random(0, 1079) }
            mochi.back(w.address, true)
            mochi.landed(w.address)
            advance(2000)
            local off = far(before, boxes())
            if off <= 1 then exact = exact + 1 end
            worst = math.max(worst, off)
        end
        local what = n .. (plain and " tiled" or " tiled, sizes and directions changed by hand")
        check(lost == 0, what .. ": a minimised window keeps its size", lost ~= 0 and lost)
        if n <= 3 or plain and n == 4 then
            check(exact == tries, what .. ": back in its tile, all others too", exact .. " of " .. tries .. ", worst " .. worst .. " px")
        else
            check(exact > tries * (n == 4 and .98 or .7), what .. ": nearly always back in its tile", exact .. " of " .. tries)
        end
    end

    -- All of them go, one after the other, and come back in another order.
    for n = 2, 4 do
        local exact, tries = 0, 300
        for _ = 1, tries do
            start(nil, path)
            local list = random_layout(n)
            local before = boxes()
            for _, w in ipairs(shuffled(list)) do mochi.away(w.address, false); draw(); advance(30) end
            for _, w in ipairs(shuffled(list)) do
                world.cursor = { x = math.random(0, 1919), y = math.random(0, 1079) }
                mochi.back(w.address, false); draw(); advance(30)
            end
            if far(before, boxes()) <= 1 then exact = exact + 1 end
        end
        check(exact >= tries * (n <= 3 and 1 or .95), n .. " tiled, all minimised, back in any order: as before", exact .. " of " .. tries)
    end

    -- Others open and close meanwhile: it comes back to its workspace, tiled, and nothing breaks.
    local good, tries = 0, 400
    for _ = 1, tries do
        start(nil, path)
        local list = random_layout(math.random(1, 5))
        local w = random_from(list)
        mochi.away(w.address, true); draw()
        for _ = 1, math.random(1, 3) do
            if math.random() < .5 then open("1") else
                local others = {}
                for _, o in ipairs(world.windows) do if o ~= w then others[#others + 1] = o end end
                if #others > 0 then close(random_from(others)) end
            end
        end
        draw()
        change_space(space_named("7") or make_space("7", world.screens[1]), world.screens[1])
        mochi.back(w.address, true); mochi.landed(w.address); advance(2000)
        local a, sum = work_area(w.space), 0
        for _, node in ipairs(w.space.nodes) do if node.window then sum = sum + node.box.w * node.box.h end end
        if w.space.name == "1" and not w.floating and world.active == w and world.screens[1].active == w.space and math.abs(sum - a.w * a.h) < 1 then good = good + 1 end
    end
    check(good == tries, "others open and close meanwhile: back on its workspace, tiled, in front", good .. " of " .. tries)

    -- A floating window, a maximised one, one in full screen, and a pinned one.
    for _, case in ipairs({ { "floating" }, { "maximised", 1 }, { "full screen", 2 }, { "maximised and tiled", 1, true }, { "full screen and tiled", 2, true }, { "pinned", 0, false, true } }) do
        start(nil, path)
        local other = open("1")
        local w = open("1", not case[3] and { x = 90, y = 120, w = 620, h = 380 } or nil)
        draw()
        if case[2] and case[2] > 0 then FULL(w, case[2]); draw() end
        w.pinned = case[4] or false
        local before = boxes()
        mochi.away(w.address, true)
        local size = w.box.w .. "x" .. w.box.h
        check(w.space.special and size == before[w.address]:match("(%d+x%d+)"), case[1] .. ": away, as big as it was", w.space.name .. " " .. size)
        draw(); advance(500)
        check(world.active == other, case[1] .. ": the other window has the focus now")
        change_space(make_space("2", world.screens[1]), world.screens[1])
        mochi.unseen(w.address, 1500)
        check(w.space.special and w.tags["mochi-flying"] and w.tags["mochi-still"], case[1] .. ": nobody can see it any more before it moves")
        local said = mochi.back(w.address, true, 1500)
        check(not w.space.special and w.tags["mochi-flying"] and w.tags["mochi-still"], case[1] .. ": nobody sees it before its picture has landed")
        mochi.landed(w.address)
        check(w.said:sub(-27) == " -mochi-still -mochi-flying", case[1] .. ": then it may move again, and appears", w.said)
        advance(3000)
        local left = 0
        for _ in pairs(w.tags) do left = left + 1 end
        check(left == 0, case[1] .. ": no tag stays on it", left)
        check(far(before, boxes()) == 0 and (w.pinned == (case[4] or false)), case[1] .. ": back exactly as it was", boxes()[w.address] .. ", before " .. before[w.address])
        check(world.screens[1].active.name == "1" and world.active == w, case[1] .. ": the screen follows it")
        check(said == ("%d %d %d %d ONE"):format(w.box.x, w.box.y, w.box.w, w.box.h), case[1] .. ": says where it is", said)
    end

    -- Two screens. The workspace is gone meanwhile (its only window was minimised): it comes back on its own screen.
    local two = function () return { { name = "ONE", x = 0, y = 0, width = 1920, height = 1080 }, { name = "TWO", x = 1920, y = 0, width = 2560, height = 1440, scale = 1.25 } } end
    start(two(), path)
    world.focused = world.screens[2]
    change_space(make_space("5", world.screens[2]), world.screens[2])
    local w = open("5"); draw()
    local before = boxes()
    mochi.away(w.address, true); draw()
    change_space(make_space("6", world.screens[2]), world.screens[2])
    change_space(world.screens[1].active, world.screens[1])
    clean()
    check(space_named("5") == nil, "two screens: its workspace is gone while it is minimised")
    local said = mochi.back(w.address, true)
    check(far(before, boxes()) == 0 and w.space.screen.name == "TWO" and world.focused.name == "TWO", "two screens: back on the screen it was on", said)
    local f = open("5", { x = 2100, y = 300, w = 700, h = 500 }); draw()
    before = boxes()
    mochi.away(f.address, false); draw()
    change_space(world.screens[1].active, world.screens[1])
    mochi.back(f.address, false)
    check(far(before, boxes()) == 0, "two screens: a floating window, to the same place of the same screen", boxes()[f.address])
    -- The second screen is unplugged: its workspace moves to the first one, which is smaller.
    mochi.away(f.address, false); draw()
    local five = space_named("5")
    for _, s in ipairs(world.spaces) do if s.screen == world.screens[2] then s.screen = world.screens[1] end end
    table.remove(world.screens, 2)
    f.box.x, f.box.y = 180, 300
    world.focused = world.screens[1]
    calculate(five); draw()
    mochi.back(f.address, false)
    local b, wide, high = f.box, logical(world.screens[1])
    check(f.space == five and b.x >= 0 and b.y >= 40 and b.x + b.w <= wide and b.y + b.h <= high - 92, "a screen is unplugged meanwhile: the window is in sight on the other one", boxes()[f.address])

    -- Quick changes of mind.
    start(nil, path)
    w = open("1"); draw()
    before = boxes()
    mochi.away(w.address, true); advance(50)
    mochi.back(w.address, true); advance(100)
    check(w.tags["mochi-flying"], "back while it still goes: the older timer doesn't show it too early")
    mochi.away(w.address, true); advance(130); mochi.back(w.address, true); mochi.landed(w.address); advance(3000)
    check(far(before, boxes()) == 0 and next(w.tags) == nil, "minimised and brought back quickly, twice: as before")
    mochi.away(w.address, true); advance(500)
    mochi.back(w.address, true); advance(1600)
    check(not w.tags["mochi-flying"], "its picture never lands: the window is shown after 1.5 seconds all the same")
    advance(1000)
    check(next(w.tags) == nil, "and nothing stays on it")
    mochi.away(w.address, true); advance(500)
    mochi.unseen(w.address, 5000); mochi.back(w.address, true, 5000); advance(4000)
    check(w.tags["mochi-flying"], "a slow flight: hidden for as long as the desktop says")
    mochi.landed(w.address); mochi.away(w.address, true); advance(500)
    mochi.unseen(w.address, 5000); mochi.back(w.address, true, 5000); advance(1000)
    check(w.tags["mochi-flying"], "the timer of the flight before doesn't end the next one")
    advance(5000)
    check(next(w.tags) == nil, "and then it is shown")
    mochi.away(w.address, true); advance(500); mochi.unseen(w.address, 5000); mochi.back(w.address, false)
    check(next(w.tags) == nil, "the picture failed: brought back without one, the window can be seen at once")
    mochi.unseen(w.address, 5000)
    check(next(w.tags) == nil, "a window that isn't minimised can't be hidden by mistake")
    mochi.hold(w.address)
    check(w.tags["mochi-still"] and not w.tags["mochi-flying"], "a window that is still growing holds still for its picture, and can be seen meanwhile")
    advance(1600)
    check(next(w.tags) == nil, "nothing came of it: it moves like any other again")
    mochi.hold(w.address); mochi.away(w.address, true); advance(130)
    check(not w.tags["mochi-still"], "it held still, and went: the same")
    mochi.hold(w.address); mochi.unseen(w.address, 1500); mochi.back(w.address, true, 1500); mochi.landed(w.address); advance(2000)
    check(far(before, boxes()) == 0 and next(w.tags) == nil, "and came back")
    check(mochi.away("0x1", true) == "gone" and mochi.back("0x1", true) == "gone" and mochi.landed("0x1") == "gone" and mochi.hold("0x1") == "gone", "a window that is gone: says so")
    check(mochi.away(w.address, true) == "ok" and mochi.away(w.address, true) == "ok", "minimised twice: nothing happens the second time")
    world.stubborn = true                    -- a panel holds the keyboard: Hyprland doesn't give a window the focus
    mochi.back(w.address, true); mochi.landed(w.address); advance(500)
    check(far(before, boxes()) == 0 and next(w.tags) == nil, "a panel holds the keyboard: the window still comes back")
    local neighbour = open("1", { x = 300, y = 200, w = 500, h = 300 })
    for _, flying in ipairs({ true, false }) do
        focus(w); mochi.away(w.address, false); focus(neighbour); advance(500)
        world.stubborn = true
        mochi.back(w.address, flying)
        local refused = world.active ~= w
        world.stubborn = false               -- the panel is gone now
        advance(200)
        if flying then mochi.landed(w.address) else advance(100) end
        check(refused and world.active == w, "a panel that just closes refuses it the keyboard: it gets it a moment later" .. (flying and "" or ", without a picture too"))
    end
    close(neighbour)
    -- Something else brings a minimised window back; the next time it is minimised, the old note counts no more.
    mochi.away(w.address, false)
    to_space(w, make_space("3", world.screens[1])); draw()
    mochi.away(w.address, false)
    local notes = 0
    for text in pairs(w.tags) do if text:sub(1, 11) == "mochi-home|" then notes = notes + 1 end end
    check(notes == 1, "brought back by something else, minimised again: one note, the new one", notes)
    mochi.back(w.address, false)
    check(w.space.name == "3", "and it comes back to where it was the second time", w.space.name)
    -- The setup is read anew while a picture flies: timers are gone.
    mochi.away(w.address, true); mochi.back(w.address, true)
    world.timers = {}
    tell("config.reloaded")
    check(not w.tags["mochi-flying"], "the setup is read anew while its picture flies: the window can be seen")

    -- Minimised by hand, without a note.
    start(nil, path)
    w = open("1"); local x = open("1"); draw()
    to_space(w, make_space("special:mochi-minimised", world.screens[1])); draw()
    change_space(make_space("4", world.screens[1]), world.screens[1])
    mochi.back(w.address, false)
    check(w.space.name == "4" and world.active == w, "minimised by something else: comes to the workspace that is shown", w.space.name)

    -- Alt + Tab.
    start(nil, path)
    local one, two_, three = open("1"), open("1"), open("1"); draw()
    mochi.last()
    check(world.active == two_, "Alt + Tab: to the window before")
    mochi.last()
    check(world.active == three, "Alt + Tab: and back again")
    mochi.away(two_.address, false)
    focus(three)
    mochi.last()
    check(world.active == one and two_.space.special and #world.ran == 0, "Alt + Tab leaves a minimised window where it is")
    mochi.away(three.address, false)
    focus(one)
    mochi.last()
    check(world.active == one and world.ran[1] and world.ran[1]:match("^mochi%-shell%-ctl restore 0x"), "Alt + Tab with only minimised others: brings one back", world.ran[1])
    check(world.screens[1].open == nil, "the hidden workspace is never opened")

    -- The pointer stays where the hand left it, unless another window lies under it.
    start({ { name = "ONE", x = 0, y = 0, width = 1920, height = 1080 }, { name = "TWO", x = 1920, y = 0, width = 1920, height = 1080 } }, path)
    local left, right = open("1"), open("1"); draw()
    local function pointer(x, y, address, what)          -- where it is after what() went to that window
        world.cursor = { x = x, y = y }
        what()
        local at = world.cursor
        return world.active and world.active.address == address and (at.x == x and at.y == y and "stays" or "jumps") or "the keyboard is elsewhere"
    end
    local function returns(w) return function () mochi.back(w.address, true); mochi.landed(w.address) end end
    local function goes(w) return function () focus(w == left and right or left); mochi.front(w.address) end end
    for name, how in pairs({ ["comes back"] = function (w) mochi.away(w.address, true); advance(500); return returns(w) end, ["gets the keyboard"] = goes }) do
        check(pointer(900, 1050, right.address, how(right)) == "stays", "a window " .. name .. ", the pointer is on the dock: it stays there", world.cursor.x)
        check(pointer(right.box.x + 90, 500, right.address, how(right)) == "stays", "a window " .. name .. " under the pointer: the pointer stays")
        check(pointer(left.box.x + 90, 500, right.address, how(right)) == "jumps", "a window " .. name .. ", the pointer is over another one: it goes along, as Hyprland does it")
        check(pointer(3000, 500, right.address, how(right)) == "jumps", "a window " .. name .. ", the pointer is on another screen: it goes along")
    end
    local small = open("1", { x = 1000, y = 200, w = 600, h = 400 }); draw()
    mochi.away(small.address, true); advance(500)
    check(pointer(1100, 300, small.address, returns(small)) == "stays", "a floating window comes back under the pointer, over a tile: the pointer stays")
    mochi.away(left.address, true); advance(500)
    check(pointer(1100, 300, left.address, returns(left)) == "jumps", "a tile comes back, the pointer is over a floating window: it goes along")
    FULL(right, 2); mochi.away(right.address, true); advance(500)
    check(pointer(300, 500, right.address, returns(right)) == "stays", "a full screen comes back: the pointer stays")
    check(mochi.front("0x1") == "gone", "a window that is gone can't get the keyboard: says so")

    -- What Settings opens comes in front of it: one window, and only if it comes soon.
    start(nil, path)
    local rule = world.rules["mochi-in-front"]
    check(rule and rule.float and not rule.enabled, "other windows open as ever: the rule for Settings' programs is off")
    check(mochi.in_front() == "ok" and rule.enabled, "Settings opens a program: the next window floats")
    local question = open("1"); question.title = ""
    tell("window.open", HL_WINDOW(question))
    check(rule.enabled, "a question without a title doesn't count")
    tell("window.open", HL_WINDOW(open("1")))
    check(not rule.enabled, "that was for one window")
    mochi.in_front(); advance(15000); mochi.in_front(); advance(15000)
    check(rule.enabled, "asked for again: the time starts anew")
    advance(6000)
    check(not rule.enabled, "no window within 20 seconds: off again")

    -- Something else goes to a minimised window.
    start(nil, path)
    two_ = open("1"); one = open("1"); draw()
    mochi.away(two_.address, false)
    focus(two_)
    advance(5)
    check(world.screens[1].open == nil and world.ran[1] == "mochi-shell-ctl restore " .. two_.address, "something opens the hidden workspace: it closes, and that window comes back", world.ran[1])
    return table.concat(report, "\n")
end
