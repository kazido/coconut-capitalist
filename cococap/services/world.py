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
from cococap.services import areas, equipment, foraging, world_gen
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

    def up(self, now: float) -> bool:
        return now >= self.down_until


@dataclass
class Visit:
    user_id: int
    map: HandMap
    wild: str = ""  # "" for a hub, else the wild's kind ("forest")
    zone: int = 1  # foraging: which forest's trees grow here (the player's best open forest)
    nodes: dict[tuple[int, int], Node] = field(default_factory=dict)
    spawn: tuple[int, int] = (0, 0)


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
    if node.kind.skill == "foraging":
        tree = foraging.roll_tree(v.zone, rng, reg.foraging)
        tree.max_hp = tree.hp = max(1, round(tree.max_hp * node.kind.size))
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
    return _tile(m, "ground", x, y, reg).walk and _tile(m, "object", x, y, reg).walk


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
    area = await areas.current_area(user, reg)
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
    v.spawn = (_arrive_near(m, came_from, reg) if came_from else None) or m.spawn
    objects = reg.world.by_code("object")
    for y in range(m.height):
        for x in range(m.width):
            kind = objects[m.object_at(x, y)]
            if kind.skill:
                node = Node(kind)
                _roll_node(v, node, rng, reg)
                v.nodes[(x, y)] = node
    _visits[user.id] = v
    return v


def regrow(v: Visit, now: float, rng: random.Random, registry: Registry | None = None) -> None:
    """Nodes whose time is up grow back (fresh: a new tree, maybe glowing this time)."""
    reg = registry or get_registry()
    for node in v.nodes.values():
        if node.down_until and node.up(now):
            node.down_until = 0.0
            _roll_node(v, node, rng, reg)


@dataclass
class ActResult:
    kind: str  # "hit" (a node took a hit), "open" (a station, exit or person), "nothing"
    at: tuple[int, int]
    opens: str = ""
    npc: str = ""  # the person's id, for "npc"
    node: Node | None = None
    damage: int = 0
    reward: foraging.Reward | None = None  # the node broke and paid


async def act(user: User, pos: tuple[int, int], target: tuple[int, int], rng: random.Random, now: float | None = None,
              registry: Registry | None = None) -> ActResult:
    """Act on the tile next to you: hit a node, or open what the object opens."""
    reg = registry or get_registry()
    now = time.time() if now is None else now
    v = visit_of(user.id)
    (px, py), (tx, ty) = pos, target
    if not walkable(v, px, py, reg):
        raise WorldError("You can't stand there.")
    if abs(px - tx) + abs(py - ty) != 1 or not (0 <= tx < v.map.width and 0 <= ty < v.map.height):
        raise WorldError("That's too far away.")
    regrow(v, now, rng, reg)
    obj = _tile(v.map, "object", tx, ty, reg)
    if obj.opens:
        npc = v.map.npcs.get(f"{tx},{ty}", "") if obj.opens == "npc" else ""
        return ActResult("open", target, opens=obj.opens, npc=npc)
    node = v.nodes.get(target)
    if node is None:
        return ActResult("nothing", target)
    if not node.up(now):
        raise WorldError("It's still growing back.")
    if node.kind.skill == "foraging":
        return await _chop(user, v, node, target, rng, now, reg)
    raise WorldError("Nothing happens (yet).")


async def _chop(user: User, v: Visit, node: Node, at: tuple[int, int], rng: random.Random, now: float, reg: Registry) -> ActResult:
    if await equipment.equipped_stats(user, "foraging", reg) is None:
        await equipment.auto_equip(user, "foraging", reg)  # an axe in the bag counts: hold it
    stats = await foraging.axe_stats(user, reg)
    tree = node.tree
    damage = tree.chop(foraging.swing_power(stats, tree.zone, reg.foraging))
    result = ActResult("hit", at, node=node, damage=damage)
    if tree.felled:
        result.reward = await foraging.fell_private(user, tree, rng, reg)
        node.down_until = now + node.kind.respawn
    return result


def leave(user_id: int) -> None:
    _visits.pop(user_id, None)
