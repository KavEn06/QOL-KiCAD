"""The sketch itself: a list of shapes plus the editing operations. No GUI code.

Coordinates are floats in nanometres, y down, the same as the board.
"""

from __future__ import annotations

import math
from dataclasses import replace
from typing import Iterable, List, Optional, Sequence, Tuple

from ..geom import TAU, Arc, Line, Point, Shape, dist, intersections, param_of, sample
from ..outline import fillet_all

TOL = 1000.0  # 1 um: ends closer than this are joined
FAR = 1e12  # 1 km: long enough to stand in for an infinite line


def reverse(s: Shape) -> Shape:
    if isinstance(s, Line):
        return replace(s, a=s.b, b=s.a)
    return replace(s, a0=s.a0 + s.sweep, sweep=-s.sweep)


def end_of(s: Shape, end: int) -> Point:
    return s.end if end else s.start


def with_end(s: Shape, end: int, p: Point) -> Shape:
    """Stretch ``s`` so one end sits at ``p`` (arcs keep their sweep angle)."""
    return s.with_ends(s.start, p) if end else s.with_ends(p, s.end)


def carrier(s: Shape) -> Shape:
    """The infinite line or full circle a shape lies on."""
    if isinstance(s, Line):
        length = s.length or 1.0
        ux, uy = (s.b[0] - s.a[0]) / length, (s.b[1] - s.a[1]) / length
        return Line((s.a[0] - ux * FAR, s.a[1] - uy * FAR), (s.b[0] + ux * FAR, s.b[1] + uy * FAR))
    return Arc.circle(s.c, s.r)


def on_carrier(s: Shape, end: int, p: Point) -> Shape:
    """Move one end to ``p`` along the shape's own line or circle."""
    if isinstance(s, Line):
        return with_end(s, end, p)
    ang = math.atan2(p[1] - s.c[1], p[0] - s.c[0])
    if end:
        sweep = (ang - s.a0) % TAU if s.sweep > 0 else -((s.a0 - ang) % TAU)
        return replace(s, sweep=sweep or s.sweep)
    a1 = s.a0 + s.sweep
    sweep = (a1 - ang) % TAU if s.sweep > 0 else -((ang - a1) % TAU)
    return replace(s, a0=ang, sweep=sweep or s.sweep)


def nearest_on(s: Shape, p: Point) -> Point:
    if isinstance(s, Line):
        dx, dy = s.b[0] - s.a[0], s.b[1] - s.a[1]
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 == 0 else max(0.0, min(1.0, ((p[0] - s.a[0]) * dx + (p[1] - s.a[1]) * dy) / l2))
        return s.point_at(t)
    d = dist(s.c, p)
    if d == 0:
        return s.start
    q = (s.c[0] + (p[0] - s.c[0]) * s.r / d, s.c[1] + (p[1] - s.c[1]) * s.r / d)
    if s.closed or param_of(s, q, TOL) is not None:
        return q
    return min((s.start, s.end), key=lambda e: dist(e, p))


def mirror_shape(s: Shape, a: Point, b: Point) -> Shape:
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy

    def m(p: Point) -> Point:
        t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2
        fx, fy = a[0] + dx * t, a[1] + dy * t
        return (2 * fx - p[0], 2 * fy - p[1])

    if isinstance(s, Line):
        out: Shape = Line(m(s.a), m(s.b))
    elif s.closed:
        out = Arc.circle(m(s.c), s.r)
    else:
        out = Arc.from_3pt(m(s.start), m(s.mid), m(s.end))
    return replace(out, construction=s.construction)


def rotate_shape(s: Shape, c: Point, angle: float) -> Shape:
    """Turn ``s`` about ``c`` by ``angle`` radians (positive is clockwise on screen, y points down)."""
    co, si = math.cos(angle), math.sin(angle)

    def r(p: Point) -> Point:
        x, y = p[0] - c[0], p[1] - c[1]
        return (c[0] + x * co - y * si, c[1] + x * si + y * co)

    if isinstance(s, Line):
        return replace(s, a=r(s.a), b=r(s.b))
    return replace(s, c=r(s.c), a0=s.a0 + angle)


def scale_shape(s: Shape, c: Point, k: float) -> Shape:
    def z(p: Point) -> Point:
        return (c[0] + (p[0] - c[0]) * k, c[1] + (p[1] - c[1]) * k)

    if isinstance(s, Line):
        return replace(s, a=z(s.a), b=z(s.b))
    return replace(s, c=z(s.c), r=s.r * k)


