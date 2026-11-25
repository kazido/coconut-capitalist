"""Smithing part icons: one drawing per part type (Base, Trim, Accent), tinted by tier with the shared TIERS ramps.

24 emoji: part_<type>_t<n>, n = 1..8 (docs/plans/tools-smithing.md, Art). Parts are items like any other, so each
sits in the rarity frame (art/fx/rarity_style.py) of its rarity, and a part's tier IS its rarity (1 Common .. 8 Celestial). Every part uses the 4 letters P p q Q
(light -> dark) = TIERS[n], so a tier-3 part has exactly the colour a tier-3 head or handle has on a tool.
  base    an ingot block: the working end a tool is forged from
  trim    a wrapped grip: what you hold
  accent  a cut gem: the small finishing piece (RETIRED 2026-11-23: tools are Base + Trim now; the drawing and
          art/sprites/parts.toml entries are kept on purpose in case the owner brings it back. No item uses it.)
  core    a bare blade blank: the working end of a weapon (blade / limbs / crystal / face)
  binding a bladeless hilt: what holds a weapon together (grip / string / strap)
Run: python art/gen/part_icons.py art/sprites/parts.toml
"""
import math
import sys

sys.path.insert(0, ".")
from art.draw import Canvas  # noqa: E402
from art.gen.tool_layers import TIERS, grab, poly  # noqa: E402



def drawings():
    c = Canvas()
    out = {}

    # Base: an ingot seen from the front-left. Top face lightest, front face mid, the right side in shadow.
    c.fill(poly([(2, 8), (10, 8), (10, 12), (2, 12)]), "p")
    c.fill(poly([(2, 8), (5, 5), (13, 5), (10, 8)]), "P")
    c.fill(poly([(10, 8), (13, 5), (13, 9), (10, 12)]), "Q")
    for x in range(3, 10):
        c.put(x, 11, "q")  # the bottom edge of the front face, in shade
    for x in range(6, 11):
        c.put(x, 6, "p")  # a cast groove along the top, so it reads as an ingot, not a box
    out["base"] = keep_edge(grab(c))

    # Trim: a 2px grip running bottom-left to top-right, wrapped in bands, with a darker cap at each end.
    r = math.sqrt(0.5)
    for y in range(16):
        for x in range(16):
            u = (x - 7.5 - (y - 7.5)) * r  # along the grip, toward the top-right
            w = (x - 7.5 + (y - 7.5)) * r  # across it, toward the bottom-right
            cap = abs(u) > 4.6
            if abs(u) > 6.2 or abs(w) > (2.0 if cap else 1.5):
                continue
            if cap:
                ch = "p" if w < -0.8 else ("q" if w < 0.6 else "Q")  # wider end caps (ferrules), lit on the top-left
            else:
                band = int(math.floor((u + 6) / 1.5)) % 2  # the wrap: light and dark turns
                lit = w < -0.4
                ch = ("P" if lit else "p") if band == 0 else ("p" if lit else "q")
                if w > 0.9:
                    ch = "Q"  # the shadowed underside
            c.put(x, y, ch)
    out["trim"] = keep_edge(grab(c))

    # Accent: a cut gem. Crown (top) lit, table pixel brightest, pavilion split light/dark down the middle.
    c.fill(poly([(3, 7), (6, 4), (10, 4), (13, 7)]), "p")
    c.fill(poly([(6, 4), (10, 4), (9, 6), (7, 6)]), "P")
    c.fill(poly([(3, 7), (13, 7), (8, 13)]), "q")
    c.fill(poly([(3, 7), (8, 7), (8, 13)]), "p")
    for x in range(4, 13):
        c.put(x, 7, "Q" if x > 8 else "q")  # the girdle line between crown and pavilion
    c.put(7, 5, "P")
    out["accent"] = keep_edge(grab(c))

    # Core: a broad bare blade blank, point to the top-right, a thin tang at the bottom-left, no hilt (that is the binding's job).
    # Much wider than the trim grip and with a sharp point, so the two never read alike. Lit edge top-left, a dark fuller
    # down the middle, the far edge in shadow.
    for y in range(16):
        for x in range(16):
            u = (x - 7.5 - (y - 7.5)) * r
            w = (x - 7.5 + (y - 7.5)) * r
            if u < -6.2 or u > 7.2:
                continue
            if u < -3.4:  # the tang
                if abs(w) <= 0.5:
                    c.put(x, y, "q")
                continue
            half = 2.4 if u < 3.0 else 2.4 * (7.2 - u) / 4.2  # straight edges, then a long point
            if abs(w) > half:
                continue
            if u < -2.6:
                ch = "Q"  # the shoulder where the blade meets the tang
            elif w < -1.2:
                ch = "P"  # the lit cutting edge
            elif w < -0.3:
                ch = "p"
            elif w <= 0.5 and u < 3.5:
                ch = "q"  # the fuller
            elif w <= 1.4:
                ch = "p"
            else:
                ch = "Q"
            c.put(x, y, ch)
    out["core"] = keep_edge(grab(c))

    # Binding: a hilt with no blade: a crossguard at the top-right, a wrapped grip, a round pommel at the bottom-left.
    # Core + binding together make the weapon; the guard and pommel keep it from reading as the plain trim grip.
    for y in range(16):
        for x in range(16):
            u = (x - 7.5 - (y - 7.5)) * r
            w = (x - 7.5 + (y - 7.5)) * r
            ch = None
            if 1.8 <= u <= 3.2 and abs(w) <= 3.9:  # the crossguard, across the grip
                ch = "P" if u > 2.5 and w < 0 else ("p" if w < 1.8 else "Q")
                if abs(w) > 3.1:
                    ch = "p" if w < 0 else "Q"  # the guard tips
            elif 3.2 < u <= 4.6 and abs(w) <= 0.8:
                ch = "q"  # the stub of the tang socket, where the core slots in
            elif -3.6 <= u < 1.8 and abs(w) <= 1.1:  # the grip, wrapped in bands
                band = int(math.floor((u + 6) / 1.4)) % 2
                ch = ("p" if w < 0 else "q") if band == 0 else ("q" if w < 0 else "Q")
            elif math.hypot(u + 5.0, w) <= 1.75:  # the pommel
                ch = "P" if (u + 5.0 + w) < -0.6 else ("p" if (u + 5.0 + w) < 0.8 else "Q")
            if ch:
                c.put(x, y, ch)
    out["binding"] = keep_edge(grab(c))
    return out


