from qol_kicad.geom import Arc, Line
from qol_kicad.sketch.model import Sketch
from qol_kicad.sketch.tools import Controller, parse_numbers

MM = 1e6


def make(shapes=()):
    c = Controller(Sketch(shapes))
    c.grid = 0.0
    return c


def click(c, x, y, shift=False):
    p = (x * MM, y * MM)
    c.move(p, shift)
    c.press(p, shift)
    c.release(p, shift)


def rect():
    pts = [(0, 0), (40 * MM, 0), (40 * MM, 30 * MM), (0, 30 * MM)]
    return [Line(a, b) for a, b in zip(pts, pts[1:] + pts[:1])]


def test_parse_numbers():
    assert parse_numbers("30") == ("", [30.0])
    assert parse_numbers("30<45") == ("<", [30.0, 45.0])
    assert parse_numbers(" 10, 5 ") == (",", [10.0, 5.0])
    assert parse_numbers("abc") is None


def test_line_chain_closes_and_stops():
    c = make()
    c.set_tool("line")
    for x, y in [(0, 0), (10, 0), (10, 10), (0, 0)]:
        click(c, x, y)
    assert len(c.sketch.shapes) == 3 and c.points == []
    c.undo()
    assert len(c.sketch.shapes) == 2


def test_line_by_typed_length_and_angle():
    c = make()
    c.set_tool("line")
    click(c, 0, 0)
    c.move((5 * MM, 0))
    assert c.enter("30")
    assert c.sketch.shapes[0] == Line((0, 0), (30 * MM, 0))
    assert c.enter("10<90")
    end = c.sketch.shapes[1].b
    assert abs(end[0] - 30 * MM) < 1 and abs(end[1] + 10 * MM) < 1  # 90 degrees is up
    assert c.enter("5,5")
    assert len(c.sketch.shapes) == 3


def test_shift_keeps_lines_horizontal_or_vertical():
    c = make()
    c.set_tool("line")
    click(c, 0, 0)
    click(c, 20, 1.5, shift=True)
    assert c.sketch.shapes[0] == Line((0, 0), (20 * MM, 0))


def test_circle_rect_and_arc():
    c = make()
    c.set_tool("circle")
    click(c, 0, 0)
    assert c.enter("5")
    assert c.sketch.shapes[0] == Arc.circle((0, 0), 5 * MM)
    c.set_tool("rect")
    click(c, 20, 20)
    c.move((30 * MM, 30 * MM))
    assert c.enter("10,4")
    assert len(c.sketch.shapes) == 5
    c.set_tool("arc")
    for x, y in [(50, 0), (60, 0), (55, 5)]:
        click(c, x, y)
    arc = c.sketch.shapes[-1]
    assert isinstance(arc, Arc) and abs(arc.r - 5 * MM) < 1


def test_tangent_arc_needs_an_edge_end():
    c = make([Line((0, 0), (10 * MM, 0))])
    c.set_tool("tangent")
    click(c, 50, 50)
    assert c.message and len(c.sketch.shapes) == 1
    click(c, 10, 0)
    click(c, 15, 5)
    assert isinstance(c.sketch.shapes[1], Arc)


def test_drag_a_corner_and_undo_in_one_step():
    c = make(rect())
    c.press((40 * MM, 0))
    c.move((45 * MM, -5 * MM))
    c.release((45 * MM, -5 * MM))
    assert c.sketch.shapes[0].b == (45 * MM, -5 * MM) and c.sketch.shapes[1].a == (45 * MM, -5 * MM)
    c.undo()
    assert c.sketch.shapes == rect()


def test_drag_an_edge_and_a_plain_click_is_not_an_undo_step():
    c = make(rect())
    click(c, 40, 15)
    assert c.selection == {1} and not c.sketch.undo()
    c.press((40 * MM, 15 * MM))
    c.move((50 * MM, 15 * MM))
    c.release((50 * MM, 15 * MM))
    assert c.sketch.shapes[1] == Line((50 * MM, 0), (50 * MM, 30 * MM))
    assert c.sketch.shapes[0].b == (50 * MM, 0)


