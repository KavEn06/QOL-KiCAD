"""The sketch window: an icon toolbar, a canvas, a palette and a value box around a Controller."""

from __future__ import annotations

import math
import os
from typing import Callable, List, Optional, Sequence, Tuple

import wx

from .. import generators
from ..geom import Line, Point, Shape, bbox, dist, sample
from . import store
from .model import TOL, Sketch
from .tools import MM, SHORTCUT_PRESETS, TOOLS, Controller, tool_for_key

GRIDS = ["Off", "0.1", "0.25", "0.5", "1", "2.54", "5", "10"]
PICK_PX = 8

# The canvas uses the PCB editor's default colours. The toolbar, panel and status bar are one
# flat surface split by hairlines, with orange for the active tool and the finish button.
BACKGROUND = wx.Colour(0, 16, 35)
GRID = wx.Colour(255, 255, 255, 14)
GRID_MAJOR = wx.Colour(255, 255, 255, 34)
AXIS_X = wx.Colour(226, 84, 84, 170)
AXIS_Y = wx.Colour(96, 196, 110, 170)
REFERENCE = wx.Colour(132, 138, 150)
EDGE = wx.Colour(208, 210, 50)  # KiCad's Edge.Cuts yellow
CONSTRUCTION = wx.Colour(255, 140, 40)
SELECTED = wx.Colour(255, 255, 255)
PREVIEW = wx.Colour(200, 220, 255)
SNAP = wx.Colour(120, 255, 140)
TEXT = wx.Colour(226, 228, 232)  # labels on the canvas
ORANGE = wx.Colour(240, 124, 20)
ORANGE_HOVER = wx.Colour(250, 140, 40)
ORANGE_PRESSED = wx.Colour(214, 106, 10)


def is_dark() -> bool:
    try:
        return wx.SystemSettings.GetAppearance().IsDark()
    except AttributeError:  # older wxPython
        return False


def chrome(dark: bool) -> dict:
    """Colours of everything around the canvas."""
    if dark:
        return {"bar": wx.Colour(43, 45, 49), "panel": wx.Colour(36, 38, 42), "line": wx.Colour(70, 73, 79),
                "text": wx.Colour(228, 230, 234), "muted": wx.Colour(150, 154, 162)}  # fmt: skip
    return {"bar": wx.Colour(247, 247, 248), "panel": wx.Colour(240, 240, 242), "line": wx.Colour(208, 209, 213),
            "text": wx.Colour(32, 34, 38), "muted": wx.Colour(104, 108, 116)}  # fmt: skip


def hairline(parent, colours: dict, vertical: bool = False) -> wx.Window:
    line = wx.Window(parent, size=(1, -1) if vertical else (-1, 1))
    line.SetBackgroundColour(colours["line"])
    return line


class Flat(wx.Window):
    """Base of the panel's own controls: a thin border that turns orange with keyboard focus."""

    def __init__(self, parent, colours: dict):
        super().__init__(parent, style=wx.WANTS_CHARS | wx.FULL_REPAINT_ON_RESIZE)
        self.colours, self.hover = colours, False
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetFont(parent.GetFont().Smaller())
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_LEFT_DOWN, lambda e: (self.SetFocus(), self.press()))
        self.Bind(wx.EVT_ENTER_WINDOW, lambda e: self._hover(True))
        self.Bind(wx.EVT_LEAVE_WINDOW, lambda e: self._hover(False))
        self.Bind(wx.EVT_SET_FOCUS, lambda e: self.Refresh())
        self.Bind(wx.EVT_KILL_FOCUS, lambda e: self.Refresh())
        self.Bind(wx.EVT_KEY_DOWN, self.on_key)

    def _hover(self, on: bool) -> None:
        self.hover = on
        self.Refresh()

    def on_key(self, event) -> None:
        if event.GetKeyCode() in (wx.WXK_SPACE, wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER, wx.WXK_DOWN):
            self.press()
        elif event.GetKeyCode() == wx.WXK_TAB:
            # WANTS_CHARS keeps Tab from moving focus on Windows, so move it here
            self.Navigate(
                wx.NavigationKeyEvent.IsBackward if event.ShiftDown() else wx.NavigationKeyEvent.IsForward
            )
        else:
            event.Skip()

    def context(self):
        dc = wx.AutoBufferedPaintDC(self)
        dc.SetBackground(wx.Brush(self.GetParent().GetBackgroundColour()))
        dc.Clear()
        return wx.GraphicsContext.Create(dc)

    def box(self, gc, x: float, y: float, w: float, h: float, fill=None) -> None:
        edge = ORANGE if self.HasFocus() else self.colours["muted" if self.hover else "line"]
        gc.SetPen(wx.Pen(edge, 1))
        gc.SetBrush(wx.Brush(fill or self.colours["bar"]))
        gc.DrawRoundedRectangle(x + 0.5, y + 0.5, w - 1, h - 1, 3)


class FlatChoice(Flat):
    """A drop-down list; stands in for ``wx.Choice`` and sends the same event."""

    def __init__(self, parent, colours: dict, choices: Sequence[str]):
        super().__init__(parent, colours)
        self.choices, self.selection = list(choices), 0
        self.SetMinSize((-1, 24))

    def GetSelection(self) -> int:
        return self.selection

    def SetSelection(self, index: int) -> None:
        self.selection = index
        self.Refresh()

    def GetStringSelection(self) -> str:
        return self.choices[self.selection]

    def SetStringSelection(self, text: str) -> None:
        self.SetSelection(self.choices.index(text))

    def press(self) -> None:
        menu, chosen = wx.Menu(), []
        for i, text in enumerate(self.choices):
            item = menu.AppendCheckItem(wx.ID_ANY, text)
            item.Check(i == self.selection)
            self.Bind(wx.EVT_MENU, lambda e, i=i: chosen.append(i), item)
        self.PopupMenu(menu, (0, self.GetClientSize()[1]))
        menu.Destroy()
        if chosen and chosen[0] != self.selection:
            self.SetSelection(chosen[0])
            event = wx.CommandEvent(wx.wxEVT_CHOICE, self.GetId())
            event.SetEventObject(self)
            event.SetInt(self.selection)
            self.GetEventHandler().ProcessEvent(event)

    def on_paint(self, event) -> None:
        gc = self.context()
        w, h = self.GetClientSize()
        self.box(gc, 0, 0, w, h)
        gc.SetFont(self.GetFont(), self.colours["text"])
        text = self.GetStringSelection()
        gc.Clip(0, 0, w - 20, h)
        gc.DrawText(text, 7, (h - gc.GetTextExtent(text)[1]) / 2)
        gc.ResetClip()
        gc.SetPen(wx.Pen(self.colours["text" if self.hover else "muted"], 1.5))
        gc.StrokeLines([(w - 16, h / 2 - 2), (w - 12, h / 2 + 2), (w - 8, h / 2 - 2)])