def tangent_arc(prev: Shape, end: int, to: Point) -> Optional[Shape]:
    """Arc leaving ``prev`` at one of its ends, tangent to it, and ending at ``to``."""
    start = end_of(prev, end)
    if isinstance(prev, Line):
        other = end_of(prev, 1 - end)
        tx, ty = start[0] - other[0], start[1] - other[1]
    else:
        ang = prev.a0 + prev.sweep * end
        sign = (1 if prev.sweep > 0 else -1) * (1 if end else -1)
        tx, ty = -math.sin(ang) * sign, math.cos(ang) * sign
    tl = math.hypot(tx, ty)
    ex, ey = to[0] - start[0], to[1] - start[1]
    if tl == 0 or (ex == 0 and ey == 0):
        return None
    tx, ty = tx / tl, ty / tl
    nx, ny = -ty, tx
    den = 2 * (nx * ex + ny * ey)
    if abs(den) < 1e-9 * math.hypot(ex, ey):
        return Line(start, to)
    k = (ex * ex + ey * ey) / den
    c = (start[0] + nx * k, start[1] + ny * k)
    a0 = math.atan2(start[1] - c[1], start[0] - c[0])
    a1 = math.atan2(to[1] - c[1], to[0] - c[0])
    # travelling along the tangent turns towards the centre
    sweep = (a1 - a0) % TAU if k > 0 else -((a0 - a1) % TAU)
    return Arc(c, abs(k), a0, sweep)


