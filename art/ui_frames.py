"""9-slice pixel frames for the app's UI (panels, buttons, tiles, menus), drawn in code in the 16-colour palette (docs/UI.md).

    .venv/bin/python -m art.ui_frames [--sheet]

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


def _new() -> tuple[Image.Image, ImageDraw.ImageDraw]:
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    return im, ImageDraw.Draw(im)


def _box(d, x0, y0, x1, y1, c):
    d.rectangle([x0, y0, x1, y1], fill=c)


def _notched(d, x0, y0, x1, y1, c, notch=1):
    """A filled rectangle with its four corner pixels cut (the pixel-art 'rounded' corner)."""
    _box(d, x0 + notch, y0, x1 - notch, y1, c)
    _box(d, x0, y0 + notch, x1, y1 - notch, c)


def _frame(d, outer, hi, mid, lo, inner, fill):
    """The shared chunky frame: 1px outline, a 2px bevel (lit top/left, shaded bottom/right), 1px inner outline, fill."""
    _notched(d, 0, 0, S - 1, S - 1, outer)
    _notched(d, 1, 1, S - 2, S - 2, mid)
    d.line([(2, 1), (S - 3, 1)], fill=hi); d.line([(2, 2), (S - 3, 2)], fill=hi)
    d.line([(1, 2), (1, S - 3)], fill=hi); d.line([(2, 2), (2, S - 3)], fill=hi)
    d.line([(2, S - 2), (S - 2, S - 2)], fill=lo); d.line([(3, S - 3), (S - 3, S - 3)], fill=lo)
    d.line([(S - 2, 2), (S - 2, S - 2)], fill=lo); d.line([(S - 3, 3), (S - 3, S - 3)], fill=lo)
    _notched(d, 3, 3, S - 4, S - 4, inner)
    _notched(d, 4, 4, S - 5, S - 5, fill)


def _stud(d, ox, oy, c_hi, c, c_lo):
    """A 5x5 diamond-ish corner stud, lit from the top-left."""
    pts = {(2, 0): c_hi, (1, 1): c_hi, (2, 1): c, (3, 1): c, (0, 2): c_hi, (1, 2): c, (2, 2): c, (3, 2): c, (4, 2): c_lo,
           (1, 3): c, (2, 3): c_lo, (3, 3): c_lo, (2, 4): c_lo}
    for (x, y), col in pts.items():
        d.point((ox + x, oy + y), fill=col)
        d.point((ox + x, oy + y), fill=col)


def panel(ornate: bool) -> Image.Image:
    im, d = _new()
    _frame(d, C[0], C[5], C[3], C[1], C[0], C[2])
    if ornate:
        for ox, oy in ((0, 0), (S - 5, 0), (0, S - 5), (S - 5, S - 5)):  # a brass nail in each corner
            _stud(d, ox, oy, C[15], C[6], C[4])  # a brass nail
        # the frame behind the stud is cut so it reads as an overlay
    return im


def button(kind: str) -> Image.Image:
    """kind: 'raised', 'pressed', 'primary' (gold)."""
    im, d = _new()
    if kind == "raised":
        _frame(d, C[0], C[6], C[4], C[2], C[3], C[4])
    elif kind == "primary":
        _frame(d, C[0], C[15], C[8], C[9], C[9], C[8])
    else:  # pressed: the bevel flips, so it looks pushed in
        _frame(d, C[0], C[2], C[2], C[5], C[0], C[1])
    return im


def _shade(hexcol: str, k: float) -> str:
    r, g, b = (int(hexcol[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % (int(r * k), int(g * k), int(b * k))


def tile(tier: int) -> Image.Image:
    """An item slot in its tier's colour: a dark well inside a bevelled frame (lit top/left, shaded bottom/right) of that colour."""
    t = TIER[tier - 1]
    im, d = _new()
    _frame(d, C[0], _shade(t, 1.0), _shade(t, 0.75), _shade(t, 0.45), C[0], C[2])
    return im


def menu() -> Image.Image:
    """A pop-up menu / expandable header: a lighter bevel with a palm-green top rule."""
    im, d = _new()
    _frame(d, C[0], C[6], C[5], C[2], C[0], C[3])
    d.line([(4, 4), (S - 5, 4)], fill=C[11]); d.line([(5, 5), (S - 6, 5)], fill=C[8])
    return im


def nine_slice(src: Image.Image, w: int, h: int) -> Image.Image:
    """Build a w x h frame (each at least 2K) from the 24x24 source: corners as drawn, edges and centre stretched."""
    out = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    xs, ys = [0, K, S - K, S], [0, K, h - K + (S - K) - (S - K), 0]
    cols = [(0, K, 0, K), (K, S - K, K, w - K), (S - K, S, w - K, w)]  # (src0, src1, dst0, dst1)
    rows = [(0, K, 0, K), (K, S - K, K, h - K), (S - K, S, h - K, h)]
    for sy0, sy1, dy0, dy1 in rows:
        for sx0, sx1, dx0, dx1 in cols:
            if dx1 <= dx0 or dy1 <= dy0:
                continue  # a frame exactly 2K wide or tall has no stretch part
            piece = src.crop((sx0, sy0, sx1, sy1)).resize((dx1 - dx0, dy1 - dy0), Image.NEAREST)
            out.paste(piece, (dx0, dy0))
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
    for name, im in frames.items():
        im.save(out / f"{name}.png")
    print("exported", len(frames), "frames to", out)


if __name__ == "__main__":
    if "--export" in sys.argv:
        export(Path(__file__).parent.parent / "app" / "public" / "ui")
    if "--sheet" in sys.argv:
        sheet(Path(__file__).parent / "out" / "sheets" / "ui_frames.png")
