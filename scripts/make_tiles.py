"""Draw the world tileset: 16x16 pixel tiles -> app/public/art/tiles/<id>.png (one per configs/world.toml tile, plus the player).

    .venv/bin/python -m scripts.make_tiles

Style (the make-emoji skill): light from the top-left, 3-4 tone ramps, a plum outline on objects, ground tiles seamless (no outline,
speckles only) so they tile. Each tile is seeded by its id, so a re-run draws the same pixels. A placeholder set: redraw any tile later.
"""

import random
from pathlib import Path

from PIL import Image

OUT = Path(__file__).resolve().parents[1] / "app" / "public" / "art" / "tiles"
PLUM = (46, 28, 44, 255)
N = 16


def hexc(h: str) -> tuple[int, int, int, int]:
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)


def ramp(*hexes: str) -> list[tuple]:
    return [hexc(h) for h in hexes]  # dark .. light


class Tile:
    def __init__(self, seed: str, w: int = N, h: int = N):
        self.w, self.h = w, h
        self.img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        self.px = self.img.load()
        self.rng = random.Random(seed)

    def put(self, x: int, y: int, c) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            self.px[x, y] = c

    def fill(self, c) -> None:
        for y in range(N):
            for x in range(N):
                self.px[x, y] = c

    def speckle(self, colors: list, amount: float) -> None:
        for y in range(N):
            for x in range(N):
                if self.rng.random() < amount:
                    self.px[x, y] = self.rng.choice(colors)

    def rect(self, x0, y0, x1, y1, c) -> None:
        for y in range(y0, y1 + 1):
            for x in range(x0, x1 + 1):
                self.put(x, y, c)

    def ellipse(self, cx, cy, rx, ry, r: list) -> None:
        """A shaded blob: lit top-left, dark bottom-right (r = dark..light)."""
        for y in range(N):
            for x in range(N):
                dx, dy = (x + 0.5 - cx) / rx, (y + 0.5 - cy) / ry
                d = dx * dx + dy * dy
                if d <= 1:
                    light = -(dx + dy) * 0.6 + (1 - d) * 0.5  # top-left lighter
                    i = 0 if light < -0.25 else 1 if light < 0.15 else 2 if light < 0.5 else 3
                    self.px[x, y] = r[min(i, len(r) - 1)]

    def outline(self) -> None:
        """The plum outline around every filled pixel (objects only)."""
        src = self.img.copy().load()
        for y in range(self.h):
            for x in range(self.w):
                if src[x, y][3] == 0 and any(
                    0 <= x + dx < self.w and 0 <= y + dy < self.h and src[x + dx, y + dy][3] > 0 for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                ):
                    self.px[x, y] = PLUM

    def save(self, name: str) -> None:
        OUT.mkdir(parents=True, exist_ok=True)
        self.img.save(OUT / f"{name}.png")


# ---- ground ------------------------------------------------------------------------------------------------------
def ground(name: str, base: str, specks: list[str], amount: float) -> None:
    t = Tile(name)
    t.fill(hexc(base))
    t.speckle([hexc(s) for s in specks], amount)
    t.save(name)


def grass(name: str, base: str, dark: str, light: str, tufts: int, blade: int = 2) -> None:
    """Grass: a base with soft dark patches and little lit tufts (two-pixel blades, light on the left), seamless."""
    t = Tile(name)
    t.fill(hexc(base))
    t.speckle([hexc(dark)], 0.07)
    for _ in range(tufts):
        x, y = t.rng.randrange(0, 15), t.rng.randrange(blade, 16)
        for i in range(blade):
            t.put(x, y - i, hexc(light))
        t.put(x + 1, y, hexc(dark))
    t.save(name)


def path_tile(name: str) -> None:
    t = Tile(name)
    t.fill(hexc("#b8946a"))
    t.speckle([hexc("#a5825a"), hexc("#c9a77e")], 0.16)
    for _ in range(4):  # pebbles: a lit top, a dark underside
        x, y = t.rng.randrange(1, 14), t.rng.randrange(1, 14)
        t.put(x, y, hexc("#e0c9a0"))
        t.put(x + 1, y, hexc("#cdb08a"))
        t.put(x, y + 1, hexc("#8d6c48"))
        t.put(x + 1, y + 1, hexc("#8d6c48"))
    t.save(name)


