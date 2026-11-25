"""Walking the world grid (docs/plans/app-world.md). An area is a top-down tile map: a hand-made hub (configs/maps) or a generated wild
(world_gen). The player walks in the client; every ACTION comes here with the tile they stand on and the tile they act on, and is checked
(the stand tile is walkable, the target is next to it, the node is up), so walking can never mint loot. Skill nodes pay through each
skill's own rules (a tree is a real `foraging.Tree`, paid by `foraging.fell_private`).

A visit lives in memory per player (like a mine run): walking in again, or a server reload, starts a fresh one.
"""

import random
import time
from dataclasses import dataclass, field

from cococap.errors import GameRuleError
from cococap.registry import Registry, get_registry
from cococap.registry.models import HandMap, TileKind
from cococap.services import areas, equipment, fishing, foraging, mining, world_gen
from cococap.services import fishing_fight as ff
from cococap.user import User


class WorldError(GameRuleError):
    """A rule was broken; the message is safe to show the player."""


@dataclass
class Node:
    """A skill node on the map (a tree, a bush...): its state while you are in the area."""

    kind: TileKind
    rare: bool = False
    down_until: float = 0.0  # broken: grows back at this time
    tree: foraging.Tree | None = None
    hits: int = 0  # mining: hits left to break it (a rock or an ore vein)
    max_hits: int = 0
    cell: tuple[str, int] | None = None  # mining: the ore inside (None: plain rock)
    gone: bool = False  # mining: broken for good (cave rock does not grow back): you can walk there now
    wear: list[float] = field(default_factory=list)  # foraging: how worn each spot on the trunk is (0 fresh .. 1)
    worn_at: float = 0.0  # when the wear was last brought up to date (it heals with time)
    anchor: tuple[int, int] = (0, 0)  # a 2x2 node: its top-left tile (all four tiles share this one Node)

    def up(self, now: float) -> bool:
        return not self.gone and now >= self.down_until


@dataclass
class Visit:
    user_id: int
    map: HandMap
    wild: str = ""  # "" for a hub, else the wild's kind ("forest")
    zone: int = 1  # foraging: which forest's trees grow here (the player's best open forest)
    nodes: dict[tuple[int, int], Node] = field(default_factory=dict)
    spawn: tuple[int, int] = (0, 0)
    swirls: dict[tuple[int, int], float] = field(default_factory=dict)  # glowing water -> when it moves on
    line: ff.Line | None = None  # a quick cast in the water
    line_at: tuple[int, int] | None = None
    run: mining.MineRun | None = None  # the cave or a hub's quarry: the mine run under it (its pack, pressure and ore tables)
    stood: tuple[int, int] | None = None  # where the player last acted from (nothing grows back on top of them)
    last_hit: float = 0.0  # when a node last took a hit (the hits-per-second cap)
    bar_at: tuple[tuple[int, int], float] | None = None  # a crit opened the timing bar on this node, until this time
    floor: int = 0


_visits: dict[int, Visit] = {}


def visit_of(user_id: int) -> Visit:
    v = _visits.get(user_id)
    if v is None:
        raise WorldError("You are not in an area. Sail somewhere from the map.")
    return v


async def forest_zone(user: User, registry: Registry | None = None) -> int:
    """The deepest forest open to this player: the trees here are that forest's (zone = the location's number)."""
    spots = await areas.open_location_list(user, "foraging", registry)
    return max((loc.n for loc in spots), default=1)


def _roll_node(v: Visit, node: Node, rng: random.Random, reg: Registry) -> None:
    """(Re)grow a node: maybe glowing, and for a tree a fresh trunk of this forest (a bush is a small tree)."""
    node.rare = rng.random() < node.kind.rare
    if node.kind.skill == "mining":
        cave = reg.world.cave
        node.hits = node.max_hits = node.kind.hits or (cave.ore_hits if node.kind.id == "ore" else cave.rock_hits)
        node.cell = None  # (an ore vein's ore is rolled when it breaks, at the run's depth then)
    elif node.kind.skill == "foraging":
        tree = foraging.roll_tree(v.zone, rng, reg.foraging)
        tree.max_hp = tree.hp = max(1, round(tree.max_hp * node.kind.size))
        node.wear, node.worn_at = [0.0] * reg.world.spots.count, 0.0
        if node.rare:
            tree.bonus += reg.world.rare_bonus
        node.tree = tree


