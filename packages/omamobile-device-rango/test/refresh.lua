-- SPDX-License-Identifier: MIT
-- Load the installed device hook in two simulated compositor config lifetimes.
local dir = assert(arg[1])
local env = { HYPRLAND_INSTANCE_SIGNATURE = "session1" }
local lid = "open"
local output = { x = 0, y = 0, scale = 2, transform = 3,
                 dpms_status = true, available_modes = { "60", "120" } }

local function config()
  local s = { calls = {}, callbacks = {}, bindings = {}, timers = {} }
  local function record(args) table.insert(s.calls, args) end
  local hl = {
    config = function() end, monitor = record, device = function() end,
    unbind = function(name) s.bindings[name] = nil end,
    bind = function(name, cb) s.bindings[name] = cb end,
    on = function(name, cb) s.callbacks[name] = cb end,
    get_monitor = function() return output end, -- even returns disabled outputs
    env = function(key, value) env[key] = value end,
    exec_cmd = function(cmd) s.command = cmd end,
    timer = function(callback, options)
      assert(options.timeout == 250 and options.type == "repeat")
      local timer = { callback = callback, enabled = true,
                      set_enabled = function(self, on) self.enabled = on end }
      table.insert(s.timers, timer)
      return timer
    end,
  }
  local lua = setmetatable({ hl = hl, os = { getenv = function(k) return env[k] end,
      execute = function() end }, io = { popen = function()
        return { read = function() return lid end, close = function() end }
      end } }, { __index = _G })
  lua.dofile = function(path)
    assert(path == "/usr/share/omamobile/hypr/rango-monitors.lua")
    assert(loadfile(dir .. "/rango-monitors.lua", "t", lua))()
  end
  assert(loadfile(dir .. "/device.lua", "t", lua))()
  s.lua = lua
  return s
end

local function last(s, name, mode)
  local call = s.calls[#s.calls]
  assert(call.output == name and call.mode == mode)
end
local off = config()
assert(#off.calls == 0 and not off.lua.rango_refresh_idle)
off.lua.dofile("/usr/share/omamobile/hypr/rango-monitors.lua")
last(off, "DSI-2", "preferred")
assert(not off.callbacks["hyprland.start"])

env.OMAMOBILE_RANGO_REFRESH = "adaptive"
local s = config()
last(s, "DSI-2", "2152x2076@60")
assert(s.calls[2].output == "DSI-1" and s.calls[2].disabled)
s.callbacks["hyprland.start"]()
assert(s.command:match("rango%-refresh%.qml$"))
s.lua.dofile("/usr/share/omamobile/hypr/rango-monitors.lua")
assert(#s.calls == 3)
s.lua.rango_refresh_idle(false)
last(s, "DSI-2", "highrr")
assert(s.calls[4].scale == 2 and s.calls[4].transform == 3)
s.lua.rango_refresh_idle(true)
last(s, "DSI-2", "2152x2076@60")
output.dpms_status = false
s.lua.rango_refresh_idle(false)
assert(#s.calls == 5 and s.timers[1].enabled)
output.dpms_status = true
s.timers[1].callback()
last(s, "DSI-2", "highrr")
assert(not s.timers[1].enabled)
output.dpms_status = false
s.lua.rango_refresh_idle(false)
local stale = s.timers[2]
lid = "closed"
local reloaded = config()
last(reloaded, "DSI-1", "highrr")
output.dpms_status = true
stale.callback()
s.callbacks["monitor.layout_changed"]()
assert(#s.calls == 6 and not stale.enabled)

output.dpms_status = false
reloaded.lua.rango_refresh_idle(false)
for _ = 1, 8 do reloaded.timers[1].callback() end
assert(#reloaded.calls == 3 and not reloaded.timers[1].enabled)
output.dpms_status = true
output.scale, output.transform = 2.4, 0
reloaded.callbacks["monitor.layout_changed"]()
last(reloaded, "DSI-1", "highrr")
reloaded.lua.rango_refresh_idle(true)
last(reloaded, "DSI-1", "1080x2364@60")
output.available_modes = { "60" }
local count = #reloaded.calls
reloaded.lua.rango_refresh_idle(false)
assert(#reloaded.calls == count)
reloaded.bindings["switch:off:gpio-keys"]()
assert(reloaded.calls[count + 1].output == "DSI-1" and reloaded.calls[count + 1].disabled)
last(reloaded, "DSI-2", "highrr")
env.HYPRLAND_INSTANCE_SIGNATURE = "session2"
last(config(), "DSI-1", "1080x2364@60")
print("ok - Rango refresh, fold, wake, single mode, and reload")
