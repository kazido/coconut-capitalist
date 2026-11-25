"""The logged-in player: profile, wallet, skill levels and inventory."""

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from cococap.api import dev
from cococap.api.auth import Player, current_user
from cococap.api.views import icon, item_view, plain_text, stack_views
from cococap.registry import get_registry
from cococap.services import areas, world
from cococap.user import SKILL_MODELS, User

router = APIRouter(tags=["player"])


async def skill_levels(user: User) -> list[dict]:
    skills = []
    for name in SKILL_MODELS:
        xp = (await user.skill(name)).xp
        level = User.xp_to_level(xp)
        floor, nxt = User.level_to_xp(level), User.level_to_xp(level + 1)
        skills.append({"skill": name, "level": level, "xp": xp, "progress": round((xp - floor) / max(1, nxt - floor), 3)})
    return skills


@router.get("/me")
async def me(player: Player = Depends(current_user)) -> dict:
    user = player.user
    await user.refresh()  # (the bot may have changed the save since this handle was made)
    return {
        "username": player.username,
        "name": user.name,
        "bits": user.purse,
        "tokens": user.tokens,
        "luckbucks": user.luckbucks,
        "skills": await skill_levels(user),
        "area": await area_view(user),
        "dev": dev.enabled() and user.id == dev.DEV_ID,  # the app shows the Dev page
    }


async def area_view(user: User) -> dict:
    """Where the player is: the Map hub's heading, and which skills this area has (the hub's buttons)."""
    area = await areas.current_area(user)
    return {"id": area.id, "name": area.name, "icon": icon(area.emoji), "art": [f"area_{area.id}"],
            "description": plain_text(area.description), "skills": list(area.skills)}


@router.get("/inventory")
async def inventory(player: Player = Depends(current_user)) -> dict:
    # Tools are unique instances, not stacks: show each kind you own as one tile (the count is how many you hold).
    stacks = dict(await player.user.items())
    best_tier: dict[str, int] = {}  # parts: the tile wears the art of the best tier you hold
    for inst in await player.user.instances():
        stacks[inst.template_id] = stacks.get(inst.template_id, 0) + 1
        if inst.template_id.startswith("part_"):
            tier = int(inst.rolled.get("tier", 1))
            best_tier[inst.template_id] = max(best_tier.get(inst.template_id, 0), tier)
    views = stack_views(stacks)
    for v in views:
        if v["id"] in best_tier:
            v["art"] = [f"{v['id']}_t{best_tier[v['id']]}", *v["art"]]
    return {"items": views}


# ---- the sea map: the islands and sailing between them ------------------------------------------------------------------------
async def sea_view(user: User) -> dict:
    """Every island: where you are, which you have reached (free to sail back to), and what the next one needs (ship tier, fuel)."""
    reg = get_registry()
    st = await areas.state(user, reg)
    out = []
    for i, a in enumerate(reg.areas.areas):
        reached, nxt = i <= st.highest, i == st.highest + 1
        needs = []
        if nxt:
            if st.tier < i:
                needs.append(f"Ship tier {i} (you have {st.tier})")
            needs += [f"{item_view(reg.item(f))['name']} ×{n}" for f, n in a.fuel.items()]
        out.append({"id": a.id, "name": a.name, "icon": icon(a.emoji), "art": [f"area_{a.id}"], "description": plain_text(a.description),
                    "here": i == st.current, "reached": reached, "next": nxt, "needs": needs,
                    "has_map": reg.world.hub_of(a.id) is not None})
    return {"islands": out, "ship": {"tier": st.tier, "max_tier": len(reg.areas.ship_tiers)}}


class Sail(BaseModel):
    area: str


@router.get("/sea")
async def sea(player: Player = Depends(current_user)) -> dict:
    return await sea_view(player.user)


@router.post("/sea/sail")
async def sail(body: Sail, player: Player = Depends(current_user)) -> dict:
    """Sail to an island (any you reached is free; the next new one burns its fuel). Leaving banks a quarry's pack and ends the visit."""
    await world.bank_cave(player.user)
    await areas.travel(player.user, body.area)
    world.leave(player.user.id)
    return await sea_view(player.user)
