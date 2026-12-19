"""The sketch window: KiCad-style toolbars, a canvas and a value box around a Controller."""

from __future__ import annotations

import math
import os
from typing import Callable, List, Optional, Sequence, Tuple

import wx

from .. import generators
from ..geom import Line, Point, Shape, bbox, dist, sample
from . import store
from .layers import config_dir, layer_colour, user_theme
from .model import TOL, Sketch
from .tools import MM, SHORTCUT_PRESETS, TOOLS, Controller, tool_for_key

GRIDS = ["Off", "0.1", "0.25", "0.5", "1", "2.54", "5", "10"]
PICK_PX = 8

# The canvas uses the PCB editor's default colours. Everything around it is the system's own
# window colour and native controls, as in KiCad.
BACKGROUND = wx.Colour(0, 16, 35)
GRID = wx.Colour(255, 255, 255, 14)
GRID_MAJOR = wx.Colour(255, 255, 255, 34)
AXIS_X = wx.Colour(226, 84, 84, 170)
AXIS_Y = wx.Colour(96, 196, 110, 170)
REFERENCE = wx.Colour(132, 138, 150)
CONSTRUCTION = wx.Colour(255, 140, 40)
SELECTED = wx.Colour(255, 255, 255)
PREVIEW = wx.Colour(200, 220, 255)
SNAP = wx.Colour(120, 255, 140)
TEXT = wx.Colour(226, 228, 232)  # labels on the canvas


def is_dark() -> bool:
    try:
        return wx.SystemSettings.GetAppearance().IsDark()
    except AttributeError:  # older wxPython
        return False



ICONS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icons", "sketch")

# The toolbar is in named segments. An entry is a tool or action, or a tuple of tools that share
# one button: it shows the last one used and a long press or right click lists the others.
TOP_BAR = (
    ("Select", ("select",)),
    (
        "Create",
        (
            ("line", "midline"),
            ("arc", "arcc", "tangent"),
            ("rect", "rect3", "rectc"),
            ("circle", "circle2", "circle3"),
            ("polygon", "polygon_in"),
            ("slot", "slot_overall"),
            "ellipse",
            "construction",
        ),
    ),
    (
        "Modify",
        ("fillet", "chamfer", "offset", "trim", "extend", "break", "move", "copy", "rotate", "scale", "mirror",
         ("pattern_circular", "pattern_rect")),
    ),
    ("Constraints", ("horizontal", "parallel", "perpendicular", "equal", "collinear", "concentric")),
    ("Inspect", ("dimension", "measure")),
    ("Insert", ("dxf", "shape")),
    ("View", ("undo", "redo", "fit")),
)


ACTIONS = {
    "shape": ("Shape by size...", "Rounded rectangle, slot or polygon by size."),
    "construction": ("Construction", "Draw new edges as construction lines, or switch the selected edges."),
    "dxf": ("Insert DXF", "Read a DXF file and place it in the sketch."),
    "undo": ("Undo", "Cmd/Ctrl+Z"),
    "redo": ("Redo", "Shift+Cmd/Ctrl+Z"),
    "fit": ("Zoom to fit", ""),
}
CELL, ICON, BAR = 30, 24, 34  # button, icon and toolbar thickness, as in KiCad's toolbars
CAPTION = 14  # the row of segment names under the buttons
GREEN = wx.Colour(46, 160, 67)  # the finish check mark
ACCENT = wx.Colour(26, 129, 196)  # the blue of KiCad's icons and of its checked toolbar buttons
HOLD_MS = 350  # how long a press takes to open a button's list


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
        self.edge = wx.Colour(208, 210, 205)  # the layer's colour in KiCad; the frame sets it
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
        self._stroke(gc, [s for s in plain if not s.construction], self.edge, 2.5)
        self._stroke(gc, [s for s in chosen if s.construction], SELECTED, 2, wx.PENSTYLE_LONG_DASH)
        self._stroke(gc, [s for s in chosen if not s.construction], SELECTED, 3)

        gc.SetPen(gc.CreatePen(wx.GraphicsPenInfo(BACKGROUND).Width(1.5)))  # wx.Pen takes no float width on Windows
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


