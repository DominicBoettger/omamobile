-- SPDX-License-Identifier: MIT
local function run(icd, native_120, lid, cover, inner, session)
  local monitors, bindings = {}, {}
  local profile = { RANGO_PVR_CACHED_UPLOAD_ICD = icd, OMAMOBILE_RANGO_NATIVE_120 = native_120,
    RANGO_PVR_SESSION = session }
  local env = {
    tostring = tostring,
    os = {
      getenv = function(name) return profile[name] end,
      execute = function() end,
    },
    io = {
      popen = function()
        return { read = function() return lid end, close = function() end }
      end,
    },
    hl = {
      monitor = function(rule) monitors[#monitors + 1] = rule end,
      unbind = function() end,
      bind = function(event, handler, options)
        assert(options.locked == true)
        bindings[event] = handler
      end,
      env = function() end,
      device = function() end,
    },
  }
  assert(loadfile("vendor/hypr/rango-monitors.lua", "t", env))()
  assert(monitors[1].output == "" and monitors[1].mode == "preferred")
  local function panel(old, name, mode, scale, transform)
    assert(#monitors == 2 or #monitors == 3)
    local disabled, enabled = monitors[#monitors - 1], monitors[#monitors]
    assert(disabled.output == old and disabled.disabled == true)
    assert(enabled.output == name and enabled.disabled == false and enabled.mode == mode)
    assert(enabled.scale == scale and enabled.transform == transform and enabled.position == "0x0")
  end
  if lid == "open" then
    panel("DSI-1", "DSI-2", inner, 2, 3)
    monitors = {}
    bindings["switch:on:gpio-keys"]()
    panel("DSI-2", "DSI-1", cover, 2.4)
  else
    panel("DSI-2", "DSI-1", cover, 2.4)
  end
  monitors = {}
  bindings["switch:off:gpio-keys"]()
  panel("DSI-1", "DSI-2", inner, 2, 3)
end

local signed_icd = "/usr/lib/omamobile/rango-powervr-session/lib/libvulkan_powervr_mesa.so"
run(signed_icd, nil, "open", "1080x2364@120", "2152x2076@120")
run(signed_icd, nil, "closed", "1080x2364@120", "2152x2076@120")
run(signed_icd, "0", "open", "preferred", "preferred")
run(nil, nil, "open", "preferred", "preferred")
run("/other/libvulkan.so", nil, "open", "preferred", "preferred")
-- The session marker of run-unlayered --on (session 0.1.0-6 and later)
run(nil, nil, "open", "1080x2364@120", "2152x2076@120", "1")
run(nil, nil, "closed", "1080x2364@120", "2152x2076@120", "1")
run(nil, "0", "open", "preferred", "preferred", "1")
run(nil, nil, "open", "preferred", "preferred", "0")
run(nil, nil, "open", "preferred", "preferred", "")
print("ok - native modes for the session marker or the pinned profile, existing fold order and software fallback")