class FlatCheck(Flat):
    """A tick box with its label; stands in for ``wx.CheckBox`` and sends the same event."""

    def __init__(self, parent, colours: dict, label: str):
        super().__init__(parent, colours)
        self.label, self.value = label, False
        self.SetMinSize((-1, 20))

    def SetValue(self, value: bool) -> None:
        if value != self.value:
            self.value = value
            self.Refresh()

    def SetLabel(self, label: str) -> None:
        self.label = label
        self.Refresh()

    def press(self) -> None:
        self.SetValue(not self.value)
        event = wx.CommandEvent(wx.wxEVT_CHECKBOX, self.GetId())
        event.SetEventObject(self)
        event.SetInt(int(self.value))
        self.GetEventHandler().ProcessEvent(event)

    def on_key(self, event) -> None:
        if event.GetKeyCode() == wx.WXK_DOWN:
            event.Skip()
        else:
            super().on_key(event)

    def on_paint(self, event) -> None:
        gc = self.context()
        h = self.GetClientSize()[1]
        y = (h - 14) / 2
        self.box(gc, 0, y, 14, 14, ORANGE if self.value else None)
        if self.value:
            gc.SetPen(wx.Pen(ORANGE, 1))
            gc.DrawRoundedRectangle(0.5, y + 0.5, 13, 13, 3)
            gc.SetPen(wx.Pen(wx.WHITE, 1.8))
            gc.StrokeLines([(3.5, y + 7.5), (6, y + 10), (10.5, y + 4)])
        gc.SetFont(self.GetFont(), self.colours["text"])
        gc.DrawText(self.label, 22, (h - gc.GetTextExtent(self.label)[1]) / 2)


ICONS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icons", "sketch")

# Toolbar buttons in groups. Tools come from TOOLS; the rest are ACTIONS.
# Each group shows a few buttons; a group with more tools opens the rest from its name, as a menu.
# Menu entries: a tool or action, None for a separator, or (submenu label, tools).
RIBBON = (
    ("Select", ("select",), None),
    (
        "Create",
        ("line", "rect", "circle", "arc", "polygon", "slot"),
        (
            "line", "midline",
            ("Rectangle", ("rect", "rect3", "rectc")),
            ("Circle", ("circle", "circle2", "circle3")),
            ("Arc", ("arc", "arcc", "tangent")),
            ("Polygon", ("polygon", "polygon_in")),
            "ellipse",
            ("Slot", ("slot", "slot_overall")),
            None, "mirror", "pattern_circular", "pattern_rect",
            None, "shape", "construction",
        ),
    ),
    (
        "Modify",
        ("fillet", "chamfer", "offset", "trim", "extend", "move"),
        ("fillet", "chamfer", "offset", None, "trim", "extend", "break", "scale", "move", "copy", "rotate"),
    ),
    (
        "Constraints",
        ("horizontal", "parallel", "perpendicular"),
        ("horizontal", "parallel", "perpendicular", "equal", "collinear", "concentric"),
    ),
    ("Inspect", ("dimension", "measure"), None),
    ("Insert", ("dxf",), None),
    ("View", ("undo", "redo", "fit"), None),
)  # fmt: skip
MENU = "menu:"  # prefix of the name of a group's menu button


def menu_tools(entries) -> List[str]:
    """Every tool and action a group's menu holds."""
    out: List[str] = []
    for e in entries or ():
        if isinstance(e, tuple):
            out.extend(e[1])
        elif e is not None:
            out.append(e)
    return out


ACTIONS = {
    "shape": ("Shape by size...", "Rounded rectangle, slot or polygon by size."),
    "construction": ("Construction", "Draw new edges as construction lines, or switch the selected edges."),
    "dxf": ("Insert DXF", "Read a DXF file and place it in the sketch."),
    "undo": ("Undo", "Cmd/Ctrl+Z"),
    "redo": ("Redo", "Shift+Cmd/Ctrl+Z"),
    "fit": ("Zoom to fit", ""),
}
GRID8 = 8
CELL, ICON, RIBBON_H, CAPTION_H = 36, 34, 68, 16  # button, icon and toolbar height

# name -> (value, label, default) rows for "Add shape"
SHAPE_FIELDS = [
    ("shape", "Shape", ["Rounded rectangle", "Slot", "Polygon"]),
    ("width", "Width / slot width / polygon diameter (mm)", 50.0),
    ("height", "Height / slot length (mm)", 30.0),
    ("radius", "Corner radius (mm)", 2.0),
    ("sides", "Polygon sides", 6.0),
    ("vertical", "Slot: vertical", False),
]