class ToolBar(wx.Window):
    """A row of icon buttons like KiCad's toolbars, in segments with their name underneath.

    It sits on the system's window colour. The active tool has KiCad's blue checked look.
    Tab reaches the toolbar, the arrow keys move along it, Space or Enter presses,
    and Down opens the list of a button that has one.
    """

    def __init__(self, parent, groups, on_click: Callable[[str, bool], None]):
        super().__init__(parent, style=wx.FULL_REPAINT_ON_RESIZE | wx.WANTS_CHARS)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.SetFont(parent.GetFont().Smaller().Smaller())
        self.groups, self.on_click = groups, on_click
        cells, _, spans = self._layout()
        self.SetMinSize((spans[-1][2] + 6, BAR + CAPTION))  # the window never clips a button
        self.active: set = set()
        self.tips: dict = {}
        self.labels: dict = {}  # name -> (label, key), for the lists
        self.shown = {e: e[0] for _, group in groups for e in group if isinstance(e, tuple)}
        self.entries = [e for _, group in groups for e in group]
        self.hover = self.pressed = None  # entries
        self.focus = self.entries[0]
        self.held = False
        self.timer = wx.Timer(self)
        self.dark = is_dark()
        self.bitmaps = {}
        for name in (n for e in self.entries for n in (e if isinstance(e, tuple) else (e,))):
            path = os.path.join(ICONS, name + ("_dark" if self.dark else "") + ".png")
            self.bitmaps[name] = wx.Bitmap(path, wx.BITMAP_TYPE_PNG) if os.path.exists(path) else None
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_MOTION, self.on_motion)
        self.Bind(wx.EVT_LEAVE_WINDOW, self.on_leave)
        self.Bind(wx.EVT_LEFT_DOWN, self.on_down)
        self.Bind(wx.EVT_LEFT_UP, self.on_up)
        self.Bind(wx.EVT_RIGHT_DOWN, self.on_right)
        self.Bind(wx.EVT_TIMER, self.on_hold)
        self.Bind(wx.EVT_KEY_DOWN, self.on_key)
        self.Bind(wx.EVT_SET_FOCUS, lambda e: self.Refresh())
        self.Bind(wx.EVT_KILL_FOCUS, lambda e: self.Refresh())

    def name_of(self, entry) -> str:
        return self.shown[entry] if isinstance(entry, tuple) else entry

    def _layout(self):
        """Buttons as (entry, x, y), separator positions and segments as (name, left, right)."""
        cells, separators, spans = [], [], []
        across, along = (BAR - CELL) // 2, 6
        for label, group in self.groups:
            if cells:
                separators.append(along + 5)
                along += 11
            left = along
            for entry in group:
                cells.append((entry, along, across))
                along += CELL
            spans.append((label, left, along))
        return cells, separators, spans

    def _at(self, x: int, y: int):
        return next((e for e, cx, cy in self._layout()[0] if cx <= x < cx + CELL and cy <= y < cy + CELL), None)

    def set_active(self, active: set) -> None:
        for entry in self.shown:
            for name in entry:
                if name in active:
                    self.shown[entry] = name
        if active != self.active:
            self.active = set(active)
        self.Refresh()

    def on_motion(self, event) -> None:
        entry = self._at(event.GetX(), event.GetY())
        if entry != self.hover:
            self.hover = entry
            self.SetToolTip(self.tips.get(self.name_of(entry), "") if entry else "")
            self.Refresh()

    def on_leave(self, event) -> None:
        self.timer.Stop()
        if self.hover is not None or self.pressed is not None:
            self.hover = self.pressed = None
            self.Refresh()

    def on_down(self, event) -> None:
        self.pressed = self._at(event.GetX(), event.GetY())
        self.held = False
        if isinstance(self.pressed, tuple):
            self.timer.StartOnce(HOLD_MS)
        self.Refresh()

    def on_up(self, event) -> None:
        self.timer.Stop()
        entry, self.pressed = self.pressed, None
        self.Refresh()
        if entry and not self.held and entry == self._at(event.GetX(), event.GetY()):
            self.focus = entry
            self.on_click(self.name_of(entry), False)

    def on_hold(self, event) -> None:
        entry, self.held = self.pressed, True
        if isinstance(entry, tuple):
            self.show_list(entry)

    def on_right(self, event) -> None:
        entry = self._at(event.GetX(), event.GetY())
        if isinstance(entry, tuple):
            self.show_list(entry)

    def show_list(self, entry, keyboard: bool = False) -> None:
        """List the tools that share a button; the chosen one is clicked and stays on the button."""
        chosen: List[str] = []
        menu = wx.Menu()
        for name in entry:
            label, key = self.labels.get(name, (name, None))
            item = wx.MenuItem(menu, wx.ID_ANY, f"{label}\t{key}" if key else label)
            if self.bitmaps.get(name):
                bitmap = wx.Bitmap(self.bitmaps[name].ConvertToImage().Scale(40, 40, wx.IMAGE_QUALITY_HIGH))
                bitmap.SetScaleFactor(2)  # 20 px, sharp on high-density screens
                item.SetBitmap(bitmap)
            menu.Append(item)
            self.Bind(wx.EVT_MENU, lambda e, n=name: chosen.append(n), item)
        x, y = next((cx, cy) for e, cx, cy in self._layout()[0] if e == entry)
        self.hover = self.pressed = None
        self.PopupMenu(menu, (int(x), int(y) + CELL))
        menu.Destroy()
        if chosen:
            self.focus = entry
            self.on_click(chosen[0], keyboard)

    def on_key(self, event) -> None:
        key = event.GetKeyCode()
        if key in (wx.WXK_LEFT, wx.WXK_RIGHT):
            step = 1 if key == wx.WXK_RIGHT else -1
            self.focus = self.entries[(self.entries.index(self.focus) + step) % len(self.entries)]
            self.Refresh()
        elif key == wx.WXK_DOWN and isinstance(self.focus, tuple):
            self.show_list(self.focus, True)
        elif key in (wx.WXK_SPACE, wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            if not event.IsAutoRepeat():  # a held key must not undo twice
                self.on_click(self.name_of(self.focus), True)
        elif key == wx.WXK_TAB:
            self.Navigate(wx.NavigationKeyEvent.IsBackward if event.ShiftDown() else wx.NavigationKeyEvent.IsForward)
        else:
            event.Skip()

    def on_paint(self, event) -> None:
        dc = wx.AutoBufferedPaintDC(self)
        dc.SetBackground(wx.Brush(wx.SystemSettings.GetColour(wx.SYS_COLOUR_WINDOW if self.dark else wx.SYS_COLOUR_BTNFACE)))
        dc.Clear()
        gc = wx.GraphicsContext.Create(dc)
        ink = (255, 255, 255) if self.dark else (0, 0, 0)
        focused = self.HasFocus()
        cells, separators, spans = self._layout()
        gc.SetPen(wx.Pen(wx.Colour(*ink, 50), 1))
        for at in separators:
            gc.StrokeLine(at + 0.5, 5, at + 0.5, BAR + CAPTION - 4)
        gc.SetFont(self.GetFont(), wx.Colour(*ink, 150))
        for label, left, right in spans:
            width = gc.GetTextExtent(label.upper())[0]
            if width <= right - left + 8:  # a one-button segment has no room for a long name
                gc.DrawText(label.upper(), (left + right - width) / 2, BAR - 2)
        for entry, x, y in cells:
            name = self.name_of(entry)
            hover, pressed = entry == self.hover, entry == self.pressed
            if name in self.active:
                gc.SetBrush(wx.Brush(wx.Colour(26, 129, 196, 90 if pressed else 60)))
                gc.SetPen(wx.Pen(ACCENT, 1))
                gc.DrawRoundedRectangle(x + 0.5, y + 0.5, CELL - 1, CELL - 1, 2)
            elif hover or pressed:
                gc.SetPen(wx.TRANSPARENT_PEN)
                gc.SetBrush(wx.Brush(wx.Colour(*ink, 50 if pressed else 26)))
                gc.DrawRoundedRectangle(x, y, CELL, CELL, 2)
            if self.bitmaps[name]:
                gc.DrawBitmap(self.bitmaps[name], x + (CELL - ICON) / 2, y + (CELL - ICON) / 2, ICON, ICON)
            if isinstance(entry, tuple):  # KiCad's corner mark of a button with a list
                gc.SetPen(wx.TRANSPARENT_PEN)
                gc.SetBrush(wx.Brush(wx.Colour(*ink, 190)))
                corner = gc.CreatePath()
                corner.MoveToPoint(x + CELL - 2, y + CELL - 8)
                corner.AddLineToPoint(x + CELL - 2, y + CELL - 2)
                corner.AddLineToPoint(x + CELL - 8, y + CELL - 2)
                corner.CloseSubpath()
                gc.FillPath(corner)
            if focused and entry == self.focus:
                gc.SetPen(wx.Pen(ACCENT, 2))
                gc.SetBrush(wx.TRANSPARENT_BRUSH)
                gc.DrawRoundedRectangle(x - 1, y - 1, CELL + 2, CELL + 2, 3)


def swatch(colour: wx.Colour, size: int) -> wx.Bitmap:
    """A layer's colour as a square, like the PCB editor's layer list."""
    bitmap = wx.Bitmap.FromRGBA(size * 2, size * 2, 0, 0, 0, 0)
    dc = wx.MemoryDC(bitmap)
    gc = wx.GraphicsContext.Create(dc)
    gc.SetPen(wx.Pen(wx.Colour(128, 128, 128), 2))
    gc.SetBrush(wx.Brush(colour))
    gc.DrawRectangle(1, 1, size * 2 - 2, size * 2 - 2)
    del gc
    dc.SelectObject(wx.NullBitmap)
    bitmap.SetScaleFactor(2)
    return bitmap


def check_bitmap(size: int = 30) -> wx.Bitmap:
    """The green check mark that finishes the sketch."""
    bitmap = wx.Bitmap.FromRGBA(size * 2, size * 2, 0, 0, 0, 0)
    dc = wx.MemoryDC(bitmap)
    gc = wx.GraphicsContext.Create(dc)
    gc.Scale(size * 2 / 30, size * 2 / 30)
    gc.SetPen(wx.TRANSPARENT_PEN)
    gc.SetBrush(wx.Brush(GREEN))
    gc.DrawEllipse(1, 1, 28, 28)
    pen = wx.Pen(wx.WHITE, 3)
    pen.SetCap(wx.CAP_ROUND)
    pen.SetJoin(wx.JOIN_ROUND)
    gc.SetPen(pen)
    gc.StrokeLines([(8.5, 15.5), (13, 20), (21.5, 10.5)])
    del gc
    dc.SelectObject(wx.NullBitmap)
    bitmap.SetScaleFactor(2)
    return bitmap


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
        kicad_version: str = "",
    ):
        title = "QOL-KiCAD: Sketch" + (f" (editing group '{name}')" if editing else "")
        super().__init__(None, title=title, size=(1240, 800))
        self.sketch = Sketch(shapes, reference)
        self.c = Controller(self.sketch, ask_value=self.ask_value)
        self.on_finish, self.ask, self.read_dxf = on_finish, ask, read_dxf
        self.editing = editing
        self._saved = list(self.sketch.shapes)

        root = wx.Panel(self)
        self.canvas = Canvas(root, self.c, self.refresh)
        self.top_bar = ToolBar(root, TOP_BAR, self.on_tool)
        self.bars = (self.top_bar,)
        small = self.GetFont().Smaller()
        self.layers, self.layer_index = list(layers), layer_index
        theme = user_theme(config_dir(kicad_version))
        self.layer_colours = [wx.Colour(*layer_colour(v, theme)) for v in self.layers]

        # the strip on the right, built like the toolbar's segments: finish, group name, layer
        side = wx.BoxSizer(wx.VERTICAL)
        tiny = small.Smaller()
        grey = wx.SystemSettings.GetColour(wx.SYS_COLOUR_GRAYTEXT)

        def segment(label: str, content, flag: int = wx.ALIGN_CENTER_HORIZONTAL) -> None:
            if side.GetItemCount():
                side.Add(wx.StaticLine(root), 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 5)
            side.Add(content, 0, flag | wx.LEFT | wx.RIGHT | wx.TOP, 6)
            text = wx.StaticText(root, label=label.upper())
            text.SetFont(tiny)
            text.SetForegroundColour(grey)
            side.Add(text, 0, wx.ALIGN_CENTER_HORIZONTAL | wx.TOP | wx.BOTTOM, 3)

        finish_text = "Update group" if editing else "Finish sketch"
        finish = wx.BitmapButton(root, bitmap=check_bitmap(ICON), style=wx.BORDER_NONE)
        finish.SetLabel(finish_text)  # for screen readers
        finish.SetToolTip(f"{finish_text}: put the sketch on the board as a group and close")
        finish.Bind(wx.EVT_BUTTON, lambda e: self.finish())
        segment("Update" if editing else "Finish", finish)
        self.name = wx.TextCtrl(root, value=name or "outline", size=(96, -1))
        self.name.SetWindowVariant(wx.WINDOW_VARIANT_SMALL)
        self.name.SetToolTip("Name of the group the sketch becomes on the board")
        segment("Group", self.name, wx.EXPAND)
        row = wx.BoxSizer(wx.HORIZONTAL)
        self.layer = wx.BitmapButton(root, bitmap=swatch(self.layer_colours[layer_index], 14), style=wx.BORDER_NONE)
        self.layer.SetToolTip("Board layer the edges are put on. Click to change it.")
        self.layer.Bind(wx.EVT_BUTTON, self.on_layer)
        row.Add(self.layer, 0, wx.ALIGN_CENTER_VERTICAL)
        self.layer_text = wx.StaticText(root, label=self.layers[layer_index])
        self.layer_text.SetFont(small)
        self.layer_text.Bind(wx.EVT_LEFT_UP, self.on_layer)
        row.Add(self.layer_text, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 5)
        segment("Layer", row)
        self.canvas.edge = self.layer_colours[layer_index]

        # the bottom row: the value box and the hint, then read-outs and settings like KiCad's status bar
        bottom = wx.BoxSizer(wx.HORIZONTAL)
        self.value_label = wx.StaticText(root, label="Value")
        self.value_label.SetFont(small)
        bottom.Add(self.value_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 8)
        self.value = wx.TextCtrl(root, size=(110, -1), style=wx.TE_PROCESS_ENTER)
        self.value.SetFont(small)
        self.value.Bind(wx.EVT_TEXT_ENTER, self.on_value)
        bottom.Add(self.value, 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 4)
        self.status = wx.StaticText(root, label="", style=wx.ST_ELLIPSIZE_END)
        self.status.SetFont(small)
        bottom.Add(self.status, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 8)
        self.coords = wx.StaticText(root, label="", style=wx.ST_NO_AUTORESIZE)
        self.coords.SetFont(small)
        self.coords.SetMinSize((self.coords.GetTextExtent("X -0000.0000  Y -0000.0000")[0] + 16, -1))
        bottom.Add(self.coords, 0, wx.ALIGN_CENTER_VERTICAL)

        def option(label: str, control, tip: str = "") -> None:
            text = wx.StaticText(root, label=label)
            text.SetFont(small)
            control.SetFont(small)
            control.SetToolTip(tip)
            bottom.Add(text, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 8)
            bottom.Add(control, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, 4)

        self.grid = wx.Choice(root, choices=[g if g == "Off" else f"{g} mm" for g in GRIDS])
        option("Grid", self.grid)
        self.grid.SetSelection(GRIDS.index("1"))  # after option(): a new font clears the selection on macOS
        self.grid.Bind(wx.EVT_CHOICE, self.on_grid)
        self.shortcuts = wx.Choice(root, choices=list(SHORTCUT_PRESETS))
        option("Keys", self.shortcuts, "Keys that pick a sketch tool, laid out like this CAD program")
        self.shortcuts.SetStringSelection(shortcuts if shortcuts in SHORTCUT_PRESETS else "QOL")
        self.shortcuts.Bind(wx.EVT_CHOICE, self.on_shortcuts)
        self.save_shortcuts = save_shortcuts
        cancel = wx.Button(root, label="Cancel")
        cancel.SetFont(small)
        cancel.Bind(wx.EVT_BUTTON, lambda e: self.Close())
        bottom.Add(cancel, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, 8)

        middle = wx.BoxSizer(wx.HORIZONTAL)
        middle.Add(self.canvas, 1, wx.EXPAND)
        middle.Add(side, 0, wx.EXPAND)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(self.top_bar, 0, wx.EXPAND)
        outer.Add(middle, 1, wx.EXPAND)
        outer.Add(bottom, 0, wx.EXPAND)
        root.SetSizer(outer)
        self.SetMinClientSize(outer.GetMinSize())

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
        for bar in self.bars:
            bar.set_active(active)
        label = c.value_label()
        if self.value_label.GetLabel() != label:
            self.value_label.SetLabel(label)
            self.value_label.GetContainingSizer().Layout()
        x, y = c.cursor
        where = f"X {x / MM:.4f}  Y {y / MM:.4f}"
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
        keys = SHORTCUT_PRESETS[self.shortcuts.GetString(self.shortcuts.GetSelection())]
        names = {tool: (label, hint) for tool, label, hint in TOOLS}
        names.update(ACTIONS)
        for name, (label, hint) in names.items():
            key = keys.get(name)
            for bar in self.bars:
                bar.tips[name] = (f"{label} ({key})" if key else label) + (f"\n{hint}" if hint else "")
                bar.labels[name] = (label, key)

    def on_tool(self, name: str, keyboard: bool = False) -> None:
        actions = {
            "shape": self.add_shape,
            "construction": self.c.toggle_construction,
            "dxf": self.import_dxf,
            "undo": self.c.undo,
            "redo": self.c.redo,
            "fit": self.zoom_fit,
        }
        if name in actions:
            actions[name]()
        else:
            self.c.set_tool(name)
        if self:  # finish() may have closed the window
            if not keyboard:
                self.canvas.SetFocus()
            self.refresh()

    def on_layer(self, event) -> None:
        """List the layers, each with its colour, and switch to the chosen one."""
        chosen: List[int] = []
        menu = wx.Menu()
        for i, layer in enumerate(self.layers):
            item = wx.MenuItem(menu, wx.ID_ANY, layer)
            item.SetBitmap(swatch(self.layer_colours[i], 14))
            menu.Append(item)
            self.Bind(wx.EVT_MENU, lambda e, i=i: chosen.append(i), item)
        self.PopupMenu(menu)
        menu.Destroy()
        if chosen:
            self.layer_index = chosen[0]
            self.layer.SetBitmap(swatch(self.layer_colours[self.layer_index], 14))
            self.layer_text.SetLabel(self.layers[self.layer_index])
            self.layer_text.GetContainingSizer().Layout()
            self.Layout()
            self.canvas.edge = self.layer_colours[self.layer_index]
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
        if loose and self.layers[self.layer_index] == "Edge.Cuts":
            text = f"The sketch has {loose} open end{'s' if loose != 1 else ''}, so it is not a closed outline.\nInsert it anyway?"
            if wx.MessageBox(text, "QOL-KiCAD", wx.YES_NO | wx.ICON_WARNING, self) != wx.YES:
                return
        try:
            message = self.on_finish(shapes, self.layer_index, self.name.GetValue())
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
