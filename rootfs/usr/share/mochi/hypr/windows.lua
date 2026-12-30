-- Mochi OS: putting windows away and bringing them back to where they were (loaded by mochi.lua).
--
-- Hyprland has no minimise: a minimised window waits on a hidden workspace. Everything that is needed to
-- put it back (workspace, screen, place, size, tiled beside which window, full screen) is written on the
-- window itself, as a tag. So it is still known when the desktop or this setup starts anew, and it is gone
-- when the window is.
--
-- mochi-shell calls these through Hyprland's socket (mochi_hypr.py):
--   mochi.hold(ADDRESS)                a window that is still growing has its new size at once (for its picture)
--   mochi.away(ADDRESS, FLYING)        put the window away: "ok" or "gone"
--   mochi.unseen(ADDRESS, MS)          a minimised window can't be seen from now on, wherever it is …
--   mochi.back(ADDRESS, FLYING, MS)    … back to its place: "x y width height screen", or "gone" …
--   mochi.landed(ADDRESS)              … the picture is there: show the window
--   mochi.front(ADDRESS)               go to a window that isn't minimised: "ok" or "gone"
--   mochi.in_front()                   the next window that opens comes in front of the floating ones, not behind them
-- FLYING: a picture of the window takes over (mochishell/ghost.py). The window itself vanishes at once, or can't be
-- seen until the picture has landed, or MS milliseconds are over; without it, it fades. Each of them is done between
-- two pictures of the screen, so nobody sees a window halfway.

mochi = mochi or {}

local HIDDEN, HOME = "special:mochi-minimised", "mochi-home|"
local PATIENCE = 1500               -- MS, when nothing else is said
local dsp, run = hl.dsp, hl.dispatch

hl.window_rule({ name = "mochi-still", match = { tag = "mochi-still" }, no_anim = true })
hl.window_rule({ name = "mochi-flying", match = { tag = "mochi-flying" }, no_anim = true,
                 opacity = "0 override 0 override 0 override" })

---------------------------------------------------------------- small helpers
local function window(address) return hl.get_window("address:" .. address) end
local function tag(w, text) run(dsp.window.tag({ window = w, tag = text })) end
local function away(w) return w.workspace ~= nil and w.workspace.addressable_name == HIDDEN end

local function box(w)
    local at, size = w.at, w.size
    return { x = at.x, y = at.y, w = size.x, h = size.y }
end

-- A screen's size the way windows are measured: after scaling and turning.
local function extent(screen)
    local wide, high = screen.width / screen.scale, screen.height / screen.scale
    if screen.transform % 2 == 1 then wide, high = high, wide end
    return math.floor(wide + .5), math.floor(high + .5)
end

local function fullscreen(w, mode, action)
    run(dsp.window.fullscreen({ window = w, mode = mode == 1 and "maximized" or "fullscreen", action = action }))
end

-- What only the latest call for a window may do later: an older one must not end a newer flight.
local turns, count = {}, 0
local function later(address, ms, what)
    count = count + 1
    local turn = count
    turns[address] = turn
    hl.timer(function ()
        if turns[address] ~= turn then return end
        turns[address] = nil
        local w = window(address)
        if w then what(w) end
    end, { timeout = ms, type = "oneshot" })
end

local function show(w)                  -- first it may move again: so it fades in, under its picture
    turns[w.address] = nil
    tag(w, "-mochi-still")
    tag(w, "-mochi-flying")
end

local function veil(w, ms)              -- it changes at once, and nobody sees it
    tag(w, "+mochi-still")
    tag(w, "+mochi-flying")
    later(w.address, ms or PATIENCE, show)
end

-- Hyprland puts the pointer into the middle of a window that gets the keyboard. It has to where the pointer lies over
-- another window, because that one would take the keyboard back with the next movement. Elsewhere the pointer stays where
-- the hand left it: on the dock, for example, so that a second click there arrives, too.
local function inside(p, x, y, wide, high) return p.x >= x and p.y >= y and p.x < x + wide and p.y < y + high end

