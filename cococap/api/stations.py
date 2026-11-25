"""The world's stations over HTTP: the farm sign, the workbench and the anvil (the World page opens them from their tiles). Thin: every
rule is the skill's service (`farming`, `crafting`, `smithing`); this only turns them into JSON for the panels."""

import random
import time

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from cococap.api.auth import Player, current_user
from cococap.api.views import item_view, plain_text, stack_views
from cococap.registry import get_registry
from cococap.services import crafting, equipment, farming, smithing
from cococap.user import User

router = APIRouter(tags=["stations"])
_now = time.time


async def _hold(user: User, skill: str) -> None:
    """A tool for the skill in your bag counts: hold the newest one if none is held (as the world does)."""
    if await equipment.equipped_stats(user, skill) is None:
        await equipment.auto_equip(user, skill)


# ---- the farm ----------------------------------------------------------------------------------------------------------------
async def farm_view(user: User) -> dict:
    reg = get_registry()
    now = _now()
    farm, _ = await farming.sync(user, now)
    zone = await farming.current_zone(user) or 1  # (the world's farm works field 1 on an island with no field of its own)
    plots = []
    for p in farming.plot_views(farm, reg, now):
        plots.append({"number": p.number, "unlocked": p.unlocked, "ready": p.ready, "watered": p.watered, "golden": p.golden,
                      "cycle": p.cycle, "needed": p.needed, "progress": p.progress,
                      "seed": item_view(reg.item(p.seed_id)) if p.seed_id else None,
                      "crop": item_view(reg.item(p.crop_id)) if p.crop_id else None})
    seeds = []
    for item_id, quantity in (await user.items()).items():
        item = reg.find_item(item_id)
        if item and item.seed and quantity > 0:
            seeds.append({**item_view(item, quantity), "grows": farming.grows_in(item_id, zone, reg)})
    seeds.sort(key=lambda s: (not s["grows"], s["name"]))
    return {"plots": plots, "seeds": seeds, "zone": zone, "next_rain_in": max(0, farming.next_rain(now) - now),
            "deeds": await user.item_quantity(reg.farming.deed_item), "deed": item_view(reg.item(reg.farming.deed_item)),
            "has_can": await equipment.equipped_stats(user, "farming") is not None}


class Plant(BaseModel):
    plot: int
    seed: str


class PlotNo(BaseModel):
    plot: int | None = None  # None: every ready plot


@router.get("/farm")
async def farm(player: Player = Depends(current_user)) -> dict:
    gift = await farming.starter_gift(player.user)  # the free seeds, the first time you open your farm
    await _hold(player.user, "farming")
    return {**await farm_view(player.user), "gift": stack_views(gift)}


@router.post("/farm/plant")
async def plant(body: Plant, player: Player = Depends(current_user)) -> dict:
    await farming.plant(player.user, body.plot, body.seed, _now(), any_zone=True)
    return await farm_view(player.user)


@router.post("/farm/water")
async def water(player: Player = Depends(current_user)) -> dict:
    await _hold(player.user, "farming")
    report = await farming.water(player.user, _now())
    return {**await farm_view(player.user), "watered": {"plots": report.watered, "grew": report.grew}}


@router.post("/farm/harvest")
async def harvest(body: PlotNo, player: Player = Depends(current_user)) -> dict:
    rng, now = random.Random(), _now()
    done = await farming.harvest_all(player.user, rng, now) if body.plot is None else [await farming.harvest(player.user, body.plot, rng, now)]
    got: dict[str, int] = {}
    xp, notes = 0, []
    for h in done:
        got[h.crop_id] = got.get(h.crop_id, 0) + h.amount
        for item_id, n in h.extras.items():
            got[item_id] = got.get(item_id, 0) + n
        xp += h.xp
        if h.part is not None:
            notes.append(plain_text(smithing.part_line(h.part)))
    return {**await farm_view(player.user), "harvest": {"items": stack_views(got), "xp": xp, "notes": notes}}


@router.post("/farm/buy-plot")
async def buy_plot(body: PlotNo, player: Player = Depends(current_user)) -> dict:
    await farming.buy_plot(player.user, body.plot or 0)
    return await farm_view(player.user)


# ---- the workbench -----------------------------------------------------------------------------------------------------------
async def bench_view(user: User) -> dict:
    reg = get_registry()
    owned = await user.items()
    out = []
    for r in crafting.recipes(reg):
        level_ok = not r.skill or await crafting.skill_level(user, r) >= r.min_level
        out.append({
            "id": r.id, "name": r.name, "output": item_view(reg.item(r.output), r.quantity), "bits": r.bits,
            "inputs": [{**item_view(reg.item(i), n), "owned": owned.get(i, 0)} for i, n in r.inputs.items()],
            "needs": f"{r.skill.title()} level {r.min_level}" if r.skill and not level_ok else "",
            "can_make": await crafting.craftable_count(user, r, auto=False) if level_ok else 0,
        })
    out.sort(key=lambda r: (r["can_make"] == 0, r["name"]))
    return {"recipes": out, "bits": user.purse}


class Craft(BaseModel):
    recipe: str
    times: int = Field(default=1, ge=1, le=100)


@router.get("/bench")
async def bench(player: Player = Depends(current_user)) -> dict:
    return await bench_view(player.user)


@router.post("/bench/craft")
async def craft(body: Craft, player: Player = Depends(current_user)) -> dict:
    made = await crafting.craft(player.user, body.recipe, body.times, auto=False)
    await player.user.refresh()
    return {**await bench_view(player.user), "made": stack_views(made.items)}


# ---- the anvil (tools; weapons wait for combat) -------------------------------------------------------------------------------
async def anvil_view(user: User) -> dict:
    reg = get_registry()
    rules = reg.smithing
    parts = []
    for inst in await user.instances():
        slot = inst.template_id.removeprefix("part_")
        if not inst.template_id.startswith("part_") or slot not in smithing.PART_TYPES:
            continue
        parts.append({"id": inst.id, "slot": slot, "tier": int(inst.rolled.get("tier", 1)), "restricted": smithing.is_restricted(inst),
                      "art": [f"part_{slot}_t{int(inst.rolled.get('tier', 1))}"],
                      "label": smithing.part_label(slot, int(inst.rolled.get("tier", 1)), smithing.is_restricted(inst), plain=True),
                      "traits": [{"id": t, "name": rules.trait(t).name, "effect": smithing.trait_effect(t, rules)} for t in inst.traits]})
    parts.sort(key=lambda p: (p["slot"], -p["tier"]))
    return {"kinds": list(smithing.TOOL_KINDS), "parts": parts, "max_traits": rules.max_traits,
            "level": await smithing.smithing_level(user)}


class Smith(BaseModel):
    kind: str
    base: int
    trim: int
    picks: dict[int, str] = Field(default_factory=dict)  # part id -> the trait taken from it


@router.get("/anvil")
async def anvil(player: Player = Depends(current_user)) -> dict:
    return await anvil_view(player.user)


@router.post("/anvil/smith")
async def smith(body: Smith, player: Player = Depends(current_user)) -> dict:
    tool = await smithing.smith(player.user, body.kind, body.base, body.trim, dict(body.picks), random.Random())
    reg = get_registry()
    stats = equipment.effective_stats(tool, reg)
    made = {"name": reg.item(tool.template_id).name, "quality": tool.quality, "power": round(stats.power, 1),
            "traits": [reg.smithing.trait(t).name for p in (tool.parts or {}).values() for t in smithing.part_traits(p)]}
    return {**await anvil_view(player.user), "made": made}
