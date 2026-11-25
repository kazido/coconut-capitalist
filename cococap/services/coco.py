"""Coco the tutorial guy: sells the starter tool of a skill for bits, to a player who has none (lost it, or sold it).

The free starter tools are still claimed once, on signup (shop.claim_starter_tools). Coco is the way back once that is spent.
Rules only (no API). The price lives in configs/world.toml (`coco_price`).
"""

from cococap.constants import STARTER_TOOLS
from cococap.errors import GameRuleError
from cococap.registry import Registry, get_registry
from cococap.registry.models import Item
from cococap.services import equipment
from cococap.services.legacy_tools import give_starter_tool
from cococap.user import InsufficientFunds, User


def _starter(skill: str, reg: Registry) -> Item:
    for item_id in STARTER_TOOLS:
        item = reg.item(item_id)
        if equipment.skill_for_tool(item.tool.kind) == skill:
            return item
    raise GameRuleError("Coco doesn't sell tools for that.")


async def offers(user: User, registry: Registry | None = None) -> list[dict]:
    """Every starter tool Coco sells, one per skill, with whether you already hold one (the window's rows)."""
    reg = registry or get_registry()
    out = []
    for item_id in STARTER_TOOLS:
        item = reg.item(item_id)
        skill = equipment.skill_for_tool(item.tool.kind)
        out.append({"skill": skill, "name": item.name, "emoji": item.emoji, "price": reg.world.coco_price,
                    "owned": await equipment.equipped_stats(user, skill, reg) is not None})
    return out


async def buy_tool(user: User, skill: str, registry: Registry | None = None) -> str:
    """Pay for the starter tool of this skill and equip it. Returns its name. Refused if you already hold a tool for the skill."""
    reg = registry or get_registry()
    item = _starter(skill, reg)
    if await equipment.equipped_stats(user, skill, reg) is not None:
        raise GameRuleError(f"You already have a tool for {skill}.")
    price = reg.world.coco_price
    try:
        await user.remove_bits(price)
    except InsufficientFunds:
        raise GameRuleError(f"You need {price:,} bits for a {item.name}.") from None
    try:
        await give_starter_tool(user, item.id, reg)
    except Exception:
        await user.add_bits(price)  # the tool never arrived: give the bits back
        raise
    await equipment.auto_equip(user, skill, reg)
    return item.name