def water(name: str, base: str, light: str, dark: str) -> None:
    t = Tile(name)
    t.fill(hexc(base))
    for y in range(N):  # soft bands of deeper water, so it never reads as flat
        if (y // 4) % 2:
            for x in range(N):
                if (x + y) % 3 == 0:
                    t.put(x, y, hexc(dark))
    for _ in range(3):  # wave crests: a bright dash with a dark trough under it
        x, y = t.rng.randrange(1, 11), t.rng.randrange(1, 14)
        t.rect(x, y, x + 3, y, hexc(light))
        t.put(x + 4, y + 1, hexc(light))
        t.rect(x + 1, y + 1, x + 3, y + 1, hexc(dark))
    t.save(name)


def cliff(name: str) -> None:
    """Rock wall: big blocks with a lit top edge and a dark seam, seamless."""
    t = Tile(name)
    r = ramp("#26232b", "#3d3a42", "#57535e", "#726d7a")
    t.fill(r[1])
    for by, off in ((0, 0), (8, 4)):  # two courses of blocks, offset like brickwork
        for bx in range(-off, 16, 8):
            t.rect(bx + 1, by + 1, bx + 6, by + 1, r[3])
            t.rect(bx + 1, by + 2, bx + 6, by + 5, r[2])
            t.rect(bx, by + 7, bx + 7, by + 7, r[0])
            t.rect(bx + 7, by, bx + 7, by + 7, r[0])
    t.speckle([r[1]], 0.06)
    t.save(name)


def planks(name: str) -> None:
    t = Tile(name)
    r = ramp("#5e3a1e", "#7d5130", "#a0713f", "#c08d55")
    for y in range(N):
        board = y // 4
        for x in range(N):
            t.px[x, y] = r[0] if y % 4 == 3 else r[2] if (x + board * 5) % 16 else r[1]
    for y in range(0, N, 4):
        t.rect(0, y, 15, y, r[3])
    t.save(name)


# ---- objects -----------------------------------------------------------------------------------------------------
def tree(name: str, size: float = 1.0) -> None:
    """A round canopy built from leaf clusters (each lit top-left), a dark underside, a trunk with a shadowed side and roots."""
    t = Tile(name)
    leaf = ramp("#1f4d1c", "#2f6b2a", "#4a9a40", "#7cc65e")
    bark = ramp("#3b2414", "#5a3a20", "#7d5534")
    if size >= 1:
        t.rect(6, 10, 9, 14, bark[1])
        t.rect(6, 10, 6, 14, bark[2])
        t.rect(9, 10, 9, 14, bark[0])
        t.put(5, 14, bark[1])
        t.put(10, 14, bark[0])
        t.ellipse(8, 7, 6.6, 5.6, leaf)
        for cx, cy, r in ((5.5, 5, 2.6), (10, 4.5, 2.6), (8, 3, 2.4), (11, 8, 2.2), (5, 8.5, 2.2)):
            t.ellipse(cx, cy, r, r * 0.9, leaf)
        for x in range(3, 14):  # the shade under the canopy
            if t.px[x, 11][3] and t.px[x, 11] != bark[1]:
                t.put(x, 11, leaf[0])
        t.put(6, 3, hexc("#b6e88a"))  # a sun-catch
    else:
        t.ellipse(8, 10, 6.2, 4.6, leaf)
        for cx, cy in ((5.5, 9), (10.5, 9.5), (8, 8)):
            t.ellipse(cx, cy, 2.4, 2.1, leaf)
        for x, y in ((5, 10), (10, 9), (8, 12), (12, 11)):
            t.put(x, y, hexc("#e0475a"))  # berries
            t.put(x, y - 1, hexc("#ff9aa6"))
    t.outline()
    t.save(name)


def rock(name: str, ore: bool = False) -> None:
    t = Tile(name)
    stone = ramp("#4d4a54", "#6d6a73", "#8a8790", "#aeabb4")
    t.ellipse(8, 9.5, 6.6, 5.4, stone)
    t.ellipse(5.5, 7.5, 3, 2.6, stone)  # a second boulder makes a lumpier silhouette
    t.rect(8, 8, 8, 10, stone[0])  # a crack
    t.put(9, 11, stone[0])
    t.rect(3, 13, 13, 13, stone[0])
    if ore:
        gold = ramp("#8a5a1c", "#c9a04a", "#f2d36b", "#fff3b8")
        for x, y in ((5, 8), (9, 7), (10, 11), (6, 11)):
            t.put(x, y, gold[1])
            t.put(x + 1, y, gold[2])
            t.put(x, y - 1, gold[3])
    t.outline()
    t.save(name)


def flowers(name: str) -> None:
    t = Tile(name)
    for x, y, c in ((4, 5, "#e88fc0"), (10, 4, "#f2d36b"), (7, 10, "#ffffff"), (12, 11, "#e88fc0"), (3, 12, "#9ad1ff")):
        t.put(x, y + 1, hexc("#2f6b2a"))
        for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, -1)):
            t.put(x + dx, y + dy - 1, hexc(c))
    t.save(name)  # no outline: flowers are ground decoration you walk over


