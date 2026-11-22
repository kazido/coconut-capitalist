"""Level rewards (configs/levels.toml, docs/plans/levelup-rewards.md). No Discord here.

Every level in a skill pays bits and adds a small stat from the skill's cycle; milestone levels add items, a smithing part and more
bits. A level-up also brings mastery points (services/mastery.py) and can unlock things (a skill or site gate, a feature with a
level). `grant` pays each level once: the stat `levelreward_<skill>` remembers the highest level already paid, so a double check or
a crash never pays twice. The level stats themselves are never saved: `level_stats` works them out from the level.
"""

import asyncio
import random
from collections import defaultdict
from dataclasses import dataclass, field

from cococap.models.instance import ItemInstance
from cococap.registry import Registry, get_registry
from cococap.services import areas, mastery, smithing
from cococap.user import User

_locks: dict[int, asyncio.Lock] = defaultdict(asyncio.Lock)  # one grant at a time per player (no double pay from two clicks)


def _key(skill: str) -> str:
    return f"levelreward_{skill}"


def level_stats(skill: str, level: int, registry: Registry | None = None) -> dict[str, float]:
    """Every stat the levels of a skill add up to at `level`: level 2 gives the cycle's first stat, level 3 the second, ..."""
    reg = registry or get_registry()
    rules = reg.levels
    cycle = rules.stats.get(skill, []) if rules else []
    out: dict[str, float] = {}
    for lv in range(2, level + 1):
        if cycle:
            stat = cycle[(lv - 2) % len(cycle)]
            out[stat] = out.get(stat, 0.0) + rules.stat_step
    return out


def level_bits(level: int, area_index: int, registry: Registry | None = None) -> int:
    """What reaching `level` pays in bits, in the area at `area_index` (0-based), milestones' multipliers included."""
    reg = registry or get_registry()
    mult = 1.0
    for m in reg.levels.milestones:
        if m.hits(level):
            mult *= m.bits_mult
    return round(level * reg.levels.bits_per_level * (area_index + 1) * mult)


def feature_levels(skill: str, registry: Registry | None = None) -> list[tuple[int, str, str | None]]:
    """(level, what opens, the gate's area or None) for the features of a skill that open at a skill level: gates that wait on this
    skill (they also need their area), mastery's first point, shipments, and fishing's quests, collection book, crab pots and radar."""
    reg = registry or get_registry()
    out = [(g.level, f"**{g.feature.replace('_', ' ').title()}** (on the Map)", g.area) for g in reg.areas.gates if g.skill == skill]
    out.append((reg.mastery.points_every_levels, "**Mastery** (spend points on the skill's tree)", None))
    out += [(t.unlock_level, f"**{name.title()} shipments**", None) for name, t in reg.shipments.personal.tiers.items()]
    if skill == "fishing":
        f = reg.fishing
        out += [(f.quests.min_level, "**Fishing quests**", None), (f.book.min_level, "**The collection book**", None),
                (f.pots.min_level, "**Crab pots**", None), (f.radar.unlock_level, "**The fish radar**", None)]
    return out


@dataclass
class LevelReward:
    """Everything one skill's level-up gave (old -> new), for the level-up screen."""

    skill: str
    old: int
    new: int
    bits: int = 0
    stats: dict[str, float] = field(default_factory=dict)  # what these levels added
    totals: dict[str, float] = field(default_factory=dict)  # every level stat now
    items: dict[str, int] = field(default_factory=dict)
    parts: list[ItemInstance] = field(default_factory=list)
    mastery_points: int = 0
    unlocks: list[str] = field(default_factory=list)


async def grant(user: User, skill: str, old: int, new: int, registry: Registry | None = None,
                rng: random.Random | None = None) -> LevelReward:
    """Pay the rewards of every level in (old, new] that was not paid yet, and say what they unlocked."""
    reg = registry or get_registry()
    reward = LevelReward(skill, old, new)
    if reg.levels is None or new <= old:
        return reward
    rng = rng or random.Random()
    async with _locks[user.id]:
        paid = await user.get_stat(_key(skill))
        start = max(paid, old)  # (no back pay: a player's first level-up starts the count at the level they had)
        st = await areas.state(user, reg)
        for level in range(start + 1, new + 1):
            reward.bits += level_bits(level, st.current, reg)
            for m in reg.levels.milestones:
                if not m.hits(level):
                    continue
                for item_id, qty in m.items.items():
                    reward.items[item_id] = reward.items.get(item_id, 0) + qty
                if m.part and reg.smithing is not None:
                    reward.parts.append(await smithing.roll_part(user, st.current + 1, rng, registry=reg))
        if start < new:
            await user.set_stat(_key(skill), new)
            if reward.bits:
                await user.add_bits(reward.bits)
            for item_id, qty in reward.items.items():
                await user.add_item(item_id, qty)
    before, after = level_stats(skill, old, reg), level_stats(skill, new, reg)
    reward.stats = {k: v - before.get(k, 0.0) for k, v in after.items() if v - before.get(k, 0.0) > 0}
    reward.totals = after
    reward.mastery_points = mastery.points_earned(new, reg) - mastery.points_earned(old, reg)
    reached = (await areas.state(user, reg)).highest
    for level, what, area in feature_levels(skill, reg):
        # (a gate in an area you have not reached yet opens on arrival instead)
        if old < level <= new and (area is None or reg.areas.area_index(area) <= reached):
            reward.unlocks.append(what)
    return reward
