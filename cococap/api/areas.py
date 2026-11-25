"""Area menus: the Map lists every area (where you are, what is open, why a locked one is locked); each area page lists its skills' locations. Travel rules live in services/areas.py."""

from fastapi import APIRouter, Depends

from cococap.api.auth import Player, current_user
from cococap.api.views import icon, plain_text
from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.services import areas

router = APIRouter(tags=["areas"])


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


@router.get("/areas")
async def scene_list(player: Player = Depends(current_user)) -> list[dict]:
    """Every area, in sailing order, for the Map page."""
    reg = get_registry()
    st = await areas.state(player.user, reg)
    return [{"id": a.id, "name": a.name, "icon": icon(a.emoji), "art": [f"area_{a.id}"], "skills": list(a.skills),
             "here": i == st.current, "reached": i <= st.highest, "lock": _lock_reason(i, st, reg),
             "can_travel": i != st.current and (i <= st.highest or _lock_reason(i, st, reg) is None)}
            for i, a in enumerate(reg.areas.areas)]


@router.get("/areas/{area_id}")
async def area_page(area_id: str, player: Player = Depends(current_user)) -> dict:
    """One area for its page: per skill it hosts (areas.toml `skills`), that skill's named locations here with their level and why
    each is shut. Which locations belong here comes from areas.spots_at; whether you may use one, from the same gates the actions use."""
    reg = get_registry()
    idx = next((i for i, a in enumerate(reg.areas.areas) if a.id == area_id), None)
    if idx is None:
        raise GameRuleError("There is no such place.")
    area = reg.areas.areas[idx]
    st = await areas.state(player.user, reg)
    here = idx == st.current
    sections = []
    for skill in dict.fromkeys(area.skills):  # (in areas.toml order, once each)
        if skill == "combat":
            sections.append({"skill": skill, "paused": True, "gate": None, "locations": []})
            continue
        gate = await areas.gate_problem(player.user, skill, reg)
        level = await areas.skill_level(player.user, skill)
        locs = []
        for loc in areas.spots_at(idx, skill, reg):
            lock = gate or (f"{skill.capitalize()} level {loc.min_level}" if level < loc.min_level else None) \
                or (None if here else f"Travel to {area.name} first")
            locs.append({"id": loc.id, "name": loc.name, "icon": icon(loc.emoji), "art": [f"location_{loc.id}"],
                         "min_level": loc.min_level, "lock": lock})
        sections.append({"skill": skill, "paused": False, "gate": gate, "locations": locs})
    return {"id": area.id, "name": area.name, "icon": icon(area.emoji), "art": [f"area_{area.id}"],
            "description": plain_text(area.description), "here": here, "sections": sections}


@router.post("/areas/{scene_id}/travel")
async def travel(scene_id: str, player: Player = Depends(current_user)) -> dict:
    """Sail to an area (free if reached; the next new one burns its fuel and needs the ship tier)."""
    area = await areas.travel(player.user, scene_id)
    return {"id": area.id, "name": area.name, "arrival_text": plain_text(area.arrival_text)}
