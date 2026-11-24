"""Pets: find them in the wild while you play a skill, feed them crops, and the active one helps you everywhere.

* A pet species has one or more **bonuses** (``stat`` + value, in ``configs/pets.toml``). The game looks the stats up with
  ``bonuses(user)``: fishing asks for ``bite_speed``, mining for ``danger_reduction``, the Work button for ``work_bonus``...
* A bonus is its configured value x **stars** (a duplicate adds one) x **level** (fed crops; a fresh pet does a tenth of it, see ``level_floor``).
* A **Spirit** item, given to a pet, adds +15% xp in its skill while that pet is active.
* One pet is active at a time. Everything that changes the pet house goes through ``User.update_pethouse`` (one transaction).
"""

import math
import random
import time
from dataclasses import dataclass

from cococap import emojis
from cococap.errors import GameRuleError
from cococap.models.pethouse import CURVE_VERSION, OwnedPet, Pethouse
from cococap.registry import Item, Pet, Registry, get_registry
from cococap.services import areas, payment
from cococap.user import User

LEGACY_XP_SCALE = 300  # the one xp scale every pet had before levels depended on rarity (curve version 0); history, not balance

# Every stat the rest of the game looks up (a test checks that pets cover all of them and use no others).
RARE_FROM = 4  # a "rare drop" for the Fox: an item of this rarity or more


KNOWN_STATS = frozenset({
    "work_bonus",  # economy: the Work wage
    "payout_bonus",  # economy: shipments and the daily check-in pay this much more bits (Raven)
    "sell_bonus",  # economy: every sale pays this much more (Magpie)
    "bite_speed", "rare_luck", "treasure_luck", "pot_speed", "pot_luck",  # fishing and crab pots
    "ore_yield", "dig_shave",  # mining (the Mole's dig_shave takes this share off the pressure every dug row adds)
    "good_chop",  # foraging
    "grow_chance", "extra_harvest",  # farming (the Bee's extra_harvest: the chance a harvested plot gives a whole second harvest)
    "rare_reroll",  # every skill's rare drops (rarity 4 and up): the chance of a free second roll when the first one is not rare (Fox)
    "xp_all",  # every skill's xp
    "xp_fishing", "xp_mining", "xp_foraging", "xp_farming", "xp_combat",  # one skill's xp (a Spirit gives one of these too)
})


_STAT_SKILL = {
    "bite_speed": "fishing", "rare_luck": "fishing", "treasure_luck": "fishing", "pot_speed": "fishing", "pot_luck": "fishing",
    "ore_yield": "mining", "dig_shave": "mining", "good_chop": "foraging", "grow_chance": "farming", "extra_harvest": "farming",
}


class PetError(GameRuleError):
    """A rule was broken; the message is safe to show the player."""


def default_skill(pet: Pet) -> str:
    """The skill the pet's bonuses work in ("global" for work/all-skill bonuses). Used only to check the data in pets.toml."""
    for bonus in pet.bonuses:
        if bonus.stat in _STAT_SKILL:
            return _STAT_SKILL[bonus.stat]
        if bonus.stat.startswith("xp_") and bonus.stat != "xp_all":
            return bonus.stat[3:]
    return "global"


SKILL_EMOJI = {"global": ("world", "🌐"), "mining": ("pickaxe", "⛏️"), "farming": ("can", "🌽"), "foraging": ("tree", "🌳"), "fishing": ("rod", "🎣"), "combat": ("sword", "⚔️")}  # icon name, plain glyph


def skill_emoji(pet: Pet) -> str:
    name, glyph = SKILL_EMOJI[pet.skill]
    return emojis.skill(pet.skill, emojis.icon(name, glyph))


def food_xp(item: Item, registry: Registry | None = None) -> int:
    """What one of this food is worth before any bonus. Crops are 0: they are fuel for the idle tank now (`fuel`), not xp."""
    reg = registry or get_registry()
    if item.pet_food:
        return round(reg.economy.pets.food_xp[item.pet_food.tier - 1] * item.pet_food.xp_mult)
    return 0


