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


# -- icons of the sketch window's own toolbar: neutral lines with an orange accent, ------
# -- drawn once for a light toolbar and once (``_dark``) for a dark one ------------------
FG = (0, 0, 0, 0)  # the geometry; set per theme below
HELP = (0, 0, 0, 0)  # what the tool works against
ORANGE = (240, 124, 20, 255)  # points picked, and what the tool changes
W = 8
THIN = 0.55  # stroke widths below are multiplied by this


class Thin:
    """Draws with every stroke thinned, so the lines end up fine like a CAD toolbar's."""

    def __init__(self, d, factor):
        self.d, self.factor = d, factor

    def __getattr__(self, name):
        def call(*args, **kw):
            if "width" in kw:
                kw["width"] = max(1, round(kw["width"] * self.factor))
            return getattr(self.d, name)(*args, **kw)

        return call


def dot(d, p, fill=None, r=6):
    fill = fill or ORANGE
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
    d.line([(74, 10), (74, 38)], fill=ORANGE, width=6)
    d.line([(60, 24), (88, 24)], fill=ORANGE, width=6)


def s_trim(d):
    d.line([(12, 64), (84, 64)], fill=FG, width=W)
    d.line([(60, 86), (60, 44)], fill=FG, width=W)
    dashed(d, (60, 40), (60, 10), HELP, 6, 7, 6)
    d.line([(46, 12), (74, 36)], fill=ORANGE, width=5)
    d.line([(74, 12), (46, 36)], fill=ORANGE, width=5)


def s_extend(d):
    d.line([(80, 10), (80, 86)], fill=HELP, width=W)
    d.line([(10, 48), (40, 48)], fill=FG, width=W)
    dashed(d, (44, 48), (64, 48), ORANGE, 6, 8, 6)
    d.polygon([(76, 48), (58, 36), (58, 60)], fill=ORANGE)


def s_fillet(d):
    d.line([(12, 18), (50, 18)], fill=FG, width=W)
    d.line([(80, 48), (80, 86)], fill=FG, width=W)
    d.arc([(20, 18), (80, 78)], 270, 360, fill=ORANGE, width=W)


def s_chamfer(d):
    d.line([(12, 18), (48, 18)], fill=FG, width=W)
    d.line([(80, 50), (80, 86)], fill=FG, width=W)
    d.line([(48, 18), (80, 50)], fill=ORANGE, width=W)


def s_offset(d):
    d.line([(12, 82), (12, 14), (82, 14)], fill=FG, width=W, joint="curve")
    d.line([(36, 82), (36, 38), (82, 38)], fill=ORANGE, width=W, joint="curve")


def s_mirror(d):
    dashed(d, (48, 8), (48, 88), HELP, 6, 9, 7)
    d.polygon([(38, 24), (38, 72), (10, 72)], outline=FG, width=7)
    d.polygon([(58, 24), (58, 72), (86, 72)], outline=ORANGE, width=7)


def s_dimension(d):
    d.line([(14, 76), (82, 76)], fill=FG, width=W)
    d.line([(14, 62), (14, 22)], fill=HELP, width=5)
    d.line([(82, 62), (82, 22)], fill=HELP, width=5)
    d.line([(24, 34), (72, 34)], fill=ORANGE, width=5)
    d.polygon([(16, 34), (30, 26), (30, 42)], fill=ORANGE)
    d.polygon([(80, 34), (66, 26), (66, 42)], fill=ORANGE)


def s_construction(d):
    dashed(d, (12, 82), (84, 14), ORANGE, 8, 15, 10)


def s_dxf(d):
    d.line([(34, 12), (66, 12), (84, 30), (84, 84), (34, 84), (34, 60)], fill=FG, width=6, joint="curve")
    d.line([(64, 12), (64, 32), (84, 32)], fill=FG, width=5)
    d.line([(8, 40), (40, 40)], fill=ORANGE, width=7)
    d.polygon([(56, 40), (36, 26), (36, 54)], fill=ORANGE)


def s_undo(d):
    d.arc([(22, 28), (78, 84)], 200, 80, fill=FG, width=W)
    d.polygon([(10, 34), (36, 30), (22, 56)], fill=FG)


def s_redo(d):
    d.arc([(18, 28), (74, 84)], 100, 340, fill=FG, width=W)
    d.polygon([(86, 34), (60, 30), (74, 56)], fill=FG)


def s_fit(d):
    for (x, y), (sx, sy) in zip([(12, 12), (84, 12), (84, 84), (12, 84)], [(1, 1), (-1, 1), (-1, -1), (1, -1)]):
        d.line([(x + 20 * sx, y), (x, y), (x, y + 20 * sy)], fill=FG, width=6, joint="curve")
    d.rectangle([(32, 34), (64, 62)], outline=FG, width=6)


os.makedirs(os.path.join(OUT, "sketch"), exist_ok=True)
for suffix, fg in (("", (62, 66, 74)), ("_dark", (226, 228, 232))):
    FG, HELP = fg + (255,), fg + (120,)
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
