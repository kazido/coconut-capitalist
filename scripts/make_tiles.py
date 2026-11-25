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
    def __init__(self, seed: str):
        self.img = Image.new("RGBA", (N, N), (0, 0, 0, 0))
        self.px = self.img.load()
        self.rng = random.Random(seed)

    def put(self, x: int, y: int, c) -> None:
        if 0 <= x < N and 0 <= y < N:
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
        for y in range(N):
            for x in range(N):
                if src[x, y][3] == 0 and any(
                    0 <= x + dx < N and 0 <= y + dy < N and src[x + dx, y + dy][3] > 0 for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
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


def water(name: str, base: str, light: str, dark: str) -> None:
    t = Tile(name)
    t.fill(hexc(base))
    for _ in range(3):  # little wave dashes
        x, y = t.rng.randrange(1, 12), t.rng.randrange(1, 15)
        t.rect(x, y, x + 2, y, hexc(light))
        t.put(x + 1, y + 1, hexc(dark))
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


def cliff(name: str) -> None:
    t = Tile(name)
    r = ramp("#26232b", "#3d3a42", "#57535e", "#726d7a")
    t.fill(r[1])
    for _ in range(5):  # rock faces: a lit top edge and a dark bottom edge
        x, y, w = t.rng.randrange(0, 12), t.rng.randrange(0, 13), t.rng.randrange(3, 6)
        t.rect(x, y, x + w, y, r[3])
        t.rect(x, y + 1, x + w, y + 2, r[2])
        t.rect(x, y + 3, x + w, y + 3, r[0])
    t.save(name)


# ---- objects -----------------------------------------------------------------------------------------------------
def tree(name: str, size: float = 1.0) -> None:
    t = Tile(name)
    leaf = ramp("#1f4d1c", "#2f6b2a", "#4a9a40", "#7cc65e")
    bark = ramp("#4a2e18", "#6b4423")
    if size >= 1:
        t.rect(7, 10, 8, 14, bark[1])
        t.rect(8, 11, 8, 14, bark[0])
        t.ellipse(8, 6.5, 6, 5.5, leaf)
    else:
        t.ellipse(8, 10, 6, 4.5, leaf)
        for x, y in ((5, 9), (10, 8), (8, 11)):
            t.put(x, y, hexc("#e0475a"))  # berries
    t.outline()
    t.save(name)


def rock(name: str, ore: bool = False) -> None:
    t = Tile(name)
    t.ellipse(8, 9, 6.5, 5.5, ramp("#4d4a54", "#6d6a73", "#8a8790", "#aeabb4"))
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


def main() -> None:
    ground("grass", "#5fae4f", ["#4f9a41", "#72c25e"], 0.12)
    ground("tall_grass", "#4a9a40", ["#3a8432", "#6cba54", "#2f6b2a"], 0.3)
    ground("sand", "#e3cf8c", ["#d4bd74", "#efe0a8"], 0.15)
    ground("path", "#b8946a", ["#a5825a", "#c9a77e"], 0.18)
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
    ladder("ladder_down", up=False)
    ladder("ladder_up", up=True)
    print(f"tiles -> {OUT}")


if __name__ == "__main__":
    main()
