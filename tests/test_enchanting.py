from random import Random

import pytest

from cococap.registry import get_registry
from cococap.services import enchanting, equipment, scrolls
from cococap.services import fishing as f
from cococap.services import foraging as forage
from cococap.services.equipment import equip, effective_stats
from cococap.user import User

REG = get_registry()


async def with_tool(template, skill, user_id=1, scrolls=None):
    user = await User.get(user_id)
    inst = await user.give_instance(template)
    await equip(user, skill, inst.id)
    for scroll, quantity in (scrolls or {}).items():
        await user.add_item(scroll, quantity)
    return user, inst


# ---- the data ---------------------------------------------------------------------------------------------------------
def test_every_enchant_has_a_scroll_somewhere_it_can_be_found():
    scrolled = {i.scroll.enchant for i in REG.items.values() if i.scroll}
    assert scrolled == set(REG.enchants) - {"soloist"}  # soloist has its own story
    for item in REG.items.values():
        if item.scroll:
            assert item.category == "scroll" and item.sell_price > 0
            assert scrolls.scroll_skills(item.id, REG), f"nothing drops {item.id}"


def test_every_kind_of_tool_with_an_upgrade_chain_can_be_enchanted():
    kinds = {k for e in REG.enchants.values() for k in e.applies_to}
    assert {"axe", "rod", "can"} <= kinds  # pickaxes have no kept enchant since the stat scrolls were retired


# ---- applying a scroll --------------------------------------------------------------------------------------------------
async def test_a_scroll_is_used_up_and_puts_one_level_of_its_enchant_on_the_tool(db):
    user, rod = await with_tool("tool_rod_starter", "fishing", scrolls={"scroll_double_hook": 2})
    done = await enchanting.apply_scroll(user, "scroll_double_hook", rod.id, REG)
    assert done.enchants == {"double_hook": 1} and await user.item_quantity("scroll_double_hook") == 1
    assert await user.get_stat("enchants_applied") == 1  # (quests)
    again = await enchanting.apply_scroll(user, "scroll_double_hook", rod.id, REG)
    assert again.enchants == {"double_hook": 2} and await user.item_quantity("scroll_double_hook") == 0
    assert effective_stats(again, REG).stats["double_hook"] == pytest.approx(0.08)


async def test_it_only_fits_the_right_kind_of_tool_and_never_past_the_maximum_and_a_refusal_keeps_the_scroll(db):
    user, axe = await with_tool("tool_axe_starter", "foraging", scrolls={"scroll_double_hook": 1, "scroll_double_strike": 5})
    with pytest.raises(enchanting.EnchantError, match="fits a rod"):
        await enchanting.apply_scroll(user, "scroll_double_hook", axe.id, REG)
    assert await user.item_quantity("scroll_double_hook") == 1
    for _ in range(REG.enchant("double_strike").max_level):
        await enchanting.apply_scroll(user, "scroll_double_strike", axe.id, REG)
    with pytest.raises(enchanting.EnchantError, match="highest level"):
        await enchanting.apply_scroll(user, "scroll_double_strike", axe.id, REG)
    assert await user.item_quantity("scroll_double_strike") == 5 - REG.enchant("double_strike").max_level


async def test_you_cannot_enchant_someone_elses_tool_or_with_a_scroll_you_do_not_have(db):
    _, rod = await with_tool("tool_rod_starter", "fishing", user_id=1)
    thief = await User.get(2)
    await thief.add_item("scroll_double_hook", 1)
    with pytest.raises(enchanting.EnchantError, match="don't own"):
        await enchanting.apply_scroll(thief, "scroll_double_hook", rod.id, REG)
    mine, rod2 = await with_tool("tool_rod_starter", "fishing", user_id=3)
    with pytest.raises(enchanting.EnchantError, match="don't have"):
        await enchanting.apply_scroll(mine, "scroll_double_hook", rod2.id, REG)
    with pytest.raises(enchanting.EnchantError, match="isn't a scroll"):
        await enchanting.apply_scroll(mine, "fish_cod", rod2.id, REG)


