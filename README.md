<h1 align="center">QOL-KiCAD</h1>

<p align="center">
  <b>Sketch board outlines in KiCad the way you sketch in Fusion 360.</b><br>
  Draw, dimension, fillet and import DXF in a CAD-style sketch window, then drop the result on the board as a group you can reopen and edit.<br>
  Plus an optional patched KiCad with a drag-to-rotate handle and routing at any angle.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/KiCad-9%20%7C%2010-314cb0" alt="KiCad 9 and 10">
  <img src="https://img.shields.io/badge/macOS%20%C2%B7%20Windows%20%C2%B7%20Linux-555" alt="macOS, Windows, Linux">
  <img src="https://img.shields.io/badge/install-Plugin%20and%20Content%20Manager-f07c14" alt="Installs through the Plugin and Content Manager">
</p>

<p align="center">
  <img src="docs/sketch-window.png" width="900" alt="The Sketch window with an enclosure outline, mounting holes, a slot and construction lines">
</p>

## What you get

- **A sketch window for outlines.** Lines, arcs, circles, rectangles, polygons, slots and patterns, with typed sizes such as `25<30` or `40,20`.
- **Snaps that guess what you mean.** Ends, midpoints, centres, tangent, perpendicular, horizontal and vertical, each shown by a symbol at the cursor.
- **Fillet and chamfer between any two edges.** Lines, arcs and circles: click the corner or the two edges.
- **Construction lines.** Orange dashed guides to snap to, never put on the board.
- **DXF import.** Gaps are joined, duplicates removed and runs of short segments turned back into arcs.
- **Editable groups.** Finish puts the sketch on the board as one group; click it later and press **Edit sketch** to change it in place.
- **Your CAD keys.** Shortcut layouts for Fusion, SolidWorks and Onshape.
- **One-click outline fixes** in the PCB editor's toolbar: trim overhangs, close and clean, fillet all corners.

<p align="center">
  <img src="docs/pcb-editor.png" width="900" alt="A sketch group selected in the PCB editor with the floating Edit sketch button next to it">
  <br><sub>A sketch group on the board. Click it once and the Edit sketch button appears next to the pointer.</sub>
</p>

QOL-KiCAD has two parts, and you can use the first without the second:

| | What it is | What it adds |
|---|---|---|
| **Plugin** | A normal KiCad plugin, installed from a zip | The Sketch window and the outline tools above |
| **Patched KiCad** (optional) | KiCad 10.0.8 built with the five patches in [`kicad-patches/`](kicad-patches/README.md) | A rotate handle, angled routing, and joined edges that follow while you drag |

## Contents