def food_skill(item: Item) -> str | None:
    return "farming" if item.crop else (item.skill if item.pet_food else None)


def food_multiplier(pet: Pet, item: Item, registry: Registry | None = None) -> float:
    """How much more this food is worth to this pet: x3 for its own skill, x2 for a pet with no skill, x1 otherwise.
    Crops are the exception: any pet gets the full matched bonus from them (they are a sellable currency, not a free drop)."""
    rules = (registry or get_registry()).economy.pets
    if item.crop:
        return rules.matched_food_multiplier
    skill = pet.skill
    if skill == "global":
        return rules.global_food_multiplier
    return rules.matched_food_multiplier if skill == food_skill(item) else 1.0


def pet_level(xp: int, rarity: int, registry: Registry | None = None) -> int:
    rules = (registry or get_registry()).economy.pets
    return min(rules.max_level, 1 + int(math.sqrt(max(0, xp) / rules.xp_scale[rarity])))


def level_xp(level: int, rarity: int, registry: Registry | None = None) -> int:
    """The xp a pet of this rarity needs to be this level."""
    return (level - 1) ** 2 * (registry or get_registry()).economy.pets.xp_scale[rarity]


def strength(owned: OwnedPet, rarity: int, registry: Registry | None = None) -> float:
    """How much of its full bonus a pet gives right now: more with stars and with level."""
    rules = (registry or get_registry()).economy.pets
    level = pet_level(owned.xp, rarity, registry)
    return (1 + rules.star_bonus * (owned.stars - 1)) * (rules.level_floor + (1 - rules.level_floor) * level / rules.max_level)


def upgrade_curve(house: Pethouse, registry: Registry | None = None) -> bool:
    """Move a pet house saved on an older xp curve onto the current one, so that every pet keeps exactly the level it had.
    (Version 0 used one scale for every species; a rarity's scale changed that. Returns whether anything was rescaled.)"""
    if house.curve_version >= CURVE_VERSION:
        return False
    reg = registry or get_registry()
    rules = reg.economy.pets
    for pet_id, owned in house.pets.items():
        pet = reg.pets.get(pet_id)
        if pet is None:
            continue
        old_level = min(rules.max_level, 1 + int(math.sqrt(max(0, owned.xp) / LEGACY_XP_SCALE)))
        xp = math.ceil(owned.xp * rules.xp_scale[pet.rarity] / LEGACY_XP_SCALE)
        while xp > 0 and pet_level(xp, pet.rarity, reg) > old_level:
            xp -= 1
        while pet_level(xp, pet.rarity, reg) < old_level:
            xp += 1
        owned.xp = xp
    house.curve_version = CURVE_VERSION
    return True


def effects(pet: Pet, owned: OwnedPet, registry: Registry | None = None) -> dict[str, float]:
    """What this pet is worth right now: {stat: amount} (a Spirit adds xp in its skill)."""
    reg = registry or get_registry()
    scale = strength(owned, pet.rarity, reg)
    found: dict[str, float] = {}
    for bonus in pet.bonuses:
        found[bonus.stat] = found.get(bonus.stat, 0.0) + bonus.value * scale
    for skill in owned.spirits:
        found[f"xp_{skill}"] = found.get(f"xp_{skill}", 0.0) + reg.economy.pets.spirit_bonus
    return found


def describe(pet: Pet, owned: OwnedPet, registry: Registry | None = None) -> list[str]:
    """The pet's bonuses as the player reads them, at its current strength."""
    reg = registry or get_registry()
    scale = strength(owned, pet.rarity, reg)
    top = (1 + reg.economy.pets.star_bonus * (owned.stars - 1))  # what it gives at the top level, with the stars it has
    lines = [bonus.text.format(v=bonus.value * scale) + (f" (max level: {bonus.value * top:.0%})" if scale < top - 1e-9 else "")
             for bonus in pet.bonuses]
    if pet.trait:
        lines = [f"**{pet.trait.name}**: {line}" for line in lines]
    lines += [f"+{reg.economy.pets.spirit_bonus:.0%} {skill} xp (Spirit)" for skill in owned.spirits]
    return lines


