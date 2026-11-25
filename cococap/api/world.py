"""The world grid over HTTP (services/world.py has the rules): the tile legend, the hand-made maps, walking into an area and acting on
its tiles. The client moves the player itself; every action sends where it stands and what it acts on, and the server checks both."""

import asyncio
import random
import time
from collections import defaultdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from cococap.api import live
from cococap.api.fishing import _catch_view
from cococap.api.auth import Player, current_user
from cococap.api.views import item_view, plain_text, stack_views
from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.registry.models import HandMap
from cococap.services import accessories, coco, equipment, fishing, pets, smithing, world
from cococap.user import User

router = APIRouter(prefix="/world", tags=["world"])

_now = time.time  # (tests stand in a clock)
_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)  # one action at a time per player (a held key must not double-pay)


def legend_view() -> dict:
    """Every tile kind (the client draws them, the editor paints with them) and the people a map can place."""
    w = get_registry().world
    return {
        "tiles": [t.model_dump() for t in w.tiles.values()],
        "npcs": [{"id": n.id, "name": n.name} for n in w.npcs.values()],
    }


def map_view(m: HandMap) -> dict:
    return m.model_dump()


def node_view(at: tuple[int, int], node: world.Node, now: float) -> dict:
    hp, max_hp = (node.tree.hp, node.tree.max_hp) if node.tree else (node.hits, node.max_hits) if node.max_hits else (1, 1)
    if node.wear:  # (a tree: how fresh each spot on the trunk is, healed to now)
        world.heal_wear(node, now, get_registry())
    return {"x": at[0], "y": at[1], "kind": node.kind.id, "rare": node.rare, "hp": hp, "max_hp": max_hp, "gone": node.gone,
            "span": node.kind.span, "ax": node.anchor[0], "ay": node.anchor[1],
            "fresh": [round(world.freshness(node, i, get_registry()), 3) for i in range(len(node.wear))],
            "down_for": -1 if node.down_until == float("inf") else max(0.0, node.down_until - now)}  # (-1: never grows back)


def rules_view() -> dict:
    """The numbers the app's key games run on (configs/world.toml): the server checks every hit against them anyway."""
    w = get_registry().world
    return {"auto_swing": w.auto_swing, "min_gap": w.min_gap, "spots": w.spots.model_dump(), "bar": w.bar.model_dump()}


def cave_view(v: world.Visit) -> dict | None:
    """The cave's numbers for the page: the floor, the pressure and the roof's chance per tile broken (always shown), the pack."""
    run = v.run
    if run is None:
        return None
    risk = run.risk * get_registry().world.cave.risk_scale
    return {"label": f"Floor {v.floor + 1}" if v.wild == "cave" else f"Quarry · row {run.depth + 1}",
            "floor": v.floor + 1, "pressure": round(run.danger, 1), "risk": round(risk * 100, 1), "warning": run.warning.name,
            "pack": stack_views(run.haul)}


def banked_view(summary) -> dict:
    notes = []
    if summary.part is not None:
        notes.append(plain_text(smithing.part_line(summary.part)))
    if summary.accessory is not None:
        notes.append(plain_text(accessories.accessory_line(summary.accessory)))
    if summary.wild_pet is not None:
        notes.append(plain_text(pets.wild_banner(summary.wild_pet)))
    return {"outcome": summary.outcome, "items": stack_views(summary.haul), "xp": summary.xp, "notes": notes}


def visit_view(v: world.Visit, now: float) -> dict:
    npcs = get_registry().world.npcs
    return {
        "map": map_view(v.map), "wild": v.wild, "spawn": list(v.spawn),
        "nodes": [node_view(at, n, now) for at, n in v.nodes.items()],
        "people": {k: npcs[i].name for k, i in v.map.npcs.items() if i in npcs},
        "swirls": [list(at) for at in v.swirls],
        "cave": cave_view(v),
        "rules": rules_view(),
    }


def _reward_view(r) -> dict:
    notes = []
    if r.part is not None:
        notes.append(plain_text(smithing.part_line(r.part)))
    if r.accessory is not None:
        notes.append(plain_text(accessories.accessory_line(r.accessory)))
    if r.wild_pet is not None:
        notes.append(plain_text(pets.wild_banner(r.wild_pet)))
    return {"items": stack_views(r.drops), "bits": r.bits, "xp": r.xp, "notes": notes}


WORLD_SKILLS = ("foraging", "mining", "fishing", "farming")


async def tools_view(user: User) -> list[dict]:
    """The tool held for each skill the world uses (an owned one is held for you), for the page's tool strip."""
    reg = get_registry()
    out = []
    for skill in WORLD_SKILLS:
        inst = await user.equipped_instance(skill) or await equipment.auto_equip(user, skill, reg)
        tool = None
        if inst is not None:
            item = reg.item(inst.template_id)
            tool = {**item_view(item), "power": round(equipment.effective_stats(inst, reg).power, 1), "quality": inst.quality}
        out.append({"skill": skill, "tool": tool})
    return out


class Enter(BaseModel):
    to: str = "hub"  # "hub" or "wild:forest"
    came_from: str = ""  # what you walked out of ("wild:forest"): you arrive next to it