# ---- the enchants really do something -------------------------------------------------------------------------------------
def stats_with(**stats):
    return equipment.EffectiveStats(power=3, requirement=0, stats={"power": 3.0, **stats})


def test_lure_makes_fish_bite_sooner():
    rules = REG.fishing
    plain = sum(f.wait_seconds(3, rules, Random(i)) for i in range(300)) / 300
    lured = sum(f.wait_seconds(3, rules, Random(i), bite_speed=0.3) for i in range(300)) / 300
    assert lured == pytest.approx(plain * 0.7, rel=0.01)
    assert f.wait_seconds(3, rules, Random(1), bite_speed=5) == pytest.approx(f.wait_seconds(3, rules, Random(1)) * 0.4)  # capped


def test_steady_line_forgives_more_wrong_arrows_and_the_cast_uses_it():
    assert f.slips_allowed(3, REG.fishing) == 0 and f.slips_allowed(3, REG.fishing, 2) == 2
    cast = f.cast_line(stats_with(slips=2, bite_speed=0.2), Random(1), 0, REG)
    assert cast.slips_left == 2
    assert cast.bite_at < f.cast_line(stats_with(), Random(1), 0, REG).bite_at


def test_sharp_eye_makes_good_chops_more_likely():
    rules = REG.foraging
    good = lambda bonus: sum(forage.Spot().swing(10, rules, Random(i), bonus).good for i in range(4000))  # noqa: E731
    assert good(0.2) > good(0) + 500
    assert good(0) / 4000 == pytest.approx(rules.chopping.good_chop_chance, abs=0.03)


# ---- finding scrolls ------------------------------------------------------------------------------------------------------
def test_every_skill_has_its_own_scrolls():
    own = {"mining": {"scroll_echo_strike", "scroll_second_wind", "scroll_prospectors_ping"}, "fishing": {"scroll_double_hook", "scroll_steady_line", "scroll_net_cast"},
           "foraging": {"scroll_double_strike", "scroll_timber", "scroll_ember_bite"}, "farming": {"scroll_seedkeeper", "scroll_golden_sprout"}}
    for skill, mine in own.items():
        found = {i.id for i in REG.items.values() if i.category == "scroll" and skill in scrolls.scroll_skills(i.id, REG)}
        assert found == mine, skill
        assert all(REG.item(i).skill == skill for i in mine)


def test_scrolls_are_rare_about_one_every_few_hours_in_each_skill():
    # per hour of play: foraging ~45 private trees, fishing ~2 bosses and a chest now and then (mining has no scrolls now)
    per_hour = {}  # foraging's scrolls each come from ONE species or grain (their rates: tests/test_ability_scrolls.py)
    # each boss fight picks one of the bosses at random, and each boss's own scroll is 1 in its odds of those
    boss = sum(1 / (len(REG.fishing.boss.bosses) * b.scroll.odds) for b in REG.fishing.boss.bosses if b.scroll)
    water = sum(40 / w.scroll.odds for w in REG.fishing.waters if w.scroll)  # ~40 catches an hour in the one water that has a scroll (a guess)
    per_hour["fishing"] = 1.5 * boss + water  # (bosses are hooked about 1 in 80 casts and not every one is landed)
    for skill, rate in per_hour.items():
        # Scrolls must stay rare (owner: they dropped too often). The floor is loose while the ability scrolls with their own
        # sources are being added (docs/plans/ability-scrolls.md); tighten it again once every skill has them.
        assert 1 / 12 <= rate <= 1 / 2, f"{skill}: a scroll every {1 / rate:.1f} hours"


def test_farming_has_no_general_scroll_pool_any_more():
    # each farming scroll comes from one crop (or from anomaly harvests): the rates are in tests/test_ability_scrolls.py
    assert REG.scrolls.farming is None
    assert REG.item("crop_lemon").crop.scroll.item == "scroll_seedkeeper"


def test_foraging_has_no_general_scroll_pool_any_more():
    assert REG.scrolls.foraging is None and scrolls.roll("foraging", Random(1), REG) is None


# ---- the screen -----------------------------------------------------------------------------------------------------------


