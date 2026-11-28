"""Sketch data KiCad cannot hold, kept in a file next to the board.

Construction lines are not board items, so they are saved per group in
``<board>.qol-sketch.json`` and read back when the group is opened again.
"""

from __future__ import annotations

import json
import os
import tempfile
from typing import Dict, List, Optional, Sequence, Tuple

from ..geom import Arc, Line, Point, Shape, bbox


def split(shapes: Sequence[Shape]) -> Tuple[List[Shape], List[Shape]]:
    """(board shapes, construction lines)."""
    return [s for s in shapes if not s.construction], [s for s in shapes if s.construction]


def _centre(shapes: Sequence[Shape]) -> Optional[Point]:
    if not shapes:
        return None
    x0, y0, x1, y1 = bbox(list(shapes))
    return ((x0 + x1) / 2, (y0 + y1) / 2)


def _to_json(s: Shape) -> list:
    if isinstance(s, Line):
        return ["line", s.a[0], s.a[1], s.b[0], s.b[1]]
    return ["arc", s.c[0], s.c[1], s.r, s.a0, s.sweep]


def _from_json(v: list) -> Shape:
    if v[0] == "line":
        return Line((v[1], v[2]), (v[3], v[4]), construction=True)
    return Arc((v[1], v[2]), v[3], v[4], v[5], construction=True)


def _read(path: str) -> Dict[str, dict]:
    try:
        with open(path) as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _mode(path: str) -> int:
    """Permissions for the side file: what it had, or those of any newly made file."""
    try:
        return os.stat(path).st_mode & 0o777
    except OSError:
        mask = os.umask(0)
        os.umask(mask)
        return 0o666 & ~mask


def load(path: Optional[str], group_id: str, real: Sequence[Shape]) -> List[Shape]:
    """Construction lines saved for a group, moved along if the group was moved on the board."""
    entry = _read(path).get(group_id) if path else None
    if not entry:
        return []
    try:
        shapes = [_from_json(v) for v in entry["construction"]]
        was, now = entry.get("centre"), _centre(real)
        if was and now:
            shapes = [s.moved(now[0] - was[0], now[1] - was[1]) for s in shapes]
        return shapes
    except (KeyError, IndexError, TypeError, ValueError):
        return []


def save(path: Optional[str], group_id: str, shapes: Sequence[Shape]) -> bool:
    """Save a group's construction lines. False if they could not be kept."""
    real, construction = split(shapes)
    if not path:
        return not construction
    if os.path.exists(path) and not os.access(path, os.R_OK):
        return False  # saving over a file that cannot be read would drop the other groups' lines
    data = _read(path)
    if not construction:
        if group_id not in data:
            return True
        del data[group_id]
    else:
        data[group_id] = {"centre": _centre(real), "construction": [_to_json(s) for s in construction]}
    try:
        # a fresh temp file, moved into place: a failed write leaves the old file as it was
        fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path) or ".", prefix=".qol-sketch-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w") as f:
                json.dump(data, f, indent=1)
            os.chmod(tmp, _mode(path))  # mkstemp makes it owner-only
            os.replace(tmp, path)
        except BaseException:
            os.unlink(tmp)
            raise
    except OSError:
        return False
    return True
