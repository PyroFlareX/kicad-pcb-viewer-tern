<div align="center">

# KiCad PCB Viewer for Tern

**Watch the copper change as you route.**

Linux · KiCad 10 · Native Tern block

[Install](#install) · [Controls](#controls) · [PNG export](#png-export) · [Minerva shortcuts](#minerva-shortcuts)

![STM32F4 reference board rendered with red front and blue back copper](assets/routing.webp)

*Rendered from Philip Salmony’s [STM32F4 Reference PCB](https://github.com/pms67/STM32F4-Reference-PCB/blob/e0d1d8de53d43a6b82d834afdee54867cc44e89b/STM32F4_REV2.kicad_pcb) · [MIT notice for the example board](assets/board-license.txt).*

</div>

Keep your routing script, agent or build log on one side of Tern and the saved PCB on the other. The viewer reads `.kicad_pcb` files without opening the editor, capturing your desktop or running a browser.

## Install

You need Tern with plugin support, the [KiCad 10 Flatpak](https://flathub.org/apps/org.kicad.KiCad), and system Python 3 with PyGObject and the GdkPixbuf SVG loader. On Debian or Ubuntu, install the Python and image dependencies with:

```sh
sudo apt install python3-gi gir1.2-gdkpixbuf-2.0 librsvg2-common
```

```sh
git clone https://github.com/PyroFlareX/kicad-pcb-viewer-tern.git
cd kicad-pcb-viewer-tern
tern plugin link "$PWD"
tern plugin list
```

Look for `kicad` marked `ready`. In Tern's **Files** pane, open the menu for a `.kicad_pcb` file and choose **Open with PCB routing**. Focus the new pane to use the keyboard controls. No Minerva checkout is required.

## Controls

| Key | Action |
| :--- | :--- |
| `f` / `b` | Toggle front (red) and back (blue) copper |
| `1` `2` `3` `4` | Toggle available inner layers (violet, orange, green, pink) |
| Click the board | Open Tern's image zoom viewer |
| `r` | Request a fresh export |
| `q` | Stop watching and exit the block |

The white `Edge.Cuts` outline stays visible. Turn off all copper layers to inspect just the outline.

## PNG export

Run [view.py](view.py) directly for a snapshot without Tern. Use a host directory visible to Flatpak, not `/tmp`.

```sh
board="$HOME/boards/controller.kicad_pcb"
./view.py "$board" --layers B.Cu,F.Cu --output "$HOME/board.png"
```

Layers are drawn in the order listed. For a detail view, append `--area 118,99,29,14`: **x, y, width, height** in millimetres, measured from KiCad's page origin. The longest dimension is 1800 pixels, so a smaller crop resolves finer traces.

## Minerva shortcuts

If the optional Minerva boards are present under `~/Projects/Project-Minerva/Minerva-Hardware`, the palette adds **Watch Minerva Carrier routing** and **Watch Minerva Face routing** for the boards found at plugin load. These commands split the focused pane to the right.

| Carrier key | Region or overlay |
| :--- | :--- |
| `n` / `s` | CM5 north / south connector rows |
| `j` / `k` | M.2 sockets J3 / J4 |
| `a` | Return to the whole board |
| `l` | Toggle dashed yellow worklist links and endpoint rings |

The overlay reads coordinate pairs from `docs/open-links.md` beside the board. It reflects the **last generated report**, not a live ratsnest. Completed routes remain highlighted until the report changes. The count includes links outside the crop and excludes zone joins.

## Tests

Run `/usr/bin/python3 -m unittest discover -s tests` with the image dependencies installed. The tests use temporary inputs and do not require a running Tern session or any project files.

## How refresh works

[The block](host.luau) starts one Python worker per pane. Every four seconds the worker checks file metadata. A change must settle for 450 ms before KiCad exports the selected SVG layers. The worker composites them into a PNG, then hands the completed image to Tern. Unchanged files trigger no export.

This is a visual monitor, not a fabrication plot or a DRC check. It shows saved edits only, does not refill zones, and dims polygon fills to keep traces visible. The renderer targets KiCad 10 SVG conventions, up to four inner layers and line-based board outlines. For outlines that do not auto-fit, use an explicit `--area` in the CLI.

**Troubleshooting:** If the plugin loads but a board does not, run the PNG command above with the same board to see the exporter error. After changing the plugin, run `tern plugin reload kicad`. To remove it, close the panes and run `tern plugin unlink kicad`.
