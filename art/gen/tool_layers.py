"""Smithed tools and weapons: one base drawing per kind, split into 3 recolourable layers (docs/plans/tools-smithing.md, Art).

A tool is 3 parts, one per layer, each coloured by its own tier from the one shared TIERS table
(palette letters, light -> dark):
  base    P p q Q   the working end: pick head, axe blade, rod reel, can body
  trim    H h k K   what you hold: handle, pole, can handle
  accent  A a       a small wrap, line or spout

`layers()` returns {kind: 16x16 letter grid}; `palette(b, t, a)` colours it for base/trim/accent tiers b/t/a.
The list emoji (tool_<kind>_t<n>) are all three parts at tier n; the bot's runtime renderer recolours the
same grids per tool. A part's tier is also its rarity (8 = Celestial). Run: python art/gen/tool_layers.py <out.toml> [preview]

`generic` writes the one list emoji per kind (tool_<kind>): a framed Common item in GENERIC tiers. Every smithed
tool shows that pixel emoji; its own colours and cosmetics only appear in the big runtime picture (art_runtime).
Run: python art/gen/tool_layers.py art/sprites/tools_generic.toml generic
"""
import math
import sys

sys.path.insert(0, ".")
from art.draw import Canvas, circ, ell, union  # noqa: E402

# One colour per tier, shared by every part, so a tier reads the same on a head, a handle or a wrap.
# Ramps are light -> dark; the accent (2 letters) uses the middle two shades.
TIERS = {
    1: ("#c89a64", "#a07444", "#76522e", "#4c341c"),  # wood
    2: ("#a49c8e", "#7c7468", "#575148", "#38342e"),  # stone (warm, dull)
    3: ("#c0cad8", "#8a96a8", "#5a6678", "#38404e"),  # iron (cool steel)
    4: ("#fff0a0", "#f0c040", "#c08820", "#7c5410"),  # gold
    5: ("#ffffff", "#e4f4f8", "#aed0dc", "#6e94a4"),  # platinum (bright, icy)
    6: ("#b8ffe0", "#48d8a0", "#20a070", "#106048"),  # emerald / crystal
    7: ("#d8b8ff", "#9860e0", "#6030a8", "#341864"),  # void
    8: ("#fffbe0", "#ffe680", "#58d8e8", "#2a7890"),  # celestial: starlight gold fading to sky cyan (incredibly rare)
}

# Colours that never follow a tier (the owner wants the magic the same on every wand, staff and tome; only the handle and its
# decoration change): M m n N = the glowing orb, crystal and gem, light -> dark; C c = a tome's page edges.
FIXED = {"M": "#f4fbff", "m": "#9ee6ff", "n": "#5a8cf0", "N": "#4430a0", "C": "#f6ecd2", "c": "#cbb58a"}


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