local function may_stay(p, w)
    local screen = w.monitor
    if not screen or not inside(p, screen.x, screen.y, extent(screen)) then return false end
    if w.fullscreen > 0 then return true end
    local on_it = inside(p, w.at.x, w.at.y, w.size.x, w.size.y)
    for _, o in ipairs(hl.get_windows()) do
        if o.address ~= w.address and not o.hidden and o.workspace and o.workspace.addressable_name == w.workspace.addressable_name
            and inside(p, o.at.x, o.at.y, o.size.x, o.size.y) and not (on_it and w.floating and not o.floating) then return false end
    end
    return true
end

-- A panel that is just closing still holds the keyboard: then Hyprland refuses the window, and it gets it a moment later.
local refused = {}
local function front(w, p, again)       -- p: where the pointer was before anything moved
    p = p or hl.get_cursor_pos()
    run(dsp.focus({ window = w }))
    refused[w.address] = not again and not w.active or nil
    if p and w.active and may_stay(p, w) then run(dsp.cursor.move({ x = p.x, y = p.y })) end
end

function mochi.landed(address)
    local w = window(address)
    if not w then return "gone" end
    show(w)
    if refused[address] then front(w, nil, true) end
    return "ok"
end

function mochi.front(address)
    local w = window(address)
    if not w then return "gone" end
    front(w)
    return "ok"
end

function mochi.hold(address)
    local w = window(address)
    if not w then return "gone" end
    tag(w, "+mochi-still")
    later(address, PATIENCE, show)          -- if nothing comes of it
    return "ok"
end

function mochi.unseen(address, ms)
    local w = window(address)
    if not w then return "gone" end
    if away(w) then veil(w, ms) end
    return "ok"
end

