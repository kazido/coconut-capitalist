"""Farming rules: plots, seeds, the hourly rain, harvesting and the Farmer's Market.

Rain is **computed, not scheduled**. Every hour it rains; each growing plot grows one cycle with
``grow_chance``. Instead of a background job touching every player each hour, a farm catches up on the rains it
missed whenever it is looked at or changed. Each roll is seeded by (player, plot, hour), so

* looking at the farm twice never changes the outcome (no re-rolling by reopening it),
* rain keeps falling while the bot is offline,
* tests can say "three hours later" without a clock or a scheduler.

Everything that changes a farm catches up first, inside the same transaction. All randomness other than the rain
comes from an injected ``random.Random``.
"""

import datetime
import random
import time
from collections import Counter
from dataclasses import dataclass, field

from cococap.errors import GameRuleError
from cococap.models.skills.farming import Farming, Plot
from cococap.models.instance import ItemInstance
from cococap.registry import Registry, get_registry
from cococap.services import accessories, areas, pets, quests, scrolls, smithing, stars
from cococap.services.equipment import EffectiveStats, equipped_stats
from cococap.services.loot import roll_drop, scale_amount
from cococap.services.party import xp_multiplier
from cococap.user import Cooldowns, User

PLOTS = 9  # how many plots exist right now (the farm model has room for 27: three pages)
PAGE_PLOTS = 9  # plots on one page of the farm screen
MAX_CATCH_UP_HOURS = 24 * 400  # a farm left alone for over a year stops counting (and the loop stays bounded)
DAY = 86400


class FarmingError(GameRuleError):
    """A rule was broken; the message is safe to show the player."""


