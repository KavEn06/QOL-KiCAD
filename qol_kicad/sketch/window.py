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

# One neutral dark surface, 1 px borders and a single accent colour, on an 8 px grid.
BACKGROUND = wx.Colour(14, 15, 17)
GRID = wx.Colour(40, 42, 48)
REFERENCE = wx.Colour(110, 115, 126)
EDGE = wx.Colour(86, 164, 255)
CONSTRUCTION = wx.Colour(255, 152, 56)
SELECTED = wx.Colour(255, 255, 255)
PREVIEW = wx.Colour(170, 210, 255)
SNAP = wx.Colour(120, 255, 140)
TEXT = wx.Colour(230, 231, 235)
DIM = wx.Colour(138, 143, 152)
PANEL = wx.Colour(22, 23, 26)
BORDER = wx.Colour(40, 42, 47)
HOVER = wx.Colour(33, 35, 40)
PRESSED = wx.Colour(44, 47, 54)
ACTIVE = wx.Colour(27, 36, 54)
ACCENT = wx.Colour(76, 141, 246)
ACCENT_HOVER = wx.Colour(98, 157, 250)
ACCENT_PRESSED = wx.Colour(58, 118, 216)

ICONS = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), "icons", "sketch")

# Toolbar: (group caption, [button names]). Tools come from TOOLS; the rest are ACTIONS.
RIBBON = (
    ("Create", ("line", "arc", "tangent", "circle", "rect", "shape", "construction")),
    ("Modify", ("trim", "extend", "fillet", "chamfer", "offset", "mirror")),
    ("Inspect", ("dimension",)),
    ("Insert", ("dxf",)),
    ("Select", ("select",)),
    ("View", ("undo", "redo", "fit")),
)
ACTIONS = {
    "shape": ("Add shape", "Rounded rectangle, slot or polygon by size."),
    "construction": ("Construction", "Draw new edges as construction lines, or switch the selected edges."),
    "dxf": ("Insert DXF", "Read a DXF file and place it in the sketch."),
    "undo": ("Undo", "Cmd/Ctrl+Z"),
    "redo": ("Redo", "Shift+Cmd/Ctrl+Z"),
    "fit": ("Zoom to fit", ""),
}
GRID8 = 8
CELL, ICON, RIBBON_H = 32, 22, 64  # button, icon and toolbar height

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
        gc.SetPen(wx.Pen(colour, max(1, int(round(width))), style))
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
            gc.SetPen(wx.Pen(GRID, 1))
            x0, y0 = self.to_board(0, 0)
            path = gc.CreatePath()
            gx = math.floor(x0 / step) * step
            while (gx - self.origin[0]) * self.scale < w:
                gy = math.floor(y0 / step) * step
                while (gy - self.origin[1]) * self.scale < h:
                    px, py = self.to_screen((gx, gy))
                    path.MoveToPoint(px - 1, py)
                    path.AddLineToPoint(px + 1, py)
                    gy += step
                gx += step
            gc.StrokePath(path)

        self._stroke(gc, sk.reference, REFERENCE, 1, wx.PENSTYLE_SHORT_DASH)
        plain = [s for i, s in enumerate(sk.shapes) if i not in c.selection]
        chosen = [s for i, s in enumerate(sk.shapes) if i in c.selection]
        self._stroke(gc, [s for s in plain if s.construction], CONSTRUCTION, 1.5, wx.PENSTYLE_LONG_DASH)
        self._stroke(gc, [s for s in plain if not s.construction], EDGE, 2)
        self._stroke(gc, [s for s in chosen if s.construction], SELECTED, 2, wx.PENSTYLE_LONG_DASH)
        self._stroke(gc, [s for s in chosen if not s.construction], SELECTED, 3)

        gc.SetPen(wx.TRANSPARENT_PEN)
        for i, s in enumerate(sk.shapes):
            if s.closed:
                continue
            gc.SetBrush(wx.Brush(SELECTED if i in c.selection else CONSTRUCTION if s.construction else TEXT))
            for p in (s.start, s.end):
                x, y = self.to_screen(p)
                gc.DrawEllipse(x - 3, y - 3, 6, 6)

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
        gc.SetPen(wx.Pen(BORDER, 1))
        gc.SetBrush(wx.Brush(PANEL))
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

    Tools are quiet icon buttons; the finish button is the one filled, accent-coloured control.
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
        self.hover: Optional[str] = None
        self.pressed: Optional[str] = None
        self.names = [n for _, names in RIBBON for n in names] + ["finish"]
        self.focus = self.names[0]
        self.bitmaps = {}
        for name in self.names[:-1]:
            path = os.path.join(ICONS, name + ".png")
            self.bitmaps[name] = wx.Bitmap(path, wx.BITMAP_TYPE_PNG) if os.path.exists(path) else None
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_MOTION, self.on_motion)
        self.Bind(wx.EVT_LEAVE_WINDOW, self.on_leave)
        self.Bind(wx.EVT_LEFT_DOWN, self.on_down)
        self.Bind(wx.EVT_LEFT_UP, self.on_up)
        self.Bind(wx.EVT_KEY_DOWN, self.on_key)
        self.Bind(wx.EVT_SET_FOCUS, lambda e: self.Refresh())
        self.Bind(wx.EVT_KILL_FOCUS, lambda e: self.Refresh())

    def _cells(self):
        """(name, x, y, w, h) of every button, and (caption, x, w) of every group."""
        cells, groups, x = [], [], 2 * GRID8
        pitch = CELL + GRID8
        for caption, names in RIBBON:
            for k, name in enumerate(names):
                cells.append((name, x + k * pitch, GRID8, CELL, CELL))
            width = len(names) * pitch - GRID8
            groups.append((caption, x, width))
            x += width + 3 * GRID8
        fw = 17 * GRID8
        cells.append(("finish", max(x, self.GetClientSize()[0] - fw - 2 * GRID8), 2 * GRID8, fw, CELL))
        return cells, groups

    def _at(self, x: int, y: int) -> Optional[str]:
        return next((n for n, cx, cy, cw, ch in self._cells()[0] if cx <= x < cx + cw and cy <= y < cy + ch), None)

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
            self.on_click(name, False)

    def on_key(self, event) -> None:
        key = event.GetKeyCode()
        if key in (wx.WXK_LEFT, wx.WXK_RIGHT):
            step = 1 if key == wx.WXK_RIGHT else -1
            self.focus = self.names[(self.names.index(self.focus) + step) % len(self.names)]
            self.Refresh()
        elif key in (wx.WXK_SPACE, wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            self.on_click(self.focus, True)
        elif key == wx.WXK_TAB:
            self.Navigate(wx.NavigationKeyEvent.IsBackward if event.ShiftDown() else wx.NavigationKeyEvent.IsForward)
        else:
            event.Skip()

    def on_paint(self, event) -> None:
        dc = wx.AutoBufferedPaintDC(self)
        dc.SetBackground(wx.Brush(PANEL))
        dc.Clear()
        gc = wx.GraphicsContext.Create(dc)
        w, h = self.GetClientSize()
        cells, groups = self._cells()
        focused = self.HasFocus()
        for name, x, y, cw, ch in cells:
            hover, pressed = name == self.hover, name == self.pressed
            if name == "finish":
                gc.SetPen(wx.TRANSPARENT_PEN)
                gc.SetBrush(wx.Brush(ACCENT_PRESSED if pressed else ACCENT_HOVER if hover else ACCENT))
                gc.DrawRoundedRectangle(x, y, cw, ch, 6)
                gc.SetFont(self.GetFont().Bold(), wx.WHITE)
                tw, th = gc.GetTextExtent(self.finish_label)
                gc.DrawText(self.finish_label, x + (cw - tw) / 2, y + (ch - th) / 2)
            else:
                on = name in self.active
                if on or hover or pressed:
                    gc.SetPen(wx.Pen(ACCENT, 1) if on else wx.TRANSPARENT_PEN)
                    gc.SetBrush(wx.Brush(PRESSED if pressed else ACTIVE if on else HOVER))
                    gc.DrawRoundedRectangle(x + 0.5, y + 0.5, cw - 1, ch - 1, 6)
                if self.bitmaps[name]:
                    gc.DrawBitmap(self.bitmaps[name], x + (cw - ICON) / 2, y + (ch - ICON) / 2, ICON, ICON)
            if focused and name == self.focus:
                gc.SetPen(wx.Pen(TEXT, 1))
                gc.SetBrush(wx.TRANSPARENT_BRUSH)
                gc.DrawRoundedRectangle(x - 2.5, y - 2.5, cw + 5, ch + 5, 8)
        gc.SetFont(self.GetFont().Scaled(0.8), DIM)
        for caption, x, gw in groups:
            tw, th = gc.GetTextExtent(caption)
            gc.DrawText(caption, x + (gw - tw) / 2, GRID8 + CELL + (h - GRID8 - CELL - th) / 2 - 1)
            gc.SetPen(wx.Pen(BORDER, 1))
            gc.StrokeLine(x + gw + 1.5 * GRID8 + 0.5, GRID8, x + gw + 1.5 * GRID8 + 0.5, h - GRID8)
        gc.SetPen(wx.Pen(BORDER, 1))
        gc.StrokeLine(0, h - 0.5, w, h - 0.5)


class QuietButton(wx.Window):
    """A secondary button: text in a 1 px border, with hover, pressed and focus states."""

    def __init__(self, parent, label: str, on_click: Callable[[], None]):
        super().__init__(parent, style=wx.WANTS_CHARS)
        self.SetBackgroundStyle(wx.BG_STYLE_PAINT)
        self.label, self.on_click = label, on_click
        self.hover = self.pressed = False
        tw, _ = self.GetTextExtent(label)
        self.SetMinSize((tw + 4 * GRID8, 28))
        self.Bind(wx.EVT_PAINT, self.on_paint)
        self.Bind(wx.EVT_ENTER_WINDOW, lambda e: self._set(hover=True))
        self.Bind(wx.EVT_LEAVE_WINDOW, lambda e: self._set(hover=False, pressed=False))
        self.Bind(wx.EVT_LEFT_DOWN, lambda e: self._set(pressed=True))
        self.Bind(wx.EVT_LEFT_UP, self.on_up)
        self.Bind(wx.EVT_KEY_DOWN, self.on_key)
        self.Bind(wx.EVT_SET_FOCUS, lambda e: self.Refresh())
        self.Bind(wx.EVT_KILL_FOCUS, lambda e: self.Refresh())

    def _set(self, **state) -> None:
        self.__dict__.update(state)
        self.Refresh()

    def on_up(self, event) -> None:
        was = self.pressed
        self._set(pressed=False)
        if was:
            self.on_click()

    def on_key(self, event) -> None:
        if event.GetKeyCode() in (wx.WXK_SPACE, wx.WXK_RETURN, wx.WXK_NUMPAD_ENTER):
            self.on_click()
        elif event.GetKeyCode() == wx.WXK_TAB:
            self.Navigate(wx.NavigationKeyEvent.IsBackward if event.ShiftDown() else wx.NavigationKeyEvent.IsForward)
        else:
            event.Skip()

    def on_paint(self, event) -> None:
        dc = wx.AutoBufferedPaintDC(self)
        dc.SetBackground(wx.Brush(PANEL))
        dc.Clear()
        gc = wx.GraphicsContext.Create(dc)
        w, h = self.GetClientSize()
        gc.SetPen(wx.Pen(TEXT if self.HasFocus() else BORDER, 1))
        gc.SetBrush(wx.Brush(PRESSED if self.pressed else HOVER if self.hover else PANEL))
        gc.DrawRoundedRectangle(0.5, 0.5, w - 1, h - 1, 6)
        gc.SetFont(self.GetFont(), TEXT)
        tw, th = gc.GetTextExtent(self.label)
        gc.DrawText(self.label, (w - tw) / 2, (h - th) / 2)


def describe(s: Shape) -> str:
    if isinstance(s, Line):
        angle = math.degrees(math.atan2(-(s.b[1] - s.a[1]), s.b[0] - s.a[0])) % 360
        return f"{s.length / MM:.3f} mm  {angle:.1f}°"
    if s.closed:
        return f"R {s.r / MM:.3f} mm"
    return f"R {s.r / MM:.3f} mm  {abs(math.degrees(s.sweep)):.1f}°"


def open_ends(shapes: Sequence[Shape]) -> int:
    ends = [p for s in shapes if not s.closed for p in (s.start, s.end)]
    return sum(1 for p in ends if sum(1 for q in ends if dist(p, q) <= TOL) != 2)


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
        super().__init__(None, title=title, size=(1180, 780))
        self.sketch = Sketch(shapes, reference)
        self.c = Controller(self.sketch, ask_value=self.ask_value)
        self.on_finish, self.ask, self.read_dxf = on_finish, ask, read_dxf
        self.editing = editing
        self._saved = list(self.sketch.shapes)

        root = wx.Panel(self)
        root.SetBackgroundColour(BORDER)  # shows through the 1 px gaps between the panes
        self.canvas = Canvas(root, self.c, self.refresh)
        self.ribbon = Ribbon(root, self.on_ribbon, "Update group" if editing else "Finish sketch")
        pad = 2 * GRID8

        def text(parent, label: str, colour=TEXT, scale: float = 1.0):
            t = wx.StaticText(parent, label=label)
            t.SetForegroundColour(colour)
            if scale != 1.0:
                t.SetFont(t.GetFont().Scaled(scale))
            return t

        palette = wx.Panel(root)
        palette.SetBackgroundColour(PANEL)
        rows = wx.BoxSizer(wx.VERTICAL)
        title = text(palette, "Sketch")
        title.SetFont(title.GetFont().Bold())
        rows.Add(title, 0, wx.LEFT | wx.RIGHT | wx.TOP, pad)
        rows.AddSpacer(pad)

        def row(label: str, control) -> None:
            rows.Add(text(palette, label, DIM, 0.9), 0, wx.LEFT | wx.RIGHT, pad)
            rows.AddSpacer(GRID8 // 2)
            rows.Add(control, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, pad)
            rows.AddSpacer(pad)

        def field(parent, **kw):
            t = wx.TextCtrl(parent, **kw)
            t.SetBackgroundColour(BACKGROUND)
            t.SetForegroundColour(TEXT)
            return t

        self.name = field(palette, value=name or "outline")
        row("Group name", self.name)
        self.layer = wx.Choice(palette, choices=list(layers))
        self.layer.SetSelection(layer_index)
        row("Layer", self.layer)
        self.grid = wx.Choice(palette, choices=GRIDS)
        self.grid.SetSelection(GRIDS.index("1"))
        self.grid.Bind(wx.EVT_CHOICE, self.on_grid)
        row("Grid (mm)", self.grid)
        self.construction = wx.CheckBox(palette, label="")
        self.construction.Bind(wx.EVT_CHECKBOX, lambda e: (self.c.toggle_construction(), self.canvas.SetFocus(), self.refresh()))
        line = wx.BoxSizer(wx.HORIZONTAL)
        line.Add(self.construction, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, GRID8 // 2)
        self.construction_label = text(palette, "Construction")
        line.Add(self.construction_label, 0, wx.ALIGN_CENTER_VERTICAL)
        rows.Add(line, 0, wx.LEFT | wx.RIGHT, pad)
        rows.AddStretchSpacer()
        self.shortcuts = wx.Choice(palette, choices=list(SHORTCUT_PRESETS))
        self.shortcuts.SetStringSelection(shortcuts if shortcuts in SHORTCUT_PRESETS else "QOL")
        self.shortcuts.SetToolTip("Keys that pick a sketch tool, laid out like this CAD program")
        self.shortcuts.Bind(wx.EVT_CHOICE, self.on_shortcuts)
        self.save_shortcuts = save_shortcuts
        row("Shortcuts", self.shortcuts)
        palette.SetSizer(rows)
        palette.SetMinSize((26 * GRID8, -1))

        bar = wx.Panel(root)
        bar.SetBackgroundColour(PANEL)
        bottom = wx.BoxSizer(wx.HORIZONTAL)
        self.value_label = text(bar, "Value", DIM, 0.9)
        bottom.Add(self.value_label, 0, wx.ALIGN_CENTER_VERTICAL | wx.LEFT, pad)
        self.value = field(bar, size=(14 * GRID8, -1), style=wx.TE_PROCESS_ENTER)
        self.value.Bind(wx.EVT_TEXT_ENTER, self.on_value)
        bottom.Add(self.value, 0, wx.ALL, GRID8)
        self.status = wx.StaticText(bar, label="", style=wx.ST_ELLIPSIZE_END)
        self.status.SetForegroundColour(TEXT)
        bottom.Add(self.status, 1, wx.ALIGN_CENTER_VERTICAL | wx.LEFT | wx.RIGHT, GRID8)
        self.coords = text(bar, "", DIM, 0.9)
        bottom.Add(self.coords, 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, pad)
        bottom.Add(QuietButton(bar, "Cancel", self.Close), 0, wx.ALIGN_CENTER_VERTICAL | wx.RIGHT, pad)
        bar.SetSizer(bottom)

        middle = wx.BoxSizer(wx.HORIZONTAL)
        middle.Add(self.canvas, 1, wx.EXPAND)
        middle.Add(palette, 0, wx.EXPAND | wx.LEFT, 1)
        outer = wx.BoxSizer(wx.VERTICAL)
        outer.Add(self.ribbon, 0, wx.EXPAND)
        outer.Add(middle, 1, wx.EXPAND)
        outer.Add(bar, 0, wx.EXPAND | wx.TOP, 1)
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
        if c.tool in c.values:
            label = f"{c.tool.capitalize()} (mm): {c.values[c.tool]:g}"
        else:
            label = "Value"
        if self.value_label.GetLabel() != label:
            self.value_label.SetLabel(label)
            self.value_label.GetContainingSizer().Layout()
        x, y = c.cursor
        where = f"X {x / MM:.3f}   Y {y / MM:.3f} mm"
        if self.coords.GetLabel() != where:
            wider = len(where) != len(self.coords.GetLabel())
            self.coords.SetLabel(where)
            if wider:
                self.coords.GetContainingSizer().Layout()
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
        key = keys.get("construction")
        self.construction_label.SetLabel(f"Construction ({key})" if key else "Construction")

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
