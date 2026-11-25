"""Everything a player might ask about one item: where it comes from, what it is used for, what it sells for.

Read-only and Discord-free: the app's detail card (cococap/api/items.py) draws it, and the bot can use it too. Every answer is read
from the configs, so a new mine, water, recipe or quest shows up here without touching this file. Lines are short plain sentences
grouped by `kind` (a skill name or "shop", "quest", "craft"...), so the client can put an icon in front of each.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from cococap.registry import Item, Registry, get_registry


@dataclass(frozen=True)
class Line:
    kind: str  # "mining", "fishing", "foraging", "farming", "combat", "shop", "craft", "quest", "ship", "upgrade", "other"
    text: str


@dataclass
class ItemInfo:
    item: Item
    sources: list[Line] = field(default_factory=list)
    uses: list[Line] = field(default_factory=list)
    sell_price: int = 0
    sell_bonuses: list[Line] = field(default_factory=list)  # areas that pay extra for this kind of item


def _one_in(rate: float) -> str:
    return f"1 in {rate:,.0f}" if rate >= 1 else "always"


def _name(reg: Registry, skill: str, place_id: str) -> str:
    place = next((loc for loc in reg.locations.get(skill, []) if loc.id == place_id), None)
    return place.name if place else place_id.replace("_", " ").title()


def _amount(low: int, high: int) -> str:
    return f"{low}" if low == high else f"{low}-{high}"


def _listed(lead: str, names: list[str], plural: str, show: int = 3) -> str:
    """"Mined at A, B and C" or, for a long list, "Mined at 14 mines: A, B, C and 11 more" (the card stays short)."""
    if len(names) == 1:
        return f"{lead} {names[0]}"
    if len(names) <= show:
        return f"{lead} {', '.join(names[:-1])} and {names[-1]}"
    return f"{lead} {len(names)} {plural}: {', '.join(names[:show])} and {len(names) - show} more"


def _add(lines: list[Line], line: Line) -> None:
    if line not in lines:  # the same mine/water can list an item at several depths; say it once
        lines.append(line)


def sources(item: Item, reg: Registry) -> list[Line]:
    out: list[Line] = []
    iid = item.id
    if item.drop and item.skill:
        _add(out, Line(item.skill, f"Found while {item.skill.replace('_', ' ')}: {_one_in(item.drop.rate)} rolls, "
                                   f"{_amount(item.drop.min, item.drop.max)} at a time"))
    if reg.mining:
        rules = reg.mining
        mines = [_name(reg, "mining", site.id) for site in rules.mines if any(iid in table for table in rules.tables_of(site))]
        if mines:
            _add(out, Line("mining", _listed("Mined at", mines, "mines")))
        if iid in rules.descent.vault_ore:
            _add(out, Line("mining", "In the vault at the bottom of a mine"))
        if any(iid in row.pool for row in rules.wyrmhole.rows) or any(iid in row.pool for row in rules.mini_wyrmhole.rows):
            _add(out, Line("mining", "Inside wyrmholes"))
        if any(iid in prize.items for prize in rules.scarab.prizes):
            _add(out, Line("mining", "A Scarab prize"))
        if iid in rules.reactor.core_gems:
            _add(out, Line("mining", "Made by the reactor"))
    if reg.fishing:
        fishing = reg.fishing
        waters = [water.name for water in fishing.waters if iid in water.fish]
        if waters:
            _add(out, Line("fishing", _listed("Caught at", waters, "waters")))
        if any(loot.item == iid for loot in fishing.boss.loot):
            _add(out, Line("fishing", "Loot from fishing bosses"))
        if any(loot.item == iid for loot in fishing.treasure.loot):
            _add(out, Line("fishing", "Fished-up treasure"))
    if item.crop:
        seed = reg.find_item(item.crop.seed)
        _add(out, Line("farming", f"Grown from {seed.name if seed else item.crop.seed}"))
    tables_with = {t.id for t in reg.drop_tables.values() if any(e.item == iid for e in t.entries)}
    enemies = [f"{e.name}{' (boss)' if e.boss else ''}" for e in reg.enemies.values() if e.drops in tables_with]
    if enemies:
        _add(out, Line("combat", _listed("Dropped by", enemies, "enemies")))
    for recipe in reg.recipes.values():
        if recipe.output == iid:
            _add(out, Line("craft", f"Made at the Workbench ({recipe.name})"))
    if item.price > 0:
        _add(out, Line("shop", f"Bought in the shop for {item.price:,} bits"))
    if reg.areas:
        for area in reg.areas.areas:
            if iid in area.shop:
                _add(out, Line("shop", f"Sold in the {area.name} shop"))
    if reg.quests:
        for quest in reg.quests.quests:
            if iid in quest.reward.items:
                _add(out, Line("quest", f"Reward for the quest “{quest.title}”"))
            if quest.find and quest.find.item == iid:
                _add(out, Line("quest", f"Found during the quest “{quest.title}”"))
    return out


def uses(item: Item, reg: Registry) -> list[Line]:
    out: list[Line] = []
    iid = item.id
    for recipe in reg.recipes.values():
        if iid in recipe.inputs:
            _add(out, Line("craft", f"{recipe.inputs[iid]} make {recipe.name} at the Workbench"))
    if item.seed:
        crop = reg.find_item(item.seed.grows_into)
        _add(out, Line("farming", f"Plant it to grow {crop.name if crop else item.seed.grows_into}"))
    if reg.areas:
        for tier in reg.areas.ship_tiers:
            if iid in tier.parts:
                _add(out, Line("ship", f"{tier.parts[iid]} to build the {tier.name}"))
        for area in reg.areas.areas:
            if iid in area.fuel:
                _add(out, Line("ship", f"Fuel to sail to {area.name}"))
    if reg.fishing:
        fishing = reg.fishing
        if any(iid in level.upgrade_items for level in fishing.pots.levels) or iid in fishing.pots.craft_items:
            _add(out, Line("upgrade", "Building and upgrading fishing pots"))
        if any(iid in level.items for level in fishing.radar.levels):
            _add(out, Line("upgrade", "Upgrading the fish radar"))
        if fishing.radar.battery == iid:
            _add(out, Line("fishing", "Powers the fish radar"))
    if reg.quests:
        for quest in reg.quests.quests:
            if quest.goal.item == iid:
                _add(out, Line("quest", f"Wanted for the quest “{quest.title}”"))
    if item.pet_food:
        _add(out, Line("other", "Pet food: feed it to a pet"))
    if item.scroll:
        _add(out, Line("other", "A scroll: read it for its effect"))
    return out


def info(item_id: str, registry: Registry | None = None) -> ItemInfo:
    """Raises KeyError for an unknown id (the API turns that into a 404)."""
    reg = registry or get_registry()
    item = reg.item(item_id)
    found, used = sources(item, reg), uses(item, reg)
    if item.star_of:  # a starred variant drops instead of its base item and is used the same way: say so, then the base's lines
        base = reg.item(item.star_of)
        stars = "\u2605" * item.stars
        found = [Line("other", f"A {stars} find of {base.name}: it turns up where {base.name} does"), *found,
                 *(line for line in sources(base, reg) if line not in found)]
        used = [*used, *(line for line in uses(base, reg) if line not in used)]
    bonuses: list[Line] = []
    if reg.areas and item.sell_price:
        for area in reg.areas.areas:
            bonus = area.sell_bonus.get(item.category) or (area.sell_bonus.get(item.skill) if item.skill else None)
            if bonus and bonus != 1:
                bonuses.append(Line("shop", f"{area.name} pays x{bonus:g} for these"))
    return ItemInfo(item=item, sources=found, uses=used, sell_price=item.sell_price, sell_bonuses=bonuses)
