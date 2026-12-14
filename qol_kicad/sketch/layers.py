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
OTHER: RGB = (194, 194, 194)  # User.N and anything unknown


def theme_key(layer: str) -> Tuple[str, ...]:
    """Where a layer's colour sits under "board" in a KiCad colour theme file."""
    copper = re.fullmatch(r"(F|B|In\d+)\.Cu", layer)
    if copper:
        return ("copper", copper.group(1).lower())
    return (layer.lower().replace(".", "_"),)


def parse_colour(text: str) -> Optional[RGB]:
    m = re.fullmatch(r"\s*rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*(?:,[^)]*)?\)\s*", str(text))
    return (int(m.group(1)), int(m.group(2)), int(m.group(3))) if m else None


def config_dir() -> Optional[str]:
    """The newest KiCad settings folder, or None."""
    if os.environ.get("KICAD_CONFIG_HOME"):
        return os.environ["KICAD_CONFIG_HOME"]
    if sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Preferences/kicad")
    elif sys.platform == "win32":
        base = os.path.join(os.environ.get("APPDATA", ""), "kicad")
    else:
        base = os.path.join(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"), "kicad")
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
        with open(os.path.join(folder, "colors", f"{name}.json"), encoding="utf-8") as f:
            board = json.load(f).get("board", {})
        return board if isinstance(board, dict) else {}
    except (OSError, ValueError, KeyError, TypeError):
        return {}


def layer_colour(layer: str, theme: Optional[dict] = None) -> RGB:
    node = theme or {}
    for key in theme_key(layer):
        node = node.get(key) if isinstance(node, dict) else None
    return parse_colour(node) or DEFAULTS.get(layer, OTHER)