def _tile(m: HandMap, layer: str, x: int, y: int, reg: Registry) -> TileKind:
    code = m.ground_at(x, y) if layer == "ground" else m.object_at(x, y)
    return reg.world.by_code(layer)[code]


def walkable(v: Visit, x: int, y: int, reg: Registry) -> bool:
    m = v.map
    if not (0 <= x < m.width and 0 <= y < m.height):
        return False
    node = v.nodes.get((x, y))
    return _tile(m, "ground", x, y, reg).walk and (_tile(m, "object", x, y, reg).walk or (node is not None and node.gone))


def _arrive_near(m: HandMap, opens: str, reg: Registry) -> tuple[int, int] | None:
    """A walkable tile next to the first object that `opens` this (coming back out of the forest puts you by its trail)."""
    objects = reg.world.by_code("object")
    probe = Visit(0, m)
    for y in range(m.height):
        for x in range(m.width):
            if objects[m.object_at(x, y)].opens == opens:
                for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    if walkable(probe, x + dx, y + dy, reg):
                        return (x + dx, y + dy)
    return None


async def enter(user: User, to: str, rng: random.Random, came_from: str = "", registry: Registry | None = None) -> Visit:
    """Walk into the hub of the area you are in (`to` = "hub") or one of its wilds ("wild:forest")."""
    reg = registry or get_registry()
    await bank_cave(user, reg)  # walking anywhere else climbs out of a cave first (with the pack)
    area = await areas.current_area(user, reg)
    if to == "cave" and reg.world.cave is not None:
        await _hold(user, "mining", reg)
        run = await mining.start_run(user, rng, reg, any_site=True)
        v = Visit(user.id, _cave_floor(reg, area.id, rng, run, 0), wild="cave", run=run)
        return _settle_in(v, v.map.spawn, rng, reg)
    if to == "hub":
        m = reg.world.hub_of(area.id)
        if m is None:
            raise WorldError(f"{area.name} has no map yet.")
        wild = ""
    elif to == "wild:forest" and reg.world.forest is not None:
        m, wild = world_gen.forest(reg.world, area.id, rng), "forest"
    else:
        raise WorldError("You can't go there.")
    v = Visit(user.id, m, wild=wild, zone=await forest_zone(user, reg))
    return _settle_in(v, (_arrive_near(m, came_from, reg) if came_from else None) or m.spawn, rng, reg)


def _cave_floor(reg: Registry, area_id: str, rng: random.Random, run: mining.MineRun, floor: int) -> HandMap:
    rows = reg.world.cave.rows_per_floor
    run.depth = floor * rows  # this floor digs these rows of the mine: deeper floors roll richer tables
    return world_gen.cave(reg.world, area_id, rng, floor=floor, last=(floor + 1) * rows >= run.floor)


def _settle_in(v: Visit, spawn: tuple[int, int], rng: random.Random, reg: Registry) -> Visit:
    """Put the player at `spawn` and grow every node of the map."""
    m = v.map
    v.spawn = spawn
    v.nodes = {}
    objects = reg.world.by_code("object")
    for y in range(m.height):
        for x in range(m.width):
            kind = objects[m.object_at(x, y)]
            if kind.skill and (x, y) not in v.nodes:
                node = Node(kind, anchor=(x, y))
                _roll_node(v, node, rng, reg)
                v.nodes[(x, y)] = node
                if kind.span == 2:  # a 2x2 block: the other three tiles (if they hold the same code) are this same node
                    for dx, dy in ((1, 0), (0, 1), (1, 1)):
                        if x + dx < m.width and y + dy < m.height and objects[m.object_at(x + dx, y + dy)] is kind:
                            v.nodes[(x + dx, y + dy)] = node
    _refill_swirls(v, time.time(), rng, reg)
    _visits[v.user_id] = v
    return v


async def bank_cave(user: User, registry: Registry | None = None) -> mining.RunSummary | None:
    """Climb out of the cave you are in (if any) and bank the pack. Also how a collapsed cave pays what was left."""
    v = _visits.get(user.id)
    if v is None or v.run is None or v.run.settled:
        return None
    if not v.run.finished:
        v.run.leave()
    summary = await mining.settle_run(user, v.run, registry)
    if not v.wild:
        v.run = None  # a hub's quarry: the next swing starts a fresh run
    return summary


def fishable(v: Visit, x: int, y: int, reg: Registry) -> bool:
    """Water you can cast into: fishable ground with nothing on it."""
    m = v.map
    return 0 <= x < m.width and 0 <= y < m.height and _tile(m, "ground", x, y, reg).fish and _tile(m, "object", x, y, reg).walk


