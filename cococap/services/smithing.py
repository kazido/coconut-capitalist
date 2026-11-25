"""Smithing: a tool is built from two PARTS (base, trim) and up to three TRAITS picked from those parts.
A WEAPON (one of the 12 types: sword, battleaxe, bow, staff, ...) is built from two weapon parts instead: core and binding (plan: weapon-parts.md).

Rules only (no Discord). All randomness comes from the `random.Random` the caller passes in, so tests can seed it.
Numbers live in configs/smithing.toml; plan: docs/plans/tools-smithing.md.
"""

import random

from cococap import emojis
from cococap.constants import STARTER_TOOLS, WEAPON_TEMPLATES, Rarities
from cococap.errors import GameRuleError
from cococap.models.instance import ItemInstance
from cococap.registry import Registry, get_registry
from cococap.registry.models import PART_TIERS, SmithingRules
from cococap.services.equipment import skill_for_tool
from cococap.services.tool_effects import WEAPON_KINDS
from cococap.user import User

class RestrictedPartError(GameRuleError):
    """A tool would end up with two restricted parts."""


PART_TYPES = ("base", "trim")  # tool parts
WEAPON_PART_TYPES = ("core", "binding")  # weapon parts
ALL_PART_TYPES = (*PART_TYPES, *WEAPON_PART_TYPES)
TOOL_KINDS = ("pickaxe", "rod", "axe", "can")
KINDS = (*TOOL_KINDS, *WEAPON_KINDS)
XP_STAT = "smithing_xp"  # per-user counter; no migration needed


def _rules(registry: Registry | None) -> SmithingRules:
    reg = registry or get_registry()
    if reg.smithing is None:
        raise RuntimeError("configs/smithing.toml is missing")
    return reg.smithing


def slots_for(kind: str) -> tuple[str, ...]:
    """The part types a tool kind is smithed from: core + binding for weapons, base + trim for tools."""
    return WEAPON_PART_TYPES if kind in WEAPON_KINDS else PART_TYPES


def is_weapon_part(slot: str) -> bool:
    return slot in WEAPON_PART_TYPES


async def smithing_xp(user: User) -> int:
    return await user.get_stat(XP_STAT)


async def smithing_level(user: User) -> int:
    return User.xp_to_level(await smithing_xp(user))


async def add_smithing_xp(user: User, amount: int) -> None:
    if amount:
        await user.stat_add(XP_STAT, amount)


def part_emoji(slot: str, tier: int) -> str:
    """The part's tier emoji (framed in its rarity). The item template's own emoji id has no art, so never use it."""
    return emojis.get(f"part_{slot}_t{tier}", "🧩")


def element_of(part) -> str | None:
    """The element a part instance (rolled) or a weapon's part dict holds, or None."""
    data = part.rolled if isinstance(part, ItemInstance) else (part or {})
    return data.get("element") or None


def element_icon(element: str, registry: Registry | None = None, plain: bool = False) -> str:
    """An element's emoji (`ui_element_<id>`), else its glyph. `plain` = the glyph only, for button/select text."""
    reg = registry or get_registry()
    glyph = reg.forge.element(element).glyph if reg.forge else ""
    return glyph if plain else emojis.ui(f"element_{element}", glyph)


def part_label(
    slot: str, tier: int, restricted: bool = False, element: str | None = None, plain: bool = False, named: str | None = None
) -> str:
    """How a part reads everywhere: "Base Part (T8)". The rarity is the tier, so it is not spelled out. An imbued part
    adds its element emoji (`plain` = the glyph, for select text where custom emoji do not render). A named part (`named` =
    its name, see configs/named_weapons.toml) reads as "★ Rusty Blade (Core Part T4)"."""
    mark = f" {emojis.icon('restricted', '🔺')}" if restricted else ""
    el = f" {element_icon(element, plain=plain)}" if element else ""
    if named:
        return f"★ {named} ({slot.title()} Part T{tier}){mark}{el}"
    return f"{slot.title()} Part (T{tier}){mark}{el}"


