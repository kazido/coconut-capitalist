"""The island you are on, as a painted scene with spots (configs/islands.toml; docs/plans/app-islands.md). The client draws the scene
and the spots; a spot opens a skill screen, a station panel, a person's talk box or the sea map."""

from fastapi import APIRouter, Depends

from cococap.api.auth import Player, current_user
from cococap.api.views import plain_text
from cococap.api.world import tools_view
from cococap.registry import get_registry
from cococap.services import areas

router = APIRouter(tags=["islands"])


@router.get("/island")
async def island(player: Player = Depends(current_user)) -> dict:
    """The current area's scene and spots (people come with their lines), plus the tools you hold. `island` is null for an area with no
    scene painted yet."""
    reg = get_registry()
    area = await areas.current_area(player.user, reg)
    scene = reg.islands.get(area.id)
    view = None
    if scene is not None:
        spots = []
        for s in scene.spots:
            spot = s.model_dump()
            if s.kind.startswith("npc:"):
                npc = reg.world.npcs[s.kind[4:]]
                spot["npc"] = {"id": npc.id, "name": npc.name, "lines": npc.lines}
            spots.append(spot)
        view = {"id": scene.id, "name": scene.name, "width": scene.width, "height": scene.height, "spots": spots}
    return {"area": {"id": area.id, "name": area.name, "description": plain_text(area.description)}, "island": view,
            "tools": await tools_view(player.user)}
