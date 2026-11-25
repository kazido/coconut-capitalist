"""The sidebar Bestiary: the foes you have met, with their numbers, where they live and what they drop."""

from fastapi import APIRouter, Depends

from cococap.api.auth import Player, current_user
from cococap.api.views import icon
from cococap.registry import get_registry
from cococap.services import areas

router = APIRouter(tags=["bestiary"])


@router.get("/bestiary")
async def bestiary(player: Player = Depends(current_user)) -> list[dict]:
    """Enemies you have slain, plus every enemy that lives in an area you have reached (combat does not record "seen" yet, so
    reaching the area counts as meeting its foes). Each row has its stats, its zones and its drop chances."""
    reg = get_registry()
    st = await areas.state(player.user, reg)
    index = {a.id: i for i, a in enumerate(reg.areas.areas)}
    combat = await player.user.skill("combat")
    zones_of: dict[str, list[dict]] = {}
    reached: set[str] = set()
    for loc in reg.locations.get("combat", []):
        zone = reg.combat.zones.get(loc.id)
        if zone is None:
            continue
        for eid in [*zone.enemies, *([zone.rare] if zone.rare else [])]:
            zones_of.setdefault(eid, []).append({"id": loc.id, "name": loc.name})
            if index.get(loc.area, 99) <= st.highest:
                reached.add(eid)
    rows = []
    for e in reg.enemies.values():
        kills = combat.kills.get(e.id, 0)
        if not kills and e.id not in reached:
            continue
        table = reg.drop_tables.get(e.drops) if e.drops else None
        total = sum(d.weight for d in table.entries) if table else 0
        drops = []
        for d in table.entries if table else []:
            name = reg.items[d.item].name if d.item in reg.items else (d.item or "Bits")
            drops.append({"name": name, "item": d.item, "chance": round(e.drop_chance * d.weight / total, 1)})
        drops.sort(key=lambda x: -x["chance"])
        rows.append({"id": e.id, "name": e.name, "icon": icon(e.emoji), "art": [f"enemy_{e.id}"], "boss": e.boss, "kills": kills,
                     "hp": e.hp, "shield": e.shield, "attack": e.attack, "speed": e.speed, "zones": zones_of.get(e.id, []), "drops": drops})
    return rows