def fence(name: str) -> None:
    t = Tile(name)
    r = ramp("#7a5a30", "#a07a45", "#c49a62", "#e0bd86")
    t.rect(1, 6, 14, 7, r[2])
    t.rect(1, 11, 14, 12, r[1])
    for x in (3, 12):
        t.rect(x, 3, x + 1, 14, r[3])
        t.rect(x + 1, 4, x + 1, 14, r[1])
    t.outline()
    t.save(name)


def house(name: str) -> None:
    t = Tile(name)
    roof = ramp("#6e2a1f", "#8f3a2b", "#b5523b", "#d8735a")
    wall = ramp("#a08668", "#c8ad8a", "#e6d2b0")
    t.rect(1, 1, 14, 7, roof[2])
    t.rect(1, 1, 14, 1, roof[3])
    t.rect(1, 7, 14, 7, roof[0])
    t.rect(2, 8, 13, 14, wall[1])
    t.rect(2, 8, 13, 8, wall[0])
    t.rect(4, 10, 6, 12, hexc("#4b7fbf"))  # window
    t.rect(9, 10, 11, 14, hexc("#5e3a1e"))  # door
    t.save(name)  # a house is drawn per tile, so a block of H tiles reads as a building


def anvil(name: str) -> None:
    t = Tile(name)
    r = ramp("#26262e", "#3a3a45", "#5a5a68", "#8a8a9a")
    t.rect(3, 5, 13, 7, r[2])
    t.rect(3, 5, 13, 5, r[3])
    t.rect(1, 5, 3, 6, r[2])
    t.rect(6, 8, 10, 10, r[1])
    t.rect(4, 11, 12, 13, r[1])
    t.rect(4, 13, 12, 13, r[0])
    t.outline()
    t.save(name)


def workbench(name: str) -> None:
    t = Tile(name)
    r = ramp("#5e3a1e", "#8b5a2b", "#b07a44", "#d29e66")
    t.rect(1, 5, 14, 7, r[2])
    t.rect(1, 5, 14, 5, r[3])
    t.rect(2, 8, 3, 14, r[1])
    t.rect(12, 8, 13, 14, r[1])
    t.rect(5, 3, 9, 4, hexc("#8a8a9a"))  # a saw on top
    t.outline()
    t.save(name)


def farm_sign(name: str) -> None:
    t = Tile(name)
    r = ramp("#7a5a30", "#a07a45", "#d9b25a", "#f0d58a")
    t.rect(7, 9, 8, 14, r[1])
    t.rect(2, 3, 13, 9, r[2])
    t.rect(2, 3, 13, 3, r[3])
    t.rect(4, 5, 5, 7, hexc("#4a9a40"))  # a sprout on the sign
    t.rect(8, 6, 11, 7, hexc("#7a5534"))
    t.outline()
    t.save(name)


def cave(name: str) -> None:
    t = Tile(name)
    t.ellipse(8, 9, 7, 6.5, ramp("#3d3a42", "#57535e", "#726d7a", "#8d8896"))
    t.ellipse(8, 11, 4, 4, [hexc("#0e0c12")] * 4)
    t.outline()
    t.save(name)


def forest_path(name: str) -> None:
    t = Tile(name)
    leaf = ramp("#163a14", "#1e4a1b", "#2f6b2a", "#4a9a40")
    t.ellipse(3, 7, 3.5, 7, leaf)
    t.ellipse(13, 7, 3.5, 7, leaf)
    t.rect(6, 2, 10, 15, hexc("#b8946a"))
    t.rect(7, 2, 9, 5, hexc("#0e1a0c"))  # the dark way in
    t.save(name)


