"""NPC headshots for dialogue (cococap/ui/dialogue.py): a 32x32 pixel-art bust per character, built from a kit of parts.

Each character is a short entry in art/portraits.toml (skin, face, eyes, hair, beard, hat, clothes, props, backdrop colour); the
kit draws it lit from the top-left with the game's plum outline, on a rounded backdrop tinted for the character's area. A few
characters are not people (Coco the coconut, Wick the post-bird): `special = "<name>"` draws them by hand below.

Run: python art/gen/portraits.py                 writes cococap/assets/portraits/<id>.png (4x, 128 px) for every entry
     python art/gen/portraits.py --sheet out.png  also writes a labelled review sheet
"""
import math
import sys
import tomllib
from pathlib import Path

from PIL import Image, ImageDraw

N = 32
SCALE = 4
OUTLINE = (0x2E, 0x1C, 0x2C, 255)
SPEC = Path("art/portraits.toml")
OUT = Path("cococap/assets/portraits")

SKIN = {  # base tones; the ramp is built from them
    "pale": "#f6d8c4", "light": "#ecbc94", "tan": "#cc9468", "brown": "#9c6644", "deep": "#6c4430",
}
CX = 15.5  # the face's centre column (between two pixels, so the face is mirror-symmetric)


def hexrgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))


def ramp(base: str) -> list[tuple[int, int, int]]:
    """light, base, shade, dark: lightened toward a warm white, darkened toward the plum outline (a ramp, not a hue shift)."""
    c = hexrgb(base)
    return [mix(c, (255, 248, 232), 0.38), c, mix(c, (0x2E, 0x1C, 0x2C), 0.32), mix(c, (0x2E, 0x1C, 0x2C), 0.58)]


def skin_ramp(s: dict) -> list[tuple[int, int, int]]:
    """Skin shades darken toward a warm brown, not the plum outline (plum-grey shadows read as dirt or lines on a face)."""
    c = hexrgb(SKIN[s.get("skin", "light")])
    return [mix(c, (255, 248, 232), 0.38), c, mix(c, (0x9a, 0x4a, 0x34), 0.28), mix(c, (0x6a, 0x2a, 0x20), 0.5)]


class Grid:
    def __init__(self):
        self.px: dict[tuple[int, int], tuple[int, int, int]] = {}

    def put(self, x, y, c):
        if 0 <= x < N and 0 <= y < N and c is not None:
            self.px[(x, y)] = tuple(c[:3])

    def erase(self, x, y):
        self.px.pop((x, y), None)

    def fill(self, mask, colours, cx=CX, cy=14.0, r=8.0, rim=True):
        """Fill `mask(x, y)` with a 4-tone ramp lit from the top-left; `rim` keeps the bottom-right edge in shadow."""
        for y in range(N):
            for x in range(N):
                if not mask(x, y):
                    continue
                light = -((x + 0.5 - cx) + (y + 0.5 - cy)) / (1.41 * r)
                i = 0 if light > 0.6 else 1 if light > -0.35 else 2 if light > -0.8 else 3
                if rim and not mask(x + 1, y + 1) and i < 2:
                    i = 2
                self.put(x, y, colours[i])


def ell(cx, cy, rx, ry):
    return lambda x, y: ((x + 0.5 - cx) / rx) ** 2 + ((y + 0.5 - cy) / ry) ** 2 <= 1


def rect(x0, y0, x1, y1):
    return lambda x, y: x0 <= x <= x1 and y0 <= y <= y1


def poly(pts):
    def m(x, y):
        px, py, inside = x + 0.5, y + 0.5, False
        j = len(pts) - 1
        for i in range(len(pts)):
            xi, yi = pts[i]
            xj, yj = pts[j]
            if (yi > py) != (yj > py) and px < (xj - xi) * (py - yi) / (yj - yi) + xi:
                inside = not inside
            j = i
        return inside
    return m


def union(*ms):
    return lambda x, y: any(m(x, y) for m in ms)


def minus(a, b):
    return lambda x, y: a(x, y) and not b(x, y)


# ---- the parts -----------------------------------------------------------------------------------------------------------------

FACES = {  # head ellipse (rx, ry) and centre row
    "round": (6.6, 7.0, 14.0), "oval": (6.0, 7.6, 14.0), "long": (5.6, 8.0, 14.4), "wide": (7.2, 6.8, 14.2), "child": (6.4, 6.6, 14.8),
}


def head_mask(face):
    rx, ry, cy = FACES[face]
    return ell(CX, cy, rx, ry)