def named_name(part, registry: Registry | None = None) -> str | None:
    """The name of a named part (configs/named_weapons.toml) a part instance or part dict is, else None."""
    data = part.rolled if isinstance(part, ItemInstance) else (part or {})
    if not data.get("named"):
        return None
    return (registry or get_registry()).named_weapons.part(data["named"]).name


# Plain glyphs for button/select text and until the `ui_trait_<stat>` emoji load (art/gen/trait_icons.py, raven_magic.toml).
TRAIT_GLYPHS = {"power": "💪", "scholar": "🧾", "appraise": "🧐", "rare_luck": "☘️", "drop_amount": "👝"}


def trait_icons(trait_ids, rules: SmithingRules, plain: bool = False) -> str:
    """Traits as icons ("no trait" if none). `plain` = unicode glyphs only, for button/select text where custom emoji do not render."""
    icons = []
    for t in trait_ids:
        stat = rules.trait(t).stat
        glyph = TRAIT_GLYPHS.get(stat, "✨")
        icons.append(glyph if plain else emojis.ui(f"trait_{stat}", glyph))
    return " ".join(icons) or "no trait"


# What each trait stat does, in player words: (short label for amounts, one-line help for the Parts tips).
TRAIT_WORDS = {
    "power": ("tool power", "makes the tool stronger: better yields and the bonuses power brings."),
    "scholar": ("skill xp", "more xp from everything you do with this tool's skill."),
    "appraise": ("sell price", "items of this tool's skill sell for more in the Shop."),
    "rare_luck": ("rare drop luck", "a missed rare drop may get a second roll (fishing: rare fish bite more)."),
    "drop_amount": ("bigger drops", "more ore, wood, fish or crops per drop."),
    "rich_chance": ("richer lodes", "rich ore lodes turn up more often."),
    "danger_reduction": ("less pressure", "the mine creaks less, so runs last longer."),
    "good_chop": ("good chops", "more chops land well."),
    "wear_slow": ("slower spot wear", "a tree spot lasts more chops."),
    "bite_speed": ("faster bites", "fish bite sooner."),
    "slips": ("forgiven arrow(s)", "more wrong arrows forgiven while reeling in."),
    "crop_yield": ("bigger harvests", "crops give more."),
    "drop_luck": ("better farm drops", "farm drops come up more often."),
    "crit_chance": ("crit chance", "your hits crit more often."),
    "crit_damage": ("crit damage", "your crits hit harder."),
    "speed_pct": ("speed", "your turn comes around sooner."),
    "extra_turn": ("chance to act again", "after you use a skill, a chance to act again at once (no chain; capped in total)."),
    "max_hp_pct": ("max hp", "more hit points in a fight."),
    "defense_pct": ("defense", "enemy hits land softer."),
    "thorns": ("damage reflected", "a share of the damage you take is hurled back at the attacker."),
    "leech": ("damage healed back", "heal a share of the damage you deal."),
    "regen": ("max hp regained a turn", "recover some hit points at the start of each of your turns."),
}


def trait_names(trait_ids, rules: SmithingRules) -> str:
    """"💪 Power Core, 🧾 Scholar's Edge" (or "no trait"): the traits spelled out, for message text."""
    return ", ".join(f"{trait_icons([t], rules)} {rules.trait(t).name}" for t in trait_ids) or "no trait"


def trait_effect(trait_id: str, rules: SmithingRules) -> str:
    """What a trait does, e.g. "+1 to +4 power" or "+3% to +10% rare luck" (the amount grows with the tool's quality)."""
    t = rules.trait(trait_id)
    lo, hi = min(t.amounts), max(t.amounts)
    fmt = (lambda v: f"{v:g}") if t.stat == "power" else (lambda v: f"{v:.0%}")
    return f"+{fmt(lo)} to +{fmt(hi)} {TRAIT_WORDS.get(t.stat, (t.stat.replace('_', ' '),))[0]}"


