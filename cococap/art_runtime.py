"""Runtime renderer for smithed tool and weapon images (pure Python + Pillow; no discord, no art/ imports).

Reads cococap/assets/tool_layers.json, written by `python art/gen/tool_layers.py --export`.
Each art has 3 recolourable layers (base, trim, accent), each with its own tier 1..8. A tool has only 2 parts (base, trim) and a weapon
2 (core on the base layer, binding on the trim layer): callers pass the Trim/Binding tier for the accent layer.
"""
import io
import json
from pathlib import Path

from PIL import Image

_DATA_PATH = Path(__file__).resolve().parent / "assets" / "tool_layers.json"
_OUTLINE = (0x2A, 0x1E, 0x2A, 255)
_DATA: dict | None = None
CACHE_DIR = Path("data/tool_images")  # tests point this at a temp folder (tests/conftest.py)


def _data() -> dict:
    global _DATA
    if _DATA is None:
        _DATA = json.loads(_DATA_PATH.read_text(encoding="utf-8"))
    return _DATA


def _palette(base: int, trim: int, accent: int) -> dict[str, tuple[int, int, int, int]]:
    """Letter -> RGBA; same mapping as art/gen/tool_layers.py palette()."""
    tiers = _data()["tiers"]

    def rgba(hex_code: str) -> tuple[int, int, int, int]:
        h = hex_code.lstrip("#")
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16), 255)

    pal = {}
    pal.update(zip("PpqQ", (rgba(c) for c in tiers[str(base)]), strict=True))
    pal.update(zip("HhkK", (rgba(c) for c in tiers[str(trim)]), strict=True))
    pal.update(zip("Aa", (rgba(c) for c in tiers[str(accent)][1:3]), strict=True))
    pal.update((letter, rgba(c)) for letter, c in _data().get("fixed", {}).items())  # the same at every tier (wand orb, staff crystal...)
    return pal


def _check_tier(name: str, tier: int) -> None:
    top = len(_data()["tiers"])  # 8: a part's tier is its rarity, 8 = Celestial
    if not isinstance(tier, int) or not 1 <= tier <= top:
        raise ValueError(f"{name} tier must be 1..{top}, got {tier!r}")


def _draw(kind: str, base: int, trim: int, accent: int, scale: int) -> bytes:
    rows = _data()["kinds"][kind]
    pal = _palette(base, trim, accent)
    h, w = len(rows), len(rows[0])
    opaque = [[ch in pal for ch in row] for row in rows]

    def touches(y: int, x: int) -> bool:
        for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < h and 0 <= nx < w and opaque[ny][nx]:
                return True
        return False

    # 16x16 grid with a 1px outline, placed on an 18x18 canvas (1px transparent border).
    img = Image.new("RGBA", (w + 2, h + 2), (0, 0, 0, 0))
    for y, row in enumerate(rows):
        for x, ch in enumerate(row):
            if ch in pal:
                img.putpixel((x + 1, y + 1), pal[ch])
            elif touches(y, x):
                img.putpixel((x + 1, y + 1), _OUTLINE)
    img = img.resize((img.width * scale, img.height * scale), Image.NEAREST)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def has_kind(kind: str) -> bool:
    """Whether this kind has layered art to render (the 4 tools and the 12 weapon types)."""
    return kind in _data()["kinds"]


def render_tool(
    kind: str,
    base: int,
    trim: int,
    accent: int,
    scale: int = 8,
    cache_dir: Path | None | str = "default",
) -> bytes:
    """Return PNG bytes for a tool of `kind` with the given base/trim/accent tiers.

    Results are cached as <cache_dir>/<kind>_<base><trim><accent>_x<scale>.png; cache_dir=None disables caching.
    """
    if kind not in _data()["kinds"]:
        raise ValueError(f"unknown tool kind {kind!r}")
    _check_tier("base", base)
    _check_tier("trim", trim)
    _check_tier("accent", accent)

    if cache_dir == "default":
        cache_dir = CACHE_DIR
    path = None
    if cache_dir is not None:
        path = Path(cache_dir) / f"{kind}_{base}{trim}{accent}_x{scale}.png"
        if path.exists():
            return path.read_bytes()
    png = _draw(kind, base, trim, accent, scale)
    if path is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png)
    return png