class Canvas(wx.Window):
    def __init__(self, parent, controller: Controller, on_change: Callable[[], None]):
        super().__init__(parent, style=wx.WANTS_CHARS | wx.FULL_REPAINT_ON_RESIZE)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.c = controller
        self.on_change = on_change
        self.scale = 5e-6  # pixels per nanometre
        self.origin: Point = (0.0, 0.0)  # board point at the top-left pixel
        self._pan: Optional[Tuple[int, int]] = None
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_LEFT_DOWN, self.on_down)
        self.Bind(wx.EVT_LEFT_UP, self.on_up)
        self.Bind(wx.EVT_MOTION, self.on_motion)
        self.Bind(wx.EVT_MOUSEWHEEL, self.on_wheel)
        for ev in (wx.EVT_MIDDLE_DOWN, wx.EVT_RIGHT_DOWN):
            self.Bind(ev, self.on_pan_start)
        for ev in (wx.EVT_MIDDLE_UP, wx.EVT_RIGHT_UP):
            self.Bind(ev, self.on_pan_end)

    # -- view -------------------------------------------------------------------
    def to_board(self, x: float, y: float) -> Point:
        return (self.origin[0] + x / self.scale, self.origin[1] + y / self.scale)

    def to_screen(self, p: Point) -> Tuple[float, float]:
        return ((p[0] - self.origin[0]) * self.scale, (p[1] - self.origin[1]) * self.scale)

    def fit(self, shapes: Sequence[Shape]) -> None:
        w, h = self.GetClientSize()
        if not shapes or w < 20 or h < 20:
            self.scale = 5e-6
            self.origin = (-w / 2 / self.scale, -h / 2 / self.scale)
        else:
            x0, y0, x1, y1 = bbox(list(shapes))
            self.scale = min(w / max(x1 - x0, MM), h / max(y1 - y0, MM)) * 0.8
            self.origin = ((x0 + x1) / 2 - w / 2 / self.scale, (y0 + y1) / 2 - h / 2 / self.scale)
        self._sync()

    def _sync(self) -> None:
        self.c.tol = PICK_PX / self.scale
        self.Refresh()

    def _event_point(self, event) -> Point:
        return self.to_board(event.GetX(), event.GetY())

    # -- mouse ------------------------------------------------------------------
    def on_down(self, event) -> None:
        self.SetFocus()
        if not self.HasCapture():
            self.CaptureMouse()
        self.c.press(self._event_point(event), event.ShiftDown())
        self.on_change()

    def on_up(self, event) -> None:
        if self.HasCapture():
            self.ReleaseMouse()
        self.c.release(self._event_point(event), event.ShiftDown())
        self.on_change()

    def on_motion(self, event) -> None:
        if self._pan is not None:
            dx, dy = event.GetX() - self._pan[0], event.GetY() - self._pan[1]
            self.origin = (self.origin[0] - dx / self.scale, self.origin[1] - dy / self.scale)
            self._pan = (event.GetX(), event.GetY())
            self.Refresh()
            return
        self.c.move(self._event_point(event), event.ShiftDown())
        self.on_change()

    def on_wheel(self, event) -> None:
        at = self._event_point(event)
        factor = 1.2 ** (event.GetWheelRotation() / max(event.GetWheelDelta(), 1))
        self.scale = min(max(self.scale * factor, 1e-8), 1e-2)
        self.origin = (at[0] - event.GetX() / self.scale, at[1] - event.GetY() / self.scale)
        self._sync()

    def on_pan_start(self, event) -> None:
        self._pan = (event.GetX(), event.GetY())

    def on_pan_end(self, event) -> None:
        self._pan = None

    # -- drawing ----------------------------------------------------------------
    def _stroke(self, gc, shapes: Sequence[Shape], colour, width: float = 1.5, style=wx.PENSTYLE_SOLID) -> None:
        if not shapes:
            return
        pen = wx.GraphicsPenInfo(colour).Width(width).Style(style).Cap(wx.CAP_ROUND).Join(wx.JOIN_ROUND)
        gc.SetPen(gc.CreatePen(pen))
        gc.SetBrush(wx.TRANSPARENT_BRUSH)
        path = gc.CreatePath()
        for s in shapes:
            pts = [self.to_screen(p) for p in sample(s)]
            path.MoveToPoint(*pts[0])
            for p in pts[1:]:
                path.AddLineToPoint(*p)
        gc.StrokePath(path)

    def _label(self, gc, text: str, at: Point, colour=TEXT) -> None:
        gc.SetFont(self.GetFont(), colour)
        x, y = self.to_screen(at)
        gc.DrawText(text, x + 8, y - 18)

    def on_paint(self, event) -> None:
        dc = wx.AutoBufferedPaintDC(self)
        dc.SetBackground(wx.Brush(BACKGROUND))
        dc.Clear()
        gc = wx.GraphicsContext.Create(dc)
        c, sk = self.c, self.c.sketch
        w, h = self.GetClientSize()

        step = c.grid
        if step > 0:
            while step * self.scale < 12:
                step *= 5
            x0, y0 = self.to_board(0, 0)
            minor, major = gc.CreatePath(), gc.CreatePath()
            for axis, start, size in ((0, x0, w), (1, y0, h)):
                k = math.floor(start / step)
                while (k * step - self.origin[axis]) * self.scale < size:
                    at = round((k * step - self.origin[axis]) * self.scale) + 0.5
                    path = major if k % 5 == 0 else minor
                    path.MoveToPoint(*((at, 0) if axis == 0 else (0, at)))
                    path.AddLineToPoint(*((at, h) if axis == 0 else (w, at)))
                    k += 1
            gc.SetPen(wx.Pen(GRID, 1))
            gc.StrokePath(minor)
            gc.SetPen(wx.Pen(GRID_MAJOR, 1))
            gc.StrokePath(major)

        ox, oy = self.to_screen((0.0, 0.0))  # the board's origin
        if 0 <= oy <= h:
            gc.SetPen(wx.Pen(AXIS_X, 1))
            gc.StrokeLine(0, round(oy) + 0.5, w, round(oy) + 0.5)
        if 0 <= ox <= w:
            gc.SetPen(wx.Pen(AXIS_Y, 1))
            gc.StrokeLine(round(ox) + 0.5, 0, round(ox) + 0.5, h)

        self._stroke(gc, sk.reference, REFERENCE, 1, wx.PENSTYLE_SHORT_DASH)
        plain = [s for i, s in enumerate(sk.shapes) if i not in c.selection]
        chosen = [s for i, s in enumerate(sk.shapes) if i in c.selection]
        self._stroke(gc, [s for s in plain if s.construction], CONSTRUCTION, 1.5, wx.PENSTYLE_LONG_DASH)
        self._stroke(gc, [s for s in plain if not s.construction], EDGE, 2.5)
        self._stroke(gc, [s for s in chosen if s.construction], SELECTED, 2, wx.PENSTYLE_LONG_DASH)
        self._stroke(gc, [s for s in chosen if not s.construction], SELECTED, 3)

        gc.SetPen(wx.Pen(BACKGROUND, 1.5))
        for i, s in enumerate(sk.shapes):
            if s.closed:
                continue
            gc.SetBrush(wx.Brush(SELECTED if i in c.selection else CONSTRUCTION if s.construction else TEXT))
            for p in (s.start, s.end):
                x, y = self.to_screen(p)
                gc.DrawEllipse(x - 4, y - 4, 8, 8)

        for s in chosen[:12]:
            self._label(gc, describe(s), s.mid, SELECTED)

        self._stroke(gc, c.preview, PREVIEW, 1.5, wx.PENSTYLE_SHORT_DASH)
        if c.preview and not c.placing and len(c.preview) == 1:
            self._label(gc, describe(c.preview[0]), c.cursor, PREVIEW)
        if c.box:
            (ax, ay), (bx, by) = self.to_screen(c.box[0]), self.to_screen(c.box[1])
            gc.SetPen(wx.Pen(SELECTED, 1, wx.PENSTYLE_SHORT_DASH))
            gc.SetBrush(wx.Brush(wx.Colour(80, 200, 255, 30)))
            gc.DrawRectangle(min(ax, bx), min(ay, by), abs(bx - ax), abs(by - ay))
        if c.snap_kind and (c.tool != "select" or c.placing):
            x, y = self.to_screen(c.cursor)
            for a, b in c.guides:
                gc.SetPen(wx.Pen(SNAP, 1, wx.PENSTYLE_DOT))
                gc.StrokeLine(*self.to_screen(a), *self.to_screen(b))
            gc.SetPen(wx.Pen(SNAP, 2))
            gc.SetBrush(wx.TRANSPARENT_BRUSH)
            gc.DrawEllipse(x - 4, y - 4, 8, 8)
            if c.snap_kind != "grid":
                self._glyph(gc, c.snap_kind, x + 12, y + 10)

    def _glyph(self, gc, kind: str, x: float, y: float) -> None:
        """A small constraint-style symbol for the snap in use, in a 16 px box at (x, y)."""
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetPen(wx.TRANSPARENT_PEN)
        gc.SetBrush(wx.Brush(wx.Colour(20, 36, 58)))
        gc.DrawRoundedRectangle(x - 4, y - 4, 24, 24, 4)
        gc.SetPen(wx.Pen(SNAP, 2))
        gc.SetBrush(wx.TRANSPARENT_BRUSH)
        if kind == "end":
            gc.DrawRectangle(x + 3, y + 3, 10, 10)
        elif kind == "middle":
            gc.StrokeLines([(x + 8, y + 2), (x + 15, y + 14), (x + 1, y + 14), (x + 8, y + 2)])
        elif kind == "centre":
            gc.DrawEllipse(x + 1, y + 1, 14, 14)
            gc.DrawEllipse(x + 7, y + 7, 2, 2)
        elif kind == "crossing":
            gc.StrokeLine(x + 2, y + 2, x + 14, y + 14)
            gc.StrokeLine(x + 14, y + 2, x + 2, y + 14)
        elif kind == "on edge":
            gc.StrokeLine(x, y + 14, x + 16, y + 2)
            gc.DrawEllipse(x + 5, y + 5, 6, 6)
        elif kind == "tangent":
            gc.DrawEllipse(x + 2, y + 5, 11, 11)
            gc.StrokeLine(x, y + 4, x + 16, y + 4)
        elif kind == "perpendicular":
            gc.StrokeLine(x + 1, y + 14, x + 15, y + 14)
            gc.StrokeLine(x + 8, y + 14, x + 8, y + 2)
        elif kind == "horizontal":
            gc.StrokeLine(x + 1, y + 8, x + 15, y + 8)
        elif kind == "vertical":
            gc.StrokeLine(x + 8, y + 1, x + 8, y + 15)
        else:  # in line with another point
            gc.SetPen(wx.Pen(SNAP, 2, wx.PENSTYLE_DOT))
            gc.StrokeLine(x + 1, y + 8, x + 15, y + 8)


