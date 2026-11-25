"""Load and cross-validate the game data in ``configs/*.toml``."""

import os
import tomllib
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path

from pydantic import ValidationError

from .models import HandMap, Island, Scene, Npc, TileKind, WorldRules, NamedRules, QuestRules, LevelRules, LOCATION_SKILLS, LOCATIONS_PER_AREA, AccessoryRules, AreaRules, ChangelogEntry, LegacyTool, ForgeRules, MarketRules, Notice, Location, ScrollRules, ShipmentRules, SmithingRules, ToolRules, MasteryRules, CombatRules, DropTable, EconomyRules, BestiaryRules, Enchant, Enemy, FarmingRules, FishingRules, ForagingRules, Item, MiningRules, Pet, PetScoreRules, Rank, Recipe, Skill

CONFIG_DIR = Path(__file__).resolve().parents[2] / "configs"

# Stats the engines read that no enchant gives any more (their scrolls were retired; smithing part traits give them now).
TRAIT_ONLY_STATS = frozenset({"power", "scholar", "appraise", "rich_chance", "ore_yield", "good_chop", "crop_yield", "danger_reduction",
                              "bite_speed", "wear_slow", "rare_luck", "drop_luck", "drop_amount"})  # the last four: accessory traits (configs/accessories.toml)


class RegistryError(Exception):
    """The game data is invalid. The message names the file and entry."""


class UnknownItem(KeyError):
    pass


class UnknownEnchant(KeyError):
    pass


def _merge(base: dict, over: dict) -> dict:
    """`over` laid on top of `base`: tables merge key by key, anything else (numbers, lists) is replaced."""
    out = dict(base)
    for key, value in over.items():
        out[key] = _merge(out[key], value) if isinstance(value, dict) and isinstance(out.get(key), dict) else value
    return out


def _read(config_dir: Path, name: str) -> dict:
    """A data file. Your own tuning can live in ``configs/local/<name>.toml`` (git-ignored): it is laid over the shared file when the bot
    runs, so you never have uncommitted edits in the shared ones. Tests ignore it (they set COCOCAP_NO_LOCAL_CONFIG)."""
    path = config_dir / f"{name}.toml"
    try:
        with path.open("rb") as f:
            data = tomllib.load(f)
        local = config_dir / "local" / f"{name}.toml"
        if local.is_file() and not os.environ.get("COCOCAP_NO_LOCAL_CONFIG"):
            with local.open("rb") as f:
                data = _merge(data, tomllib.load(f))
        return data
    except FileNotFoundError:
        raise RegistryError(f"missing data file: {path}") from None
    except tomllib.TOMLDecodeError as e:
        raise RegistryError(f"{path.name}: {e}") from e


def _build(model, filename: str, entries: Iterable[tuple[str, dict]]) -> list:
    built = []
    for key, fields in entries:
        try:
            built.append(model(**fields))
        except ValidationError as e:
            problems = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())
            raise RegistryError(f"{filename}.toml [{key}]: {problems}") from e
    return built


