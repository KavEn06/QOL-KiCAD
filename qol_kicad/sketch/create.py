"""Shapes drawn by clicking points. Each builder gets the points clicked so far plus the pointer.

With fewer points than the shape needs, a builder returns a helper line to show while drawing.
"""

from __future__ import annotations

import math
from typing import Callable, Dict, List, Sequence, Tuple

from ..geom import TAU, Arc, Line, Point, Shape, circle_from_3pt, dist

TOL = 1000.0
ELLIPSE_PIECES = 72


def _unit(a: Point, b: Point) -> Point:
    d = dist(a, b)
    return ((b[0] - a[0]) / d, (b[1] - a[1]) / d)


def _off_line(a: Point, b: Point, p: Point) -> float:
    """Signed distance of ``p`` from the line through ``a`` and ``b``."""
    u = _unit(a, b)
    return (p[0] - a[0]) * -u[1] + (p[1] - a[1]) * u[0]


def _loop(corners: Sequence[Point]) -> List[Shape]:
    return [Line(a, b) for a, b in zip(corners, list(corners[1:]) + [corners[0]])]


def midline(pts: Sequence[Point], sides: int = 0) -> List[Shape]:
    c, p = pts[0], pts[1]
    return [Line((2 * c[0] - p[0], 2 * c[1] - p[1]), p)]


def rect_centre(pts: Sequence[Point], sides: int = 0) -> List[Shape]:
    (cx, cy), (x, y) = pts[0], pts[1]
    w, h = abs(x - cx), abs(y - cy)
    if w <= TOL or h <= TOL:
        return []
    return _loop([(cx - w, cy - h), (cx + w, cy - h), (cx + w, cy + h), (cx - w, cy + h)])


def rect_3pt(pts: Sequence[Point], sides: int = 0) -> List[Shape]:
    a, b = pts[0], pts[1]
    if dist(a, b) <= TOL:
        return []
    if len(pts) < 3:
        return [Line(a, b)]
    h = _off_line(a, b, pts[2])
    if abs(h) <= TOL:
        return []
    u = _unit(a, b)
    d = (-u[1] * h, u[0] * h)
    return _loop([a, b, (b[0] + d[0], b[1] + d[1]), (a[0] + d[0], a[1] + d[1])])


def circle_2pt(pts: Sequence[Point], sides: int = 0) -> List[Shape]:
    a, b = pts[0], pts[1]
    if dist(a, b) <= TOL:
        return []
    return [Arc.circle(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), dist(a, b) / 2)]


def circle_3pt(pts: Sequence[Point], sides: int = 0) -> List[Shape]:
    if len(pts) < 3:
        return [Line(pts[0], pts[1])]
    found = circle_from_3pt(pts[0], pts[1], pts[2])
    return [Arc.circle(*found)] if found else []


def arc_centre(pts: Sequence[Point], sides: int = 0) -> List[Shape]:
    """Centre, start, then the direction of the end. The shorter way round is drawn."""
    c, start = pts[0], pts[1]
    r = dist(c, start)
    if r <= TOL:
        return []
    if len(pts) < 3:
        return [Line(c, start)]
    if dist(c, pts[2]) <= TOL:
        return []
    u = _unit(c, pts[2])
    end = (c[0] + u[0] * r, c[1] + u[1] * r)
    return [Arc.from_center(c, start, end)] if dist(start, end) > TOL else []


def _polygon(c: Point, corner: Point, sides: int) -> List[Shape]:
    r, a0 = dist(c, corner), math.atan2(corner[1] - c[1], corner[0] - c[0])
    if r <= TOL or sides < 3:
        return []
    return _loop([(c[0] + r * math.cos(a0 + TAU * k / sides), c[1] + r * math.sin(a0 + TAU * k / sides)) for k in range(sides)])


def polygon_inscribed(pts: Sequence[Point], sides: int = 6) -> List[Shape]:
    """The click is a corner: the polygon fits inside the circle through it."""
    return _polygon(pts[0], pts[1], sides)


def polygon_circumscribed(pts: Sequence[Point], sides: int = 6) -> List[Shape]:
    """The click is the middle of a side: the polygon fits around the circle through it."""
    c, p = pts[0], pts[1]
    if dist(c, p) <= TOL or sides < 3:
        return []
    half = math.pi / sides
    r, a = dist(c, p) / math.cos(half), math.atan2(p[1] - c[1], p[0] - c[0]) + half
    return _polygon(c, (c[0] + r * math.cos(a), c[1] + r * math.sin(a)), sides)


def _slot(a: Point, b: Point, r: float) -> List[Shape]:
    u = _unit(a, b)
    n = (-u[1] * r, u[0] * r)
    a1, a2 = (a[0] + n[0], a[1] + n[1]), (a[0] - n[0], a[1] - n[1])
    b1, b2 = (b[0] + n[0], b[1] + n[1]), (b[0] - n[0], b[1] - n[1])
    return [
        Line(a1, b1),
        Arc.from_3pt(b1, (b[0] + u[0] * r, b[1] + u[1] * r), b2),
        Line(b2, a2),
        Arc.from_3pt(a2, (a[0] - u[0] * r, a[1] - u[1] * r), a1),
    ]


def slot_centres(pts: Sequence[Point], sides: int = 0) -> List[Shape]:
    """The two arc centres, then a point on the edge for the width."""
    a, b = pts[0], pts[1]
    if dist(a, b) <= TOL:
        return []
    if len(pts) < 3:
        return [Line(a, b)]
    r = abs(_off_line(a, b, pts[2]))
    return _slot(a, b, r) if r > TOL else []


def slot_overall(pts: Sequence[Point], sides: int = 0) -> List[Shape]:
    """The two far ends of the slot, then a point on the edge for the width."""
    a, b = pts[0], pts[1]
    if dist(a, b) <= TOL:
        return []
    if len(pts) < 3:
        return [Line(a, b)]
    r = abs(_off_line(a, b, pts[2]))
    if r <= TOL or dist(a, b) <= 2 * r + TOL:
        return []
    u = _unit(a, b)
    return _slot((a[0] + u[0] * r, a[1] + u[1] * r), (b[0] - u[0] * r, b[1] - u[1] * r), r)


def ellipse(pts: Sequence[Point], sides: int = 0) -> List[Shape]:
    """Centre, the end of one axis, then a point for the other axis. Made of short straight pieces."""
    c, m = pts[0], pts[1]
    major = dist(c, m)
    if major <= TOL:
        return []
    if len(pts) < 3:
        return [Line((2 * c[0] - m[0], 2 * c[1] - m[1]), m)]
    minor = abs(_off_line(c, m, pts[2]))
    if minor <= TOL:
        return []
    u = _unit(c, m)
    ring = []
    for k in range(ELLIPSE_PIECES):
        x, y = major * math.cos(TAU * k / ELLIPSE_PIECES), minor * math.sin(TAU * k / ELLIPSE_PIECES)
        ring.append((c[0] + x * u[0] - y * u[1], c[1] + x * u[1] + y * u[0]))
    return _loop(ring)


# tool -> (clicks needed, builder)
DRAW: Dict[str, Tuple[int, Callable[..., List[Shape]]]] = {
    "midline": (2, midline),
    "rectc": (2, rect_centre),
    "rect3": (3, rect_3pt),
    "circle2": (2, circle_2pt),
    "circle3": (3, circle_3pt),
    "arcc": (3, arc_centre),
    "polygon": (2, polygon_circumscribed),
    "polygon_in": (2, polygon_inscribed),
    "slot": (3, slot_centres),
    "slot_overall": (3, slot_overall),
    "ellipse": (3, ellipse),
}
