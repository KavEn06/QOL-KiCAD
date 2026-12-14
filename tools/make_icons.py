"""Regenerate the toolbar icons in icons/ (needs Pillow)."""

import os

from PIL import Image, ImageDraw

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "icons")
S = 96  # drawn large, then scaled down for smooth edges


def trim(d, fg, hi):
    d.line([(14, 62), (82, 62)], fill=fg, width=7)
    d.line([(62, 82), (62, 40)], fill=fg, width=7)
    d.line([(62, 34), (62, 12)], fill=hi, width=5)
    d.line([(50, 12), (74, 32)], fill=hi, width=4)
    d.line([(74, 12), (50, 32)], fill=hi, width=4)


def clean(d, fg, hi):
    d.line([(16, 20), (16, 78), (80, 78), (80, 20), (58, 20)], fill=fg, width=7, joint="curve")
    d.line([(16, 20), (36, 20)], fill=fg, width=7)
    d.ellipse([(38, 11), (56, 29)], outline=hi, width=5)


def fillet(d, fg, hi):
    d.line([(14, 18), (52, 18)], fill=fg, width=7)
    d.line([(80, 46), (80, 84)], fill=fg, width=7)
    d.arc([(24, 18), (80, 74)], 270, 360, fill=hi, width=7)


def generate(d, fg, hi):
    d.rounded_rectangle([(12, 20), (84, 76)], radius=16, outline=fg, width=7)
    d.line([(48, 34), (48, 62)], fill=hi, width=6)
    d.line([(34, 48), (62, 48)], fill=hi, width=6)


def import_dxf(d, fg, hi):
    d.rounded_rectangle([(40, 34), (86, 84)], radius=10, outline=fg, width=7)
    d.line([(10, 14), (44, 48)], fill=hi, width=7)
    d.polygon([(50, 54), (26, 46), (42, 30)], fill=hi)


def live_follow(d, fg, hi):
    d.line([(12, 80), (40, 30), (84, 44)], fill=fg, width=7, joint="curve")
    d.ellipse([(28, 18), (52, 42)], fill=hi)
    d.line([(58, 14), (72, 14), (72, 28)], fill=hi, width=5)
    d.line([(72, 14), (56, 30)], fill=hi, width=5)


def sketch(d, fg, hi):
    d.line([(12, 84), (12, 40), (40, 40)], fill=fg, width=7, joint="curve")
    d.arc([(12, 12), (68, 68)], 0, 90, fill=fg, width=7)
    d.line([(12, 84), (40, 84)], fill=fg, width=7)
    d.line([(52, 78), (82, 30)], fill=hi, width=9)
    d.polygon([(44, 90), (48, 72), (60, 80)], fill=hi)


TOOLBAR = [trim, clean, fillet, generate, import_dxf, live_follow, sketch]

for draw in TOOLBAR:
    name = draw.__name__
    for suffix, fg, hi in (("", (60, 60, 60, 255), (210, 60, 40, 255)), ("_dark", (225, 225, 225, 255), (255, 140, 90, 255))):
        img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        draw(ImageDraw.Draw(img), fg, hi)
        for size in (24, 48):
            img.resize((size, size), Image.LANCZOS).save(os.path.join(OUT, f"{name}{suffix}_{size}.png"))


# -- icons of the sketch window's own toolbars, in the style of KiCad's: grey geometry with ---
# -- grey-filled closed shapes, lighter grey for what a tool works against, blue for picked ---
# -- points and what it changes; drawn for a light toolbar and (``_dark``) for a dark one -----
FG = (0, 0, 0, 0)  # the geometry; set per theme below
FILL = (0, 0, 0, 0)  # inside of closed geometry
HELP = (0, 0, 0, 0)  # what the tool works against
ACCENT = (0, 0, 0, 1)  # points picked, and what the tool changes
W = 8
THIN = 0.8  # stroke widths below are multiplied by this


class Thin:
    """Draws with every stroke thinned, so the lines end up fine like a CAD toolbar's."""

    def __init__(self, d, factor):
        self.d, self.factor = d, factor

    def __getattr__(self, name):
        def call(*args, **kw):
            if "width" in kw:
                kw["width"] = max(1, round(kw["width"] * self.factor))
            if name in ("ellipse", "rectangle", "polygon", "rounded_rectangle") and "fill" not in kw:
                tint = {FG: FILL, ACCENT: ACCENT[:3] + (70,)}.get(kw.get("outline"))
                if tint:
                    kw["fill"] = tint
            if name == "line" and kw.get("width", 0) > 2:  # round ends, like KiCad's icons
                kw.setdefault("joint", "curve")
                r = kw["width"] / 2
                for x, y in (args[0][0], args[0][-1]):
                    self.d.ellipse([(x - r, y - r), (x + r, y + r)], fill=kw.get("fill"))
            return getattr(self.d, name)(*args, **kw)

        return call


