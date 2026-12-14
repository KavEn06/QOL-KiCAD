"""What mouse clicks and typed values do in each tool. No GUI code, so it can be tested."""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Callable, List, Optional, Sequence, Set, Tuple

from ..geom import TAU, Arc, Line, Point, Shape, dist
from .create import DRAW
from .model import TOL, Sketch, end_of, nearest_on, rotate_shape, scale_shape, tangent_arc

MM = 1e6

# name, label, hint shown in the status bar
TOOLS: Sequence[Tuple[str, str, str]] = (
    ("select", "Select", "Click or drag a box to select. Drag an edge or a corner to move it; joined edges follow."),
    ("line", "Line", "Click points. Type a length, length<angle or dx,dy and press Enter. Esc ends the chain."),
    ("arc", "3-point arc", "Click the start, the end, then a point on the arc."),
    ("tangent", "Tangent arc", "Click the end of an edge, then where the arc should end."),
    ("circle", "Centre circle", "Click the centre, then a point on the circle, or type the radius."),
    ("rect", "2-point rectangle", "Click two opposite corners, or type width,height after the first."),
    ("trim", "Trim", "Click the piece of an edge to remove."),
    ("extend", "Extend", "Click near the end of an edge to lengthen it to the next edge."),
    ("fillet", "Fillet", "Type a radius, then click the two edges of a corner (or the corner itself) to round it."),
    ("chamfer", "Chamfer", "Type a size, then click the two edges of a corner (or the corner itself) to cut it."),
    ("offset", "Offset", "Select edges first. Type a distance, then click on the side to copy to."),
    ("mirror", "Mirror", "Select edges first, then click two points of the mirror line."),
    ("dimension", "Dimension", "Click a line to set its length, or an arc or circle to set its radius."),
    ("midline", "Midpoint line", "Click the middle of the line, then one end."),
    ("rectc", "Centre rectangle", "Click the centre, then a corner, or type width,height after the first."),
    ("rect3", "3-point rectangle", "Click two corners of one side, then a point on the opposite side."),
    ("circle2", "2-point circle", "Click the two ends of a diameter."),
    ("circle3", "3-point circle", "Click three points on the circle."),
    ("arcc", "Centre point arc", "Click the centre, the start, then where the arc should end."),
    ("polygon", "Circumscribed polygon", "Type the number of sides. Click the centre, then the middle of a side."),
    ("polygon_in", "Inscribed polygon", "Type the number of sides. Click the centre, then a corner."),
    ("slot", "Centre to centre slot", "Click the centres of the two round ends, then a point on the edge."),
    ("slot_overall", "Overall slot", "Click the two far ends of the slot, then a point on the edge."),
    ("ellipse", "Ellipse", "Click the centre, the end of one axis, then a point for the other. Drawn as short straight pieces."),
    ("pattern_circular", "Circular pattern", "Select edges first. Type the number of copies in the full circle, then click the centre."),
    ("pattern_rect", "Rectangular pattern", "Select edges first. Type the number of copies in the row, then click two points one step apart."),
    ("break", "Break", "Click an edge to split it where other edges cross it, or at the click if none do."),
    ("scale", "Scale", "Select edges first. Type the factor, then click the point to scale about."),
    ("move", "Move", "Select edges first, then click a point on them and where it should go. Joined edges follow."),
    ("copy", "Copy", "Select edges first, then click a point on them and where the copy should go."),
    ("rotate", "Rotate", "Select edges first. Type the angle (anticlockwise), then click the centre."),
    ("horizontal", "Horizontal/Vertical", "Click a line near the end that should move. Applied once, not remembered."),
    ("parallel", "Parallel", "Click the line to match, then the line to turn. Applied once, not remembered."),
    ("perpendicular", "Perpendicular", "Click the line to match, then the line to turn. Applied once, not remembered."),
    ("equal", "Equal", "Click the edge to match, then the edge to resize (two lines, or two arcs). Applied once."),
    ("collinear", "Collinear", "Click the line to match, then the line to move onto it. Applied once, not remembered."),
    ("concentric", "Concentric", "Click the circle or arc to match, then the one to move. Applied once, not remembered."),
    ("measure", "Measure", "Click two points to read the distance between them."),
)
# default typed value of a tool; in mm unless VALUE_UNITS says otherwise
VALUE_TOOLS = {
    "fillet": 1.0, "chamfer": 1.0, "offset": 1.0, "polygon": 6.0, "polygon_in": 6.0,
    "pattern_circular": 6.0, "pattern_rect": 3.0, "scale": 2.0, "rotate": 90.0,
}  # fmt: skip
VALUE_UNITS = {
    "polygon": "sides", "polygon_in": "sides", "pattern_circular": "copies", "pattern_rect": "copies",
    "scale": "factor", "rotate": "degrees",
}  # fmt: skip
_COUNTS = {"polygon": 3, "polygon_in": 3, "pattern_circular": 2, "pattern_rect": 2}  # tool -> smallest whole number
PAIR_TOOLS = ("parallel", "perpendicular", "equal", "collinear", "concentric")
NEEDS_SELECTION = ("move", "copy", "rotate", "scale", "pattern_circular", "pattern_rect")

