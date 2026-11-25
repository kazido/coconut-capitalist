"""The world grid: the tile legend, the hand-made maps, and (next) walking an area and acting on its tiles (services/world.py)."""

from fastapi import APIRouter, Depends

from cococap.api.auth import Player, current_user
from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.registry.models import HandMap

router = APIRouter(prefix="/world", tags=["world"])


def legend_view() -> dict:
    """Every tile kind (the client draws them, the editor paints with them) and the people a map can place."""
    world = get_registry().world
    return {
        "tiles": [t.model_dump() for t in world.tiles.values()],
        "npcs": [{"id": n.id, "name": n.name} for n in world.npcs.values()],
    }


def map_view(m: HandMap) -> dict:
    return m.model_dump()


@router.get("/legend")
async def legend(player: Player = Depends(current_user)) -> dict:
    return legend_view()


@router.get("/maps/{map_id}")
async def hand_map(map_id: str, player: Player = Depends(current_user)) -> dict:
    m = get_registry().world.maps.get(map_id)
    if m is None:
        raise GameRuleError("No such map.")
    return map_view(m)
