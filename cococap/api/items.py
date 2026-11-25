"""Item details for the app's inventory card: what it is, where it drops, what uses it, what it sells for."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from cococap.api.auth import Player, current_user
from cococap.api.views import item_view, plain_text
from cococap.services import areas, item_info, shop

router = APIRouter(tags=["items"])


def _lines(lines: list[item_info.Line]) -> list[dict]:
    return [{"kind": line.kind, "text": plain_text(line.text)} for line in lines]


@router.get("/items/{item_id}")
async def item_detail(item_id: str, player: Player = Depends(current_user)) -> dict:
    try:
        info = item_info.info(item_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="No such item.") from None
    user = player.user
    owned = (await user.items()).get(item_id, 0) + sum(1 for i in await user.instances() if i.template_id == item_id)
    item = info.item
    sellable = item.sellable and not item.is_instance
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
        "sellable": sellable,
        "sell_here": await shop.sell_price(user, item, 1) if sellable else 0,  # one, here, with your area bonus and haggling
        "shop_problem": await areas.gate_problem(user, "shop"),  # why you can't sell here (None = you can)
    }


class Sell(BaseModel):
    quantity: int = Field(ge=1)


@router.post("/items/{item_id}/sell")
async def sell(item_id: str, body: Sell, player: Player = Depends(current_user)) -> dict:
    """Sell from the inventory card. Every rule (can it be sold, is there a shop here, the price) is `services.shop.sell`'s."""
    earned = await shop.sell(player.user, item_id, body.quantity)
    left = (await player.user.items()).get(item_id, 0)
    return {"earned": earned, "left": left, "bits": player.user.purse}
