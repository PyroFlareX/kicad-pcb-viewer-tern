local function register(id, name)
    local root = tern.getenv("HOME") .. "/Projects/Project-Minerva/Minerva-Hardware/"
    local board = root .. "Minerva-" .. name .. ".kicad_pcb"
    if not tern.fs.exists(board) then return end
    tern.command({
        id = id,
        title = "Watch Minerva " .. name .. " routing",
        run = function(cx)
            local target = cx.session:focused()
            cx.layout:split(target, "right", {
                block = "kicad.pcb", args = {board},
            })
            cx.layout:focus(target)
        end,
    })
end
register("carrier", "Carrier")
register("face", "Face")
