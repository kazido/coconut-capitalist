"""The logged-in player: profile, wallet, skill levels and inventory."""

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel

from cococap import art_runtime
from cococap.api import dev
from cococap.api.auth import Player, current_user
from cococap.api.views import icon, item_view, plain_text, stack_views
from cococap.registry import get_registry
from cococap.errors import GameRuleError
from cococap.services import areas, equipment, world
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
    return {"items": views, "tools": await tool_list(player.user)}


WORLD_SLOTS = ("foraging", "mining", "fishing", "farming", "combat")  # the tool slots, in the order the menu shows them (combat = the weapon)


async def tool_list(user: User) -> list[dict]:
    """Every tool you own, one row each. A smithed tool has no single tier: it is two parts (base = the working end, trim = the
    handle), each with its own tier, shown as "base/trim" (5/6) and drawn in those two tiers' colours (art_url)."""
    reg = get_registry()
    held = {s: getattr(await user.equipped_instance(s), "id", None) for s in WORLD_SLOTS}
    out = []
    for inst in await user.instances():
        item = reg.find_item(inst.template_id)
        if item is None or item.tool is None:
            continue
        kind = item.tool.kind
        skill = equipment.skill_for_tool(kind)
        parts = inst.parts or {}
        base = int(parts.get("base", {}).get("tier", item.rarity))
        trim = int(parts.get("trim", {}).get("tier", item.rarity))
        out.append({**item_view(item), "instance_id": inst.id, "kind": kind, "base": base, "trim": trim, "parts": f"{base}/{trim}",
                    "quality": inst.quality, "skill": skill, "power": round(equipment.effective_stats(inst, reg).power, 1),
                    "art_url": f"/art/tool/{kind}/{base}/{trim}.png" if art_runtime.has_kind(kind) else None,
                    "equipped": skill in held and held[skill] == inst.id})
    out.sort(key=lambda t: (-t["power"], -(t["base"] + t["trim"])))
    return out


@router.get("/art/tool/{kind}/{base}/{trim}.png")
async def tool_art(kind: str, base: int, trim: int) -> Response:
    """A smithed tool's picture: the working end in the base part's tier colours, the handle (and its wrap) in the trim's."""
    try:
        png = art_runtime.render_tool(kind, base, trim, trim)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e)) from e
    return Response(png, media_type="image/png", headers={"Cache-Control": "public, max-age=31536000, immutable"})


class Equip(BaseModel):
    instance_id: int


@router.post("/tools/equip")
async def equip_tool(body: Equip, player: Player = Depends(current_user)) -> dict:
    """Hold this tool for its skill (swapping out the one held). There is no empty hand: working always needs a tool."""
    user = player.user
    inst = await user.instance(body.instance_id)
    item = get_registry().find_item(inst.template_id) if inst and inst.owner_id == user.id else None
    skill = equipment.skill_for_tool(item.tool.kind) if item and item.tool else None
    if skill is None:
        raise GameRuleError("That isn't one of your tools.")
    await equipment.equip(user, skill, inst.id)
    return {"tools": await tool_list(user)}