def dot(d, p, fill=None, r=6):
    fill = fill or ACCENT
    d.ellipse([(p[0] - r, p[1] - r), (p[0] + r, p[1] + r)], fill=fill)


def dashed(d, a, b, fill, width=5, dash=10, gap=8):
    length = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5
    ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    t = 0.0
    while t < length:
        e = min(t + dash, length)
        d.line([(a[0] + ux * t, a[1] + uy * t), (a[0] + ux * e, a[1] + uy * e)], fill=fill, width=width)
        t += dash + gap


def s_select(d):
    d.polygon([(26, 10), (26, 72), (41, 58), (52, 84), (63, 79), (52, 54), (72, 54)], fill=FG)


def s_line(d):
    d.line([(18, 76), (78, 20)], fill=FG, width=W)
    dot(d, (18, 76))
    dot(d, (78, 20))


def s_arc(d):
    d.arc([(14, 26), (82, 94)], 195, 345, fill=FG, width=W)
    dot(d, (16, 52))
    dot(d, (80, 52))
    dot(d, (48, 26))


def s_tangent(d):
    d.line([(10, 76), (44, 76)], fill=HELP, width=W)
    d.arc([(8, 4), (80, 76)], 0, 90, fill=FG, width=W)
    dot(d, (44, 76))
    dot(d, (80, 40))


def s_circle(d):
    d.ellipse([(14, 14), (82, 82)], outline=FG, width=W)
    dot(d, (48, 48))


def s_rect(d):
    d.rectangle([(14, 24), (82, 72)], outline=FG, width=W)
    dot(d, (14, 24))
    dot(d, (82, 72))


def s_shape(d):
    d.rounded_rectangle([(10, 40), (70, 80)], radius=20, outline=FG, width=W)
    d.line([(74, 10), (74, 38)], fill=ACCENT, width=6)
    d.line([(60, 24), (88, 24)], fill=ACCENT, width=6)


def s_trim(d):
    d.line([(12, 64), (84, 64)], fill=FG, width=W)
    d.line([(60, 86), (60, 44)], fill=FG, width=W)
    dashed(d, (60, 40), (60, 10), HELP, 6, 7, 6)
    d.line([(46, 12), (74, 36)], fill=ACCENT, width=5)
    d.line([(74, 12), (46, 36)], fill=ACCENT, width=5)


def s_extend(d):
    d.line([(80, 10), (80, 86)], fill=HELP, width=W)
    d.line([(10, 48), (40, 48)], fill=FG, width=W)
    dashed(d, (44, 48), (64, 48), ACCENT, 6, 8, 6)
    d.polygon([(76, 48), (58, 36), (58, 60)], fill=ACCENT)


def s_fillet(d):
    d.line([(12, 18), (50, 18)], fill=FG, width=W)
    d.line([(80, 48), (80, 86)], fill=FG, width=W)
    d.arc([(20, 18), (80, 78)], 270, 360, fill=ACCENT, width=W)


def s_chamfer(d):
    d.line([(12, 18), (48, 18)], fill=FG, width=W)
    d.line([(80, 50), (80, 86)], fill=FG, width=W)
    d.line([(48, 18), (80, 50)], fill=ACCENT, width=W)


def s_offset(d):
    d.line([(12, 82), (12, 14), (82, 14)], fill=FG, width=W, joint="curve")
    d.line([(36, 82), (36, 38), (82, 38)], fill=ACCENT, width=W, joint="curve")


def s_mirror(d):
    dashed(d, (48, 8), (48, 88), HELP, 6, 9, 7)
    d.polygon([(38, 24), (38, 72), (10, 72)], outline=FG, width=7)
    d.polygon([(58, 24), (58, 72), (86, 72)], outline=ACCENT, width=7)


def s_dimension(d):
    d.line([(14, 76), (82, 76)], fill=FG, width=W)
    d.line([(14, 62), (14, 22)], fill=HELP, width=5)
    d.line([(82, 62), (82, 22)], fill=HELP, width=5)
    d.line([(24, 34), (72, 34)], fill=ACCENT, width=5)
    d.polygon([(16, 34), (30, 26), (30, 42)], fill=ACCENT)
    d.polygon([(80, 34), (66, 26), (66, 42)], fill=ACCENT)