def test_box_select_and_delete():
    c = make(rect() + [Line((100 * MM, 0), (110 * MM, 0))])
    c.press((-5 * MM, -5 * MM))
    c.move((45 * MM, 35 * MM))
    c.release((45 * MM, 35 * MM))
    assert c.selection == {0, 1, 2, 3}
    c.delete_selection()
    assert len(c.sketch.shapes) == 1


def test_fillet_uses_the_typed_radius():
    c = make(rect())
    c.set_tool("fillet")
    assert c.enter("5")
    click(c, 40, 0)
    arcs = [s for s in c.sketch.shapes if isinstance(s, Arc)]
    assert len(arcs) == 1 and abs(arcs[0].r - 5 * MM) < 1
    click(c, 20, 15)
    assert c.message  # no corner there, and no stray undo step
    c.undo()
    assert c.sketch.shapes == rect()


def test_offset_and_mirror_use_the_selection():
    c = make(rect())
    c.select_all()
    c.set_tool("offset")
    c.select_all()
    c.enter("2")
    click(c, 20, 15)
    assert len(c.sketch.shapes) == 8
    c = make([Line((10 * MM, 0), (20 * MM, 0))])
    c.select_all()
    c.tool = "mirror"
    click(c, 0, 50)
    click(c, 0, 60)
    assert c.sketch.shapes[1] == Line((-10 * MM, 0), (-20 * MM, 0))


def test_dimension_sets_a_length():
    c = Controller(Sketch(rect()), ask_value=lambda label, current: 50.0)
    c.grid = 0.0
    c.set_tool("dimension")
    click(c, 20, 0)
    assert c.sketch.shapes[0].b == (50 * MM, 0) and c.sketch.shapes[1].a == (50 * MM, 0)


def test_placing_ready_made_shapes():
    c = make()
    c.place([Arc.circle((0, 0), MM)])
    click(c, 7, 8)
    assert c.sketch.shapes == [Arc.circle((7 * MM, 8 * MM), MM)] and not c.placing


def test_escape_cancels_then_returns_to_select():
    c = make()
    c.set_tool("line")
    click(c, 0, 0)
    c.escape()
    assert c.points == [] and c.tool == "line"
    c.escape()
    assert c.tool == "select"


def test_escape_during_a_box_selection_keeps_the_last_edit():
    sk = Sketch()
    c = Controller(sk)
    c.set_tool("circle")
    c.press((0.0, 0.0))
    c.release((0.0, 0.0))
    c.press((5 * MM, 0.0))
    c.release((5 * MM, 0.0))
    assert len(sk.shapes) == 1
    c.set_tool("select")
    c.press((20 * MM, 20 * MM))
    c.move((30 * MM, 30 * MM))
    c.escape()
    assert len(sk.shapes) == 1


def test_fillet_by_clicking_the_two_edges():
    c = make(rect())
    c.set_tool("fillet")
    c.enter("5")
    click(c, 20, 0)  # top edge
    assert c.selection == {0} and len(c.sketch.shapes) == 4
    c.move((40 * MM, 15 * MM))
    assert any(isinstance(s, Arc) for s in c.preview)  # shown before the second click
    click(c, 40, 15)  # right edge
    arcs = [s for s in c.sketch.shapes if isinstance(s, Arc)]
    assert len(arcs) == 1 and abs(arcs[0].r - 5 * MM) < 1
    assert abs(arcs[0].c[0] - 35 * MM) < 1 and abs(arcs[0].c[1] - 5 * MM) < 1
    assert not c.selection
    c.undo()
    assert len(c.sketch.shapes) == 4


def test_fillet_still_works_by_clicking_the_corner():
    c = make(rect())
    c.set_tool("fillet")
    click(c, 0, 0)
    assert sum(isinstance(s, Arc) for s in c.sketch.shapes) == 1


