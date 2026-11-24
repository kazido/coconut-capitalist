"""A mastery path as a picture (pure Pillow; no discord): its upgrades as gems joined by a line, left to right.

Owned upgrades are lit gold, the next one glows teal when you can take it (a pale ring while it still needs a level or
points), later ones are dark. The last upgrade is the capstone, drawn bigger as a diamond. Drawn on a small pixel grid and
scaled up nearest-neighbour so it matches the game's pixel art. The words (names, levels, costs) stay in the message text.
"""
import io
from pathlib import Path

from PIL import Image

OWNED, READY, NEXT, LOCKED = "owned", "ready", "next", "locked"

_OUTLINE = (0x2E, 0x1C, 0x2C, 255)
# light -> dark ramps, lit from the top-left like every icon
_RAMPS = {
    OWNED: ((0xFF, 0xF0, 0xA0), (0xF0, 0xC0, 0x40), (0xC0, 0x88, 0x20), (0x7C, 0x54, 0x10)),
    READY: ((0xD8, 0xFF, 0xF4), (0x5C, 0xE8, 0xC8), (0x22, 0xA8, 0x90), (0x10, 0x60, 0x58)),
    NEXT: ((0xC8, 0xCE, 0xDA), (0x8A, 0x92, 0xA4), (0x5A, 0x60, 0x72), (0x38, 0x3C, 0x4A)),
    LOCKED: ((0x6A, 0x6E, 0x7C), (0x4C, 0x50, 0x5E), (0x38, 0x3A, 0x46), (0x26, 0x28, 0x32)),
}
_LINE_ON, _LINE_OFF = (0xF0, 0xC0, 0x40, 255), (0x4C, 0x50, 0x5E, 255)
_STEP, _H, _PAD = 18, 18, 7  # grid pixels between node centres, grid height, margin before the first node
CACHE_DIR = Path("data/mastery_images")  # tests point this at a temp folder (tests/conftest.py)


def _shade(img: Image.Image, mask, ramp, cx: float, cy: float, r: float) -> None:
    for y in range(img.height):
        for x in range(img.width):
            if not mask(x, y):
                continue
            light = -((x - cx) + (y - cy)) / (1.41 * r)
            i = 0 if light > 0.5 else 1 if light > -0.05 else 2 if light > -0.6 else 3
            img.putpixel((x, y), (*ramp[i], 255))


def _outline(img: Image.Image) -> Image.Image:
    out = img.copy()
    px = img.load()
    for y in range(img.height):
        for x in range(img.width):
            if px[x, y][3]:
                continue
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < img.width and 0 <= ny < img.height and px[nx, ny][3]:
                    out.putpixel((x, y), _OUTLINE)
                    break
    return out


def _draw(states: list[str]) -> Image.Image:
    n = len(states)
    w = _PAD * 2 + _STEP * (n - 1) + 1
    img = Image.new("RGBA", (w, _H), (0, 0, 0, 0))
    cy = _H // 2
    centres = [_PAD + i * _STEP for i in range(n)]
    for i in range(n - 1):  # the line between two nodes is lit once both ends are owned
        colour = _LINE_ON if states[i] == OWNED and states[i + 1] == OWNED else _LINE_OFF
        for x in range(centres[i], centres[i + 1] + 1):
            img.putpixel((x, cy), colour)
            img.putpixel((x, cy + 1), colour)
    for i, (cx, state) in enumerate(zip(centres, states, strict=True)):
        cap = i == n - 1
        r = 6.2 if cap else 4.6
        if cap:  # the capstone: a diamond
            def mask(x, y, cx=cx, r=r):
                return abs(x + 0.5 - cx - 0.5) + abs(y + 0.5 - cy - 0.5) <= r
        else:
            def mask(x, y, cx=cx, r=r):
                return (x + 0.5 - cx - 0.5) ** 2 + (y + 0.5 - cy - 0.5) ** 2 <= r * r
        if state == READY:  # a glow ring round the one you can take now
            ring = r + 1.6
            for y in range(_H):
                for x in range(max(0, cx - 9), min(w, cx + 10)):
                    d = abs(x - cx) + abs(y - cy) if cap else ((x - cx) ** 2 + (y - cy) ** 2) ** 0.5
                    if r + 0.6 < d <= ring:
                        img.putpixel((x, y), (0x5C, 0xE8, 0xC8, 140))
        _shade(img, mask, _RAMPS[state], cx + 0.5, cy + 0.5, r)
        if state in (OWNED, READY):  # a specular glint
            img.putpixel((cx - 2, cy - 2), (255, 255, 255, 255))
    return _outline(img)


def render_path(states: list[str], scale: int = 6, cache_dir: Path | None | str = "default") -> bytes:
    """PNG bytes of a path whose nodes are in `states` (OWNED / READY / NEXT / LOCKED, in path order).
    Cached as <cache_dir>/path_<states>_x<scale>.png (there are only a handful of possible pictures); cache_dir=None disables caching."""
    if not states or any(s not in _RAMPS for s in states):
        raise ValueError(f"bad node states {states!r}")
    if cache_dir == "default":
        cache_dir = CACHE_DIR
    path = None
    if cache_dir is not None:
        path = Path(cache_dir) / f"path_{''.join(s[0] for s in states)}_x{scale}.png"
        if path.exists():
            return path.read_bytes()
    img = _draw(states)
    img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    png = buf.getvalue()
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png)
    return png