---------------------------------------------------------------- the note on the window
local read
local function note(w, home)
    local _, older = read(w)                -- something else brought it back: that note counts no more
    if older then tag(w, "-" .. older) end
    local parts = {}
    for key, value in pairs(home) do
        parts[#parts + 1] = key .. "=" .. tostring(value):gsub("[|=%%]", function (c) return ("%%%02x"):format(c:byte()) end)
    end
    table.sort(parts)
    tag(w, "+" .. HOME .. table.concat(parts, "|"))
end

read = function (w)
    for _, text in ipairs(w.tags or {}) do
        if text:sub(1, #HOME) == HOME then
            local home = {}
            for key, value in text:sub(#HOME + 1):gmatch("([^|=]+)=([^|]*)") do
                home[key] = value:gsub("%%(%x%x)", function (c) return string.char(tonumber(c, 16)) end)
            end
            for _, key in ipairs({ "x", "y", "w", "h", "wide", "high", "full" }) do home[key] = tonumber(home[key]) end
            return home, text
        end
    end
end

---------------------------------------------------------------- tiles
-- Hyprland's tiles are a tree: every new window halves an existing tile. Which one, and on which side, is up to the
-- focus and the pointer, and nobody can ask for the tree. So it is read from the boxes when a window goes, and the
-- window takes it along. With it Hyprland can be told where each one belongs, in whatever order they come back.
--   a tile { address }, or two halves { a, b, upright (a lies above b), ratio (as Hyprland counts: 1 is half) }
local function tiles(space)
    local found = {}
    for _, w in ipairs(hl.get_windows()) do
        if w.workspace and w.workspace.addressable_name == space and not w.floating and not w.hidden then
            found[#found + 1] = { address = w.address, box = box(w) }
        end
    end
    return found
end

local function names(list)
    local set = {}
    for _, t in ipairs(list) do set[t.address] = true end
    return set
end

local function leaves(node, set)
    set = set or {}
    if node.address then set[node.address] = true else leaves(node.b, leaves(node.a, set)) end
    return set
end

local function same(one, two)
    for k in pairs(one) do if not two[k] then return false end end
    for k in pairs(two) do if not one[k] then return false end end
    return true
end

-- Every tree that these boxes can be, the likeliest first. (Three columns can be two: which one was halved again?)
local function trees(list, x, y, r, b)
    if #list == 1 then return { { address = list[1].address } } end
    if not x then
        x, y, r, b = math.huge, math.huge, -math.huge, -math.huge
        for _, t in ipairs(list) do
            x, y, r, b = math.min(x, t.box.x), math.min(y, t.box.y), math.max(r, t.box.x + t.box.w), math.max(b, t.box.y + t.box.h)
        end
    end
    local cuts = {}
    for _, upright in ipairs({ false, true }) do
        local at, size = upright and "y" or "x", upright and "h" or "w"
        local low, high, reach = upright and y or x, upright and b or r, -math.huge
        table.sort(list, function (one, two) return one.box[at] < two.box[at] end)
        for i = 1, #list - 1 do
            reach = math.max(reach, list[i].box[at] + list[i].box[size])
            local following = list[i + 1].box[at]
            if reach <= following then
                local cut = (reach + following) / 2
                local c = { upright = upright, cut = cut, ratio = 2 * (cut - low) / (high - low), a = {}, b = {} }
                c.off = math.abs(c.ratio - 1) + (upright == (b - y > r - x) and 0 or .001)          -- the longer side is halved first
                if math.abs(c.ratio - 1) * (high - low) < 2 then c.ratio = 1 end                    -- rounding
                for j, t in ipairs(list) do table.insert(j <= i and c.a or c.b, t) end
                cuts[#cuts + 1] = c
            end
        end
    end
    table.sort(cuts, function (one, two) return one.off < two.off end)
    local found = {}
    for _, c in ipairs(cuts) do
        local as = c.upright and trees(c.a, x, y, r, c.cut) or not c.upright and trees(c.a, x, y, c.cut, b)
        local bs = c.upright and trees(c.b, x, c.cut, r, b) or not c.upright and trees(c.b, c.cut, y, r, b)
        for _, one in ipairs(as) do
            for _, two in ipairs(bs) do
                found[#found + 1] = { a = one, b = two, upright = c.upright, ratio = c.ratio }
                if #found > 40 then return found end
            end
        end
    end
    return found
end

-- Only these windows: a tile that is gone leaves its place to its other half, as Hyprland does it.
local function prune(node, keep)
    if not node or node.address then return node and keep[node.address] and node or nil end
    local a, b = prune(node.a, keep), prune(node.b, keep)
    if a and b then return { a = a, b = b, upright = node.upright, ratio = node.ratio } end
    return a or b
end

-- The two halves of which one is this window; the other one; whether the window is the first.
local function parent(node, address)
    if not node or node.address then return nil end
    if node.a.address == address then return node, node.b, true end
    if node.b.address == address then return node, node.a, false end
    local found, other, first = parent(node.a, address)
    if found then return found, other, first end
    return parent(node.b, address)
end

local function write(node)
    if node.address then return node.address end
    return ("(%s %s%.5f %s)"):format(write(node.a), node.upright and "v" or "h", node.ratio, write(node.b))
end

local function parse(text)
    local at = 1
    local function part()
        if text:sub(at, at) ~= "(" then
            local address = text:match("^0x%x+", at)
            at = at + #(address or "")
            return address and { address = address }
        end
        at = at + 1
        local a = part()
        local way, ratio, after = text:match("^ ([hv])([%d.]+) ()", at)
        if not a or not after then return nil end
        at = after
        local b = part()
        at = at + 1
        return b and { a = a, b = b, upright = way == "v", ratio = tonumber(ratio) }
    end
    return text and part()
end

-- Out of its tile, floating in the same place at the same size: nothing inside the window has to change.
local function lift(w, home)
    local was, address, before = box(w), w.address, tiles(home.space)
    run(dsp.window.float({ window = w, action = "on" }))
    local free = box(w)                             -- the size it has when a person lets it float
    home.free = ("%dx%d"):format(free.w, free.h)
    run(dsp.window.resize({ window = w, x = was.w, y = was.h }))
    run(dsp.window.move({ window = w, x = was.x, y = was.y }))

    local grown, now = {}, {}                       -- who took over its place says which tree it is
    for _, t in ipairs(tiles(home.space)) do now[t.address] = t.box end
    for _, t in ipairs(before) do
        local b = now[t.address]
        if b and (b.x ~= t.box.x or b.y ~= t.box.y or b.w ~= t.box.w or b.h ~= t.box.h) then grown[t.address] = true end
    end
    local here = names(before)
    local function fits(node)
        local _, other = parent(prune(node, here), address)
        return same(other and leaves(other) or {}, grown)
    end
    -- Some of this workspace may be minimised already: their tree is older and has them all.
    local waiting, best = {}, nil
    for _, o in ipairs(hl.get_windows()) do
        if away(o) then
            local h = read(o)
            if h and h.space == home.space then waiting[o.address] = h.tree and parse(h.tree) or nil end
        end
    end
    for _, older in pairs(waiting) do
        local all, whole = leaves(older), true
        for name in pairs(here) do whole = whole and all[name] end
        for name in pairs(all) do whole = whole and (waiting[name] or here[name]) end
        if whole and fits(older) and (not best or #write(older) > #write(best)) then best = older end
    end
    if not best then
        for _, node in ipairs(trees(before)) do
            if fits(node) then best = node; break end
        end
    end
    home.tree = best and write(best) or address
end

-- Back into the tiles. The window is on its workspace already, floating; `was` is its old box on this screen.
local function lower(w, home, was)
    local address, now, tree = w.address, tiles(home.space), parse(home.tree)
    local keep = names(now)
    keep[address] = true
    local known = tree and leaves(tree) or {}
    for name in pairs(keep) do if not known[name] then tree = nil end end           -- a window that it never saw
    local root = prune(tree, keep)
    local node, other, first = parent(root, address)

    local function go(who) run(dsp.focus({ window = "address:" .. who })) end
    local function say(message) run(dsp.layout(message)) end
    local function halve(anchor, upright, before)   -- the window gets this half of that tile
        go(anchor)
        say("preselect " .. (upright and (before and "u" or "d") or (before and "l" or "r")))
        local wide, high = (home.free or ""):match("^(%d+)x(%d+)$")
        if wide then run(dsp.window.resize({ window = w, x = tonumber(wide), y = tonumber(high) })) end
        run(dsp.window.float({ window = w, action = "off" }))
    end
    local function share(who, ratio) go(who); say(("splitratio %.5f exact"):format(ratio)) end

    if node and other.address then                  -- it shared a tile with one other window
        halve(other.address, node.upright, first)
        share(address, node.ratio)
        return
    end
    -- It was one half, several windows together were the other. A window can't be put beside several. It can be put
    -- beside one, and "movetoroot" then changes places with everything on the other side of the screen.
    if node and node == root and (other.a.address or other.b.address) then
        local leaf, ahead = other.a.address or other.b.address, other.a.address ~= nil
        halve(leaf, other.upright, not ahead)
        go(address); say("movetoroot")
        if first ~= ahead then say("swapsplit") end
        if node.upright ~= other.upright then say("togglesplit") end
        share(address, node.ratio)
        share(leaf, other.ratio)
        return
    end
    local leaf = node and (root.a == node and root.b.address or root.b == node and root.a.address)
    if leaf then                                    -- the same, in one half of the screen; the other half is one window
        halve(leaf, node.upright, not first)
        go(address); say("movetoroot")
        go(leaf); say("movetoroot"); say("swapsplit")
        share(address, node.ratio)
        return
    end
    -- Others came or went meanwhile: where it was, as nearly as possible.
    local cx, cy, anchor, best = was.x + was.w / 2, was.y + was.h / 2, nil, math.huge
    for _, t in ipairs(now) do
        local b = t.box
        local dx, dy = math.max(b.x - cx, 0, cx - b.x - b.w), math.max(b.y - cy, 0, cy - b.y - b.h)
        if dx * dx + dy * dy < best then anchor, best = t, dx * dx + dy * dy end
    end
    if anchor then
        local b = anchor.box
        local upright = b.h > b.w
        halve(anchor.address, upright, upright and cy < b.y + b.h / 2 or not upright and cx < b.x + b.w / 2)
    else
        run(dsp.window.float({ window = w, action = "off" }))
    end
end

---------------------------------------------------------------- away and back
function mochi.away(address, flying)
    local w = window(address)
    if not w then return "gone" end
    if away(w) then return "ok" end
    local screen = w.monitor
    if not w.workspace or not screen then return "gone" end
    local home = { space = w.workspace.addressable_name, screen = screen.name }
    home.wide, home.high = extent(screen)
    if flying then tag(w, "+mochi-still") end
    if w.pinned then
        home.pinned = 1
        run(dsp.window.pin({ window = w, action = "off" }))
    end
    if w.fullscreen > 0 then
        home.full = w.fullscreen
        fullscreen(w, home.full, "unset")
    end
    local b = box(w)
    home.x, home.y, home.w, home.h = b.x - screen.x, b.y - screen.y, b.w, b.h
    if not w.floating and not w.group then lift(w, home) end
    note(w, home)
    run(dsp.window.move({ window = w, workspace = HIDDEN, follow = false }))
    if home.full then fullscreen(w, home.full, "set") end       -- it stays as big as it is, and never notices
    if flying then later(address, 120, show) else show(w) end   -- there: as good as new
    return "ok"
end

function mochi.back(address, flying, ms)
    local w, pointer = window(address), hl.get_cursor_pos()
    if not w then return "gone" end
    if away(w) then
        local home, text = read(w)
        if not home then                            -- minimised by something else: to the workspace that is shown now
            local here = hl.get_active_workspace()
            home = { space = here and here.addressable_name or "1" }
        end
        if flying then veil(w, ms) end
        -- The screen follows the window. A workspace that is gone comes back on the screen it was on.
        local known = false
        for _, space in ipairs(hl.get_workspaces()) do known = known or space.addressable_name == home.space end
        if not known then
            for _, screen in ipairs(hl.get_monitors()) do
                if screen.name == home.screen then run(dsp.focus({ monitor = screen })) end
            end
        end
        run(dsp.focus({ workspace = home.space }))
        if w.fullscreen > 0 then fullscreen(w, w.fullscreen, "unset") end
        run(dsp.window.move({ window = w, workspace = home.space, follow = false }))
        local screen = w.monitor
        if home.x and screen then
            local b, wide, high = { x = home.x, y = home.y, w = home.w, h = home.h }, extent(screen)
            if wide ~= home.wide or high ~= home.high then      -- another screen, or another resolution: all of it in sight
                local r = screen.reserved
                b.w, b.h = math.min(b.w, wide - r.left - r.right), math.min(b.h, high - r.top - r.bottom)
                b.x = math.max(r.left, math.min(b.x, wide - r.right - b.w))
                b.y = math.max(r.top, math.min(b.y, high - r.bottom - b.h))
            end
            b.x, b.y = b.x + screen.x, b.y + screen.y
            if home.tree and w.floating then
                lower(w, home, b)
            elseif w.floating then
                run(dsp.window.resize({ window = w, x = b.w, y = b.h }))
                run(dsp.window.move({ window = w, x = b.x, y = b.y }))
            end
        end
        if home.full then fullscreen(w, home.full, "set") end
        if home.pinned then run(dsp.window.pin({ window = w, action = "on" })) end
        if text then tag(w, "-" .. text) end
    end
    front(w, pointer)
    if not flying then
        show(w)                                     -- if a picture was on its way: nobody waits for it any more
        if refused[address] then later(address, 250, function (it) mochi.landed(it.address) end) end
    end
    local b, screen = box(w), w.monitor
    if not screen then return "gone" end
    return ("%d %d %d %d %s"):format(b.x - screen.x, b.y - screen.y, b.w, b.h, screen.name)
end

---------------------------------------------------------------- Alt + Tab
-- The window before this one. A minimised one stays where it is while there is another to go to.
function mochi.last()
    local best, hidden
    for _, w in ipairs(hl.get_windows()) do
        local turn = w.focus_history_id
        if turn >= 0 and not w.active then
            if away(w) then
                if not hidden or turn < hidden.focus_history_id then hidden = w end
            elseif not best or turn < best.focus_history_id then
                best = w
            end
        end
    end
    if best then run(dsp.focus({ window = best })) elseif hidden then hl.exec_cmd("mochi-shell-ctl restore " .. hidden.address) end
end

---------------------------------------------------------------- when something else opens the hidden workspace
-- An app that gets the focus by force, or a command: the window comes back properly, and only that one.
hl.on("workspace.special_active", function (space, screen)
    if not space or space.addressable_name ~= HIDDEN then return end
    hl.timer(function ()
        local w = hl.get_active_window()
        if screen then screen:set_special_workspace(nil) end
        if w and away(w) then hl.exec_cmd("mochi-shell-ctl restore " .. w.address) end
    end, { timeout = 1, type = "oneshot" })
end)

---------------------------------------------------------------- programs that Settings opens
-- A tiled window is always behind a floating one. So a program that was opened from Settings, which floats, came up behind it, and
-- the click seemed to have done nothing. Settings asks for its next window to float as well, as big as Settings itself.
local front = hl.window_rule({ name = "mochi-in-front", enabled = false, float = true, center = true,
    size = "min(1140,monitor_w*0.9) min(712,monitor_h*0.8)",
    -- not what has a rule of its own in mochi.lua, and no question (Files asks for a password in a window without a title)
    match = { title = ".+", class = "negative:^(org.mochi.*|org.gnome.(Settings|Calculator)|xdg-desktop-portal-gtk|polkit-mate-authentication-agent-1)$" } })
local asked = 0
local function in_front(on)
    asked = asked + 1
    front:set_enabled(on)
    return asked
end

function mochi.in_front()
    local mine = in_front(true)
    hl.timer(function () if asked == mine then in_front(false) end end, { timeout = 20000, type = "oneshot" })
    return "ok"
end

---------------------------------------------------------------- a window that opens under a mouse at rest
-- Hyprland looks what is under the pointer while the new window is still growing, and then not before the mouse moves again. A
-- click without a movement (a tap on a touchpad) went to whatever had been there before. So it looks again when the window
-- has its size: in the usual time, and once more for slow movement.
hl.on("window.open", function (new)
    local address = new.address
    if new.title ~= "" then in_front(false) end             -- it was for one window, and here it is
    for _, ms in ipairs({ 350, 900 }) do                    -- not later(): that keeps one timer for each window, for its picture
        hl.timer(function ()
            local w, p = window(address), hl.get_cursor_pos()
            if w and p and inside(p, w.at.x, w.at.y, w.size.x, w.size.y) then run(dsp.cursor.move({ x = p.x, y = p.y })) end
        end, { timeout = ms, type = "oneshot" })
    end
end)

-- A changed setup is read while a picture flies: its timers are gone, so everything is shown now.
hl.on("config.reloaded", function ()
    for _, w in ipairs(hl.get_windows()) do
        for _, text in ipairs(w.tags or {}) do
            if text == "mochi-flying" or text == "mochi-still" then tag(w, "-" .. text) end
        end
    end
end)