# ---- pure rules --------------------------------------------------------------------------------------
def hour_of(now: float) -> int:
    """The hour number a moment belongs to; the rain of hour h falls at its start."""
    return int(now // 3600)


def next_rain(now: float) -> int:
    """When it next rains (a unix time)."""
    return (hour_of(now) + 1) * 3600


def plot_of(farming: Farming, number: int) -> Plot:
    return getattr(farming.farm, f"plot_{number}")


def is_unlocked(farming: Farming, number: int, rules) -> bool:
    return number <= rules.free_plots or plot_of(farming, number).unlocked


def _grows(user_id: int, plot: int, hour: int, chance: float) -> bool:
    return random.Random(f"rain:{user_id}:{plot}:{hour}").random() < chance


def _blessed(user_id: int, hour: int, chance: float) -> bool:
    return random.Random(f"blessing:{user_id}:{hour}").random() < chance


def _waters(user_id: int, plot: int, hour: int, chance: float) -> bool:
    return random.Random(f"water:{user_id}:{plot}:{hour}").random() < chance


@dataclass(frozen=True)
class RainReport:
    rains: int  # hours in which at least one of your plots grew
    blessings: int
    matured: tuple[int, ...]  # plot numbers that finished growing


def apply_rain(farming: Farming, user_id: int, now: float, registry: Registry, grow_bonus: float = 0.0) -> RainReport:
    """Catch the farm up on the rains since it was last looked at. Mutates `farming`; safe to repeat."""
    rules, hour = registry.farming, hour_of(now)
    grew_in: set[int] = set()
    matured: list[int] = []
    for number in range(1, PLOTS + 1):
        plot = plot_of(farming, number)
        if not plot.crop_id or plot.can_harvest:
            continue
        needed = registry.item(plot.crop_id).seed.cycles
        for h in range(max(plot.since, hour - MAX_CATCH_UP_HOURS) + 1, hour + 1):
            if _grows(user_id, number, h, min(1.0, rules.grow_chance + grow_bonus)):
                plot.cycle += 1
                grew_in.add(h)
                if plot.cycle >= needed:
                    plot.can_harvest = True
                    matured.append(number)
                    break
        plot.since = max(plot.since, hour)
    blessings = sum(_blessed(user_id, h, rules.blessing_chance) for h in sorted(grew_in))
    farming.rain_god_blessings += blessings
    return RainReport(len(grew_in), blessings, tuple(matured))


@dataclass(frozen=True)
class Estimate:
    """How long `cycles` more cycles of growing take, in hours. Rain is luck, so this is a range: you are done by
    `early` in one try out of ten, and by `late` in nine out of ten."""

    typical: float
    early: int
    late: int

    def text(self) -> str:
        """e.g. "about 3h (1h to 7h)", "about 2.5 days (2 to 3.2 days)"."""
        return f"about {_span(self.typical)} ({_span(self.early)} to {_span(self.late)})"

    def short(self) -> str:
        """Just the typical time, for crowded places: "~3h", "~2.5 days"."""
        return f"~{_span(self.typical)}"


def _span(hours: float) -> str:
    if hours < 48:
        return f"{round(hours)}h" if hours >= 1 else "1h"
    days = hours / 24
    return f"{days:.1f} days" if days < 10 else f"{round(days)} days"


def cycles_per_watering(power: float) -> float:
    """What one watering adds to a plot on average: power / 5 cycles (power 5 = 1; below 5 it is a chance, power 3 = 0.6)."""
    return power / 5


def estimate(cycles_left: int, rules, per_watering: float = 0.0) -> Estimate:
    """How long until a crop has grown `cycles_left` more cycles. `per_watering` is the expected cycles your can adds if you water it EVERY
    hour (0 = only the rain counts). The exact odds for rain-only short crops, the normal approximation otherwise (very close)."""
    n, p = max(0, cycles_left), rules.grow_chance
    if n == 0:
        return Estimate(0.0, 0, 0)
    frac = per_watering % 1
    mean = p + per_watering
    typical = n / mean
    if per_watering == 0 and n <= 60:  # exact: the number of hours until the n-th success
        done, hours, early, late = [1.0] + [0.0] * n, 0, None, None  # done[k] = P(exactly k cycles so far)
        while late is None and hours < 100_000:
            hours += 1
            for k in range(n, 0, -1):
                done[k] = done[k] * (1 - p if k < n else 1) + done[k - 1] * p
            done[0] *= 1 - p
            if early is None and done[n] >= 0.1:
                early = hours
            if done[n] >= 0.9:
                late = hours
        return Estimate(typical, early or 1, late or hours)
    spread = 1.2816 * (n * (p * (1 - p) + frac * (1 - frac))) ** 0.5 / mean  # 10% / 90% of a normal curve
    return Estimate(typical, max(1, round(typical - spread)), round(typical + spread))


@dataclass(frozen=True)
class PlotView:
    """One plot as the screen needs it."""

    number: int
    unlocked: bool
    seed_id: str | None
    crop_id: str | None  # what it will give
    cycle: int
    needed: int
    ready: bool
    watered: bool = False  # you have watered it this hour
    golden: bool = False  # Golden Sprout: this planting will harvest tripled

    def left(self, rules, per_watering: float = 0.0) -> Estimate:
        """How long until it is ready, from now (the rain after this one, then the next...)."""
        return estimate(max(0, self.needed - self.cycle), rules, per_watering)

    @property
    def empty(self) -> bool:
        return self.unlocked and self.seed_id is None

    @property
    def growing(self) -> bool:
        return self.seed_id is not None and not self.ready

    @property
    def progress(self) -> float:
        return min(1.0, self.cycle / self.needed) if self.needed else 0.0


def plot_views(farming: Farming, registry: Registry, now: float | None = None) -> list[PlotView]:
    views = []
    hour = hour_of(now) if now is not None else None
    for number in range(1, PLOTS + 1):
        plot = plot_of(farming, number)
        seed = registry.item(plot.crop_id).seed if plot.crop_id else None
        views.append(PlotView(
            number, is_unlocked(farming, number, registry.farming), plot.crop_id,
            seed.grows_into if seed else None, plot.cycle, seed.cycles if seed else 0, plot.can_harvest,
            hour is not None and plot.watered == hour, plot.golden,
        ))
    return views


def level_of(farming: Farming) -> int:
    return User.xp_to_level(farming.xp)


# ---- the Farmer's Market calendar --------------------------------------------------------------------
def _day(now: float) -> int:
    return int(now // DAY)


def market_window(now: float, registry: Registry) -> tuple[bool, int]:
    """(is it open, when does that change). The market opens every day at each hour in `opens` (UTC) for `open_hours` hours."""
    m = registry.farming.market
    length = m.open_hours * 3600
    # every opening of yesterday, today and tomorrow (an opening may run past midnight)
    starts = sorted((_day(now) + d) * DAY + h * 3600 for d in (-1, 0, 1) for h in m.opens)
    for start in starts:
        if start <= now < start + length:
            return True, start + length
    return False, min(s for s in starts if s > now)


# ---- operations on a player (these persist) ------------------------------------------------------------
async def sync(user: User, now: float | None = None, registry: Registry | None = None) -> tuple[Farming, RainReport]:
    """Catch the farm up on the rain and return it (plus what the rain did)."""
    reg, now = registry or get_registry(), now if now is not None else time.time()
    seen: list[RainReport] = []
    grow = (await pets.bonuses(user, reg)).get("grow_chance", 0.0)
    farming = await user.update_skill("farming", lambda m: seen.append(apply_rain(m, user.id, now, reg, grow)))
    ready = sum(1 for v in plot_views(farming, reg) if v.ready)
    if ready:
        await user.stat_best("most_ready_at_once", ready)  # stats page: most plots ready to harvest at once
    return farming, seen[0]


async def locked_seeds(user: User, registry: Registry | None = None) -> dict[str, str]:
    """Seeds you may not buy yet, as {seed id: the field that opens it}: a field's seed needs farming open and the field's level.
    (Which area sells it is the area shop's rule.)"""
    reg = registry or get_registry()
    fields = reg.locations["farming"]
    level = await areas.skill_level(user, "farming") if await areas.is_open(user, "farming", reg) else 0
    return {seed: fields[n].name for n, seed in enumerate(reg.farming.field_seeds) if fields[n].min_level > level}


def grows_in(seed_id: str, zone: int, registry: Registry | None = None) -> bool:
    """Can this seed be planted in farm zone `zone`? Map world: a zone grows every seed whose field's level on the shared ladder
    is at or below the zone's own level, so the top fixed zone grows them all (the late fields are only rotating spots)."""
    reg = registry or get_registry()
    field_level = reg.areas.location_levels[seed_zone(seed_id, reg.farming) - 1]
    return field_level <= reg.locations["farming"][zone - 1].min_level


def seed_zone(seed_id: str, rules) -> int:
    """The farm zone (1-based) whose own crop this seed is. A seed that opens no field (a drop or trade) counts as zone 1: it plants anywhere."""
    return rules.field_seeds.index(seed_id) + 1 if seed_id in rules.field_seeds else 1


def plot_zone(plot: Plot, rules) -> int:
    """The zone a plot's crop was planted in (old plots, planted before zones, use their seed's own zone)."""
    return plot.zone or seed_zone(plot.crop_id, rules)


def zone_materials(zone: int, registry: Registry) -> list:
    """The byproduct materials a plot planted in this zone rolls (Tend and harvest)."""
    tables = registry.farming.zone_materials
    return [registry.item(i) for i in tables[min(max(zone, 1), len(tables)) - 1]]


async def open_zones(user: User, registry: Registry | None = None) -> list[int]:
    """The farm zones you can work right now (zone N is field N): the fields in the area you are in that your level opens.
    Empty in an area with no farming."""
    return [loc.n for loc in await areas.open_location_list(user, "farming", registry)]


async def current_zone(user: User, registry: Registry | None = None) -> int:
    """The zone you are working: your chosen one if it is open here, else the best one open here. 0 = no farming here."""
    zones = await open_zones(user, registry)
    chosen = (await user.skill("farming")).zone
    return chosen if chosen in zones else max(zones, default=0)


async def set_zone(user: User, zone: int, registry: Registry | None = None) -> None:
    if zone not in await open_zones(user, registry):
        raise FarmingError("That zone isn't open to you yet.")
    await user.update_skill("farming", lambda m: setattr(m, "zone", zone))


async def starter_gift(user: User, registry: Registry | None = None) -> dict[str, int]:
    """The free seeds every farmer gets the first time they open their farm (once). Returns what was given."""
    reg = registry or get_registry()
    outcome: dict = {}

    def claim(m: Farming) -> None:
        if not m.starter_given:
            m.starter_given = True
            outcome["given"] = True

    await user.update_skill("farming", claim)
    if not outcome:
        return {}
    for seed_id, quantity in reg.farming.starter_seeds.items():
        await user.add_item(seed_id, quantity)
    return dict(reg.farming.starter_seeds)


@dataclass(frozen=True)
class WaterReport:
    watered: int  # plots that took a watering
    grew: int  # ...and how many of them grew a cycle
    matured: tuple[int, ...]  # plots that are ready now
    cycles: int = 0  # growth cycles the waterings added in all


async def can_stats(user: User, registry: Registry | None = None) -> EffectiveStats:
    stats = await equipped_stats(user, "farming", registry)
    if stats is None:
        raise FarmingError("You need a watering can. Buy a Tin Watering Can in the shop (it's equipped for you).")
    return stats


async def water(user: User, now: float | None = None, registry: Registry | None = None) -> WaterReport:
    """Water ALL your growing plots with your can, once an hour each. A watering adds `power / 5` cycles (the whole part always, the
    fraction as a chance: power 3 = a 60% chance of 1 cycle). Which hour you watered in is kept, so looking again changes nothing."""
    reg, now = registry or get_registry(), now if now is not None else time.time()
    can = await can_stats(user, reg)
    hour = hour_of(now)
    pet = (await pets.bonuses(user, reg)).get("grow_chance", 0.0)
    whole = int(cycles_per_watering(can.power))
    frac = cycles_per_watering(can.power) - whole
    sprinkle = can.stats.get("sprinkle", 0.0)  # (a Sprinkler can: a watered plot sometimes grows a second cycle)
    outcome: dict = {"watered": 0, "grew": 0, "matured": [], "cycles": 0}

    def pour(m: Farming) -> None:
        apply_rain(m, user.id, now, reg, pet)
        for number in range(1, PLOTS + 1):
            plot = plot_of(m, number)
            if not plot.crop_id or plot.can_harvest or plot.watered == hour:
                continue
            plot.watered = hour
            outcome["watered"] += 1
            add = whole + (1 if frac and _waters(user.id, number, hour, frac) else 0)
            if add and sprinkle and _waters(user.id, number, -hour - 1, sprinkle):
                add += 1
            needed = reg.item(plot.crop_id).seed.cycles
            add = min(add, needed - plot.cycle)  # never past ripe: extra cycles would only inflate the byproducts
            if add > 0:
                plot.cycle += add
                outcome["grew"] += 1
                outcome["cycles"] += add
            if plot.cycle >= needed:
                plot.can_harvest = True
                outcome["matured"].append(number)

    await user.update_skill("farming", pour)
    if outcome["watered"]:
        await user.inc_stat("plots_watered", outcome["watered"])  # stats page
    return WaterReport(outcome["watered"], outcome["grew"], tuple(outcome["matured"]), outcome["cycles"])


async def buy_plot(user: User, number: int, registry: Registry | None = None) -> None:
    reg = registry or get_registry()
    rules = reg.farming
    if not rules.free_plots < number <= PLOTS:
        raise FarmingError("That plot can't be bought.")
    farming = await user.skill("farming")
    if is_unlocked(farming, number, rules):
        raise FarmingError("You already own that plot.")
    try:
        await user.remove_item(rules.deed_item, 1)
    except ValueError:
        raise FarmingError(f"You need a {reg.item(rules.deed_item).name} to buy a plot.") from None

    def unlock(m: Farming) -> None:
        plot_of(m, number).unlocked = True

    try:
        await user.update_skill("farming", unlock)
    except Exception:
        await user.add_item(rules.deed_item, 1)  # never swallow the deed
        raise
    await user.inc_stat("deeds_bought")  # stats page


async def plant(
    user: User, number: int, seed_id: str, now: float | None = None, registry: Registry | None = None, rng: random.Random | None = None,
    *, any_zone: bool = False,
) -> None:
    """Sow a seed. `any_zone`: the world's farm on an island with no field of its own still farms (field 1)."""
    reg, now = registry or get_registry(), now if now is not None else time.time()
    seed = reg.find_item(seed_id)
    if seed is None or seed.seed is None:
        raise FarmingError("That isn't a seed.")
    if not 1 <= number <= PLOTS:
        raise FarmingError("There is no such plot.")
    zone = await current_zone(user, reg) or (1 if any_zone else 0)
    if zone == 0:
        raise FarmingError((await areas.next_location_hint(user, "farming", reg)) or "There is no farming here.")
    if not grows_in(seed_id, zone, reg):
        need = reg.areas.location_levels[seed_zone(seed_id, reg.farming) - 1]
        raise FarmingError(f"{seed.name} needs a zone of level {need} or more: you are working zone {zone}.")
    try:
        await user.remove_item(seed_id, 1)
    except ValueError:
        raise FarmingError(f"You don't have any {seed.name}.") from None

    grow = (await pets.bonuses(user, reg)).get("grow_chance", 0.0)
    can = await equipped_stats(user, "farming", reg)
    golden_chance = can.stats.get("golden_chance", 0.0) if can else 0.0  # (Golden Sprout: this planting may grow golden, a triple harvest)
    golden = bool(golden_chance) and (rng or random.Random()).random() < golden_chance

    def sow(m: Farming) -> None:
        apply_rain(m, user.id, now, reg, grow)
        plot = plot_of(m, number)
        if not is_unlocked(m, number, reg.farming):
            raise FarmingError("You don't own that plot yet.")
        if plot.crop_id:
            raise FarmingError("Something is already growing there.")
        plot.crop_id, plot.cycle, plot.can_harvest, plot.since, plot.tended, plot.zone = seed_id, 0, False, hour_of(now), 0, zone
        plot.golden = golden

    try:
        await user.update_skill("farming", sow)
    except Exception:
        await user.add_item(seed_id, 1)  # the seed goes back in your pocket
        raise
    await user.inc_stat("planted")  # quests


@dataclass(frozen=True)
class Harvest:
    plot: int
    crop_id: str
    amount: int
    xp: int
    anomaly: bool
    extras: Counter = field(default_factory=Counter)  # leftovers from the harvest (plant fiber...)
    replanted: bool = False  # Evergreen: the plot is growing the same crop again
    part: ItemInstance | None = None  # a smithing part from this harvest, if any
    accessory: ItemInstance | None = None  # a rare accessory from this harvest, if any
    wild_pet: pets.WildFind | None = None  # a wild pet that turned up in the field
    golden: bool = False  # Golden Sprout: this plot grew golden, so the harvest is tripled


# ---- Tend: byproducts of every growth cycle ---------------------------------------------------------------------------------------
@dataclass(frozen=True)
class TendReport:
    plots: int  # plots that had something to collect
    cycles: int  # growth cycles collected
    found: Counter = field(default_factory=Counter)


def _byproduct_rolls(seed_id: str, rules) -> int:
    """Rolls of the zone's drop table per growth cycle of this crop: its field's number (a seed that opens no field uses the first)."""
    return rules.byproduct_rolls[seed_zone(seed_id, rules) - 1]


def tend_waiting(farm: Farming, rules) -> int:
    """How many growth cycles of byproducts are waiting across all plots (never more than `byproduct_max_cycles` per plot)."""
    return sum(min(rules.byproduct_max_cycles, p.cycle - p.tended) for n in range(1, PLOTS + 1)
               if (p := plot_of(farm, n)).crop_id and is_unlocked(farm, n, rules) and p.cycle > p.tended)


async def tend(user: User, rng: random.Random, now: float | None = None, registry: Registry | None = None) -> TendReport:
    """Collect the byproducts every growing plot made since you last tended: per waiting cycle (up to `byproduct_max_cycles` per plot) the farming drop table is
    rolled `byproduct_rolls` times for that crop's field, a can's drop luck adds more, and later fields can roll starred materials. No xp: that is paid at harvest."""
    reg, now = registry or get_registry(), now if now is not None else time.time()
    rules = reg.farming
    can = await equipped_stats(user, "farming", reg)
    luck = can.stats.get("drop_luck", 0.0) if can else 0.0
    pet = (await pets.bonuses(user, reg)).get("grow_chance", 0.0)
    waiting: list[tuple[str, int, int]] = []  # (seed, cycles, zone) per plot with something to collect

    def collect(m: Farming) -> None:
        apply_rain(m, user.id, now, reg, pet)
        for number in range(1, PLOTS + 1):
            plot = plot_of(m, number)
            if not plot.crop_id or plot.cycle <= plot.tended:
                continue
            waiting.append((plot.crop_id, min(rules.byproduct_max_cycles, plot.cycle - plot.tended), plot_zone(plot, rules)))
            plot.tended = plot.cycle  # (cycles past the cap are lost: that is the price of not checking in)

    await user.update_skill("farming", collect)
    if not waiting:
        raise FarmingError("Nothing has grown since you last tended.")
    await user.inc_stat("tends")  # stats page
    await user.inc_stat("cycles_tended", sum(cycles for _, cycles, _ in waiting))
    found: Counter = Counter()
    for seed_id, cycles, zone in waiting:
        expected = cycles * _byproduct_rolls(seed_id, rules) * (1 + luck)
        rolls = int(expected) + (1 if rng.random() < expected - int(expected) else 0)
        part: Counter = Counter()
        for _ in range(rolls):
            for item in zone_materials(zone, reg):
                if quantity := roll_drop(item, rng):
                    part[item.id] += quantity
        found.update(stars.apply(part, stars.progress(zone, len(rules.field_seeds)), rng, reg))
    for item_id, quantity in found.items():
        await user.add_item(item_id, quantity)
    return TendReport(len(waiting), sum(c for _, c, _ in waiting), found)


def drop_rolls(cycles: int, rules, rng: random.Random, luck: float = 0.0) -> int:
    """How many times a harvest rolls the farming drop table: one per `drop_cycles_per_roll` growth cycles of the crop (a fraction
    is a chance of one more), a can's `drop_luck` makes it more, never over `max_drop_rolls`."""
    expected = cycles / rules.drop_cycles_per_roll * (1 + luck)
    whole = int(expected)
    return min(rules.max_drop_rolls, whole + (1 if rng.random() < expected - whole else 0))


def harvest_extras(rng: random.Random, registry: Registry, cycles: int = 4, luck: float = 0.0, zone: int = 1, rare_luck: float = 0.0, amount: float = 0.0) -> Counter:
    """Materials that come along with a harvest (the planted zone's own table): longer crops roll more."""
    found: Counter = Counter()
    materials = zone_materials(zone, registry) + [i for i in registry.items_for_skill("farming") if i.category == "pet_food" and i.drop]
    for _ in range(drop_rolls(cycles, registry.farming, rng, luck)):
        for item in materials:
            quantity = roll_drop(item, rng)
            if not quantity and rare_luck and item.rarity >= pets.RARE_FROM and rng.random() < rare_luck:  # Lucky Charm: a missed rare gets a free second roll
                quantity = roll_drop(item, rng)
            if quantity:
                found[item.id] += scale_amount(rng, quantity, amount)  # Bountiful: bigger drops
    return found


async def harvest(
    user: User, number: int, rng: random.Random, now: float | None = None, registry: Registry | None = None
) -> Harvest:
    reg, now = registry or get_registry(), now if now is not None else time.time()
    rules = reg.farming
    taken: dict = {}
    party_bonus = await xp_multiplier(user.id, reg, "farming")
    pet = await pets.bonuses(user, reg)
    can = await equipped_stats(user, "farming", reg)  # (a can with better stats gives bigger harvests and more drops; no can: no bonus)
    crop_yield = can.stats.get("crop_yield", 0.0) if can else 0.0
    extra_harvest = pet.get("extra_harvest", 0.0)  # (a Bee: each harvested plot has this chance of a whole second harvest of the same crop, free)
    transmute = can.stats.get("transmute", 0.0) if can else 0.0  # (an Alchemist can: some harvests come up double)
    evergreen = can.stats.get("evergreen", 0.0) if can else 0.0  # (Mastery: a harvest sometimes replants itself, free)
    heirloom = can.stats.get("heirloom", 0.0) if can else 0.0  # (Mastery: some harvests come up 60% bigger)

    def pick(m: Farming) -> None:
        apply_rain(m, user.id, now, reg, pet.get("grow_chance", 0.0))
        plot = plot_of(m, number)
        if not (plot.crop_id and plot.can_harvest):
            raise FarmingError("Nothing is ready to harvest on that plot.")
        crop = reg.item(reg.item(plot.crop_id).seed.grows_into)
        amount = max(1, round(rng.randint(crop.crop.min_harvest, crop.crop.max_harvest) * (1 + crop_yield) * (2 if rng.random() < transmute else 1) * (1.6 if heirloom and rng.random() < heirloom else 1)))
        if plot.golden:  # Golden Sprout: triple harvest
            amount *= 3
        if extra_harvest and rng.random() < extra_harvest:
            amount += max(1, round(rng.randint(crop.crop.min_harvest, crop.crop.max_harvest) * (1 + crop_yield)))
        taken.update(seed=plot.crop_id, zone=plot_zone(plot, rules), crop=crop.id, amount=amount,
                     xp=round(reg.item(plot.crop_id).seed.cycles * rules.xp_per_cycle * party_bonus), golden=plot.golden)
        replant = bool(evergreen) and rng.random() < evergreen
        taken["replanted"] = replant
        if replant:  # Evergreen: the same crop is growing again, no seed spent
            plot.cycle, plot.can_harvest, plot.since, plot.tended = 0, False, hour_of(now), 0
        else:
            plot.crop_id, plot.cycle, plot.can_harvest, plot.tended, plot.zone = None, 0, False, 0, 0  # the plot is empty from this moment: once only
        plot.golden = False  # (a golden planting pays once; the next one is rolled fresh)
        m.xp += taken["xp"]
        m.stats.crops_grown += taken["amount"]

    await user.update_skill("farming", pick)
    try:
        await user.add_item(taken["crop"], taken["amount"])
    except Exception:
        def restore(m: Farming) -> None:
            plot = plot_of(m, number)
            plot.crop_id, plot.can_harvest, plot.zone, plot.golden = taken["seed"], True, taken["zone"], taken["golden"]

        await user.update_skill("farming", restore)  # the crop never arrived: the plot is still ripe
        raise
    await user.inc_stat(f"harvested:{taken['crop']}", taken["amount"])  # stats page: harvests by crop
    extras = harvest_extras(rng, reg, reg.item(taken["seed"]).seed.cycles, can.stats.get("drop_luck", 0.0) if can else 0.0, taken["zone"],
                            can.stats.get("rare_luck", 0.0) if can else 0.0, can.stats.get("drop_amount", 0.0) if can else 0.0)
    extras = stars.apply(extras, stars.progress(taken["zone"], len(reg.farming.field_seeds)), rng, reg)  # starred materials: the further the field, the better the star
    part = await smithing.maybe_drop_part(user, rng, reg)  # one part roll per harvest
    for item_id, n in smithing.roll_extras(rng, reg).items():  # element spirits (any skill drops any)
        extras[item_id] = extras.get(item_id, 0) + n
    accessory = await accessories.maybe_drop_accessory(user, "farming", rng, reg)  # one accessory roll per harvest
    extras.update(await quests.roll_finds(user, "farming", rng, reg))  # a quest item an open quest of this area is waiting for
    wild_pet = await pets.maybe_find_wild(user, "farming", taken["zone"], rng, reg)  # one wild pet roll per harvest
    anomaly = rng.randint(1, rules.anomaly_odds) == 1
    if crop_scroll := reg.item(taken["crop"]).crop.scroll:  # a rare scroll only this crop drops: 1 in its odds harvests
        if rng.randint(1, crop_scroll.odds) == 1:
            extras[crop_scroll.item] += 1
    if anomaly and rules.anomaly_scroll and rng.randint(1, rules.anomaly_scroll.odds) == 1:  # Golden Sprout: only anomaly harvests
        extras[rules.anomaly_scroll.item] += 1
    if can and rng.random() < can.stats.get("seed_back", 0.0):  # a good can lets a plant go to seed: the seed comes back
        extras[taken["seed"]] += 1
    for item_id, quantity in extras.items():
        await user.add_item(item_id, quantity)
    if anomaly:
        await user.refresh_cooldowns(Cooldowns.WORK, Cooldowns.DAILY)
        await user.inc_stat("anomalies")  # stats page
    return Harvest(number, taken["crop"], taken["amount"], taken["xp"], anomaly, extras, taken.get("replanted", False), part=part, accessory=accessory, golden=taken["golden"], wild_pet=wild_pet)


async def harvest_all(
    user: User, rng: random.Random, now: float | None = None, registry: Registry | None = None
) -> list[Harvest]:
    farming, _ = await sync(user, now, registry)
    return [await harvest(user, v.number, rng, now, registry) for v in plot_views(farming, registry or get_registry()) if v.ready]


# ---- the Farmer's Market -----------------------------------------------------------------------------
async def _require_market(user: User, now: float, reg: Registry) -> None:
    await areas.require(user, "farmers_market", reg, FarmingError)
    if not market_window(now, reg)[0]:
        raise FarmingError("The Farmer's Market is closed. It opens twice a day for a couple of hours.")


def market_price(item_id: str, quantity: int, registry: Registry) -> int:
    return int(registry.item(item_id).sell_price * quantity * (1 + registry.farming.market.price_bonus))


async def shop_haggle(user: User, item, reg: Registry) -> float:
    from cococap.services import shop  # (shop imports equipment, which this module also uses: import late to stay clear of a cycle)

    return await shop.haggle(user, item, reg)


async def sell_crops(user: User, now: float | None = None, registry: Registry | None = None) -> tuple[int, Counter[str]]:
    """Sell every crop you carry at the market price. Returns (bits earned, what was sold)."""
    reg, now = registry or get_registry(), now if now is not None else time.time()
    await _require_market(user, now, reg)
    sold: Counter[str] = Counter()
    earned = 0
    for item_id, quantity in (await user.items()).items():
        item = reg.find_item(item_id)
        if item is None or item.category != "crop" or not item.sellable or quantity < 1:
            continue
        try:
            await user.remove_item(item_id, quantity)
        except ValueError:
            continue  # sold or used elsewhere in the meantime
        pay = round(market_price(item_id, quantity, reg) * (1 + await shop_haggle(user, item, reg)))
        try:
            await user.add_bits(pay)
        except Exception:
            await user.add_item(item_id, quantity)
            raise
        sold[item_id] += quantity
        earned += pay
    if not sold:
        raise FarmingError("You have no crops to sell.")
    await user.inc_stat("items_sold", sum(sold.values()))
    await user.inc_stat("crop_bits_sold", earned)  # stats page
    return earned, sold


async def deposit_blessings(
    user: User, rng: random.Random, now: float | None = None, registry: Registry | None = None
) -> tuple[int, int]:
    """Deposit every rain god's blessing you have. Each has a chance to become a land deed.
    Returns (blessings deposited, deeds received)."""
    reg, now = registry or get_registry(), now if now is not None else time.time()
    rules = reg.farming
    await _require_market(user, now, reg)
    taken = {"n": 0}

    grow = (await pets.bonuses(user, reg)).get("grow_chance", 0.0)

    def spend(m: Farming) -> None:
        apply_rain(m, user.id, now, reg, grow)
        taken["n"], m.rain_god_blessings = m.rain_god_blessings, 0
        if not taken["n"]:
            raise FarmingError("You have no rain god's blessings to deposit.")

    await user.update_skill("farming", spend)
    deeds = sum(rng.random() < rules.market.deed_chance for _ in range(taken["n"]))
    if deeds:
        try:
            await user.add_item(rules.deed_item, deeds)
        except Exception:
            await user.update_skill("farming", lambda m: setattr(m, "rain_god_blessings", m.rain_god_blessings + taken["n"]))
            raise
    await user.inc_stat("blessings_deposited", taken["n"])  # stats page
    if deeds:
        await user.inc_stat("deeds_from_blessings", deeds)
    return taken["n"], deeds