def test_chamfer_two_edges_that_do_not_touch_yet():
    c = make([Line((0, 0), (30 * MM, 0)), Line((40 * MM, 10 * MM), (40 * MM, 30 * MM))])
    c.set_tool("chamfer")
    c.enter("4")
    click(c, 10, 0)
    click(c, 40, 20)
    ends = {(round(s.a[0] / MM), round(s.a[1] / MM), round(s.b[0] / MM), round(s.b[1] / MM)) for s in c.sketch.shapes}
    assert (0, 0, 36, 0) in ends and (36, 0, 40, 4) in ends
    assert len(c.sketch.shapes) == 3


def test_fillet_keeps_the_clicked_side_of_crossing_lines():
    c = make([Line((0, 0), (40 * MM, 0)), Line((20 * MM, -20 * MM), (20 * MM, 20 * MM))])
    c.set_tool("fillet")
    c.enter("5")
    click(c, 5, 0)  # left part
    click(c, 20, 15)  # lower part
    arc = next(s for s in c.sketch.shapes if isinstance(s, Arc))
    assert abs(arc.c[0] - 15 * MM) < 1 and abs(arc.c[1] - 5 * MM) < 1
    assert len(c.sketch.shapes) == 3


def test_fillet_parallel_edges_is_refused_and_escape_drops_the_first_edge():
    c = make(rect())
    c.set_tool("fillet")
    click(c, 20, 0)
    click(c, 20, 30)
    assert len(c.sketch.shapes) == 4 and "never meet" in c.message
    click(c, 20, 0)
    c.escape()
    assert c.tool == "fillet" and not c.selection


def test_shortcut_presets():
    from qol_kicad.sketch.tools import SHORTCUT_PRESETS, TOOLS, tool_for_key

    assert tool_for_key("Fusion", "l") == "line"
    assert tool_for_key("Fusion", "T") == "trim"
    assert tool_for_key("Onshape", "M") == "trim"
    assert tool_for_key("Onshape", "F") is None
    assert tool_for_key("Onshape", "F", shift=True) == "fillet"
    assert tool_for_key("QOL", "A", shift=True) == "tangent"
    assert tool_for_key("QOL", "Z") is None
    names = {t for t, _, _ in TOOLS} | {"construction"}
    assert tool_for_key("Fusion", "X") == "construction"
    assert tool_for_key("Onshape", "Q") == "construction"
    for keys in SHORTCUT_PRESETS.values():
        assert set(keys) <= names
        assert len(set(keys.values())) == len(keys)  # no key used twice


def test_fillet_second_click_on_the_first_edge_edits_nothing():
    shapes = rect() + [Line((0, 2 * MM), (30 * MM, 2 * MM)), Arc.from_3pt((5 * MM, 10 * MM), (15 * MM, 10 * MM), (10 * MM, 5 * MM))]
    c = make(shapes)
    c.tol = 3 * MM
    c.set_tool("fillet")
    click(c, 20, 0)
    click(c, 20, 0.5)  # still nearest the first edge, another line is within reach
    assert len(c.sketch.shapes) == 6 and not c.selection


def test_deleting_the_first_fillet_edge_drops_the_pick():
    c = make(rect())
    c.set_tool("fillet")
    click(c, 20, 0)
    c.delete_selection()
    click(c, 40, 15)
    assert len(c.sketch.shapes) == 3 and c.selection == {0}  # a new first pick, nothing filleted


def test_corner_click_on_a_shallow_corner_cuts_at_that_corner():
    # joined within the 1 um tolerance but nearly in line: the lines cross far away
    c = make([Line((0, 0), (20 * MM, 0)), Line((20 * MM, 800), (40 * MM, 1 * MM))])
    c.set_tool("chamfer")
    c.enter("2")
    click(c, 20, 0)
    xs = sorted(round(p[0] / MM) for s in c.sketch.shapes for p in (s.a, s.b))
    assert xs == [0, 18, 18, 22, 22, 40]


# -- construction lines -------------------------------------------------------
def test_construction_mode_draws_construction_lines_and_x_flips_the_selection():
    c = make()
    c.toggle_construction()
    c.set_tool("line")
    click(c, 0, 0)
    click(c, 30, 7)
    assert c.sketch.shapes[0].construction
    c.set_tool("select")
    c.selection = {0}
    c.toggle_construction()
    assert not c.sketch.shapes[0].construction and c.construction  # the mode is untouched
    c.undo()
    assert c.sketch.shapes[0].construction


