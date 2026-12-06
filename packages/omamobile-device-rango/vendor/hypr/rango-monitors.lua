-- Pixel 10 Pro Fold (rango):
-- DSI-1 (DSI0): cover google-rgeb 1080x2364, scale 2.4, normal
-- DSI-2 (DSI1): inner google-rgea 2152x2076, scale 2, transform = 3 (right-side-up)
local adaptive = os.getenv("OMAMOBILE_RANGO_REFRESH") == "adaptive"
-- Some images already source this file from their personal monitors.lua.
if adaptive and rango_refresh_idle then return end

local omarchy_monitor_scale = 2.4
hl.monitor({ output = "", mode = "preferred", position = "auto", scale = omarchy_monitor_scale })

local omarchy_gdk_scale = 2
hl.env("GDK_SCALE", tostring(omarchy_gdk_scale))

-- Unbind Omarchy laptop lid/clamshell handlers; rango handles dual panels here.
hl.unbind("switch:on:Lid Switch")
hl.unbind("switch:off:Lid Switch")
hl.unbind("switch:on:Apple SMC power/lid events")
hl.unbind("switch:off:Apple SMC power/lid events")

local active_panel = nil
-- A config reload replaces Lua globals. The shell's idle notification can
-- span that reload, so remember its last state for this compositor session.
local session = os.getenv("HYPRLAND_INSTANCE_SIGNATURE")
local fast = adaptive and session ~= nil and
  os.getenv("RANGO_REFRESH_ACTIVE_SESSION") == session
local function panel_mode()
  if not adaptive then return "preferred" end
  if fast then return "highrr" end
  return active_panel == "cover" and "1080x2364@60" or "2152x2076@60"
end

local function activate_cover()
  if active_panel == "cover" then
    return
  end
  active_panel = "cover"
  -- Strictly non-overlapping: disable old panel first so dc9x00 active_mask resets cleanly.
  hl.monitor({ output = "DSI-2", disabled = true })
  hl.monitor({ output = "DSI-1", mode = panel_mode(), position = "0x0", scale = 2.4, disabled = false })
  hl.device({ name = "stmicroelectronics-fst2-touchscreen", output = "DSI-2", transform = 0, enabled = false })
  hl.device({ name = "synaptics-touchcomm-touchscreen", output = "DSI-1", transform = 0, enabled = true })
end

local function activate_inner()
  if active_panel == "inner" then
    return
  end
  local switching = (active_panel ~= nil)
  active_panel = "inner"
  -- Strictly non-overlapping: disable old panel first so dc9x00 active_mask resets cleanly.
  hl.monitor({ output = "DSI-1", disabled = true })
  hl.monitor({ output = "DSI-2", mode = panel_mode(), position = "0x0", scale = 2, transform = 3, disabled = false })
  if switching then
    os.execute("omarchy-brightness-display on >/dev/null 2>&1 &")
  end
  hl.device({ name = "synaptics-touchcomm-touchscreen", output = "DSI-1", transform = 0, enabled = false })
  hl.device({ name = "stmicroelectronics-fst2-touchscreen", output = "DSI-2", transform = 0, enabled = true })
end

local function read_lid_state()
  local handle = io.popen("/usr/local/bin/rango-lid-state 2>/dev/null")
  if not handle then
    return "open"
  end
  local state = handle:read("*l")
  handle:close()
  if state == "closed" then
    return "closed"
  end
  return "open"
end

if read_lid_state() == "closed" then
  activate_cover()
else
  activate_inner()
end

if adaptive then
  -- Replace bindings from older per-user copies loaded before the device hook.
  hl.unbind("switch:on:gpio-keys")
  hl.unbind("switch:off:gpio-keys")
end
hl.bind("switch:on:gpio-keys", activate_cover, { locked = true })
hl.bind("switch:off:gpio-keys", activate_inner, { locked = true })

if adaptive then
  local generation = tostring(1 + (tonumber(os.getenv("RANGO_REFRESH_GENERATION")) or 0))
  hl.env("RANGO_REFRESH_GENERATION", generation)
  local pending = false
  local wake_timer

  local function apply_rate()
    if not pending or not active_panel or os.getenv("RANGO_REFRESH_GENERATION") ~= generation then return end
    local name = active_panel == "cover" and "DSI-1" or "DSI-2"
    local m = hl.get_monitor(name)
    if not m or not m.dpms_status then return end
    pending = false
    -- With only one advertised mode an idle edge cannot change the rate.
    if type(m.available_modes) == "table" and #m.available_modes == 1 then return end
    hl.monitor({ output = name, mode = panel_mode(), position = m.x .. "x" .. m.y,
                 scale = m.scale, transform = m.transform })
  end

  -- Called over this compositor's IPC by its Wayland idle client.
  function rango_refresh_idle(idle)
    fast = not idle
    hl.env("RANGO_REFRESH_ACTIVE_SESSION", fast and session or "")
    pending = true
    if wake_timer then wake_timer:set_enabled(false); wake_timer = nil end
    apply_rate()
    if fast and pending then
      -- Allow up to two seconds for DPMS-on. After that, layout events
      -- can complete the transition without polling a sleeping display.
      local retries = 8
      wake_timer = hl.timer(function()
        apply_rate()
        retries = retries - 1
        if not pending or retries == 0 or os.getenv("RANGO_REFRESH_GENERATION") ~= generation then
          wake_timer:set_enabled(false)
          wake_timer = nil
        end
      end, { timeout = 250, type = "repeat" })
    end
  end

  hl.on("monitor.added", apply_rate)
  hl.on("monitor.layout_changed", apply_rate)
  hl.on("hyprland.start", function()
    hl.exec_cmd("qs -n -p /usr/share/omamobile/hypr/rango-refresh.qml")
  end)
end
