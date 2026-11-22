"""The Forge: the one place that makes the specialty weapon types (plan: docs/plans/forge-imbuing.md).

It is a spot on the map: it opens by its `forge` [[gate]] in areas.toml and, like the Travelling Merchant, only works while you are
standing in the area it is in. Weapons themselves are built by `smithing.build_weapon` (nits and all). Rules only (no Discord).
"""

import random

from cococap.errors import GameRuleError
from cococap.models.instance import ItemInstance
from cococap.registry import Registry, get_registry
from cococap.registry.models import ForgeRules
from cococap.services import areas, smithing
from cococap.user import User

FEATURE = "forge"


def config(registry: Registry | None = None) -> ForgeRules:
    reg = registry or get_registry()
    if reg.forge is None:
        raise RuntimeError("configs/forge.toml is missing")
    return reg.forge


async def where_text(user: User, registry: Registry | None = None) -> str | None:
    """Why you cannot use the Forge now (still shut, or you are in another area), or None when you can."""
    reg = registry or get_registry()
    if (problem := await areas.gate_problem(user, FEATURE, reg)) is not None:
        return problem
    home = reg.areas.area_index(reg.areas.gate(FEATURE).area)
    if (await areas.state(user, reg)).current != home:
        area = reg.areas.areas[home]
        return f"{config(reg).name} is in {area.emoji} {area.name}."
    return None


async def is_here(user: User, registry: Registry | None = None) -> bool:
    return await where_text(user, registry) is None


async def forge_weapon(
    user: User,
    kind: str,
    core_id: int,
    binding_id: int,
    picks: dict[int, str | list[str] | None],
    rng: random.Random,
    registry: Registry | None = None,
) -> ItemInstance:
    """Forge one of the specialty weapon types from a core and a binding. You must be at the Forge; the parts and the nits are used up."""
    reg = registry or get_registry()
    if kind not in config(reg).kinds:
        raise GameRuleError("The Forge makes the specialty weapons; the basic ones are made on the Smithing page.")
    if (problem := await where_text(user, reg)) is not None:
        raise GameRuleError(problem)
    return await smithing.build_weapon(user, kind, core_id, binding_id, picks, rng, reg)
