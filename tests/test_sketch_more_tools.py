import math

import pytest

from qol_kicad.geom import Arc, Line, dist
from qol_kicad.sketch.create import DRAW
from qol_kicad.sketch.model import Sketch
from qol_kicad.sketch.tools import TOOLS, Controller, tool_for_key

MM = 1e6


def make(shapes=()):
    c = Controller(Sketch(shapes))
    c.grid = 0.0
    c.tol = 0.5 * MM
    return c


def click(c, x, y, shift=False):
    p = (x * MM, y * MM)
    c.move(p, shift)
    c.press(p, shift)
    c.release(p, shift)


def draw(tool, *points):
    c = make()
    c.set_tool(tool)
    for x, y in points:
        click(c, x, y)
    return c.sketch.shapes


def closed_loop(shapes):
    ends = [p for s in shapes if not s.closed for p in (s.start, s.end)]
    return all(sum(1 for q in ends if dist(p, q) < 10) == 2 for p in ends)


def near(p, x, y):
    return dist(p, (x * MM, y * MM)) < 10


def test_every_point_tool_previews_and_draws_a_closed_or_single_shape():
    clicks = [(0, 0), (20, 6), (12, 14)]
    for tool, (needed, _) in DRAW.items():
        c = make()
        c.set_tool(tool)
        for x, y in clicks[: needed - 1]:
            click(c, x, y)
        assert not c.sketch.shapes
        c.move((clicks[needed - 1][0] * MM, clicks[needed - 1][1] * MM))
        assert c.preview, tool
        click(c, *clicks[needed - 1])
        assert c.sketch.shapes and not c.points, tool
        assert len(c.sketch.shapes) == 1 or closed_loop(c.sketch.shapes), tool
        assert c.sketch.undo() and not c.sketch.shapes


def test_midpoint_line_is_centred_on_the_first_click():
    (line,) = draw("midline", (10, 10), (15, 10))
    assert near(line.a, 5, 10) and near(line.b, 15, 10)


def test_centre_rectangle_and_three_point_rectangle():
    r = draw("rectc", (0, 0), (10, 5))
    assert sorted(round(s.length / MM) for s in r) == [10, 10, 20, 20]
    r = draw("rect3", (0, 0), (10, 10), (0, 20))
    assert closed_loop(r) and sorted(round(s.length / MM, 3) for s in r) == [14.142] * 4


def test_circles_by_two_and_three_points():
    (c2,) = draw("circle2", (0, 0), (10, 0))
    assert c2.closed and near(c2.c, 5, 0) and abs(c2.r - 5 * MM) < 10
    (c3,) = draw("circle3", (10, 0), (0, 10), (-10, 0))
    assert c3.closed and near(c3.c, 0, 0) and abs(c3.r - 10 * MM) < 10
    assert draw("circle3", (0, 0), (5, 0), (10, 0)) == []  # three points in a row


def test_centre_point_arc_keeps_the_radius_of_the_start():
    (arc,) = draw("arcc", (0, 0), (10, 0), (0, 30))
    assert near(arc.c, 0, 0) and near(arc.start, 10, 0) and near(arc.end, 0, 10)


def test_polygons_inside_and_around_the_circle():
    c = make()
    c.set_tool("polygon_in")
    assert c.enter("5") and not c.enter("2") and not c.enter("4.5")
    click(c, 0, 0)
    click(c, 10, 0)
    assert len(c.sketch.shapes) == 5 and all(abs(dist(s.a, (0, 0)) - 10 * MM) < 10 for s in c.sketch.shapes)
    around = draw("polygon", (0, 0), (10, 0))
    assert len(around) == 6 and any(near(s.mid, 10, 0) for s in around)
    assert all(dist(s.a, (0, 0)) > 10 * MM for s in around)


def test_slots_centre_to_centre_and_overall():
    s = draw("slot", (0, 0), (20, 0), (5, 3))
    arcs = [x for x in s if isinstance(x, Arc)]
    assert closed_loop(s) and sorted(a.c[0] / MM for a in arcs) == [0, 20] and all(abs(a.r - 3 * MM) < 10 for a in arcs)
    xs = [p[0] for x in s for p in (x.start, x.end, x.mid)]
    assert abs(min(xs) + 3 * MM) < 10 and abs(max(xs) - 23 * MM) < 10
    s = draw("slot_overall", (0, 0), (20, 0), (5, 3))
    xs = [p[0] for x in s for p in (x.start, x.end, x.mid)]
    assert closed_loop(s) and abs(min(xs)) < 10 and abs(max(xs) - 20 * MM) < 10
    assert draw("slot_overall", (0, 0), (4, 0), (2, 3)) == []  # wider than it is long


def test_ellipse_is_a_closed_ring_of_straight_pieces_on_the_ellipse():
    e = draw("ellipse", (0, 0), (20, 0), (3, 10))
    assert closed_loop(e) and all(isinstance(s, Line) for s in e)
    for s in e:
        assert abs((s.a[0] / (20 * MM)) ** 2 + (s.a[1] / (10 * MM)) ** 2 - 1) < 1e-9


