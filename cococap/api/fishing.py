"""Fishing, over HTTP, for the app's scene. Every rule is `services.fishing_fight`'s (and through it `services.fishing`'s); this only
keeps the player's current line and turns it into JSON. The skill-check rule: `cast` rolls, `land` gets plain numbers the service clamps."""

import asyncio
import random
import time
from collections import Counter, defaultdict

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from cococap.api import live
from cococap.api.auth import Player, current_user
from cococap.api.views import icon, item_view, plain_text, stack_views
from cococap.registry import get_registry
from cococap.services import accessories, areas, pets, smithing
from cococap.services import fishing
from cococap.services import fishing_fight as ff
from cococap.services.fishing import FishingError

router = APIRouter(prefix="/fishing", tags=["fishing"])

_now = time.time  # (tests stand in a clock)
_lines: dict[int, ff.Line] = {}  # player -> the line the app is showing (kept after it ends, for a Double Hook's Quick cast)
_locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)  # one action at a time per player (a double key press must not cast twice)


class Cast(BaseModel):
    water: str | None = None
    power: float = Field(default=1.0)  # (clamped 0..1 by the service)
    quick: bool = False  # take the Double Hook offer of the last catch


class Land(BaseModel):
    reeled: float = 0.0
    strain_peaks: int = 0
    seconds: float = 0.0
    steer: list[str] = Field(default_factory=list, max_length=64)


def _line_view(line: ff.Line, now: float) -> dict:
    """What the app may know about a line: when it bites, and (once it is up) the fish and how it fights. Never a hidden run's truth."""
    c = line.cast
    view = {"power": line.power, "bite_in": max(0.0, c.bite_at - now), "window": max(0.0, c.deadline - max(now, c.bite_at)),
            "hooked": line.hooked_at is not None, "done": line.done, "quick": c.quick,
            "water": c.water.id if c.water is not None else None, "fish": None, "fight": None}
    if line.hooked_at is not None:
        p = ff.profile(c)
        view["fish"] = item_view(c.fish)
        view["fight"] = {"kind": p.kind, "rise": p.rise, "fall": p.fall, "run_pull": p.run_pull, "run_back": p.run_back, "runs": p.runs,
                         "slack": p.slack, "reel_seconds": p.reel_seconds, "run_seconds": p.run_seconds, "min_seconds": p.min_seconds}
    return view


def _catch_view(catch: fishing.Catch) -> dict:
    notes = []
    if catch.personal_best:
        notes.append(f"A new personal best: {catch.size} cm!")
    if catch.server_record:
        holder = f" (you beat {catch.record_holder})" if catch.record_holder else ""
        notes.append(f"A server record{holder}! +{catch.record_bits:,} bits")
    if catch.slack_bits:
        notes.append(f"Clean reel: {catch.slack_left} slack unused, +{catch.slack_bits:,} bits")
    if catch.streak_bits:
        notes.append(f"Hot Streak: +{catch.streak_bits:,} bits")
    for quest in catch.finished:
        notes.append(f"Quest done: {plain_text(quest.text)} (+{quest.bits:,} bits, +{quest.xp} xp)")
    if catch.part is not None:
        notes.append(plain_text(smithing.part_line(catch.part)))
    if catch.accessory is not None:
        notes.append(plain_text(accessories.accessory_line(catch.accessory)))
    if catch.wild_pet is not None:
        notes.append(plain_text(pets.wild_banner(catch.wild_pet)))
    haul = Counter({catch.fish.id: 1 + catch.extra_fish}) + Counter(catch.extras)
    if catch.bycatch is not None:
        haul[catch.bycatch.id] += 1
    return {"fish": item_view(catch.fish, 1 + catch.extra_fish), "size": catch.size, "xp": catch.xp, "haul": stack_views(haul),
            "bits": catch.quest_bits + catch.record_bits + catch.slack_bits + catch.streak_bits, "notes": notes,
            "hallucination": catch.hallucination}


def _reveals(reveals) -> list[dict]:
    names = {fishing.LEFT: "left", fishing.RIGHT: "right"}
    return [{"before": names.get(b, b), "was": names.get(t, t)} for b, t, _first in reveals]


async def _quests(player: Player, now: float) -> list[dict]:
    try:
        found = await fishing.quests(player.user, now)
    except FishingError:
        return []  # (not open yet)
    return [{"text": plain_text(q.text), "kind": q.kind, "progress": q.progress, "count": q.count, "done": q.done,
             "fish": item_view(q.fish)} for q in found]


@router.get("/waters")
async def waters(player: Player = Depends(current_user)) -> dict:
    """The waters you can fish, each with its fish by distance (what a throw of each power can reach), and today's quests."""
    reg = get_registry()
    rules = reg.fishing.fight
    now = _now()
    opened = await fishing.open_waters(player.user, reg)
    out = []
    for w in opened:
        far = fishing.fish_distances(w)
        out.append({"id": w.id, "name": w.name or w.id, "icon": icon(w.emoji), "description": plain_text(w.description),
                    "fish": [{**item_view(reg.item(fid)), "distance": d} for fid, d in sorted(far.items(), key=lambda kv: kv[1])]})
    radar = await fishing.radar(player.user, reg)
    return {"waters": out, "reach": rules.reach, "quests": await _quests(player, now),
            "radar": {"level": radar.level, "on": radar.on, "batteries": radar.batteries} if radar.level else None,
            "hint": None if opened else await areas.next_location_hint(player.user, "fishing", reg)}


@router.get("/line")
async def current(player: Player = Depends(current_user)) -> dict:
    line = _lines.get(player.user.id)
    return {"line": _line_view(line, _now()) if line is not None and not line.done else None}


@router.post("/cast")
async def cast(body: Cast, player: Player = Depends(current_user)) -> dict:
    async with _locks[player.user.id]:
        now = _now()
        old = _lines.get(player.user.id)
        if old is not None and old.hooked_at is not None and not old.done:
            raise FishingError("You have a fish on the line!")
        line = await ff.cast(player.user, body.water, body.power, random.Random(), now, previous=old, quick=body.quick)
        _lines[player.user.id] = line
        return {"line": _line_view(line, now)}


@router.post("/hook")
async def hook(player: Player = Depends(current_user)) -> dict:
    async with _locks[player.user.id]:
        line = _lines.get(player.user.id)
        if line is None:
            raise FishingError("Cast a line first.")
        now = _now()
        await ff.hook(player.user, line, now)
        return {"line": _line_view(line, now)}


@router.post("/land")
async def land(body: Land, player: Player = Depends(current_user)) -> dict:
    async with _locks[player.user.id]:
        line = _lines.get(player.user.id)
        if line is None:
            raise FishingError("Cast a line first.")
        report = ff.Report(reeled=body.reeled, strain_peaks=body.strain_peaks, seconds=body.seconds, steer=tuple(body.steer))
        out = await ff.settle(player.user, line, report, _now())
        result = {"caught": out.caught, "reason": out.reason, "reveals": _reveals(out.reveals), "quick_seconds": out.quick_seconds,
                  "catch": _catch_view(out.catch) if out.catch is not None else None}
        if out.catch is not None:
            await live.announce_drops(player.username, result["catch"]["haul"])
        return result