class Act(BaseModel):
    pos: tuple[int, int]
    target: tuple[int, int]
    quality: float = 0.0  # mining: how close to the timing bar's centre the swing landed, 0..1 (clamped by the service)
    spot: int = 0  # foraging: where on the trunk the axe is
    bar: bool = False  # mining: this strike is the press on a bar a crit opened (scored by `quality`)


class Land(BaseModel):
    presses: list[str] = Field(default_factory=list, max_length=64)  # the reel combo, in order: "left", "right", "reel"


@router.get("/legend")
async def legend(player: Player = Depends(current_user)) -> dict:
    return legend_view()


@router.get("/maps/{map_id}")
async def hand_map(map_id: str, player: Player = Depends(current_user)) -> dict:
    m = get_registry().world.maps.get(map_id)
    if m is None:
        raise GameRuleError("No such map.")
    return map_view(m)


@router.post("/enter")
async def enter(body: Enter, player: Player = Depends(current_user)) -> dict:
    async with _locks[player.user.id]:
        v = await world.enter(player.user, body.to, random.Random(), came_from=body.came_from)
        return {**visit_view(v, _now()), "tools": await tools_view(player.user)}


@router.get("/visit")
async def visit(player: Player = Depends(current_user)) -> dict:
    v = world.visit_of(player.user.id)
    world.regrow(v, _now(), random.Random())
    return {**visit_view(v, _now()), "tools": await tools_view(player.user)}


@router.get("/tools")
async def tools(player: Player = Depends(current_user)) -> dict:
    return {"tools": await tools_view(player.user)}


@router.get("/coco")
async def coco_offers(player: Player = Depends(current_user)) -> dict:
    return {"offers": await coco.offers(player.user)}


class CocoBuy(BaseModel):
    skill: str


@router.post("/coco/buy")
async def coco_buy(body: CocoBuy, player: Player = Depends(current_user)) -> dict:
    name = await coco.buy_tool(player.user, body.skill)
    return {"name": name, "tools": await tools_view(player.user)}


@router.post("/act")
async def act(body: Act, player: Player = Depends(current_user)) -> dict:
    async with _locks[player.user.id]:
        now = _now()
        r = await world.act(player.user, body.pos, body.target, random.Random(), now=now, quality=body.quality, spot=body.spot, bar=body.bar)
        out: dict = {"kind": r.kind, "at": list(r.at), "opens": r.opens, "damage": r.damage, "crit": r.crit, "node": None, "reward": None, "npc": None,
                     "line": None, "swirls": None, "mined": None, "banked": None, "visit": None}
        if r.line is not None:  # when it bites and how long the bite lasts (never which fish: that shows once it is landed)
            c = r.line.cast
            out["line"] = {"bite_in": max(0.0, c.bite_at - now), "window": max(0.0, c.deadline - c.bite_at)}
        if r.opens == "swirl":
            out["swirls"] = [list(at) for at in world.visit_of(player.user.id).swirls]
        v = world.visit_of(player.user.id)
        out["cave"] = cave_view(v)
        if r.mined is not None:
            out["mined"] = {"found": stack_views(r.mined.found), "collapsed": r.mined.collapsed, "lost": stack_views(r.mined.lost),
                            "lifeline": r.mined.lifeline}
        if r.banked is not None:
            out["banked"] = banked_view(r.banked)
            await live.announce_drops(player.username, out["banked"]["items"])
        if r.moved:
            out["visit"] = visit_view(v, now)
        if r.node is not None:
            out["node"] = node_view(r.at, r.node, now)
        if r.npc:
            npc = get_registry().world.npcs.get(r.npc)
            out["npc"] = {"id": npc.id, "name": npc.name, "lines": npc.lines} if npc else None
        if r.reward is not None:
            out["reward"] = _reward_view(r.reward)
            await live.announce_drops(player.username, out["reward"]["items"])
        return out


SHOWN = {fishing.LEFT: "left", fishing.RIGHT: "right", fishing.REEL: "reel", fishing.MYSTERY: "?"}


@router.post("/hook")
async def hook(player: Player = Depends(current_user)) -> dict:
    """Space on the bite: the fish is on. Its reel combo shows (a ❓ stays hidden until you press it) with the time you have."""
    async with _locks[player.user.id]:
        line = await world.hook(player.user, _now())
        c = line.cast
        return {"combo": [SHOWN.get(step, "?") for step in c.pattern], "slack": c.slips_left, "seconds": world.combo_seconds(line)}


@router.post("/land")
async def land(body: Land, player: Player = Depends(current_user)) -> dict:
    """The combo is done: the server replays it and lands the fish (or it slips the hook)."""
    async with _locks[player.user.id]:
        catch = await world.land(player.user, body.presses, _now(), random.Random())
        view = _catch_view(catch)
        await live.announce_drops(player.username, view["haul"])
        return {"catch": view}


@router.post("/leave")
async def leave(player: Player = Depends(current_user)) -> dict:
    world.leave(player.user.id)
    return {"ok": True}