def _shore_water(v: Visit, reg: Registry) -> list[tuple[int, int]]:
    """Fishable tiles you can stand next to: where a swirl may show."""
    return [(x, y) for y in range(v.map.height) for x in range(v.map.width) if fishable(v, x, y, reg)
            and any(walkable(v, x + dx, y + dy, reg) for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)))]


def _refill_swirls(v: Visit, now: float, rng: random.Random, reg: Registry) -> None:
    rules = reg.world.fishing
    v.swirls = {at: until for at, until in v.swirls.items() if until > now}
    free = [at for at in _shore_water(v, reg) if at not in v.swirls]
    while len(v.swirls) < rules.swirls and free:
        at = free.pop(rng.randrange(len(free)))
        v.swirls[at] = now + rules.swirl_seconds * rng.uniform(0.75, 1.25)


def regrow(v: Visit, now: float, rng: random.Random, registry: Registry | None = None) -> None:
    """Nodes whose time is up grow back (fresh: a new tree, maybe glowing this time); swirls that have had their time move on."""
    reg = registry or get_registry()
    for at, node in v.nodes.items():  # (a 2x2 node sits under four tiles: the first one regrows it, the others see it up)
        if node.down_until and now >= node.down_until and at != v.stood:
            node.down_until, node.gone = 0.0, False
            _roll_node(v, node, rng, reg)
    _refill_swirls(v, now, rng, reg)


@dataclass
class ActResult:
    kind: str  # "hit" (a node took a hit), "open" (a station, exit, person or swirl), "cast" (a line in the water), "nothing"
    at: tuple[int, int]
    opens: str = ""
    npc: str = ""  # the person's id, for "npc"
    node: Node | None = None
    damage: int = 0
    reward: foraging.Reward | None = None  # the node broke and paid
    line: ff.Line | None = None  # "cast": the line (its bite time and window)
    mined: mining.DigResult | None = None  # a cave tile broke (what it gave, or the collapse)
    banked: mining.RunSummary | None = None  # you climbed out (or the roof came down): what the cave paid
    moved: bool = False  # you are in a different map now (a ladder, a collapse): fetch the visit again
    crit: bool = False  # luck: this hit counted crit_mult times


async def act(user: User, pos: tuple[int, int], target: tuple[int, int], rng: random.Random, now: float | None = None,
              registry: Registry | None = None, quality: float = 0.0, spot: int = 0, bar: bool = False) -> ActResult:
    """Act on the tile next to you: hit a node, or open what the object opens. For a tree, `spot` is where on the trunk the axe is;
    for a rock, `quality` is how close to the timing bar's centre the swing landed (0..1, clamped here: it only ever adds a capped
    bonus), and only when `bar` is set and a crit opened the bar on this node. Hits sooner than `min_gap` after the last are refused (the skill-check rule: no client can outrun it)."""
    reg = registry or get_registry()
    now = time.time() if now is None else now
    v = visit_of(user.id)
    (px, py), (tx, ty) = pos, target
    if not walkable(v, px, py, reg):
        raise WorldError("You can't stand there.")
    if abs(px - tx) + abs(py - ty) != 1 or not (0 <= tx < v.map.width and 0 <= ty < v.map.height):
        raise WorldError("That's too far away.")
    v.stood = pos
    regrow(v, now, rng, reg)
    obj = _tile(v.map, "object", tx, ty, reg)
    if obj.opens in ("ladder_down", "ladder_up") and v.run is not None:
        return await _ladder(user, v, obj.opens, target, rng, reg)
    if obj.opens == "bank":  # the minecart: bank the quarry's pack
        if v.run is None:
            raise WorldError("Your pack is empty. Mine some rock first.")
        return ActResult("open", target, opens="bank", banked=await bank_cave(user, reg))
    node = v.nodes.get(target)
    if obj.opens and node is None:
        npc = v.map.npcs.get(f"{tx},{ty}", "") if obj.opens == "npc" else ""
        return ActResult("open", target, opens=obj.opens, npc=npc)
    if fishable(v, tx, ty, reg):
        if v.swirls.pop(target, None) is not None:
            _refill_swirls(v, now, rng, reg)
            return ActResult("open", target, opens="swirl")  # the full fishing scene: the fight reaches the rarer fish
        await _hold(user, "fishing", reg)
        v.line = await ff.cast(user, None, reg.world.fishing.quick_power, rng, now, reg)
        v.line_at = target
        return ActResult("cast", target, line=v.line)
    if node is None or node.gone:
        return ActResult("nothing", target)
    if not node.up(now):
        raise WorldError("It's still growing back.")
    if now - v.last_hit < reg.world.min_gap:
        raise WorldError("Easy there: one swing at a time.")
    v.last_hit = now
    quality = min(1.0, max(0.0, float(quality))) if quality == quality else 0.0  # (NaN counts as a miss)
    crit = node.kind.skill == "foraging" and rng.random() < reg.world.crit_chance  # (a pick's crit is rolled in _mine)
    if node.kind.skill == "foraging":
        return await _chop(user, v, node, target, rng, now, reg, spot, crit)
    if node.kind.skill == "mining":
        if v.run is None:  # a hub's quarry: your first swing starts the run (the pack, the pressure)
            await _hold(user, "mining", reg)
            v.run = await mining.start_run(user, rng, reg, any_site=True)
        return await _mine(user, v, node, target, rng, now, reg, quality, bar)
    raise WorldError("Nothing happens (yet).")