class Registry:
    """Read-only lookup of every item, pet, enemy and rank."""

    def __init__(
        self,
        items: list[Item],
        pets: list[Pet],
        enemies: list[Enemy],
        ranks: list[Rank],
        enchants: list[Enchant] | None = None,
        mining: MiningRules | None = None,
        economy: EconomyRules | None = None,
        farming: FarmingRules | None = None,
        foraging: ForagingRules | None = None,
        fishing: FishingRules | None = None,
        combat: CombatRules | None = None,
        drop_tables: list[DropTable] | None = None,
        bestiary: BestiaryRules | None = None,
        mastery: MasteryRules | None = None,
        tools: ToolRules | None = None,
        shipments: ShipmentRules | None = None,
        scrolls: ScrollRules | None = None,
        recipes: list[Recipe] | None = None,
        pet_score: PetScoreRules | None = None,
        areas: AreaRules | None = None,
        locations: dict[str, list[Location]] | None = None,
        notices: list[Notice] | None = None,
        smithing: SmithingRules | None = None,
        changelog: list[ChangelogEntry] | None = None,
        legacy_tools: dict[str, LegacyTool] | None = None,
        market: MarketRules | None = None,
        forge: ForgeRules | None = None,
        accessories: AccessoryRules | None = None,
        levels: LevelRules | None = None,
        quests: QuestRules | None = None,
        named_weapons: NamedRules | None = None,
        world: WorldRules | None = None,
        islands: list[Island] | None = None,
        scenes: list[Scene] | None = None,
    ):
        # Player news, newest first (a stable sort keeps the file order for entries of the same day, so write new ones at the top).
        self.notices: list[Notice] = sorted(notices or [], key=lambda n: n.date, reverse=True)
        self.changelog: list[ChangelogEntry] = sorted(changelog or [], key=lambda e: e.date, reverse=True)
        self.areas = areas
        self.locations: dict[str, list[Location]] = locations or {}  # skill -> its named locations, in unlock order
        self.items: dict[str, Item] = {i.id: i for i in items}
        self.pets: dict[str, Pet] = {p.id: p for p in pets}
        self.enemies: dict[str, Enemy] = {e.id: e for e in enemies}
        self.ranks: dict[int, Rank] = {r.rank_id: r for r in ranks}
        self.enchants: dict[str, Enchant] = {e.id: e for e in enchants or []}
        self.mining = mining
        self.economy = economy
        self.pet_score = pet_score
        self.farming = farming
        self.foraging = foraging
        self.fishing = fishing
        self.combat = combat
        self.bestiary = bestiary
        self.mastery = mastery
        self.tools = tools
        self.shipments = shipments
        self.smithing = smithing
        self.legacy_tools: dict[str, LegacyTool] = legacy_tools or {}  # frozen old upgrade-chain tools (configs/legacy_tools.toml)
        self.accessories = accessories  # skill gear: 2 slots per skill (configs/accessories.toml)
        self.forge = forge  # the Forge and the imbuing wizards (configs/forge.toml)
        self.market = market  # the Travelling Merchant and Black Market (configs/market.toml)
        self.quests = quests  # the story and side quests (configs/quests.toml)
        self.named_weapons = named_weapons or NamedRules()  # rare named Cores/Bindings and their weapons (configs/named_weapons.toml)
        self.islands: dict[str, Island] = {i.id: i for i in islands or []}  # area id -> its painted scene (configs/islands.toml)
        self.scenes: dict[str, Scene] = {sc.id: sc for sc in scenes or []}  # location scenes (configs/scenes.toml)
        self.world = world  # the tile grid: legend, people, hand-made maps (configs/world.toml, configs/maps/)
        self.levels = levels  # what every skill level pays (configs/levels.toml)
        self.scrolls = scrolls
        self.recipes: dict[str, Recipe] = {r.id: r for r in recipes or []}
        self.drop_tables: dict[str, DropTable] = {t.id: t for t in drop_tables or []}
        self._validate()

    # --- lookups -------------------------------------------------------------------------
    def item(self, item_id: str) -> Item:
        try:
            return self.items[item_id]
        except KeyError:
            raise UnknownItem(item_id) from None

    def find_item(self, item_id: str) -> Item | None:
        return self.items.get(item_id)

    def items_for_skill(self, skill: Skill | None) -> list[Item]:
        return [i for i in self.items.values() if i.skill == skill]

    def shop_items(self) -> list[Item]:
        return [i for i in self.items.values() if i.buyable]

    def enchant(self, enchant_id: str) -> Enchant:
        try:
            return self.enchants[enchant_id]
        except KeyError:
            raise UnknownEnchant(enchant_id) from None

    def rank(self, rank_id: int) -> Rank:
        return self.ranks[rank_id]

    def next_rank(self, rank_id: int) -> Rank | None:
        return self.ranks.get(rank_id + 1)

    def recipe(self, recipe_id: str) -> Recipe:
        try:
            return self.recipes[recipe_id]
        except KeyError:
            raise UnknownItem(recipe_id) from None

    # --- validation ----------------------------------------------------------------------
    def _validate_recipes(self) -> list[str]:
        problems = []
        for r in self.recipes.values():
            out = self.items.get(r.output)
            if out is None:
                problems.append(f"recipes.toml [{r.id}]: unknown output item '{r.output}'")
            elif out.is_instance:
                problems.append(f"recipes.toml [{r.id}]: output '{r.output}' is a tool (tools are not crafted here)")
            problems += [f"recipes.toml [{r.id}]: unknown input item '{i}'" for i in r.inputs if i not in self.items]
            problems += [f"recipes.toml [{r.id}]: input '{i}' is a tool" for i in r.inputs if i in self.items and self.items[i].is_instance]
            if r.output in r.inputs:
                problems.append(f"recipes.toml [{r.id}]: consumes its own output '{r.output}'")
        return problems

    def _validate_world(self) -> list[str]:
        if self.world is None:
            return []
        problems = []
        for layer in ("ground", "object"):
            codes = [t.code for t in self.world.tiles.values() if t.layer == layer]
            problems += [f"world.toml: {layer} code '{c}' is used twice" for c in sorted({c for c in codes if codes.count(c) > 1})]
        area_ids = {a.id for a in self.areas.areas} if self.areas else None
        for m in self.world.maps.values():
            problems += self.world.problems(m, area_ids)
        for scene in self.scenes.values():
            problems += scene.problems(set(self.world.npcs), area_ids or set())
        for island in self.islands.values():
            problems += island.problems(area_ids or set(), set(self.world.npcs))
        return problems

    def _validate_areas(self, rules: AreaRules) -> list[str]:
        problems = []
        for area in rules.areas:
            problems += [f"areas.toml [{area.id}]: unknown fuel item '{i}'" for i in area.fuel if i not in self.items]
        for n, tier in enumerate(rules.ship_tiers, 1):
            problems += [f"areas.toml ship tier {n}: unknown part '{i}'" for i in tier.parts if i not in self.items]
            # Tier n is built while you can reach areas 0..n-1, so its floors may only name skills open by then.
            for s in tier.skill_floors:
                if s not in LOCATION_SKILLS:  # (the skills with a saved level; smithing is a light skill)
                    problems.append(f"areas.toml ship tier {n}: unknown skill '{s}'")
                elif rules.area_index(rules.gate(s).area) > n - 1:
                    problems.append(f"areas.toml ship tier {n}: needs {s}, which opens in a later area")
        sold: dict[str, str] = {}
        for area in rules.areas:
            for item_id in area.shop:
                item = self.items.get(item_id)
                if item is None:
                    problems.append(f"areas.toml [{area.id}] shop: unknown item '{item_id}'")
                elif item.price <= 0:
                    problems.append(f"areas.toml [{area.id}] shop: '{item_id}' has no price")
                elif item_id in sold:
                    problems.append(f"areas.toml [{area.id}] shop: '{item_id}' is already sold in {sold[item_id]}")
                sold.setdefault(item_id, area.id)
            if area.shop and rules.area_index(area.id) < rules.area_index(rules.gate("shop").area):
                problems.append(f"areas.toml [{area.id}]: has a shop before the shop opens")
        problems += [f"items.toml [{i.id}]: has a price but no area shop sells it" for i in self.items.values() if i.price and i.id not in sold]
        return problems

    def _validate_locations(self, rules: AreaRules) -> list[str]:
        problems = []
        per_skill = LOCATIONS_PER_AREA * len(rules.areas)
        for skill in ("mining", "fishing", "foraging", "farming", "combat"):
            locs = self.locations.get(skill)
            if not locs:
                problems.append(f"locations.toml: no locations for '{skill}'")
                continue
            if len(locs) != per_skill:
                problems.append(f"locations.toml [{skill}]: needs {per_skill} locations, has {len(locs)}")
            ids = [loc.id for loc in locs]
            problems += [f"locations.toml [{skill}]: duplicate id '{i}'" for i in sorted({i for i in ids if ids.count(i) > 1})]
            if skill == "fishing" and ids[:4] != ["pond", "river", "reef", "deep_sea"]:
                problems.append("locations.toml [fishing]: the first four must be pond, river, reef, deep_sea (saved in player state)")
        seeds = self.farming.field_seeds
        if len(seeds) != per_skill:
            problems.append(f"farming.toml field_seeds: needs {per_skill} seeds (one per field), has {len(seeds)}")
        problems += [f"farming.toml field_seeds: '{s}' is not a seed item" for s in seeds if not (self.items.get(s) and self.items[s].seed)]
        if len(self.farming.zone_materials) != len(seeds):
            problems.append(f"farming.toml zone_materials: needs one list per field ({len(seeds)}), has {len(self.farming.zone_materials)}")
        for n, ids in enumerate(self.farming.zone_materials, 1):
            problems += [f"farming.toml zone_materials zone {n}: '{i}' is not a farming material with a drop table"
                         for i in ids if not ((it := self.items.get(i)) and it.drop and it.category == "material" and it.skill == "farming")]
        problems += [f"farming.toml field_seeds: duplicate '{s}'" for s in sorted({s for s in seeds if seeds.count(s) > 1})]
        return problems

    def _validate_smithing(self) -> list[str]:
        """Every trait must name a stat the engines read: one some enchant uses, or one the retired stat scrolls used
        (keen, scholar, appraiser, veinfinder, bounty, sharp_eye, fertile became part traits; the engines still read them)."""
        if self.smithing is None:
            return []
        known = {getattr(e, "stat", None) for enchant in self.enchants.values() for e in enchant.effects} | TRAIT_ONLY_STATS
        problems = [f"smithing.toml [{t.id}]: unknown stat '{t.stat}'" for t in self.smithing.trait_pool if t.stat not in known]
        problems += [f"smithing.toml [extras]: unknown spirit '{i}'" for i in self.smithing.extras.spirits if i not in self.items]
        if self.smithing.extras.nit not in self.items:
            problems.append(f"smithing.toml [extras]: unknown nit item '{self.smithing.extras.nit}'")
        return problems

    def _validate_quests(self) -> list[str]:
        """Every id a quest goal or reward names must exist, so a typo fails at load, not in front of a player."""
        if self.quests is None:
            return []
        from cococap.user import SKILL_MODELS  # (here: user imports the registry)

        problems = []
        if self.areas is not None:
            for key in ("bits_per_minute", "rate"):
                if len(getattr(self.quests, key)) != len(self.areas.areas):
                    problems.append(f"quests.toml [rewards] {key}: needs one number per area ({len(self.areas.areas)})")
        area_ids = {a.id for a in self.areas.areas} if self.areas else set()
        for q in self.quests.quests:
            g, where = q.goal, f"quests.toml {q.id}"
            if q.area not in area_ids:
                problems.append(f"{where}: unknown area '{q.area}'")
            if g.kind in ("stat", "best") and not g.key:
                problems.append(f"{where}: a {g.kind} goal needs `key`")
            if g.kind in ("skill_stat", "level") and g.skill not in SKILL_MODELS:
                problems.append(f"{where}: unknown skill '{g.skill}'")
            if g.kind == "skill_stat" and g.skill in SKILL_MODELS:
                stats = SKILL_MODELS[g.skill].model_fields.get("stats")
                if stats is None or g.field not in stats.annotation.model_fields:
                    problems.append(f"{where}: {g.skill} has no stat '{g.field}'")
            if g.kind == "kills" and g.enemy not in self.enemies:
                problems.append(f"{where}: unknown enemy '{g.enemy}'")
            if g.kind == "held" and g.item not in self.items:
                problems.append(f"{where}: unknown item '{g.item}'")
            problems += [f"{where}: reward item '{i}' does not exist" for i in q.reward.items if i not in self.items]
            if q.find is not None:
                item = self.items.get(q.find.item)
                if item is None or not item.is_quest:
                    problems.append(f"{where}: find item '{q.find.item}' must be a quest_item")
                if g.kind != "held" or g.item != q.find.item:
                    problems.append(f"{where}: a quest with a find must have the goal held of that same item")
            if g.kind == "held" and (item := self.items.get(g.item)) is not None and item.is_quest and (q.find is None or q.find.item != g.item):
                problems.append(f"{where}: a quest item goal needs a `find` that hands out '{g.item}'")
            if q.after and q.after not in {x.id for x in self.quests.quests}:
                problems.append(f"{where}: unknown `after` quest '{q.after}'")
        return problems

    def _validate_named(self) -> list[str]:
        """Named parts name real enemies, areas, weapon kinds and skills; quest rewards name real named parts."""
        named = self.named_weapons.named
        problems: list[str] = []
        areas = {row.area for row in self.smithing.area_weights} if self.smithing else set()
        skills = self.combat.skills if self.combat else {}
        for n in named:
            where = f"named_weapons.toml [{n.id}]"
            if n.drop.enemy not in self.enemies:
                problems.append(f"{where}: unknown enemy '{n.drop.enemy}'")
            if areas and n.area not in areas:
                problems.append(f"{where}: no smithing area_weights row for area {n.area}")
            if self.combat is not None and n.kind not in self.combat.weapons:
                problems.append(f"{where}: '{n.kind}' is not a weapon type")
            problems += [f"{where}: unknown skill '{s}'" for s in [*n.skills, *([n.set_skill] if n.set_skill else [])] if s not in skills]
        if self.quests is not None:
            ids = {n.id for n in named}
            problems += [f"quests.toml {q.id}: unknown named part '{q.reward.named}'" for q in self.quests.quests if q.reward.named and q.reward.named not in ids]
        return problems

    def _validate_accessories(self) -> list[str]:
        """Accessory traits and templates must name stats the engines read, and every template needs its item entry."""
        if self.accessories is None:
            return []
        known = {getattr(e, "stat", None) for enchant in self.enchants.values() for e in enchant.effects} | TRAIT_ONLY_STATS
        problems = [f"accessories.toml [{t.id}]: unknown stat '{t.stat}'" for t in self.accessories.trait_pool if t.stat not in known]
        for t in self.accessories.templates:
            problems += [f"accessories.toml [{t.id}]: unknown stat '{s}'" for s in t.stats if s not in known]
            item = self.items.get(t.id)
            if item is None or item.category != "accessory":
                problems.append(f"items.toml: accessory '{t.id}' needs an item entry with category 'accessory'")
        return problems

    def _validate_mining(self, rules: MiningRules) -> list[str]:
        return _validate_mining_items(self, rules)

    def _validate(self) -> None:
        problems: list[str] = []
        for item in self.items.values():
            if item.crop:
                seed = self.items.get(item.crop.seed)
                if seed is None or seed.seed is None:
                    problems.append(f"{item.id}: crop.seed '{item.crop.seed}' is not a seed item")
                elif seed.seed.grows_into != item.id:
                    problems.append(f"{item.id}: seed '{seed.id}' grows into '{seed.seed.grows_into}'")
            if item.scroll and item.scroll.enchant not in self.enchants:
                problems.append(f"{item.id}: scroll of unknown enchant '{item.scroll.enchant}'")
            if item.seed:
                crop = self.items.get(item.seed.grows_into)
                if crop is None or crop.crop is None:
                    problems.append(f"{item.id}: seed.grows_into '{item.seed.grows_into}' is not a crop")
        problems += self._validate_recipes()
        problems += self._validate_smithing()
        problems += self._validate_accessories()
        if self.forge is not None:
            problems += [f"forge.toml [[element]] {e.id}: needs the item spirit_of_{e.id}" for e in self.forge.elements if f"spirit_of_{e.id}" not in self.items]
            problems += [f"forge.toml [[imbuer]] {i.id}: needs a [[gate]] in areas.toml" for i in self.forge.imbuers
                         if self.areas and i.id not in {g.feature for g in self.areas.gates}]
        problems += self._validate_quests()
        problems += self._validate_world()
        problems += self._validate_named()
        if self.scrolls is not None:
            for skill in ("mining", "foraging"):
                source = getattr(self.scrolls, skill)
                if source is None:
                    continue
                problems += [f"scrolls.toml [{skill}]: '{i}' is not a scroll item" for i in source.pool
                             if i not in self.items or self.items[i].category != "scroll"]
        if self.farming is not None:
            crop_scrolls = [(f"crop '{i.id}'", i.crop.scroll) for i in self.items.values() if i.crop and i.crop.scroll]
            crop_scrolls.append(("anomaly_scroll", self.farming.anomaly_scroll))
            for where, scroll in crop_scrolls:
                if scroll is not None and (scroll.item not in self.items or self.items[scroll.item].category != "scroll"):
                    problems.append(f"farming {where}: '{scroll.item}' is not a scroll item")
        if self.foraging is not None:
            tree_scrolls = [(f"species '{sp.id}'", sp.scroll) for sp in self.foraging.species] + [(f"grain '{g.id}'", g.scroll) for g in self.foraging.chopping.grains]
            for where, scroll in tree_scrolls:
                if scroll is not None and (scroll.item not in self.items or self.items[scroll.item].category != "scroll"):
                    problems.append(f"foraging.toml {where}: '{scroll.item}' is not a scroll item")
        if self.mining is not None:
            problems += self._validate_mining(self.mining)
        if self.fishing is not None:
            fish = [i for i in self.items.values() if i.skill == "fishing" and i.category == "fish" and i.drop]
            problems += [f"{i.id}: every fish needs a [size]" for i in fish if i.size is None]
            problems += [f"{i.id}: fish of rarity {self.fishing.reel.mystery_from_rarity}+ need a [reel] tell for their ❓"
                         for i in fish if i.rarity >= self.fishing.reel.mystery_from_rarity and i.reel is None]
            if not any(i.drop.rate == 1 for i in fish):
                problems.append("fishing: at least one fish needs drop rate 1 so every cast catches something")
            problems += [f"fishing.toml [fight.fish]: '{f}' is not a fish" for f in self.fishing.fight.fish
                         if f not in self.items or self.items[f].category != "fish"]
            cb = self.fishing.community.book
            problems += [f"fishing.toml community book: '{f}' is not a fish" for f in cb.fish
                         if f not in self.items or self.items[f].category != "fish"]
            problems += [f"fishing.toml community book: no need for rarity {self.items[f].rarity}" for f in cb.fish
                         if f in self.items and (self.items[f].rarity not in cb.need_base or self.items[f].rarity not in cb.need_step)]
            for w in self.fishing.waters:
                problems += [f"fishing.toml water '{w.id}': '{f}' is not a fish" for f in w.fish
                             if f not in self.items or self.items[f].category != "fish"]
            loc_ids = [loc.id for loc in self.locations.get("fishing", [])]
            if [w.id for w in self.fishing.waters] != loc_ids:
                problems.append("fishing.toml: waters must be one per fishing location, in locations.toml order")
            pots = self.fishing.pots
            problems += [f"fishing.toml pots: unknown item '{i}'" for i in (*pots.craft_items, *(m for lv in pots.levels for m in lv.upgrade_items))
                         if i not in self.items]
            if pots.slot_levels != sorted(pots.slot_levels) or pots.slot_levels[0] < 1:
                problems.append("fishing.toml pots: slot_levels must be ascending and start at 1 or more")
            intervals = [lv.interval_minutes for lv in pots.levels]
            capacities = [lv.capacity for lv in pots.levels]
            if intervals != sorted(intervals, reverse=True) or capacities != sorted(capacities):
                problems.append("fishing.toml pots: each pot level must catch faster and hold more than the one before")
            if not any(i.bait for i in self.items.values()):
                problems.append("fishing.toml pots: there needs to be at least one bait item")
            problems += [f"fishing.toml boss: unknown loot item '{row.item}'" for row in self.fishing.boss.loot
                         if row.item not in self.items]
            problems += [f"fishing.toml treasure: unknown loot item '{row.item}'" for row in self.fishing.treasure.loot
                         if row.item not in self.items]
            fishing_scrolls = [(f"boss '{b.name}'", b.scroll) for b in self.fishing.boss.bosses] + [(f"water '{w.id}'", w.scroll) for w in self.fishing.waters]
            for where, scroll in fishing_scrolls:
                if scroll is not None and (scroll.item not in self.items or self.items[scroll.item].category != "scroll"):
                    problems.append(f"fishing.toml {where}: '{scroll.item}' is not a scroll item")
        if self.foraging is not None:
            problems += [f"foraging.toml rotate: unknown wedge item '{w.item}'" for w in self.foraging.rotate.wedges if w.item not in self.items]
        if self.foraging is not None:
            for sp in self.foraging.species:
                for d in sp.drops:
                    if d.item not in self.items:
                        problems.append(f"foraging.toml species '{sp.id}': unknown drop item '{d.item}'")
                    elif self.items[d.item].skill != "foraging":
                        problems.append(f"foraging.toml species '{sp.id}': drop '{d.item}' must be a foraging item")
        if self.levels is not None:
            problems += [f"levels.toml stats: unknown skill '{s}'" for s in self.levels.stats if s not in LOCATION_SKILLS]
            problems += [f"levels.toml milestone: unknown item '{i}'" for m in self.levels.milestones for i in m.items if i not in self.items]
        if self.areas is not None:
            problems += self._validate_areas(self.areas)
            problems += self._validate_locations(self.areas)
            if self.foraging is not None and len(self.locations.get("foraging", [])) != self.foraging.zones:
                problems.append("foraging.toml: zones must equal the number of foraging locations (forests) in locations.toml")
        if self.farming is not None and self.farming.deed_item not in self.items:
            problems.append(f"farming.toml: unknown deed item '{self.farming.deed_item}'")
        for table in self.drop_tables.values():
            problems += [f"drops.toml [{table.id}]: unknown item '{e.item}'" for e in table.entries if e.item and e.item not in self.items]
        for enemy in self.enemies.values():
            if enemy.drops and enemy.drops not in self.drop_tables:
                problems.append(f"enemies.toml [{enemy.id}]: unknown drop table '{enemy.drops}'")
        if self.combat is not None:
            problems += _validate_combat(self, self.combat)
        wild = self.economy.pets.wild
        if not set(wild.weights) >= {p.rarity for p in self.pets.values() if p.skill != "combat"} or set(wild.weights) != set(wild.min_area):
            problems.append("economy.toml [pets.wild]: weights and min_area need an entry for every pet rarity")
        for pet in self.pets.values():
            if pet.rarity not in self.economy.pets.xp_scale:
                problems.append(f"economy.toml [pets.xp_scale] has no scale for rarity {pet.rarity} ({pet.id})")
        expected = list(range(len(self.ranks)))
        if sorted(self.ranks) != expected:
            problems.append(f"ranks must be numbered 0..{len(self.ranks) - 1} without gaps")
        if problems:
            raise RegistryError("; ".join(problems))


