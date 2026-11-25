"""Area menus: the Map lists every area (where you are, what is open, why a locked one is locked); each area has a menu of its
activities (configs/scenes.toml). Travel rules live in services/areas.py."""

from fastapi import APIRouter, Depends

from cococap.api.auth import Player, current_user
from cococap.api.views import icon, plain_text
from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.services import areas

router = APIRouter(tags=["scenes"])


def _lock_reason(index: int, st: areas.ShipState, reg) -> str | None:
    """Why you cannot sail to area `index` yet (None = you can, or already have)."""
    if index <= st.highest:
        return None
    area = reg.areas.areas[index]
    if index > st.highest + 1:
        return f"Reach {reg.areas.areas[st.highest + 1].name} first"
    fuel = ", ".join(f"{n} {reg.items[i].name if i in reg.items else i}" for i, n in area.fuel.items())
    need = []
    if st.tier < index:
        need.append(f"ship tier {index}")
    if fuel:
        need.append(fuel)
    return "Needs " + " + ".join(need) if need else None


@router.get("/scenes")
async def scene_list(player: Player = Depends(current_user)) -> list[dict]:
    """Every area, in sailing order, for the Map page."""
    reg = get_registry()
    st = await areas.state(player.user, reg)
    return [{"id": a.id, "name": a.name, "icon": icon(a.emoji), "art": [f"area_{a.id}"], "skills": list(a.skills),
             "here": i == st.current, "reached": i <= st.highest, "lock": _lock_reason(i, st, reg),
             "can_travel": i != st.current and (i <= st.highest or _lock_reason(i, st, reg) is None)}
            for i, a in enumerate(reg.areas.areas)]


@router.get("/scenes/{scene_id}")
async def scene(scene_id: str, player: Player = Depends(current_user)) -> dict:
    """An area's menu. The client compares `unlock_level` with the player's skill levels; the server still checks every real action."""
    reg = get_registry()
    area = next((a for a in reg.areas.areas if a.id == scene_id), None)
    if area is None:
        raise GameRuleError("There is no such place.")
    sc = reg.scenes.get(scene_id)
    spots = [s.model_dump(by_alias=False) for s in sc.spots] if sc else []
    for spot in spots:
        if spot["action"].startswith("npc:"):
            npc = reg.world.npcs[spot["action"][4:]]
            spot["npc"] = {"id": npc.id, "name": npc.name, "lines": npc.lines}
    return {"id": area.id, "name": area.name, "icon": icon(area.emoji), "art": [f"area_{area.id}"],
            "description": plain_text(area.description), "spots": spots}


@router.post("/scenes/{scene_id}/travel")
async def travel(scene_id: str, player: Player = Depends(current_user)) -> dict:
    """Sail to an area (free if reached; the next new one burns its fuel and needs the ship tier)."""
    area = await areas.travel(player.user, scene_id)
    return {"id": area.id, "name": area.name, "arrival_text": plain_text(area.arrival_text)}
