"""The Forge: the one place that makes the specialty weapon types (plan: docs/plans/forge-imbuing.md).

It is a spot on the map: it opens by its `forge` [[gate]] in areas.toml and, like the Travelling Merchant, only works while you are
standing in the area it is in. Weapons themselves are built by `smithing.build_weapon` (nits and all). Rules only (no Discord).
"""

import random

from cococap.errors import GameRuleError
from cococap.models.instance import ItemInstance
from cococap.registry import Registry, get_registry
from cococap.registry.models import ForgeRules, Imbuer
from cococap.services import areas, named_weapons, smithing
from cococap.user import InsufficientFunds, User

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


async def stands_here(user: User, feature: str, registry: Registry | None = None) -> bool:
    """Whether you are standing in the area of this place's gate ("forge", "dune_wizard", "glade_wizard") and it is open. The Map
    uses this to show only the places around you (it ignores the test world's anywhere shortcut)."""
    reg = registry or get_registry()
    return await areas.is_open(user, feature, reg) and (await areas.state(user, reg)).current == reg.areas.area_index(reg.areas.gate(feature).area)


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
    """Forge one of the specialty weapon types from a core and a binding. You must be at the Forge; the parts and the nits are used up.

    A NAMED part (configs/named_weapons.toml) decides the weapon instead: one named part and a normal part of the other slot make the
    named weapon of the named part's kind (`kind` is ignored); a matching named pair makes the set weapon, +1 tier on both parts (cap 8).
    Two unrelated named parts are refused."""
    reg = registry or get_registry()
    named_ids = [n for n in (named_weapons.named_id_of(await user.instance(core_id)), named_weapons.named_id_of(await user.instance(binding_id))) if n]
    if named_ids:
        return await _forge_named(user, core_id, binding_id, picks, rng, reg)
    if kind not in config(reg).kinds:
        raise GameRuleError("The Forge makes the specialty weapons; the basic ones are made on the Smithing page.")
    if (problem := await where_text(user, reg)) is not None:
        raise GameRuleError(problem)
    weapon = await smithing.build_weapon(user, kind, core_id, binding_id, picks, rng, reg)
    await user.inc_stat("forged")  # quests
    return weapon


async def _forge_named(
    user: User,
    core_id: int,
    binding_id: int,
    picks: dict[int, str | list[str] | None],
    rng: random.Random,
    reg: Registry,
) -> ItemInstance:
    """The named weapon (or the set weapon) a named part makes. The Forge only, like every specialty weapon."""
    if (problem := await where_text(user, reg)) is not None:
        raise GameRuleError(problem)
    core, binding = await user.instance(core_id), await user.instance(binding_id)
    core_named, binding_named = named_weapons.named_id_of(core), named_weapons.named_id_of(binding)
    if core_named and binding_named:
        named = named_weapons.set_core(core_named, binding_named, reg)
        if named is None:
            raise GameRuleError("Two named parts only make a weapon as a matching set (each names the other).")
        bonus = 1
    else:
        named = reg.named_weapons.part(core_named or binding_named)
        bonus = 0
    weapon = await smithing.build_weapon(user, named.kind, core_id, binding_id, picks, rng, reg, bonus_tier=bonus)
    await user.inc_stat("forged")  # quests
    return weapon


# ---- imbuing: the two wizards put an element on a loose weapon part ------------------------------------------------------------------------
def imbuer(imbuer_id: str, registry: Registry | None = None) -> Imbuer:
    reg = registry or get_registry()
    try:
        return config(reg).imbuer(imbuer_id)
    except StopIteration:
        raise GameRuleError("Unknown wizard.") from None


def spirit_of(element: str) -> str:
    return f"spirit_of_{element}"


async def imbuer_where_text(user: User, imbuer_id: str, registry: Registry | None = None) -> str | None:
    """Why this wizard cannot help you now (his gate area is not reached yet, or you are not standing in it), or None."""
    reg = registry or get_registry()
    who = imbuer(imbuer_id, reg)
    if (problem := await areas.gate_problem(user, who.id, reg)) is not None:
        return problem
    home = reg.areas.area_index(reg.areas.gate(who.id).area)
    if (await areas.state(user, reg)).current != home:
        area = reg.areas.areas[home]
        return f"{who.name} is in {area.emoji} {area.name}."
    return None


async def imbuer_is_here(user: User, imbuer_id: str, registry: Registry | None = None) -> bool:
    return await imbuer_where_text(user, imbuer_id, registry) is None


async def imbue(user: User, imbuer_id: str, part_id: int, element: str, registry: Registry | None = None) -> ItemInstance:
    """A wizard imbues one of your loose parts with `element`. He only takes his own part type (cores or bindings), only in his own
    area, and for one spirit of that element plus a bits fee by the part's tier. A part holds one element: imbuing replaces the old one.
    Nothing is taken unless every check passes."""
    reg = registry or get_registry()
    who = imbuer(imbuer_id, reg)
    if element not in {e.id for e in config(reg).elements}:
        raise GameRuleError("Unknown element.")
    if (problem := await imbuer_where_text(user, imbuer_id, reg)) is not None:
        raise GameRuleError(problem)
    part = await user.instance(part_id)
    if part is None or part.owner_id != user.id or not part.template_id.startswith("part_"):
        raise GameRuleError("Pick a part you own.")
    slot = part.template_id.removeprefix("part_")
    if slot != who.part:
        raise GameRuleError(f"{who.name} only imbues {who.part} parts.")
    if smithing.element_of(part) == element:
        raise GameRuleError(f"That {slot} is already imbued with {config(reg).element(element).name}.")
    spirit = spirit_of(element)
    if await user.item_quantity(spirit) < 1:
        raise GameRuleError(f"You need a {reg.item(spirit).name} for that.")
    fee = who.fee[int(part.rolled.get("tier", 1)) - 1]
    try:
        await user.remove_bits(fee)
    except InsufficientFunds:
        raise GameRuleError(f"{who.name} wants {fee:,} bits for that part.") from None
    await user.remove_item(spirit, 1)
    await user.set_instance_rolled(part.id, {**part.rolled, "element": element})
    await user.inc_stat(f"imbued:{slot}")  # quests (imbued:core / imbued:binding)
    return await user.instance(part.id)


def weapon_elements(weapon: ItemInstance | None) -> list[str]:
    """The elements on a weapon's parts: core first, then binding, none left out (so the same element twice is a Resonance)."""
    parts = (weapon.parts or {}) if weapon is not None else {}
    return [e for slot in smithing.WEAPON_PART_TYPES if (e := smithing.element_of(parts.get(slot)))]