def _validate_combat(reg: "Registry", rules: CombatRules) -> list[str]:
    problems = []
    for tier, d in rules.dungeons.items():
        where = f"dungeons.toml tiers.{tier}"
        problems += [f"{where}: unknown enemy '{e}'" for e in [*d.enemies, d.boss] if e not in reg.enemies]
        if d.loot not in reg.drop_tables:
            problems.append(f"{where}: unknown drop table '{d.loot}'")
        if d.key not in reg.items:
            problems.append(f"{where}: its key item '{d.key}' is missing from items.toml")
        if not any(d.tiles.values()):
            problems.append(f"{where}: tiles need a weight above 0")
    for key, skill in rules.skills.items():
        if key != skill.id:
            problems.append(f"combat.toml skill '{key}' has id '{skill.id}'")
    for enemy in reg.enemies.values():
        every = [*enemy.skills, *(s for ph in enemy.phases for s in ph.skills or [])]
        problems += [f"enemies.toml [{enemy.id}]: unknown skill '{s}'" for s in every if s not in rules.skills]
    for kit, skills in rules.kits.items():
        if kit != "default":
            problems.append(f"combat.toml kits: only 'default' (bare hands) is allowed, not '{kit}'; weapons use [classes]")
        problems += [f"combat.toml kits.{kit}: unknown skill '{s}'" for s in skills if s not in rules.skills]
        if len(skills) > 5:
            problems.append(f"combat.toml kits.{kit}: at most 5 skills (they are one row of buttons)")
        if not skills or rules.skills.get(skills[0]) and rules.skills[skills[0]].cooldown:
            problems.append(f"combat.toml kits.{kit}: the first skill must have no cooldown")
    if "default" not in rules.kits:
        problems.append("combat.toml kits: a 'default' kit is needed")
    weapons = [w for c in rules.classes.values() for w in c.weapons]
    for kind in weapons:
        if weapons.count(kind) != 1:
            problems.append(f"combat.toml classes: weapon '{kind}' needs exactly one class")
        if kind not in rules.weapons:
            problems.append(f"combat.toml classes: weapon '{kind}' has no [weapons.{kind}] skill pool")
    problems += [f"combat.toml weapons.{kind}: no class lists this weapon" for kind in rules.weapons if kind not in weapons]
    for kind, weapon in rules.weapons.items():
        kit = weapon.kit
        problems += [f"combat.toml weapons.{kind}: unknown skill '{k.skill}'" for k in kit if k.skill not in rules.skills]
        if not kit or len(kit) > 25:
            problems.append(f"combat.toml weapons.{kind}: 1 to 25 skills (the pool; the loadout picker is one dropdown)")
            continue
        first = rules.skills.get(kit[0].skill)
        if kit[0].level != 0 or kit[0].tier != 1 or (first and (first.cooldown or first.cost)):
            problems.append(f"combat.toml weapons.{kind}: the first skill must be level 0, tier 1, with no cooldown or cost")
        if any(a.level > b.level or a.tier > b.tier for a, b in zip(kit, kit[1:], strict=False)):
            problems.append(f"combat.toml weapons.{kind}: kit levels and tiers must not go down")
        if sum(1 for k in kit if k.level == 0 and k.tier == 1) < 4:
            problems.append(f"combat.toml weapons.{kind}: needs at least 4 skills at class level 0, tier 1 (the starting loadout)")
    for cid, cls in rules.classes.items():
        if cls.resource not in rules.resources:
            problems.append(f"combat.toml classes.{cid}: resource '{cls.resource}' has no [resources.{cls.resource}]")
    if list(rules.zones) != [loc.id for loc in reg.locations.get("combat", [])]:
        problems.append("combat.toml: [zones.*] must be one per combat location in locations.toml, in the same order")
    for zone in rules.zones.values():
        for e in [*zone.enemies, *([zone.rare] if zone.rare else [])]:
            if e not in reg.enemies:
                problems.append(f"combat.toml zone '{zone.id}': unknown enemy '{e}'")
    for enc in rules.encounters:
        problems += [f"combat.toml encounter '{enc.id}': unknown enemy '{e}'" for e in enc.enemies if e not in reg.enemies]
        if enc.key and (enc.key not in reg.items or reg.items[enc.key].category != "key_item"):
            problems.append(f"combat.toml encounter '{enc.id}': key '{enc.key}' is not a key_item")
    return problems