def dock(name: str) -> None:
    t = Tile(name)
    r = ramp("#4a2e18", "#6b4a2a", "#8f6640")
    t.rect(1, 1, 14, 14, r[1])
    for y in (1, 5, 9, 13):
        t.rect(1, y, 14, y, r[2])
    for x, y in ((1, 0), (13, 0), (1, 14), (13, 14)):
        t.rect(x, y, x + 1, y + 1, r[0])  # posts
    t.rect(6, 4, 9, 10, hexc("#f2f2f2"))  # a little sail
    t.rect(7, 4, 7, 12, r[0])
    t.outline()
    t.save(name)


def person(name: str, shirt: str, hair: str = "#5e3a1e") -> None:
    t = Tile(name)
    skin = hexc("#f2d0a4")
    t.rect(6, 2, 9, 3, hexc(hair))
    t.rect(6, 4, 9, 6, skin)
    t.put(7, 5, PLUM)
    t.put(9, 5, PLUM)
    t.rect(5, 7, 10, 11, hexc(shirt))
    t.rect(5, 7, 10, 7, tuple(min(255, c + 40) for c in hexc(shirt)[:3]) + (255,))
    t.rect(6, 12, 7, 14, hexc("#3a3a55"))
    t.rect(8, 12, 9, 14, hexc("#3a3a55"))
    t.outline()
    t.save(name)


def minecart(name: str) -> None:
    """A cart heaped with ore on two wheels: where the quarry's pack is banked."""
    t = Tile(name)
    wood = ramp("#4a2e18", "#6b4a2a", "#8f6640", "#b08456")
    iron = ramp("#2e2e38", "#4a4a55", "#6e6e7c")
    t.rect(2, 7, 13, 12, wood[2])
    t.rect(2, 7, 13, 7, wood[3])
    t.rect(2, 12, 13, 12, wood[0])
    t.rect(13, 7, 13, 12, wood[1])
    for x in (2, 7, 13):
        t.rect(x, 7, x, 12, iron[1])  # iron bands
    t.ellipse(8, 6, 5.5, 2.6, ramp("#4d4a54", "#6d6a73", "#8a8790", "#aeabb4"))  # the heap
    for x, y in ((6, 5), (9, 4), (11, 6)):
        t.put(x, y, hexc("#f2d36b"))
    for cx in (4.5, 11.5):
        t.ellipse(cx, 13.5, 1.8, 1.8, [iron[0], iron[1], iron[2], iron[2]])
    t.outline()
    t.save(name)


def ladder(name: str, up: bool) -> None:
    t = Tile(name)
    r = ramp("#7a5a30", "#d4a15a", "#e8c27a")
    if not up:
        t.rect(2, 2, 13, 13, hexc("#0e0c12"))  # a hole
    t.rect(4, 1, 5, 14, r[1])
    t.rect(10, 1, 11, 14, r[1])
    for y in range(3, 14, 3):
        t.rect(4, y, 11, y, r[2])
    t.outline()
    t.save(name)


# ---- characters: 16x24, 4 directions x (idle, step, step, act) ----------------------------------------------------------------
CW, CH = 16, 24
DIRS = ("down", "left", "right", "up")
FRAMES = ("idle", "walk1", "walk2", "act")
SKIN = ramp("#a8684a", "#d99a72", "#f2c29a")


def _shade(c, k: float):
    return tuple(max(0, min(255, round(v * k))) for v in c[:3]) + (255,)


