"""9-slice pixel frames for the app's UI (panels, buttons, tiles, menus), drawn in code in the 16-colour palette (docs/UI.md).

    .venv/bin/python -m art.tools.ui_frames [--sheet]

Each frame is a 24x24 source: 8px corners, 8px edges (stretched), 8px centre. `nine_slice` builds any size from it. --sheet writes a
review sheet to art/out/sheets/ui_frames.png (4x). Light comes from the top-left, outline is c0, like the item art.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

C = ["#1f1410", "#2b1d16", "#3d2a1e", "#5a3d28", "#7a5436", "#a07a4c", "#c9a56a", "#f4e4bc", "#f0b323", "#d9712b", "#c4382f", "#4fa84a", "#2f8f9e", "#8f5bb0", "#7fd1c8", "#e8c98a"]
TIER = [C[6], C[11], C[12], C[13], C[8], C[9], C[10]]  # T1..T7 (the --r1..--r7 tokens)
S = 24  # source size
K = 8  # slice


def _shade(hexcol: str, k: float) -> str:
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % (min(255, int(r * k)), min(255, int(g * k)), min(255, int(b * k)))


def wood_frame(size: int, band: int, wood: str, fill: str, radius: int = 7, nails: bool = True, lip: str | None = C[1]) -> Image.Image:
    """A wooden plank frame drawn pixel by pixel: a dark outline, a `band`-px plank of flat wood with grain lines (a 1px highlight on
    the top/left, a 1px shade on the bottom/right, no mitred bevel), then an inner lip (`lip` colour, 2px; None = no lip) and the fill.
    Corners are stair-stepped (a rounded plank) with a brass nail in each. Grain runs along each edge, so the slices stretch cleanly."""
    im = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = im.load()
    hi, grain, shade = _shade(wood, 1.3), _shade(wood, 0.84), _shade(wood, 0.62)
    last = size - 1
    rgb = lambda c: tuple(int(c[i:i + 2], 16) for i in (1, 3, 5)) + (255,)
    for y in range(size):
        for x in range(size):
            dx = max(radius - x, x - (last - radius), 0)
            dy = max(radius - y, y - (last - radius), 0)
            if dx or dy:
                d = radius - ((dx * dx + dy * dy) ** 0.5)
                d = int(d + 0.5) if d >= 0 else -1
            else:
                d = min(x, y, last - x, last - y)
            if d < 0:
                continue
            on_lit = (x + y) < last
            if d == 0:
                col = C[0]
            elif d <= band:
                col = wood
                if d == 1 and on_lit:
                    col = hi
                elif d == band and not on_lit:
                    col = shade
                elif d in (3, 5) and band >= 5 and d != band:
                    col = grain
            elif lip is not None and d == band + 1:
                col = C[0]
            elif lip is not None and d == band + 2:
                col = lip
            else:
                col = fill
            px[x, y] = rgb(col)
    if nails:  # 3x3 brass nail heads in the corners, with a lit top-left pixel
        n = band - 1
        for cx, cy in ((n, n), (last - n - 2, n), (n, last - n - 2), (last - n - 2, last - n - 2)):
            for ox in range(3):
                for oy in range(3):
                    if (ox, oy) in ((0, 0), (2, 0), (0, 2), (2, 2)):
                        continue
                    px[cx + ox, cy + oy] = rgb(C[15] if (ox, oy) == (1, 0) or (ox, oy) == (0, 1) else C[6] if (ox, oy) != (2, 1) and (ox, oy) != (1, 2) else C[4])
            px[cx + 1, cy + 1] = rgb(C[6])
    return im


# each: (image, slice). Panels/menus/tiles are thick (slice 12); buttons and inputs thin (slice 8).
def panel(ornate: bool = False):
    return wood_frame(32, 6, C[3], C[2], nails=ornate), 12


def menu():
    return wood_frame(32, 6, C[4], C[3], nails=False, lip=C[11]), 12  # a palm-green lip


def tile(tier: int):
    return wood_frame(32, 5, C[3], C[2], radius=5, nails=False, lip=TIER[tier - 1]), 12  # a wood slot with a tier-coloured lip


def button(kind: str):
    if kind == "primary":
        return wood_frame(24, 4, C[8], C[8], radius=4, nails=False, lip=None), 8
    if kind == "pressed":
        return wood_frame(24, 4, C[2], C[1], radius=4, nails=False, lip=None), 8
    return wood_frame(24, 4, C[4], C[4], radius=4, nails=False, lip=None), 8


def nine_slice(src_k: tuple[Image.Image, int], w: int, h: int) -> Image.Image:
    """Build a w x h frame from the source: corners as drawn, edges and centre stretched."""
    src, k = src_k
    sz = src.width
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cols = [(0, k, 0, k), (k, sz - k, k, w - k), (sz - k, sz, w - k, w)]
    rows = [(0, k, 0, k), (k, sz - k, k, h - k), (sz - k, sz, h - k, h)]
    for sy0, sy1, dy0, dy1 in rows:
        for sx0, sx1, dx0, dx1 in cols:
            if dx1 <= dx0 or dy1 <= dy0:
                continue
            out.paste(src.crop((sx0, sy0, sx1, sy1)).resize((dx1 - dx0, dy1 - dy0), Image.NEAREST), (dx0, dy0))
    return out


def sheet(path: Path) -> None:
    """Everything is drawn at 1x (the app's pixel size) onto a canvas, then the whole canvas is scaled 3x with nearest-neighbour."""
    W, H = 330, 280
    im = Image.new("RGBA", (W, H), C[1])
    d = ImageDraw.Draw(im)

    def put(frame, x, y, w, h):
        im.alpha_composite(nine_slice(frame, w, h), (x, y))

    d.text((6, 3), "PANEL plain / ornate", fill=C[7]); put(panel(False), 6, 14, 70, 44); put(panel(True), 86, 14, 70, 44)
    d.text((170, 3), "BUTTONS", fill=C[7])
    for i, k in enumerate(("raised", "pressed", "primary")):
        put(button(k), 170, 14 + i * 20, 70, 18)
    d.text((250, 66), "MENU", fill=C[7]); put(menu(), 250, 14, 70, 44)
    d.text((6, 70), "TILES T1..T7", fill=C[7])
    for t in range(1, 8):
        put(tile(t), 6 + (t - 1) * 44, 82, 40, 40)
    d.text((6, 130), "IN CONTEXT", fill=C[7])
    put(panel(True), 6, 142, 150, 104)
    for i in range(3):
        put(menu(), 14, 150 + i * 28, 134, 24)
        d.text((22, 158 + i * 28), ("MONEY", "GIVE ITEM", "SKILL LEVEL")[i], fill=C[8])
    put(panel(False), 166, 142, 156, 134)
    for r in range(2):
        for c in range(3):
            put(tile(1 + (r * 3 + c) % 7), 176 + c * 48, 150 + r * 48, 40, 40)
    put(button("primary"), 176, 250, 64, 18); put(button("raised"), 248, 250, 64, 18)
    d.text((198, 255), "GIVE", fill=C[0]); d.text((262, 255), "CANCEL", fill=C[7])
    path.parent.mkdir(parents=True, exist_ok=True)
    im.resize((W * 4, H * 4), Image.NEAREST).save(path)
    print("wrote", path)


def export(out: Path) -> None:
    """The frames the app uses, as 24x24 PNGs (CSS border-image, slice 8): app/public/ui/."""
    out.mkdir(parents=True, exist_ok=True)
    frames = {"panel": panel(False), "panel_ornate": panel(True), "button": button("raised"), "button_pressed": button("pressed"),
              "button_primary": button("primary"), "menu": menu(), **{f"tile_{t}": tile(t) for t in range(1, 8)}}
    for name, (im, _k) in frames.items():
        im.save(out / f"{name}.png")
    print("exported", len(frames), "frames to", out)


if __name__ == "__main__":
    if "--export" in sys.argv:
        export(Path(__file__).resolve().parents[2] / "app" / "public" / "ui")
    if "--sheet" in sys.argv:
        sheet(Path(__file__).resolve().parents[1] / "out" / "sheets" / "ui_frames.png")