def keep_edge(g):
    """Swap the darkest tone (Q) for q on the sprite's outer edge. The framed-item build strips near-black edge pixels as a
    baked-in outline (art/rarity_style.strip_dark_edge), and Q is near-black in tiers 1-3, 6 and 7 but not 4, 5 and 8,
    so without this the same drawing came out a different shape per tier."""
    def empty(x, y):
        return not (0 <= x < 16 and 0 <= y < 16) or g[y][x] == "."
    return [[("q" if ch == "Q" and any(empty(x + dx, y + dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))) else ch)
             for x, ch in enumerate(row)] for y, row in enumerate(g)]


def toml(sprites):
    lines = ["# Smithing part emoji, generated by art/gen/part_icons.py: edit that, never this file.", ""]
    for name, (g, ramp) in sprites.items():
        pal = dict(zip("PpqQ", ramp))
        used = {ch for row in g for ch in row if ch != "."}
        lines += [f"[{name}]", f"rarity = {name.rsplit('_t', 1)[1]}",
                  "palette = { " + ", ".join(f'{k} = "{v}"' for k, v in pal.items() if k in used) + " }",
                  "rows = ["] + [f'  "{"".join(r)}",' for r in g] + ["]", ""]
    return "\n".join(lines)


if __name__ == "__main__":
    grids = drawings()
    sprites = {f"part_{kind}_t{n}": (grids[kind], TIERS[n]) for kind in grids for n in TIERS}
    open(sys.argv[1], "w", encoding="utf-8").write(toml(sprites))
    print(" ".join(sprites))
