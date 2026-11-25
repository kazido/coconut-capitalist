"""The logged-in player: profile, wallet, skill levels and inventory."""

from fastapi import APIRouter, Depends

from cococap.api import dev
from cococap.api.auth import Player, current_user
from cococap.api.views import icon, plain_text, stack_views
from cococap.services import areas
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
    return {"items": stack_views(await player.user.items())}
