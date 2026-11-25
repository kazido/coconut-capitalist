"""Mining rules: the mine itself, wyrmholes, the scarab, the reactor and the magnet meter.

Two kinds of code live here:

* **Pure state machines** (`MineSession`, `WyrmholeSession`, `ScarabChallenge`): they hold the state
  of one run and advance it with plain method calls. No Discord, no database. A Discord button just
  calls one method and redraws.
* **Async operations** (`start_mine`, `dig_row`, `claim_lodes`, ...): load the player's data, apply
  the rules, persist through `User`. These are the only parts that touch the database.

All randomness comes from an injected ``random.Random``.
"""

import logging
import random
import time
from collections import Counter
from dataclasses import dataclass, field, replace

from cococap.errors import GameRuleError, NoToolError
from cococap.models.skills.mining import Mining
from cococap.models.instance import ItemInstance
from cococap.registry import Registry, get_registry
from cococap.registry.loader import BOMB_ITEM
from cococap.registry.models import MiningRules, MineSite, MineType, Milestone, RiskLabel
from cococap.services.equipment import equipped_stats
from cococap.services.loot import roll_table, skewed_roll
from cococap.services import accessories, areas, pets, quests, scrolls, smithing, stars
from cococap.services.party import xp_multiplier
from cococap.user import User

log = logging.getLogger(__name__)

Cell = tuple[str, int] | None  # (item_id, quantity), or None for an empty node


class MiningError(GameRuleError):
    """A rule was broken; the message is safe to show the player."""