def is_restricted(part) -> bool:
    """A part instance (rolled flag) or a tool's part dict (key) that is restricted."""
    data = part.rolled if isinstance(part, ItemInstance) else part
    return bool(data.get("restricted"))


def part_traits(info: dict) -> list[str]:
    """The traits a smithed tool's part gives it: `traits` (weapon parts can give several), else the single old-style `trait`."""
    if info.get("traits") is not None:
        return list(info["traits"])
    return [info["trait"]] if info.get("trait") else []


def _part_info(tier: int, traits: list[str], flag: dict) -> dict:
    """A tool's stored part. One trait keeps the old `{"trait": id}` shape; several add `traits` (and `trait` = the first)."""
    info = {"tier": tier, "trait": traits[0] if traits else None, **flag}
    if len(traits) > 1:
        info["traits"] = list(traits)
    return info


def kept_for(rules: SmithingRules, kind: str, tier: int) -> int:
    """How many traits a part of this tier may give a tool or weapon (the same tier table for both; `kind` is kept for callers)."""
    return rules.kept_count(tier)


def _flag(part) -> dict:
    """What a part carries onto a weapon (and back off it again): the restricted flag, its element and its named id."""
    flag = {"restricted": 1} if is_restricted(part) else {}
    if element := element_of(part):
        flag["element"] = element
    data = part.rolled if isinstance(part, ItemInstance) else (part or {})
    if data.get("named"):
        flag["named"] = data["named"]
    return flag


def enchant_cap_of(parts: dict) -> int:
    """How many different enchants a smithed tool holds: one, plus one for a restricted part."""
    return 1 + int(any(is_restricted(p) for p in (parts or {}).values()))


def scroll_for(enchant_id: str, reg: Registry):
    return next((i for i in reg.items.values() if i.scroll and i.scroll.enchant == enchant_id), None)


async def refund_enchant(user: User, enchant_id: str, levels: int, reg: Registry) -> None:
    """Give back the scroll(s) of an enchant that left a tool (nothing if no scroll exists for it)."""
    scroll = scroll_for(enchant_id, reg)
    if scroll is not None and levels > 0:
        await user.add_item(scroll.id, levels)


def _part_tier(part: ItemInstance) -> int:
    return int(part.rolled.get("tier", 1))


def nit_cost(tiers, registry: Registry | None = None) -> int:
    """The nits a weapon costs to forge: the per-tier cost of each of its parts, added up (tools cost none)."""
    rules = _rules(registry)
    return sum(rules.nit_cost[int(t) - 1] for t in tiers)


async def nits_held(user: User, registry: Registry | None = None) -> int:
    return await user.item_quantity(_rules(registry).extras.nit)


def weapon_tier(weapon: ItemInstance | None) -> int:
    """A weapon's tier = its LOWEST part tier (a core and a binding of different tiers are held back by the weaker one).
    A weapon without parts (a starter template) is tier 1. Skill slots 5-8 of its type unlock at weapon tier 3, 5, 7, 8."""
    parts = (weapon.parts or {}) if weapon is not None else {}
    return min((int(p.get("tier", 1)) for p in parts.values()), default=1)


async def _owned_part(user: User, part_id: int, slot: str) -> ItemInstance:
    part = await user.instance(part_id)
    if part is None or part.owner_id != user.id or part.template_id != f"part_{slot}":
        raise GameRuleError(f"Pick a {slot} part you own.")
    return part


async def roll_part(
    user: User, area: int, rng: random.Random, part_type: str | None = None, registry: Registry | None = None
) -> ItemInstance:
    """A new part from a skill action in `area`: random TOOL part type (unless given; a weapon type gives a weapon part),
    tier from the area's weights, and fresh traits (distinct, from the matching pool) by the tier's rarity.
    Kind is chosen later, at smithing."""
    rules = _rules(registry)
    part_type = part_type or rng.choice(PART_TYPES)
    if part_type not in ALL_PART_TYPES:
        raise GameRuleError("Unknown part type.")
    tier = rng.choices(range(1, PART_TIERS + 1), weights=rules.weights_for_area(area))[0]
    return await give_part(user, part_type, tier, rng, registry, restricted_roll=True)