BOMB_ITEM = "tool_scarab_bomb"  # the consumable that clears a row (see services.mining.use_bomb)


def _validate_mining_items(reg: "Registry", rules: MiningRules) -> list[str]:
    problems = []

    def need(item_id: str, where: str) -> None:
        if item_id not in reg.items:
            problems.append(f"mining.toml {where}: unknown item '{item_id}'")

    all_tables = [("depth_tables", rules.depth_tables)] + [(f"mine '{s.id}' tables", s.tables) for s in rules.mines if s.tables]
    for label, tables in all_tables:
        if len(tables) != len(rules.depth_tables):
            problems.append(f"mining.toml {label}: needs {len(rules.depth_tables)} tables (one per depth tier), has {len(tables)}")
        for row, table in enumerate(tables):
            previous_rate = None
            for item_id in table:
                need(item_id, f"{label}[{row}]")
                item = reg.items.get(item_id)
                if item is None:
                    continue
                if item.drop is None:
                    problems.append(f"mining.toml {label}[{row}]: '{item_id}' has no drop table")
                    continue
                if previous_rate is not None and item.drop.rate > previous_rate:
                    problems.append(
                        f"mining.toml {label}[{row}]: '{item_id}' (1/{item.drop.rate}) must come "
                        f"before more common items (list rarest first)"
                    )
                previous_rate = item.drop.rate
        if not set(rules.reactor.core_gems) <= set(tables[-1]):  # (the reactor must always be feedable, in every mine)
            problems.append(f"mining.toml {label}: the deepest table must hold all the reactor core gems")
    if [s.id for s in rules.mines] != [loc.id for loc in reg.locations.get("mining", [])]:
        problems.append("mining.toml: [[mines]] must be one per mining location, in locations.toml order")
    in_tables = {i for _, tables in all_tables for table in tables for i in table}
    for t in rules.mine_types:
        for item_id in (*t.ore_boost, *t.ore_yield):
            need(item_id, f"mine type '{t.id}' ore_boost/ore_yield")
            if item_id in reg.items and item_id not in in_tables:
                problems.append(f"mining.toml mine type '{t.id}': '{item_id}' is in no depth table, so boosting it would do nothing")
        if t.scroll:
            need(t.scroll.item, f"mine type '{t.id}' scroll")
            if t.scroll.item in reg.items and reg.items[t.scroll.item].scroll is None:
                problems.append(f"mining.toml mine type '{t.id}': '{t.scroll.item}' is not a scroll")
    sw = rules.descent.second_wind_item
    if sw in reg.items and reg.items[sw].scroll is None:
        problems.append(f"mining.toml [descent] second_wind_item: '{sw}' is not a scroll")
    mini = rules.mini_wyrmhole
    for item_id in (*(i for r in mini.rows for i in r.pool), *mini.last_row_bonus, *(i for r in rules.wyrmhole.rows for i in r.pool), rules.wyrmhole.implosion_item, *rules.reactor.core_gems,
                    *(i for prize in rules.scarab.prizes for i in prize.items), BOMB_ITEM,
                    *rules.descent.hardness, *rules.descent.vault_ore):
        need(item_id, "item reference")
    return problems


