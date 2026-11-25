"""Location scenes: one illustrated picture per place with clickable spots (configs/scenes.toml). The client draws them."""

from fastapi import APIRouter, Depends

from cococap.api.auth import Player, current_user
from cococap.errors import GameRuleError
from cococap.registry import get_registry

router = APIRouter(tags=["scenes"])


@router.get("/scenes")
async def scene_list(player: Player = Depends(current_user)) -> list[dict]:
    """Every location with a scene (the Map page's list)."""
    return [{"id": s.id, "name": s.name} for s in get_registry().scenes.values()]


@router.get("/scenes/{scene_id}")
async def scene(scene_id: str, player: Player = Depends(current_user)) -> dict:
    """A scene and its spots. The client compares `unlock_level` with the player's skill levels; the server still checks every real action."""
    reg = get_registry()
    sc = reg.scenes.get(scene_id)
    if sc is None:
        raise GameRuleError("There is no such place.")
    view = sc.model_dump(by_alias=False)
    for spot in view["spots"]:
        if spot["action"].startswith("npc:"):
            npc = reg.world.npcs[spot["action"][4:]]
            spot["npc"] = {"id": npc.id, "name": npc.name, "lines": npc.lines}
    return view
