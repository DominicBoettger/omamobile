-- SPDX-License-Identifier: MIT
-- Only the public sink is a policy target. Keep the hardware and all
-- adjustable graph controls private, including on a failed graph load.
local raw, input, output = "Rango.Playback", "Rango.Bound", "Rango.Filter"
local public = "Rango.Speaker"
local feed = "Rango.Feed"
local private = { [feed]=true, [raw]=true, [input]=true, [output]=true }

local graph = [[{
    node.description = "Rango speaker processing"
    audio.rate = 48000
    audio.channels = 2
    audio.position = [ FL FR ]
    filter.graph = {
        nodes = [ { type=lv2 name=d plugin="urn:omamobile:rango:makeup" } ]
        inputs = [ "d:left" "d:right" ]
        outputs = [ "d:out_l" "d:out_r" ]
    }
    capture.props = {
        node.name = "Rango.Bound"
        media.class = Rango/Bound
        node.passive = true
        node.autoconnect = false
        adapter.auto-port-config = { mode = dsp position = preserve }
    }
    playback.props = {
        node.name = "Rango.Filter"
        media.class = Rango/Filter
        node.passive = true
        node.autoconnect = false
        adapter.auto-port-config = { mode = dsp position = preserve }
    }
}]]

-- As in WirePlumber's software-dsp policy, retain permissions for the
-- session manager, which owns both links. Revoke the private ports too.
clients = ObjectManager { Interest { type = "client" } }
nodes = ObjectManager { Interest { type = "node" } }
ports = ObjectManager { Interest { type = "port" } }
local ids, hidden, links = {}, {}, {}
local module, sink

local function deny(client, id)
  if not client.properties["wireplumber.daemon"] then
    client:update_permissions { [id] = "-" }
  end
end

local function hide(id)
  if not hidden[id] then
    hidden[id] = true
    for client in clients:iterate() do deny(client, id) end
  end
end

clients:connect("object-added", function (_, client)
  for id in pairs(hidden) do deny(client, id) end
end)

local function connect(from, to)
  if from and to and not links[to] then
    local link = Link("link-factory", {
      ["link.output.port"] = from, ["link.input.port"] = to,
      ["link.passive"] = true
    })
    links[to] = link
    link:activate(Feature.Proxy.BOUND)
  end
end

local function refresh()
  local p = {}
  for port in ports:iterate() do
    local name = ids[tonumber(port.properties["node.id"])]
    if name then
      local id = port["bound-id"]
      if private[name] then hide(id) end
      p[name .. ":" .. port.properties["port.name"]] = id
    end
  end
  for _, ch in ipairs({"FL", "FR"}) do
    local i, o = p[raw..":input_"..ch], p[output..":output_"..ch]
    if not (i and o and p[input..":input_"..ch]) then return end
    connect(o, i)
  end
  if not sink then
    -- A null sink terminates the latency path at its monitor. Forward
    -- the filter latency to applications through a passive loopback.
    sink = LocalModule("libpipewire-module-loopback", [[{
      audio.position = [ FL FR ]
      audio.rate = 48000
      audio.channels = 2
      capture.props = {
        node.name = Rango.Speaker
        node.description = "Rango Speakers"
        media.class = Audio/Sink
        priority.session = 1500
        node.autoconnect = false
      }
      playback.props = {
        node.name = Rango.Feed
        media.class = Rango/Feed
        node.passive = true
        node.autoconnect = false
        adapter.auto-port-config = { mode = dsp position = preserve }
      }
    }]], {})
  end
  for _, ch in ipairs({"FL", "FR"}) do
    connect(p[feed..":output_"..ch], p[input..":input_"..ch])
  end
end

nodes:connect("object-added", function (_, node)
  local name, id = node.properties["node.name"], node["bound-id"]
  if not private[name] and name ~= public then return end
  ids[id] = name
  if private[name] then hide(id) end
  if name == raw and not module then
    module = LocalModule("libpipewire-module-filter-chain", graph, {})
  end
  refresh()
end)
nodes:connect("object-removed", function (_, node)
  local id = node["bound-id"]
  local name = ids[id]
  ids[id], hidden[id] = nil, nil
  if private[name] then
    if sink then sink:unload() end
    links, sink = {}, nil
    if name == raw and module then module:unload(); module = nil end
  end
end)
ports:connect("object-added", refresh)
ports:connect("object-removed", function (_, port)
  hidden[port["bound-id"]], links[port["bound-id"]] = nil, nil
end)
clients:activate()
ports:activate()
nodes:activate()
