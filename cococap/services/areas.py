"""Areas and the ship (configs/areas.toml). No Discord here.

A player has a ship tier (0 = no ship yet), the highest area they have reached, and the area they are in now. Skills and sites open
by `[[gate]]` (area reached + maybe a level); a skill's spots are only at the areas that host it, plus one rotating spot a day, and you
use the spots of the area you are IN (`open_location_list`). Travelling to an area you have already reached is free; the first trip to the
next one burns its fuel and needs the ship tier. State is one small JSON document per player (services.community), so no migration.
"""

import time
from dataclasses import dataclass

from cococap.errors import GameRuleError
from cococap.registry import Registry, get_registry
from cococap.registry.models import LOCATIONS_PER_AREA, Area, Location, ShipTier
from cococap.services import community, payment
from cococap.user import User

SKILLS = ("mining", "fishing", "foraging", "farming", "combat")  # the skills with locations and a saved level


class AreaError(GameRuleError):
    """A rule was broken; the message is safe to show the player."""


@dataclass(frozen=True)
class ShipState:
    tier: int  # 0 = no ship
    current: int  # index into the registry's areas
    highest: int


def _key(user_id: int) -> str:
    return f"ship:{user_id}"


_DEFAULT = {"tier": 0, "current": 0, "highest": 0}


def _clean(data: dict, reg: Registry) -> ShipState:
    last = len(reg.areas.areas) - 1
    highest = min(max(int(data.get("highest", 0)), 0), last)
    current = min(max(int(data.get("current", 0)), 0), highest)
    return ShipState(min(max(int(data.get("tier", 0)), 0), len(reg.areas.ship_tiers)), current, highest)


async def state(user: User, registry: Registry | None = None) -> ShipState:
    reg = registry or get_registry()
    return _clean(await community.read(_key(user.id), _DEFAULT), reg)


async def current_area(user: User, registry: Registry | None = None) -> Area:
    reg = registry or get_registry()
    return reg.areas.areas[(await state(user, reg)).current]


def area_of_location(n: int) -> int:
    """The index of the area that location `n` (1-based) lives in: two locations per area."""
    return (n - 1) // LOCATIONS_PER_AREA


async def skill_level(user: User, skill: str) -> int:
    return User.xp_to_level((await user.skill(skill)).xp)


# ---- gates: when a skill or site opens (docs/plans/map-world.md) ------------------------------------------------------------------------
async def gate_problem(user: User, feature: str, registry: Registry | None = None) -> str | None:
    """Why `feature` (a skill or site, see `[[gate]]` in areas.toml) is still shut for you, or None when it is open. It uses the
    farthest area you have EVER reached: once opened, a skill or site stays open (travel back is free)."""
    reg = registry or get_registry()
    g = reg.areas.gate(feature)
    st = await state(user, reg)
    problems = []
    if reg.areas.area_index(g.area) > st.highest:
        problems.append(f"reach {reg.areas.areas[reg.areas.area_index(g.area)].name}")
    if g.skill is not None and await skill_level(user, g.skill) < g.level:
        problems.append(f"{g.skill} level {g.level}")
    return f"{feature.replace('_', ' ').capitalize()} opens when you " + " and ".join(problems) + "." if problems else None


async def is_open(user: User, feature: str, registry: Registry | None = None) -> bool:
    return await gate_problem(user, feature, registry) is None


async def require(user: User, feature: str, registry: Registry | None = None, error: type[GameRuleError] = None) -> None:
    """Raise (AreaError, or the caller's own error type) with the reason when `feature` is shut. Services call this at the action."""
    if (problem := await gate_problem(user, feature, registry)) is not None:
        raise (error or AreaError)(problem)