def test_break_splits_at_crossings_or_at_the_click():
    c = make([Line((0, 0), (30 * MM, 0)), Line((10 * MM, -5 * MM), (10 * MM, 5 * MM))])
    c.set_tool("break")
    click(c, 20, 0)
    assert sorted(round(s.length / MM) for s in c.sketch.shapes) == [10, 10, 20]
    c = make([Line((0, 0), (30 * MM, 0))])
    c.set_tool("break")
    click(c, 12, 0)
    assert sorted(round(s.length / MM) for s in c.sketch.shapes) == [12, 18]
    c = make([Arc.circle((0, 0), 10 * MM), Line((-20 * MM, 0), (20 * MM, 0))])
    c.set_tool("break")
    click(c, 0, 10)
    arcs = [s for s in c.sketch.shapes if isinstance(s, Arc)]
    assert len(arcs) == 2 and all(abs(abs(a.sweep) - math.pi) < 1e-6 for a in arcs)
    c = make([Arc.circle((0, 0), 10 * MM)])
    c.set_tool("break")
    click(c, 0, 10)
    assert len(c.sketch.shapes) == 1 and c.message


def test_move_takes_joined_edges_along_and_copy_leaves_the_original():
    shapes = [Line((0, 0), (10 * MM, 0)), Line((10 * MM, 0), (10 * MM, 10 * MM))]
    c = make(shapes)
    c.selection = {0}
    c.set_tool("move")
    click(c, 0, 0)
    c.move((0, 5 * MM))
    assert c.preview
    click(c, 0, 5)
    assert near(c.sketch.shapes[0].b, 10, 5) and near(c.sketch.shapes[1].a, 10, 5) and near(c.sketch.shapes[1].b, 10, 10)
    c = make(shapes)
    c.selection = {0}
    c.set_tool("copy")
    click(c, 0, 0)
    click(c, 0, 5)
    assert len(c.sketch.shapes) == 3 and c.sketch.shapes[:2] == shapes and c.selection == {2}


def test_tools_that_need_a_selection_take_the_clicked_edge_first():
    c = make([Line((0, 0), (10 * MM, 0))])
    c.set_tool("rotate")
    click(c, 30, 30)
    assert "Select" in c.message and len(c.sketch.shapes) == 1
    click(c, 5, 0)
    assert c.selection == {0}
    click(c, 0, 0)
    (line,) = c.sketch.shapes
    assert near(line.a, 0, 0) and near(line.b, 0, -10)  # 90 degrees anticlockwise on screen


def test_rotate_and_scale_arcs():
    arc = Arc.from_center((10 * MM, 0), (20 * MM, 0), (10 * MM, 10 * MM))
    c = make([arc])
    c.selection = {0}
    c.set_tool("rotate")
    assert c.enter("-90")
    click(c, 0, 0)
    (turned,) = c.sketch.shapes
    assert near(turned.c, 0, 10) and near(turned.start, 0, 20) and near(turned.end, -10, 10)
    c.set_tool("scale")
    c.selection = {0}
    assert c.enter("0.5") and not c.enter("-2")
    click(c, 0, 0)
    (small,) = c.sketch.shapes
    assert near(small.c, 0, 5) and abs(small.r - 5 * MM) < 10 and abs(small.sweep - turned.sweep) < 1e-9


def test_circular_and_rectangular_patterns():
    c = make([Line((10 * MM, 0), (20 * MM, 0))])
    c.selection = {0}
    c.set_tool("pattern_circular")
    assert c.enter("4")
    click(c, 0, 0)
    assert len(c.sketch.shapes) == 4
    assert sorted((round(s.b[0] / MM), round(s.b[1] / MM)) for s in c.sketch.shapes) == [(-20, 0), (0, -20), (0, 20), (20, 0)]
    c = make([Arc.circle((0, 0), 1 * MM)])
    c.selection = {0}
    c.set_tool("pattern_rect")
    click(c, 0, 0)
    click(c, 5, 0)
    assert sorted(round(s.c[0] / MM) for s in c.sketch.shapes) == [0, 5, 10]
    c.sketch.undo()
    assert len(c.sketch.shapes) == 1


def test_measure_reports_the_distance():
    c = make()
    c.set_tool("measure")
    click(c, 0, 0)
    click(c, 3, 4)
    assert "5.000 mm" in c.message and not c.sketch.shapes


def test_horizontal_vertical_moves_the_clicked_end_and_its_neighbour():
    c = make([Line((0, 0), (10 * MM, 1 * MM)), Line((10 * MM, 1 * MM), (10 * MM, 20 * MM))])
    c.set_tool("horizontal")
    click(c, 9, 0.9)
    a, b = c.sketch.shapes
    assert a.a == (0, 0) and abs(a.b[1]) < 10 and abs(a.length - math.hypot(10, 1) * MM) < 10
    assert dist(b.a, a.b) < 10 and near(b.b, 10, 20)
    c.set_tool("horizontal")
    click(c, 30, 30)
    assert c.message