# ---- small pure helpers -----------------------------------------------------------------------
def columns_dug(reactor_level: int, rules: MiningRules) -> int:
    """How many columns one press of the pickaxe digs: 1, +1 every N reactor levels, max all."""
    return min(rules.columns, 1 + (reactor_level - 1) // rules.reactor.prestige_per_extra_column)


def reactor_unlocks(level: int, rules: MiningRules) -> list[str]:
    """What reaching reactor `level` unlocks (an extra column, an extra brace), in plain words. Empty if nothing discrete.
    (Every level also adds auto-miner lodes and slows pressure a bit; those are steady, not unlocks.)"""
    d = rules.descent
    found = []
    if level > 1 and columns_dug(level, rules) > columns_dug(level - 1, rules):
        found.append("+1 column dug per swing")
    if level > 1 and (level - 1) // d.braces_per_reactor_levels > (level - 2) // d.braces_per_reactor_levels:
        found.append("+1 brace")
    return found


def gems_placed(mining: Mining) -> int:
    reactor = mining.reactor
    return sum(1 for core in (reactor.core_1, reactor.core_2, reactor.core_3, reactor.core_4) if core.gem_id)


def prestige_unlocked(mining: Mining, rules: MiningRules) -> bool:
    """All four slots hold their four different gems."""
    reactor = mining.reactor
    placed = {c.gem_id for c in (reactor.core_1, reactor.core_2, reactor.core_3, reactor.core_4)}
    return placed == set(rules.reactor.core_gems)


def wyrmhole_odds(placed_gems: int, rules: MiningRules) -> int:
    w = rules.wyrmhole
    return max(w.min_odds, w.odds - w.gem_bonus * placed_gems)


def pending_lodes(mining: Mining, rules: MiningRules, now: float, speed: float = 0.0, extra_hours: float = 0.0) -> int:
    """Auto-mined lodes waiting in the reactor: `level` lodes per interval (`speed` more with the Reactor Engineer's Overclock), capped at the stockpile hours
    (`extra_hours` more with Deep Reserve)."""
    last = mining.reactor.last_auto_mine
    if last <= 0:
        return 0
    intervals = int((now - last) // rules.reactor.automine_seconds)
    cap = int((rules.reactor.automine_cap_hours + extra_hours) * 3600 // rules.reactor.automine_seconds)
    return round(min(intervals, cap) * mining.reactor.level * (1 + speed))


# Who is in a mine right now (user id -> (the run, when it began)): the magnet can't be fed while you are down there. A run that is over, settled or very old does not count.
_LIVE_RUNS: dict[int, tuple["MineRun", float]] = {}
LIVE_RUN_SECONDS = 900


def live_run(user_id: int) -> "MineRun | None":
    """The player's mine in progress (started from Discord or the app), or None. The app's API uses this to pick a run back up."""
    return _LIVE_RUNS[user_id][0] if in_a_mine(user_id) else None


def in_a_mine(user_id: int, now: float | None = None) -> bool:
    entry = _LIVE_RUNS.get(user_id)
    if entry is None:
        return False
    run, began = entry
    if run.settled or run.finished or (now if now is not None else time.time()) - began > LIVE_RUN_SECONDS:
        _LIVE_RUNS.pop(user_id, None)
        return False
    return True


# ---- the descent ------------------------------------------------------------------------------
@dataclass
class DigResult:
    found: Counter[str]
    collapsed: bool = False
    wyrmhole: bool = False
    bombed: bool = False
    lost: Counter[str] = field(default_factory=Counter)  # what a collapse took from the haul
    vented: int = 0  # cooling vents dug (each bled pressure)
    caches: int = 0  # supply caches dug (each gave braces)
    vault: Counter[str] = field(default_factory=Counter)  # what the vault gave, if this dig reached the floor
    auto_bombed: bool = False  # the Warden's Auto-Bomb went off on this row
    multi: tuple[int, ...] = ()  # extra columns the Prospector's Multi-Mine dug beside yours
    second_wind: bool = False  # Second Wind held a collapse: the run waits for Brace! (or the next dig lets it happen)
    echo: tuple[int, ...] = ()  # the column Echo Strike cracked beside a dug one (its loot is in `found`, its pressure is not charged)
    milestone: Milestone | None = None  # the landmark row this dig finished, if any (already applied)
    milestone_haul: Counter[str] = field(default_factory=Counter)  # the ore it gave
    lifeline: bool = False  # the Lifeline capstone held the tunnel on this dig (a collapse would have ended the mine)
    lifeline_lost: Counter[str] = field(default_factory=Counter)  # what saving you cost
    chain: int = 0  # the strike chain after this dig
    crit: bool = False  # a chain crit paid extra


@dataclass
class DugRow:
    depth: int
    cells: list[Cell]  # one per column
    dug: tuple[int, ...]  # which columns were dug
    kinds: list[str] = field(default_factory=list)  # the row's signs as it looked from above


def roll_mine_type(rules: MiningRules, rng: random.Random) -> MineType:
    """Pick the kind of mine you are about to enter, by weight (Standard is by far the commonest)."""
    return rng.choices(rules.mine_types, weights=[t.weight for t in rules.mine_types])[0]


# What a cell looks like from above. "ore" is a plain cell: it shows its ore (or that it is empty).
SIGNS = ("ore", "rich", "vent", "cache", "hole")


class MineRun:
    """One trip down the mine, as a pure state machine.

    The shaft has ``descent.floor`` rows. Each ``dig`` mines the cells under the cursors and descends one
    row. Cells are hidden: only **rich** lodes (a mystery that rolls the next tier's table) and **wyrmholes** show
    from above. Underneath, a cell may be ore, nothing, a **vent** (no loot, cools the tunnel) or a **cache** (+braces).
    Richer ore is harder, so digging it adds more **pressure**; pressure sets the collapse chance, which
    is always shown. ``brace`` lowers pressure, ``bomb`` clears a whole row, ``leave`` banks and ends.
    Digging the last row opens the vault.

    Nothing here touches the database: ``settle_run`` banks the result.
    """

    def __init__(
        self,
        rules: MiningRules,
        registry: Registry,
        rng: random.Random,
        *,
        cursors: list[int],
        growth_factor: float = 1.0,
        yield_factor: float = 1.0,
        braces: int = 1,
        bombs: int = 0,
        magnet: bool = False,
        magnet_points: float | None = None,
        magnet_drain: float = 0.0,
        geode_gems: list[str] | None = None,
        lifeline_ready: bool = True,
        wyrmhole_odds_value: int | None = None,
        rich_bonus: float = 0.0,
        vault_gem_bonus: float = 0.0,
        auto_bomb_every: int = 0,
        multi_mine: float = 0.0,
        lifeline: int = 0,
        gold_rush: int = 0,
        geode: float = 0.0,
        rare_reroll: float = 0.0,
        mine_type: MineType | None = None,
        wyrmhole_bonus: float = 0.0,
        site: MineSite | None = None,
        echo_strike: float = 0.0,
        second_wind: bool = False,
        prospectors_ping: bool = False,
    ):
        self.rules, self.registry, self.rng = rules, registry, rng
        self.site = site or rules.mines[0]  # which named mine this is (its ore tables, yield and hardness)
        self.tables = rules.tables_of(self.site)
        self.mine_type = mine_type or rules.mine_type("standard")  # the kind of mine (effects: ore boost, yield, rich lodes; pressure and xp are applied by start/settle)
        self.cursors = list(cursors)
        self.growth_factor, self.yield_factor = growth_factor, yield_factor
        self.braces, self.bombs, self.magnet = braces, bombs, magnet
        # The magnet is a fuel meter: `magnet_points` is what it holds (None: no limit, as in a plain test run) and each marked row costs `magnet_drain` of it.
        self.magnet_points, self.magnet_drain, self.magnet_used = magnet_points, magnet_drain, 0.0
        self.geode_gems = geode_gems or list(rules.reactor.core_gems)  # the gems a geode can hold (the ones you have not placed in the reactor yet, while any are missing)
        self.lifeline_ready, self.lifeline_fired = lifeline_ready, False
        self.rich_bonus, self.vault_gem_bonus = rich_bonus + self.mine_type.rich_chance_add, vault_gem_bonus  # Mastery: more rich lodes, more vault gems
        self.auto_bomb_every, self.multi_mine = auto_bomb_every, multi_mine  # pickaxe abilities (0: none)
        self.echo_strike = echo_strike  # pickaxe enchant: the chance a dig also cracks the tile beside it (0: none)
        # Second Wind (once per mine): a collapse is held until Brace! (saves it, no brace charge) or the next dig, which lets it happen.
        self.second_wind_armed, self.second_wind_held, self.second_wind_used = second_wind, False, False
        self.ping_armed, self.ping_used = prospectors_ping, False  # Prospector's Ping (once per mine): reveals tiles ahead
        self.pinged: set[tuple[int, int]] = set()  # (row, column) tiles a ping revealed
        self.reached_top = False  # got to the top pressure label at some point (Second Wind's source needs it)
        self.lifeline, self.gold_rush, self.geode = lifeline, gold_rush, geode  # Mastery capstones (0: none): a second chance from a collapse, every Nth cell pays triple, geodes with gems
        self.rare_reroll = rare_reroll  # a Fox: a cell that rolled nothing rare has this chance of one free second roll
        self.cells_mined = 0
        self.chain = 0  # consecutive good/perfect strikes inside the chain window (the server owns it; the client only sends quality)
        self.last_strike_at = 0.0
        self.clock = time.monotonic  # (tests swap it)
        self.auto_counter = 0  # rows dug since the last Auto-Bomb
        self.bombs_used = 0
        self.vents_dug = self.braces_used = self.magnet_rows = 0  # for the Mining stats page (settle_run banks them)
        self.xp_awarded = 0
        self.last_risk = self.last_pressure = 0.0
        self.wyrmhole_odds = max(1, round((wyrmhole_odds_value or rules.wyrmhole.odds) / self.mine_type.wyrmhole_mult / (1 + wyrmhole_bonus)))  # Wyrm Tunnels and Mastery: wyrmholes are likelier
        self.depth = 0  # rows dug so far == the index of the row you're about to dig
        self.danger = 0.0  # pressure, 0-100
        self.haul: Counter[str] = Counter()
        self.lodes = 0  # cells dug
        self.outcome: str | None = None  # "left" | "collapse" | "wyrmhole" | "floor"
        self.settled = False
        self.history: list[DugRow] = []
        self.safe: Counter[str] = Counter()  # what the last checkpoint made safe from a collapse
        self.passed = None  # the landmark the last dig finished
        self.passed_haul: Counter[str] = Counter()
        self._rows: dict[int, list[Cell]] = {}
        self._holes: dict[int, set[int]] = {}
        self._kinds: dict[int, list[str]] = {}
        self.aim()  # (a magnet with fuel puts the cursors on the richest column from the first row)

    @property
    def floor(self) -> int:
        return self.rules.descent.floor

    # ---- the rows ahead -------------------------------------------------------------------------
    def tier(self, depth: int) -> int:
        return min(depth // self.rules.descent.rows_per_tier, len(self.tables) - 1)

    def _quantity_factor(self, depth: int) -> float:
        return self.yield_factor * self.mine_type.yield_mult * self.site.yield_mult * (1 + self.rules.descent.depth_bonus_per_row * depth)

    def _quantity(self, item_id: str, base: float, depth: int) -> int:
        """How many of an item a cell holds: the roll, the pickaxe and mine type, depth, and a mine type's bonus on that very ore."""
        quantity = base * self._quantity_factor(depth)
        if item_id not in self.mine_type.ore_yield:
            return max(1, round(quantity))
        quantity *= self.mine_type.ore_yield[item_id]  # (rounded at random, so a bonus on a small number of ore still pays: 1.4 is 1 or 2, never always 1)
        whole = int(quantity)
        return max(1, whole + (self.rng.random() < quantity - whole))

    def _roll(self, table: list[str]) -> tuple[str, int] | None:
        """Roll a depth table (rarest first). An ore-focused mine multiplies that ore's drop chance; every other ore stays possible."""
        boost = self.mine_type.ore_boost
        if not boost:
            return roll_table(table, self.registry, self.rng)
        for item_id in table:
            item = self.registry.item(item_id)
            if item_id not in boost:
                if self.rng.randint(1, item.drop.rate) == 1:
                    return item_id, skewed_roll(self.rng, item.drop.min, item.drop.max)
            elif self.rng.random() < min(1.0, boost[item_id] / item.drop.rate):
                return item_id, skewed_roll(self.rng, item.drop.min, item.drop.max)
        return None

    def row(self, depth: int) -> list[Cell]:
        """The cells of row `depth` (rolled the first time they're needed, then fixed)."""
        if depth not in self._rows:
            table = self.tables[self.tier(depth)]
            cells: list[Cell] = []
            for _ in range(self.rules.columns):
                rolled = self._roll(table)
                if self.rare_reroll and (not rolled or self.registry.item(rolled[0]).rarity < pets.RARE_FROM) and self.rng.random() < self.rare_reroll:
                    again = self._roll(table)
                    rolled = again if again and self.registry.item(again[0]).rarity >= pets.RARE_FROM else rolled
                cells.append((rolled[0], self._quantity(rolled[0], rolled[1], depth)) if rolled else None)
            self._rows[depth] = cells
            self._holes[depth] = {
                col
                for col in range(self.rules.columns)
                if depth >= self.rules.wyrmhole.min_depth and self.rng.randint(1, self.wyrmhole_odds) == 1 and (self.rules.wyrmhole.max_depth is None or depth <= self.rules.wyrmhole.max_depth)  # (always rolled, so the dice do not shift)
            }
            self._kinds[depth] = self._roll_kinds(depth)
        return self._rows[depth]

    def _rich_cell(self, depth: int) -> Cell:
        """A rich lode: the next tier's table, and more of it. Never empty."""
        d = self.rules.descent
        table = self.tables[min(self.tier(depth) + 1, len(self.tables) - 1)]
        for _ in range(12):
            rolled = self._roll(table)
            if rolled:
                break
        else:  # (astronomically rare) fall back to the commonest item of the tier
            item = self.registry.item(table[-1])
            rolled = (item.id, item.drop.min if item.drop else 1)
        return rolled[0], self._quantity(rolled[0], rolled[1] * d.rich_multiplier, depth)

    def _roll_kinds(self, depth: int) -> list[str]:
        d = self.rules.descent
        cells, kinds = self._rows[depth], []
        for col in range(self.rules.columns):
            kind = "ore"
            if col not in self._holes[depth]:
                if depth >= 1 and self.rng.random() < d.vent_chance:
                    kind, cells[col] = "vent", None
                elif depth >= d.cache_min_depth and self.rng.random() < d.cache_chance:
                    kind, cells[col] = "cache", None
                elif self.rng.random() < d.rich_chance + self.rich_bonus:
                    kind, cells[col] = "rich", self._rich_cell(depth)
            kinds.append(kind)
        return kinds

    def signs(self, depth: int) -> list[str]:
        """What each cell of row `depth` is from above: ore, rich, vent, cache or hole."""
        self.row(depth)
        return ["hole" if col in self._holes[depth] else self._kinds[depth][col] for col in range(self.rules.columns)]

    def feel(self, depth: int) -> list[str]:
        """What each cell of row `depth` feels like from above: soft, firm or hard rock (how much pressure it will cost, and so what kind of ore is
        likely in it), a highlighted rich lode, or a wyrmhole. This is what you choose a column by."""
        d = self.rules.descent
        feels = []
        for col, sign in enumerate(self.signs(depth)):
            if sign in ("rich", "hole"):
                feels.append(sign)
                continue
            hardness = self.hardness(self._rows[depth][col])
            feels.append("soft" if hardness < d.soft_below else "hard" if hardness >= d.hard_from else "firm")
        return feels

    def wyrmholes_ahead(self) -> set[int]:
        self.row(self.depth)
        return self._holes[self.depth]

    @property
    def magnet_active(self) -> bool:
        """Is the magnet marking this row? It needs to be on and to hold enough meter for one more row."""
        if not self.magnet:
            return False
        return self.magnet_points is None or self.magnet_points - self.magnet_used >= self.magnet_drain

    @property
    def magnet_rows_left(self) -> int | None:
        """How many more rows the magnet can mark (None: it is off, or has no limit)."""
        if not self.magnet or self.magnet_points is None or self.magnet_drain <= 0:
            return None
        return int((self.magnet_points - self.magnet_used) // self.magnet_drain)

    def _worth(self) -> list[int]:
        cells, holes = self.row(self.depth), self._holes[self.depth]
        return [0 if (col in holes or not cell) else self.registry.item(cell[0]).sell_price * cell[1] for col, cell in enumerate(cells)]

    def best_columns(self) -> frozenset[int]:
        """With a magnet that has fuel left: the column(s) of the next row worth the most."""
        if not self.magnet_active:
            return frozenset()
        worth = self._worth()
        top = max(worth)
        return frozenset(i for i, w in enumerate(worth) if top > 0 and w == top)

    def vent_columns(self) -> frozenset[int]:
        """With a magnet that has fuel left: the columns of the next row that hide a vent (the magnet marks them so you can steer to one yourself)."""
        if not self.magnet_active:
            return frozenset()
        return frozenset(col for col, sign in enumerate(self.signs(self.depth)) if sign == "vent")

    def aim(self) -> None:
        """Auto-aim: while the magnet has fuel, slide the cursors (keeping their spacing) to cover the most ore in the next row. It is value only: it never
        picks a vent or a brace (the player steers to those), and the arrow buttons still let the player move off it. Ties keep the cursors closest to where they are."""
        if self.finished or not self.magnet_active:
            return
        worth = self._worth()
        if max(worth) <= 0:
            return
        columns = self.rules.columns
        shifts = sorted(range(columns), key=lambda s: min(s, columns - s))
        best = max(shifts, key=lambda s: (sum(worth[(c + s) % columns] for c in self.cursors), -min(s, columns - s)))
        self.cursors = [(c + best) % columns for c in self.cursors]

    # ---- pressure and risk ----------------------------------------------------------------------
    def hardness(self, cell: Cell) -> float:
        d = self.rules.descent
        return d.empty_hardness if cell is None else d.hardness.get(cell[0], d.default_hardness)

    @property
    def risk(self) -> float:
        """The chance that the next dig collapses the mine: a smooth curve of the pressure."""
        d = self.rules.descent
        excess = max(0.0, self.danger - d.safe_pressure) / (100 - d.safe_pressure)
        return d.max_risk * excess**d.risk_exponent

    @property
    def warning(self) -> RiskLabel:
        current = self.rules.descent.warnings[0]
        for label in self.rules.descent.warnings:
            if self.risk >= label.from_risk:
                current = label
        return current

    # ---- actions ----------------------------------------------------------------------------------
    @property
    def finished(self) -> bool:
        return self.outcome is not None

    def _require_live(self) -> None:
        if self.finished:
            raise MiningError("This mine is finished.")

    def move(self, step: int) -> None:
        """Slide every cursor left (-1) or right (+1), wrapping around the edges."""
        self.cursors = [(c + step) % self.rules.columns for c in self.cursors]

    def _mine(self, columns: list[int]) -> tuple[Counter[str], int, int, float]:
        """Dig `columns` of the current row. Returns (found, vents, caches, hardness)."""
        d = self.rules.descent
        cells, kinds = self.row(self.depth), self._kinds[self.depth]
        found: Counter[str] = Counter()
        vents = caches = 0
        hardness = 0.0
        for col in columns:
            if kinds[col] == "vent":
                vents += 1
            elif kinds[col] == "cache":
                caches += 1
                self.braces += d.cache_braces
            self.cells_mined += 1
            if cells[col]:
                quantity = cells[col][1] * (3 if self.gold_rush and self.cells_mined % self.gold_rush == 0 else 1)  # Gold Rush: every Nth cell pays triple
                found[cells[col][0]] += quantity
            if scroll := scrolls.roll("mining", self.rng, self.registry):  # a rare scroll: one chance per cell dug
                found[scroll] += 1
            if self.geode and self.rng.random() < self.geode:  # Geode Cracker: a geode with a reactor gem inside
                found[self.rng.choice(self.geode_gems)] += 1
            hardness += self.hardness(cells[col]) * self.site.hardness_mult  # (the soft/firm/hard hint stays the same: it is the ore's own rock)
        self.haul.update(found)
        self.vents_dug += vents
        self.lodes += len(columns)
        self.history.append(DugRow(self.depth, list(cells), tuple(columns), self.signs(self.depth)))
        return found, vents, caches, hardness

    def _vault_ore(self) -> dict[str, int]:
        """The vault's ore, with an ore-focused mine's bonus on its own ore (a Copper Seam's vault holds more copper too)."""
        return {ore: round(q * self.mine_type.ore_yield.get(ore, 1.0)) for ore, q in self.rules.descent.vault_ore.items()}

    def _descend(self, pressure: float, vents: int) -> Counter[str]:
        """Apply the pressure change, move down a row and, at the bottom, open the vault."""
        d = self.rules.descent
        gain = pressure * self.growth_factor
        self.danger = min(100.0, max(0.0, self.danger + gain - vents * d.vent_relief))
        self.depth += 1
        self.passed = next((m for m in d.milestones if m.row == self.depth), None)  # (the row you just finished, if it is a landmark)
        self.passed_haul = Counter()
        if self.passed is not None:
            self.danger = max(0.0, self.danger - self.passed.relief)
            self.braces += self.passed.braces
            if self.passed.vault_share:  # (a checkpoint with no taste of the vault gives no ore at all)
                self.passed_haul = Counter({ore: max(1, round(q * self.passed.vault_share)) for ore, q in self._vault_ore().items()})
            self.haul.update(self.passed_haul)
            self.safe = Counter(self.haul)  # a checkpoint: everything you hold is kept from here on
        if self.warning.name == d.warnings[-1].name:
            self.reached_top = True  # Second Wind's scroll only drops from runs that got this high
        if self.depth < d.floor:
            self.aim()
            return Counter()
        self.outcome = "floor"
        vault: Counter[str] = Counter(self._vault_ore())
        if self.rng.random() < d.vault_gem_chance * (1 + self.vault_gem_bonus):
            vault[self.rng.choice(self.rules.reactor.core_gems)] += 1
        self.haul.update(vault)
        return vault

    @property
    def auto_bomb_in(self) -> int | None:
        """Rows until the Auto-Bomb goes off (this one counts: 1 means the next dig), or None without the ability."""
        return max(1, self.auto_bomb_every - self.auto_counter) if self.auto_bomb_every else None

    def _lose(self, share: float) -> Counter[str]:
        """Take `share` of the haul you have not banked (a checkpoint's ore is safe). Returns what was lost."""
        lost: Counter[str] = Counter()
        for item_id, quantity in list(self.haul.items()):
            safe = min(quantity, self.safe[item_id])
            keep = safe + int((quantity - safe) * (1 - share))
            lost[item_id] = quantity - keep
            if keep:
                self.haul[item_id] = keep
            else:
                del self.haul[item_id]
        return +lost

    def _advance_chain(self, strike: float) -> None:
        """A good or perfect strike inside the window extends the chain (to the cap); a miss, or waiting too long, breaks it."""
        d, now = self.rules.descent, self.clock()
        if strike <= 0:
            self.chain = 0
            return
        if self.chain and now - self.last_strike_at > d.chain_window:
            self.chain = 0
        self.chain = min(d.chain_cap, self.chain + 1)
        self.last_strike_at = now

    def _chain_pay(self, found: Counter[str]) -> bool:
        """The chain's bonus on this dig's ore (more of each, rounded at random, and a crit chance). Returns whether it crit."""
        d = self.rules.descent
        if self.chain < 2:  # one strike alone is no chain
            return False
        links = self.chain - 1
        crit = self.rng.random() < d.chain_crit_per_link * links
        factor = (1 + d.chain_yield_per_link * links) * (d.chain_crit_mult if crit else 1)
        for item in list(found):
            exact = found[item] * factor
            found[item] = int(exact) + (1 if self.rng.random() < exact - int(exact) else 0)
        return crit

    def dig(self, strike: float = 0.0) -> DigResult:
        """Dig the row under the cursors. `strike` is the app's timing quality, 0 (a miss, and every Discord dig) to 1 (perfect): it takes up to
        `descent.strike_shave` off this dig's pressure. It is clamped here, so a client can never send more than a perfect strike."""
        self._require_live()
        d = self.rules.descent
        strike = min(1.0, max(0.0, float(strike)))
        self._advance_chain(strike)
        self.row(self.depth)
        if any(col in self._holes[self.depth] for col in self.cursors):
            self.outcome = "wyrmhole"  # you broke into a wyrmhole: the mine ends and the haul is yours
            return DigResult(Counter(), wyrmhole=True)
        if self.auto_bomb_every and self.auto_counter + 1 >= self.auto_bomb_every:  # the Warden's charge goes off: this row is blown, free
            return self._blow(auto=True)
        if self.magnet_active:  # the magnet marked this row, so it burns some of its meter
            self.magnet_used += self.magnet_drain
            self.magnet_rows += 1
        self.last_risk, self.last_pressure = self.risk, self.danger  # kept for the log when something goes wrong
        saved: Counter[str] | None = None
        held, self.second_wind_held = self.second_wind_held, False  # a dig while Second Wind waits for Brace! lets the collapse happen
        if held or self.rng.random() < self.risk:
            if self.lifeline and self.lifeline_ready and not self.lifeline_fired:
                # Lifeline (Mastery capstone): the reactor holds the tunnel. You lose a little of what you carry, the pressure drops, and the dig goes on.
                self.lifeline_fired = True
                saved = self._lose(d.lifeline_loss)
                self.danger = min(self.danger, d.lifeline_pressure)
            elif self.second_wind_armed and not self.second_wind_used and not held:
                self.second_wind_held = True  # the rock holds for a moment: nothing is dug until the player answers
                return DigResult(Counter(), second_wind=True)
            else:
                self.outcome = "collapse"
                return DigResult(Counter(), collapsed=True, lost=self._lose(d.collapse_loss))
        columns = sorted(set(self.cursors))
        extra: list[int] = []
        if self.multi_mine and self.rng.random() < self.multi_mine:  # the Prospector's Multi-Mine: the pick bites the rock beside you too
            beside = [c for c in {(col + step) % self.rules.columns for col in columns for step in (-1, 1)}
                      if c not in columns and c not in self._holes[self.depth]]
            if beside:
                extra = [self.rng.choice(sorted(beside))]
        echo: list[int] = []
        if self.echo_strike and self.rng.random() < self.echo_strike:  # Echo Strike: the pick cracks the tile beside a dug one too
            taken = set(columns + extra) | self._holes[self.depth]
            beside = [c for c in {(col + step) % self.rules.columns for col in columns for step in (-1, 1)} if c not in taken]
            if beside:
                echo = [self.rng.choice(sorted(beside))]
        found, vents, caches, hardness = self._mine(sorted(columns + extra + echo))
        # the echoed tile pays its loot but adds no pressure: take its hardness back off
        hardness -= sum(self.hardness(self._rows[self.depth][c]) * self.site.hardness_mult for c in echo)
        self.auto_counter += 1
        crit = self._chain_pay(found)
        vault = self._descend((d.creak + hardness) * (1 - d.strike_shave * strike), vents)
        return DigResult(found, chain=self.chain, crit=crit, vented=vents, caches=caches, vault=vault, multi=tuple(extra), echo=tuple(echo), milestone=self.passed,
                         milestone_haul=self.passed_haul, lifeline=saved is not None, lifeline_lost=saved or Counter())

    def bomb(self) -> DigResult:
        """A scarab bomb: blow `bomb_layers` rows down from this one. Every cell is mined except wyrmholes. The blast adds no pressure and has
        no collapse check, so it never adds collapse risk. A wyrmhole in those rows is not blown: the mine ends with the wyrmhole as its outcome,
        even if the blast reached the vault (the rewards are banked and you are offered the wyrmhole)."""
        self._require_live()
        if self.bombs <= 0:
            raise MiningError("You have no bombs left.")
        self.bombs -= 1
        self.bombs_used += 1
        start = self.depth
        found: Counter[str] = Counter()
        vault: Counter[str] = Counter()
        vents = caches = 0
        milestone, milestone_haul = None, Counter()
        hole_seen = False
        for _ in range(self.rules.descent.bomb_layers):
            self.row(self.depth)  # (rolls the row and its wyrmholes first)
            holes = self._holes[self.depth]
            hole_seen = hole_seen or bool(holes)
            columns = [c for c in range(self.rules.columns) if c not in holes]
            row_found, row_vents, row_caches, _ = self._mine(columns)
            found.update(row_found)
            vents += row_vents
            caches += row_caches
            vault.update(self._descend(0.0, 0))  # no pressure: the blast cannot make the next dig riskier
            if self.passed is not None:  # (a landmark passed inside the blast still pays out)
                milestone, milestone_haul = self.passed, self.passed_haul
            if self.finished:  # the floor: the vault opened, so the blast stops there
                break
        self.auto_counter += self.depth - start
        if hole_seen:  # the wyrmhole you blasted past is always taken, even when the blast reached the vault (the vault's ore is already in the haul)
            self.outcome = "wyrmhole"
        return DigResult(found, bombed=True, wyrmhole=self.outcome == "wyrmhole", vented=vents, caches=caches, vault=vault,
                         milestone=milestone, milestone_haul=milestone_haul)

    def _blow(self, auto: bool = False) -> DigResult:
        """The blast itself, for a bomb from your pack or an Auto-Bomb: every cell of the row, one flat pressure hit, no collapse check."""
        d = self.rules.descent
        self.row(self.depth)
        columns = [c for c in range(self.rules.columns) if c not in self._holes[self.depth]]
        found, vents, caches, _ = self._mine(columns)
        self.auto_counter = 0 if auto else self.auto_counter + 1
        vault = self._descend(d.creak + d.bomb_pressure, vents)
        return DigResult(found, bombed=True, auto_bombed=auto, vented=vents, caches=caches, vault=vault, milestone=self.passed, milestone_haul=self.passed_haul)

    def brace(self) -> None:
        """Shore up the tunnel: lower the pressure (uses a brace, skips a dig)."""
        self._require_live()
        if self.second_wind_held:  # Second Wind: Brace! saves the held collapse, and it costs no brace
            self.second_wind_held, self.second_wind_used = False, True
            self.danger = max(0.0, self.danger - self.rules.descent.brace_amount)
            return
        if self.braces <= 0:
            raise MiningError("You're out of braces.")
        self.braces -= 1
        self.braces_used += 1
        self.danger = max(0.0, self.danger - self.rules.descent.brace_amount)

    def ping(self) -> list[tuple[int, int]]:
        """Prospector's Ping (once per mine): reveal the three tiles straight below the first cursor. Returns the tiles it revealed."""
        self._require_live()
        if not self.ping_armed or self.ping_used:
            raise MiningError("You have no ping left.")
        self.ping_used = True
        col = self.cursors[0]
        tiles = [(depth, col) for depth in range(self.depth, min(self.depth + 3, self.rules.descent.floor))]
        self.pinged.update(tiles)
        return tiles

    def leave(self) -> None:
        """Climb out with everything you're carrying."""
        self._require_live()
        self.outcome = "left"

    # ---- the world's caves (services/caves.py): the same run, broken one tile at a time ------------------------------------------
    def vein(self, depth: int) -> Cell:
        """What an ore tile at this depth holds: a roll of the depth's table (the Fox's reroll too), never empty."""
        table = self.tables[self.tier(depth)]
        for _ in range(12):
            rolled = self._roll(table)
            if rolled:
                break
        else:  # (astronomically rare) the commonest ore of the tier
            item = self.registry.item(table[-1])
            rolled = (item.id, item.drop.min if item.drop else 1)
        if self.rare_reroll and self.registry.item(rolled[0]).rarity < pets.RARE_FROM and self.rng.random() < self.rare_reroll:
            again = self._roll(table)
            rolled = again if again and self.registry.item(again[0]).rarity >= pets.RARE_FROM else rolled
        return rolled[0], self._quantity(rolled[0], rolled[1], depth)

    def break_tile(self, cell: Cell, *, pressure_scale: float, risk_scale: float) -> DigResult:
        """Break one cave tile (a rock: `cell` None, or an ore vein). First the roof may come down: the run's risk times `risk_scale`
        (a cave breaks many tiles where the shaft digs one row). Lifeline still holds it once. Then the tile's ore and the per-cell extras
        (a scroll, a geode, Gold Rush), then its pressure: its hardness times `pressure_scale`."""
        self._require_live()
        d = self.rules.descent
        self.last_risk, self.last_pressure = self.risk * risk_scale, self.danger
        if self.rng.random() < self.risk * risk_scale:
            if self.lifeline and self.lifeline_ready and not self.lifeline_fired:
                self.lifeline_fired = True
                saved = self._lose(d.lifeline_loss)
                self.danger = min(self.danger, d.lifeline_pressure)
                return DigResult(Counter(), lifeline=True, lifeline_lost=saved)
            self.outcome = "collapse"
            return DigResult(Counter(), collapsed=True, lost=self._lose(d.collapse_loss))
        found: Counter[str] = Counter()
        self.cells_mined += 1
        if cell:
            self.lodes += 1
            found[cell[0]] += cell[1] * (3 if self.gold_rush and self.cells_mined % self.gold_rush == 0 else 1)
        if scroll := scrolls.roll("mining", self.rng, self.registry):
            found[scroll] += 1
        if self.geode and self.rng.random() < self.geode:
            found[self.rng.choice(self.geode_gems)] += 1
        self.haul.update(found)
        gain = self.hardness(cell) * self.site.hardness_mult * pressure_scale * self.growth_factor
        self.danger = min(100.0, self.danger + gain)
        if self.warning.name == d.warnings[-1].name:
            self.reached_top = True
        return DigResult(found)


@dataclass(frozen=True)
class RunSummary:
    outcome: str
    haul: Counter
    xp: int
    lodes: int
    depth: int
    part: ItemInstance | None = None  # a smithing part the run dropped, if any (kept out of the stackable haul)
    accessory: ItemInstance | None = None  # a rare accessory the run dropped, if any
    wild_pet: pets.WildFind | None = None  # a wild pet that turned up in the mine


# ---- the wyrmhole -----------------------------------------------------------------------------
@dataclass
class WyrmholeSession:
    """Rows of hidden nodes; on each row you dig exactly one. The big wyrmhole is a single row (one of its nodes hides an implosion gem); a small
    wyrmhole is `small=True`: 3 nodes wide and several rows, one pick per row, and everything you picked (plus `bonus`, on finishing) is banked at the end."""

    rows: list[list[tuple[str, int]]]
    cursor: int
    picks: list[tuple[str, int]] = field(default_factory=list)
    columns_picked: list[int] = field(default_factory=list)  # which node you dug on each finished row
    small: bool = False
    bonus: Counter[str] = field(default_factory=Counter)  # added to the loot when the last row is dug
    banked: bool = False
    xp_per_row: int = 0  # mining xp for each row dug (paid when the hole is banked)
    xp_awarded: int = 0

    @property
    def row(self) -> int:
        """The row you are about to dig (the last one once it is finished)."""
        return min(len(self.picks), len(self.rows) - 1)

    @property
    def nodes(self) -> list[tuple[str, int]]:
        return self.rows[self.row]

    @property
    def width(self) -> int:
        return len(self.rows[0])

    @property
    def revealed(self) -> tuple[str, int] | None:
        return self.picks[-1] if self.picks else None

    def move(self, step: int) -> None:
        self.cursor = (self.cursor + step) % self.width

    def dig(self) -> tuple[str, int]:
        if self.finished:
            raise MiningError("You already dug in this wyrmhole.")
        pick = self.nodes[self.cursor]
        self.picks.append(pick)
        self.columns_picked.append(self.cursor)
        if not self.finished:
            self.cursor = self.width // 2  # the next row starts in the middle again
        return pick

    @property
    def finished(self) -> bool:
        return len(self.picks) >= len(self.rows)

    def loot(self) -> Counter[str]:
        """Everything the picks give so far (the last-row bonus joins in once the last row is dug)."""
        total: Counter[str] = Counter()
        for item_id, quantity in self.picks:
            total[item_id] += quantity
        if self.finished:
            total.update(self.bonus)
        return total


def wyrmhole_gem(rules: MiningRules, owned_core_gems: set[str], rng: random.Random) -> str:
    """The gem hidden in a big wyrmhole's last row: the implosion gem (likelier the more core gems you own), else a core gem you do not own."""
    w = rules.wyrmhole
    missing = [g for g in rules.reactor.core_gems if g not in owned_core_gems]
    if not missing or rng.random() < min(1.0, w.implosion_base + w.implosion_per_gem * len(owned_core_gems)):
        return w.implosion_item
    return rng.choice(missing)


def generate_wyrmhole(rules: MiningRules, rng: random.Random, owned_core_gems: set[str] | frozenset[str] = frozenset()) -> WyrmholeSession:
    """A big wyrmhole: every node pays (no empty ones); only the LAST row hides a gem, in one node."""
    w = rules.wyrmhole
    rows = [[(item, row.pool[item]) for item in (rng.choice(list(row.pool)) for _ in range(w.columns))] for row in w.rows]
    rows[-1][rng.randrange(w.columns)] = (wyrmhole_gem(rules, set(owned_core_gems), rng), 1)
    return WyrmholeSession(rows=rows, cursor=w.columns // 2, xp_per_row=w.xp_per_row)


def generate_mini_wyrmhole(rules: MiningRules, rng: random.Random) -> WyrmholeSession:
    """A small wyrmhole: each row's nodes are drawn from that row's pool. No gems, no empty nodes."""
    mini = rules.mini_wyrmhole
    rows = [[(item, row.pool[item]) for item in (rng.choice(list(row.pool)) for _ in range(mini.columns))] for row in mini.rows]
    return WyrmholeSession(rows=rows, cursor=mini.columns // 2, small=True, bonus=Counter(mini.last_row_bonus), xp_per_row=mini.xp_per_row)


# ---- the scarab -------------------------------------------------------------------------------
@dataclass(frozen=True)
class ScarabChallenge:
    """Unscramble the word within `seconds` to win the scarab's prize."""

    word: str
    scrambled: str
    seconds: int

    def check(self, answer: str) -> bool:
        return answer.strip().lower() == self.word.lower()


def scarab_appears(rules: MiningRules, rng: random.Random) -> bool:
    return rng.randint(1, rules.scarab.chance) == 1


def make_scarab(words: list[str], rules: MiningRules, rng: random.Random) -> ScarabChallenge:
    word = rng.choice(words)
    letters = list(word)
    for _ in range(20):  # re-shuffle until it actually differs from the word
        rng.shuffle(letters)
        if "".join(letters) != word or len(set(word)) == 1:
            break
    return ScarabChallenge(word, "".join(letters), rules.scarab.seconds)


@dataclass(frozen=True)
class ScarabWin:
    """What a solved scroll gave."""

    name: str
    items: Counter[str]
    xp: int


def scarab_reward(registry: Registry, rules: MiningRules, rng: random.Random) -> ScarabWin:
    """Draw the scarab's prize for a solved scroll (by weight): items, mining xp, or both. The xp here is the base amount."""
    prize = rng.choices(rules.scarab.prizes, weights=[p.weight for p in rules.scarab.prizes])[0]
    return ScarabWin(prize.name, Counter(prize.items), prize.xp)


# ---- operations on a player (these persist) ----------------------------------------------------
async def _mining_state(user: User) -> tuple[Mining, int]:
    mining = await user.skill("mining")
    return mining, User.xp_to_level(mining.xp)


async def open_mines(user: User, registry: Registry | None = None) -> list[MineSite]:
    """The named mines you can dig in right now: open by mining level AND by area (areas.open_location_list), first mine first."""
    reg = registry or get_registry()
    ids = {loc.id for loc in await areas.open_location_list(user, "mining", reg)}
    return [s for s in reg.mining.mines if s.id in ids]


async def start_run(user: User, rng: random.Random, registry: Registry | None = None, *, mine_type: MineType | str | None = None,
                    location: str | None = None, any_site: bool = False) -> MineRun:
    """Begin a mine. A full magnet is spent here; the pickaxe, reactor and gems shape the run. The kind of mine is rolled by weight
    (`mine_type` forces one, for tests) and shown on the mine page before you dig. `location` is the named mine (a mining location id) you dig in; it must be open
    to you, and None means the newest one you have opened."""
    reg = registry or get_registry()
    rules = reg.mining
    open_sites = await open_mines(user, reg)
    if location is None and not open_sites and any_site:
        site = rules.mines[0]  # the world's caves: an island with no mine of its own still has a cave (it digs the first mine's rock)
    elif location is None:
        site = open_sites[-1]
    else:
        site = next((s for s in open_sites if s.id == location), None)
        if site is None:
            raise MiningError("You haven't opened that mine yet.")
    kind = rules.mine_type(mine_type) if isinstance(mine_type, str) else mine_type or roll_mine_type(rules, rng)
    d = rules.descent
    tool = await equipped_stats(user, "mining", reg)
    if tool is None:
        raise NoToolError("You need a pickaxe. Coco sells one.", "mining")
    mining, level = await _mining_state(user)
    drain = rules.magnet.drain_per_row * (1 - min(0.9, tool.stats.get("magnet_save", 0.0)))
    magnet = mining.magnet_on and await areas.is_open(user, "magnet", reg) and mining.magnet_meter >= max(1.0, drain)  # (the magnet is a fuel meter: it keeps what it did not use)
    pet = await pets.bonuses(user, reg)
    power = tool.power
    reduction = (d.reactor_reduction + tool.stats.get("reactor_cool", 0.0)) * (mining.reactor.level - 1) + tool.stats.get("danger_reduction", 0) + pet.get("danger_reduction", 0)
    bombs = min(await user.item_quantity(BOMB_ITEM), d.bombs_per_run)
    missing = [g for g, core in zip(rules.reactor.core_gems, (mining.reactor.core_1, mining.reactor.core_2, mining.reactor.core_3, mining.reactor.core_4), strict=True) if not core.gem_id]
    run = MineRun(
        rules,
        reg,
        rng,
        cursors=_start_cursors(columns_dug(mining.reactor.level, rules), rules.columns),
        bombs=bombs,
        growth_factor=(1 - min(d.max_reduction, reduction)) * (1 - min(0.5, pet.get("dig_shave", 0.0))) * kind.pressure_mult,  # (a Mole shaves every dug row's pressure on top; a Quiet Shaft creaks less, after the cap)
        yield_factor=(1 + d.power_yield_bonus * max(0, power - d.power_base)) * (1 + pet.get("ore_yield", 0.0) + tool.stats.get("ore_yield", 0.0) + tool.stats.get("drop_amount", 0.0)),
        braces=d.braces_base + (mining.reactor.level - 1) // d.braces_per_reactor_levels + int(tool.stats.get("braces", 0)),
        magnet=magnet,
        magnet_points=mining.magnet_meter if magnet else None,
        magnet_drain=drain,
        geode_gems=missing or None,
        lifeline_ready=mining.lifeline_wait <= 0,
        wyrmhole_odds_value=wyrmhole_odds(gems_placed(mining), rules),
        rich_bonus=tool.stats.get("rich_chance", 0.0),
        vault_gem_bonus=tool.stats.get("vault_gem", 0.0),
        auto_bomb_every=int(tool.stats.get("auto_bomb", 0)),
        multi_mine=tool.stats.get("multi_mine", 0.0),
        echo_strike=tool.stats.get("echo_strike", 0.0),
        second_wind=bool(tool.stats.get("second_wind", 0)),
        prospectors_ping=bool(tool.stats.get("prospectors_ping", 0)),
        lifeline=int(tool.stats.get("lifeline", 0)),
        gold_rush=int(tool.stats.get("gold_rush", 0)),
        geode=tool.stats.get("geode", 0.0),
        rare_reroll=pet.get("rare_reroll", 0.0) + tool.stats.get("rare_luck", 0.0),  # (Lucky Charm adds to the Fox)
        mine_type=kind,
        wyrmhole_bonus=tool.stats.get("wyrmhole_chance", 0.0),
        site=site,
    )
    _LIVE_RUNS[user.id] = (run, time.time())
    return run


async def use_bomb(user: User, run: MineRun) -> DigResult:
    """Spend one bomb from the inventory (atomically) and blow the row. Refunded if the run refuses."""
    if run.finished or run.bombs <= 0:
        run.bomb()  # raises the right MiningError without touching the inventory
    try:
        await user.remove_item(BOMB_ITEM, 1)
    except ValueError:
        run.bombs = 0
        raise MiningError("You don't have a bomb.") from None
    try:
        return run.bomb()
    except Exception:
        await user.add_item(BOMB_ITEM, 1)
        raise


def _start_cursors(count: int, columns: int) -> list[int]:
    """Cursors start in the middle and fan out."""
    middle_out = sorted(range(columns), key=lambda c: abs(c - columns // 2))
    return middle_out[:count]


async def settle_run(user: User, run: MineRun, registry: Registry | None = None) -> RunSummary:
    """Bank a finished run: items, xp and stats. Idempotent (runs once per run)."""
    rules = (registry or get_registry()).mining
    if not run.finished:
        raise MiningError("The mine isn't finished.")
    if run.settled:
        return RunSummary(run.outcome, Counter(run.haul), run.xp_awarded, run.lodes, run.depth)
    run.settled = True
    xp = round(rules.xp_per_column * run.lodes * await xp_multiplier(user.id, registry, "mining") * run.mine_type.xp_mult)
    run.xp_awarded = xp
    summary = RunSummary(run.outcome, Counter(run.haul), xp, run.lodes, run.depth)
    log.info("mine over: %s at row %d/%d, pressure %.1f, risk on the last dig %.2f%%, %d lodes",
             run.outcome, run.depth, run.floor, run.last_pressure, run.last_risk * 100, run.lodes)
    for item_id, quantity in (await pets.roll_food("mining", run.lodes, run.rng, registry)).items():
        run.haul[item_id] += quantity  # pet food turns up in the rock too
        summary.haul[item_id] += quantity
    # starred ores: the further down the list of mines, the likelier a better star (one roll per ore stack)
    mine_no = next((i for i, s in enumerate(rules.mines, 1) if s.id == run.site.id), 1)
    run.haul = stars.apply(run.haul, stars.progress(mine_no, len(rules.mines)), run.rng, registry)
    part = await smithing.maybe_drop_part(user, run.rng, registry)  # one roll per run banked
    for item_id, n in smithing.roll_extras(run.rng, registry).items():  # element spirits (any skill drops any)
        run.haul[item_id] += n
    accessory = await accessories.maybe_drop_accessory(user, "mining", run.rng, registry)  # one accessory roll per run banked
    run.haul.update(await quests.roll_finds(user, "mining", run.rng, registry))  # a quest item an open quest of this area is waiting for
    if run.mine_type.scroll and run.rng.random() < 1 / run.mine_type.scroll.odds:  # a mine type's own scroll: 1 in `odds` banked runs of it
        run.haul[run.mine_type.scroll.item] += 1
    if run.reached_top and run.outcome != "collapse" and run.rng.random() < 1 / rules.descent.second_wind_odds:  # Second Wind's scroll: runs that got to the top label
        run.haul[rules.descent.second_wind_item] += 1
    wild_pet = await pets.maybe_find_wild(user, "mining", mine_no, run.rng, registry)  # one wild pet roll per run banked
    summary = replace(summary, haul=Counter(run.haul), part=part, accessory=accessory, wild_pet=wild_pet)
    for item_id, quantity in run.haul.items():
        await user.add_item(item_id, quantity)

    def record(m: Mining) -> None:
        m.xp += xp
        m.stats.lodes_mined += run.lodes
        if run.magnet_used:  # the magnet burned fuel: take it off the meter (never below zero), whatever was fed since
            m.magnet_meter = max(0, m.magnet_meter - int(round(run.magnet_used)))
        if run.lifeline_fired:  # the reactor used up its second chance: it needs a few mines to recharge
            m.lifeline_wait = rules.descent.lifeline_runs - 1
        elif m.lifeline_wait > 0:
            m.lifeline_wait -= 1

    await user.update_skill("mining", record)
    await _record_run_stats(user, run, registry or get_registry())
    _LIVE_RUNS.pop(user.id, None)
    return summary


async def _record_run_stats(user: User, run: MineRun, registry: Registry) -> None:
    """Count what this mine did, for the Mining stats page. Called once per run from settle_run, so each counter is written once per run.
    Only nonzero counts are written; a counter with no row reads as 0 (these are new, so nothing older to backfill)."""
    counts: Counter[str] = Counter({"mining_mines_entered": 1})
    if run.outcome == "left":
        counts["mining_safe_exits"] += 1
    if run.outcome == "collapse":
        counts["mining_collapses"] += 1
    if run.depth >= run.floor:  # (a bomb can reach the vault and still end in a wyrmhole)
        counts["mining_vault_floors"] += 1
    if run.outcome == "wyrmhole":
        counts["mining_wyrmholes_found"] += 1
    if run.lifeline_fired:
        counts["mining_lifeline_saves"] += 1
    counts["mining_vents_dug"] += run.vents_dug
    counts["mining_braces_used"] += run.braces_used
    counts["mining_bombs_used"] += run.bombs_used
    counts["mining_magnet_rows"] += run.magnet_rows
    bits = 0
    implosion = run.rules.wyrmhole.implosion_item
    for item_id, quantity in run.haul.items():
        item = registry.item(item_id)
        bits += item.sell_price * quantity
        if item_id == implosion:
            counts["mining_implosion_gems"] += quantity
        elif item.category == "material" and item.skill == "mining":
            counts[f"mining_ore_{item_id}"] += quantity  # one counter per ore id; the page groups them
    for name, amount in counts.items():
        if amount:
            await user.inc_stat(name, amount)
    await user.stat_best("mining_deepest_row", run.depth)
    await user.stat_best("mining_biggest_haul", bits)


async def abandon_run(user: User, run: MineRun, registry: Registry | None = None) -> None:
    """The player walked away mid-run (timeout): climb out safely with what they have."""
    if not run.finished:
        run.leave()
    await settle_run(user, run, registry)


async def enter_wyrmhole(user: User, rng: random.Random, registry: Registry | None = None, *, small: bool | None = None) -> WyrmholeSession:
    """Go into the wyrmhole you dug: a big one with `wyrmhole.big_chance`, else a small one (`small=` forces it, for tests)."""
    rules = (registry or get_registry()).mining
    if small is None:
        small = rng.random() >= rules.wyrmhole.big_chance
    if small:
        return generate_mini_wyrmhole(rules, rng)
    mining, _ = await _mining_state(user)
    placed = {c.gem_id for c in (mining.reactor.core_1, mining.reactor.core_2, mining.reactor.core_3, mining.reactor.core_4) if c.gem_id}
    items = await user.items()
    return generate_wyrmhole(rules, rng, placed | {g for g in rules.reactor.core_gems if items.get(g)})


async def finish_wyrmhole(user: User, session: WyrmholeSession, registry: Registry | None = None) -> tuple[str, int]:
    """Bank a wyrmhole (once): rows you have not dug yet are dug where the cursor is, then every pick (and the last-row bonus) goes in the pack.
    Returns the last pick."""
    while not session.finished:  # walking away still takes your pick(s)
        session.dig()
    if not session.banked:
        session.banked = True
        for item_id, quantity in session.loot().items():
            await user.add_item(item_id, quantity)
        picks = len(session.picks)
        xp = round(session.xp_per_row * picks * await xp_multiplier(user.id, registry, "mining"))
        session.xp_awarded = xp

        def record(m: Mining) -> None:
            m.stats.lodes_mined += picks
            m.xp += xp

        await user.update_skill("mining", record)
    return session.revealed


async def claim_scarab_reward(user: User, rng: random.Random, registry: Registry | None = None) -> ScarabWin:
    """Pay out a solved scroll: the items, and mining xp (with your party, rank and pet bonuses like any xp)."""
    reg = registry or get_registry()
    prize = scarab_reward(reg, reg.mining, rng)
    for item_id, quantity in prize.items.items():
        await user.add_item(item_id, quantity)
    xp = round(prize.xp * await xp_multiplier(user.id, reg, "mining")) if prize.xp else 0
    if xp:
        await user.add_xp("mining", xp)
    return ScarabWin(prize.name, prize.items, xp)


# ---- the reactor ------------------------------------------------------------------------------
async def _auto_bonus(user: User, registry: Registry | None) -> tuple[float, float]:
    """(more lodes, more stockpile hours) from the Reactor Engineer branch of the mastery tree."""
    tool = await equipped_stats(user, "mining", registry)
    return (tool.stats.get("auto_speed", 0.0), tool.stats.get("auto_hours", 0.0)) if tool else (0.0, 0.0)


async def reactor_status(user: User, now: float | None = None, registry: Registry | None = None):
    """Everything the reactor screen shows, as plain data."""
    rules = (registry or get_registry()).mining
    mining, level = await _mining_state(user)
    if mining.reactor.last_auto_mine <= 0:  # first visit: start the automine clock
        mining = await user.update_skill(
            "mining", lambda m: setattr(m.reactor, "last_auto_mine", now or time.time())
        )
    return {
        "mining": mining,
        "level": level,
        "pending_lodes": pending_lodes(mining, rules, now or time.time(), *await _auto_bonus(user, registry)),
        "prestige_unlocked": prestige_unlocked(mining, rules),
        "columns_dug": columns_dug(mining.reactor.level, rules),
        "gem_slots_open": await areas.is_open(user, "reactor", registry),
        "magnet_open": await areas.is_open(user, "magnet", registry),
    }


async def place_gem(user: User, gem_id: str, registry: Registry | None = None) -> int:
    """Move a gem from the inventory into its own reactor slot. Returns the slot (1-4)."""
    rules = (registry or get_registry()).mining
    if gem_id not in rules.reactor.core_gems:
        raise MiningError("That isn't a reactor gem.")
    slot = rules.reactor.core_gems.index(gem_id) + 1  # each gem has its own slot
    mining, level = await _mining_state(user)
    await areas.require(user, "reactor", registry, MiningError)
    if getattr(mining.reactor, f"core_{slot}").gem_id:
        raise MiningError("That gem is already in the reactor.")

    try:
        await user.remove_item(gem_id, 1)
    except ValueError:
        raise MiningError("You don't have that gem.") from None

    def fill(m: Mining) -> None:
        getattr(m.reactor, f"core_{slot}").gem_id = gem_id

    try:
        await user.update_skill("mining", fill)
    except Exception:
        await user.add_item(gem_id, 1)  # never swallow the gem
        raise
    return slot


async def prestige(user: User, registry: Registry | None = None) -> int:
    """Spend an implosion gem to raise the reactor one level. Returns the new level."""
    rules = (registry or get_registry()).mining
    mining, _ = await _mining_state(user)
    await areas.require(user, "reactor", registry, MiningError)
    if not prestige_unlocked(mining, rules):
        raise MiningError("Fill all four slots with their gems first.")
    if mining.reactor.level >= rules.reactor.max_prestige:
        raise MiningError("Your reactor is at its maximum level.")
    try:
        await user.remove_item(rules.wyrmhole.implosion_item, 1)
    except ValueError:
        raise MiningError("You need an implosion gem (only found in wyrmholes).") from None

    def level_up(m: Mining) -> None:
        m.reactor.level = min(rules.reactor.max_prestige, m.reactor.level + 1)

    updated = await user.update_skill("mining", level_up)
    return updated.reactor.level


async def claim_lodes(
    user: User, rng: random.Random, now: float | None = None, registry: Registry | None = None, fed_out: Counter[str] | None = None
) -> tuple[int, Counter[str]]:
    """Collect the auto-mined lodes. Returns (lodes, loot). Safe to call concurrently: the clock is
    reset inside one transaction, so a second claim sees nothing waiting. Ore that went into the magnet (Auto-feed) is added to `fed_out` if you pass one."""
    reg = registry or get_registry()
    rules = reg.mining
    now = now or time.time()
    claimed = {"lodes": 0, "depth": 0}
    bonus = await _auto_bonus(user, reg)

    def take(m: Mining) -> None:
        if m.reactor.last_auto_mine <= 0:
            m.reactor.last_auto_mine = now
            return
        claimed["lodes"] = pending_lodes(m, rules, now, *bonus)
        claimed["depth"] = min(m.reactor.level - 1, len(rules.depth_tables) - 1)
        if claimed["lodes"]:
            m.reactor.last_auto_mine = now
            m.stats.lodes_auto_mined += claimed["lodes"]

    await user.update_skill("mining", take)
    table = rules.depth_tables[claimed["depth"]]
    loot: Counter[str] = Counter()
    for _ in range(claimed["lodes"]):
        result = roll_table(table, reg, rng)
        if result:
            loot[result[0]] += result[1]
    fed = await _feed_from_loot(user, loot, reg)  # (with the setting on, mining materials top the magnet up first, cheapest first)
    if fed_out is not None:
        fed_out.update(fed)
    for item_id, quantity in (loot - fed).items():
        await user.add_item(item_id, quantity)
    return claimed["lodes"], loot


def magnet_value(item_id: str, reg: Registry) -> int | None:
    """Meter points one item gives the magnet: its sell price / bits_per_point (at least 1). None if it is not a mining material with a price.
    Starred variants (`_s2`, `_s3`) count the same way."""
    item = reg.items.get(item_id)
    if item is None or item.skill != "mining" or item.category != "material" or item.sell_price <= 0:
        return None
    return max(1, item.sell_price // reg.mining.magnet.bits_per_point)


async def _feed_from_loot(user: User, loot: Counter[str], reg: Registry) -> Counter[str]:
    """Put as much of `loot`'s mining materials into the magnet as fits, if the player has Auto-feed on and is not in a mine. Cheapest first,
    so common ore goes in before gems and the meter fills with the most material. Returns the material used."""
    magnet = reg.mining.magnet
    mining, level = await _mining_state(user)
    if not mining.magnet_auto_feed or not await areas.is_open(user, "magnet", reg) or in_a_mine(user.id):
        return Counter()
    fed: Counter[str] = Counter()
    room = magnet.capacity - mining.magnet_meter
    values = {i: v for i in loot if (v := magnet_value(i, reg)) is not None}
    for item_id, value in sorted(values.items(), key=lambda kv: kv[1]):  # (the cheapest first)
        take = min(loot.get(item_id, 0), room // value)
        if take > 0:
            fed[item_id] = take
            room -= take * value
    points = sum(values[i] * q for i, q in fed.items())
    if points:
        await user.update_skill("mining", lambda m: setattr(m, "magnet_meter", min(magnet.capacity, m.magnet_meter + points)))
    return fed


async def set_magnet_option(user: User, option: str, value: bool) -> None:
    """Turn the magnet itself (`magnet_on`) or the auto-miner feeding it (`magnet_auto_feed`) on or off."""
    if option not in ("magnet_on", "magnet_auto_feed"):
        raise MiningError("Unknown setting.")
    await user.update_skill("mining", lambda m: setattr(m, option, bool(value)))


# ---- the magnet -------------------------------------------------------------------------------
async def deposit_ore(
    user: User, item_id: str, quantity: int, registry: Registry | None = None
) -> tuple[int, int]:
    """Feed ore to the magnet. Only as much as fits is taken. Returns (meter, ore_used)."""
    rules = (registry or get_registry()).mining
    value = magnet_value(item_id, registry or get_registry())
    if value is None:
        raise MiningError("The magnet only takes mining materials.")
    if quantity < 1:
        raise MiningError("Deposit at least one.")
    mining, level = await _mining_state(user)
    await areas.require(user, "magnet", registry, MiningError)
    if in_a_mine(user.id):
        raise MiningError("You can't feed the magnet while you are in a mine.")
    remaining = rules.magnet.capacity - mining.magnet_meter
    if remaining <= 0:
        raise MiningError("The magnet is already full.")
    used = min(quantity, -(-remaining // value))  # ceil: don't take ore the meter can't use
    try:
        await user.remove_item(item_id, used)
    except ValueError:
        raise MiningError("You don't have that many.") from None

    def charge(m: Mining) -> None:
        m.magnet_meter = min(rules.magnet.capacity, m.magnet_meter + value * used)

    try:
        updated = await user.update_skill("mining", charge)
    except Exception:
        await user.add_item(item_id, used)
        raise
    return updated.magnet_meter, used
