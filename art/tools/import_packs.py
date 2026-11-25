"""Cut game-ready art out of the downloaded third-party pixel packs and write it into the app.

    .venv/bin/python -m art.tools.import_packs [--from "~/Downloads/pixel art packs"]

1. Unzips each pack into art/packs/<pack>/ (git-ignored: the packs' own licences forbid re-sharing them as-is).
2. Crops the pieces the game uses and writes them as small PNGs under app/public/ (these ARE committed):
     fantasy_ [version 2.0] (forest)  -> app/public/art/tiles/{grass,tall_grass,water,deep_water,tree,bush,rock,ore}.png
                                         (+ tree_autumn/tree_pine/ore_* variants to swap in by editing PICKS below)
     PixelRPGCursors_Lite             -> app/public/ui/cursor_wait.png, cursor_attack.png
     DarkAgesUi_v1.0                  -> the whole UI skin: app/public/ui/{panel,menu,panel_ornate,button*,tile_1-7,dark_panel,dark_parchment}.png
Re-running overwrites those files. scripts/make_tiles.py still draws the old procedural tiles if you want them back.
"""
from __future__ import annotations

import argparse
import zipfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
PACKS = ROOT / "art" / "packs"
PUBLIC = ROOT / "app" / "public"
T = 16
GRASS = (139, 145, 80, 255)  # the forest pack's ground colour
LEAF = (112, 164, 78, 255)

# (column, row, tiles wide, tiles tall) in the pack's 16px grid: forest_.png (terrain) and forest_ [resources].png (objects)
TERRAIN = {"plain": (2, 3), "tuft_a": (10, 1), "tuft_b": (11, 1), "tuft_c": (10, 3), "water": (4, 7)}
PICKS = {
    "tree": (1, 1, 1, 2),  # olive round tree (16x32; the world draws tall art growing upward from its tile)
    "tree_autumn": (2, 1, 1, 2),
    "tree_pine": (6, 1, 1, 2),
    "bush": (1, 3, 1, 1),
    "rock": (4, 3, 1, 1),
    "ore": (6, 3, 1, 1),  # the gold-flecked rock
    "ore_red": (5, 3, 1, 1),
    "ore_blue": (6, 4, 1, 1),
    "rock_cracked": (5, 4, 1, 1),
}


def unzip(zip_path: Path, dest: Path) -> None:
    """Extract one pack into its own new folder (zipfile refuses path tricks like ../ in member names)."""
    if dest.exists():
        return
    dest.mkdir(parents=True)
    with zipfile.ZipFile(zip_path) as z:
        z.extractall(dest)


def crop(im: Image.Image, col: int, row: int, w: int = 1, h: int = 1) -> Image.Image:
    return im.crop((col * T, row * T, (col + w) * T, (row + h) * T)).convert("RGBA")


