"""Generated wilds: a fresh layout each time you walk in (docs/plans/app-world.md). Pure functions of the rules and a seeded rng, so a
test can rebuild the same map. A wild is a HandMap like any hub, so the rest of the world code never asks which kind it is."""

import random

from cococap.registry.models import ForestWild, HandMap, WorldRules


def _codes(rules: WorldRules) -> dict[str, str]:
    return {t.id: t.code for t in rules.tiles.values()}


def forest(rules: WorldRules, area_id: str, rng: random.Random) -> HandMap:
    """A forest: a winding trail up from the way back (bottom middle), clearings off it, trees and bushes everywhere else, a wall of
    trees round the edge. Every clearing is joined to the trail, so every open patch can be walked to."""
    f: ForestWild = rules.forest
    c = _codes(rules)
    w, h = f.width, f.height
    ground = [[c["grass"]] * w for _ in range(h)]
    objects = [[c["none"]] * w for _ in range(h)]
    keep = [[False] * w for _ in range(h)]  # carved: trail and clearings stay open

    # tall grass blobs (looks only: it is walkable)
    for _ in range(int(w * h * f.tall_grass / 12)):
        x, y = rng.randrange(w), rng.randrange(h)
        for _ in range(12):
            ground[y][x] = c["tall_grass"]
            x = min(w - 1, max(0, x + rng.choice((-1, 0, 1))))
            y = min(h - 1, max(0, y + rng.choice((-1, 0, 1))))

    def carve(x: int, y: int, trail: bool) -> None:
        if 1 <= x < w - 1 and 1 <= y < h - 1:
            keep[y][x] = True
            if trail:
                ground[y][x] = c["path"]

    # the trail: from the bottom middle, wander up to near the top
    x, y = w // 2, h - 2
    trail = [(x, y)]
    while y > 2:
        carve(x, y, True)
        carve(x + 1, y, True)  # two wide, easy to follow
        step = rng.random()
        if step < 0.6:
            y -= 1
        elif step < 0.8:
            x = max(3, x - 1)
        else:
            x = min(w - 4, x + 1)
        trail.append((x, y))

    # clearings, each joined to the nearest trail tile by a straight-ish path
    for _ in range(f.clearings):
        cx, cy, r = rng.randrange(4, w - 4), rng.randrange(4, h - 5), rng.randint(2, 3)
        for yy in range(cy - r, cy + r + 1):
            for xx in range(cx - r, cx + r + 1):
                if (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r + 1:
                    carve(xx, yy, False)
        tx, ty = min(trail, key=lambda p: abs(p[0] - cx) + abs(p[1] - cy))
        px, py = cx, cy
        while (px, py) != (tx, ty):
            if px != tx and (py == ty or rng.random() < 0.5):
                px += 1 if tx > px else -1
            else:
                py += 1 if ty > py else -1
            carve(px, py, True)

    # fill: a wall of trees round the edge, then trees, bushes and flowers on the uncarved ground
    for yy in range(h):
        for xx in range(w):
            if xx in (0, w - 1) or yy in (0, h - 1):
                objects[yy][xx] = c["tree"]
            elif not keep[yy][xx]:
                roll = rng.random()
                if roll < f.tree:
                    objects[yy][xx] = c["tree"]
                elif roll < f.tree + f.bush:
                    objects[yy][xx] = c["bush"]
                elif roll < f.tree + f.bush + f.flowers:
                    objects[yy][xx] = c["flowers"]
            elif rng.random() < f.flowers:
                objects[yy][xx] = c["flowers"]
    objects[h - 1][w // 2] = c["exit"]
    objects[h - 2][w // 2] = c["none"]
    return HandMap(id="wild_forest", area=area_id, name=f.name, width=w, height=h, ground=["".join(r) for r in ground],
                   objects=["".join(r) for r in objects], spawn=(w // 2, h - 2))


def cave(rules: WorldRules, area_id: str, rng: random.Random, *, floor: int, last: bool) -> HandMap:
    """One cave floor: caverns smoothed out of random rock, ore veins in the rock, a ladder up by where you arrive (bottom left) and a
    ladder down in the far corner (none on the last floor). Rock is all breakable (only the edge is cliff), so every tile can be reached."""
    cv = rules.cave
    c = _codes(rules)
    w, h = cv.width, cv.height
    rock = [[rng.random() < cv.rock for _ in range(w)] for _ in range(h)]
    def around(x: int, y: int) -> int:  # rock neighbours (past the edge counts as rock, so caverns don't leak out)
        return sum(not (0 <= yy < h and 0 <= xx < w) or rock[yy][xx]
                   for yy in range(y - 1, y + 2) for xx in range(x - 1, x + 2) if (xx, yy) != (x, y))

    for _ in range(3):  # smooth into caverns: rock stays with 4+ rock neighbours, open ground fills in with 5+
        rock = [[around(x, y) >= (4 if rock[y][x] else 5) for x in range(w)] for y in range(h)]
    spawn, down = (3, h - 3), (w - 4, 2)
    for cx, cy in (spawn, down):
        for yy in range(cy - 1, cy + 2):
            for xx in range(cx - 1, cx + 2):
                rock[yy][xx] = False
    ground = ["".join(c["cliff"] if x in (0, w - 1) or y in (0, h - 1) else c["stone_floor"] for x in range(w)) for y in range(h)]
    objects = [[c["none"]] * w for _ in range(h)]
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            if rock[y][x]:
                objects[y][x] = c["ore"] if rng.random() < cv.ore else c["rock"]
    objects[spawn[1] + 1][spawn[0] - 1] = c["ladder_up"]
    if not last:
        objects[down[1]][down[0]] = c["ladder_down"]
    return HandMap(id=f"cave_{floor}", area=area_id, name=f"{cv.name}: floor {floor + 1}", width=w, height=h, ground=ground,
                   objects=["".join(r) for r in objects], spawn=spawn)