def test_construction_survives_trim_and_mirror():
    from dataclasses import replace

    guide = replace(Line((0, 0), (40 * MM, 0)), construction=True)
    c = make([guide, Line((20 * MM, -10 * MM), (20 * MM, 10 * MM))])
    c.set_tool("trim")
    click(c, 30, 0)
    assert [s.construction for s in c.sketch.shapes] == [False, True] or [s.construction for s in c.sketch.shapes] == [True, False]
    sk = Sketch([guide])
    new = sk.mirror([0], (0, 5 * MM), (10 * MM, 5 * MM))
    assert sk.shapes[new[0]].construction


def test_store_keeps_construction_lines_per_group_and_follows_a_moved_group(tmp_path):
    from dataclasses import replace

    from qol_kicad.sketch import store

    path = str(tmp_path / "board.qol-sketch.json")
    real = rect()
    guides = [replace(Line((0, 15 * MM), (40 * MM, 15 * MM)), construction=True), replace(Arc.circle((20 * MM, 15 * MM), 5 * MM), construction=True)]
    assert store.split(real + guides) == (real, guides)
    assert store.save(path, "g1", real + guides)
    assert store.load(path, "g1", real) == guides
    import os

    assert os.stat(path).st_mode & 0o044  # readable by others who share the board, as any saved file
    os.chmod(path, 0o640)
    assert store.save(path, "g2", real + guides) and os.stat(path).st_mode & 0o777 == 0o640
    assert os.listdir(tmp_path) == ["board.qol-sketch.json"]  # no temp file left behind
    assert store.load(path, "other", real) == []
    moved = [s.moved(10 * MM, -5 * MM) for s in real]
    assert store.load(path, "g1", moved) == [s.moved(10 * MM, -5 * MM) for s in guides]
    assert store.save(path, "g1", real)  # no construction lines left: the entry goes
    assert store.load(path, "g1", real) == []
    assert not store.save(None, "g1", real + guides)  # unsaved board
    assert store.save(None, "g1", real)


# -- snaps while drawing a line -----------------------------------------------
def draw_to(c, start, to):
    c.set_tool("line")
    click(c, *start)
    c.move((to[0] * MM, to[1] * MM))
    return c.cursor, c.snap_kind


def test_line_snaps_tangent_to_a_circle():
    c = make([Arc.circle((50 * MM, 0), 10 * MM)])
    c.tol = 1 * MM
    import math

    a, centre, r = (0.0, 30 * MM), (50 * MM, 0.0), 10 * MM
    d = math.hypot(centre[0] - a[0], centre[1] - a[1])
    base, phi = math.atan2(a[1] - centre[1], a[0] - centre[0]), math.acos(r / d)
    t = (centre[0] + r * math.cos(base + phi), centre[1] + r * math.sin(base + phi))
    p, kind = draw_to(c, (0, 30), (t[0] / MM + 0.4, t[1] / MM + 0.3))
    assert kind == "tangent"
    assert abs(p[0] - t[0]) < 1 and abs(p[1] - t[1]) < 1
    # the line really is tangent: its distance to the centre is the radius
    cross = abs((p[0] - a[0]) * (centre[1] - a[1]) - (p[1] - a[1]) * (centre[0] - a[0])) / math.hypot(p[0] - a[0], p[1] - a[1])
    assert abs(cross - r) < 1
    p, kind = draw_to(make([Arc.circle((50 * MM, 0), 10 * MM)]), (0, 30), (50, 10.2))
    assert kind == "on edge"  # on the circle but nowhere near a tangent point


def test_line_snaps_perpendicular_to_a_line_and_squares_off_the_one_it_leaves():
    slanted = Line((0, 0), (40 * MM, 40 * MM))
    c = make([slanted])
    c.tol = 1 * MM
    p, kind = draw_to(c, (30, 0), (15.3, 15.2))
    assert kind == "perpendicular" and abs(p[0] - 15 * MM) < 1 and abs(p[1] - 15 * MM) < 1
    c = make([slanted])
    c.tol = 1 * MM
    p, kind = draw_to(c, (20, 20), (30.5, 10.2))  # leaving the middle of the slanted line
    assert kind == "perpendicular"
    assert abs((p[0] - 20 * MM) + (p[1] - 20 * MM)) < 1  # direction (1, -1)