STAR_MARKS = {1: "★", 2: "★★", 3: "★★★"}


def star_variants(items: list[Item], rules) -> list[Item]:
    """The 1-, 2- and 3-star versions of every starrable material: `<id>_s1`, `<id>_s2`, `<id>_s3`. Own stacks, never in a drop pool (`drop` is None: stars are
    rolled by the star service when the base item drops), not sold in shops, sell price = base x the star multiplier."""
    by_id = {i.id: i for i in items}
    out = []
    for item_id in rules.starrable:
        base = by_id.get(item_id)
        if base is None:
            raise RegistryError(f"economy.toml [stars]: starrable item '{item_id}' does not exist")
        if base.category != "material" or base.tool or base.stars != 0:
            raise RegistryError(f"economy.toml [stars]: '{item_id}' must be a plain material")
        for stars in (1, 2, 3):
            vid = f"{item_id}_s{stars}"
            if vid in by_id:
                raise RegistryError(f"economy.toml [stars]: '{vid}' already exists as an item")
            out.append(base.model_copy(update={
                "id": vid, "name": f"{base.name} {STAR_MARKS[stars]}", "stars": stars, "star_of": item_id, "drop": None, "price": 0,
                "sell_price": round(base.sell_price * rules.sell_multipliers[stars]) if base.sell_price else 0,
                "wiki": f"{base.wiki} A {stars}-star version: same use, better quality, its own stack (it does not stack with the plain one).".strip(),
            }))
    return out


