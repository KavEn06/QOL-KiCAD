"""Build the zip that KiCad's Plugin and Content Manager installs ("Install from File...").

    python3 tools/make_package.py 0.3.0

writes dist/qol-kicad-0.3.0.zip. Needs nothing outside the standard library.
"""

import json
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGIN = ("plugin.json", "requirements.txt", "actions", "qol_kicad", "icons")  # what KiCad runs
ICON = os.path.join("icons", "sketch", "rect.png")  # 64x64, shown in the package list
STAMP = (2020, 1, 1, 0, 0, 0)  # fixed, so the same sources give the same zip


def metadata(version: str) -> dict:
    with open(os.path.join(ROOT, "plugin.json")) as f:
        plugin = json.load(f)
    return {
        "$schema": "https://go.kicad.org/pcm/schemas/v2",
        "name": plugin["name"],
        "description": "Sketch board outlines like in a CAD program, and tidy up Edge.Cuts.",
        "description_full": (
            "Adds a Sketch window to the PCB editor: draw or import lines, arcs and circles with CAD-style "
            "snapping, construction lines, trim, extend, fillet, chamfer, offset and mirror, then insert the "
            "result as a group that can be reopened and edited.\n\n"
            "Also adds buttons that trim overhangs, close and clean the outline, fillet all corners, add "
            "outline shapes and import a DXF as the outline.\n\n"
            "KiCad sets up the plugin's Python environment the first time it starts, which needs an "
            "internet connection and takes about a minute; the buttons appear in the PCB editor's toolbar "
            "when that is done."
        ),
        "identifier": plugin["identifier"],
        "type": "plugin",
        "author": {"name": "KavEn06", "contact": {"web": "https://github.com/KavEn06"}},
        "license": "No license chosen yet",
        "resources": {"homepage": "https://github.com/KavEn06/QOL-KiCAD"},
        "versions": [{"version": version, "status": "stable", "kicad_version": "10.0", "runtime": "ipc"}],
    }


def files():
    for top in PLUGIN:
        path = os.path.join(ROOT, top)
        if os.path.isfile(path):
            yield top
            continue
        for folder, dirs, names in os.walk(path):
            dirs[:] = sorted(d for d in dirs if d != "__pycache__")
            for name in sorted(names):
                if not name.endswith(".pyc") and name != ".DS_Store":
                    yield os.path.relpath(os.path.join(folder, name), ROOT)


def build(version: str) -> str:
    out = os.path.join(ROOT, "dist", f"qol-kicad-{version}.zip")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:

        def add(name: str, data: bytes) -> None:
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)

        add("metadata.json", json.dumps(metadata(version), indent=2).encode())
        with open(os.path.join(ROOT, ICON), "rb") as f:
            add("resources/icon.png", f.read())
        for rel in files():
            with open(os.path.join(ROOT, rel), "rb") as f:
                add("plugins/" + rel.replace(os.sep, "/"), f.read())
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    version = sys.argv[1].lstrip("v")
    # KiCad only accepts plain numbers here, so a tag like v0.3.0-rc.1 must not become a release
    if not re.fullmatch(r"\d{1,4}(\.\d{1,4}(\.\d{1,6})?)?", version):
        sys.exit(f"'{version}' is not a version KiCad accepts; use up to three numbers, e.g. 0.3.0")
    print(build(version))
