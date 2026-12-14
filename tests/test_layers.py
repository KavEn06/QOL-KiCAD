import json

from qol_kicad.sketch.layers import DEFAULTS, OTHER, layer_colour, user_theme


def test_default_colours():
    assert layer_colour("Edge.Cuts") == DEFAULTS["Edge.Cuts"]
    assert layer_colour("User.7") == OTHER


def test_user_theme_overrides(tmp_path):
    (tmp_path / "colors").mkdir()
    (tmp_path / "pcbnew.json").write_text(json.dumps({"appearance": {"color_theme": "mine"}}))
    (tmp_path / "colors" / "mine.json").write_text(
        json.dumps({"board": {"edge_cuts": "rgba(1, 2, 3, 0.800)", "copper": {"f": "rgb(9, 8, 7)"}}})
    )
    theme = user_theme(str(tmp_path))
    assert layer_colour("Edge.Cuts", theme) == (1, 2, 3)
    assert layer_colour("F.Cu", theme) == (9, 8, 7)
    assert layer_colour("F.SilkS", theme) == DEFAULTS["F.SilkS"]


def test_builtin_theme_has_no_file(tmp_path):
    (tmp_path / "pcbnew.json").write_text(json.dumps({"appearance": {"color_theme": "_builtin_default"}}))
    assert user_theme(str(tmp_path)) == {}