async def give_part(
    user: User,
    part_type: str,
    tier: int,
    rng: random.Random,
    registry: Registry | None = None,
    named: str | None = None,
    restricted_roll: bool = False,
) -> ItemInstance:
    """A part of `tier` with fresh traits from the part type's pool (how many by the tier). `named` marks it as a named part
    (configs/named_weapons.toml); `restricted_roll` lets the restricted chance apply (skill drops do, named parts do not)."""
    rules = _rules(registry)
    if part_type not in ALL_PART_TYPES:
        raise GameRuleError("Unknown part type.")
    if is_weapon_part(part_type):
        pool = [t.id for t in rules.weapon_trait_pool]
    else:
        pool = [t.id for t in rules.trait_pool]
    lo, hi = rules.rolled_range(tier)
    count = rng.randint(lo, hi)
    traits = rng.sample(pool, min(count, len(pool)))
    rolled = {"tier": tier}
    if restricted_roll and rng.random() < rules.restricted.chance:
        rolled["restricted"] = 1
    if named:
        rolled["named"] = named
    return await user.give_instance(f"part_{part_type}", rolled=rolled, traits=traits)


def part_line(part: ItemInstance, registry: Registry | None = None) -> str:
    """One line for a skill's result screen: the part's tier, type and traits (names from the registry)."""
    reg = registry or get_registry()
    rules = _rules(reg)
    slot = part.template_id.removeprefix("part_")
    named = f" {trait_icons(part.traits, rules)}" if part.traits else ""
    label = part_label(slot, _part_tier(part), is_restricted(part), element_of(part), named=named_name(part, reg))
    return f"Found a **{label}**{named}! Smith with it on Tools → Smithing."


async def _area_for_drops(user: User, rules: SmithingRules, registry: Registry | None) -> int:
    from cococap.services import areas

    area = (await areas.state(user, registry)).current + 1
    # Areas past the last configured row use the last row's weights.
    return min(area, max(w.area for w in rules.area_weights))


async def maybe_drop_part(user: User, rng: random.Random, registry: Registry | None = None) -> ItemInstance | None:
    """Roll once for a part from a skill action (every skill calls this once per action). Most actions give nothing.

    One roll: the low end is a tool part (part_drop_chance), the next slice a WEAPON part (the same chance times
    weapon_trickle), so non-fighters can build a weapon slowly. The part's tier comes from the AREA you are in (map world),
    so every skill drops the same tiers in one area. Drops never give tier 1: T1 parts are bought from the area shops.
    """
    rules = _rules(registry)
    roll = rng.random()
    if roll >= rules.part_drop_chance * (1 + rules.weapon_trickle):
        return None
    area = await _area_for_drops(user, rules, registry)
    part_type = rng.choice(PART_TYPES) if roll < rules.part_drop_chance else rng.choice(WEAPON_PART_TYPES)
    return await roll_part(user, area, rng, part_type, registry)


def roll_extras(rng: random.Random, registry: Registry | None = None) -> dict[str, int]:
    """The extra drops one skill action or won fight rolls ({item id: quantity}, usually empty): a rare element spirit, any
    element, in any skill, and a few nits (every action). The caller adds them to its own drops so they show on its result screen like any item."""
    extras = _rules(registry).extras
    found: dict[str, int] = {}
    if rng.randrange(extras.spirit_rate) == 0:
        found[rng.choice(extras.spirits)] = 1
    if extras.nit_max and (n := rng.randint(extras.nit_min, extras.nit_max)):
        found[extras.nit] = n
    return found