def max_buffs(pet: Pet) -> str:
    """The pet's buffs at max level with one star, in words (the numbers the wiki lists)."""
    return " · ".join((f"{pet.trait.name}: " if pet.trait else "") + bonus.text.format(v=bonus.value) for bonus in pet.bonuses)


async def bonuses(user: User, registry: Registry | None = None) -> dict[str, float]:
    """Everything your active pet is giving you right now, as {stat: amount}. Empty with no active pet."""
    reg = registry or get_registry()
    house = user.pethouse
    owned = house.pets.get(house.active) if house.active else None
    pet = reg.pets.get(house.active) if house.active else None
    return effects(pet, owned, reg) if pet and owned else {}


async def payout(user: User, bits: int, registry: Registry | None = None) -> int:
    """`bits` with your pet's `payout_bonus` (a Raven) added: what a shipment or the daily check-in pays."""
    return round(bits * (1 + (await bonuses(user, registry)).get("payout_bonus", 0.0)))


async def xp_bonus(user: User, skill: str | None, registry: Registry | None = None) -> float:
    """The extra skill xp (0.05 = +5%) your pet gives for `skill`: its all-skill bonus plus a Spirit for that skill."""
    found = await bonuses(user, registry)
    return found.get("xp_all", 0.0) + (found.get(f"xp_{skill}", 0.0) if skill else 0.0)


def play_share(pet: Pet, skill: str, registry: Registry | None = None) -> float:
    """How much of the skill xp you earn becomes xp for this pet while it is active: its own skill pays `play_xp_share`, a global pet
    gets `play_xp_global` from every skill, and a pet that looks after a different skill gets nothing from playing."""
    rules = (registry or get_registry()).economy.pets
    if pet.skill == skill:
        return rules.play_xp_share
    return rules.play_xp_global if pet.skill == "global" else 0.0


async def grant_play_xp(user: User, skill: str, amount: int, registry: Registry | None = None) -> int:
    """Your active pet levels as you play: a share of the skill xp you just earned. Returns the pet xp it gained."""
    if amount <= 0 or not user.pethouse.active:
        return 0
    reg = registry or get_registry()

    def give(house) -> int:
        pet = reg.pets.get(house.active) if house.active else None
        owned = house.pets.get(house.active) if pet else None
        if owned is None:
            return 0
        gained = round(amount * play_share(pet, skill, reg) * buff_multiplier(owned, reg))
        owned.xp += gained
        return gained

    return await user.update_pethouse(give)


# ---- sidekicks: fuel tank, idle haul, food buff, lent tool (rules in services/pet_score.py) --------------------------------------
def buff_multiplier(owned: OwnedPet, registry: Registry | None = None, now: float | None = None) -> float:
    """1.5x pet xp while the skill-food buff lasts, else 1."""
    reg = registry or get_registry()
    return 1 + reg.pet_score.food_buff_bonus if owned.buff_until > (time.time() if now is None else now) else 1.0


def tank_cap_seconds(registry: Registry | None = None, kinds: int = 0) -> float:
    """The tank size: a base plus a bonus for each distinct crop kind in it (up to `tank_max_kinds`)."""
    rules = (registry or get_registry()).pet_score
    return (rules.tank_cap_hours + rules.tank_hours_per_kind * min(kinds, rules.tank_max_kinds)) * 3600


def _settle(house: Pethouse, now: float, reg: Registry) -> float:
    """Seconds of idle work since the last settle, limited by the fuel left (which it burns). Moves `last_collect` to now."""
    elapsed = max(0.0, now - house.last_collect) if house.last_collect else 0.0
    worked = min(elapsed, house.fuel_seconds)
    house.fuel_seconds -= worked
    house.last_collect = now
    if house.fuel_seconds <= 0:
        house.fuel_kinds = []  # an empty tank forgets its kinds
    return worked