def test_parallel_and_perpendicular_turn_the_second_line():
    ref, other = Line((0, 0), (10 * MM, 0)), Line((0, 5 * MM), (8 * MM, 11 * MM))
    for tool, want in (("parallel", (10, 5)), ("perpendicular", (0, 15))):
        c = make([ref, other])
        c.set_tool(tool)
        click(c, 5, 0)
        click(c, 7.2, 10.4)
        assert c.sketch.shapes[0] == ref and near(c.sketch.shapes[1].a, 0, 5) and near(c.sketch.shapes[1].b, *want), tool
    c = make([ref, Arc.circle((0, 30 * MM), 5 * MM)])
    c.set_tool("parallel")
    click(c, 5, 0)
    click(c, 5, 30)
    assert "two lines" in c.message and c.sketch.shapes[0] == ref


def test_equal_collinear_and_concentric():
    c = make([Line((0, 0), (10 * MM, 0)), Line((0, 5 * MM), (0, 8 * MM))])
    c.set_tool("equal")
    click(c, 5, 0)
    click(c, 0, 6)
    assert abs(c.sketch.shapes[1].length - 10 * MM) < 10
    c = make([Line((0, 0), (10 * MM, 0)), Line((20 * MM, 2 * MM), (30 * MM, 3 * MM)), Line((30 * MM, 3 * MM), (30 * MM, 9 * MM))])
    c.set_tool("collinear")
    click(c, 5, 0)
    click(c, 25, 2.5)
    assert near(c.sketch.shapes[1].a, 20, 0) and near(c.sketch.shapes[1].b, 30, 0) and near(c.sketch.shapes[2].a, 30, 0)
    c = make([Arc.circle((0, 0), 10 * MM), Arc.circle((3 * MM, 1 * MM), 4 * MM)])
    c.set_tool("concentric")
    click(c, 10, 0)
    click(c, 7, 1)
    assert near(c.sketch.shapes[1].c, 0, 0) and c.sketch.shapes[1].r == 4 * MM
    assert c.sketch.undo() and near(c.sketch.shapes[1].c, 3, 1)


def test_every_tool_has_a_handler_and_new_keys_do_not_clash():
    from qol_kicad.sketch.tools import NEEDS_SELECTION, PAIR_TOOLS, SHORTCUT_PRESETS

    for name, _, hint in TOOLS:
        assert hint and (name in DRAW or name in PAIR_TOOLS or hasattr(Controller, "_press_" + name)), name
    for tool in NEEDS_SELECTION:
        assert hasattr(Controller, "_press_" + tool)
    for preset, keys in SHORTCUT_PRESETS.items():
        assert len(set(keys.values())) == len(keys), preset
    assert tool_for_key("Fusion", "M") == "move" and tool_for_key("Fusion", "I") == "measure"
    assert tool_for_key("QOL", "M") == "mirror"


def test_break_at_a_crossing_under_the_click_splits_there():
    sk = Sketch([Line((10 * MM, -5 * MM), (10 * MM, 5 * MM)), Line((20 * MM, -5 * MM), (20 * MM, 5 * MM)), Line((0, 0), (30 * MM, 0))])
    assert sk.break_at((10 * MM, 0), 0.5 * MM)
    ends = sorted(round(s.b[0] / MM) for s in sk.shapes if abs(s.a[1]) < 1 and abs(s.b[1]) < 1)
    assert ends == [10, 30]


def test_collinear_turns_a_line_at_a_right_angle():
    sk = Sketch([Line((0, 0), (20 * MM, 0)), Line((30 * MM, -4 * MM), (30 * MM, 4 * MM))])
    assert sk.make_collinear(0, 1)
    s = sk.shapes[1]
    assert abs(s.a[1]) < 1 and abs(s.b[1]) < 1 and abs(s.length - 8 * MM) < 1


def test_parallel_leaves_the_matched_edge_alone_when_joined():
    ref = Line((0, 0), (20 * MM, 0))
    sk = Sketch([ref, Line((20 * MM, 0), (30 * MM, 10 * MM))])
    assert sk.make_parallel(0, 1, (20 * MM, 0), square=True)
    assert sk.shapes[0] == ref
    assert abs(sk.shapes[1].b[0] - 20 * MM) < 1


def test_scale_that_would_lose_an_edge_is_refused():
    c = Controller(Sketch([Line((0, 0), (1 * MM, 0))]))
    c.selection = {0}
    c.set_tool("scale")
    c.values["scale"] = 1e-9
    c.press((0, 0))
    assert len(c.sketch.shapes) == 1 and c.sketch.shapes[0].length == 1 * MM


def test_break_where_three_edges_cross_leaves_no_sliver():
    a = math.radians(37)
    d = (math.cos(a) * 9 * MM, math.sin(a) * 9 * MM)
    c = (10 * MM, 0)
    sk = Sketch([
        Line((c[0], -5 * MM), (c[0], 5 * MM)),
        Line((c[0] - d[0], -d[1]), (c[0] + d[0], d[1])),
        Line((0, 0), (30 * MM, 0)),
    ])  # fmt: skip
    assert sk.break_at(c, 0.5 * MM)
    assert len(sk.shapes) == 4 and all(s.length > 1000 for s in sk.shapes)
