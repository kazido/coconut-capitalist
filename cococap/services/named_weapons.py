"""Named weapon parts: rare Cores and Bindings that drop from one enemy. Forged at the Forge (services/forge.py) they make a NAMED weapon
of their kind with its own skills; a matching named pair (a SET) makes a rarer set weapon.

A named part's tier is its area's best normal part tier + 1 (cap 8), so it beats anything normal from its area. Rules only (no Discord).
Numbers and the content live in configs/named_weapons.toml; plan: docs/plans/chase-weapons.csv.
"""

import random

from cococap.models.instance import ItemInstance
from cococap.registry import Registry, get_registry
from cococap.registry.models import PART_TIERS, NamedPart
from cococap.services import smithing
from cococap.ui import flair
from cococap.user import User


def _data(part) -> dict:
    """A part's data: an instance's rolled dict, a weapon's part dict, or nothing."""
    return part.rolled if isinstance(part, ItemInstance) else (part or {})


def named_id_of(part) -> str | None:
    return _data(part).get("named") or None


def weapon_named_ids(weapon: ItemInstance | None) -> list[str]:
    """The named parts a weapon was forged from, core first."""
    parts = (weapon.parts or {}) if weapon is not None else {}
    return [n for slot in smithing.WEAPON_PART_TYPES if (n := named_id_of(parts.get(slot)))]


def best_normal_tier(area: int, registry: Registry | None = None) -> int:
    """The area's best normal part tier: the highest tier at least `min_share` of its drops (a 1-in-20000 tier does not count)."""
    reg = registry or get_registry()
    weights = reg.smithing.weights_for_area(area)
    total = sum(weights)
    return max((i + 1 for i, w in enumerate(weights) if total and w / total >= reg.named_weapons.min_share), default=1)


def tier_of(named: NamedPart, registry: Registry | None = None) -> int:
    """The named part's tier: one above its area's best normal tier (cap 8)."""
    return min(PART_TIERS, best_normal_tier(named.area, registry) + 1)


def set_core(core_id: str | None, binding_id: str | None, registry: Registry | None = None) -> NamedPart | None:
    """The set's core when these two named parts are a matching pair (each names the other), else None."""
    if not core_id or not binding_id:
        return None
    reg = registry or get_registry()
    core = reg.named_weapons.part(core_id)
    return core if core.set == binding_id and reg.named_weapons.part(binding_id).set == core_id else None


def weapon_set(weapon: ItemInstance | None, registry: Registry | None = None) -> NamedPart | None:
    """The set core if this weapon is a named set weapon, else None."""
    ids = weapon_named_ids(weapon)
    if len(ids) != 2:
        return None
    return set_core(ids[0], ids[1], registry)


def weapon_name(weapon: ItemInstance | None, registry: Registry | None = None) -> str | None:
    """The named weapon's name ("Sanguine Sword", or the set's name), or None for a normal weapon."""
    ids = weapon_named_ids(weapon)
    if not ids:
        return None
    if (core := weapon_set(weapon, registry)) is not None:
        return core.set_weapon
    return (registry or get_registry()).named_weapons.part(ids[0]).weapon


def named_skills(weapon: ItemInstance | None, registry: Registry | None = None) -> list[str]:
    """The skills a named weapon adds to its pool: its parts' skills, and the set skill for a set."""
    reg = registry or get_registry()
    out: list[str] = []
    for n in weapon_named_ids(weapon):
        out += reg.named_weapons.part(n).skills
    if (core := weapon_set(weapon, reg)) is not None:
        out.append(core.set_skill)
    return list(dict.fromkeys(out))


async def give_part(user: User, named: NamedPart, rng: random.Random, registry: Registry | None = None) -> ItemInstance:
    """Give the player a named part at its tier (rolled traits as any part of that tier; no restricted chance)."""
    reg = registry or get_registry()
    return await smithing.give_part(user, named.slot, tier_of(named, reg), rng, reg, named=named.id)


async def roll_drops(user: User, enemy_id: str, rng: random.Random, registry: Registry | None = None) -> list[str]:
    """Roll each named part an enemy drops (1 in its odds). Returns the lines to show for the parts that dropped."""
    reg = registry or get_registry()
    lines: list[str] = []
    for named in reg.named_weapons.drops_from(enemy_id):
        if rng.randrange(named.drop.odds) == 0:
            part = await give_part(user, named, rng, reg)
            lines.append(smithing.part_line(part, reg))
            lines.append(flair.named_banner(named.name, named.weapon))
    return lines
