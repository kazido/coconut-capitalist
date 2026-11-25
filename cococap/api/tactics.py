"""Tile battles over HTTP. Every rule is `services.tactics`'s; this keeps the player's battle in memory, pays a finished one once and
draws the board as JSON. The client sends plain choices (a tile, a skill, a facing, a press quality 0..1); the server decides."""

import asyncio
from collections import defaultdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from cococap.api.auth import Player, current_user
from cococap.api.views import icon, stack_views
from cococap.registry import get_registry
from cococap.services import tactics
from cococap.services.combat import CombatError
from cococap.services.tactics import TacticalBattle

router = APIRouter(prefix="/tactics", tags=["tactics"])

_battles: dict[int, TacticalBattle] = {}
_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)


class Start(BaseModel):
    zone: str


class Act(BaseModel):
    skill: str | None = None
    move: tuple[int, int] | None = None
    facing: str | None = None
    target: tuple[int, int] | None = None


class PressIn(BaseModel):
    quality: float = Field(default=0.0, ge=0.0, le=1.0)


def _unit_view(b: TacticalBattle, u) -> dict:
    x, y = b.pos[u.id]
    art = [f"enemy_{u.enemy_id}"] if u.enemy_id else ["ui_people"]
    return {"id": u.id, "name": u.name, "side": u.side, "x": x, "y": y, "facing": b.facing[u.id], "hp": u.hp, "max_hp": u.max_hp,
            "shield": u.shield, "alive": u.alive, "art": art, "icon": icon(u.emoji), "boss": u.boss,
            "effects": sorted({e.kind for e in u.effects})}


def _view(player: Player, b: TacticalBattle) -> dict:
    p = b.player
    skills = []
    for i, sid in enumerate(p.skills):
        s = b.rules.skills[sid]
        skills.append({"id": sid, "name": s.name, "short": s.short or s.name[:8], "description": s.description, "ready": p.ready(sid), "cooldown": p.cooldowns.get(sid, 0),
                       "pattern": [list(t) for t in tactics.skill_pattern(s)], "move": s.move, "power": s.power,
                       "shape": s.shape, "range": s.range, "area": [list(t) for t in (s.area or [(0, 0)])], "through": s.through,
                       "chain": s.chain, "charged": s.charged})
    mine = b.actor_id is not None and b.outcome is None and b.pending is None
    reach = [list(t) for t in b.reachable(p, b.rules.player.move)] if mine else []
    view = {
        "board": {"w": b.w, "h": b.h}, "zone": b.zone, "turns": b.turns, "outcome": b.outcome,
        "units": [_unit_view(b, u) for u in b.units],
        "order": [u.id for u in b.turn_order(8)] if b.outcome is None else [],
        "your_turn": mine, "you": p.id, "move": b.rules.player.move, "reachable": reach, "skills": skills,
        "charges": [{"unit": uid, "yours": uid == p.id, "tiles": [list(t) for t in c.tiles]} for uid, c in b.charges.items()],
        "press": {"kind": b.pending.kind} if b.pending else None,
        "events": b.events, "summary": None,
    }
    if b.summary:
        s = b.summary
        view["summary"] = {"outcome": s["outcome"], "xp": s["xp"], "kills": s["kills"], "bits": s["bits"], "items": stack_views(s["items"]), "part": s["part"]}
    return view


async def _finish(player: Player, b: TacticalBattle) -> None:
    if b.outcome is not None:
        await tactics.settle(player.user, b)


def _battle(player: Player) -> TacticalBattle:
    b = _battles.get(player.user.id)
    if b is None:
        raise CombatError("You are not in a fight.")
    return b


@router.post("/start")
async def start(body: Start, player: Player = Depends(current_user)) -> dict:
    async with _locks[player.user.id]:
        old = _battles.get(player.user.id)
        if old is not None and old.outcome is None:  # (a reloaded page picks the fight up where it was)
            return _view(player, old)
        b = await tactics.start(player.user, body.zone, get_registry())
        _battles[player.user.id] = b
        await _finish(player, b)
        return _view(player, b)


@router.get("/state")
async def state(player: Player = Depends(current_user)) -> dict:
    return _view(player, _battle(player))


@router.post("/act")
async def act(body: Act, player: Player = Depends(current_user)) -> dict:
    async with _locks[player.user.id]:
        b = _battle(player)
        b.act(body.skill, body.move, body.facing, body.target)
        await _finish(player, b)
        return _view(player, b)


@router.post("/press")
async def press(body: PressIn, player: Player = Depends(current_user)) -> dict:
    async with _locks[player.user.id]:
        b = _battle(player)
        b.press(body.quality)
        await _finish(player, b)
        return _view(player, b)


@router.post("/forfeit")
async def forfeit(player: Player = Depends(current_user)) -> dict:
    async with _locks[player.user.id]:
        b = _battles.pop(player.user.id, None)
        if b is not None:
            b.forfeit()
        return {"ok": True}
