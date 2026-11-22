"""Level rewards (services/levels.py, configs/levels.toml): bits and a small stat every level, milestones, mastery points, unlocks."""

from random import Random

from cococap.registry import get_registry
from cococap.services import areas, community, levels
from cococap.services.equipment import equipped_stats
from cococap.user import User

REG = get_registry()
RULES = REG.levels


def test_each_level_adds_the_next_stat_of_the_skill_cycle():
    cycle = RULES.stats["fishing"]
    assert levels.level_stats("fishing", 1) == {}
    assert levels.level_stats("fishing", 2) == {cycle[0]: RULES.stat_step}
    at = levels.level_stats("fishing", 1 + 2 * len(cycle))  # twice round the cycle
    assert all(abs(at[s] - 2 * RULES.stat_step) < 1e-9 for s in cycle)


def test_every_skill_with_a_level_has_a_stat_cycle():
    assert set(RULES.stats) == {"mining", "fishing", "foraging", "farming", "combat"}


def test_bits_grow_with_the_level_and_the_area_and_milestones_multiply_them():
    assert levels.level_bits(3, 0) == 3 * RULES.bits_per_level
    assert levels.level_bits(3, 2) == 3 * 3 * RULES.bits_per_level
    ten = next(m for m in RULES.milestones if m.every == 10)
    assert levels.level_bits(10, 0) == round(10 * RULES.bits_per_level * ten.bits_mult)


async def test_milestones_pay_items_and_a_part_once(db):
    user = await User.get(1)
    reward = await levels.grant(user, "mining", 0, 10, rng=Random(1))
    five = next(m for m in RULES.milestones if m.every == 5)
    for item_id, qty in five.items.items():
        assert reward.items[item_id] == 2 * qty and await user.item_quantity(item_id) == 2 * qty  # levels 5 and 10
    assert len(reward.parts) == 1  # level 10
    again = await levels.grant(user, "mining", 0, 10, rng=Random(1))
    assert again.bits == 0 and not again.items and not again.parts


async def test_the_level_up_names_mastery_points_and_what_opened(db):
    user = await User.get(1)
    gate = REG.areas.gate("combat")
    reward = await levels.grant(user, gate.skill, gate.level - 1, gate.level)
    assert any("Combat" in u for u in reward.unlocks)
    every = REG.mastery.points_every_levels
    reward = await levels.grant(user, "farming", every - 1, every)
    assert reward.mastery_points == 1 and any("Mastery" in u for u in reward.unlocks)


async def test_a_gate_in_an_area_you_have_not_reached_waits_for_the_trip(db):
    user = await User.get(1)
    gate = REG.areas.gate("smithing")  # (opens in Rust Belt at a mining level)
    reward = await levels.grant(user, gate.skill, gate.level - 1, gate.level)
    assert not any("Smithing" in u for u in reward.unlocks)
    index = REG.areas.area_index(gate.area)
    await community.update(areas._key(user.id), areas._DEFAULT, lambda d: d.update(tier=index, current=index, highest=index))
    user2 = await User.get(2)
    await community.update(areas._key(user2.id), areas._DEFAULT, lambda d: d.update(tier=index, current=index, highest=index))
    reward = await levels.grant(user2, gate.skill, gate.level - 1, gate.level)
    assert any("Smithing" in u for u in reward.unlocks)


async def test_level_stats_reach_the_tool_stats(db):
    from tests.test_hub import with_axe

    user = await with_axe()
    before = (await equipped_stats(user, "foraging")).stats
    await user.update_skill("foraging", lambda s: setattr(s, "xp", User.level_to_xp(4)))  # level 3: two stats of the cycle
    after = (await equipped_stats(user, "foraging")).stats
    for stat, amount in levels.level_stats("foraging", 3).items():
        assert abs(after.get(stat, 0) - before.get(stat, 0) - amount) < 1e-9
