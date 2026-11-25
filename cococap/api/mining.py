"""The mine, over HTTP. Every rule is `services.mining`'s; this only keeps the player's run (as the Discord mine screen does) and
draws it. A run that finishes is banked right away (`settle_run`), the same as on Discord, and its rare finds go to the live feed."""

import asyncio
import random
import re
from collections import defaultdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from cococap.api import live
from cococap.api.auth import Player, current_user
from cococap.api.views import dig_view, icon, run_view, stack_views
from cococap.registry import get_registry
from cococap.services import accessories, areas, mining, pets, smithing
from cococap.services.mining import MineRun, MiningError
from cococap.user import User

router = APIRouter(prefix="/mining", tags=["mining"])

_runs: dict[int, MineRun] = {}  # player -> the run the app is showing (finished runs stay until the next start, for the result page)
_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)  # one action at a time per player (a double key press must not dig twice)
_summaries: dict[int, dict] = {}


class Start(BaseModel):
    location: str | None = None


class Move(BaseModel):
    step: int = Field(ge=-1, le=1)


class Dig(BaseModel):
    strike: float = Field(default=0.0, ge=0.0, le=1.0)


_MARKUP = re.compile(r"<a?:\w+:\d+>|\*\*|__")


def _plain(line: str) -> str:
    """A Discord-formatted line as plain text (custom emoji tokens and bold marks removed)."""
    return " ".join(_MARKUP.sub("", line).split())


def _run_of(user: User) -> MineRun:
    run = _runs.get(user.id) or mining.live_run(user.id)  # (a mine started on Discord can be carried on here)
    if run is None:
        raise MiningError("You're not in a mine. Start one first.")
    _runs[user.id] = run
    return run


async def _finish(player: Player, run: MineRun) -> None:
    """Bank a run that just ended, once, and keep its result for the page."""
    if not run.finished or run.settled:
        return  # (settle_run is idempotent anyway; this keeps the first result and announces drops once)
    summary = await mining.settle_run(player.user, run)
    notes = []
    if summary.part is not None:
        notes.append(_plain(smithing.part_line(summary.part)))
    if summary.accessory is not None:
        notes.append(_plain(accessories.accessory_line(summary.accessory)))
    if summary.wild_pet is not None:
        notes.append(_plain(pets.wild_banner(summary.wild_pet)))
    haul = stack_views(summary.haul)
    _summaries[player.user.id] = {"outcome": summary.outcome, "haul": haul, "xp": summary.xp, "lodes": summary.lodes,
                                  "depth": summary.depth, "notes": notes}
    await live.announce_drops(player.username, haul)


def _state(player: Player, run: MineRun, event: dict | None = None) -> dict:
    return {"run": run_view(run), "event": event, "summary": _summaries.get(player.user.id) if run.finished else None}


@router.get("/sites")
async def sites(player: Player = Depends(current_user)) -> dict:
    reg = get_registry()
    places = {loc.id: loc for loc in reg.locations.get("mining", [])}
    open_sites = await mining.open_mines(player.user, reg)
    return {"sites": [{"id": s.id, "name": places[s.id].name if s.id in places else s.id,
                       "icon": icon(places[s.id].emoji if s.id in places else None)} for s in open_sites],
            "hint": await areas.next_location_hint(player.user, "mining", reg)}  # why there is no (or no more) mine here, e.g. "Mining opens when you reach Rust Belt."


@router.get("/run")
async def current(player: Player = Depends(current_user)) -> dict:
    run = _runs.get(player.user.id) or mining.live_run(player.user.id)
    if run is None:
        return {"run": None, "event": None, "summary": None}
    _runs[player.user.id] = run
    return _state(player, run)


@router.post("/start")
async def start(body: Start, player: Player = Depends(current_user)) -> dict:
    async with _locks[player.user.id]:
        old = _runs.get(player.user.id)
        if old is not None and not old.finished:
            await mining.abandon_run(player.user, old)  # (as the Discord page does when you walk away mid-mine)
        run = await mining.start_run(player.user, random.Random(), location=body.location)
        _runs[player.user.id] = run
        _summaries.pop(player.user.id, None)
        return _state(player, run)


async def _act(player: Player, action) -> dict:
    async with _locks[player.user.id]:
        run = _run_of(player.user)
        if run.finished:
            raise MiningError("This mine is finished.")
        event = await action(run)
        await _finish(player, run)
        return _state(player, run, event)


@router.post("/move")
async def move(body: Move, player: Player = Depends(current_user)) -> dict:
    async def act(run: MineRun) -> None:
        run.move(body.step)

    return await _act(player, act)


@router.post("/dig")
async def dig(body: Dig, player: Player = Depends(current_user)) -> dict:
    async def act(run: MineRun) -> dict:
        return {"kind": "dig", "strike": body.strike, **dig_view(run.dig(body.strike))}

    return await _act(player, act)


@router.post("/bomb")
async def bomb(player: Player = Depends(current_user)) -> dict:
    async def act(run: MineRun) -> dict:
        return {"kind": "bomb", **dig_view(await mining.use_bomb(player.user, run))}

    return await _act(player, act)


@router.post("/brace")
async def brace(player: Player = Depends(current_user)) -> dict:
    async def act(run: MineRun) -> dict:
        run.brace()
        return {"kind": "brace"}

    return await _act(player, act)


@router.post("/ping")
async def ping(player: Player = Depends(current_user)) -> dict:
    async def act(run: MineRun) -> dict:
        run.ping()
        return {"kind": "ping"}

    return await _act(player, act)


@router.post("/leave")
async def leave(player: Player = Depends(current_user)) -> dict:
    async def act(run: MineRun) -> dict:
        run.leave()
        return {"kind": "leave"}

    return await _act(player, act)
