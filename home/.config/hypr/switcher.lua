-- ALT+TAB: switch workspaces, the last used first. Hold ALT and press TAB again to go on, SHIFT
-- to go back, ESC to stay here. The workspace is switched to when ALT is let go.
--
-- All of that happens here, so a quick ALT+TAB is instant. waybar/scripts/switcher.py only draws
-- the previews, from the file below, and is started when it isn't running.

local FILE = os.getenv("XDG_RUNTIME_DIR") .. "/waybar-switcher"
local TICK, SHOW_AFTER = 20, 7 -- ms, and how many of those until the card appears

local spaces, at, ticks, timer = nil, 1, 0, nil

local function write(text)
    local file = io.open(FILE, "w")
    if file then
        file:write(text)
        file:close()
    end
end

local function helper_runs()
    local file = io.open(FILE .. ".pid")
    local pid = file and file:read("n")
    if file then file:close() end
    local comm = pid and io.open("/proc/" .. pid .. "/cmdline")
    local line = comm and comm:read("a") or ""
    if comm then comm:close() end
    return line:find("switcher.py", 1, true) ~= nil
end

local function clean(text) return (tostring(text or ""):gsub("%c", " ")) end

-- For each workspace a line about it and its screen, then one for each of its windows.
local function draw()
    local lines = { "show", tostring(at) }
    for _, space in ipairs(spaces) do
        local m = space.monitor
        lines[#lines + 1] = table.concat({ "workspace", clean(space.name), m.x, m.y, m.width, m.height }, "\t")
        for _, w in ipairs(space.windows) do
            lines[#lines + 1] = table.concat({ "window", w.stable_id, w.at.x, w.at.y, w.size.x, w.size.y,
                w.floating and 1 or 0, w.fullscreen and w.fullscreen > 0 and 1 or 0, clean(w.class), clean(w.title) }, "\t")
        end
    end
    write(table.concat(lines, "\n") .. "\n")
end

local function used(w) return w.focus_history_id < 0 and 9999 or w.focus_history_id end

-- The workspaces that have windows, each with its windows, both the last used first.
local function find_spaces()
    local found, by_id = {}, {}
    for _, w in ipairs(hl.get_windows()) do
        local space, m = w.workspace, w.monitor
        if w.mapped and not w.hidden and space and m and not space.special then
            if not by_id[space.id] then
                local turned = m.transform % 2 == 1
                local width, height = m.width / m.scale, m.height / m.scale
                by_id[space.id] = { id = space.id, name = space.name, windows = {}, monitor = {
                    x = m.x, y = m.y, width = turned and height or width, height = turned and width or height } }
                found[#found + 1] = by_id[space.id]
            end
            table.insert(by_id[space.id].windows, w)
        end
    end
    for _, space in ipairs(found) do
        table.sort(space.windows, function(a, b) return used(a) < used(b) end)
        space.used = used(space.windows[1])
    end
    table.sort(found, function(a, b) return a.used < b.used end)
    return found
end

local function finish(switch)
    timer:set_enabled(false)
    local target = spaces[at]
    spaces = nil
    if ticks >= SHOW_AFTER then write("hide\n") end
    if switch then
        hl.dispatch(hl.dsp.focus({ workspace = target.id > 0 and target.id or "name:" .. target.name }))
    end
end

local function tick()
    if not spaces then return end
    if not hl.is_key_down("Alt_L") and not hl.is_key_down("Alt_R") then
        finish(true)
        return
    end
    ticks = ticks + 1
    if ticks == SHOW_AFTER then
        draw()
        if not helper_runs() then hl.exec_cmd("~/.config/waybar/scripts/switcher.py") end
    end
end

local function step(by)
    if not spaces then
        local found, here = find_spaces(), hl.get_active_workspace()
        if #found == 0 then return end
        -- On an empty workspace, which isn't in the list, the first one is already another.
        local listed = here and found[1].id == here.id
        spaces, at, ticks = found, (listed or by < 0) and 1 or 0, 0
        if timer then timer:set_enabled(false) end
        timer = hl.timer(tick, { timeout = TICK, type = "repeat" })
    end
    at = (at - 1 + by) % #spaces + 1
    if ticks >= SHOW_AFTER then draw() end
end

hl.bind("ALT + Tab", function() step(1) end, { description = "Workspaces|Switch to the last workspace (hold ALT for previews)" })
hl.bind("ALT + SHIFT + Tab", function() step(-1) end, { description = "Workspaces|The same, backwards" })
hl.bind("ALT + Escape", function()
    if spaces then finish(false) end
end, { non_consuming = true, description = "Workspaces|Stop switching" })