def load_registry(config_dir: Path = CONFIG_DIR) -> Registry:
    items = _build(Item, "items", ((k, {"id": k, **v}) for k, v in _read(config_dir, "items").items()))
    pets = _build(Pet, "pets", ((k, {"id": k, **v}) for k, v in _read(config_dir, "pets").items()))
    enemies = _build(Enemy, "enemies", ((k, {"id": k, **v}) for k, v in _read(config_dir, "enemies").items()))
    ranks = _build(Rank, "ranks", ((k, {"rank_id": int(k), **v}) for k, v in _read(config_dir, "ranks").items()))
    enchants = _build(Enchant, "enchants", ((k, {"id": k, **v}) for k, v in _read(config_dir, "enchants").items()))
    mining = _build(MiningRules, "mining", [("mining", _read(config_dir, "mining"))])[0]
    economy = _build(EconomyRules, "economy", [("economy", _read(config_dir, "economy"))])[0]
    items = items + star_variants(items, economy.stars)
    farming = _build(FarmingRules, "farming", [("farming", _read(config_dir, "farming"))])[0]
    foraging = _build(ForagingRules, "foraging", [("foraging", _read(config_dir, "foraging"))])[0]
    raw_areas = _read(config_dir, "areas")
    areas = _build(AreaRules, "areas", [("areas", {"areas": [{"id": k, **v} for k, v in raw_areas.get("area", {}).items()], "ship_tiers": raw_areas.get("ship_tier", []), "location_levels": raw_areas.get("locations", {}).get("min_levels", []), "gates": raw_areas.get("gate", []), **({"ship_xp_per_tier": raw_areas["ship"]["xp_per_tier"]} if "ship" in raw_areas else {}), **{f"overdrive_{k}": v for k, v in raw_areas.get("overdrive", {}).items()}})])[0]
    locations = _build_locations(_read(config_dir, "locations"), areas)
    fishing = _name_waters(_build(FishingRules, "fishing", [("fishing", _read(config_dir, "fishing"))])[0], locations)
    raw = _read(config_dir, "combat")
    raw["skills"] = {k: {"id": k, **v} for k, v in raw.get("skills", {}).items()}
    raw["classes"] = {k: {"id": k, **v} for k, v in raw.get("classes", {}).items()}
    raw["weapons"] = {k: {"id": k, **v} for k, v in raw.get("weapons", {}).items()}
    raw["encounters"] = [{"id": k, **v} for k, v in raw.get("encounters", {}).items()]
    raw["zones"] = {k: {"id": k, **v} for k, v in raw.get("zones", {}).items()}
    raw_dungeons = _read(config_dir, "dungeons")
    raw["dungeons"] = {int(k): {"tier": int(k), **v} for k, v in raw_dungeons.get("tiers", {}).items()}
    raw["dungeon_buffs"] = raw_dungeons.get("buffs", [])
    combat = _build(CombatRules, "combat", [("combat", raw)])[0]
    drops = _build(DropTable, "drops", ((k, {"id": k, **v}) for k, v in _read(config_dir, "drops").items()))
    bestiary = _build(BestiaryRules, "bestiary", [("bestiary", _read(config_dir, "bestiary"))])[0]
    mastery = _build(MasteryRules, "mastery", [("mastery", _read(config_dir, "mastery"))])[0]
    tools = _build(ToolRules, "tools", [("tools", _read(config_dir, "tools"))])[0]
    shipments = _build(ShipmentRules, "shipments", [("shipments", _read(config_dir, "shipments"))])[0]
    smithing = _build(SmithingRules, "smithing", [("smithing", _read(config_dir, "smithing"))])[0]
    raw_legacy = _read(config_dir, "legacy_tools")
    legacy_tools = dict(zip(raw_legacy, _build(LegacyTool, "legacy_tools", raw_legacy.items()), strict=True))
    market = _build(MarketRules, "market", [("market", _read(config_dir, "market"))])[0]
    forge = _build(ForgeRules, "forge", [("forge", _read(config_dir, "forge"))])[0]
    raw_levels = _read(config_dir, "levels")
    levels = _build(LevelRules, "levels", [("levels", {**{k: v for k, v in raw_levels.items() if k != "milestone"}, "milestones": raw_levels.get("milestone", [])})])[0]
    accessories = _build(AccessoryRules, "accessories", [("accessories", _read(config_dir, "accessories"))])[0]
    raw_quests = _read(config_dir, "quests")
    raw_rewards = raw_quests.get("rewards", {})
    quests = _build(QuestRules, "quests", [("quests", {"companion": raw_quests.get("companion", {}), "bits_per_minute": raw_rewards.get("bits_per_minute", []), "rate": raw_rewards.get("rate", []), "quest": raw_quests.get("quest", [])})])[0]
    raw_named = _read(config_dir, "named_weapons")
    named_weapons = _build(NamedRules, "named_weapons", [("named_weapons", {"named": raw_named.get("named", []), "min_share": raw_named.get("min_share", 0.01)})])[0]
    scrolls = _build(ScrollRules, "scrolls", [("scrolls", _read(config_dir, "scrolls"))])[0]
    recipes = _build(Recipe, "recipes", ((k, {"id": k, **v}) for k, v in _read(config_dir, "recipes").items()))
    pet_score = _build(PetScoreRules, "pet_score", [("pet_score", _read(config_dir, "pet_score"))])[0]
    notices = _build(Notice, "notices", ((n.get("id", f"#{i}"), n) for i, n in enumerate(_read(config_dir, "notices").get("notice", []))))
    seen = [n.id for n in notices]
    if dupes := sorted({i for i in seen if seen.count(i) > 1}):
        raise RegistryError(f"notices.toml: duplicate id(s) {dupes} (seen ids are stored per player, so every notice needs its own)")
    world = _load_world(config_dir)
    islands = _build(Island, "islands", ((f"island.{k}", {"id": k, **v}) for k, v in _read(config_dir, "islands").get("island", {}).items()))
    scenes = _build(Scene, "scenes", ((f"scene.{k}", {"id": k, **v}) for k, v in _read(config_dir, "scenes").get("scene", {}).items()))
    changelog = _build(ChangelogEntry, "changelog", ((f"entry {i + 1}", e) for i, e in enumerate(_read(config_dir, "changelog").get("entry", []))))
    return Registry(items, pets, enemies, ranks, enchants, mining, economy, farming, foraging, fishing, combat, drops, bestiary, mastery, tools,
                    shipments, scrolls, recipes, pet_score, areas, locations, notices=notices, changelog=changelog, smithing=smithing,
                    legacy_tools=legacy_tools, market=market, forge=forge, accessories=accessories, levels=levels, quests=quests,
                    named_weapons=named_weapons, world=world, islands=islands, scenes=scenes)