- [Install](#install)
- [PCB editor tools](#pcb-editor-tools)
- [Sketch](#sketch)
- [Patched KiCad](#patched-kicad)
- [Development](#development)

## Install

The plugin needs KiCad 9 or newer with the IPC API enabled (Preferences > Plugins > Enable KiCad API). Sketch needs KiCad 10. Developed and tested on KiCad 10.

1. Download `qol-kicad-<version>.zip` from the [latest release](https://github.com/KavEn06/QOL-KiCAD/releases/latest). Do not unzip it.
2. In KiCad's main window open **Plugin and Content Manager**, press **Install from File...** and pick the zip.
3. Say yes when KiCad asks to enable the KiCad API (or tick Preferences > Plugins > Enable KiCad API), then open the PCB editor.

The first time, KiCad sets up a Python environment for the plugin. This needs an internet connection and takes about a minute; the buttons appear in the PCB editor's toolbar when it is done.

To update, install the newer zip the same way. To remove it, use Uninstall in the Plugin and Content Manager.

## PCB editor tools

All buttons appear in the PCB editor's top toolbar and work on Edge.Cuts lines, arcs, circles and rectangles. Each one is a single undo step.

| | Button | What it does |
|---|---|---|
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch_dark_48.png"><img src="icons/sketch_48.png" width="24" alt=""></picture> | **Sketch** | Opens a sketch window to draw or import edges and puts them on the board as a group. See below. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/trim_dark_48.png"><img src="icons/trim_48.png" width="24" alt=""></picture> | **Trim overhangs** | Cuts the selected edges where other edges cross them and removes the overhanging ends. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/clean_dark_48.png"><img src="icons/clean_48.png" width="24" alt=""></picture> | **Close & clean outline** | Joins ends that nearly touch, removes duplicates and zero-length shapes, merges straight runs, and reports any remaining gaps. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/fillet_dark_48.png"><img src="icons/fillet_48.png" width="24" alt=""></picture> | **Fillet all corners** | Rounds every line-to-line corner of the outline (or the selection) with one radius. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/generate_dark_48.png"><img src="icons/generate_48.png" width="24" alt=""></picture> | **Add outline shape** | Adds a rounded rectangle or a slot (placed with the mouse), or a tab / notch on the selected edge. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/import_dxf_dark_48.png"><img src="icons/import_dxf_48.png" width="24" alt=""></picture> | **Import DXF as outline** | Reads a DXF onto Edge.Cuts and cleans it up: joins gaps, removes duplicates, turns runs of short segments back into arcs. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/live_follow_dark_48.png"><img src="icons/live_follow_48.png" width="24" alt=""></picture> | **Live follow (toggle)** | While on, edges joined to an edge or corner you move are re-attached when you release the mouse. |

Live follow reacts after the move, not during the drag: KiCad's plugin API has no access to the mouse. Undoing its step leaves the edges detached. The [patched KiCad](#patched-kicad) follows live during the drag.

## Sketch

Sketch opens a separate drawing window. The board outline is shown as a dashed grey reference that you can snap to. The green check mark (**Finish sketch**) puts the sketch on the board as a group named `QOL sketch: <name>`, on the layer chosen in the window (Edge.Cuts by default).

To edit a group later, select it in the PCB editor and press Sketch. Its lines, arcs and circles open at their board position, and the green check mark (**Update group**) replaces them in place. Any group of lines, arcs and circles can be opened this way, also one made by hand. Other members of the group (text, footprints, tracks) are left alone.

### Tools

| | Tool | Use |
|---|---|---|
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/select_dark.png"><img src="icons/sketch/select.png" width="24" alt=""></picture> | **Select** | Click or drag a box to select. Drag an edge or a corner to move it; joined edges follow. Delete removes the selection. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/line_dark.png"><img src="icons/sketch/line.png" width="24" alt=""></picture> | **Line** | Click points; click the first point to close. Type `25`, `25<30` (length<angle) or `10,-5` (dx,dy) and press Enter. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/arc_dark.png"><img src="icons/sketch/arc.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/tangent_dark.png"><img src="icons/sketch/tangent.png" width="24" alt=""></picture> | **Arc, Tangent arc** | Start, end, then a point on the arc. A tangent arc starts at the end of an existing edge. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/circle_dark.png"><img src="icons/sketch/circle.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/rect_dark.png"><img src="icons/sketch/rect.png" width="24" alt=""></picture> | **Circle, Rectangle** | Two clicks, or type the radius / `width,height`. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/trim_dark.png"><img src="icons/sketch/trim.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/extend_dark.png"><img src="icons/sketch/extend.png" width="24" alt=""></picture> | **Trim, Extend** | Click the piece to remove, or the end to lengthen to the next edge. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/fillet_dark.png"><img src="icons/sketch/fillet.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/chamfer_dark.png"><img src="icons/sketch/chamfer.png" width="24" alt=""></picture> | **Fillet, Chamfer** | Type the size in the Value box, then click the two lines of the corner, one after the other. A preview shows before the second click. Lines that do not touch yet are lengthened to meet; on lines that cross, the side you click is kept. Clicking the corner point itself also works. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/offset_dark.png"><img src="icons/sketch/offset.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/mirror_dark.png"><img src="icons/sketch/mirror.png" width="24" alt=""></picture> | **Offset, Mirror** | Select edges first. Offset: type the distance and click the side. Mirror: click two points of the mirror line. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/dimension_dark.png"><img src="icons/sketch/dimension.png" width="24" alt=""></picture> | **Dimension** | Click a line or arc and type its new length or radius. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/midline_dark.png"><img src="icons/sketch/midline.png" width="24" alt=""></picture> | **Midpoint line** | Click the middle, then one end. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/rect3_dark.png"><img src="icons/sketch/rect3.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/rectc_dark.png"><img src="icons/sketch/rectc.png" width="24" alt=""></picture> | **Rectangle: 3-point, centre** | Two corners of one side then the opposite side; or the centre then a corner. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/circle2_dark.png"><img src="icons/sketch/circle2.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/circle3_dark.png"><img src="icons/sketch/circle3.png" width="24" alt=""></picture> | **Circle: 2-point, 3-point** | The two ends of a diameter; or three points on the circle. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/arcc_dark.png"><img src="icons/sketch/arcc.png" width="24" alt=""></picture> | **Centre point arc** | Centre, start, then where it ends. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/polygon_dark.png"><img src="icons/sketch/polygon.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/polygon_in_dark.png"><img src="icons/sketch/polygon_in.png" width="24" alt=""></picture> | **Polygon: circumscribed, inscribed** | Type the number of sides, click the centre, then the middle of a side or a corner. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/slot_dark.png"><img src="icons/sketch/slot.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/slot_overall_dark.png"><img src="icons/sketch/slot_overall.png" width="24" alt=""></picture> | **Slot: centre to centre, overall** | The two centres (or the two far ends), then a point on the edge. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/ellipse_dark.png"><img src="icons/sketch/ellipse.png" width="24" alt=""></picture> | **Ellipse** | Centre, end of one axis, a point for the other. Drawn as short straight pieces, since a sketch only holds lines and circular arcs. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/pattern_circular_dark.png"><img src="icons/sketch/pattern_circular.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/pattern_rect_dark.png"><img src="icons/sketch/pattern_rect.png" width="24" alt=""></picture> | **Circular, Rectangular pattern** | Select edges first. Type the number of copies, then click the centre, or two points one step apart. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/break_dark.png"><img src="icons/sketch/break.png" width="24" alt=""></picture> | **Break** | Click an edge to split it where others cross it, or at the click. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/move_dark.png"><img src="icons/sketch/move.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/copy_dark.png"><img src="icons/sketch/copy.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/rotate_dark.png"><img src="icons/sketch/rotate.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/scale_dark.png"><img src="icons/sketch/scale.png" width="24" alt=""></picture> | **Move, Copy, Rotate, Scale** | Select edges first. Move/Copy: click a point and where it goes. Rotate/Scale: type the angle or factor, then click the centre. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/horizontal_dark.png"><img src="icons/sketch/horizontal.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/parallel_dark.png"><img src="icons/sketch/parallel.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/perpendicular_dark.png"><img src="icons/sketch/perpendicular.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/equal_dark.png"><img src="icons/sketch/equal.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/collinear_dark.png"><img src="icons/sketch/collinear.png" width="24" alt=""></picture> <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/concentric_dark.png"><img src="icons/sketch/concentric.png" width="24" alt=""></picture> | **Horizontal/Vertical, Parallel, Perpendicular, Equal, Collinear, Concentric** | Click the edge to match, then the edge to change. Applied once, not remembered. |
| <picture><source media="(prefers-color-scheme: dark)" srcset="icons/sketch/measure_dark.png"><img src="icons/sketch/measure.png" width="24" alt=""></picture> | **Measure** | Click two points to read the distance. |

### Editing a group later

To change a sketch later, click the group once in the PCB editor. A small **Edit sketch** button appears next to the pointer; press it, or press the Sketch toolbar button as before. The floating button comes from a background helper that starts the first time any QOL-KiCAD toolbar button is used after KiCad starts, and stops with KiCad.

### Fillet and chamfer

Fillet and chamfer work between any two edges: lines, arcs and circles. Click the corner, or click the two edges. A chamfer distance on an arc is measured along the arc. A full circle is left whole by a fillet and cannot be chamfered. Splines and ellipses from a DXF arrive as many short straight pieces, so a fillet there rounds the joint between two of those pieces.

### The window

The tools are icons in the toolbar along the top, in named segments (Select, Create, Modify, Constraints, Inspect, Insert, View), drawn in the PCB editor's icon style. A button with a mark in its corner holds several tools (for example the three rectangles): it shows the last one used, and a long press or right click lists the others. Hover over a button for its name, key and what to click. The panel on the right has the green check mark that finishes the sketch, the group name and the layer: a square in the colour KiCad draws that layer in; click it to pick another layer. Grid and the shortcut layout are in the bar at the bottom, next to **Cancel**. Tab reaches the toolbar; Left and Right move along it, Space presses a button and Down opens its list. **Insert DXF** places a cleaned-up DXF in the sketch. **Shape by size...** places a rounded rectangle, slot or regular polygon.

Scroll to zoom, drag with the right or middle button to pan, Ctrl/Cmd+Z to undo.

### Snaps

Points snap to ends, midpoints, centres, crossings, edges and the grid. While drawing a line it also snaps:

- tangent to a circle or arc, and along the tangent when the line starts on one;
- perpendicular to a line, and square to the line it starts on;
- horizontal or vertical when it is nearly so (Shift forces it);
- in line with another end or centre, shown by a dotted guide.

A small symbol at the cursor shows which snap applies.

### Construction lines

**Construction lines** are orange dashed guides to snap to. Press the Construction button (X, or Q in the Onshape layout) to draw new edges as construction lines, or with edges selected to switch them. They are never put on the board. They are saved per group in `<board>.qol-sketch.json` next to the board file, and come back when the group is opened again, so the board has to be saved to a file to keep them. Undo in the PCB editor does not bring back changes to construction lines.

### Shortcuts

Letter keys pick tools. The **Layout** box under Keys chooses the layout and is remembered. The Fusion, SolidWorks and Onshape layouts use that program's own sketch key where it has one; tools it has no key for keep the QOL key.

| Tool | QOL | Fusion | SolidWorks | Onshape |
|---|---|---|---|---|
| Line | L | L | L | L |
| Arc | A | A | A | A |
| Tangent arc | Shift+A | Shift+A | Shift+A | Shift+A |
| Circle | C | C | C | C |
| Rectangle | R | R | R | G |
| Trim | T | T | T | M |
| Extend | E | E | E | X |
| Fillet | F | F | F | Shift+F |
| Chamfer | Shift+F | Shift+F | Shift+F | Shift+C |
| Offset | O | O | O | O |
| Mirror | M | M | M | none |
| Dimension | D | D | D | D |
| Construction | X | X | X | Q |

Esc goes back to Select. Fusion and SolidWorks have few sketch keys of their own, so those two layouts are currently the same as QOL.

### Limits

The sketch has no saved constraints yet: snaps and dimensions are applied when used and not kept afterwards.

Undo in the PCB editor: a new group, or an edit that adds shapes, takes two undo steps (KiCad's plugin API cannot create shapes and group them in one step). Other edits are one step.

## Patched KiCad

Some things a plugin cannot do, because KiCad's plugin API has no access to the canvas or the mouse. Those are patches to KiCad 10.0.8 itself. The plugin works the same in stock KiCad and in the patched build.

### Rotate handle

<p align="center">
  <img src="docs/rotate-handle.png" width="700" alt="A footprint being turned with the rotate handle, snapped to -60 degrees, with the angle readout next to the pointer">
</p>

Select anything in the PCB editor, one item or several, and a round handle appears on a short stalk above it. Drag it to turn the selection around its centre (a lone footprint turns around its anchor).

- The dashed circle goes through the point where you grabbed the handle. Inside it the selection turns freely to any angle; outside it the angle snaps to 15° steps and the guides turn green.
- `θ` and `Δθ` show next to the pointer.
- One drag is one undo step. Locked items get the handle only with Override locks on.

Reference images only turn by quarter turns. A rectangle left at any other angle becomes a polygon, as with KiCad's own Rotate.

### Angled routing

<p align="center">
  <img src="docs/angled-routing.png" width="700" alt="A track routed from a footprint placed at 30 degrees, with a free-angle segment snapped to 30 degrees and the angle readout">
</p>

KiCad's router only goes in 45° steps from the board's axes. While routing a single track, the patched router can leave them:

| Key | What it does |
|---|---|
| (none) | A track started on a pad follows that footprint's angle, so a part placed at 30° routes along its own sides. |
| `Alt+A` | Turn the routing axis by hand: the track points at the cursor, free inside the dashed circle and in 15° steps outside it. Click to keep the axis. |
| `Alt+Shift+A` | Go back to the footprint's axis. |
| `Alt+F` | Free angle on or off. Near the last corner the segment goes anywhere; further out it turns in 15° steps from the segment before it. |

Landing on a pad or track always wins over the angle. Walking around or shoving an obstacle still follows ordinary 45° angles. Free angle uses KiCad's Highlight collisions mode, and stays on for the next track until you press `Alt+F` again. Differential pairs, dragging and length tuning are unchanged.

### Joined edges follow

Drag a point of a line or arc, or move shapes with the Move tool, and the lines and arcs joined to them on the same layer stay attached while you drag, in one undo step. This is the live version of the plugin's Live follow button.

### Getting it

There are no downloads of the patched build yet: you build it from KiCad's source with the scripts and steps in [`kicad-patches/README.md`](kicad-patches/README.md). The patches apply unchanged on all three systems.

| System | What you get | Tried on |
|---|---|---|
| macOS (Apple Silicon) | `KiCad.app`, for macOS 15 and later | macOS 26 |
| Windows x64 | Installer and portable zip, for Windows 10 and 11 | Windows Server 2022, software rendering |
| Linux | `.deb` for Ubuntu 22.04 that installs beside stock KiCad (`pcbnew-qol`) | Ubuntu 22.04, X11, software rendering |

Not tried: a real Windows 11 PC, Wayland, other Linux distributions, a real GPU on Windows or Linux.

## Development

### Install from a checkout

For development, copy or symlink this folder into KiCad's plugin directory and restart KiCad:

- Linux: `~/.local/share/kicad/10.0/plugins/`
- macOS: `~/Documents/KiCad/10.0/plugins/`
- Windows: `Documents\KiCad\10.0\plugins\`

`python3 tools/make_package.py 0.3.0` builds the zip into `dist/`. Pushing a tag such as `v0.3.0` runs the tests, builds it and attaches it to a GitHub release.

### Tests

```
python3 -m pip install -r requirements-dev.txt
python3 -m pytest
```

- `qol_kicad/geom.py`, `outline.py`, `generators.py`, `follow.py`: pure geometry, no KiCad needed.
- `qol_kicad/dxf.py`: DXF reader (ezdxf).
- `qol_kicad/sketch/`: the sketch window. `model.py` (shapes and edits) and `tools.py` (what clicks and typed values do) need no GUI; `store.py` keeps construction lines next to the board; `layers.py` finds KiCad's layer colours; `window.py` is the wx toolbars and canvas. `tools/make_icons.py` regenerates the icons.
- `qol_kicad/kicad_io.py`, `actions.py`, `ui.py`: KiCad IPC bridge, the toolbar actions and their dialogs.
- `tests/test_smoke_pcbnew.py` needs KiCad's `pcbnew` module, so run the tests with the Python that KiCad uses (`/usr/bin/python3` on Linux); it is skipped otherwise.
- `tools/make_icons.py` regenerates `icons/`.