class Ribbon(wx.Window):
    """The icon toolbar, painted by hand so it looks the same on every platform.

    It sits on the system's window colour like KiCad's toolbars. The active tool is tinted
    orange and the finish button is the one filled control.
    Tab reaches the toolbar, Left/Right move along it, Space or Enter presses.
    """

    def __init__(self, parent, on_click: Callable[[str, bool], None], finish_label: str):
        super().__init__(parent, size=(-1, RIBBON_H), style=wx.FULL_REPAINT_ON_RESIZE | wx.WANTS_CHARS)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetMinSize((-1, RIBBON_H))
        self.on_click = on_click
        self.finish_label = finish_label
        self.active: set = set()
        self.tips: dict = {}
        self.labels: dict = {}  # name -> (label, key), for the menus
        self.hover: Optional[str] = None
        self.pressed: Optional[str] = None
        self.names = []
        for caption, names, menu in RIBBON:
            self.names += list(names) + ([MENU + caption] if menu else [])
        self.names.append("finish")
        self.focus = self.names[0]
        self.dark = is_dark()
        self.colours = chrome(self.dark)
        self.bitmaps = {}
        for name in {n for _, names, menu in RIBBON for n in list(names) + menu_tools(menu)}:
            path = os.path.join(ICONS, name + ("_dark" if self.dark else "") + ".png")
            self.bitmaps[name] = wx.Bitmap(path, wx.BITMAP_TYPE_PNG) if os.path.exists(path) else None
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_MOTION, self.on_motion)
        self.Bind(wx.EVT_LEAVE_WINDOW, self.on_leave)
        self.Bind(wx.EVT_LEFT_DOWN, self.on_down)
        self.Bind(wx.EVT_LEFT_UP, self.on_up)
        self.Bind(wx.EVT_KEY_DOWN, self.on_key)
        self.Bind(wx.EVT_SET_FOCUS, lambda e: self.Refresh())
        self.Bind(wx.EVT_KILL_FOCUS, lambda e: self.Refresh())

    def _layout(self):
        """Buttons as (name, x, y, w, h), group captions as (text, x0, x1), and divider x positions."""
        cells, captions, dividers = [], [], []
        x, y = GRID8, (RIBBON_H - CAPTION_H - CELL) // 2 + 1
        for caption, names, menu in RIBBON:
            x0 = x
            for name in names:
                cells.append((name, x, y, CELL, CELL))
                x += CELL + 2
            if menu:
                cells.append((MENU + caption, x0, RIBBON_H - CAPTION_H - 4, x - 2 - x0, CAPTION_H + 2))
            else:
                captions.append((caption, x0, x - 2))
            x += GRID8
            dividers.append(x - 1)
            x += GRID8
        fw = self.GetTextExtent(self.finish_label)[0] + 5 * GRID8
        cells.append(("finish", max(x, self.GetClientSize()[0] - fw - 1.5 * GRID8), (RIBBON_H - 30) // 2, fw, 30))
        return cells, captions, dividers

    def _cells(self):
        return self._layout()[0]

    def _at(self, x: int, y: int) -> Optional[str]:
        return next((n for n, cx, cy, cw, ch in self._cells() if cx <= x < cx + cw and cy <= y < cy + ch), None)

    def set_active(self, active: set) -> None:
        if active != self.active:
            self.active = set(active)
            self.Refresh()

    def on_motion(self, event) -> None:
        name = self._at(event.GetX(), event.GetY())
        if name != self.hover:
            self.hover = name
            self.SetToolTip(self.tips.get(name, "") if name else "")
            self.Refresh()

    def on_leave(self, event) -> None:
        if self.hover is not None or self.pressed is not None:
            self.hover = self.pressed = None
            self.Refresh()

    def on_down(self, event) -> None:
        self.pressed = self._at(event.GetX(), event.GetY())
        self.Refresh()

    def on_up(self, event) -> None:
        name, self.pressed = self.pressed, None
        self.Refresh()
        if name and name == self._at(event.GetX(), event.GetY()):
            self.focus = name
            self._press(name, False)

    def _press(self, name: str, keyboard: bool) -> None:
        if name.startswith(MENU):
            self.show_menu(name[len(MENU) :], keyboard)
        else:
            self.on_click(name, keyboard)

    def show_menu(self, caption: str, keyboard: bool = False) -> None:
        """Drop the group's menu under its name; the chosen tool is clicked like a button."""
        entries = next(menu for c, _, menu in RIBBON if c == caption)
        chosen: List[str] = []
        small = {}

        def add(menu: wx.Menu, name: str) -> None:
            label, key = self.labels.get(name, (name, None))
            item = wx.MenuItem(menu, wx.ID_ANY, f"{label}\t{key}" if key else label)
            if self.bitmaps.get(name):
                if name not in small:
                    small[name] = wx.Bitmap(self.bitmaps[name].ConvertToImage().Scale(44, 44, wx.IMAGE_QUALITY_HIGH))
                    small[name].SetScaleFactor(2)  # 22 px, sharp on high-density screens
                item.SetBitmap(small[name])
            menu.Append(item)
            self.Bind(wx.EVT_MENU, lambda e, n=name: chosen.append(n), item)

        menu = wx.Menu()
        for entry in entries:
            if entry is None:
                menu.AppendSeparator()
            elif isinstance(entry, tuple):
                sub = wx.Menu()
                for name in entry[1]:
                    add(sub, name)
                menu.AppendSubMenu(sub, entry[0])
            else:
                add(menu, entry)
        x = next(cx for n, cx, _, _, _ in self._cells() if n == MENU + caption)
        self.hover = self.pressed = None
        self.PopupMenu(menu, (int(x), RIBBON_H - 2))
        menu.Destroy()
        if chosen:
            self.on_click(chosen[0], keyboard)

    def on_key(self, event) -> None:
        key = event.GetKeyCode()
        if key in (wx.WXK_LEFT, wx.WXK_RIGHT):
            step = 1 if key == wx.WXK_RIGHT else -1
            self.focus = self.names[(self.names.index(self.focus) + step) % len(self.names)]
            self.Refresh()
        elif key in (wx.WXK_SPACE, wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            if not event.IsAutoRepeat():  # a held key must not undo twice
                self._press(self.focus, True)
        elif key == wx.WXK_TAB:
            self.Navigate(wx.NavigationKeyEvent.IsBackward if event.ShiftDown() else wx.NavigationKeyEvent.IsForward)
        else:
            event.Skip()

    def on_paint(self, event) -> None:
        dc = wx.AutoBufferedPaintDC(self)
        dc.SetBackground(wx.Brush(self.colours["bar"]))
        dc.Clear()
        gc = wx.GraphicsContext.Create(dc)
        ink = (255, 255, 255) if self.dark else (0, 0, 0)
        focused = self.HasFocus()
        cells, captions, dividers = self._layout()
        caption_font = self.GetFont().Smaller().Smaller()
        gc.SetFont(caption_font, self.colours["muted"])
        for text, x0, x1 in captions:
            tw, th = gc.GetTextExtent(text.upper())
            gc.DrawText(text.upper(), (x0 + x1 - tw) / 2, RIBBON_H - CAPTION_H - 3 + (CAPTION_H + 2 - th) / 2)
        gc.SetPen(wx.Pen(self.colours["line"], 1))
        for x in dividers[:-1]:
            gc.StrokeLine(x + 0.5, GRID8, x + 0.5, RIBBON_H - GRID8)
        gc.StrokeLine(0, RIBBON_H - 0.5, self.GetClientSize()[0], RIBBON_H - 0.5)
        for name, x, y, cw, ch in cells:
            hover, pressed = name == self.hover, name == self.pressed
            gc.SetPen(wx.TRANSPARENT_PEN)
            if name.startswith(MENU):
                caption = name[len(MENU) :]
                shown, menu = next((names, menu) for c, names, menu in RIBBON if c == caption)
                inside = any(n in self.active and n not in shown for n in menu_tools(menu))
                if hover or pressed:
                    gc.SetBrush(wx.Brush(wx.Colour(*ink, 46 if pressed else 24)))
                    gc.DrawRoundedRectangle(x, y, cw, ch, 4)
                gc.SetFont(caption_font, ORANGE if inside else self.colours["text" if hover else "muted"])
                text = caption.upper() + " \u25be"
                tw, th = gc.GetTextExtent(text)
                gc.DrawText(text, x + (cw - tw) / 2, y + (ch - th) / 2)
            elif name == "finish":
                gc.SetBrush(wx.Brush(ORANGE_PRESSED if pressed else ORANGE_HOVER if hover else ORANGE))
                gc.DrawRoundedRectangle(x, y, cw, ch, 4)
                gc.SetFont(self.GetFont().Bold(), wx.WHITE)
                tw, th = gc.GetTextExtent(self.finish_label)
                gc.DrawText(self.finish_label, x + (cw - tw) / 2, y + (ch - th) / 2)
            else:
                if name in self.active:
                    gc.SetBrush(wx.Brush(wx.Colour(240, 124, 20, 70 if pressed else 40)))
                    gc.SetPen(wx.Pen(ORANGE, 1))
                    gc.DrawRoundedRectangle(x + 0.5, y + 0.5, cw - 1, ch - 1, 3)
                    gc.SetPen(wx.TRANSPARENT_PEN)
                elif hover or pressed:
                    gc.SetBrush(wx.Brush(wx.Colour(*ink, 46 if pressed else 24)))
                    gc.DrawRoundedRectangle(x, y, cw, ch, 3)
                if self.bitmaps[name]:
                    gc.DrawBitmap(self.bitmaps[name], x + (cw - ICON) / 2, y + (ch - ICON) / 2, ICON, ICON)
            if focused and name == self.focus:
                gc.SetPen(wx.Pen(ORANGE, 2))
                gc.SetBrush(wx.TRANSPARENT_BRUSH)
                gc.DrawRoundedRectangle(x - 1, y - 1, cw + 2, ch + 2, 7)


def describe(s: Shape) -> str:
    if isinstance(s, Line):
        angle = math.degrees(math.atan2(-(s.b[1] - s.a[1]), s.b[0] - s.a[0])) % 360
        return f"{s.length / MM:.3f} mm  {angle:.1f}°"
    if s.closed:
        return f"R {s.r / MM:.3f} mm"
    return f"R {s.r / MM:.3f} mm  {abs(math.degrees(s.sweep)):.1f}°"


def open_ends(shapes: Sequence[Shape]) -> int:
    ends = [p for s in shapes if not s.closed for p in (s.start, s.end)]
    cell = 4 * TOL
    cells: dict = {}
    for p in ends:
        cells.setdefault((round(p[0] / cell), round(p[1] / cell)), []).append(p)

    def near(p: Point) -> int:
        cx, cy = round(p[0] / cell), round(p[1] / cell)
        return sum(
            1 for i in (-1, 0, 1) for j in (-1, 0, 1) for q in cells.get((cx + i, cy + j), ()) if dist(p, q) <= TOL
        )

    return sum(1 for p in ends if near(p) != 2)


class SketchFrame(wx.Frame):
    """``on_finish(shapes, layer_index, name)`` puts the sketch on the board and returns a message."""

    def __init__(
        self,
        shapes: Sequence[Shape],
        reference: Sequence[Shape],
        layers: Sequence[str],
        layer_index: int,
        name: str,
        editing: bool,
        on_finish: Callable[[List[Shape], int, str], str],
        ask: Callable[..., Optional[dict]],
        read_dxf: Callable[[], Optional[Tuple[List[Shape], str]]],
        shortcuts: str = "QOL",
        save_shortcuts: Optional[Callable[[str], None]] = None,
    ):
        title = "QOL-KiCAD: Sketch" + (f" (editing group '{name}')" if editing else "")
        super().__init__(None, title=title, size=(1240, 800))
        self.sketch = Sketch(shapes, reference)
        self.c = Controller(self.sketch, ask_value=self.ask_value)
        self.on_finish, self.ask, self.read_dxf = on_finish, ask, read_dxf
        self.editing = editing
        self._saved = list(self.sketch.shapes)

        root = wx.Panel(self)
        colours = chrome(is_dark())
        root.SetBackgroundColour(colours["bar"])
        self.canvas = Canvas(root, self.c, self.refresh)
        self.ribbon = Ribbon(root, self.on_ribbon, "Update group" if editing else "Finish sketch")
        pad = GRID8
        small = self.GetFont().Smaller()

        palette = wx.Panel(root)
        palette.SetBackgroundColour(colours["panel"])
        rows = wx.BoxSizer(wx.VERTICAL)

        def section(title: str) -> None:
            if rows.GetItemCount():
                rows.AddSpacer(pad // 2)
                rows.Add(hairline(palette, colours), 0, wx.EXPAND)
            text = wx.StaticText(palette, label=title.upper())
            text.SetFont(small.Smaller().Bold())
            text.SetForegroundColour(colours["muted"])
            rows.Add(text, 0, wx.LEFT | wx.RIGHT | wx.TOP, pad + 4)
            rows.AddSpacer(pad)

        def row(label: str, control) -> None:
            text = wx.StaticText(palette, label=label)
            text.SetFont(small)
            text.SetForegroundColour(colours["text"])
            line = wx.BoxSizer(wx.HORIZONTAL)
            line.Add(text, 0, wx.ALIGN_CENTER_VERTICAL)
            line.AddStretchSpacer()
            line.Add(control, 0, wx.ALIGN_CENTER_VERTICAL)
            control.SetMinSize((15 * GRID8, control.GetMinSize()[1]))
            rows.Add(line, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, pad + 4)
            rows.AddSpacer(pad)

        section("Group")
        field = wx.Panel(palette, style=wx.BORDER_NONE)  # a thin border around a bare text box
        field.SetBackgroundColour(colours["line"])
        self.name = wx.TextCtrl(field, value=name or "outline", style=wx.BORDER_NONE)
        self.name.SetFont(small)
        self.name.SetBackgroundColour(colours["bar"])
        self.name.SetForegroundColour(colours["text"])
        inner = wx.BoxSizer(wx.VERTICAL)
        back = wx.Panel(field)
        back.SetBackgroundColour(colours["bar"])
        self.name.Reparent(back)
        centre = wx.BoxSizer(wx.VERTICAL)
        centre.AddStretchSpacer()
        centre.Add(self.name, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)
        centre.AddStretchSpacer()
        back.SetSizer(centre)
        inner.Add(back, 1, wx.EXPAND | wx.ALL, 1)
        field.SetSizer(inner)
        field.SetMinSize((-1, 24))
        row("Name", field)
        self.layer = FlatChoice(palette, colours, layers)
        self.layer.SetSelection(layer_index)
        row("Layer", self.layer)
        section("Sketch")
        self.grid = FlatChoice(palette, colours, GRIDS)
        self.grid.SetSelection(GRIDS.index("1"))
        self.grid.Bind(wx.EVT_CHOICE, self.on_grid)
        row("Grid (mm)", self.grid)
        self.construction = FlatCheck(palette, colours, "Construction")
        self.construction.Bind(wx.EVT_CHECKBOX, lambda e: (self.c.toggle_construction(), self.canvas.SetFocus(), self.refresh()))
        rows.Add(self.construction, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, pad + 4)
        rows.AddSpacer(pad)
        section("Keys")
        self.shortcuts = FlatChoice(palette, colours, list(SHORTCUT_PRESETS))
        self.shortcuts.SetStringSelection(shortcuts if shortcuts in SHORTCUT_PRESETS else "QOL")
        self.shortcuts.SetToolTip("Keys that pick a sketch tool, laid out like this CAD program")
        self.shortcuts.Bind(wx.EVT_CHOICE, self.on_shortcuts)
        self.save_shortcuts = save_shortcuts
        row("Layout", self.shortcuts)
        palette.SetSizer(rows)
        palette.SetMinSize((30 * GRID8, -1))

        bar = wx.Panel(root)
        bar.SetBackgroundColour(colours["bar"])
        bottom = wx.BoxSizer(wx.HORIZONTAL)
        self.value_label = wx.StaticText(bar, label="Value")
        self.value_label.SetFont(small)
        self.value_label.SetForegroundColour(colours["muted"])
        bottom.Add(self.value_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, pad + 4)
        self.value = wx.TextCtrl(bar, size=(12 * GRID8, -1), style=wx.TE_PROCESS_ENTER)
        self.value.Bind(wx.EVT_TEXT_ENTER, self.on_value)
        bottom.Add(self.value, 0, wx.ALL, 6)
        bottom.Add(hairline(bar, colours, vertical=True), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)
        self.status = wx.StaticText(bar, label="", style=wx.ST_ELLIPSIZE_END)
        self.status.SetForegroundColour(colours["text"])
        bottom.Add(self.status, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 6)
        bottom.Add(hairline(bar, colours, vertical=True), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 6)
        self.coords = wx.StaticText(bar, label="", style=wx.ALIGN_RIGHT | wx.ST_NO_AUTORESIZE)
        self.coords.SetFont(wx.Font(small.GetPointSize(), wx.FONTFAMILY_TELETYPE, wx.FONTSTYLE_NORMAL, wx.FONTWEIGHT_NORMAL))
        self.coords.SetForegroundColour(colours["muted"])
        self.coords.SetMinSize((self.coords.GetTextExtent("X -0000.000  Y -0000.000 mm")[0], -1))
        bottom.Add(self.coords, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 6)
        cancel = wx.Button(bar, label="Cancel")
        cancel.Bind(wx.EVT_BUTTON, lambda e: self.Close())
        bottom.Add(cancel, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, pad)
        bar.SetSizer(bottom)

        middle = wx.BoxSizer(wx.HORIZONTAL)
        middle.Add(self.canvas, 1, wx.EXPAND)
        middle.Add(hairline(root, colours, vertical=True), 0, wx.EXPAND)
        middle.Add(palette, 0, wx.EXPAND)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(self.ribbon, 0, wx.EXPAND)
        outer.Add(middle, 1, wx.EXPAND)
        outer.Add(hairline(root, colours), 0, wx.EXPAND)
        outer.Add(bar, 0, wx.EXPAND)
        root.SetSizer(outer)

        self.Bind(wx.EVT_CHAR_HOOK, self.on_key)
        self.Bind(wx.EVT_CLOSE, self.on_close)
        self.on_grid(None)
        self._label_tools()
        self.Layout()
        wx.CallAfter(self.zoom_fit)
        wx.CallAfter(self.refresh)

    # -- state ------------------------------------------------------------------
    def refresh(self) -> None:
        c = self.c
        active = set() if c.placing else {c.tool}
        if c.construction:
            active.add("construction")
        self.ribbon.set_active(active)
        self.construction.SetValue(c.construction)
        label = c.value_label()
        if self.value_label.GetLabel() != label:
            self.value_label.SetLabel(label)
            self.value_label.GetContainingSizer().Layout()
        x, y = c.cursor
        where = f"X {x / MM:.3f}  Y {y / MM:.3f} mm"
        if self.coords.GetLabel() != where:
            self.coords.SetLabel(where)
        text = c.message or c.hint()
        if self.status.GetLabel() != text:
            self.status.SetLabel(text)
        self.canvas.Refresh()

    def zoom_fit(self) -> None:
        self.canvas.fit(list(self.sketch.shapes) + list(self.sketch.reference))

    def on_grid(self, event) -> None:
        choice = GRIDS[self.grid.GetSelection()]
        self.c.grid = 0.0 if choice == "Off" else float(choice) * MM
        self.canvas.Refresh()

    def _label_tools(self) -> None:
        """Tooltips: the name, the key in the chosen preset, and what to do."""
        keys = SHORTCUT_PRESETS[self.shortcuts.GetStringSelection()]
        names = {tool: (label, hint) for tool, label, hint in TOOLS}
        names.update(ACTIONS)
        names["finish"] = ("Finish sketch", "Put the sketch on the board as a group and close.")
        for name, (label, hint) in names.items():
            key = keys.get(name)
            self.ribbon.tips[name] = (f"{label} ({key})" if key else label) + (f"\n{hint}" if hint else "")
            self.ribbon.labels[name] = (label, key)
        for caption, _, menu in RIBBON:
            if menu:
                self.ribbon.tips[MENU + caption] = f"All {caption.lower()} tools"
        key = keys.get("construction")
        self.construction.SetLabel(f"Construction ({key})" if key else "Construction")

    def on_ribbon(self, name: str, keyboard: bool = False) -> None:
        actions = {
            "shape": self.add_shape,
            "construction": self.c.toggle_construction,
            "dxf": self.import_dxf,
            "undo": self.c.undo,
            "redo": self.c.redo,
            "fit": self.zoom_fit,
            "finish": self.finish,
        }
        if name in actions:
            actions[name]()
        else:
            self.c.set_tool(name)
        if self:  # finish() may have closed the window
            if not keyboard:
                self.canvas.SetFocus()
            self.refresh()

    def on_shortcuts(self, event) -> None:
        self._label_tools()
        if self.save_shortcuts:
            self.save_shortcuts(self.shortcuts.GetStringSelection())
        self.canvas.SetFocus()

    def ask_value(self, label: str, current: float) -> Optional[float]:
        with wx.TextEntryDialog(self, label, "QOL-KiCAD: Dimension", f"{current:g}") as dlg:
            if dlg.ShowModal() != wx.ID_OK:
                return None
            try:
                value = float(dlg.GetValue())
            except ValueError:
                return None
        return value if value > 0 else None

    # -- keys -------------------------------------------------------------------
    def on_value(self, event) -> None:
        if self.c.enter(self.value.GetValue()):
            self.value.SetValue("")
            self.canvas.SetFocus()  # so letter keys pick tools again
        self.refresh()

    def on_key(self, event) -> None:
        key = event.GetKeyCode()
        typing = isinstance(self.FindFocus(), wx.TextCtrl)
        command = event.CmdDown() or event.ControlDown()
        if key == wx.WXK_ESCAPE:
            self.c.escape()
            self.value.SetValue("")
            self.canvas.SetFocus()
        elif key == wx.WXK_TAB and self.FindFocus() is self.canvas:
            # the canvas asks for every key, so Tab would never leave it
            self.canvas.Navigate(
                wx.NavigationKeyEvent.IsBackward if event.ShiftDown() else wx.NavigationKeyEvent.IsForward
            )
            return
        elif command and key == ord("Z"):
            self.c.redo() if event.ShiftDown() else self.c.undo()
        elif command and key == ord("Y"):
            self.c.redo()
        elif command and key == ord("A") and not typing:
            self.c.select_all()
        elif key in (wx.WXK_DELETE, wx.WXK_BACK) and not typing:
            self.c.delete_selection()
        elif not typing and not command and 32 < key < 127 and chr(key) in "0123456789.-":
            # typing a number anywhere goes to the value box
            self.value.SetFocus()
            self.value.AppendText(chr(key))
        elif not typing and not command and not event.AltDown() and 65 <= key <= 90:
            tool = tool_for_key(self.shortcuts.GetStringSelection(), chr(key), event.ShiftDown())
            if tool is None:
                event.Skip()
                return
            if tool == "construction":
                self.c.toggle_construction()
            else:
                self.c.set_tool(tool)
        else:
            event.Skip()
            return
        self.refresh()

    # -- actions ----------------------------------------------------------------
    def _view_centre(self) -> Point:
        w, h = self.canvas.GetClientSize()
        return self.canvas.to_board(w / 2, h / 2)

    def _place(self, shapes: List[Shape]) -> None:
        x0, y0, x1, y1 = bbox(shapes)
        self.c.place([s.moved(-(x0 + x1) / 2, -(y0 + y1) / 2) for s in shapes])
        self.canvas.SetFocus()

    def add_shape(self) -> None:
        p = self.ask("sketch_shape", "Add shape", SHAPE_FIELDS)
        if p is None:
            return
        try:
            if p["shape"] == "Slot":
                shapes = generators.slot((0, 0), p["height"] * MM, p["width"] * MM, p["vertical"])
            elif p["shape"] == "Polygon":
                shapes = generators.polygon((0, 0), int(p["sides"]), p["width"] * MM)
            else:
                shapes = generators.rounded_rect((0, 0), p["width"] * MM, p["height"] * MM, p["radius"] * MM)
        except ValueError as e:
            wx.MessageBox(str(e), "QOL-KiCAD", wx.OK | wx.ICON_ERROR, self)
            return
        self._place(shapes)

    def import_dxf(self) -> None:
        result = self.read_dxf()
        if result is None:
            return
        shapes, message = result
        self._place(shapes)
        self.c.message = message

    def finish(self) -> None:
        shapes = list(self.sketch.shapes)
        real = store.split(shapes)[0]
        if not real and not self.editing:
            wx.MessageBox("The sketch has no edges to put on the board.", "QOL-KiCAD", wx.OK | wx.ICON_INFORMATION, self)
            return
        if not real and shapes:
            text = "Only construction lines are left. Keep at least one normal edge: the group on the board is what holds them."
            wx.MessageBox(text, "QOL-KiCAD", wx.OK | wx.ICON_INFORMATION, self)
            return
        loose = open_ends(real)
        if loose and self.layer.GetStringSelection() == "Edge.Cuts":
            text = f"The sketch has {loose} open end{'s' if loose != 1 else ''}, so it is not a closed outline.\nInsert it anyway?"
            if wx.MessageBox(text, "QOL-KiCAD", wx.YES_NO | wx.ICON_WARNING, self) != wx.YES:
                return
        try:
            message = self.on_finish(shapes, self.layer.GetSelection(), self.name.GetValue())
        except Exception as e:
            wx.MessageBox(f"Could not write to the board:\n{type(e).__name__}: {e}", "QOL-KiCAD", wx.OK | wx.ICON_ERROR, self)
            return
        self._saved = shapes
        if message:
            wx.MessageBox(message, "QOL-KiCAD", wx.OK | wx.ICON_INFORMATION, self)
        self.Destroy()

    def on_close(self, event) -> None:
        if event.CanVeto() and list(self.sketch.shapes) != self._saved:
            text = "Close the sketch without putting it on the board?"
            if wx.MessageBox(text, "QOL-KiCAD", wx.YES_NO | wx.ICON_QUESTION, self) != wx.YES:
                event.Veto()
                return
        self.Destroy()