def test_line_leaving_a_circle_snaps_along_its_tangent():
    c = make([Arc.circle((0, 0), 10 * MM)])
    c.tol = 1 * MM
    p, kind = draw_to(c, (10, 0), (10.4, 25))
    assert kind == "tangent" and abs(p[0] - 10 * MM) < 1


def test_line_goes_horizontal_or_vertical_without_shift_and_lines_up_with_other_points():
    c = make([Line((60 * MM, 50 * MM), (70 * MM, 80 * MM))])
    c.tol = 1 * MM
    p, kind = draw_to(c, (0, 0), (30, 0.6))
    assert kind == "horizontal" and p == (30 * MM, 0.0)
    p, kind = draw_to(make(), (0, 0), (30, 3))
    assert kind == "" and p == (30 * MM, 3 * MM)
    c = make([Line((60 * MM, 50 * MM), (70 * MM, 80 * MM))])
    c.tol = 1 * MM
    p, kind = draw_to(c, (0, 0), (0.5, 49.6))  # vertical, and level with the other line's start
    assert kind == "vertical" and p == (0.0, 50 * MM)
    assert c.guides == [((60 * MM, 50 * MM), (0.0, 50 * MM))]
    c.set_tool("circle")
    c.move((59.7 * MM, 20 * MM))  # a first click lines up too
    assert c.snap_kind == "in line" and c.cursor == (60 * MM, 20 * MM)


def test_point_snaps_still_win_over_inferred_ones():
    c = make([Line((30 * MM, 0), (30 * MM, 40 * MM))])
    c.tol = 1 * MM
    p, kind = draw_to(c, (0, 0.5), (30.2, 0.3))
    assert kind == "end" and p == (30 * MM, 0.0)


def test_edits_of_construction_lines_stay_construction():
    from dataclasses import replace

    g = lambda s: replace(s, construction=True)  # noqa: E731
    sk = Sketch([g(Arc.circle((0, 0), 10 * MM)), Line((-20 * MM, 0), (20 * MM, 0))])
    assert sk.trim_at((0, -10 * MM), 0.5 * MM) and sk.shapes[0].construction and not sk.shapes[0].closed
    sk = Sketch([g(Arc.circle((0, 0), 10 * MM)), g(Line((0, 20 * MM), (30 * MM, 20 * MM)))])
    assert all(sk.shapes[i].construction for i in sk.offset([0], 2 * MM, (50 * MM, 0)))
    assert all(sk.shapes[i].construction for i in sk.offset([1], 2 * MM, (0, 50 * MM)))
    corner = [Line((0, 0), (30 * MM, 0)), Line((30 * MM, 0), (30 * MM, 30 * MM))]
    for make in ("fillet_shapes", "chamfer_shapes"):
        both = getattr(Sketch([g(s) for s in corner]), make)(0, 1, (10 * MM, 0), (30 * MM, 10 * MM), 3 * MM)
        assert len(both) == 3 and all(s.construction for s in both)
        mixed = getattr(Sketch([g(corner[0]), corner[1]]), make)(0, 1, (10 * MM, 0), (30 * MM, 10 * MM), 3 * MM)
        assert sorted(s.construction for s in mixed) == [False, False, True]  # the new piece is a real edge


def test_fillet_by_clicking_a_line_and_then_an_arc():
    shapes = [Line((0, 0), (20 * MM, 0)), Arc.from_3pt((20 * MM, 0), (23 * MM, 7 * MM), (30 * MM, 10 * MM))]
    c = make(shapes)
    c.set_tool("fillet")
    c.values["fillet"] = 2.0
    click(c, 10, 0)
    click(c, 23, 7)
    assert len(c.sketch.shapes) == 3 and abs(c.sketch.shapes[-1].r - 2 * MM) < 10
