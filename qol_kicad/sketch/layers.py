"""The colour KiCad draws each board layer in: the user's PCB editor theme, else KiCad's default theme."""

from __future__ import annotations

import json
import os
import re
import sys
from typing import Dict, Optional, Tuple

RGB = Tuple[int, int, int]

# KiCad's default theme, by the layer name the Sketch window shows
DEFAULTS: Dict[str, RGB] = {
    "F.Cu": (200, 52, 52),
    "B.Cu": (77, 127, 196),
    "F.Adhes": (132, 0, 132),
    "B.Adhes": (0, 0, 132),
    "F.Paste": (180, 160, 154),
    "B.Paste": (0, 194, 194),
    "F.SilkS": (242, 237, 161),
    "B.SilkS": (232, 178, 167),
    "F.Mask": (216, 100, 255),
    "B.Mask": (2, 255, 238),
    "Dwgs.User": (194, 194, 194),
    "Cmts.User": (89, 148, 220),
    "Eco1.User": (180, 219, 210),
    "Eco2.User": (216, 200, 82),
    "Edge.Cuts": (208, 210, 205),
    "Margin": (255, 38, 226),
    "F.CrtYd": (255, 38, 226),
    "B.CrtYd": (38, 233, 255),
    "F.Fab": (175, 175, 175),
    "B.Fab": (88, 93, 132),
}
OTHER: RGB = (194, 194, 194)  # anything unknown
# In1.Cu to In30.Cu
INNER_COPPER: Tuple[RGB, ...] = (
    (127, 200, 127), (206, 125, 44), (79, 203, 203), (219, 98, 139), (167, 165, 198), (40, 204, 217),
    (232, 178, 167), (242, 237, 161), (141, 203, 129), (237, 124, 51), (91, 195, 235), (247, 111, 142),
    (167, 165, 198), (40, 204, 217), (232, 178, 167), (242, 237, 161), (237, 124, 51), (91, 195, 235),
    (247, 111, 142), (167, 165, 198), (40, 204, 217), (232, 178, 167), (242, 237, 161), (237, 124, 51),
    (91, 195, 235), (247, 111, 142), (167, 165, 198), (40, 204, 217), (232, 178, 167), (242, 237, 161),
)  # fmt: skip
USER_CYCLE: Tuple[RGB, ...] = ((194, 194, 194), (89, 148, 220), (180, 219, 210), (216, 200, 82))  # User.1, User.2, ...
USER_9: RGB = (232, 178, 167)  # the one User.N outside the cycle


def default_colour(layer: str) -> RGB:
    """A layer's colour in KiCad's default theme."""
    numbered = re.fullmatch(r"(In(\d+)\.Cu|User\.(\d+))", layer)
    if numbered and numbered.group(2):
        n = int(numbered.group(2))
        return INNER_COPPER[n - 1] if 1 <= n <= len(INNER_COPPER) else OTHER
    if numbered:
        n = int(numbered.group(3))
        return USER_9 if n == 9 else USER_CYCLE[(n - 1) % 4] if n >= 1 else OTHER
    return DEFAULTS.get(layer, OTHER)


def theme_key(layer: str) -> Tuple[str, ...]:
    """Where a layer's colour sits under "board" in a KiCad colour theme file."""
    copper = re.fullmatch(r"(F|B|In\d+)\.Cu", layer)
    if copper:
        return ("copper", copper.group(1).lower())
    return (layer.lower().replace(".", "_"),)


def parse_colour(text: str) -> Optional[RGB]:
    m = re.fullmatch(r"\s*rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,[^)]*)?\)\s*", str(text))
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def config_dir(version: str = "") -> Optional[str]:
    """The settings folder of KiCad ``version`` ("10.0"); without a version, the newest one on disk."""
    home = os.environ.get("KICAD_CONFIG_HOME")
    if home:
        base = home  # KiCad keeps its versioned folders directly in here
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Preferences/kicad")
    elif sys.platform == "win32":
        base = os.path.join(os.environ.get("APPDATA", ""), "kicad")
    else:
        base = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "kicad")
    if version:
        return os.path.join(base, version)
    try:
        versions = [v for v in os.listdir(base) if re.fullmatch(r"\d+\.\d+", v)]
    except OSError:
        return None
    if not versions:
        return None
    return os.path.join(base, max(versions, key=lambda v: tuple(int(n) for n in v.split("."))))


def user_theme(folder: Optional[str]) -> dict:
    """The "board" part of the PCB editor's chosen colour theme; empty for a built-in theme."""
    if not folder:
        return {}
    try:
        with open(os.path.join(folder, "pcbnew.json"), encoding="utf-8") as f:
            name = json.load(f)["appearance"]["color_theme"]
        # a theme of the user's is stored by name; an installed or system one by its full path
        path = name if name.endswith(".json") else os.path.join(folder, "colors", f"{name}.json")
        with open(path, encoding="utf-8") as f:
            board = json.load(f).get("board", {})
        return board if isinstance(board, dict) else {}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {}


def layer_colour(layer: str, theme: Optional[dict] = None) -> RGB:
    node = theme or {}
    for key in theme_key(layer):
        node = node.get(key) if isinstance(node, dict) else None
    return parse_colour(node) or default_colour(layer)