def _char(seed: str, d: str, frame: str, look: dict) -> Image.Image:
    """One frame, drawn facing right for the side views (left is the mirror). Light from the top-left."""
    side = d in ("left", "right")
    t = Tile(f"{seed}:{d}:{frame}", CW, CH)
    hair, tunic, pants = hexc(look["hair"]), hexc(look["tunic"]), hexc(look["pants"])
    boot = hexc("#4a2e18")
    lit, dim = (lambda c: _shade(c, 1.22)), (lambda c: _shade(c, 0.72))
    step = {"walk1": 1, "walk2": -1}.get(frame, 0)
    oy = 1
    # legs (under the tunic) and boots
    if side:
        front, back = (9 + step, 6 - step) if step else (8, 6)
        for x, col in ((back, dim(pants)), (front, pants)):
            t.rect(x, 18 + oy, x + 1, 20 + oy, col)
            t.rect(x, 21 + oy, x + 2 if x == front else x + 1, 21 + oy, boot)
    else:
        for x, lift in ((5, 1 if step < 0 else 0), (9, 1 if step > 0 else 0)):
            t.rect(x, 18 + oy, x + 1, 20 + oy - lift, pants if x == 5 else dim(pants))
            t.rect(x, 21 + oy - lift, x + 1, 21 + oy - lift, boot)
    # body (a tunic with a belt), lit left, dim right
    bx0, bx1 = (5, 10) if side else (4, 11)
    t.rect(bx0, 11 + oy, bx1, 17 + oy, tunic)
    t.rect(bx0, 11 + oy, bx0, 17 + oy, lit(tunic))
    t.rect(bx1, 11 + oy, bx1, 17 + oy, dim(tunic))
    t.rect(bx0, 15 + oy, bx1, 15 + oy, hexc("#5e3a1e"))
    t.put((bx0 + bx1) // 2, 15 + oy, hexc("#e3b04a"))  # buckle
    # arms
    if frame == "act":  # the tool swung up over the shoulder (side: held out in front)
        if side:
            t.rect(9, 12 + oy, 13, 13 + oy, tunic)
            t.rect(14, 12 + oy, 14, 13 + oy, SKIN[1])
            t.rect(14, 6 + oy, 14, 14 + oy, hexc("#7d5534"))
            t.rect(13, 5 + oy, 15, 7 + oy, hexc("#9aa0ab"))
        else:
            t.rect(12, 6 + oy, 13, 12 + oy, tunic)
            t.rect(12, 5 + oy, 13, 5 + oy, SKIN[1])
            t.rect(13, 1 + oy, 13, 6 + oy, hexc("#7d5534"))
            t.rect(12, 0 + oy, 14, 1 + oy, hexc("#9aa0ab"))
            t.rect(3, 11 + oy, 3, 14 + oy, dim(tunic))
            t.rect(3, 15 + oy, 3, 16 + oy, SKIN[0])
    elif side:
        ax = 8 + step
        t.rect(ax, 11 + oy, ax + 1, 15 + oy, lit(tunic))
        t.rect(ax, 16 + oy, ax + 1, 16 + oy, SKIN[1])
    else:
        for x, swing in ((3, step), (12, -step)):
            end = 16 + oy - (1 if swing > 0 else 0)
            t.rect(x, 11 + oy, x, end - 2, lit(tunic) if x == 3 else dim(tunic))
            t.rect(x, end - 1, x, end, SKIN[1] if x == 3 else SKIN[0])
    # head
    if side:
        t.rect(6, 4 + oy, 11, 10 + oy, SKIN[1])
        t.rect(6, 4 + oy, 6, 10 + oy, SKIN[2])
        t.rect(5, 2 + oy, 11, 4 + oy, hair)
        t.rect(5, 5 + oy, 7, 9 + oy, hair)  # the back of the head
        t.put(12, 7 + oy, SKIN[1])  # nose
        t.put(10, 7 + oy, PLUM)  # eye
        t.put(11, 9 + oy, SKIN[0])
    else:
        t.rect(5, 4 + oy, 10, 10 + oy, SKIN[1])
        t.rect(5, 4 + oy, 5, 10 + oy, SKIN[2])
        t.rect(10, 5 + oy, 10, 10 + oy, SKIN[0])
        t.rect(4, 2 + oy, 11, 4 + oy, hair)
        t.rect(4, 5 + oy, 4, 8 + oy, hair)
        t.rect(11, 5 + oy, 11, 8 + oy, dim(hair))
        t.put(5, 2 + oy, lit(hair))
        if d == "up":
            t.rect(5, 4 + oy, 10, 10 + oy, hair)
            t.rect(5, 4 + oy, 5, 10 + oy, lit(hair))
        else:
            t.put(6, 7 + oy, PLUM)
            t.put(9, 7 + oy, PLUM)
            t.put(6, 6 + oy, hexc("#ffffff"))
            t.put(9, 6 + oy, hexc("#ffffff"))
            t.rect(7, 9 + oy, 8, 9 + oy, SKIN[0])  # mouth
    if look.get("beard") and d != "up":
        b = hexc(look["beard"])
        if side:
            t.rect(8, 8 + oy, 11, 11 + oy, b)
        else:
            t.rect(5, 9 + oy, 10, 11 + oy, b)
            t.rect(7, 9 + oy, 8, 9 + oy, SKIN[0])
    hat = look.get("hat")
    if hat == "wide":  # a fisher's wide brim
        c = hexc("#c9a35a")
        t.rect(2, 4 + oy, 13, 4 + oy, dim(c))
        t.rect(5, 1 + oy, 10, 3 + oy, c)
        t.rect(5, 3 + oy, 10, 3 + oy, hexc("#6b4a2a"))
    elif hat == "beanie":
        c = hexc("#c0504d")
        t.rect(4, 1 + oy, 11, 3 + oy, c)
        t.rect(4, 4 + oy, 11, 4 + oy, lit(c))
        t.put(7, 0 + oy, hexc("#f2f2f2"))
    elif hat == "helmet":  # a miner's helmet with its lamp
        c = hexc("#e3b04a")
        t.rect(4, 1 + oy, 11, 3 + oy, c)
        t.rect(3, 4 + oy, 12, 4 + oy, dim(c))
        t.put(5, 1 + oy, lit(c))
        if d != "up":
            lx = 11 if side else 7
            t.rect(lx, 2 + oy, lx + 1, 3 + oy, hexc("#fff3b8"))
    t.outline()
    img = t.img
    return img.transpose(Image.FLIP_LEFT_RIGHT) if d == "left" else img


def character(name: str, look: dict, portrait: str | None = None) -> None:
    """A sheet: rows down, left, right, up; columns idle, walk1, walk2, act. `portrait` also saves the head and shoulders as a
    16x16 tile (the talk box shows it)."""
    sheet = Image.new("RGBA", (CW * len(FRAMES), CH * len(DIRS)), (0, 0, 0, 0))
    for row, d in enumerate(DIRS):
        for col, frame in enumerate(FRAMES):
            sheet.paste(_char(name, d, frame, look), (col * CW, row * CH))
    (OUT.parent / "chars").mkdir(parents=True, exist_ok=True)
    sheet.save(OUT.parent / "chars" / f"{name}.png")
    if portrait:
        _char(name, "down", "idle", look).crop((0, 0, 16, 16)).save(OUT / f"{portrait}.png")


PEOPLE = {
    "player": {"hair": "#e3b04a", "tunic": "#3f8fd6", "pants": "#3a3a55"},
    "old_fisher": {"hair": "#b9b4ad", "tunic": "#4f8a8b", "pants": "#4a4560", "beard": "#d8d3cc", "hat": "wide"},
    "woodcutter": {"hair": "#6b4423", "tunic": "#5f8f3a", "pants": "#5a4632", "beard": "#6b4423", "hat": "beanie"},
    "miner": {"hair": "#2e2a2e", "tunic": "#8a6a4a", "pants": "#3d3a42", "hat": "helmet"},
}


def main() -> None:
    grass("grass", "#5fae4f", "#539e44", "#7cc65e", tufts=6)
    grass("tall_grass", "#4a9a40", "#3a8432", "#6cba54", tufts=16, blade=3)
    ground("sand", "#e3cf8c", ["#d4bd74", "#efe0a8"], 0.15)
    path_tile("path")
    ground("soil", "#7a5534", ["#664528", "#8d6642"], 0.25)
    ground("stone_floor", "#6d6a73", ["#5e5b64", "#7e7a85"], 0.2)
    water("water", "#3f8fd6", "#8cc6f2", "#2f72b5")
    water("deep_water", "#2a5fa8", "#5f94d6", "#1d4785")
    planks("planks")
    cliff("cliff")
    tree("tree")
    tree("bush", 0.4)
    rock("rock")
    rock("ore", ore=True)
    flowers("flowers")
    fence("fence")
    house("house")
    anvil("anvil")
    workbench("workbench")
    farm_sign("farm")
    cave("cave")
    forest_path("forest_path")
    forest_path("exit")  # the way back out of a wild (the same trail, for now)
    dock("dock")
    person("npc", "#c0504d")
    person("player", "#3f8fd6", hair="#e3b04a")
    minecart("minecart")
    ladder("ladder_down", up=False)
    ladder("ladder_up", up=True)
    for who, look in PEOPLE.items():
        character(who, look, portrait=None if who == "player" else f"npc_{who}")
    print(f"tiles -> {OUT}, characters -> {OUT.parent / 'chars'}")


if __name__ == "__main__":
    main()