# Keyboard shortcuts: preset -> tool -> key ("L", or "Shift+F").
# The CAD presets use that program's own sketch key where it has one (marked "own");
# tools it has no key for keep the QOL key unless that key is taken.
_QOL = {
    "line": "L", "arc": "A", "tangent": "Shift+A", "circle": "C", "rect": "R", "trim": "T", "extend": "E",
    "fillet": "F", "chamfer": "Shift+F", "offset": "O", "mirror": "M", "dimension": "D",
    "construction": "X", "measure": "I", "move": "Shift+M",
}  # fmt: skip
SHORTCUT_PRESETS = {
    "QOL": _QOL,
    # own: L line, C circle, R rectangle, T trim, O offset, D dimension, F fillet, M move, I measure
    "Fusion": {**_QOL, "move": "M", "mirror": "Shift+M"},
    # own: L line, A 3-point arc, O offset
    "SolidWorks": dict(_QOL),
    # own: L line, A arc, Shift+A tangent arc, C circle, G corner rectangle, M trim, X extend,
    # Shift+F fillet, O offset, D dimension
    "Onshape": {
        "line": "L", "arc": "A", "tangent": "Shift+A", "circle": "C", "rect": "G", "trim": "M", "extend": "X",
        "fillet": "Shift+F", "chamfer": "Shift+C", "offset": "O", "dimension": "D",
        "construction": "Q", "measure": "I",
    },  # fmt: skip
}


def tool_for_key(preset: str, key: str, shift: bool = False) -> Optional[str]:
    """The tool a letter key selects in a shortcut preset."""
    wanted = ("Shift+" if shift else "") + key.upper()
    keys = SHORTCUT_PRESETS.get(preset, _QOL)
    return next((tool for tool, k in keys.items() if k == wanted), None)


def parse_numbers(text: str) -> Optional[Tuple[str, List[float]]]:
    """'30' -> ('', [30]); '30<45' -> ('<', [30, 45]); '10,5' -> (',', [10, 5])."""
    text = text.strip().replace(" ", "")
    for sep in ("<", ",", "x"):
        if sep in text:
            parts = text.split(sep)
            break
    else:
        sep, parts = "", [text]
    try:
        values = [float(p) for p in parts]
    except ValueError:
        return None
    return (sep, values) if len(values) <= 2 else None