def _load_world(config_dir: Path) -> WorldRules:
    """The tile legend and people (world.toml) and every hand-made map (maps/*.json, which the Map Editor writes)."""
    import json

    raw = _read(config_dir, "world")
    tiles = _build(TileKind, "world", ((f"tile.{k}", {"id": k, **v}) for k, v in raw.get("tile", {}).items()))
    npcs = _build(Npc, "world", ((f"npc.{k}", {"id": k, **v}) for k, v in raw.get("npc", {}).items()))
    maps = []
    for path in sorted((config_dir / "maps").glob("*.json")):
        try:
            data = json.loads(path.read_text())
            maps.append(HandMap(**{"id": path.stem, **data}))
        except (ValueError, ValidationError) as e:
            raise RegistryError(f"maps/{path.name}: {e}") from e
    rules = raw.get("rules", {})
    try:
        return WorldRules(tiles={t.id: t for t in tiles}, npcs={n.id: n for n in npcs}, maps={m.id: m for m in maps},
                          forest=raw.get("wild", {}).get("forest"), fishing=raw.get("fishing", {}), cave=raw.get("cave"), quarry=raw.get("quarry", {}),
                          spots=raw.get("spots", {}), bar=raw.get("bar", {}), **rules)
    except ValidationError as e:
        raise RegistryError(f"world.toml: {e}") from e