def s_construction(d):
    dashed(d, (12, 82), (84, 14), ACCENT, 8, 15, 10)


def s_dxf(d):
    d.line([(34, 12), (66, 12), (84, 30), (84, 84), (34, 84), (34, 60)], fill=FG, width=6, joint="curve")
    d.line([(64, 12), (64, 32), (84, 32)], fill=FG, width=5)
    d.line([(8, 40), (40, 40)], fill=ACCENT, width=7)
    d.polygon([(56, 40), (36, 26), (36, 54)], fill=ACCENT)


def s_undo(d):
    d.arc([(22, 28), (78, 84)], 200, 80, fill=FG, width=W)
    d.polygon([(10, 34), (36, 30), (22, 56)], fill=FG)


def s_redo(d):
    d.arc([(18, 28), (74, 84)], 100, 340, fill=FG, width=W)
    d.polygon([(86, 34), (60, 30), (74, 56)], fill=FG)


def s_fit(d):
    for (x, y), (sx, sy) in zip([(12, 12), (84, 12), (84, 84), (12, 84)], [(1, 1), (-1, 1), (-1, -1), (1, -1)]):
        d.line([(x + 20 * sx, y), (x, y), (x, y + 20 * sy)], fill=HELP, width=6, joint="curve")
    d.rectangle([(32, 34), (64, 62)], outline=FG, width=6)


def s_midline(d):
    d.line([(14, 78), (82, 18)], fill=FG, width=W)
    dot(d, (48, 48), r=8)


def s_rect3(d):
    d.polygon([(10, 52), (52, 14), (86, 50), (44, 88)], outline=FG, width=W)
    dot(d, (10, 52))
    dot(d, (52, 14))
    dot(d, (86, 50))


def s_rectc(d):
    d.rectangle([(12, 22), (84, 74)], outline=FG, width=W)
    dot(d, (48, 48))
    dot(d, (84, 74))


def s_circle2(d):
    d.ellipse([(12, 12), (84, 84)], outline=FG, width=W)
    dashed(d, (24, 72), (72, 24), HELP, 5, 8, 6)
    dot(d, (23, 73))
    dot(d, (73, 23))


def s_circle3(d):
    d.ellipse([(12, 12), (84, 84)], outline=FG, width=W)
    dot(d, (48, 12))
    dot(d, (17, 66))
    dot(d, (79, 66))


def s_arcc(d):
    d.arc([(-40, 20), (80, 140)], 270, 360, fill=FG, width=W)
    dashed(d, (20, 80), (20, 24), HELP, 5, 8, 6)
    dashed(d, (20, 80), (76, 80), HELP, 5, 8, 6)
    dot(d, (20, 80))
    dot(d, (20, 20))
    dot(d, (80, 80))


def _ngon(n, r, turn=0.0, c=(48, 48)):
    import math

    return [(c[0] + r * math.cos(turn + 6.28318 * k / n), c[1] + r * math.sin(turn + 6.28318 * k / n)) for k in range(n)]


def s_polygon(d):
    d.ellipse([(18, 18), (78, 78)], outline=HELP, width=5)
    d.polygon(_ngon(6, 35), outline=FG, width=W)
    dot(d, (48, 48))


def s_polygon_in(d):
    d.ellipse([(10, 10), (86, 86)], outline=HELP, width=5)
    d.polygon(_ngon(6, 38), outline=FG, width=W)
    dot(d, (86, 48))


def s_slot(d):
    d.rounded_rectangle([(8, 30), (88, 66)], radius=18, outline=FG, width=W)
    dot(d, (26, 48))
    dot(d, (70, 48))


def s_slot_overall(d):
    d.rounded_rectangle([(8, 30), (88, 66)], radius=18, outline=FG, width=W)
    dot(d, (8, 48))
    dot(d, (88, 48))


def s_ellipse(d):
    d.ellipse([(8, 24), (88, 72)], outline=FG, width=W)
    dot(d, (48, 48))


def s_pattern_circular(d):
    for x, y in _ngon(6, 34, 0.52):
        d.ellipse([(x - 9, y - 9), (x + 9, y + 9)], outline=ACCENT if y < 20 else FG, width=6)
    dot(d, (48, 48), FG, 4)


def s_pattern_rect(d):
    for k, (x, y) in enumerate([(12, 14), (58, 14), (12, 58), (58, 58)]):
        d.rectangle([(x, y), (x + 26, y + 26)], outline=ACCENT if k == 0 else FG, width=6)