async def _mine(user: User, v: Visit, node: Node, at: tuple[int, int], rng: random.Random, now: float, reg: Registry,
                quality: float = 0.0, bar: bool = False) -> ActResult:
    """One strike of the pick: 1 hit. It may CRIT (`mine_crit_chance`): that opens the timing bar, and the NEXT strike sent with `bar` is
    scored by `quality` (good 2 hits, perfect 3, a miss 1). The bar is the server's to open: a client can't score one it wasn't given. The
    last hit breaks the tile: the roof may come down, then its ore goes in the pack and the pressure rises."""
    rules = reg.world
    pending = v.bar_at is not None and v.bar_at[0] == node.anchor and now <= v.bar_at[1]
    crit = False
    if bar and pending:  # the bar press: scored, and the bar closes
        hits = 3 if quality >= rules.bar.perfect else 2 if quality >= rules.bar.good else 1
        v.bar_at = None
    else:
        hits = 1
        crit = rng.random() < rules.mine_crit_chance
        v.bar_at = (node.anchor, now + rules.bar_window) if crit else None
    node.hits -= hits
    if node.hits > 0:
        return ActResult("hit", at, node=node, damage=hits, crit=crit)
    v.bar_at = None
    cave, run = reg.world.cave, v.run
    if node.kind.id == "ore":
        node.cell = run.vein(run.depth)
        if node.rare:  # a glowing vein holds more
            node.cell = (node.cell[0], max(node.cell[1] + 1, round(node.cell[1] * (1 + reg.world.rare_bonus))))
    dug = run.break_tile(node.cell, pressure_scale=cave.pressure_scale, risk_scale=cave.risk_scale)
    for _ in range(node.kind.pay - 1):  # a big rock pays several tiles' worth (the roof may come down on any of them)
        if dug.collapsed:
            break
        more = run.break_tile(None, pressure_scale=cave.pressure_scale, risk_scale=cave.risk_scale)
        dug.found.update(more.found)
        dug.collapsed, dug.lost = more.collapsed, more.lost
    if dug.collapsed:
        node.hits = node.max_hits  # (the rock came down: this one stands)
        banked = await bank_cave(user, reg)  # the pack takes the loss, what is left is banked
        if v.wild == "cave":  # out of the cave, by its mouth
            await enter(user, "hub", rng, came_from="cave", registry=reg)
            return ActResult("hit", at, node=node, damage=hits, mined=dug, banked=banked, moved=True, crit=crit)
        return ActResult("hit", at, node=node, damage=hits, mined=dug, banked=banked, crit=crit)
    node.gone = True
    node.down_until = now + node.kind.respawn if not v.wild else float("inf")  # (cave rock stays broken; a hub's grows back)
    if not v.wild:  # a hub's quarry digs a row deeper every few tiles broken
        run.depth = min(run.floor - 1, run.cells_mined // reg.world.quarry.breaks_per_row)
    return ActResult("hit", at, node=node, damage=hits, mined=dug, crit=crit)


async def _ladder(user: User, v: Visit, opens: str, at: tuple[int, int], rng: random.Random, reg: Registry) -> ActResult:
    if opens == "ladder_up":  # climb out with the pack
        banked = await bank_cave(user, reg)
        await enter(user, "hub", rng, came_from="cave", registry=reg)
        return ActResult("open", at, opens=opens, banked=banked, moved=True)
    v.floor += 1
    v.map = _cave_floor(reg, v.map.area, rng, v.run, v.floor)
    _settle_in(v, v.map.spawn, rng, reg)
    return ActResult("open", at, opens=opens, moved=True)


async def _hold(user: User, skill: str, reg: Registry) -> None:
    """A tool for the skill in your bag counts: if none is held, hold the newest one (the world has no Tools page in the way)."""
    if await equipment.equipped_stats(user, skill, reg) is None:
        await equipment.auto_equip(user, skill, reg)


def heal_wear(node: Node, now: float, reg: Registry) -> None:
    """Bring a tree's spot wear up to date: it heals with time."""
    if node.worn_at:
        healed = (now - node.worn_at) * reg.world.spots.recover
        node.wear = [max(0.0, w - healed) for w in node.wear]
    node.worn_at = now


def freshness(node: Node, spot: int, reg: Registry) -> float:
    return max(reg.world.spots.min_fresh, 1.0 - node.wear[spot])


async def _chop(user: User, v: Visit, node: Node, at: tuple[int, int], rng: random.Random, now: float, reg: Registry,
                spot: int = 0, crit: bool = False) -> ActResult:
    """One chop on a spot of the trunk: axe power x the spot's freshness (x crit_mult on a crit); the spot wears."""
    await _hold(user, "foraging", reg)
    stats = await foraging.axe_stats(user, reg)
    tree = node.tree
    if not node.wear:
        node.wear = [0.0] * reg.world.spots.count
    spot = min(max(0, int(spot)), len(node.wear) - 1)
    heal_wear(node, now, reg)
    power = foraging.swing_power(stats, tree.zone, reg.foraging) * freshness(node, spot, reg) * (reg.world.crit_mult if crit else 1)
    damage = tree.chop(max(1, round(power)))
    node.wear[spot] = min(1.0, node.wear[spot] + reg.world.spots.wear_per_hit)
    result = ActResult("hit", at, node=node, damage=damage, crit=crit)
    if tree.felled:
        result.reward = await foraging.fell_private(user, tree, rng, reg)
        node.down_until = now + node.kind.respawn
    return result


async def hook(user: User, now: float | None = None) -> ff.Line:
    """Space on the bite: the fish is on and its reel shows. Too early and it swims off; too late and it got away."""
    now = time.time() if now is None else now
    v = visit_of(user.id)
    line = v.line
    if line is None or line.done:
        raise WorldError("Your line isn't in the water.")
    if now < line.cast.bite_at:
        line.done, v.line = True, None
        await fishing.lose_streak(user)
        raise WorldError("Too early: it swam off.")
    try:
        await ff.hook(user, line, now)  # (too late: "Too slow: it got away.")
    except fishing.FishingError:
        v.line = None
        raise
    return line


def combo_seconds(line: ff.Line, registry: Registry | None = None) -> float:
    rules = (registry or get_registry()).world.fishing
    return rules.combo_base + rules.combo_per_step * len(line.cast.pattern)


PRESSES = {"left": fishing.LEFT, "right": fishing.RIGHT, "reel": fishing.REEL}


async def land(user: User, presses: list[str], now: float | None = None, rng: random.Random | None = None,
               registry: Registry | None = None) -> fishing.Catch:
    """The reel combo is done: replay the presses against the cast (each in turn; a wrong one spends slack, out of slack it escapes)
    and land the fish if every step was pressed in time. Pays once."""
    reg = registry or get_registry()
    now = time.time() if now is None else now
    v = visit_of(user.id)
    line, v.line = v.line, None
    if line is None or line.hooked_at is None or line.done:
        raise WorldError("Nothing is on the line.")
    line.done = True
    c = line.cast
    if now - line.hooked_at > combo_seconds(line, reg) + 0.5:  # (+ a little for the trip to the server)
        await fishing.lose_streak(user)
        raise WorldError("Too slow: it threw the hook.")
    t, gap = line.hooked_at, c.echo_window + 0.05  # (spaced out so no press is taken for an echo of the last)
    result = ""
    for press in presses[: len(c.pattern) * 3]:
        t += gap
        result = c.press(PRESSES.get(press, "?"), t)
        if result in ("landed", "escaped"):
            break
    if result != "landed":
        c.escaped = True
        await fishing.lose_streak(user)
        raise WorldError("It slipped the hook!")
    return await fishing.land(user, c, reg, now, rng or random.Random())


def leave(user_id: int) -> None:
    _visits.pop(user_id, None)