async def maybe_drop_weapon_part(user: User, rng: random.Random, registry: Registry | None = None) -> ItemInstance | None:
    """A won fight may drop a weapon part (combat is the main source), tier from the area you are in."""
    rules = _rules(registry)
    if rng.random() >= rules.combat_part_drop_chance:
        return None
    area = await _area_for_drops(user, rules, registry)
    return await roll_part(user, area, rng, rng.choice(WEAPON_PART_TYPES), registry)


def tool_power(parts: dict, quality: str, rules: SmithingRules) -> float:
    """Sum of the parts' tier power times the quality grade's multiplier. A tool has two parts and its sum is scaled by
    tool_power_scale (it used to have three); a weapon (core + binding) is not scaled."""
    total = sum(rules.tier_power(p["tier"]) for p in parts.values())
    if not any(slot in WEAPON_PART_TYPES for slot in parts):
        total *= rules.tool_power_scale
    return total * rules.quality(quality).mult


def _roll_quality(rules: SmithingRules, level: int, rng: random.Random) -> str:
    """Quality grade. Higher smithing level moves odds off Crude (the first grade) onto the better grades."""
    odds = [float(q.base_odds) for q in rules.grades]
    shift = min(level * rules.levels.quality_shift_per_level, odds[0])
    odds[0] -= shift
    for i in range(1, len(odds)):
        odds[i] += shift / (len(odds) - 1)
    return rng.choices(rules.grades, weights=odds)[0].name


def _fits(rules: SmithingRules, trait_id: str, kind: str) -> bool:
    return any(t.id == trait_id for t in rules.traits_for(kind))


async def smith(
    user: User,
    kind: str,
    base_id: int,
    trim_id: int,
    picks: dict[int, str | list[str] | None],
    rng: random.Random,
    registry: Registry | None = None,
) -> ItemInstance:
    """Build a TOOL of `kind` from two owned parts. `picks` maps a part id to the trait taken from it
    (at most one per part, at most max_traits in total). The two parts are used up."""
    if kind in WEAPON_KINDS:
        raise GameRuleError("Weapons are smithed from a core part and a binding part.")
    return await _build(user, kind, {"base": base_id, "trim": trim_id}, picks, rng, registry)


async def smith_weapon(
    user: User,
    kind: str,
    core_id: int,
    binding_id: int,
    picks: dict[int, str | list[str] | None],
    rng: random.Random,
    registry: Registry | None = None,
) -> ItemInstance:
    """Build a BASIC weapon (the Smithing page's one per class) from a core part and a binding part. The specialty types are made
    only at the Forge (services/forge.py), which calls `build_weapon`."""
    if kind not in WEAPON_KINDS:
        raise GameRuleError("Tools are smithed from a base part and a trim part.")
    if kind in forge_kinds(registry):
        raise GameRuleError(f"A {kind} can only be made at the Forge.")
    return await build_weapon(user, kind, core_id, binding_id, picks, rng, registry)


def forge_kinds(registry: Registry | None = None) -> tuple[str, ...]:
    """The weapon types only the Forge can make (configs/forge.toml)."""
    reg = registry or get_registry()
    return tuple(reg.forge.kinds) if reg.forge else ()


def basic_kinds(registry: Registry | None = None) -> tuple[str, ...]:
    """The weapon types the Smithing page makes: every weapon type the Forge does not."""
    forge = forge_kinds(registry)
    return tuple(k for k in WEAPON_KINDS if k not in forge)


async def build_weapon(
    user: User,
    kind: str,
    core_id: int,
    binding_id: int,
    picks: dict[int, str | list[str] | None],
    rng: random.Random,
    registry: Registry | None = None,
    bonus_tier: int = 0,
) -> ItemInstance:
    """Build a weapon of any type with no location check (use `smith_weapon` or `forge.forge_weapon`). Costs nits.
    `bonus_tier` raises both parts' tier for the weapon (a named set, cap 8)."""
    if kind not in WEAPON_KINDS:
        raise GameRuleError("Tools are smithed from a base part and a trim part.")
    return await _build(user, kind, {"core": core_id, "binding": binding_id}, picks, rng, registry, bonus_tier)