# ---- skill spots: a skill only exists at the areas that list it, plus one rotating spot a day ----------------------------------------
def rotating_location(registry: Registry | None = None, day: int | None = None) -> Location | None:
    """Today's bonus spot, the same for everyone: one location from the rotating pool (locations of areas that do NOT host that
    skill), picked by the UTC day. It opens at its own themed area."""
    reg = registry or get_registry()
    pool = [loc for skill in SKILLS for loc in reg.locations.get(skill, []) if not loc.fixed]
    if not pool:
        return None
    day = int(time.time() // 86400) if day is None else day
    return pool[(day * 7919) % len(pool)]  # (a prime stride so consecutive days jump around the pool)


def spots_at(area_index: int, skill: str, registry: Registry | None = None, day: int | None = None) -> list[Location]:
    """Every location of `skill` at an area, by level or not: its fixed spots, plus today's rotating spot if it is here."""
    reg = registry or get_registry()
    area_id = reg.areas.areas[area_index].id
    spots = [loc for loc in reg.locations.get(skill, []) if loc.area == area_id and loc.fixed]
    bonus = rotating_location(reg, day)
    if bonus is not None and bonus.skill == skill and bonus.area == area_id:
        spots.append(bonus)
    return spots


async def open_location_list(user: User, skill: str, registry: Registry | None = None, day: int | None = None) -> list[Location]:
    """The locations of a skill you can use right now: the skill is open (its gate), the spot is in the area you are IN, and you
    have its level. Empty when this area has no spots of the skill."""
    reg = registry or get_registry()
    if not await is_open(user, skill, reg):
        return []
    level = await skill_level(user, skill)
    st = await state(user, reg)
    return [loc for loc in spots_at(st.current, skill, reg, day) if loc.min_level <= level]


def location(skill: str, location_id: str, registry: Registry | None = None) -> Location:
    """One named location by id (saved in player state). Raises AreaError for an unknown id."""
    reg = registry or get_registry()
    for loc in reg.locations.get(skill, []):
        if loc.id == location_id:
            return loc
    raise AreaError("There is no such location.")


async def next_location_hint(user: User, skill: str, registry: Registry | None = None, day: int | None = None) -> str | None:
    """Why there is not more of this skill to do here: the skill is shut, a spot here needs a level, or this area has no spots of it
    (then it names the areas that do). None when every spot here is open."""
    reg = registry or get_registry()
    if (problem := await gate_problem(user, skill, reg)) is not None:
        return problem
    st = await state(user, reg)
    level = await skill_level(user, skill)
    here = spots_at(st.current, skill, reg, day)
    if not here:
        names = [reg.areas.areas[i].name for i in reg.areas.host_areas(skill)]
        return f"No {skill} here. Try " + ", ".join(names) + "."
    shut = [loc for loc in here if loc.min_level > level]
    return f"Needs level {shut[0].min_level} {skill} for {shut[0].name}" if shut else None


async def merchant_sells(user: User, item_id: str, registry: Registry | None = None) -> bool:
    """Does the merchant of the area you are in sell this item (and has the shop opened for you)?"""
    reg = registry or get_registry()
    return await is_open(user, "shop", reg) and item_id in (await current_area(user, reg)).shop


async def ship_xp_bonus(user: User, registry: Registry | None = None) -> float:
    """What your ship adds to every skill's xp (0.03 = +3%): `ship.xp_per_tier` for every tier you have built."""
    reg = registry or get_registry()
    return (await state(user, reg)).tier * reg.areas.ship_xp_per_tier


def next_tier(st: ShipState, reg: Registry) -> ShipTier | None:
    """The ship upgrade to buy next (tier 1 builds the ship), or None when the ship is fully upgraded."""
    tiers = reg.areas.ship_tiers
    return tiers[st.tier] if st.tier < len(tiers) else None


async def _levels(user: User) -> dict[str, int]:
    return {skill: await skill_level(user, skill) for skill in SKILLS}


async def upgrade_ship(user: User, registry: Registry | None = None) -> ShipTier:
    """Build the ship (first time) or upgrade it one tier: skill floors are checked, then bits and parts are taken together."""
    reg = registry or get_registry()
    st = await state(user, reg)
    tier = next_tier(st, reg)
    if tier is None:
        raise AreaError("Your ship is fully upgraded.")
    levels = await _levels(user)
    # ANY ONE skill at its floor is enough; the other skills stay gated by their own location levels.
    if not any(levels[skill] >= need for skill, need in tier.skill_floors.items()):
        floor = min(tier.skill_floors.values())
        best = max(levels.values())
        raise AreaError(f"The {tier.name} needs level {floor} in any one skill (your best is {best}).")
    await payment.pay(user, tier.bits, tier.parts, reg, AreaError)

    def bump(data: dict) -> None:
        data.update({"tier": st.tier + 1, "current": st.current, "highest": st.highest})

    try:
        await community.update(_key(user.id), _DEFAULT, bump)
    except Exception:
        await payment.refund(user, tier.bits, tier.parts)
        raise
    return tier


async def travel(user: User, area_id: str, registry: Registry | None = None) -> Area:
    """Sail to an area. Any area you have reached is free; the next new one needs the ship tier and burns its fuel."""
    reg = registry or get_registry()
    areas = reg.areas.areas
    target = next((i for i, a in enumerate(areas) if a.id == area_id), None)
    if target is None:
        raise AreaError("There is no such area.")
    st = await state(user, reg)
    if target == st.current:
        raise AreaError(f"You are already in {areas[target].name}.")
    if target > st.highest + 1:
        raise AreaError(f"You must reach {areas[st.highest + 1].name} first.")
    area = areas[target]
    burned = target > st.highest
    if burned:
        if st.tier < target:
            raise AreaError(f"You need ship tier {target} to sail to {area.name}.")
        await payment.pay(user, 0, area.fuel, reg, AreaError)

    def move(data: dict) -> None:
        latest = _clean(data, reg)
        data.update({"tier": latest.tier, "current": target, "highest": max(latest.highest, target)})

    try:
        await community.update(_key(user.id), _DEFAULT, move)
    except Exception:
        if burned:
            await payment.refund(user, 0, area.fuel)
        raise
    return area


# ---- Overdrive: a burned fuel boosts every skill for a while (state rides in the ship doc, so no migration).


async def overdrive_state(user: User, registry: Registry | None = None) -> tuple[Area, int] | None:
    """The running overdrive as (its area, seconds left), or None. A malformed or ended entry counts as none."""
    reg = registry or get_registry()
    raw = (await community.read(_key(user.id), _DEFAULT)).get("overdrive")
    try:
        area, left = reg.areas.areas[int(raw["area"])], int(raw["until"] - time.time())
    except (TypeError, KeyError, ValueError, IndexError):
        return None
    return (area, left) if left > 0 and area.overdrive else None


async def overdrive_bonus(user: User, registry: Registry | None = None) -> tuple[float, float]:
    """(skill xp bonus, drop_amount bonus) of the running overdrive; (0, 0) when none."""
    running = await overdrive_state(user, registry)
    od = running[0].overdrive if running else None
    return (od.xp, od.drop_amount) if od else (0.0, 0.0)


async def burn_fuel(user: User, area_id: str, registry: Registry | None = None) -> Area:
    """Burn one of an area's fuel for an overdrive. The same fuel adds time (capped); a different fuel replaces the running one."""
    reg = registry or get_registry()
    areas = reg.areas.areas
    idx = next((i for i, a in enumerate(areas) if a.id == area_id), None)
    if idx is None or not areas[idx].fuel:
        raise AreaError("That has no fuel to burn.")
    area = areas[idx]
    if idx > (await state(user, reg)).highest:
        raise AreaError(f"You have not reached {area.name} yet.")
    await payment.pay(user, 0, area.fuel, reg, AreaError)
    add, cap = reg.areas.overdrive_minutes * 60, reg.areas.overdrive_max_minutes * 60

    def burn(data: dict) -> None:
        old = data.get("overdrive")
        now = time.time()
        left = max(float(old["until"]) - now, 0) if isinstance(old, dict) and old.get("area") == idx else 0
        data["overdrive"] = {"area": idx, "until": now + min(left + add, cap)}

    try:
        await community.update(_key(user.id), _DEFAULT, burn)
    except Exception:
        await payment.refund(user, 0, area.fuel)
        raise
    return area