def draw_body(g, s):
    """Shoulders and clothes (y 22..31), with the neck above."""
    cl = ramp(s.get("clothes", "#4a6a9a"))
    trim = ramp(s.get("trim", "#e8d8a8"))
    broad = {"slim": 9.5, "normal": 11.0, "broad": 12.8}[s.get("build", "normal")]
    body = poly([(CX - broad + 3.5, 23.0), (CX + broad - 3.5, 23.0), (CX + broad, 27.5), (CX + broad, 32.5), (CX - broad, 32.5), (CX - broad, 27.5)])
    g.fill(body, cl, cy=26, r=9)
    skin = skin_ramp(s)
    g.fill(rect(13, 19, 18, 23), skin, cy=19, r=4, rim=False)  # neck
    for x in range(13, 19):
        g.put(x, 20, skin[2])  # the shadow under the chin
    style = s.get("collar", "shirt")
    if style == "shirt":  # an open v at the neck
        for y in range(23, 27):
            for x in range(round(CX - 2.5 + (y - 23) * 0.6), round(CX + 2.5 - (y - 23) * 0.6)):
                g.put(x, y, skin[1] if y < 25 else skin[2])
    elif style == "robe":  # a high collar and a trim down the middle
        for x in range(12, 20):
            g.put(x, 23, trim[1] if x < 16 else trim[2])
        for y in range(24, 32):
            g.put(15, y, trim[1]); g.put(16, y, trim[2])
    elif style == "apron":  # a bib apron over the shirt, with straps
        ap = ramp(s.get("apron", "#f0ece0"))
        g.fill(rect(11, 26, 20, 31), ap, cy=27, r=6)
        for y in range(23, 26):
            g.put(11, y, ap[1]); g.put(20, y, ap[2])
        for x in range(13, 19):
            g.put(x, 23, skin[1])
    elif style == "overalls":
        ov = ramp(s.get("apron", "#4a78b0"))
        g.fill(rect(11, 27, 20, 31), ov, cy=28, r=6)
        for y in range(23, 27):
            g.put(11, y, ov[1]); g.put(20, y, ov[2])
        g.put(11, 27, trim[0]); g.put(20, 27, trim[1])  # buttons
        for x in range(13, 19):
            g.put(x, 23, skin[1])
    elif style == "coat":  # lapels
        for y in range(23, 29):
            d = (y - 23) * 0.5
            g.put(round(CX - 1.5 - d), y, cl[3]); g.put(round(CX + 1.5 + d) - 1, y, cl[3])
        for y in range(23, 26):
            for x in range(round(CX - 1.5), round(CX + 1.5)):
                g.put(x, y, trim[1])
        for y in (27, 29, 31):
            g.put(15, y, trim[0])
    elif style == "cloak":  # a drape with a clasp
        for x in range(10, 22):
            g.put(x, 23, cl[0] if x < 16 else cl[1])
        g.put(15, 24, trim[0]); g.put(16, 24, trim[1]); g.put(15, 25, trim[1]); g.put(16, 25, trim[2])
    elif style == "jacket":  # a chef's double-breasted jacket
        for x in range(12, 20):
            g.put(x, 23, cl[0])
        for y in (25, 27, 29):
            g.put(13, y, trim[2]); g.put(18, y, trim[2])
    if s.get("scarf"):  # a neckerchief
        sc = ramp(s["scarf"])
        for x in range(12, 20):
            g.put(x, 22, sc[1] if x < 16 else sc[2]); g.put(x, 23, sc[1] if x < 16 else sc[2])
        g.put(16, 24, sc[1]); g.put(17, 24, sc[2]); g.put(17, 25, sc[2])
    if s.get("necklace"):
        nc = ramp(s["necklace"])
        for x, y in ((12, 24), (13, 25), (14, 26), (15, 26), (16, 26), (17, 26), (18, 25), (19, 24)):
            g.put(x, y, nc[0] if x < 16 else nc[1])
    if s.get("strap"):  # a satchel or pack strap across the chest
        st = ramp(s["strap"])
        for i in range(9):
            g.put(10 + i, 23 + i, st[1]); g.put(11 + i, 23 + i, st[2])


def draw_back_hair(g, s):
    """Long hair falls behind the shoulders, so it is drawn before the body."""
    style = s.get("hair", "none")
    if style not in ("long", "braids"):
        return
    hc = ramp(s.get("hair_colour", "#6a4028"))
    rx, ry, cy = FACES[s.get("face", "oval")]
    if style == "long":
        g.fill(union(ell(CX, cy - 1, rx + 1.4, ry + 1.0), rect(round(CX - rx - 1), cy, round(CX + rx), 27)), hc, cy=cy, r=9)
    else:  # two braids hanging down in front of the shoulders are drawn later; behind: a fuller head of hair
        g.fill(ell(CX, cy - 1, rx + 1.2, ry + 0.8), hc, cy=cy, r=9)


def draw_braids(g, s):
    if s.get("hair") != "braids":
        return
    hc = ramp(s.get("hair_colour", "#e8c060"))
    for bx in (8, 22):
        for y in range(15, 29):
            g.put(bx, y, hc[1] if (y % 3) else hc[2]); g.put(bx + 1, y, hc[2] if (y % 3) else hc[3])
        g.put(bx, 29, ramp(s.get("trim", "#d04040"))[1]); g.put(bx + 1, 29, ramp(s.get("trim", "#d04040"))[2])