def diag(c, x0, y0, x1, ramp="hhkK"):
    """A 1px handle from bottom-left (x0, y0) up-right to x1, lighter toward the top."""
    n = x1 - x0
    for i in range(n + 1):
        c.put(x0 + i, y0 - i, ramp[min(3, (n - i) * 4 // (n + 1))])


def rot(tx, ty):
    """Coordinates along the handle (u: toward its top-right tip) and across it (w: toward the bottom-right) from point (tx, ty)."""
    r = math.sqrt(0.5)
    return lambda x, y: ((x - tx - (y - ty)) * r, (x - tx + (y - ty)) * r)


def rows(c, art):
    """Paint explicit pixel rows (16 strings of palette letters, '.' = leave as is) onto the canvas."""
    for y, row in enumerate(art):
        for x, ch in enumerate(row):
            if ch != ".":
                c.put(x, y, ch)


def grab(c):
    g = [row[:] for row in c.g]
    c.g = [["." for _ in range(16)] for _ in range(16)]
    return g


def tool_layers():
    c = Canvas()
    out = {}

    # Pickaxe: 1px diagonal handle, a curved two-pronged head across its top, a grip wrap at the bottom.
    diag(c, 2, 13, 10)
    # A crescent head over the handle top, like a classic game pickaxe: in handle coordinates (u along the handle,
    # w across it) its centre line is the arc u = BOW - CURVE * w^2, so the prongs sweep back toward the grip
    # without hooking in. Thick in the middle, tapering to sharp tips; symmetric in w so both prongs match.
    BOW, CURVE, SPAN = 0.6, 0.075, 6.6
    hu = rot(10, 5)

    def head(x, y):
        u, w = hu(x, y)
        if abs(w) > SPAN:
            return False
        half = 0.35 + 0.85 * (1 - (w / SPAN) ** 2)  # half-thickness: ~1.2 in the middle, ~0.35 at the tips
        return abs(u - (BOW - CURVE * w * w)) <= half
    c.shade(head, "PpqQ", 10, 5, 6)
    c.put(3, 12, "A")
    c.put(4, 11, "a")
    out["pickaxe"] = grab(c)

    # Axe: the same handle, a flared blade on the bow side and a small poll behind it.
    diag(c, 2, 13, 10)
    uw = rot(10, 5)

    def blade(x, y):  # flares out on the bottom-right side of the handle top
        u, w = uw(x, y)
        return 0.4 <= w <= 4.6 and -0.9 - 0.45 * w <= u <= 0.9 + 0.3 * w

    def poll(x, y):  # the blunt back of the head
        u, w = uw(x, y)
        return -2.2 <= w <= 0.4 and -0.8 <= u <= 0.8
    c.shade(blade, "PpqQ", 11, 3, 5)
    c.shade(poll, "pqQ", 8, 3, 3)
    c.put(3, 12, "A")
    c.put(4, 11, "a")
    out["axe"] = grab(c)

    # Rod: a long pole, the reel (primary) low on the pole, the line (accent) hanging from the tip to a bobber.
    diag(c, 2, 13, 12)
    c.shade(circ(5.5, 11.0, 1.45), "PpqQ", 5, 10, 2)
    c.put(5, 11, "Q")  # reel hub
    for y in range(3, 10):
        c.put(13, y, "a")
    c.put(13, 10, "A")
    c.put(13, 11, "A")
    out["rod"] = grab(c)

    # Watering can: a round-bellied body with a small rim (primary), a curved handle on the back (shaft), a long slender spout
    # rising from the belly to a rose (accent).
    c.shade(union(ell(6.8, 10.6, 4.2, 3.4), poly([(5, 6), (8.6, 6), (9, 8), (4.6, 8)])), "PpqQ", 5, 8, 6)
    for x in range(5, 9):
        c.put(x, 6, "q")  # rim
    for x, y in ((4, 5), (3, 5), (2, 6), (1, 7), (1, 8), (1, 9), (2, 10)):
        c.put(x, y, "h" if y < 8 else "k")
    for x, y in ((11, 11), (12, 10), (12, 9), (13, 8), (13, 7)):
        c.put(x, y, "a")
    for x, y in ((13, 6), (14, 6), (14, 5)):
        c.put(x, y, "A")
    out["can"] = grab(c)
    return out


def weapon_layers():
    """The 12 weapon types (configs/combat.toml [weapons.*]; "orb" is shown to players as the Tome): core = P p q Q (blade, prod,
    fork, cover, face, and the decoration on a wand or staff), binding = H h k K (grip, haft, handle, spine, rim, cuff), accent A a
    takes the binding's tier like a tool's accent takes the trim's. The wand's orb, the staff's crystal and the tome's gem use FIXED."""
    c = Canvas()
    out = {}


    # Sword: a 2px blade up-right (core), a crossguard across it and a grip down-left (binding), pommel (accent).
    blade = rot(13, 2)
    c.shade(lambda x, y: (lambda u, w: -9.6 <= u <= 0.4 and abs(w + 0.0) <= 0.75 + (0 if u < -0.6 else -0.6))(*blade(x, y)), "PpqQ", 9, 6, 5)
    for x, y in ((4, 8), (5, 9), (7, 11), (8, 12)):
        c.put(x, y, "h")
    c.put(6, 10, "H"); c.put(5, 8, "k"); c.put(8, 11, "k")
    diag(c, 3, 12, 5)
    c.put(2, 13, "A")
    out["sword"] = grab(c)

    # Battle axe: a long diagonal haft (binding) with a big double-bit head (core) across its top: two crescent blades with
    # bright cutting edges facing up-left and down-right, a wrap where head meets haft and a pommel cap (accent).
    C, r2 = (8.5, 7.5), math.sqrt(0.5)
    to = rot(*C)  # u: along the haft toward the top-right, w: across it toward the bottom-right

    def at(u, w):
        return (C[0] + (u + w) * r2, C[1] + (w - u) * r2)

    def blade(side):  # neck at the haft, fanning out to a slightly bowed cutting edge
        return poly([at(1.0, side * 0.9), at(3.3, side * 4.6), at(1.7, side * 5.5), at(0, side * 5.8), at(-1.7, side * 5.5),
                     at(-3.3, side * 4.6), at(-1.0, side * 0.9)])
    for y in range(16):
        for x in range(16):
            u, w = to(x + 0.5, y + 0.5)
            if -9.2 <= u <= 2.2 and abs(w) <= 0.75:  # haft, with a short spike above the head
                c.put(x, y, ("P" if w < -0.1 else "q") if u > 1.1 else ("H" if w < -0.1 else "k"))
            for side in (-1, 1):
                if blade(side)(x, y):
                    edge = abs(w) > 4.0
                    if side < 0:
                        c.put(x, y, "P" if edge else "p" if u > 0 else "q")
                    else:
                        c.put(x, y, "p" if edge else "q" if u > 0 else "Q")
    for x, y in ((7, 8), (8, 8), (8, 7), (9, 7)):  # wrap just under the head
        c.put(x, y, "A" if (x, y) == (8, 7) else "a")
    c.put(2, 13, "A"); c.put(3, 13, "a"); c.put(2, 12, "a")  # pommel
    out["battleaxe"] = grab(c)

    # Daggers: two short daggers crossed, blades up.
    for flip in (False, True):
        X = (lambda x: 15 - x) if flip else (lambda x: x)
        for i in range(5):  # blade
            x, y = X(6 + i), 8 - i
            c.put(x, y, "p" if i < 4 else "P")
            c.put(X(7 + i), 9 - i, "q")
        c.put(X(11), 3, "P")
        c.put(X(5), 8, "h"); c.put(X(6), 9, "H"); c.put(X(7), 10, "k")   # guard
        c.put(X(4), 10, "h"); c.put(X(3), 11, "k")  # grip
        c.put(X(2), 12, "A")
    out["daggers"] = grab(c)

    # Bow: limbs (core) in an arc bowing left, a taut string on the right (binding), a grip wrap (accent).
    for y in range(1, 15):
        t = (y - 7.5) / 7
        x = round(3.2 + 4.2 * t * t)
        r = "P" if y < 5 else "p" if y < 10 else "q"
        c.put(x, y, r)
        if abs(t) < 0.75:
            c.put(x + 1, y, "q" if y > 7 else "p")
    for y in range(2, 14):
        c.put(10, y, "h" if y < 8 else "k")
    c.put(9, 1, "H"); c.put(9, 14, "K")
    c.put(3, 7, "A"); c.put(3, 8, "a"); c.put(4, 7, "A"); c.put(4, 8, "a")
    out["bow"] = grab(c)

    # forward (core), the string pulled back from the prod tips to the latch (accent), a bolt resting on top.
    for x in range(3, 13):
        c.put(x, 8, "H" if x < 8 else "h")
        c.put(x, 9, "h" if x < 8 else "k")
    for x, y in ((1, 9), (2, 9), (1, 10), (2, 10), (3, 10), (2, 11), (3, 11)):
        c.put(x, y, "k" if y < 10 else "K")
    c.put(2, 8, "H"); c.put(6, 10, "K"); c.put(6, 11, "K")  # butt top, trigger
    for y in range(2, 15):
        t = (y - 8.5) / 6.5
        x = round(13.4 - 1.8 * t * t)
        c.put(x, y, "P" if y < 6 else "p" if y < 11 else "q")
        if abs(t) < 0.55:
            c.put(x - 1, y, "q")
    for x, y in ((11, 3), (10, 4), (10, 5), (9, 6), (9, 7), (10, 13), (10, 12), (9, 11), (9, 10)):
        c.put(x, y, "a")
    for x in range(6, 15):
        c.put(x, 7, "A" if x > 12 else "a")
    out["crossbow"] = grab(c)

    # Slingshot: a slender Y fork (core) with 2px prongs lit on the left, a band (accent) straight across the prong tops,
    # and a handle (binding) stepping down to the bottom-left.
    rows(c, [
        "................",
        "................",
        "................",
        "....Pq....Pq....",
        "....pAAAAAAq....",
        "....pq....pq....",
        "....pq....pq....",
        ".....pq..pQ.....",
        "......pqpQ......",
        ".......pq.......",
        ".......Hk.......",
        ".......hk.......",
        "......Hk........",
        "......hk........",
        ".....hK.........",
        "................"])
    out["sling"] = grab(c)

    # Wand: a slim handle (binding) with decorated bands and a little claw (core) holding the SAME glowing orb at every tier.
    diag(c, 3, 13, 9)
    c.put(2, 14, "K")
    for x, y in ((4, 12), (7, 9)):
        c.put(x, y, "p")
    c.put(5, 11, "P")
    c.put(9, 6, "q"); c.put(10, 7, "q"); c.put(8, 6, "p"); c.put(10, 8, "p")
    c.shade(circ(11.0, 4.5, 2.1), "mmnN", 11.0, 4.5, 2.1)
    c.put(10, 3, "M"); c.put(10, 4, "M")
    out["wand"] = grab(c)

    # holding the SAME slender crystal at every tier.
    diag(c, 1, 14, 9)
    c.put(3, 12, "p"); c.put(4, 11, "q")
    c.put(8, 7, "P"); c.put(9, 6, "p")
    c.put(8, 5, "p"); c.put(7, 6, "q")
    c.put(11, 7, "q"); c.put(10, 8, "q")
    cu = rot(11.2, 3.8)
    c.shade(lambda x, y: (lambda u, w: abs(w) <= 1.3 - abs(u) * 0.3 and abs(u) <= 3.6)(*cu(x, y)), "MmnN", 11, 3.6, 3)
    out["staff"] = grab(c)

    # Tome: a spellbook, cover (core) with a spine and corner caps (binding), cream page edges and the SAME glowing gem every tier.
    c.shade(poly([(4, 2), (13, 2), (13, 13), (4, 13)]), "PpqQ", 8.5, 7.5, 6)
    for x in range(5, 13):
        c.put(x, 13, "C" if x % 2 else "c")
    for y in range(3, 13):
        c.put(13, y, "c")
    for y in range(2, 14):
        c.put(3, y, "H" if y < 6 else "h" if y < 10 else "k")
        c.put(4, y, "h" if y < 6 else "k" if y < 10 else "K")
    for y in (4, 11):
        c.put(3, y, "K"); c.put(4, y, "K")
    for x, y in ((12, 2), (13, 2), (12, 3)):
        c.put(x, y, "A")
    for x, y in ((12, 12), (13, 12), (12, 11)):
        c.put(x, y, "a")
    for x, y, ch in ((8, 6, "M"), (9, 6, "m"), (8, 7, "m"), (9, 7, "n"), (8, 8, "n"), (9, 8, "N"), (7, 7, "n"), (10, 7, "N")):
        c.put(x, y, ch)
    for x in range(7, 11):
        c.put(x, 4, "q"); c.put(x, 10, "q")
    out["orb"] = grab(c)

    # Shield: a heater shield (core face) with a full rim (binding), a centre band and a boss (accent).
    face = poly([(3.5, 2.5), (12.5, 2.5), (12.5, 8), (8, 13.6), (3.5, 8)])
    rim = poly([(2.5, 1.5), (13.5, 1.5), (13.5, 8.3), (8, 14.8), (2.5, 8.3)])
    c.shade(rim, "HhkK", 8, 6, 6)
    c.shade(face, "PpqQ", 8, 6, 5)
    for y in range(3, 13):
        if c.g[y][7] in "PpqQ":
            c.put(7, y, "h" if y < 7 else "k")
        if c.g[y][8] in "PpqQ":
            c.put(8, y, "k" if y < 7 else "K")
    c.shade(circ(7.5, 6.5, 1.3), "AAaa", 7.5, 6.5, 1.3)
    out["shield"] = grab(c)

    # Mace: a haft (binding) with a flanged round head (core).
    diag(c, 2, 13, 8)
    c.shade(circ(10.5, 4.5, 2.6), "PpqQ", 10.5, 4.5, 2.6)
    for x, y in ((10, 1), (14, 4), (10, 8), (7, 4), (13, 1), (13, 7)):
        c.put(x, y, "q")
    c.put(3, 12, "A"); c.put(8, 7, "a")
    out["mace"] = grab(c)

    # Gauntlet: one armoured glove in the style of the owner's reference: a flared cuff (binding) open at the top so it reads
    # as hollow, a wrist band (accent), a domed back-of-hand plate lit top-left, a thumb on the right and three clawed fingers (core).
    rows(c, [
        "................",
        "....HHHHHhh.....",
        "...HKKKKKKkK....",
        "...hhhhhhkkK....",
        "....hhhhkkK.....",
        "....AAAaaaa.....",
        "...PPPPpppqQ....",
        "..PPPPppppqQ....",
        "..PPPpppqqqQQ...",
        "..pPpPpqpqQqQ...",
        "..ppqpqpqQ.qQ...",
        "..pq.pq.qQ.Q....",
        "..pq.pq.qQ......",
        "..qQ.qQ.QQ......",
        "...Q..Q..Q......",
        "................",
    ])
    out["gauntlets"] = grab(c)
    return out

def layers():
    """Every kind the runtime renderer draws: the 4 tools and the 12 weapon types."""
    return {**tool_layers(), **weapon_layers()}


def palette(b, t, a):
    pal = dict(zip("PpqQ", TIERS[b]))
    pal.update(zip("HhkK", TIERS[t]))
    pal.update(zip("Aa", TIERS[a][1:3]))
    pal.update(FIXED)
    return pal


GENERIC = (3, 1, 4)  # iron working end, wood handle, gold wrap: reads as "a tool", not as any one tier


def toml(sprites, rarity=None):
    lines = ["# Smithed tool emoji, generated by art/gen/tool_layers.py: edit that, never this file.", ""]
    for name, (g, pal) in sprites.items():
        used = {ch for row in g for ch in row if ch != "."}
        head = [f"rarity = {rarity}"] if rarity else ['kind = "free"', "outline = true"]
        lines += [f"[{name}]", *head,
                  "palette = { " + ", ".join(f'{k} = "{v}"' for k, v in pal.items() if k in used) + " }",
                  "rows = ["] + [f'  "{"".join(r)}",' for r in g] + ["]", ""]
    return "\n".join(lines)


def export(path):
    """Write the runtime data (tier ramps + 16x16 letter grids) as JSON for cococap/art_runtime.py."""
    import json
    import os

    grids = layers()
    data = {
        "tiers": {str(n): list(ramp) for n, ramp in TIERS.items()},
        "fixed": FIXED,
        "kinds": {k: ["".join(row) for row in g] for k, g in grids.items()},
    }
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
        f.write("\n")
    print(path)


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--export":
        export("cococap/assets/tool_layers.json")
        sys.exit(0)
    grids = tool_layers()  # the emoji sets below are tools only; weapons show their art in the runtime picture
    if len(sys.argv) > 2 and sys.argv[2] == "generic":
        sprites = {f"tool_{k}": (grids[k], palette(*GENERIC)) for k in grids}
        open(sys.argv[1], "w", encoding="utf-8").write(toml(sprites, rarity=1))
        print(" ".join(sprites))
        sys.exit(0)
    if len(sys.argv) > 2 and sys.argv[2] == "preview":
        combos = [(1, 1, 1), (3, 3, 1), (2, 5, 3), (5, 2, 4), (6, 4, 6), (7, 7, 7)]
        sprites = {f"preview_{k}_{b}{t}{a}": (grids[k], palette(b, t, a)) for k in grids for b, t, a in combos}
    else:
        sprites = {f"tool_{k}_t{n}": (grids[k], palette(n, n, n)) for k in grids for n in range(1, 8)}
    open(sys.argv[1], "w", encoding="utf-8").write(toml(sprites))
    print(" ".join(sprites))
