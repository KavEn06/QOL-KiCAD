"""A small floating "Edit sketch" button shown while a sketch group is selected in the PCB editor.

KiCad cannot show or hide a plugin's toolbar button by selection, so a background
process watches the selection instead. Any QOL-KiCAD button starts it; it stops with KiCad.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from typing import Optional

from . import ui
from .kicad_io import SKETCH_PREFIX

POLL_MS = 300
STALE_S = 5
ACTIONS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "actions")


def is_sketch_name(name: Optional[str]) -> bool:
    return bool(name) and name.startswith(SKETCH_PREFIX)


def selected_sketch_group(board):
    """The one selected group made by Sketch, or None."""
    from kipy.board_types import Group

    groups = [i for i in board.get_selection() if isinstance(i, Group)]
    if len(groups) == 1 and is_sketch_name(groups[0].name):
        return groups[0]
    return None


def _spawn(script: str) -> None:
    subprocess.Popen(
        [sys.executable, os.path.join(ACTIONS_DIR, script)],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def ensure_running(flag: str) -> bool:
    """Start the watcher unless one is alive. Returns True when a new one was started."""
    try:
        if time.time() - os.path.getmtime(flag) < STALE_S:
            return False
    except OSError:
        pass
    _spawn("edit_button.py")
    return True


def watch(board, flag: str) -> None:
    wx = ui._wx()
    ui.hide_from_dock()
    token = str(os.getpid())
    with open(flag, "w") as f:
        f.write(token)

    # only these two: on macOS a tool window or a no-taskbar window from a background process never appears
    style = wx.STAY_ON_TOP | wx.BORDER_NONE
    frame = wx.Frame(None, title="Edit sketch", style=style)
    button = wx.Button(frame, label="Edit sketch")
    button.SetToolTip("Open the selected sketch group in the Sketch window")
    sizer = wx.BoxSizer()
    sizer.Add(button, 1, wx.EXPAND)
    frame.SetSizerAndFit(sizer)

    state = {"shown_for": None, "dismissed": None, "failures": 0}

    def hide() -> None:
        state["shown_for"] = None
        frame.Hide()

    def on_click(_event) -> None:
        state["dismissed"] = state["shown_for"]
        hide()
        _spawn("sketch.py")

    def on_timer(_event) -> None:
        try:
            with open(flag) as f:
                if f.read() != token:
                    raise OSError
            os.utime(flag)
        except OSError:
            wx.GetApp().ExitMainLoop()  # another watcher took over, or the flag was removed
            return
        try:
            group = selected_sketch_group(board)
            state["failures"] = 0
        except Exception:
            # busy (dragging, a dialog is open) or KiCad has gone away
            state["failures"] += 1
            if state["failures"] > 20:
                wx.GetApp().ExitMainLoop()
            return
        gid = group.id.value if group is not None else None
        if gid is None:
            state["dismissed"] = None
            hide()
        elif gid != state["shown_for"] and gid != state["dismissed"]:
            x, y = wx.GetMousePosition()
            shown = wx.Display.GetFromPoint((x, y))
            area = wx.Display(shown if shown != wx.NOT_FOUND else 0).GetClientArea()
            w, h = frame.GetSize()
            x = min(max(x + 16, area.x), area.x + area.width - w)
            y = min(max(y + 16, area.y), area.y + area.height - h)
            frame.SetPosition((x, y))
            frame.Show()
            state["shown_for"] = gid

    button.Bind(wx.EVT_BUTTON, on_click)
    timer = wx.Timer(frame)
    frame.Bind(wx.EVT_TIMER, on_timer, timer)
    timer.Start(POLL_MS)
    try:
        wx.GetApp().MainLoop()
    finally:
        try:
            with open(flag) as f:
                if f.read() == token:
                    os.remove(flag)
        except OSError:
            pass
