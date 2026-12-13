local ui = tern.ui
local workers = {}
local areas = { a = "", n = "north", s = "south", j = "j3", k = "j4" }
local layers = { f = "F.Cu", b = "B.Cu", ["1"] = "In1.Cu", ["2"] = "In2.Cu", ["3"] = "In3.Cu", ["4"] = "In4.Cu" }

-- Blocks have no close handler. EOF releases the worker, including on reload.
local function reap()
    local alive = {}
    for _, p in tern.pane.list() do alive[p.pane] = true end
    for pane, child in workers do
        if not alive[pane] then
            child:close_stdin()
            workers[pane] = nil
        end
    end
    if next(workers) then tern.timer(4000, reap) end
end

local function options(s)
    local list = tern.json.array()
    for _, key in { "4", "2", "1", "b", "3", "f" } do
        if s.enabled[key] then table.insert(list, layers[key]) end
    end
    if #list == 0 then table.insert(list, "Edge.Cuts") end
    return {area = s.area, layers = list, links = s.links}
end

tern.block.define("pcb", {
    init = function(cx, args)
        local path = args[1]
        local carrier = path:match("Minerva%-Carrier%.kicad_pcb$") ~= nil
        local s = {name = path:match("([^/]+)%.kicad_pcb$"), carrier = carrier,
            enabled = {f=true, b=true, ["3"]=carrier}, available={}, links=false, area="", busy=true}
        local out = tern.plugin.data .. "/" .. tostring(cx.pane) .. ".png"
        local argv = {"/usr/bin/python3", tern.plugin.dir .. "/view.py", path, "--worker", "--output", out,
            "--layers", table.concat(options(s).layers, ",")}
        if not next(workers) then tern.timer(4000, reap) end
        workers[cx.pane] = tern.process.spawn(argv, {
            cwd = cx.cwd,
            stdout = function(line)
                local frame = tern.json.decode(line)
                s.busy, s.err = false, frame.error
                if not frame.error then
                    s.available = frame.available
                    s.blob = cx:blob(tern.fs.read(out), "image/png")
                    s.caption = "Saved " .. frame.stamp .. "   /   " .. table.concat(frame.layers, " + ") .. "   /   Edge.Cuts"
                    if frame.links > 0 then s.caption ..= "   /   " .. frame.links .. " worklist links" end
                end
                cx:render()
            end,
            exit = function(r)
                workers[cx.pane] = nil
                s.err = "Viewer stopped: " .. r.stderr
                cx:render()
            end,
        })
        return s
    end,
    title = function(s) return s.name .. " · Routing" end,
    key = function(s, key, cx)
        local k = key.name
        if k == "q" then cx:exit(0); return end
        local worker = workers[cx.pane]
        if not worker then return false end
        if layers[k] and table.find(s.available, layers[k]) then
            s.enabled[k] = not s.enabled[k]
        elseif k == "l" and s.carrier then s.links = not s.links
        elseif areas[k] and s.carrier then s.area = areas[k]
        elseif k ~= "r" then return false end
        s.busy, s.err = true, nil
        worker:write(tern.json.encode(options(s)) .. "\n")
    end,
    view = function(s, cx)
        local rows = {ui.text({ui.span(s.name .. "   ", "accent"), ui.span(s.caption or "")})}
        if s.blob then
            table.insert(rows, ui.node("image", {blob=s.blob, alt=s.name, max={h=math.max(6,cx.rows-9) .. "lines"}}))
        end
        if s.err then table.insert(rows, ui.text({ui.span(s.err, "error")}))
        elseif s.busy then table.insert(rows, ui.text({ui.span("Rendering…", "muted")})) end
        local keys = {ui.span("Layers   ", "muted")}
        for _, k in {"f", "b", "1", "2", "3", "4"} do
            if table.find(s.available, layers[k]) then
                table.insert(keys, ui.span("[" .. k .. "] " .. layers[k] .. "    ", s.enabled[k] and "accent" or "muted"))
            end
        end
        local dock = {ui.text(keys)}
        if s.carrier then
            table.insert(dock, ui.text({ui.span("[a] All   [n/s] CM5 north/south   [j/k] M.2 J3/J4   "),
                ui.span("[l] Worklist   ", s.links and "accent" or "muted"), ui.span(s.area, "accent")}))
        end
        table.insert(dock, ui.text({ui.span("Click image to zoom   ·   [r] Refresh   [q] Close", "muted")}))
        return {main=ui.col(rows), dock=ui.col(dock)}
    end,
})