async def _build(
    user: User,
    kind: str,
    ids: dict[str, int],
    picks: dict[int, str | list[str] | None],
    rng: random.Random,
    registry: Registry | None,
    bonus_tier: int = 0,
) -> ItemInstance:
    rules = _rules(registry)
    reg = registry or get_registry()
    if kind not in KINDS:
        raise GameRuleError(f"A tool can be a {', '.join(KINDS[:-1])} or {KINDS[-1]}.")
    slots = tuple(ids)
    parts = {slot: await _owned_part(user, pid, slot) for slot, pid in ids.items()}
    tiers = {slot: min(PART_TIERS, _part_tier(parts[slot]) + bonus_tier) for slot in slots}
    level = await smithing_level(user)

    if sum(1 for p in parts.values() if is_restricted(p)) > 1:
        raise RestrictedPartError("A tool can hold only one restricted part.")

    slot_traits: dict[str, list[str]] = {slot: [] for slot in slots}
    slot_of = {pid: slot for slot, pid in ids.items()}
    for pid, value in picks.items():
        if pid not in slot_of:
            raise GameRuleError("That trait is not on this tool's parts.")
        wanted = [] if value is None else [value] if isinstance(value, str) else list(value)
        slot = slot_of[pid]
        limit = kept_for(rules, kind, tiers[slot])
        if len(set(wanted)) != len(wanted):
            raise GameRuleError("Pick each trait once.")
        if len(wanted) > limit:
            raise GameRuleError("Each part gives at most one trait." if limit == 1 else f"This part gives at most {limit} traits.")
        for trait in wanted:
            if trait not in parts[slot].traits:
                raise GameRuleError("That trait is not on that part.")
            if not _fits(rules, trait, kind):
                raise GameRuleError("That trait does not fit this kind of tool.")
        slot_traits[slot] = wanted

    # A bonus trait sometimes lands on a free slot when fewer than max_traits were picked (tools only: a weapon's
    # traits are all its own parts' picks).
    picked = {t for ts in slot_traits.values() for t in ts}
    if kind not in WEAPON_KINDS and len(picked) < rules.max_traits and rng.random() < rules.bonus_trait_chance:
        open_slots = [s for s in slots if not slot_traits[s]]
        candidates = [t.id for t in rules.traits_for(kind) if t.id not in picked]
        if open_slots and candidates:
            slot_traits[rng.choice(open_slots)] = [rng.choice(candidates)]

    tool_parts = {slot: _part_info(tiers[slot], slot_traits[slot], _flag(parts[slot])) for slot in slots}
    quality = _roll_quality(rules, level, rng)
    cosmetic = {"rolled": True} if rng.random() < rules.cosmetic_chance else {}
    template = next(i for i in (*STARTER_TOOLS, *WEAPON_TEMPLATES) if reg.item(i).tool.kind == kind)

    # Everything checked: take the nits (weapons only) and then the parts.
    cost = nit_cost(tiers.values(), registry) if kind in WEAPON_KINDS else 0
    if cost:
        have = await nits_held(user, registry)
        if have < cost:
            raise GameRuleError(f"Forging this weapon takes {cost:,} nits and you have {have:,}. Every skill action and won fight drops a few.")
        await user.remove_item(rules.extras.nit, cost)
    for pid in ids.values():
        await user.delete_instance(pid)
    tool = await user.give_instance(
        template, smith_id=user.id, parts=tool_parts, quality=quality, cosmetic=cosmetic
    )
    await add_smithing_xp(user, rules.levels.xp_per_smith)
    await user.inc_stat("smithed_weapons" if kind in WEAPON_KINDS else "smithed_tools")  # quests
    return tool


