-- SPDX-License-Identifier: MIT
tapnodes = ObjectManager { Interest { type = "node" } }
tapports = ObjectManager { Interest { type = "port" } }
local ids, taps = {}, {}
local function wire()
 local p = {}
 for port in tapports:iterate() do
   local name = ids[tonumber(port.properties["node.id"])]
   if name then p[name..":"..port.properties["port.name"]] = port["bound-id"] end
 end
 for _,ch in ipairs({"FL","FR"}) do
   local o,i = p["Rango.Playback:monitor_"..ch],p["Tap:input_"..ch]
   if o and i and not taps[i] then
     taps[i] = Link("link-factory",{["link.output.port"]=o,["link.input.port"]=i})
     taps[i]:activate(Feature.Proxy.BOUND)
   end
 end
end
tapnodes:connect("object-added",function (_,n) ids[n["bound-id"]]=n.properties["node.name"];wire() end)
tapports:connect("object-added",wire)
tapports:connect("object-removed", function (_,p) taps[p["bound-id"]] = nil end)
tapports:activate()
tapnodes:activate()