def s_break(d):
    d.line([(8, 48), (38, 48)], fill=FG, width=W)
    d.line([(58, 48), (88, 48)], fill=FG, width=W)
    d.line([(38, 30), (38, 66)], fill=ACCENT, width=6)
    d.line([(58, 30), (58, 66)], fill=ACCENT, width=6)


def s_scale(d):
    d.rectangle([(10, 50), (46, 86)], outline=FG, width=W)
    d.rectangle([(10, 10), (86, 86)], outline=ACCENT, width=6)
    dot(d, (10, 86))


def s_move(d):
    d.line([(48, 12), (48, 84)], fill=FG, width=W)
    d.line([(12, 48), (84, 48)], fill=FG, width=W)
    for tip, a, b in (((48, 4), (36, 20), (60, 20)), ((48, 92), (36, 76), (60, 76)), ((4, 48), (20, 36), (20, 60)), ((92, 48), (76, 36), (76, 60))):
        d.polygon([tip, a, b], fill=FG)


def s_copy(d):
    d.rectangle([(10, 10), (60, 60)], outline=FG, width=W)
    d.rectangle([(36, 36), (86, 86)], outline=ACCENT, width=W)


def s_rotate(d):
    d.arc([(14, 14), (82, 82)], 150, 20, fill=FG, width=W)
    d.polygon([(90, 66), (68, 62), (86, 42)], fill=FG)
    dot(d, (48, 48))


def s_horizontal(d):
    d.line([(10, 80), (86, 80)], fill=ACCENT, width=W)
    d.line([(18, 80), (18, 10)], fill=ACCENT, width=W)
    for x in range(34, 90, 14):
        d.line([(x, 92), (x - 10, 82)], fill=HELP, width=4)


def s_parallel(d):
    d.line([(10, 70), (60, 14)], fill=FG, width=W)
    d.line([(36, 84), (86, 28)], fill=ACCENT, width=W)


def s_perpendicular(d):
    d.line([(10, 84), (86, 84)], fill=FG, width=W)
    d.line([(48, 84), (48, 10)], fill=ACCENT, width=W)
    d.line([(48, 66), (66, 66), (66, 84)], fill=HELP, width=4)


def s_equal(d):
    d.line([(14, 34), (82, 34)], fill=ACCENT, width=10)
    d.line([(14, 62), (82, 62)], fill=FG, width=10)


def s_collinear(d):
    d.line([(8, 84), (38, 54)], fill=FG, width=W)
    dashed(d, (42, 50), (56, 36), HELP, 5, 6, 5)
    d.line([(60, 32), (88, 4)], fill=ACCENT, width=W)


def s_concentric(d):
    d.ellipse([(10, 10), (86, 86)], outline=FG, width=W)
    d.ellipse([(30, 30), (66, 66)], outline=ACCENT, width=W)


def s_measure(d):
    d.polygon([(8, 62), (62, 8), (88, 34), (34, 88)], outline=FG, width=6)
    for k in range(1, 5):
        x, y = 8 + 54 * k / 5, 62 - 54 * k / 5
        d.line([(x, y), (x + 9, y + 9)], fill=ACCENT, width=5)


os.makedirs(os.path.join(OUT, "sketch"), exist_ok=True)
THEMES = (
    ("", (84, 84, 84), (194, 194, 194), (160, 160, 160), (26, 129, 196)),
    ("_dark", (222, 212, 222), (128, 124, 128), (150, 146, 150), (66, 184, 235)),
)
for suffix, fg, fill, grey, accent in THEMES:
    FG, FILL, HELP, ACCENT = fg + (255,), fill + (255,), grey + (255,), accent + (255,)
    for name, draw in list(globals().items()):
        if name.startswith("s_"):
            # crop to the drawing and scale it up to the edges, so no icon carries its own margin;
            # draw twice so the strokes come out equally thin whatever the scale
            scale = 1.0
            for _ in range(2):
                img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
                draw(Thin(ImageDraw.Draw(img), THIN / scale))
                box = img.getbbox()
                scale = min(1.4, (S - 4) / max(box[2] - box[0], box[3] - box[1]))
            art = img.crop(box)
            art = art.resize((round(art.width * scale), round(art.height * scale)), Image.LANCZOS)
            img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            img.paste(art, ((S - art.width) // 2, (S - art.height) // 2))
            img.resize((64, 64), Image.LANCZOS).save(os.path.join(OUT, "sketch", name[2:] + suffix + ".png"))