async def grant_tool(
    user: User, kind: str, tier: int, traits: list[str] | None = None, quality: str = "Crude", registry: Registry | None = None,
    second_tier: int | None = None,
) -> ItemInstance:
    """ADMIN/testing: a finished tool of `kind` with one part of `tier` per part type, no parts used up. `traits` (distinct, each must
    fit the kind, at most max_traits) go on the base and trim parts in that order."""
    rules = _rules(registry)
    reg = registry or get_registry()
    if kind not in KINDS:
        raise GameRuleError(f"A tool can be a {', '.join(KINDS[:-1])} or {KINDS[-1]}.")
    if not 1 <= tier <= PART_TIERS:
        raise GameRuleError(f"Tier must be 1 to {PART_TIERS}.")
    traits = list(traits or [])
    if len(set(traits)) != len(traits):
        raise GameRuleError("Each trait can be picked once.")
    slots = slots_for(kind)
    room = sum(kept_for(rules, kind, tier) for _ in slots)
    if len(traits) > room:
        raise GameRuleError(f"A {kind} of tier {tier} holds at most {room} traits.")
    for t in traits:
        if t not in {x.id for x in (*rules.trait_pool, *rules.weapon_trait_pool)}:
            raise GameRuleError(f"Unknown trait '{t}'.")
        if not _fits(rules, t, kind):
            raise GameRuleError(f"'{t}' does not fit a {kind}.")
    if quality not in {q.name for q in rules.grades}:
        raise GameRuleError("Unknown quality grade.")
    keep = kept_for(rules, kind, tier)  # traits go on the parts in order, each part up to its limit
    if second_tier is not None and not 1 <= second_tier <= PART_TIERS:
        raise GameRuleError(f"Tier must be 1 to {PART_TIERS}.")
    tiers = (tier, second_tier or tier)  # the second part (trim / binding) may differ: a 5/6 tool
    parts = {slot: _part_info(tiers[min(i, 1)], traits[i * keep:(i + 1) * keep], {}) for i, slot in enumerate(slots)}
    template = next(i for i in (*STARTER_TOOLS, *WEAPON_TEMPLATES) if reg.item(i).tool.kind == kind)
    return await user.give_instance(template, smith_id=user.id, parts=parts, quality=quality, cosmetic={})


async def _smithed_tool(user: User, tool_id: int, registry: Registry | None) -> tuple[ItemInstance, str]:
    """A tool this player owns that has smithing parts. Returns (tool, its kind)."""
    reg = registry or get_registry()
    tool = await user.instance(tool_id)
    if tool is None or tool.owner_id != user.id:
        raise GameRuleError("That tool isn't yours.")
    if not tool.parts:
        raise GameRuleError("Only smithed tools have parts.")
    item = reg.find_item(tool.template_id)
    if item is None or item.tool is None:
        raise GameRuleError("That isn't a tool.")
    skill = skill_for_tool(item.tool.kind)
    if skill and (equipped := await user.equipped_instance(skill)) and equipped.id == tool.id:
        raise GameRuleError("Unequip the tool before you change it.")
    return tool, item.tool.kind


async def salvage(user: User, tool_id: int, registry: Registry | None = None) -> list[ItemInstance]:
    """Break a tool you did NOT smith down into its parts (two). Each part keeps its tier and only the trait
    the smith picked from it. The tool is deleted."""
    rules = _rules(registry)
    tool, _kind = await _smithed_tool(user, tool_id, registry)
    if tool.smith_id is None:
        raise GameRuleError("Game-made tools can't be salvaged.")
    if tool.smith_id == user.id:
        raise GameRuleError("You can't salvage a tool you smithed yourself.")
    given: list[ItemInstance] = []
    for slot in tool.parts:
        info = tool.parts[slot]
        given.append(
            await user.give_instance(f"part_{slot}", rolled={"tier": info["tier"], **_flag(info)}, traits=part_traits(info))
        )
    reg = registry or get_registry()
    for enchant_id, lvl in tool.enchants.items():
        await refund_enchant(user, enchant_id, lvl, reg)
    await user.delete_instance(tool.id)
    await add_smithing_xp(user, rules.levels.xp_per_salvage)
    return given