def save(im: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    im.save(path)
    print("wrote", path.relative_to(ROOT))


def paste(dst: Image.Image, tile: Image.Image, dx: int, dy: int) -> None:
    """Stamp a tile offset by (dx, dy) (negative is fine; whatever falls outside is clipped), keeping transparency."""
    dst.paste(tile, (dx, dy), tile)


def darken(im: Image.Image, k: float) -> Image.Image:
    px = im.copy()
    px.putdata([(int(r * k), int(g * k), int(b * k), a) for r, g, b, a in px.getdata()])
    return px


def fantasy(pack: Path) -> None:
    base = next(pack.glob("fantasy_ [[]version 2.0[]]")) / "forest_"
    terrain = Image.open(base / "forest_.png")
    res = Image.open(base / "forest_ [resources].png")
    tiles = PUBLIC / "art" / "tiles"

    plain = crop(terrain, *TERRAIN["plain"])
    grass = plain.copy()
    paste(grass, crop(terrain, *TERRAIN["tuft_a"]), 3, 2)  # one sparse tuft keeps it from being flat
    save(grass, tiles / "grass.png")
    tall = plain.copy()
    for i, key in enumerate(("tuft_a", "tuft_b", "tuft_c", "tuft_a", "tuft_b")):
        paste(tall, crop(terrain, *TERRAIN[key]), (i * 5) % 11 - 3, (i * 7) % 10 - 3)
    save(tall, tiles / "tall_grass.png")
    water = crop(terrain, *TERRAIN["water"])
    save(water, tiles / "water.png")
    save(darken(water, 0.72), tiles / "deep_water.png")

    for name, (c, r, w, h) in PICKS.items():
        im = crop(res, c, r, w, h)
        if name in ("tree", "bush"):  # the olive leaves are exactly the grass colour, so they vanish into it: lift them to a fresh green
            im.putdata([LEAF if p == GRASS else p for p in im.getdata()])
        save(im, tiles / f"{name}.png")


def cursors(pack: Path) -> None:
    src = next(pack.glob("32"))
    save(Image.open(src / "UI_Cursor_Wait_01_32.png").convert("RGBA"), PUBLIC / "ui" / "cursor_wait.png")
    save(Image.open(src / "UI_Cursor_Attack_32.png").convert("RGBA"), PUBLIC / "ui" / "cursor_attack.png")


TIER_COLOURS = ["#bdab8f", "#60bf5b", "#4a8cc0", "#a272c8", "#dcc47c", "#d98a2f", "#c92e34"]  # T1..T7 (the --r1..--r7 tokens)
FILLS = [(0x2E, 0x32, 0x2A), (0x16, 0x1D, 0x1D), (0x15, 0x20, 0x2F), (0x0E, 0x13, 0x16)]  # the pack's dark centres: never recoloured


def recolour_border(im: Image.Image, hexcol: str) -> Image.Image:
    """Repaint a frame's tan rim in `hexcol`, keeping its light/dark shading (the dark fills and transparency stay as they are)."""
    r0, g0, b0 = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    out = im.copy()
    px = out.load()
    for y in range(out.height):
        for x in range(out.width):
            r, g, b, a = px[x, y]
            if a == 0 or (r, g, b) in FILLS:
                continue
            k = (0.299 * r + 0.587 * g + 0.114 * b) / 150  # 150 = the pack's mid tan (#9f8873) brightness
            px[x, y] = (min(255, int(r0 * k)), min(255, int(g0 * k)), min(255, int(b0 * k)), a)
    return out


def dark_ui(pack: Path) -> None:
    """The whole app skin (docs/UI.md): 9-slice frames in app/public/ui, used by styles.css through border-image."""
    sheet = Image.open(next(pack.glob("*/32x32-Tilesheet.png"))).convert("RGBA")
    ui = PUBLIC / "ui"
    save(sheet.crop((0, 0, 96, 96)), ui / "dark_panel.png")  # the big ornate frame (dialogue box), 32px slices
    save(sheet.crop((96, 0, 192, 96)), ui / "dark_parchment.png")  # parchment sheet for notes / quest text
    panel = sheet.crop((194, 101, 222, 128))  # charcoal-black with a tan rim and notched corners (28x27, 12px slices)
    grey = sheet.crop((226, 101, 254, 128))  # the same rim over lighter charcoal
    save(panel, ui / "panel.png")
    save(grey, ui / "menu.png")  # closed expandables
    save(recolour_border(panel, "#dcc47c"), ui / "panel_ornate.png")  # gold rim: an open expandable
    save(grey, ui / "button.png")  # 8px slices
    save(panel, ui / "button_pressed.png")  # darker: pressed and text fields
    blue = sheet.crop((256, 101, 288, 128))  # blue and gold; wipe its crest (it would stretch across a wide button) with the plain rim beside it
    for x in range(8, 24):
        for y in range(0, 8):
            blue.putpixel((x, y), blue.getpixel((7, y)))
    save(blue, ui / "button_primary.png")
    for i, col in enumerate(TIER_COLOURS, 1):
        save(recolour_border(grey, col), ui / f"tile_{i}.png")  # inventory tiles: the rim is the tier colour


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", default="~/Downloads/pixel art packs")
    src = Path(ap.parse_args().src).expanduser()
    for zip_name, folder, fn in (
        ("fantasy_ [version 2.0].zip", "fantasy", fantasy),
        ("PixelRPGCursors_Lite.zip", "cursors", cursors),
        ("DarkAgesUi_v1.0.zip", "dark_ages_ui", dark_ui),
    ):
        zp = src / zip_name
        if not zp.exists():
            print("missing", zp)
            continue
        dest = PACKS / folder
        unzip(zp, dest)
        fn(dest)


if __name__ == "__main__":
    main()
