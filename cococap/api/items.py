"""Item details for the app's inventory card: what it is, where it drops, what uses it, what it sells for."""

from fastapi import APIRouter, Depends, HTTPException

from cococap.api.auth import Player, current_user
from cococap.api.views import item_view, plain_text
from cococap.services import item_info

router = APIRouter(tags=["items"])


def _lines(lines: list[item_info.Line]) -> list[dict]:
    return [{"kind": line.kind, "text": plain_text(line.text)} for line in lines]


@router.get("/items/{item_id}")
async def item_detail(item_id: str, player: Player = Depends(current_user)) -> dict:
    try:
        info = item_info.info(item_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="No such item.") from None
    owned = (await player.user.items()).get(item_id, 0)
    item = info.item
    return {
        "item": item_view(item, owned),
        "description": plain_text(item.description),
        "wiki": plain_text(item.wiki),
        "rarity_name": item.rarity_name,
        "sell_price": info.sell_price,
        "sell_bonuses": _lines(info.sell_bonuses),
        "sources": _lines(info.sources),
        "uses": _lines(info.uses),
        "quest": item.is_quest,
    }
