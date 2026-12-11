# QOL-KiCAD

Quality-of-life tools for KiCad's PCB editor. The first set makes board outline (Edge.Cuts) editing closer to sketching in Fusion 360.

Requires KiCad 9 or newer with the IPC API enabled (Preferences > Plugins > Enable KiCad API). Developed and tested on KiCad 10.

## Tools

All buttons appear in the PCB editor's top toolbar and work on Edge.Cuts lines, arcs, circles and rectangles. Each one is a single undo step.

| Button | What it does |
|---|---|
| Sketch | Opens a sketch window to draw or import edges and puts them on the board as a group. See below. |
| Trim overhangs | Cuts the selected edges where other edges cross them and removes the overhanging ends. |
| Close & clean outline | Joins ends that nearly touch, removes duplicates and zero-length shapes, merges straight runs, and reports any remaining gaps. |
| Fillet all corners | Rounds every line-to-line corner of the outline (or the selection) with one radius. |
| Add outline shape | Adds a rounded rectangle or a slot (placed with the mouse), or a tab / notch on the selected edge. |
| Import DXF as outline | Reads a DXF onto Edge.Cuts and cleans it up: joins gaps, removes duplicates, turns runs of short segments back into arcs. |
| Live follow (toggle) | While on, edges joined to an edge or corner you move are re-attached when you release the mouse. |

Live follow reacts after the move, not during the drag: KiCad's plugin API has no access to the mouse. Undoing its step leaves the edges detached.

## Sketch

Sketch needs KiCad 10 or newer. It opens a separate drawing window. The board outline is shown as a dashed grey reference that you can snap to. **Finish sketch** puts the sketch on the board as a group named `QOL sketch: <name>`, on the layer chosen in the window (Edge.Cuts by default).

To edit a group later, select it in the PCB editor and press Sketch. Its lines, arcs and circles open at their board position, and **Update group** replaces them in place. Any group of lines, arcs and circles can be opened this way, also one made by hand. Other members of the group (text, footprints, tracks) are left alone.

| Tool | Use |
|---|---|
| Select | Click or drag a box to select. Drag an edge or a corner to move it; joined edges follow. Delete removes the selection. |
| Line | Click points; click the first point to close. Type `25`, `25<30` (length<angle) or `10,-5` (dx,dy) and press Enter. |
| Arc, Tangent arc | Start, end, then a point on the arc. A tangent arc starts at the end of an existing edge. |
| Circle, Rectangle | Two clicks, or type the radius / `width,height`. |
| Trim, Extend | Click the piece to remove, or the end to lengthen to the next edge. |
| Fillet, Chamfer | Type the size in the Value box, then click the two lines of the corner, one after the other. A preview shows before the second click. Lines that do not touch yet are lengthened to meet; on lines that cross, the side you click is kept. Clicking the corner point itself also works. |
| Offset, Mirror | Select edges first. Offset: type the distance and click the side. Mirror: click two points of the mirror line. |
| Dimension | Click a line or arc and type its new length or radius. |
| Midpoint line | Click the middle, then one end. |
| Rectangle: 3-point, centre | Two corners of one side then the opposite side; or the centre then a corner. |
| Circle: 2-point, 3-point | The two ends of a diameter; or three points on the circle. |
| Centre point arc | Centre, start, then where it ends. |
| Polygon: circumscribed, inscribed | Type the number of sides, click the centre, then the middle of a side or a corner. |
| Slot: centre to centre, overall | The two centres (or the two far ends), then a point on the edge. |
| Ellipse | Centre, end of one axis, a point for the other. Drawn as short straight pieces, since a sketch only holds lines and circular arcs. |
| Circular, Rectangular pattern | Select edges first. Type the number of copies, then click the centre, or two points one step apart. |
| Break | Click an edge to split it where others cross it, or at the click. |
| Move, Copy, Rotate, Scale | Select edges first. Move/Copy: click a point and where it goes. Rotate/Scale: type the angle or factor, then click the centre. |
| Horizontal/Vertical, Parallel, Perpendicular, Equal, Collinear, Concentric | Click the edge to match, then the edge to change. Applied once, not remembered. |
| Measure | Click two points to read the distance. |

To change a sketch later, click the group once in the PCB editor. A small **Edit sketch** button appears next to the pointer; press it, or press the Sketch toolbar button as before. The floating button comes from a background helper that starts the first time any QOL-KiCAD toolbar button is used after KiCad starts, and stops with KiCad.