class Controller:
    def __init__(self, sketch: Sketch, ask_value: Optional[Callable[[str, float], Optional[float]]] = None):
        self.sketch = sketch
        self.ask_value = ask_value
        self.tool = "select"
        self.selection: Set[int] = set()
        self.points: List[Point] = []
        self.cursor: Point = (0.0, 0.0)
        self.snap_kind = ""
        self.preview: List[Shape] = []
        self.box: Optional[Tuple[Point, Point]] = None
        self.message = ""
        self.values = dict(VALUE_TOOLS)
        self.tol = 0.5 * MM  # pick distance; the window sets it from the zoom level
        self.grid = 1.0 * MM
        self.placing: List[Shape] = []  # shapes being placed with the mouse, centred on (0, 0)
        self._drag = None  # (kind, base shapes, start point, payload)
        self._chain_from: Optional[Tuple[int, int]] = None
        self._first: Optional[Tuple[int, Point]] = None
        self.construction = False  # new shapes are construction lines
        self.guides: List[Tuple[Point, Point]] = []  # dotted lines to the points the cursor lines up with  # first edge picked for a fillet or chamfer

    # -- helpers --------------------------------------------------------------
    def hint(self) -> str:
        if self.placing:
            return "Click where the shape should go."
        return next(h for n, _, h in TOOLS if n == self.tool)

    def value_label(self) -> str:
        """What a typed number means in the current tool, with its value now."""
        if self.tool not in self.values:
            return "Value"
        label = next(text for n, text, _ in TOOLS if n == self.tool)
        return f"{label} ({VALUE_UNITS.get(self.tool, 'mm')}): {self.values[self.tool]:g}"

    def set_tool(self, name: str) -> None:
        self.cancel()
        self.tool = name
        self.message = ""

    def cancel(self) -> None:
        if self._drag and self._drag[0] != "box":  # a box drag takes no checkpoint
            self.sketch.discard_checkpoint()
        self._drag = None
        self.points, self.preview, self.box, self.placing = [], [], None, []
        self.guides = []
        self._chain_from = None
        if self._first is not None:
            self._first = None
            self.selection.clear()
            self.message = ""

    def escape(self) -> None:
        if self.points or self.placing or self._drag or self._first is not None:
            self.cancel()
        elif self.tool != "select":
            self.set_tool("select")
        else:
            self.selection.clear()

    def _snap(self, p: Point, shift: bool = False, skip: Sequence[int] = ()) -> Point:
        """The point a click at ``p`` uses.

        Ends, centres, middles and crossings win. Then a line being drawn
        snaps tangent or perpendicular, then horizontal, vertical or in line
        with another point, then the grid. Shift forces horizontal/vertical.
        """
        self.guides = []
        q, kind = self.sketch.snap(p, self.tol, self.grid, skip)
        a = self.points[-1] if self.points else None
        lining = a is not None and self.tool in ("line", "mirror", "midline", "measure")
        if shift and a is not None:
            q = (q[0], a[1]) if abs(q[0] - a[0]) >= abs(q[1] - a[1]) else (a[0], q[1])
            kind = "horizontal" if q[1] == a[1] else "vertical"
        elif kind in ("", "grid", "on edge"):
            found = self.sketch.infer(p, a, self.tol, skip) if lining else None
            if found is not None:
                q, kind = found
            elif kind != "on edge":
                q, kind = self._line_up(p, q, kind, a if lining else None, skip)
        self.snap_kind = kind
        return q

    def _line_up(self, p: Point, q: Point, kind: str, a: Optional[Point], skip: Sequence[int]) -> Tuple[Point, str]:
        """Pull ``q`` level with the line's start ``a`` and with other points of the sketch."""
        tol = self.tol
        x, y = q
        locked = ""
        if a is not None and abs(p[1] - a[1]) <= tol < abs(p[0] - a[0]):
            y, locked = a[1], "horizontal"
        elif a is not None and abs(p[0] - a[0]) <= tol < abs(p[1] - a[1]):
            x, locked = a[0], "vertical"
        others = [k for k in self.sketch.key_points(skip) + self.points[:1] if a is None or dist(k, a) > TOL]
        level = [k for k in others if abs(k[1] - p[1]) <= tol and abs(k[0] - p[0]) > tol]
        above = [k for k in others if abs(k[0] - p[0]) <= tol and abs(k[1] - p[1]) > tol]
        gx = min(above, key=lambda k: abs(k[0] - p[0])) if above and locked != "vertical" else None
        gy = min(level, key=lambda k: abs(k[1] - p[1])) if level and locked != "horizontal" else None
        if gx is not None:
            x = gx[0]
        if gy is not None:
            y = gy[1]
        self.guides = [(k, (x, y)) for k in (gx, gy) if k is not None]
        return (x, y), locked or ("in line" if self.guides else kind)

    def toggle_construction(self) -> None:
        """Flip the selected edges between normal and construction, or the mode new edges are drawn in."""
        sk = self.sketch
        if not self.selection:
            self.construction = not self.construction
            self.message = "New edges are construction lines." if self.construction else "New edges are normal lines."
            return
        to = not all(sk.shapes[i].construction for i in self.selection)
        sk.checkpoint()
        for i in self.selection:
            sk.shapes[i] = replace(sk.shapes[i], construction=to)

    def _commit(self, shapes: Sequence[Shape]) -> List[int]:
        if self.construction:
            shapes = [replace(s, construction=True) for s in shapes]
        self.sketch.checkpoint()
        new = self.sketch.add(shapes)
        if not new:
            self.sketch.discard_checkpoint()
        return new

    def place(self, shapes: Sequence[Shape]) -> None:
        """Start placing ready-made shapes (given centred on the origin) with the mouse."""
        self.cancel()
        self.tool = "select"
        self.placing = list(shapes)
        self.preview = [s.moved(*self.cursor) for s in self.placing]

    def select_all(self) -> None:
        self.selection = set(range(len(self.sketch.shapes)))

    def delete_selection(self) -> None:
        if self.selection:
            self._first, self.preview, self.message = None, [], ""
            self.sketch.checkpoint()
            self.sketch.delete(self.selection)
            self.selection.clear()

    def undo(self) -> None:
        self.cancel()
        self.selection.clear()
        self.sketch.undo()

    def redo(self) -> None:
        self.cancel()
        self.selection.clear()
        self.sketch.redo()

    # -- shapes being drawn ---------------------------------------------------
    def _draft(self, p: Point) -> List[Shape]:
        pts = self.points
        if not pts:
            return []
        if self.tool == "line":
            return [Line(pts[0], p)]
        if self.tool == "circle":
            return [Arc.circle(pts[0], dist(pts[0], p))] if dist(pts[0], p) > TOL else []
        if self.tool == "rect":
            (x0, y0), (x1, y1) = pts[0], p
            if abs(x1 - x0) <= TOL or abs(y1 - y0) <= TOL:
                return []
            c = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
            return [Line(a, b) for a, b in zip(c, c[1:] + c[:1])]
        if self.tool == "arc":
            if len(pts) == 1:
                return [Line(pts[0], p)]
            return [Arc.from_3pt(pts[0], p, pts[1])]
        if self.tool == "tangent" and self._chain_from is not None:
            i, end = self._chain_from
            arc = tangent_arc(self.sketch.shapes[i], end, p)
            return [arc] if arc is not None else []
        if self.tool in ("mirror", "measure", "pattern_rect"):
            return [Line(pts[0], p)]
        if self.tool in ("move", "copy"):
            dx, dy = p[0] - pts[0][0], p[1] - pts[0][1]
            return [self.sketch.shapes[i].moved(dx, dy) for i in sorted(self.selection)]
        if self.tool in DRAW:
            return DRAW[self.tool][1](pts + [p], int(self.values.get(self.tool, 0)))
        return []

    def _finish_draft(self, p: Point) -> None:
        """A click (or typed value) at ``p`` that completes the current shape."""
        new = self._commit(self._draft(p))
        if self.tool == "line" and new:
            closes = len(self.sketch.joined(p)) > 1
            self.points = [] if closes else [p]
        elif self.tool == "tangent" and new:
            self._chain_from = (new[-1], 1)
            self.points = [p]
        else:
            self.points = []
            self._chain_from = None
        self.preview = []

    # -- mouse ----------------------------------------------------------------
    def move(self, raw: Point, shift: bool = False) -> None:
        if self._drag:
            kind, base, start, payload = self._drag
            if kind == "end":
                to = self._snap(raw, skip=[i for i, _ in payload])
                self.sketch.shapes = Sketch.dragged_from(base, start, to)
            elif kind == "move":
                to = self._snap(raw, skip=sorted(payload))
                anchor = start[1]
                self.sketch.shapes = Sketch.moved_from(base, payload, to[0] - anchor[0], to[1] - anchor[1])
            else:
                self.box = (start, raw)
            self.cursor = raw
            return
        self.cursor = self._snap(raw, shift)
        if self.placing:
            self.preview = [s.moved(*self.cursor) for s in self.placing]
        elif self.tool in ("fillet", "chamfer"):
            self.cursor, self.snap_kind, self.guides = raw, "", []
            result = self._corner_result(raw)
            self.preview = result[2] if result else []
        else:
            self.preview = self._draft(self.cursor)

    def press(self, raw: Point, shift: bool = False) -> None:
        """Mouse button down."""
        self.message = ""
        if self.placing:
            p = self._snap(raw)
            new = self._commit([s.moved(*p) for s in self.placing])
            self.placing, self.preview = [], []
            self.selection = set(new)
            return
        if self.tool in DRAW:
            p = self._click_points(raw, shift, DRAW[self.tool][0])
            if p is not None:
                self._finish_draft(p)
        elif self.tool in PAIR_TOOLS:
            self._press_pair(raw)
        elif self.tool in NEEDS_SELECTION and not self.selection:
            hit = self.sketch.pick(raw, self.tol)
            if hit is None:
                self.message = "Select the edges first: click one now, or use the Select tool for more."
            else:
                self.selection = {hit}
                self.message = "Selected. " + self.hint().split(". ", 1)[-1]
        else:
            getattr(self, "_press_" + self.tool)(raw, shift)

    def release(self, raw: Point, shift: bool = False) -> None:
        if not self._drag:
            return
        kind, base, start, payload = self._drag
        self._drag = None
        if kind == "box":
            hit = self.sketch.in_box(start, raw) if dist(start, raw) > self.tol else []
            self.selection = (self.selection | set(hit)) if shift else set(hit)
            self.box = None
        elif self.sketch.shapes == list(base):
            self.sketch.discard_checkpoint()  # a click without movement is not an undo step

    def _press_select(self, raw: Point, shift: bool) -> None:
        sk = self.sketch
        hit_end = sk.pick_end(raw, self.tol)
        hit = sk.pick(raw, self.tol)
        if hit_end is not None and not shift:
            at = end_of(sk.shapes[hit_end[0]], hit_end[1])
            self.selection = {i for i, _ in sk.joined(at)}
            sk.checkpoint()
            self._drag = ("end", list(sk.shapes), at, sk.joined(at))
        elif hit is not None:
            if shift:
                self.selection ^= {hit}
                return
            if hit not in self.selection:
                self.selection = {hit}
            sk.checkpoint()
            anchor = self._snap(raw)
            self._drag = ("move", list(sk.shapes), (raw, anchor), set(self.selection))
        else:
            if not shift:
                self.selection.clear()
            self._drag = ("box", sk.shapes, raw, None)

    def _click_points(self, raw: Point, shift: bool, needed: int) -> Optional[Point]:
        p = self._snap(raw, shift)
        if len(self.points) + 1 < needed:
            self.points.append(p)
            return None
        return p

    def _press_line(self, raw: Point, shift: bool) -> None:
        p = self._click_points(raw, shift, 2)
        if p is not None:
            self._finish_draft(p)

    _press_circle = _press_line
    _press_rect = _press_line

    def _press_arc(self, raw: Point, shift: bool) -> None:
        p = self._click_points(raw, shift, 3)
        if p is not None:
            self._finish_draft(p)

    def _press_tangent(self, raw: Point, shift: bool) -> None:
        if self._chain_from is None:
            hit = self.sketch.pick_end(raw, self.tol)
            if hit is None:
                self.message = "Click the end of an existing edge first."
                return
            self._chain_from = hit
            self.points = [end_of(self.sketch.shapes[hit[0]], hit[1])]
            return
        self._finish_draft(self._snap(raw))

    def _edit(self, done: bool, failed: str) -> None:
        if done:
            self.selection.clear()
        else:
            self.sketch.discard_checkpoint()
            self.message = failed

    def _press_trim(self, raw: Point, shift: bool) -> None:
        self.sketch.checkpoint()
        self._edit(self.sketch.trim_at(raw, self.tol), "Click on an edge to trim it.")

    def _press_extend(self, raw: Point, shift: bool) -> None:
        self.sketch.checkpoint()
        self._edit(self.sketch.extend_at(raw, self.tol), "There is no edge to extend to in that direction.")

    def _corner_pick(self, raw: Point) -> Optional[Tuple[int, int, Point, Point, Optional[Point]]]:
        """The two edges a click at ``raw`` would fillet or chamfer, with where each was clicked."""
        sk = self.sketch
        if self._first is None:
            pair = sk.corner_pair(raw, self.tol)
            if pair is not None:
                return pair[0], pair[1], pair[2], pair[2], pair[2]
            return None
        near = [(dist(nearest_on(s, raw), raw), k) for k, s in enumerate(sk.shapes)]
        near = [n for n in near if n[0] <= self.tol]
        if not near:
            return None
        # the edge under the pointer; where it shares a corner with the first edge, the other one
        closest = min(near)[0]
        others = [n for n in near if n[0] <= closest + TOL and n[1] != self._first[0]]
        if not others:
            return None
        return self._first[0], min(others)[1], self._first[1], raw, None

    def _corner_result(self, raw: Point) -> Optional[Tuple[int, int, List[Shape]]]:
        pick = self._corner_pick(raw)
        if pick is None:
            return None
        i, j, pi, pj, corner = pick
        out = self.sketch.corner_shapes(self.tool, i, j, pi, pj, self.values[self.tool] * MM, corner)
        return (i, j, out) if out is not None else None

    def _press_fillet(self, raw: Point, shift: bool) -> None:
        sk = self.sketch
        word = "radius" if self.tool == "fillet" else "size"
        result = self._corner_result(raw)
        if result is not None:
            sk.checkpoint()
            sk.replace_pair(result[0], result[1], result[2])
            self._first, self.preview = None, []
            self.selection.clear()
            return
        hit = sk.pick(raw, self.tol)
        if self._corner_pick(raw) is not None:
            self.message = f"Those two edges never meet, or are too short for the {word}."
            self._first = None
            self.selection.clear()
        elif hit is None:
            self._first = None
            self.selection.clear()
            self.message = "Click an edge, then the edge it should join, or click a corner."
        elif self._first is not None and hit == self._first[0]:
            self._first = None
            self.selection.clear()
        else:
            self._first = (hit, raw)
            self.selection = {hit}
            self.message = "Now click the second edge."

    _press_chamfer = _press_fillet

    def _press_offset(self, raw: Point, shift: bool) -> None:
        if not self.selection:
            hit = self.sketch.pick(raw, self.tol)
            if hit is None:
                self.message = "Select the edges to offset first."
            else:
                self.selection = {hit}
                self.message = "Now click on the side to copy to."
            return
        self.sketch.checkpoint()
        new = self.sketch.offset(sorted(self.selection), self.values["offset"] * MM, raw)
        if new:
            self.selection = set(new)
        else:
            self.sketch.discard_checkpoint()
            self.message = "Nothing could be offset by that distance."

    def _press_mirror(self, raw: Point, shift: bool) -> None:
        if not self.selection:
            self.message = "Select the edges to mirror first (Select tool)."
            return
        p = self._click_points(raw, shift, 2)
        if p is None:
            return
        self.sketch.checkpoint()
        new = self.sketch.mirror(sorted(self.selection), self.points[0], p)
        self.points, self.preview = [], []
        if new:
            self.selection = set(new)
        else:
            self.sketch.discard_checkpoint()

    def _press_break(self, raw: Point, shift: bool) -> None:
        self.sketch.checkpoint()
        self._edit(self.sketch.break_at(raw, self.tol), "Click on an edge to break it. A circle needs two edges crossing it.")

    def _press_horizontal(self, raw: Point, shift: bool) -> None:
        i = self.sketch.pick(raw, self.tol)
        self.sketch.checkpoint()
        self._edit(i is not None and self.sketch.make_level(i, raw), "Click a straight line.")

    def _press_pair(self, raw: Point) -> None:
        """Constraint tools that take the edge to match, then the edge to change."""
        sk = self.sketch
        hit = sk.pick(raw, self.tol)
        if hit is None:
            self._first = None
            self.selection.clear()
            self.message = "Click an edge."
            return
        if self._first is None:
            self._first = (hit, raw)
            self.selection = {hit}
            self.message = "Now click the edge to change."
            return
        ref = self._first[0]
        self._first = None
        sk.checkpoint()
        if self.tool == "equal":
            done = sk.make_equal(ref, hit)
        elif self.tool == "collinear":
            done = sk.make_collinear(ref, hit)
        elif self.tool == "concentric":
            done = sk.make_concentric(ref, hit)
        else:
            done = sk.make_parallel(ref, hit, raw, square=self.tool == "perpendicular")
        kinds = "two circles or arcs" if self.tool == "concentric" else "two lines, or two arcs" if self.tool == "equal" else "two lines"
        self._edit(done, f"This needs {kinds}, and a size that fits.")
        if done:
            self.selection = {hit}

    def _transform(self, shapes: Sequence[Shape], keep: bool) -> None:
        """Add ``shapes`` and select them; unless ``keep``, they replace the selection."""
        sk = self.sketch
        if not keep and any(s.length <= TOL for s in shapes):
            self.message = "That would make an edge too small to keep."
            return
        sk.checkpoint()
        if not keep:
            sk.delete(self.selection)
        new = sk.add(shapes)
        if new or not keep:
            self.selection = set(new)
        else:
            sk.discard_checkpoint()

    def _press_move(self, raw: Point, shift: bool) -> None:
        p = self._click_points(raw, shift, 2)
        if p is None:
            return
        sk, sel = self.sketch, sorted(self.selection)
        dx, dy = p[0] - self.points[0][0], p[1] - self.points[0][1]
        self.points, self.preview = [], []
        if math.hypot(dx, dy) <= TOL:
            return
        if self.tool == "copy":
            self._transform([sk.shapes[i].moved(dx, dy) for i in sel], keep=True)
        else:
            sk.checkpoint()
            sk.shapes = Sketch.moved_from(sk.shapes, sel, dx, dy)

    _press_copy = _press_move

    def _press_rotate(self, raw: Point, shift: bool) -> None:
        c = self._snap(raw)
        angle = -math.radians(self.values["rotate"])  # y points down on the board
        self._transform([rotate_shape(self.sketch.shapes[i], c, angle) for i in sorted(self.selection)], keep=False)

    def _press_scale(self, raw: Point, shift: bool) -> None:
        c = self._snap(raw)
        k = self.values["scale"]
        self._transform([scale_shape(self.sketch.shapes[i], c, k) for i in sorted(self.selection)], keep=False)

    def _press_pattern_circular(self, raw: Point, shift: bool) -> None:
        c, n = self._snap(raw), int(self.values["pattern_circular"])
        picked = [self.sketch.shapes[i] for i in sorted(self.selection)]
        self._transform([rotate_shape(s, c, TAU * k / n) for k in range(1, n) for s in picked], keep=True)

    def _press_pattern_rect(self, raw: Point, shift: bool) -> None:
        p = self._click_points(raw, shift, 2)
        if p is None:
            return
        dx, dy = p[0] - self.points[0][0], p[1] - self.points[0][1]
        self.points, self.preview = [], []
        if math.hypot(dx, dy) <= TOL:
            return
        n = int(self.values["pattern_rect"])
        picked = [self.sketch.shapes[i] for i in sorted(self.selection)]
        self._transform([s.moved(dx * k, dy * k) for k in range(1, n) for s in picked], keep=True)

    def _press_measure(self, raw: Point, shift: bool) -> None:
        p = self._click_points(raw, shift, 2)
        if p is None:
            return
        a = self.points[0]
        self.points, self.preview = [], []
        self.message = (
            f"Distance {dist(a, p) / MM:.3f} mm   (X {abs(p[0] - a[0]) / MM:.3f}, Y {abs(p[1] - a[1]) / MM:.3f})"
        )

    def _press_dimension(self, raw: Point, shift: bool) -> None:
        i = self.sketch.pick(raw, self.tol)
        if i is None or self.ask_value is None:
            return
        s = self.sketch.shapes[i]
        is_line = isinstance(s, Line)
        value = self.ask_value("Length (mm)" if is_line else "Radius (mm)", (s.length if is_line else s.r) / MM)
        if value is None:
            return
        self.sketch.checkpoint()
        done = self.sketch.set_length(i, value * MM) if is_line else self.sketch.set_radius(i, value * MM)
        if not done:
            self.sketch.discard_checkpoint()
            self.message = "That value does not fit this edge."
        self.selection = {i} if done else set()

    # -- typed values -----------------------------------------------------------
    def enter(self, text: str) -> bool:
        """A value typed in the box. Returns False if it made no sense here."""
        parsed = parse_numbers(text)
        if parsed is None:
            self.message = "Type a number, length<angle, or two numbers separated by a comma."
            return False
        sep, v = parsed
        if self.tool in self.values and sep == "":
            least = _COUNTS.get(self.tool)
            if least is not None and (v[0] != int(v[0]) or v[0] < least):
                self.message = f"Type a whole number, {least} or more."
                return False
            if v[0] == 0 or (v[0] < 0 and self.tool != "rotate"):
                self.message = "Type a number above zero."
                return False
            self.values[self.tool] = v[0]
            self.message = self.value_label() + "."
            self.preview = self._draft(self.cursor)
            return True
        if not self.points:
            self.message = "Click a first point, then type the size."
            return False
        a = self.points[-1] if self.tool == "line" else self.points[0]
        if self.tool == "line":
            if sep == ",":
                p = (a[0] + v[0] * MM, a[1] + v[1] * MM)
            else:
                if sep == "<":
                    ang = -math.radians(v[1])  # y points down on the board
                else:
                    ang = math.atan2(self.cursor[1] - a[1], self.cursor[0] - a[0])
                p = (a[0] + v[0] * MM * math.cos(ang), a[1] + v[0] * MM * math.sin(ang))
        elif self.tool == "circle" and sep == "":
            p = (a[0] + v[0] * MM, a[1])
        elif self.tool in ("rect", "rectc") and len(v) == 2 and sep != "<":
            sx = -1 if self.cursor[0] < a[0] else 1
            sy = -1 if self.cursor[1] < a[1] else 1
            k = MM if self.tool == "rect" else MM / 2
            p = (a[0] + sx * v[0] * k, a[1] + sy * v[1] * k)
        else:
            self.message = "That value does not fit this tool."
            return False
        self._finish_draft(p)
        return True
