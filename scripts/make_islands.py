"""Paint the island scenes (docs/plans/app-islands.md): app/public/art/islands/<area>/ layers, at the island's pixel size in
configs/islands.toml. Built from the tile art (scripts/make_tiles.py: run that first), so the scene matches the items and characters.

    .venv/bin/python -m scripts.make_islands

Layers (the client stacks them and animates the light ones):
  back.png    sky and sea (static)
  clouds.png  twice the scene's width, tileable: the client drifts it
  glint.png   sparkles on the sea: the client fades it in and out
  island.png  the land and everything on it (people are drawn by the client, at their spots)
A placeholder painting: commissioned art can replace any layer at the same size.
"""

import random
import tomllib
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
TILES = ROOT / "app" / "public" / "art" / "tiles"
OUT = ROOT / "app" / "public" / "art" / "islands"
PLUM = (46, 28, 44, 255)


def hexc(h: str, a: int = 255) -> tuple:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), a)


def lerp(a: tuple, b: tuple, t: float) -> tuple:
    return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(4))


def tile(name: str) -> Image.Image:
    return Image.open(TILES / f"{name}.png").convert("RGBA")


def stamp(img: Image.Image, name: str, x: int, y: int, scale: int = 1) -> None:
    """A tile's art with its bottom-centre at (x, y) (so things stand on the ground)."""
    t = tile(name)
    if scale != 1:
        t = t.resize((t.width * scale, t.height * scale), Image.NEAREST)
    img.alpha_composite(t, (x - t.width // 2, y - t.height))


def blob(mask: Image.Image, cx: float, cy: float, rx: float, ry: float) -> None:
    ImageDraw.Draw(mask).ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)


def back(w: int, h: int, horizon: int) -> Image.Image:
    img = Image.new("RGBA", (w, h))
    px = img.load()
    sky_top, sky_low = hexc("#5aa6e8"), hexc("#bfe3f7")
    sea_far, sea_near = hexc("#3f8fd6"), hexc("#1f5aa0")
    rng = random.Random(3)
    for y in range(h):
        if y < horizon:
            c = lerp(sky_top, sky_low, y / horizon)
        else:
            c = lerp(sea_far, sea_near, (y - horizon) / (h - horizon))
        for x in range(w):
            px[x, y] = c
    for y in range(horizon + 2, h, 3):  # bands of slightly darker sea (depth, read at a glance)
        for x in range(w):
            if (x // 7 + y // 3) % 5 == 0:
                px[x, y] = lerp(px[x, y], hexc("#163f78"), 0.25)
    for x in range(w):  # the horizon's thin bright line
        px[x, horizon] = hexc("#d8f0ff")
    d = ImageDraw.Draw(img)
    d.ellipse((w - 62, 12, w - 38, 36), fill=hexc("#fff3b8"))  # the sun
    d.ellipse((w - 58, 16, w - 42, 32), fill=hexc("#ffffff"))
    for _ in range(6):  # far islands on the horizon
        x = rng.randrange(0, w)
        d.ellipse((x - 14, horizon - 3, x + 14, horizon + 3), fill=hexc("#6f9fc4"))
    return img


def clouds(w: int, h: int) -> Image.Image:
    img = Image.new("RGBA", (w * 2, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    rng = random.Random(9)
    for i in range(9):
        cx, cy = (i * w * 2) // 9 + rng.randrange(0, 30), rng.randrange(14, 46)
        for dx, dy, r in ((0, 0, 9), (-10, 3, 7), (11, 3, 7), (4, -4, 7)):
            d.ellipse((cx + dx - r, cy + dy - r * 0.7, cx + dx + r, cy + dy + r * 0.7), fill=hexc("#ffffff", 230))
        d.rectangle((cx - 17, cy + 2, cx + 18, cy + 5), fill=hexc("#e6f2fb", 230))
    return img


def glint(w: int, h: int, horizon: int, land: Image.Image) -> Image.Image:
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = img.load()
    mask = land.load()
    rng = random.Random(5)
    for _ in range(70):
        x, y = rng.randrange(0, w - 4), rng.randrange(horizon + 4, h)
        if mask[x, y] or mask[min(w - 1, x + 3), y]:
            continue
        for i in range(rng.choice((2, 3, 4))):
            px[x + i, y] = hexc("#e6f6ff", 220)
    return img


def slime_hill(w: int, h: int) -> dict[str, Image.Image]:
    horizon = 64
    rng = random.Random(1)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # ---- the land: sand all round, grass on top, a big soft hill at the back ----
    land = Image.new("L", (w, h), 0)
    for cx, cy, rx, ry in ((160, 124, 148, 46), (70, 118, 62, 40), (250, 112, 64, 42), (160, 100, 110, 36)):
        blob(land, cx, cy, rx, ry)
    grass = Image.new("L", (w, h), 0)
    for cx, cy, rx, ry in ((160, 120, 140, 40), (70, 114, 56, 34), (250, 108, 58, 36), (160, 96, 104, 32)):
        blob(grass, cx, cy, rx, ry)
    img.paste(hexc("#e3cf8c"), mask=land)
    img.paste(hexc("#5fae4f"), mask=grass)
    px = img.load()
    lm, gm = land.load(), grass.load()
    for y in range(h):  # shading: grass lighter at the top, a wet dark sand edge, a white foam line on the water
        for x in range(w):
            if gm[x, y]:
                px[x, y] = lerp(hexc("#79c463"), hexc("#4f9a41"), min(1, (y - 60) / 110))
                if rng.random() < 0.06:
                    px[x, y] = hexc("#8bd471")
            elif lm[x, y]:
                if y + 1 < h and not lm[x, y + 1] or (y + 2 < h and not lm[x, y + 2]):
                    px[x, y] = hexc("#b9a466")
                elif rng.random() < 0.08:
                    px[x, y] = hexc("#efe0a8")
            elif y > horizon and any(0 <= x + dx < w and 0 <= y + dy < h and lm[x + dx, y + dy] for dx, dy in ((0, -1), (1, 0), (-1, 0), (0, -2))):
                px[x, y] = hexc("#ffffff", 200)
    # the hill (Slime Hill itself): a darker dome at the back with its slimes
    hill = Image.new("L", (w, h), 0)
    blob(hill, 165, 86, 64, 22)
    hm = hill.load()
    for y in range(h):
        for x in range(w):
            if hm[x, y] and gm[x, y]:
                px[x, y] = lerp(hexc("#86cf6c"), hexc("#3f8a36"), min(1, (y - 64) / 34 + (x - 140) / 260))
    d = ImageDraw.Draw(img)
    for sx, sy, c in ((150, 76, "#7cdc7c"), (172, 72, "#5fcf8a"), (188, 80, "#9be07a"), (140, 86, "#62c96f")):
        d.ellipse((sx - 5, sy - 4, sx + 5, sy + 4), fill=hexc(c), outline=PLUM)  # a slime
        d.point([(sx - 2, sy - 1), (sx + 2, sy - 1)], fill=PLUM)
        d.point([(sx - 3, sy - 3)], fill=hexc("#ffffff"))
    # paths of trodden sand joining the spots
    for (x0, y0), (x1, y1) in (((182, 156), (178, 140)), ((178, 140), (120, 132)), ((120, 132), (70, 118)),
                               ((178, 140), (200, 118)), ((200, 118), (240, 104)), ((120, 132), (90, 104))):
        steps = max(abs(x1 - x0), abs(y1 - y0))
        for i in range(steps + 1):
            x, y = round(x0 + (x1 - x0) * i / steps), round(y0 + (y1 - y0) * i / steps)
            d.rectangle((x - 2, y - 1, x + 2, y + 1), fill=hexc("#c9a77e"))
    # ---- the pond (the shore spot), with a jetty ----
    d.ellipse((28, 120, 84, 150), fill=hexc("#2f72b5"), outline=hexc("#b9a466"))
    d.ellipse((32, 123, 80, 146), fill=hexc("#3f8fd6"))
    for x, y in ((40, 130), (58, 136), (68, 128)):
        d.line((x, y, x + 4, y), fill=hexc("#8cc6f2"))
    d.rectangle((76, 132, 92, 135), fill=hexc("#a0713f"), outline=hexc("#5e3a1e"))
    stamp(img, "bush", 30, 124)
    # ---- the grove: a cluster of trees at the back left, bigger at the back ----
    for tx, ty in sorted([(34, 96), (48, 88), (62, 94), (78, 86), (92, 96), (44, 108), (70, 106), (100, 108), (56, 80)], key=lambda p: p[1]):
        stamp(img, "tree", tx, ty + 4)  # back to front, so the nearer trees overlap the farther
    for tx, ty in ((40, 112), (86, 112)):
        stamp(img, "bush", tx, ty)
    # ---- the quarry: a grey cliff cut into the right, rocks and ore, the minecart ----
    d.polygon([(214, 108), (222, 74), (250, 66), (284, 70), (300, 96), (296, 116), (260, 120)], fill=hexc("#6d6a73"), outline=PLUM)
    d.polygon([(222, 74), (250, 66), (284, 70), (276, 78), (244, 76)], fill=hexc("#8a8790"))
    for y in range(80, 116, 6):
        d.line((230, y, 290, y + rng.randrange(-2, 3)), fill=hexc("#57535e"))
    d.polygon([(232, 112), (240, 88), (270, 86), (284, 112)], fill=hexc("#3d3a42"))  # the pit
    for rx, ry, kind in ((246, 104, "rock"), (262, 100, "ore"), (274, 110, "rock"), (254, 114, "ore"), (238, 112, "rock")):
        stamp(img, kind, rx, ry)
    stamp(img, "minecart", 226, 122)
    # ---- the town: houses on the slope, the anvil and the workbench in front ----
    for hx, hy in ((132, 122), (156, 114), (196, 122)):
        for dx in (0, 16):
            stamp(img, "house", hx + dx, hy)
    stamp(img, "anvil", 159, 145)
    stamp(img, "workbench", 181, 145)
    # ---- the farm: rows of soil in a fence, the sign ----
    d.rectangle((96, 142, 140, 160), fill=hexc("#7a5534"))
    for y in range(144, 160, 4):
        d.line((98, y, 138, y), fill=hexc("#5e3d22"))
        for x in range(100, 138, 6):
            d.point((x, y - 1), fill=hexc("#7cc65e"))
    d.rectangle((94, 140, 142, 162), outline=hexc("#c49a62"))
    stamp(img, "farm", 100, 142)
    # ---- the dock and a little boat ----
    d.rectangle((174, 150, 188, 176), fill=hexc("#a0713f"), outline=hexc("#5e3a1e"))
    for y in range(152, 176, 4):
        d.line((175, y, 187, y), fill=hexc("#7d5130"))
    d.polygon([(192, 168), (212, 168), (208, 175), (196, 175)], fill=hexc("#8f3a2b"), outline=PLUM)
    d.line((202, 150, 202, 168), fill=hexc("#5e3a1e"))
    d.polygon([(203, 152), (213, 164), (203, 164)], fill=hexc("#f2f2f2"), outline=PLUM)
    # flowers and bushes dotted about the grass
    for _ in range(40):
        x, y = rng.randrange(20, 300), rng.randrange(96, 160)
        if gm[x, y] and px[x, y][1] > 120 and rng.random() < 0.6:
            c = rng.choice(("#e88fc0", "#f2d36b", "#ffffff", "#9ad1ff"))
            d.point([(x, y), (x + 1, y), (x, y - 1)], fill=hexc(c))
    return {"back": back(w, h, horizon), "clouds": clouds(w, h), "glint": glint(w, h, horizon, land), "island": img}


PAINTERS = {"slime_hill": slime_hill}


def main() -> None:
    with open(ROOT / "configs" / "islands.toml", "rb") as f:
        islands = tomllib.load(f).get("island", {})
    for area, spec in islands.items():
        painter = PAINTERS.get(area)
        if painter is None:
            print(f"  {area}: no painter yet (skipped)")
            continue
        out = OUT / area
        out.mkdir(parents=True, exist_ok=True)
        for name, layer in painter(spec["width"], spec["height"]).items():
            layer.save(out / f"{name}.png")
        print(f"  {area} -> {out}")


if __name__ == "__main__":
    main()