async def swap_part(
    user: User,
    tool_id: int,
    slot: str,
    part_id: int,
    trait_id: str | list[str] | None = None,
    registry: Registry | None = None,
) -> ItemInstance:
    """Swap one part of a smithed tool for one of yours. The old part comes back as a part (with its picked
    trait only). Quality is kept. Needs the smithing level from levels.swap_unlock_level."""
    rules = _rules(registry)
    if slot not in ALL_PART_TYPES:
        raise GameRuleError("Unknown part slot.")
    level = await smithing_level(user)
    if level < rules.levels.swap_unlock_level:
        raise GameRuleError(f"Swapping parts unlocks at smithing level {rules.levels.swap_unlock_level}.")
    tool, kind = await _smithed_tool(user, tool_id, registry)
    if slot not in tool.parts:
        raise GameRuleError(f"A {kind} has no {slot} part.")
    new_part = await _owned_part(user, part_id, slot)

    parts = {s: dict(p) for s, p in tool.parts.items()}
    wanted = [] if trait_id is None else [trait_id] if isinstance(trait_id, str) else list(trait_id)
    limit = kept_for(rules, kind, _part_tier(new_part))
    if len(set(wanted)) != len(wanted) or len(wanted) > limit:
        raise GameRuleError(f"This part gives at most {limit} trait(s), each once.")
    for t in wanted:
        if t not in new_part.traits:
            raise GameRuleError("That trait is not on that part.")
        if not _fits(rules, t, kind):
            raise GameRuleError("That trait does not fit this kind of tool.")

    old = parts[slot]
    if is_restricted(new_part) and any(is_restricted(p) for s, p in parts.items() if s != slot):
        raise RestrictedPartError("A tool can hold only one restricted part.")
    returned = await user.give_instance(
        f"part_{slot}", rolled={"tier": old["tier"], **_flag(old)}, traits=part_traits(old)
    )
    await user.delete_instance(new_part.id)
    parts[slot] = _part_info(_part_tier(new_part), wanted, _flag(new_part))
    await user.set_instance_parts(tool.id, parts)
    # Losing the restricted part loses the extra enchant slot: the oldest enchant over the cap comes off.
    reg = registry or get_registry()
    cap = enchant_cap_of(parts)
    fresh = await user.instance(tool.id)
    for e in list(fresh.enchants)[: max(0, len(fresh.enchants) - cap)]:
        await refund_enchant(user, e, fresh.enchants[e], reg)
        await user.set_enchant_level(tool.id, e, 0)
    return returned


async def remove_enchant(user: User, tool_id: int, enchant_id: str, registry: Registry | None = None) -> None:
    """Take an enchant off a tool and get its scroll(s) back. Needs removal.enchant_unlock_level."""
    rules = _rules(registry)
    reg = registry or get_registry()
    if await smithing_level(user) < rules.removal.enchant_unlock_level:
        raise GameRuleError(f"Removing enchants unlocks at smithing level {rules.removal.enchant_unlock_level}.")
    tool = await user.instance(tool_id)
    if tool is None or tool.owner_id != user.id:
        raise GameRuleError("That tool isn't yours.")
    item = reg.find_item(tool.template_id)
    skill = skill_for_tool(item.tool.kind) if item and item.tool else None
    if skill and (eq := await user.equipped_instance(skill)) and eq.id == tool.id:
        raise GameRuleError("Unequip the tool before you change it.")
    lvl = tool.enchants.get(enchant_id, 0)
    if lvl <= 0:
        raise GameRuleError("That enchant isn't on this tool.")
    await user.set_enchant_level(tool_id, enchant_id, 0)
    await refund_enchant(user, enchant_id, lvl, reg)