Fillet and chamfer work between any two edges: lines, arcs and circles. Click the corner, or click the two edges. A chamfer distance on an arc is measured along the arc. A full circle is left whole by a fillet and cannot be chamfered. Splines and ellipses from a DXF arrive as many short straight pieces, so a fillet there rounds the joint between two of those pieces.

The tools are icons in the toolbar at the top, in labelled groups (Select, Create, Modify, Constraints, Inspect, Insert, View). Each group shows its main tools; click the name of Create, Modify or Constraints for a menu with all of them. Hover over one for its name, key and what to click. Layer, grid, group name and shortcut layout are in the Sketch panel on the right. Tab reaches the toolbar; Left and Right move along it and Space presses a button. **Insert DXF** places a cleaned-up DXF in the sketch. **Shape by size...** (Create menu) places a rounded rectangle, slot or regular polygon.

Points snap to ends, midpoints, centres, crossings, edges and the grid. While drawing a line it also snaps:

- tangent to a circle or arc, and along the tangent when the line starts on one;
- perpendicular to a line, and square to the line it starts on;
- horizontal or vertical when it is nearly so (Shift forces it);
- in line with another end or centre, shown by a dotted guide.

A small symbol at the cursor shows which snap applies.

**Construction lines** are orange dashed guides to snap to. Press the Construction button (X, or Q in the Onshape layout) to draw new edges as construction lines, or with edges selected to switch them. They are never put on the board. They are saved per group in `<board>.qol-sketch.json` next to the board file, and come back when the group is opened again, so the board has to be saved to a file to keep them. Undo in the PCB editor does not bring back changes to construction lines.  Scroll to zoom, drag with the right or middle button to pan, Ctrl/Cmd+Z to undo.

Letter keys pick tools. The **Shortcuts** box chooses the layout and is remembered. The Fusion, SolidWorks and Onshape layouts use that program's own sketch key where it has one; tools it has no key for keep the QOL key.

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

The sketch has no saved constraints yet: snaps and dimensions are applied when used and not kept afterwards.

Undo in the PCB editor: a new group, or an edit that adds shapes, takes two undo steps (KiCad's plugin API cannot create shapes and group them in one step). Other edits are one step.

## Install

1. Download `qol-kicad-<version>.zip` from the [latest release](https://github.com/KavEn06/QOL-KiCAD/releases/latest). Do not unzip it.
2. In KiCad's main window open **Plugin and Content Manager**, press **Install from File...** and pick the zip.
3. Say yes when KiCad asks to enable the KiCad API (or tick Preferences > Plugins > Enable KiCad API), then open the PCB editor.

The first time, KiCad sets up a Python environment for the plugin. This needs an internet connection and takes about a minute; the buttons appear in the PCB editor's toolbar when it is done.

To update, install the newer zip the same way. To remove it, use Uninstall in the Plugin and Content Manager.

### From a checkout

For development, copy or symlink this folder into KiCad's plugin directory and restart KiCad:

- Linux: `~/.local/share/kicad/10.0/plugins/`
- macOS: `~/Documents/KiCad/10.0/plugins/`
- Windows: `Documents\KiCad\10.0\plugins\`

`python3 tools/make_package.py 0.3.0` builds the zip into `dist/`. Pushing a tag such as `v0.3.0` runs the tests, builds it and attaches it to a GitHub release.

## Development

```
python3 -m pip install -r requirements-dev.txt
python3 -m pytest
```

- `qol_kicad/geom.py`, `outline.py`, `generators.py`, `follow.py`: pure geometry, no KiCad needed.
- `qol_kicad/dxf.py`: DXF reader (ezdxf).
- `qol_kicad/sketch/`: the sketch window. `model.py` (shapes and edits) and `tools.py` (what clicks and typed values do) need no GUI; `store.py` keeps construction lines next to the board; `window.py` is the wx toolbar, canvas and palette. `tools/make_icons.py` regenerates the icons.
- `qol_kicad/kicad_io.py`, `actions.py`, `ui.py`: KiCad IPC bridge, the toolbar actions and their dialogs.
- `tests/test_smoke_pcbnew.py` needs KiCad's `pcbnew` module, so run the tests with the Python that KiCad uses (`/usr/bin/python3` on Linux); it is skipped otherwise.
- `tools/make_icons.py` regenerates `icons/`.
