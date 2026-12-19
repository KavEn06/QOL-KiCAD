import json

import os

from qol_kicad.sketch.layers import DEFAULTS, config_dir, layer_colour, user_theme


def test_default_colours():
    assert layer_colour("Edge.Cuts") == DEFAULTS["Edge.Cuts"]
    assert layer_colour("User.7") == (180, 219, 210)
    assert layer_colour("User.9") == (232, 178, 167)
    assert layer_colour("In1.Cu") == (127, 200, 127)
    assert layer_colour("In2.Cu") == (206, 125, 44)


def test_config_dir_is_the_running_version(tmp_path, monkeypatch):
    monkeypatch.setenv("KICAD_CONFIG_HOME", str(tmp_path))
    (tmp_path / "10.0").mkdir()
    (tmp_path / "11.0").mkdir()
    assert config_dir("10.0") == os.path.join(str(tmp_path), "10.0")
    assert config_dir() == os.path.join(str(tmp_path), "11.0")


def test_installed_theme_is_stored_by_path(tmp_path):
    installed = tmp_path / "3rdparty" / "nord.json"
    installed.parent.mkdir()
    installed.write_text(json.dumps({"board": {"edge_cuts": "rgb(4, 5, 6)"}}))
    (tmp_path / "pcbnew.json").write_text(json.dumps({"appearance": {"color_theme": str(installed)}}))
    assert layer_colour("Edge.Cuts", user_theme(str(tmp_path))) == (4, 5, 6)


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
