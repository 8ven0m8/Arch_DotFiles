-- Applies the choices made in the bar's display tray (waybar/scripts/displays.py), which writes
-- them to displays-data.lua. Screens it doesn't know keep the rules in hyprland.lua.
-- The laptop screen is only turned off while another screen is on, and comes back when that one
-- is unplugged.

local ok, saved = pcall(dofile, os.getenv("HOME") .. "/.config/hypr/displays-data.lua")
if not ok or type(saved) ~= "table" then return end

local function is_laptop(name) return name:sub(1, 3) == "eDP" end

-- Every field is always given, because Hyprland keeps the old value of a missing one.
local function rule(name, s, x, y, mirror, disabled)
    hl.monitor({
        output = name, mode = s.mode, scale = s.scale, transform = s.transform,
        position = x .. "x" .. y, mirror = mirror or "", disabled = disabled or false,
        cm = s.hdr and "hdr" or "auto", bitdepth = s.hdr and 10 or 8,
        sdr_max_luminance = s.hdr and s.nits or 80,  -- how bright normal content is in HDR
    })
end

local function size(s)  -- as laid out on the desktop
    local w, h = math.floor(s.w / s.scale + 0.5), math.floor(s.h / s.scale + 0.5)
    if s.transform % 2 == 1 then return h, w end
    return w, h
end

local function others_on(gone)
    for _, m in ipairs(hl.get_monitors({ all = true })) do
        if m.enabled and m.name ~= gone and not is_laptop(m.name) and m.name ~= "FALLBACK" then
            return true
        end
    end
    return false
end

local function apply(gone)
    local laptop, laptop_name, screens = nil, nil, {}
    for _, m in ipairs(hl.get_monitors({ all = true })) do
        local s = saved.screens[m.description ~= "" and m.description or m.name]
        if s and m.name ~= gone then
            if is_laptop(m.name) then
                laptop, laptop_name = s, m.name
            else
                screens[#screens + 1] = { name = m.name, s = s }
            end
        end
    end
    table.sort(screens, function(a, b) return a.name < b.name end)

    -- Place the others around the laptop screen, then shift everything to start at 0, 0.
    local want_off = saved.layout == "external"
    local W, H = 0, 0
    if laptop and not want_off then W, H = size(laptop) end
    local used = { left = 0, right = 0, above = 0, below = 0 }
    local min_x, min_y = 0, 0
    for _, o in ipairs(screens) do
        local w, h = size(o.s)
        local p = o.s.place
        o.off = saved.layout == "laptop" or not o.s.on
        if not o.off then
            if p == "left" then o.x, o.y = -used.left - w, 0
            elseif p == "above" then o.x, o.y = math.floor((W - w) / 2), -used.above - h
            elseif p == "below" then o.x, o.y = math.floor((W - w) / 2), H + used.below
            else p = "right"; o.x, o.y = W + used.right, 0 end
            used[p] = used[p] + ((p == "left" or p == "right") and w or h)
            if saved.layout ~= "mirror" then
                min_x, min_y = math.min(min_x, o.x), math.min(min_y, o.y)
            end
        end
    end

    if laptop and not want_off then rule(laptop_name, laptop, -min_x, -min_y) end
    for _, o in ipairs(screens) do
        -- Without a laptop screen there is nothing to fall back on, so never turn the rest off.
        if o.off and laptop then
            rule(o.name, o.s, 0, 0, nil, true)
        elseif saved.layout == "mirror" and laptop then
            rule(o.name, o.s, 0, 0, laptop_name)
        else
            rule(o.name, o.s, (o.x or 0) - min_x, (o.y or 0) - min_y)
        end
    end
    if laptop and want_off then rule(laptop_name, laptop, 0, 0, nil, others_on(gone)) end
end

apply()
hl.on("monitor.added", function() apply() end)
hl.on("monitor.removed", function(m)
    apply(m and m.name)
    hl.timer(function() apply() end, { timeout = 700, type = "oneshot" })  -- once it has settled
end)
function displays_reload()  -- called by displays.py
    local fine, new = pcall(dofile, os.getenv("HOME") .. "/.config/hypr/displays-data.lua")
    if fine and type(new) == "table" then saved = new; apply() end
end