class Sketch:
    def __init__(self, shapes: Iterable[Shape] = (), reference: Iterable[Shape] = ()):
        self.shapes: List[Shape] = list(shapes)
        self.reference: List[Shape] = list(reference)  # shown and snapped to, never edited
        self._undo: List[List[Shape]] = []
        self._redo: List[List[Shape]] = []

    # -- undo ---------------------------------------------------------------
    def checkpoint(self) -> None:
        """Call before a change; the state at this moment becomes one undo step."""
        self._undo.append(list(self.shapes))
        self._redo.clear()

    def discard_checkpoint(self) -> None:
        if self._undo:
            self.shapes = self._undo.pop()

    def undo(self) -> bool:
        if not self._undo:
            return False
        self._redo.append(self.shapes)
        self.shapes = self._undo.pop()
        return True

    def redo(self) -> bool:
        if not self._redo:
            return False
        self._undo.append(self.shapes)
        self.shapes = self._redo.pop()
        return True

    # -- queries ------------------------------------------------------------
    def pick(self, p: Point, tol: float) -> Optional[int]:
        best, best_d = None, tol
        for i, s in enumerate(self.shapes):
            d = dist(nearest_on(s, p), p)
            if d <= best_d:
                best, best_d = i, d
        return best

    def pick_end(self, p: Point, tol: float) -> Optional[Tuple[int, int]]:
        best, best_d = None, tol
        for i, s in enumerate(self.shapes):
            if s.closed:
                continue
            for end in (0, 1):
                d = dist(end_of(s, end), p)
                if d <= best_d:
                    best, best_d = (i, end), d
        return best

    def joined(self, p: Point, tol: float = TOL) -> List[Tuple[int, int]]:
        return [
            (i, end)
            for i, s in enumerate(self.shapes)
            if not s.closed
            for end in (0, 1)
            if dist(end_of(s, end), p) <= tol
        ]

    def in_box(self, a: Point, b: Point) -> List[int]:
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        return [
            i
            for i, s in enumerate(self.shapes)
            if all(x0 <= x <= x1 and y0 <= y <= y1 for x, y in sample(s))
        ]

    def snap(self, p: Point, tol: float, grid: float = 0.0, skip: Sequence[int] = ()) -> Tuple[Point, str]:
        """Best point near ``p``: end, centre, middle, crossing, on a shape, then grid."""
        skipped = set(skip)
        mine = [s for i, s in enumerate(self.shapes) if i not in skipped]
        everything = mine + self.reference
        near = [
            s
            for s in everything
            if dist(nearest_on(s, p), p) <= tol or (isinstance(s, Arc) and dist(s.c, p) <= tol)
        ]
        cands: List[Tuple[int, float, Point, str]] = []

        def add(rank: int, q: Point, kind: str) -> None:
            d = dist(p, q)
            if d <= tol:
                cands.append((rank, d, q, kind))

        for s in near:
            if not s.closed:
                add(0, s.start, "end")
                add(0, s.end, "end")
                add(2, s.mid, "middle")
            if isinstance(s, Arc):
                add(1, s.c, "centre")
        for i, s1 in enumerate(near):
            for s2 in near[i + 1 :]:
                for q in intersections(s1, s2, TOL):
                    add(1, q, "crossing")
        if cands:
            _, _, q, kind = min(cands, key=lambda c: (c[0], c[1]))
            return q, kind
        on = [q for q in (nearest_on(s, p) for s in near) if dist(p, q) <= tol]
        if on:
            return min(on, key=lambda q: dist(p, q)), "on edge"
        if grid > 0:
            return (round(p[0] / grid) * grid, round(p[1] / grid) * grid), "grid"
        return p, ""

    def infer(self, p: Point, a: Point, tol: float, skip: Sequence[int] = ()) -> Optional[Tuple[Point, str]]:
        """Where a line drawn from ``a`` towards ``p`` becomes tangent or perpendicular to a shape."""
        skipped = set(skip)
        shapes = [s for i, s in enumerate(self.shapes) if i not in skipped] + self.reference
        cands: List[Tuple[float, Point, str]] = []

        def add(q: Point, kind: str) -> None:
            if dist(q, p) <= tol and dist(q, a) > tol:
                cands.append((dist(q, p), q, kind))

        for s in shapes:
            at_start = dist(nearest_on(s, a), a) <= TOL
            if at_start:
                # leaving a shape: square off a line, along the tangent of a circle
                if isinstance(s, Line):
                    ux, uy = -(s.b[1] - s.a[1]) / s.length, (s.b[0] - s.a[0]) / s.length
                    kind = "perpendicular"
                else:
                    ux, uy = -(a[1] - s.c[1]) / s.r, (a[0] - s.c[0]) / s.r
                    kind = "tangent"
                k = (p[0] - a[0]) * ux + (p[1] - a[1]) * uy
                add((a[0] + ux * k, a[1] + uy * k), kind)
                continue
            if dist(nearest_on(s, p), p) > tol:
                continue
            if isinstance(s, Line):
                dx, dy = s.b[0] - s.a[0], s.b[1] - s.a[1]
                t = ((a[0] - s.a[0]) * dx + (a[1] - s.a[1]) * dy) / (dx * dx + dy * dy)
                if 0.0 <= t <= 1.0:
                    add(s.point_at(t), "perpendicular")
                continue
            d = dist(a, s.c)
            if d <= s.r + TOL:
                continue
            base, phi = math.atan2(a[1] - s.c[1], a[0] - s.c[0]), math.acos(s.r / d)
            for ang in (base + phi, base - phi):
                q = (s.c[0] + s.r * math.cos(ang), s.c[1] + s.r * math.sin(ang))
                if s.closed or param_of(s, q, TOL) is not None:
                    add(q, "tangent")
        if not cands:
            return None
        _, q, kind = min(cands, key=lambda c: c[0])
        return q, kind

    def key_points(self, skip: Sequence[int] = ()) -> List[Point]:
        """Ends and centres, the points a cursor can line up with."""
        skipped = set(skip)
        out: List[Point] = []
        for s in [s for i, s in enumerate(self.shapes) if i not in skipped] + self.reference:
            if isinstance(s, Arc):
                out.append(s.c)
            if not s.closed:
                out.extend((s.start, s.end))
        return out

    # -- basic edits (callers take the checkpoint) ----------------------------
    def add(self, shapes: Iterable[Shape]) -> List[int]:
        start = len(self.shapes)
        self.shapes.extend(s for s in shapes if s.closed or s.length > TOL)
        return list(range(start, len(self.shapes)))

    def delete(self, indices: Iterable[int]) -> None:
        drop = set(indices)
        self.shapes = [s for i, s in enumerate(self.shapes) if i not in drop]

    @staticmethod
    def moved_from(base: Sequence[Shape], indices: Iterable[int], dx: float, dy: float) -> List[Shape]:
        """``base`` with some shapes moved; ends of other shapes joined to them follow."""
        sel = set(indices)
        out = list(base)
        moved_ends = [end_of(base[i], e) for i in sel if not base[i].closed for e in (0, 1)]
        for i in sel:
            out[i] = base[i].moved(dx, dy)
        for i, s in enumerate(base):
            if i in sel or s.closed:
                continue
            for end in (0, 1):
                p = end_of(out[i], end)
                if any(dist(p, q) <= TOL for q in moved_ends):
                    out[i] = with_end(out[i], end, (p[0] + dx, p[1] + dy))
        return out

    @staticmethod
    def dragged_from(base: Sequence[Shape], at: Point, to: Point) -> List[Shape]:
        """``base`` with every shape end at ``at`` moved to ``to``."""
        out = list(base)
        for i, s in enumerate(base):
            if s.closed:
                continue
            for end in (0, 1):
                if dist(end_of(s, end), at) <= TOL:
                    out[i] = with_end(out[i], end, to)
        return out

    # -- tools ----------------------------------------------------------------
    def _cut_params(self, i: int) -> List[float]:
        s = self.shapes[i]
        ts: List[float] = []
        for j, o in enumerate(self.shapes):
            if j == i:
                continue
            for q in intersections(s, o, TOL):
                u = param_of(s, q, TOL)
                if u is not None:
                    ts.append(u)
        return sorted(ts)

    def trim_at(self, p: Point, tol: float) -> bool:
        """Remove the piece under ``p``, up to the nearest crossings on each side."""
        i = self.pick(p, tol)
        if i is None:
            return False
        s = self.shapes[i]
        u = param_of(s, nearest_on(s, p), TOL)
        if u is None:
            return False
        eps = TOL / max(s.length, 1.0)
        cuts = [t for t in self._cut_params(i)]
        if s.closed:
            cuts = sorted({round(t % 1.0, 12) for t in cuts})
            if len(cuts) < 2:
                self.delete([i])
                return True
            after = next((t for t in cuts if t > u), cuts[0] + 1.0)
            before = max((t for t in cuts if t <= u), default=cuts[-1] - 1.0)
            keep = replace(s, a0=s.a0 + s.sweep * after, sweep=s.sweep * (1.0 - (after - before)))
            self.shapes[i] = keep
            return True
        before = max((t for t in cuts if t < u - eps), default=None)
        after = min((t for t in cuts if t > u + eps), default=None)
        pieces: List[Shape] = []
        if before is not None and before > eps:
            pieces.append(s.sub(0.0, before))
        if after is not None and after < 1 - eps:
            pieces.append(s.sub(after, 1.0))
        self.shapes[i : i + 1] = pieces
        return True

    def break_at(self, p: Point, tol: float) -> bool:
        """Split the edge under ``p`` at the nearest crossing on each side, or at ``p`` if nothing crosses it."""
        i = self.pick(p, tol)
        if i is None:
            return False
        s = self.shapes[i]
        u = param_of(s, nearest_on(s, p), TOL)
        if u is None:
            return False
        cuts = self._cut_params(i)
        if s.closed:
            cuts = sorted({round(t % 1.0, 12) for t in cuts})
            if len(cuts) < 2:
                return False
            ring = cuts + [cuts[0] + 1.0]
            self.shapes[i : i + 1] = [
                replace(s, a0=s.a0 + s.sweep * t0, sweep=s.sweep * (t1 - t0)) for t0, t1 in zip(ring, ring[1:])
            ]
            return True
        eps = TOL / max(s.length, 1.0)
        inner = [t for t in cuts if eps < t < 1 - eps]
        before = max((t for t in inner if t <= u + eps), default=None)  # a crossing under the click counts
        after = min((t for t in inner if t >= u - eps), default=None)
        if before is not None and after is not None and abs(after - before) <= 2 * eps:
            after = None  # one crossing under the click, found twice with rounding noise
        at = sorted(t for t in (before, after) if t is not None) or [u]
        at = [t for t in at if eps < t < 1 - eps]
        if not at:
            return False
        marks = [0.0] + at + [1.0]
        self.shapes[i : i + 1] = [s.sub(t0, t1) for t0, t1 in zip(marks, marks[1:])]
        return True

    # -- constraints, applied once: the edge is moved now and nothing is remembered ------
    def _turn(self, i: int, d: Point, near: Point, ref: Optional[int] = None) -> bool:
        """Point line ``i`` along ``d`` keeping its length. The end nearer ``near`` moves; joined ends follow.

        An end joined to edge ``ref`` stays put, so the edge being matched is not changed.
        """
        s = self.shapes[i]
        if not isinstance(s, Line) or s.length <= TOL:
            return False
        end = 0 if dist(s.a, near) < dist(s.b, near) else 1
        if ref is not None:
            r = self.shapes[ref]
            held = [k for k in (0, 1) if any(dist(end_of(s, k), q) <= TOL for q in (r.start, r.end))]
            if len(held) == 2:
                return False
            if held:
                end = 1 - held[0]
        pivot, old = end_of(s, 1 - end), end_of(s, end)
        if (old[0] - pivot[0]) * d[0] + (old[1] - pivot[1]) * d[1] < 0:
            d = (-d[0], -d[1])
        to = (pivot[0] + d[0] * s.length, pivot[1] + d[1] * s.length)
        if dist(to, old) > TOL:
            self.shapes = self.dragged_from(self.shapes, old, to)
        return True

    def make_level(self, i: int, near: Point) -> bool:
        """Make a line horizontal or vertical, whichever is closer."""
        s = self.shapes[i]
        if not isinstance(s, Line):
            return False
        flat = abs(s.b[0] - s.a[0]) >= abs(s.b[1] - s.a[1])
        return self._turn(i, (1.0, 0.0) if flat else (0.0, 1.0), near)

    def make_parallel(self, ref: int, i: int, near: Point, square: bool = False) -> bool:
        """Turn line ``i`` parallel (or, with ``square``, perpendicular) to line ``ref``."""
        r = self.shapes[ref]
        if ref == i or not isinstance(r, Line) or r.length <= TOL:
            return False
        d = ((r.b[0] - r.a[0]) / r.length, (r.b[1] - r.a[1]) / r.length)
        return self._turn(i, (-d[1], d[0]) if square else d, near, ref)

    def make_equal(self, ref: int, i: int) -> bool:
        """Give line ``i`` the length of line ``ref``, or arc ``i`` the radius of arc ``ref``."""
        r, s = self.shapes[ref], self.shapes[i]
        if ref == i:
            return False
        if isinstance(r, Line) and isinstance(s, Line):
            return self.set_length(i, r.length)
        if isinstance(r, Arc) and isinstance(s, Arc):
            return self.set_radius(i, r.r)
        return False

    def make_collinear(self, ref: int, i: int) -> bool:
        """Move line ``i`` onto the line through ``ref``; joined ends follow."""
        r, s = self.shapes[ref], self.shapes[i]
        if ref == i or not isinstance(r, Line) or not isinstance(s, Line) or r.length <= TOL:
            return False
        d = ((r.b[0] - r.a[0]) / r.length, (r.b[1] - r.a[1]) / r.length)

        def onto(p: Point) -> Point:
            t = (p[0] - r.a[0]) * d[0] + (p[1] - r.a[1]) * d[1]
            return (r.a[0] + d[0] * t, r.a[1] + d[1] * t)

        a, b = onto(s.a), onto(s.b)
        if dist(a, b) <= TOL:  # at a right angle: turn it about its middle instead
            m, h = onto(((s.a[0] + s.b[0]) / 2, (s.a[1] + s.b[1]) / 2)), s.length / 2
            a, b = (m[0] - d[0] * h, m[1] - d[1] * h), (m[0] + d[0] * h, m[1] + d[1] * h)
        out = self.dragged_from(self.shapes, s.a, a)
        self.shapes = self.dragged_from(out, s.b, b)
        return True

    def make_concentric(self, ref: int, i: int) -> bool:
        """Move arc or circle ``i`` so it shares its centre with ``ref``; joined ends follow."""
        r, s = self.shapes[ref], self.shapes[i]
        if ref == i or not isinstance(r, Arc) or not isinstance(s, Arc):
            return False
        self.shapes = self.moved_from(self.shapes, [i], r.c[0] - s.c[0], r.c[1] - s.c[1])
        return True

    def extend_at(self, p: Point, tol: float) -> bool:
        """Lengthen the end nearest ``p`` to the next shape it would hit."""
        i = self.pick(p, tol)
        if i is None or self.shapes[i].closed:
            return False
        s = self.shapes[i]
        end = 1 if dist(p, s.end) <= dist(p, s.start) else 0
        tip = end_of(s, end)
        full = carrier(s)
        best, best_d = None, None
        for j, o in enumerate(self.shapes):
            if j == i:
                continue
            for q in intersections(full, o, TOL):
                if param_of(s, q, TOL) is not None:
                    continue  # already on the shape
                if isinstance(s, Line):
                    other = end_of(s, 1 - end)
                    if (q[0] - tip[0]) * (tip[0] - other[0]) + (q[1] - tip[1]) * (tip[1] - other[1]) <= 0:
                        continue  # behind this end
                    d = dist(q, tip)
                else:
                    d = abs(on_carrier(s, end, q).sweep)
                if best_d is None or d < best_d:
                    best, best_d = q, d
        if best is None:
            return False
        self.shapes[i] = on_carrier(s, end, best)
        return True

    def _corner(self, p: Point, tol: float) -> Optional[Tuple[int, int]]:
        hit = self.pick_end(p, tol)
        if hit is None:
            return None
        at = end_of(self.shapes[hit[0]], hit[1])
        idx = sorted({i for i, _ in self.joined(at)})
        if len(idx) != 2:
            return None
        return idx[0], idx[1]

    def _meeting(
        self, i: int, j: int, pi: Point, pj: Point, corner: Optional[Point] = None
    ) -> Optional[Tuple[Shape, Shape, Point]]:
        """Lines ``i`` and ``j`` cut or lengthened to where they cross, keeping the sides clicked at ``pi``/``pj``.

        With ``corner`` (where the two already join) that point is used as the crossing.
        """
        if i == j or not all(0 <= k < len(self.shapes) for k in (i, j)):
            return None
        if not all(isinstance(self.shapes[k], Line) for k in (i, j)):
            return self._meeting_curved(i, j, pi, pj, corner)
        (a, b), (c, d) = (self.shapes[i].a, self.shapes[i].b), (self.shapes[j].a, self.shapes[j].b)
        den = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0])
        if abs(den) <= 1e-9 * dist(a, b) * dist(c, d):
            return None  # parallel
        t = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / den
        x = corner if corner is not None else (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
        out = []
        for k, click in ((i, pi), (j, pj)):
            s = self.shapes[k]
            d0, d1 = dist(s.a, x), dist(s.b, x)
            if corner is None and d0 > TOL and d1 > TOL and abs(d0 + d1 - s.length) <= TOL:
                # the lines cross inside this one: keep the side that was clicked
                side = (click[0] - x[0]) * (s.a[0] - x[0]) + (click[1] - x[1]) * (s.a[1] - x[1])
                end = 1 if side > 0 else 0
            else:
                end = 0 if d0 < d1 else 1
            out.append(with_end(s, end, x))
        return out[0], out[1], x

    def _meeting_curved(
        self, i: int, j: int, pi: Point, pj: Point, corner: Optional[Point]
    ) -> Optional[Tuple[Shape, Shape, Point]]:
        """``_meeting`` when an arc or circle is involved. A full circle is left whole."""
        si, sj = self.shapes[i], self.shapes[j]
        if corner is not None:
            x = corner
        else:
            found = intersections(carrier(si), carrier(sj), TOL)
            if not found:
                return None
            x = min(found, key=lambda q: dist(q, pi) + dist(q, pj))
        out = []
        for s, click in ((si, pi), (sj, pj)):
            if s.closed:
                out.append(s)
                continue
            t = param_of(s, x, TOL)
            inside = t is not None and dist(s.start, x) > TOL and dist(s.end, x) > TOL
            if corner is None and inside:
                # the edges cross inside this one: keep the side that was clicked
                tc = param_of(s, nearest_on(s, click), TOL)
                end = 0 if tc is not None and tc > t else 1
            else:
                end = 0 if dist(s.start, x) < dist(s.end, x) else 1
            cut = on_carrier(s, end, x)
            if dist(end_of(cut, end), x) > TOL:
                return None
            out.append(cut)
        return out[0], out[1], x

    @staticmethod
    def _fillet_curved(s1: Shape, s2: Shape, x: Point, pi: Point, pj: Point, radius: float) -> Optional[List[Shape]]:
        """Round the corner at ``x`` between two shapes that end there, at least one of them curved."""

        def offsets(s: Shape) -> List[Shape]:
            if isinstance(s, Line):
                c = carrier(s)
                nx, ny = -(s.b[1] - s.a[1]) / s.length * radius, (s.b[0] - s.a[0]) / s.length * radius
                return [c.moved(nx, ny), c.moved(-nx, -ny)]
            return [Arc.circle(s.c, r) for r in (s.r + radius, s.r - radius) if r > TOL]

        def touch(s: Shape, c: Point) -> Optional[Point]:
            """Where a circle of ``radius`` around ``c`` touches the shape's line or circle."""
            if isinstance(s, Line):
                t = ((c[0] - s.a[0]) * (s.b[0] - s.a[0]) + (c[1] - s.a[1]) * (s.b[1] - s.a[1])) / s.length**2
                return s.point_at(t)
            d = dist(s.c, c)
            return None if d <= TOL else (s.c[0] + (c[0] - s.c[0]) * s.r / d, s.c[1] + (c[1] - s.c[1]) * s.r / d)

        def shorten(s: Shape, t: Point) -> Optional[Shape]:
            """``s`` with its end at the corner pulled back to ``t``; None if ``t`` is not on it."""
            if s.closed:
                return s
            k = param_of(s, t, TOL)
            if k is None:
                return None
            end = 0 if dist(s.start, x) < dist(s.end, x) else 1
            new = s.sub(k, 1.0) if end == 0 else s.sub(0.0, k)
            return new if new.length > TOL else None

        if any(isinstance(s, Line) and s.length <= TOL for s in (s1, s2)):
            return None
        best = None
        for o1 in offsets(s1):
            for o2 in offsets(s2):
                for c in intersections(o1, o2, TOL):
                    t1, t2 = touch(s1, c), touch(s2, c)
                    if t1 is None or t2 is None or dist(t1, t2) <= TOL:
                        continue
                    n1, n2 = shorten(s1, t1), shorten(s2, t2)
                    if n1 is None or n2 is None:
                        continue
                    arc = Arc.from_center(c, t1, t2)
                    turns = [arc]
                    if abs(abs(arc.sweep) - math.pi) < 1e-6:
                        turns.append(replace(arc, sweep=-arc.sweep))  # a half turn can go either way round
                    # the fillet must carry on from each edge, not double back along it
                    turns = [
                        f
                        for f in turns
                        if (n1.closed or _dot(_leaving(n1, 0 if dist(n1.start, t1) <= TOL else 1), _leaving(f, 0)) <= 0)
                        and (n2.closed or _dot(_leaving(n2, 0 if dist(n2.start, t2) <= TOL else 1), _leaving(f, 1)) <= 0)
                    ]
                    if not turns:
                        continue
                    arc = turns[0]
                    score = dist(c, pi) + dist(c, pj)
                    if best is None or score < best[0]:
                        best = (score, [n1, n2, arc])
        return best[1] if best else None

    def fillet_shapes(
        self, i: int, j: int, pi: Point, pj: Point, radius: float, corner: Optional[Point] = None
    ) -> Optional[List[Shape]]:
        """What edges ``i`` and ``j`` become when the corner between them is rounded, or None."""
        met = self._meeting(i, j, pi, pj, corner)
        if met is None or radius <= 0:
            return None
        if not all(isinstance(s, Line) for s in met[:2]):
            out = self._fillet_curved(met[0], met[1], met[2], pi, pj, radius)
            return _as_guides(out, met[:2]) if out else None
        out, done, _ = fillet_all([met[0], met[1]], radius, TOL)
        return _as_guides(out, met[:2]) if done else None

    def chamfer_shapes(
        self, i: int, j: int, pi: Point, pj: Point, size: float, corner: Optional[Point] = None
    ) -> Optional[List[Shape]]:
        """What edges ``i`` and ``j`` become when the corner between them is cut ``size`` back, or None.

        On an arc ``size`` is measured along the arc. A full circle has no corner to cut.
        """
        met = self._meeting(i, j, pi, pj, corner)
        if met is None or size <= 0:
            return None
        at = met[2]
        new, tips = [], []
        for s in met[:2]:
            if s.closed or s.length <= size + TOL:
                return None
            end = 0 if dist(s.start, at) <= TOL else 1
            t = size / s.length
            cut = s.sub(t, 1.0) if end == 0 else s.sub(0.0, 1.0 - t)
            new.append(cut)
            tips.append(end_of(cut, end))
        return _as_guides(new + [Line(tips[0], tips[1])], met[:2])

    def corner_shapes(
        self, kind: str, i: int, j: int, pi: Point, pj: Point, value: float, corner: Optional[Point] = None
    ) -> Optional[List[Shape]]:
        make = self.fillet_shapes if kind == "fillet" else self.chamfer_shapes
        return make(i, j, pi, pj, value, corner)

    def replace_pair(self, i: int, j: int, shapes: Sequence[Shape]) -> None:
        self.delete((i, j))
        self.shapes.extend(shapes)

    def corner_pair(self, p: Point, tol: float) -> Optional[Tuple[int, int, Point]]:
        """The two edges that meet at the corner near ``p``, and the corner point."""
        pair = self._corner(p, tol)
        if pair is None:
            return None
        hit = self.pick_end(p, tol)
        return pair[0], pair[1], end_of(self.shapes[hit[0]], hit[1])

    def fillet_at(self, p: Point, radius: float, tol: float) -> bool:
        """Round the corner nearest ``p`` where two edges meet."""
        return self._corner_at("fillet", p, radius, tol)

    def chamfer_at(self, p: Point, size: float, tol: float) -> bool:
        """Cut the corner nearest ``p`` with a straight line ``size`` back from it."""
        return self._corner_at("chamfer", p, size, tol)

    def _corner_at(self, kind: str, p: Point, value: float, tol: float) -> bool:
        pair = self.corner_pair(p, tol)
        if pair is None:
            return False
        i, j, at = pair
        out = self.corner_shapes(kind, i, j, at, at, value, at)
        if out is None:
            return False
        self.replace_pair(i, j, out)
        return True

    def _chain(self, indices: Sequence[int]) -> List[Shape]:
        """Selected open shapes ordered and turned so each one starts where the last ended."""
        left = [self.shapes[i] for i in indices if not self.shapes[i].closed]
        if not left:
            return []
        chain = [left.pop(0)]
        grew = True
        while left and grew:
            grew = False
            for k, s in enumerate(left):
                for cand in (s, reverse(s)):
                    if dist(cand.start, chain[-1].end) <= TOL:
                        chain.append(cand)
                    elif dist(cand.end, chain[0].start) <= TOL:
                        chain.insert(0, cand)
                    else:
                        continue
                    left.pop(k)
                    grew = True
                    break
                if grew:
                    break
        return chain

    def offset(self, indices: Sequence[int], distance: float, side: Point) -> List[int]:
        """Copy the selected shapes ``distance`` away, on the side where ``side`` is."""
        if distance <= 0:
            return []
        created: List[Shape] = []
        for i in indices:
            s = self.shapes[i]
            if s.closed:
                r = s.r + distance if dist(side, s.c) > s.r else s.r - distance
                if r > TOL:
                    created.append(replace(s, r=r, ref=None))
        chain = self._chain(indices)
        if chain:
            near = min(chain, key=lambda s: dist(nearest_on(s, side), side))
            q = nearest_on(near, side)
            sign = 1.0 if _left_of(near, q, side) else -1.0
            moved: List[Shape] = []
            for s in chain:
                o = _offset_left(s, distance * sign)
                if o is not None:
                    moved.append(o)
            closed = len(chain) > 1 and dist(chain[0].start, chain[-1].end) <= TOL
            pairs = list(zip(range(len(moved) - 1), range(1, len(moved))))
            if closed and len(moved) == len(chain):
                pairs.append((len(moved) - 1, 0))
            for a, b in pairs:
                target = moved[a].end
                hits = intersections(carrier(moved[a]), carrier(moved[b]), TOL)
                if hits:
                    q = min(hits, key=lambda h: dist(h, target))
                    moved[a] = on_carrier(moved[a], 1, q)
                    moved[b] = on_carrier(moved[b], 0, q)
            created.extend(moved)
        return self.add(created)

    def mirror(self, indices: Sequence[int], a: Point, b: Point, copy: bool = True) -> List[int]:
        if dist(a, b) <= TOL:
            return []
        new = [mirror_shape(self.shapes[i], a, b) for i in indices]
        if not copy:
            self.delete(indices)
        return self.add(new)

    def set_length(self, i: int, length: float) -> bool:
        """Set a line's length keeping its start and direction; joined ends follow."""
        s = self.shapes[i]
        if not isinstance(s, Line) or length <= TOL or s.length == 0:
            return False
        k = length / s.length
        to = (s.a[0] + (s.b[0] - s.a[0]) * k, s.a[1] + (s.b[1] - s.a[1]) * k)
        self.shapes = self.dragged_from(self.shapes, s.b, to)
        return True

    def set_radius(self, i: int, radius: float) -> bool:
        """Set a circle's or arc's radius. An arc keeps its ends and changes its bulge."""
        s = self.shapes[i]
        if not isinstance(s, Arc) or radius <= TOL:
            return False
        if s.closed:
            self.shapes[i] = replace(s, r=radius)
            return True
        chord = dist(s.start, s.end)
        if radius < chord / 2:
            return False
        half = math.asin(min(1.0, chord / (2 * radius)))
        sweep = 2 * half if abs(s.sweep) <= math.pi else TAU - 2 * half
        bent = replace(s, sweep=math.copysign(sweep, s.sweep)).with_ends(s.start, s.end)
        self.shapes[i] = bent
        return True


def _left_of(s: Shape, q: Point, p: Point) -> bool:
    """Is ``p`` on the left of ``s`` (looking from start to end) near its point ``q``?"""
    if isinstance(s, Line):
        return (s.b[0] - s.a[0]) * (p[1] - s.a[1]) - (s.b[1] - s.a[1]) * (p[0] - s.a[0]) > 0
    inside = dist(p, s.c) < s.r
    return inside if s.sweep > 0 else not inside


def _dot(u: Point, v: Point) -> float:
    return u[0] * v[0] + u[1] * v[1]


def _leaving(s: Shape, end: int) -> Point:
    """Unit direction pointing away from ``s`` past its start (0) or its end (1)."""
    if isinstance(s, Line):
        d = ((s.b[0] - s.a[0]) / s.length, (s.b[1] - s.a[1]) / s.length)
    else:
        a = s.a0 + s.sweep * end
        k = 1.0 if s.sweep > 0 else -1.0
        d = (-math.sin(a) * k, math.cos(a) * k)
    return d if end else (-d[0], -d[1])


def _as_guides(shapes: Sequence[Shape], sources: Sequence[Shape]) -> List[Shape]:
    """A corner made between two construction lines is construction too."""
    if all(s.construction for s in sources):
        return [replace(s, construction=True) for s in shapes]
    return list(shapes)


def _offset_left(s: Shape, d: float) -> Optional[Shape]:
    if isinstance(s, Line):
        length = s.length
        if length == 0:
            return None
        nx, ny = -(s.b[1] - s.a[1]) / length, (s.b[0] - s.a[0]) / length
        return Line((s.a[0] + nx * d, s.a[1] + ny * d), (s.b[0] + nx * d, s.b[1] + ny * d), construction=s.construction)
    r = s.r - d if s.sweep > 0 else s.r + d
    return Arc(s.c, r, s.a0, s.sweep, construction=s.construction) if r > TOL else None