async def fuel(user: User, crop_id: str, quantity: int, registry: Registry | None = None, now: float | None = None) -> float:
    """Pour crops into the active pet's tank (like the magnet meter). Worth = sell price x `fuel_minutes_per_value`. Returns seconds added.
    The tank is capped: only the crops that fit are used."""
    reg = registry or get_registry()
    now = time.time() if now is None else now
    crop = reg.find_item(crop_id)
    if crop is None or crop.crop is None or crop.sell_price <= 0:
        raise PetError("Only crops work as fuel.")
    await _pet_to_look_after(user, None, reg)
    per_crop = crop.sell_price * reg.pet_score.fuel_minutes_per_value * 60
    have = await user.item_quantity(crop_id)
    used = {}

    def pour(house: Pethouse) -> None:
        _settle(house, now, reg)
        cap = tank_cap_seconds(reg, len(set(house.fuel_kinds) | {crop_id}))
        room = max(0.0, cap - house.fuel_seconds)
        n = min(quantity, have, int(room // per_crop) + (1 if room % per_crop else 0))
        used["n"] = n
        used["added"] = min(room, n * per_crop)
        house.fuel_seconds += used["added"]
        if used["n"] >= 1 and crop_id not in house.fuel_kinds:
            house.fuel_kinds.append(crop_id)

    await user.update_pethouse(pour)
    if used["n"] < 1:
        raise PetError("The tank is full." if have else f"You don't have any {crop.name}.")
    await user.remove_item(crop_id, used["n"])
    return used["added"]


def haul_skill(house: Pethouse, pet: Pet, skill_xp: dict[str, int]) -> str | None:
    """The skill a pet's haul goes to: its own, or for a global pet the one you have the most xp in."""
    if pet.skill in skill_xp:
        return pet.skill
    return max(skill_xp, key=skill_xp.get) if pet.skill == "global" and skill_xp else None


def haul_drop_pool(skill: str, registry: Registry) -> list[Item]:
    """The items an idle haul can find: the skill's COMMON drops (materials of rarity 3 or less that are not rare finds)."""
    from cococap.ui import flair

    return [i for i in registry.items_for_skill(skill) if i.category == "material" and i.drop and i.rarity <= 3 and flair.level(i) == 0]


async def collect(user: User, registry: Registry | None = None, now: float | None = None, rng: random.Random | None = None) -> tuple[str | None, int, float, dict[str, int]]:
    """Bank the active pet's idle haul (skill xp and common drops, burning fuel). Returns (skill, xp, hours worked, drops). Empty tank: nothing."""
    from cococap.services import pet_score as ps

    reg = registry or get_registry()
    now = time.time() if now is None else now
    await user.refresh()
    house = user.pethouse
    pet = reg.pets.get(house.active) if house.active else None
    owned = house.pets.get(house.active) if pet else None
    if pet is None or owned is None:
        raise PetError("You need a pet to look after.")
    xps = {s: (await user.skill(s)).xp for s in ("mining", "fishing", "foraging", "farming")}
    skill = haul_skill(house, pet, xps)
    done: dict = {}

    def settle(h: Pethouse) -> None:
        done["worked"] = _settle(h, now, reg)

    await user.update_pethouse(settle)
    hours = done["worked"] / 3600
    others = [(reg.pets[k], o) for k, o in user.pethouse.pets.items() if k != house.active]
    side = ps.sidekick_bonus(others, reg)
    score = ps.score(pet, owned, registry=reg)
    xp = round(ps.haul_xp_per_hour(score, side, registry=reg) * hours) if skill else 0
    if xp > 0 and skill:
        await user.add_xp(skill, xp)
    drops: dict[str, int] = {}
    if xp > 0 and skill:
        from cococap.services.loot import roll_drop

        rng = rng or random.Random()
        expected = score * (1 + side) * hours * reg.pet_score.haul_drop_rolls_per_score_hour
        rolls = int(expected) + (1 if rng.random() < expected - int(expected) else 0)
        for _ in range(rolls):
            for item in haul_drop_pool(skill, reg):
                if quantity := roll_drop(item, rng):
                    drops[item.id] = drops.get(item.id, 0) + quantity
        for item_id, quantity in drops.items():
            await user.add_item(item_id, quantity)
    return skill, xp, hours, drops


async def lend_tool(user: User, instance_id: str | None, pet_id: str | None = None, registry: Registry | None = None) -> None:
    """Lend one of your tools to a pet (None takes it back). Equipment checks that the tool is not equipped are done by the caller (equipment.py)."""
    reg = registry or get_registry()
    target = await _pet_to_look_after(user, pet_id, reg)

    def put(house: Pethouse) -> None:
        house.pets[target].lent_tool = instance_id

    await user.update_pethouse(put)


# ---- getting pets: found in the wild while you play ----------------------------------------------------------
@dataclass(frozen=True)
class WildFind:
    pet: Pet
    is_new: bool
    stars: int
    maxed: bool  # you had it at full stars: it gave xp instead


def wild_chance(registry: Registry, skill: str, misses: int = 0) -> float:
    """The chance that one finished action in `skill` turns up a pet: the base chance, a little more for every action that did not."""
    wild = registry.economy.pets.wild
    return wild.chance[skill] * min(wild.max_pity, 1 + wild.pity_step * max(0, misses))


def wild_candidates(registry: Registry, skill: str, area: int) -> dict[str, float]:
    """Who can show up in `skill` at area number `area` (1 = the first mine/water/forest/field), with relative weights.
    The skill's own pets, and global pets at `global_factor`; a rare pet needs a deep enough area."""
    wild = registry.economy.pets.wild
    found = {}
    for pet in registry.pets.values():
        if pet.skill not in (skill, "global") or area < wild.min_area[pet.rarity]:
            continue
        found[pet.id] = wild.weights[pet.rarity] * (wild.global_factor if pet.skill == "global" else 1.0)
    return found


def wild_odds(registry: Registry, skill: str, area: int) -> dict[str, float]:
    """Each pet's share of the finds in `skill` at `area` (adds up to 1; empty if none can show up)."""
    weights = wild_candidates(registry, skill, area)
    total = sum(weights.values())
    return {pet_id: w / total for pet_id, w in weights.items()} if total else {}


def wild_where(registry: Registry, pet: Pet) -> list[tuple[str, int]]:
    """Where a pet can be found, for the wiki: (skill, first area) for every skill it can show up in. Combat pets are not found yet."""
    wild = registry.economy.pets.wild
    skills = list(wild.chance) if pet.skill == "global" else [pet.skill] if pet.skill in wild.chance else []
    return [(skill, wild.min_area[pet.rarity]) for skill in skills]


# ---- the Pet Dealer (Star Kingdom) --------------------------------------------------------------------------------
def dealer_price(pet: Pet, registry: Registry | None = None) -> int | None:
    """What the dealer asks for this pet in bits, or None when he does not sell it."""
    rules = (registry or get_registry()).economy.pets.dealer
    base = rules.price.get(pet.rarity)
    return None if base is None else round(base * rules.premium)


def dealer_offers(registry: Registry | None = None) -> list[tuple[Pet, int]]:
    """Every pet the dealer sells with its price, cheapest first."""
    reg = registry or get_registry()
    offers = [(p, price) for p in reg.pets.values() if (price := dealer_price(p, reg)) is not None]
    return sorted(offers, key=lambda o: (o[1], o[0].id))


async def buy_from_dealer(user: User, pet_id: str, registry: Registry | None = None) -> WildFind:
    """Buy a pet. A new pet joins you; one you own gains a star (or xp once it has every star), exactly like a wild find."""
    reg = registry or get_registry()
    await areas.require(user, "pet_dealer", reg, PetError)
    pet = reg.pets.get(pet_id)
    price = dealer_price(pet, reg) if pet is not None else None
    if price is None:
        raise PetError("The dealer does not sell that.")
    await payment.pay(user, price, {}, reg, PetError)
    rules = reg.economy.pets
    outcome: dict = {}

    def add(house: Pethouse) -> None:
        owned = house.pets.get(pet.id)
        if owned is None:
            house.pets[pet.id] = OwnedPet()
            outcome.update(new=True, stars=1, maxed=False)
            if house.active is None:
                house.active = pet.id
        elif owned.stars < rules.max_stars:
            owned.stars += 1
            outcome.update(new=False, stars=owned.stars, maxed=False)
        else:
            owned.xp += rules.maxed_xp
            outcome.update(new=False, stars=owned.stars, maxed=True)

    try:
        await user.update_pethouse(add)
    except Exception:
        await payment.refund(user, price, {})
        raise
    return WildFind(pet, outcome["new"], outcome["stars"], outcome["maxed"])


async def maybe_find_wild(user: User, skill: str, area: int, rng: random.Random, registry: Registry | None = None) -> WildFind | None:
    """Roll once for a finished skill action: with a small chance a wild pet turns up and joins you (a pet you own gains a star).
    `area` is how deep the action was (the number of the mine/water/forest/field, from 1)."""
    reg = registry or get_registry()
    if not await areas.is_open(user, "pet_house", reg):
        return None  # (no pet house yet: a wild pet would have nowhere to go)
    rules = reg.economy.pets
    misses = user.pethouse.wild_misses.get(skill, 0)
    odds = wild_odds(reg, skill, area)
    if not odds or rng.random() >= wild_chance(reg, skill, misses):
        def miss(house: Pethouse) -> None:
            house.wild_misses[skill] = misses + 1  # (a found-nothing action still builds the pity)

        await user.update_pethouse(miss)
        return None
    ids = sorted(odds)
    pet = reg.pets[rng.choices(ids, weights=[odds[i] for i in ids])[0]]
    outcome: dict = {}

    def add(house: Pethouse) -> None:
        house.wild_misses[skill] = 0
        owned = house.pets.get(pet.id)
        if owned is None:
            house.pets[pet.id] = OwnedPet()
            outcome.update(new=True, stars=1, maxed=False)
            if house.active is None:
                house.active = pet.id  # your first pet gets to work straight away
        elif owned.stars < rules.max_stars:
            owned.stars += 1
            outcome.update(new=False, stars=owned.stars, maxed=False)
        else:
            owned.xp += rules.maxed_xp
            outcome.update(new=False, stars=owned.stars, maxed=True)

    await user.update_pethouse(add)
    await user.inc_stat("wild_pets_found")  # for the Pets stats page
    return WildFind(pet, outcome["new"], outcome["stars"], outcome["maxed"])


def wild_banner(find: WildFind) -> str:
    """The announcement a skill's result screen shows when a wild pet turned up."""
    pet = find.pet
    head = f"## {emojis.icon('sparkle', '✨')} A wild {pet.emoji or ''} {pet.name} appeared! {emojis.icon('sparkle', '✨')}"
    if find.is_new:
        return f"{head}\n*{pet.description}*\nIt joins your collection. See it on the Pets page." if pet.description else f"{head}\nIt joins your collection."
    if find.maxed:
        return f"{head}\nYou already have every star on it, so it gave it {get_registry().economy.pets.maxed_xp:,} xp instead."
    return f"{head}\nIt joins you again: now {'⭐' * find.stars}."


# ---- looking after them -------------------------------------------------------------------------------------
async def set_active(user: User, pet_id: str, registry: Registry | None = None) -> Pet:
    reg = registry or get_registry()
    outcome: dict = {}

    def pick(house: Pethouse) -> None:
        if pet_id in house.pets:
            house.active = pet_id
            outcome["ok"] = True

    await user.update_pethouse(pick)
    if not outcome:
        raise PetError("You don't have that pet.")
    return reg.pets[pet_id]


@dataclass(frozen=True)
class Fed:
    pet: Pet
    quantity: int
    xp: int
    level_before: int
    level_after: int
    multiplier: float = 1.0


async def _pet_to_look_after(user: User, pet_id: str | None, reg: Registry) -> str:
    await user.refresh()
    house = user.pethouse
    chosen = pet_id or house.active
    if not chosen or chosen not in house.pets:
        raise PetError("You need a pet to look after." if pet_id is None else "You don't have that pet.")
    return chosen


async def feed(user: User, food_id: str, quantity: int, registry: Registry | None = None, pet_id: str | None = None) -> Fed:
    """Feed a pet (your active one unless you name another) crops or skill food. Food of the pet's skill is worth more."""
    reg = registry or get_registry()
    food = reg.find_item(food_id)
    if food is not None and food.crop is not None:
        raise PetError("Crops are fuel now: pour them into the tank. Pets level on the food your skills drop.")
    if food is None or food.pet_food is None:
        raise PetError("Pets eat the food your skills drop.")
    target = await _pet_to_look_after(user, pet_id, reg)
    if quantity < 1:
        raise PetError("Feed at least one.")
    worth = food_xp(food, reg)
    if worth <= 0:
        raise PetError(f"A {food.name} isn't worth anything to a pet.")
    if await user.item_quantity(food_id) < quantity:
        raise PetError(f"You don't have {quantity:,} {food.name}.")
    try:
        await user.remove_item(food_id, quantity)
    except ValueError:
        raise PetError(f"You don't have {quantity:,} {food.name}.") from None
    outcome: dict = {}

    def eat(house: Pethouse) -> None:
        owned = house.pets.get(target)
        if owned is None:
            return
        boost = food_multiplier(reg.pets[target], food, reg)
        gained = round(worth * quantity * boost)
        outcome.update(before=pet_level(owned.xp, reg.pets[target].rarity, reg), boost=boost, gained=gained)
        owned.xp += gained
        if food.pet_food is not None:  # skill food (not crops) also starts the timed xp buff
            owned.buff_until = time.time() + reg.pet_score.food_buff_minutes * 60
        outcome["after"] = pet_level(owned.xp, reg.pets[target].rarity, reg)

    await user.update_pethouse(eat)
    if not outcome:  # the pet vanished in the meantime
        await user.add_item(food_id, quantity)
        raise PetError("You need a pet to look after.")
    await user.inc_stat("pet_foods_fed", quantity)  # for the Pets stats page
    return Fed(reg.pets[target], quantity, outcome["gained"], outcome["before"], outcome["after"], outcome["boost"])


async def roll_food(skill: str, rolls: int, rng: random.Random, registry: Registry | None = None) -> dict[str, int]:
    """The food a skill's work turns up: each of its foods is rolled `rolls` times against its own drop odds."""
    from cococap.services.loot import roll_drop

    reg = registry or get_registry()
    found: dict[str, int] = {}
    for item in reg.items_for_skill(skill):
        if item.category == "pet_food" and item.drop:
            for _ in range(max(0, rolls)):
                if quantity := roll_drop(item, rng):
                    found[item.id] = found.get(item.id, 0) + quantity
    return found


async def bank_idle_haul(user: User, registry: Registry | None = None) -> str | None:
    """Bank the active pet's idle haul when a page opens (no button needed). Returns a short note if anything came in, else None."""
    if not user.pethouse.active:
        return None
    try:
        skill, xp, _hours, _drops = await collect(user, registry)
    except PetError:
        return None
    return f"Your pet brought home {xp:,} {skill} xp." if xp > 0 and skill else None