def _name_waters(rules: FishingRules, locations: dict[str, list[Location]]) -> FishingRules:
    """Each water takes its name and emoji from its fishing location (configs/locations.toml), so they are written only once."""
    by_id = {loc.id: loc for loc in locations.get("fishing", [])}
    waters = [w.model_copy(update={"name": by_id[w.id].name, "emoji_raw": by_id[w.id].emoji}) if w.id in by_id else w for w in rules.waters]
    return rules.model_copy(update={"waters": waters})


def _build_locations(raw: dict, areas: AreaRules) -> dict[str, list[Location]]:
    """Turn locations.toml into Location rows. Area and min_level come from the location's unlock order (n), never from the file.
    Count and id checks live in Registry._validate_locations; a wrong count here is reported before the derived fields would break."""
    out: dict[str, list[Location]] = {}
    for skill, entries in raw.items():
        if not isinstance(entries, dict):
            raise RegistryError(f"locations.toml [{skill}]: expected a table of locations")
        if len(entries) > LOCATIONS_PER_AREA * len(areas.areas):
            raise RegistryError(f"locations.toml [{skill}]: more locations than the areas hold")
        rows = []
        ladder = areas.location_levels
        # Map world (docs/plans/map-world.md): a skill's spots go IN ORDER to the areas that host it, two each, so difficulty and
        # materials climb as you travel (the 1st host gets spots 1-2, the 2nd host 3-4, ...). These FIXED spots share the whole level
        # ladder, evenly spaced (first at level 1, last at the top). The spots left over are the rotating pool: they keep the ladder
        # level of their n and show, on their day, in the area they are themed for (the n-th pair of areas).
        hosts = areas.host_areas(skill)
        fixed = min(LOCATIONS_PER_AREA * len(hosts), len(entries))
        for n, (loc_id, fields) in enumerate(entries.items(), 1):
            if n <= fixed:
                area = areas.areas[hosts[(n - 1) // LOCATIONS_PER_AREA]].id
                # (rounding DOWN keeps the ladder's early small steps for the first spots: 1, 3, ...; the last spot still lands on the top)
                level = ladder[(n - 1) * (len(ladder) - 1) // (fixed - 1)] if fixed > 1 else ladder[0]
            else:
                area, level = areas.areas[(n - 1) // LOCATIONS_PER_AREA].id, ladder[n - 1]
            rows.append(Location(
                skill=skill, n=n, id=loc_id, name=fields.get("name", ""), emoji=fields.get("emoji", ""),
                area=area, min_level=level, fixed=n <= fixed,
            ))
        out[skill] = rows
    return out


@lru_cache(maxsize=1)
def get_registry() -> Registry:
    """The process-wide registry, loaded (and validated) on first use."""
    return load_registry()