def draw_head(g, s):
    skin = skin_ramp(s)
    rx, ry, cy = FACES[s.get("face", "oval")]
    m = head_mask(s.get("face", "oval"))
    for y in range(N):  # skin is shaded softly: a light patch at the top-left, shadow only along the bottom-right rim
        for x in range(N):
            if not m(x, y):
                continue
            dx, dy = x + 0.5 - CX, y + 0.5 - cy
            c = skin[1]
            if dx / rx + dy / ry < -0.95:
                c = skin[0]
            if not m(x + 1, y + 1) or (not m(x + 1, y) and dy > -ry * 0.4):
                c = skin[2]
            g.put(x, y, c)
    ey = round(cy)  # ears
    left, right = round(CX - rx) - 1, round(CX + rx)
    for y in (ey - 1, ey, ey + 1):
        g.put(left, y, skin[1]); g.put(right, y, skin[2])
    g.put(left, ey, skin[2]); g.put(right, ey, skin[3])
    if s.get("earring"):
        g.put(left, ey + 2, ramp(s["earring"])[0]); g.put(right, ey + 2, ramp(s["earring"])[1])


def draw_face(g, s):
    """Eyes, brows, nose, mouth and marks, placed from the face shape."""
    skin = skin_ramp(s)
    rx, ry, cy = FACES[s.get("face", "oval")]
    ey = round(cy)  # eye row
    eye = (0x2A, 0x1A, 0x22)
    eye_colour = ramp(s.get("eye_colour", "#3a2a30"))
    lx, rx_ = 12, 18  # the two eyes, mirror-symmetric about CX
    style = s.get("eyes", "dot")
    if style == "dot":  # 2x2 with a glint at the top-left
        for x in (lx, rx_):
            g.put(x, ey, (255, 255, 255)); g.put(x + 1, ey, eye); g.put(x, ey + 1, eye); g.put(x + 1, ey + 1, eye_colour[1])
    elif style == "big":  # a child's big eyes with a glint
        for x in (lx, rx_):
            g.put(x, ey - 1, eye); g.put(x + 1, ey - 1, eye); g.put(x, ey, eye_colour[1]); g.put(x + 1, ey, eye)
            g.put(x, ey - 1, (255, 255, 255))
    elif style == "closed":  # calm, closed
        for x in (lx, lx + 1, rx_, rx_ + 1):
            g.put(x, ey + 1, skin[3])
        g.put(lx - 1, ey, skin[3]); g.put(rx_ + 2, ey, skin[3])
    elif style == "squint":
        for x in (lx, lx + 1, rx_, rx_ + 1):
            g.put(x, ey, eye)
    elif style == "glow":  # glowing eyes in a shadowed face
        gl = ramp(s.get("eye_colour", "#a0f0ff"))
        for x in (lx, lx + 1, rx_, rx_ + 1):
            g.put(x, ey, gl[0] if x in (lx, rx_) else gl[1])
    # brows, in the hair colour (white for the bald and the hooded)
    bc = ramp(s.get("brow_colour", s.get("hair_colour", "#5a3a28")))[2]
    if s.get("brows", True) and style != "glow":
        tilt = {"stern": (1, 0), "worried": (0, 1)}.get(s.get("mood"), (0, 0))
        g.put(lx - 1, ey - 2 + tilt[1], bc); g.put(lx, ey - 2, bc); g.put(lx + 1, ey - 2 + tilt[0], bc)
        g.put(rx_ + 2, ey - 2 + tilt[1], bc); g.put(rx_ + 1, ey - 2, bc); g.put(rx_, ey - 2 + tilt[0], bc)
    if not s.get("shadow") and not s.get("mask"):  # a face hidden in a hood's shadow or behind a cloth shows only its eyes
        g.put(15, ey + 2, skin[2]); g.put(16, ey + 3, skin[2])  # nose
        my = ey + 5 if ry > 7 else ey + 4
        mouth = (0x8a, 0x40, 0x40)
        mood = s.get("mood", "smile")
        if mood in ("smile", "grin"):
            g.put(13, my - 1, mouth); g.put(18, my - 1, mouth)
            for x in range(14, 18):
                g.put(x, my, mouth)
            if mood == "grin":
                for x in range(14, 18):
                    g.put(x, my, (250, 246, 236))
                g.put(14, my + 1, mouth); g.put(15, my + 1, mouth); g.put(16, my + 1, mouth); g.put(17, my + 1, mouth)
                if s.get("gold_tooth"):
                    g.put(16, my, (250, 200, 60))
        elif mood == "worried":
            g.put(13, my + 1, mouth); g.put(18, my + 1, mouth)
            for x in range(14, 18):
                g.put(x, my, mouth)
        else:  # neutral / stern
            for x in range(14, 18):
                g.put(x, my, mouth)
    if s.get("blush"):
        g.put(11, ey + 3, (232, 130, 120)); g.put(20, ey + 3, (232, 130, 120))
    if s.get("freckles"):
        for x, y in ((11, ey + 3), (12, ey + 4), (19, ey + 4), (20, ey + 3)):  # a small cluster on each cheek, clear of the nose
            g.put(x, y, mix(skin[1], (0xb0, 0x5a, 0x30), 0.35))
    if s.get("scar"):  # a scar across the left eye
        for i in range(4):
            g.put(lx - 1 + i, ey - 3 + i * 2 // 1 if i < 2 else ey - 1 + i, (0xb0, 0x60, 0x58))
    if s.get("soot"):
        for x, y in ((11, ey + 2), (20, ey + 1), (19, ey + 4), (12, ey - 3)):
            g.put(x, y, skin[3])


def draw_hair(g, s):
    """Front hair: a cap of hair over the top of the head, and the sides."""
    style = s.get("hair", "none")
    if style in ("none", "bald"):
        if style == "bald":  # a shine on the scalp
            rx, ry, cy = FACES[s.get("face", "oval")]
            g.put(12, round(cy - ry) + 2, (255, 248, 232))
        return
    hc = ramp(s.get("hair_colour", "#6a4028"))
    rx, ry, cy = FACES[s.get("face", "oval")]
    top = cy - ry
    line = {"short": top + 3.6, "long": top + 3.6, "braids": top + 3.6, "bun": top + 3.2, "spiky": top + 3.8,
            "curly": top + 4.0, "receding": top + 2.2, "ponytail": top + 3.4}.get(style, top + 3.6)
    cap = minus(ell(CX, cy - 0.6, rx + 0.9, ry + 0.9), lambda x, y: y + 0.5 > line and abs(x + 0.5 - CX) < rx - 1.4)
    cap = (lambda m: lambda x, y: m(x, y) and y + 0.5 < cy + (1.5 if style in ("short", "spiky", "curly") else 3.5 if style != "receding" else 0.5))(cap)
    if style == "receding":  # hair only round the sides and back
        cap = (lambda m: lambda x, y: m(x, y) and abs(x + 0.5 - CX) > rx - 2.4)(cap)
    g.fill(cap, hc, cy=cy - 3, r=7)
    if style == "short":  # a fringe
        for x in range(round(CX - 3), round(CX + 1)):
            g.put(x, round(line), hc[1] if x < CX - 1 else hc[2])
    if style == "spiky":
        for x, h in ((10, 2), (12, 3), (14, 3), (16, 3), (18, 3), (20, 2)):
            for k in range(h):
                g.put(x + (k % 2), round(top) - k, hc[0] if x < 15 else hc[1])
    if style == "curly":
        for x in range(round(CX - rx - 1), round(CX + rx + 1), 2):
            g.put(x, round(top) - 1, hc[0] if x < CX else hc[1])
    if style == "bun":
        g.fill(ell(CX, top - 1.4, 2.6, 2.2), hc, cy=top - 2, r=3)
    if style == "ponytail":
        for y in range(round(cy - 2), round(cy + 7)):
            g.put(round(CX + rx + 1), y, hc[2]); g.put(round(CX + rx + 2), y, hc[3])


def draw_beard(g, s):
    style = s.get("beard")
    if not style:
        return
    bc = ramp(s.get("beard_colour", s.get("hair_colour", "#5a3a28")))
    rx, ry, cy = FACES[s.get("face", "oval")]
    ey = round(cy)
    my = ey + 5 if ry > 7 else ey + 4
    if style == "stubble":
        for x in range(12, 20):
            for y in range(my + 1, round(cy + ry)):
                if (x + y) % 2 and head_mask(s.get("face", "oval"))(x, y):
                    g.put(x, y, bc[2])
        return
    if style in ("full", "long"):
        bottom = cy + ry + (1.5 if style == "full" else 7.5)
        m = lambda x, y: (y + 0.5 > ey + 2.5 and abs(x + 0.5 - CX) <= rx + 0.3 - max(0, y + 0.5 - (cy + ry - 1)) * (0.55 if style == "full" else 0.45)  # noqa: E731
                          and y + 0.5 < bottom and not (abs(x + 0.5 - CX) < 2.4 and ey + 2.5 < y + 0.5 < my + 1.5))
        g.fill(m, bc, cy=cy + 4, r=7)
    if style in ("full", "long", "moustache", "curled"):  # the moustache
        for x in range(13, 19):
            g.put(x, my - 1, bc[1] if x < 16 else bc[2])
        if style == "curled":  # a waxed moustache: the bar runs out to both sides and its tips turn up
            g.put(12, my - 1, bc[1]); g.put(19, my - 1, bc[2]); g.put(11, my - 2, bc[1]); g.put(20, my - 2, bc[2])
        else:
            g.put(12, my, bc[2]); g.put(19, my, bc[3])
        for x in range(14, 18):  # the mouth shows under it
            g.put(x, my, (0x8a, 0x40, 0x40)) if style != "long" else None


def draw_hat(g, s):
    hat = s.get("hat")
    if not hat:
        return
    hc = ramp(s.get("hat_colour", "#6a4a8a"))
    ac = ramp(s.get("hat_accent", "#f0c040"))
    rx, ry, cy = FACES[s.get("face", "oval")]
    top = cy - ry
    if hat == "wizard":
        brim = round(top + 3)
        cone = poly([(CX - 6.0, brim + 0.5), (CX + 6.0, brim + 0.5), (CX + 3.0, brim - 6), (CX + 6.5, 1.0), (CX + 1.0, brim - 6.5)])
        g.fill(cone, hc, cy=brim - 4, r=6)
        g.fill(ell(CX, brim + 0.8, 10.0, 1.6), hc, cy=brim, r=8)
        for x in range(round(CX - 5), round(CX + 6)):
            g.put(x, brim - 1, ac[1] if x < CX else ac[2])  # the band
        for x, y in ((CX - 2.5, brim - 4), (CX + 1.5, brim - 7)):  # stars
            g.put(round(x), y, ac[0])
    elif hat == "chef":
        g.fill(rect(round(CX - 5), round(top) - 1, round(CX + 4), round(top) + 3), hc, cy=top, r=6)
        g.fill(union(ell(CX - 3, top - 3.5, 3.2, 3.0), ell(CX + 3, top - 3.5, 3.2, 3.0), ell(CX, top - 5, 3.6, 3.4)), hc, cy=top - 6, r=6)
    elif hat == "captain":
        g.fill(ell(CX, top + 1.6, rx + 1.2, 3.4), hc, cy=top, r=7)
        for x in range(round(CX - rx), round(CX + rx)):
            g.put(x, round(top) + 3, ac[2])
        for x in range(round(CX - 4), round(CX + 4)):
            g.put(x, round(top) + 4, hc[3])  # the peak
        g.put(15, round(top) + 1, ac[0]); g.put(16, round(top) + 1, ac[1])  # badge
    elif hat == "souwester":  # a fisher's rain hat with a wide brim
        g.fill(ell(CX, top + 1.4, rx, 3.6), hc, cy=top, r=6)
        g.fill(ell(CX, top + 3.8, rx + 3.4, 1.6), hc, cy=top + 3, r=9)
    elif hat == "hood":  # a hood framing the face; drawn under the face
        pass
    elif hat == "crown":
        y0 = round(top) - 1
        for x in range(round(CX - 5), round(CX + 5)):
            g.put(x, y0 + 2, ac[1] if x < CX else ac[2]); g.put(x, y0 + 1, ac[0] if x < CX else ac[1])
        for x in (round(CX - 5), round(CX - 1), round(CX + 3)):
            g.put(x, y0, ac[0]); g.put(x + 1, y0, ac[1]); g.put(x, y0 - 1, ac[0])
        g.put(15, y0 + 1, hexrgb(s.get("gem", "#e04060")))
    elif hat == "turban":
        g.fill(ell(CX, top + 0.4, rx + 1.4, 4.2), hc, cy=top - 1, r=7)
        for i in range(-5, 6):
            g.put(round(CX + i), round(top + 0.4 + i * 0.35), hc[2])  # the wrap
        g.put(15, round(top) + 2, ac[0]); g.put(16, round(top) + 2, ac[1]); g.put(15, round(top) + 3, ac[1])  # gem
    elif hat == "headscarf":
        scarf = union(ell(CX, cy - 0.4, rx + 1.6, ry + 1.4), poly([(CX - rx - 1.6, cy), (CX + rx + 1.6, cy), (CX + rx + 3.5, 25.5), (CX - rx - 3.5, 25.5)]))
        g.fill(minus(scarf, lambda x, y: y + 0.5 > top + 3.6 and abs(x + 0.5 - CX) < rx - 0.6 and y + 0.5 < cy + ry - 0.5), hc, cy=cy - 4, r=10)
        for x in range(round(CX - rx), round(CX + rx)):
            g.put(x, round(top + 3.6), ac[1])
    elif hat == "hardhat":
        g.fill(ell(CX, top + 2.2, rx + 0.6, 4.2), hc, cy=top, r=6)
        for x in range(round(CX - rx - 2), round(CX + rx + 2)):
            g.put(x, round(top) + 4, hc[2])
        g.put(15, round(top), hc[0]); g.put(15, round(top) + 1, hc[0])  # the ridge
    elif hat == "bandana":
        for x in range(round(CX - rx), round(CX + rx)):
            g.put(x, round(top) + 3, hc[1] if x < CX else hc[2]); g.put(x, round(top) + 4, hc[2])
        g.put(round(CX + rx) + 1, round(top) + 4, hc[1]); g.put(round(CX + rx) + 2, round(top) + 5, hc[2])  # knot
        g.put(round(CX + rx) + 1, round(top) + 6, hc[2])
    elif hat == "beanie":
        g.fill(ell(CX, top + 2.0, rx + 0.8, 4.4), hc, cy=top, r=6)
        for x in range(round(CX - rx), round(CX + rx)):
            g.put(x, round(top) + 4, hc[2] if x % 2 else hc[1])
        g.fill(ell(CX, top - 2.6, 1.6, 1.4), ac, cy=top - 3, r=2)  # pompom
    elif hat == "straw":
        g.fill(ell(CX, top + 1.2, rx - 0.4, 3.2), hc, cy=top, r=6)
        g.fill(ell(CX, top + 3.6, rx + 4.2, 1.5), hc, cy=top + 3, r=10)
        for x in range(round(CX - rx + 1), round(CX + rx - 1)):
            g.put(x, round(top) + 2, ac[1] if x < CX else ac[2])  # ribbon
        if s.get("flower"):
            fc = ramp(s["flower"])
            g.put(round(CX + 3), round(top) + 1, fc[0]); g.put(round(CX + 4), round(top) + 1, fc[1]); g.put(round(CX + 3), round(top), fc[1])
    elif hat == "flatcap":
        g.fill(ell(CX, top + 1.8, rx + 0.8, 3.4), hc, cy=top, r=6)
        for x in range(round(CX - 5), round(CX + 4)):
            g.put(x, round(top) + 4, hc[3])
    elif hat == "veil":  # handled with the hood (it frames the face)
        pass
    elif hat == "travel":  # a wide traveller's hat with a feather
        g.fill(ell(CX, top + 0.8, rx - 0.6, 3.4), hc, cy=top, r=6)
        g.fill(ell(CX, top + 3.4, rx + 4.6, 1.7), hc, cy=top + 3, r=10)
        for x in range(round(CX - rx + 1), round(CX + rx - 1)):
            g.put(x, round(top) + 2, hc[3])
        for i in range(6):
            g.put(round(CX + 4 + i * 0.6), round(top) + 1 - i, ac[0] if i < 3 else ac[1])
    elif hat == "tiara":
        y0 = round(top) + 1
        for x in range(round(CX - 4), round(CX + 4)):
            g.put(x, y0, ac[1] if x < CX else ac[2])
        g.put(15, y0 - 1, ac[0]); g.put(16, y0 - 1, ac[1]); g.put(15, y0 - 2, hexrgb(s.get("gem", "#60c0f0")))
    if s.get("goggles"):  # goggles pushed up on the forehead
        gc = ramp(s["goggles"])
        y0 = round(top) + 3
        for x in range(round(CX - rx), round(CX + rx)):
            g.put(x, y0, (0x50, 0x38, 0x30))
        for lx in (11, 17):
            g.fill(ell(lx + 1.5, y0 + 0.5, 1.8, 1.6), gc, cx=lx + 1, cy=y0, r=2)


def draw_hood(g, s, front: bool):
    """Hoods and veils frame the face: the back part goes behind the head, the front edge over the head's sides."""
    hat = s.get("hat")
    if hat not in ("hood", "veil"):
        return
    hc = ramp(s.get("hat_colour", "#4a3a5a"))
    rx, ry, cy = FACES[s.get("face", "oval")]
    outer = ell(CX, cy - 0.6, rx + 2.6, ry + 2.4)
    opening = ell(CX, cy + 1.0, rx - 0.6, ry - 0.6)
    if not front:
        g.fill(union(outer, poly([(CX - rx - 2.6, cy), (CX + rx + 2.6, cy), (CX + rx + 4.5, 26), (CX - rx - 4.5, 26)])), hc, cy=cy - 3, r=10)
        return
    g.fill(lambda x, y: outer(x, y) and not opening(x, y) and y + 0.5 < cy + ry + 1, hc, cy=cy - 3, r=10)
    if hat == "veil":  # a white band at the forehead
        for x in range(round(CX - rx + 1), round(CX + rx - 1)):
            g.put(x, round(cy - ry + 1.6), (240, 236, 228))
    if s.get("shadow"):  # the face sinks into the hood's shadow
        for (x, y), c in list(g.px.items()):
            if opening(x, y) and y < cy - 1:
                g.put(x, y, mix(c, (0x2E, 0x1C, 0x2C), 0.55))


def draw_props(g, s):
    rx, ry, cy = FACES[s.get("face", "oval")]
    ey = round(cy)
    if s.get("monocle"):
        mc = ramp(s["monocle"])
        for x, y in ((17, ey - 1), (18, ey - 2), (19, ey - 2), (20, ey - 1), (20, ey), (20, ey + 1), (19, ey + 2), (18, ey + 2), (17, ey + 1), (17, ey)):
            g.put(x, y, mc[1])
        for y in range(ey + 3, ey + 8):
            g.put(21, y, mc[2])  # the chain
    if s.get("glasses"):
        gc = ramp(s["glasses"])
        for lx in (11, 17):
            for x, y in ((lx, ey - 1), (lx + 1, ey - 1), (lx + 2, ey - 1), (lx, ey + 1), (lx + 1, ey + 1), (lx + 2, ey + 1), (lx - 1, ey), (lx + 3, ey)):
                g.put(x, y, gc[2])
        g.put(15, ey - 1, gc[2]); g.put(16, ey - 1, gc[2])
    if s.get("pipe"):
        my = ey + 5 if ry > 7 else ey + 4
        for x in range(18, 22):
            g.put(x, my, (0x70, 0x48, 0x30))
        g.put(22, my - 1, (0x5a, 0x38, 0x24)); g.put(22, my, (0x5a, 0x38, 0x24)); g.put(23, my - 1, (0x5a, 0x38, 0x24))
        g.put(23, my - 3, (220, 220, 230)); g.put(24, my - 4, (200, 200, 214))  # smoke
    if s.get("toothpick"):
        my = ey + 5 if ry > 7 else ey + 4
        g.put(18, my, (0xd8, 0xc0, 0x90)); g.put(19, my - 1, (0xd8, 0xc0, 0x90)); g.put(20, my - 1, (0xb8, 0x98, 0x68))
    if s.get("pencil"):  # behind the right ear
        for i in range(5):
            g.put(round(CX + rx) + 1 - i // 2, ey - 3 - i, (0xf0, 0xc0, 0x40) if i < 4 else (0x40, 0x30, 0x30))
    if s.get("mask"):  # a cloth over the mouth and nose
        mc = ramp(s["mask"])
        g.fill(lambda x, y: head_mask(s.get("face", "oval"))(x, y) and y >= ey + 2, [mc[1], mc[1], mc[2], mc[3]], cy=ey + 4, r=6)


# ---- specials --------------------------------------------------------------------------------------------------------------------

def special_coco(g, s):
    """Coco, the talking coconut that sailed with you: a round husk, soft-shaded, with big friendly eyes, rosy cheeks, a happy
    open smile, and a white sailor's cap sitting snugly on top."""
    husk = ramp("#8a5a34")
    body = ell(15.5, 19.2, 10.6, 9.4)
    for y in range(N):  # soft shading: base, a light patch top-left, shadow along the bottom-right rim
        for x in range(N):
            if not body(x, y):
                continue
            dx, dy = (x + 0.5 - 15.5) / 10.6, (y + 0.5 - 19.2) / 9.4
            c = husk[1]
            if dx + dy < -0.85:
                c = husk[0]
            elif dx + dy > 0.75 or not body(x + 1, y + 1):
                c = husk[2]
            g.put(x, y, c)
    for x, y in ((8, 14), (9, 13), (22, 24), (23, 23), (19, 26), (20, 25), (10, 25), (11, 26)):  # a few husk fibres
        g.put(x, y, husk[2] if g.px.get((x, y)) != husk[2] else husk[3])
    eye, white = (0x2A, 0x1A, 0x22), (255, 255, 255)
    for x in (11, 19):  # big round eyes (2x3) with a glint, set low and wide like a plush toy
        for dx in (0, 1):
            for y in (17, 18, 19):
                g.put(x + dx, y, eye)
        g.put(x, 17, white); g.put(x + 1, 19, (0x5a, 0x4a, 0x5a))
    mouth, tongue = (0x4a, 0x20, 0x20), (0xe0, 0x70, 0x70)
    g.put(13, 21, mouth); g.put(18, 21, mouth)  # a happy open smile
    for x in range(14, 18):
        g.put(x, 22, mouth)
    g.put(15, 23, tongue); g.put(16, 23, tongue); g.put(14, 23, mouth); g.put(17, 23, mouth)
    for x in (9, 10, 21, 22):
        g.put(x, 21, (236, 140, 128))  # rosy cheeks
    hat = ramp("#f4f0e8"); band = ramp("#3a5aa0")  # the cap: a dome, a ribbon, and a brim that hugs the top of the husk
    g.fill(lambda x, y: ell(15.5, 9.6, 5.0, 4.8)(x, y) and y <= 8, hat, cy=6, r=5)
    for x in range(10, 22):
        g.put(x, 9, band[1] if x < 16 else band[2])
    for x in range(9, 23):
        g.put(x, 10, hat[0] if x < 13 else hat[1] if x < 19 else hat[2])
    for x in range(10, 22):
        g.put(x, 11, husk[2])  # the cap's soft shadow on the husk, so it sits ON him


def special_bird(g, s):
    """Wick the post-bird: a round blue bird with a crest, an orange beak, a postman's cap and a satchel strap."""
    body = ramp(s.get("clothes", "#4a8ad8"))
    belly = ramp("#f0ead8")
    g.fill(ell(15.5, 27.5, 11.0, 7.0), body, cy=24, r=10)
    g.fill(ell(15.5, 29.0, 6.0, 4.0), belly, cy=27, r=5)
    g.fill(ell(15.5, 15.5, 8.0, 7.6), body, cy=12, r=8)
    g.fill(ell(15.5, 18.5, 5.0, 3.6), belly, cy=17, r=5)
    for x, y in ((14, 5), (15, 4), (16, 5), (17, 4), (18, 6)):  # crest
        g.put(x, y, body[0])
    eye = (0x2A, 0x1A, 0x22)
    for x in (11, 19):
        g.put(x, 14, eye); g.put(x + 1, 14, eye); g.put(x, 15, eye); g.put(x + 1, 15, eye); g.put(x, 14, (255, 255, 255))
    beak = ramp("#f0a030")
    g.fill(poly([(13.0, 16.5), (18.0, 16.5), (15.5, 20.5)]), beak, cy=17, r=3)
    cap = ramp("#3a4a6a"); badge = ramp("#f0c040")
    g.fill(ell(15.5, 9.0, 6.0, 2.6), cap, cy=8, r=5)
    for x in range(9, 18):
        g.put(x, 11, cap[3])
    g.put(15, 8, badge[0]); g.put(16, 8, badge[1])
    st = ramp("#8a5a34")
    for i in range(10):
        g.put(9 + i, 22 + i, st[1]); g.put(10 + i, 22 + i, st[2])


SPECIALS = {"coco": special_coco, "bird": special_bird}


# ---- assembly --------------------------------------------------------------------------------------------------------------------

def figure(s: dict) -> Grid:
    g = Grid()
    if s.get("special"):
        SPECIALS[s["special"]](g, s)
        return g
    draw_hood(g, s, front=False)
    draw_back_hair(g, s)
    draw_body(g, s)
    draw_braids(g, s)
    draw_head(g, s)
    draw_hair(g, s)
    draw_face(g, s)
    draw_beard(g, s)
    draw_hood(g, s, front=True)
    draw_hat(g, s)
    draw_props(g, s)
    return g


def render(s: dict, scale: int = SCALE) -> Image.Image:
    """The portrait: a rounded backdrop tinted for the area, the figure, and the plum outline round the figure."""
    g = figure(s)
    img = Image.new("RGBA", (N, N), (0, 0, 0, 0))
    bg = ramp(s.get("backdrop", "#4a5a7a"))
    for y in range(N):
        for x in range(N):
            dx, dy = max(0, abs(x + 0.5 - 16) - 11.5), max(0, abs(y + 0.5 - 16) - 11.5)
            d = math.hypot(dx, dy)
            if d <= 4.5:
                edge = d > 3.5 or abs(x + 0.5 - 16) > 15 or abs(y + 0.5 - 16) > 15
                img.putpixel((x, y), (*(bg[3] if edge else bg[1] if y < 18 else bg[2]), 255))
    for (x, y), c in g.px.items():
        img.putpixel((x, y), (*c, 255))
    for y in range(N):  # outline the figure where it meets the backdrop
        for x in range(N):
            if (x, y) in g.px:
                continue
            if any((x + dx, y + dy) in g.px for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))) and img.getpixel((x, y))[3]:
                img.putpixel((x, y), OUTLINE)
    return img.resize((N * scale, N * scale), Image.NEAREST)


def load() -> dict[str, dict]:
    return tomllib.loads(SPEC.read_text())["portrait"]


def main(argv: list[str]) -> None:
    specs = load()
    OUT.mkdir(parents=True, exist_ok=True)
    for pid, s in specs.items():
        img = render(s)
        img.save(OUT / f"{pid}.png", optimize=True)
        for alias in s.get("aliases", []):  # the same character under another id (a quest speaker and a shopkeeper id)
            img.save(OUT / f"{alias}.png", optimize=True)
    if "--sheet" in argv:
        path = argv[argv.index("--sheet") + 1]
        cols, cell = 7, 168
        rows_ = math.ceil(len(specs) / cols)
        sheet = Image.new("RGBA", (cols * cell, rows_ * (cell + 18)), (49, 51, 56, 255))
        d = ImageDraw.Draw(sheet)
        for i, (pid, s) in enumerate(specs.items()):
            x, y = (i % cols) * cell, (i // cols) * (cell + 18)
            sheet.alpha_composite(render(s, scale=5), (x + 4, y + 2))
            d.text((x + 4, y + cell - 2), s.get("name", pid)[:26], fill="white")
        sheet.save(path)


if __name__ == "__main__":
    main(sys.argv[1:])
