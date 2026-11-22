"""Smithing rules: parts, picks, smithing a tool, salvage and part swaps (services/smithing.py)."""

import random

import pytest

from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.registry.models import PART_TIERS
from cococap.services import smithing
from cococap.user import User

REG = get_registry()
RULES = REG.smithing
PARTS = ("base", "trim", "accent")


@pytest.fixture(autouse=True)
async def _real_db(db):
    """Every test here reads and writes the real SQLite fixture."""
    yield


async def player(level: int = 1) -> User:
    user = await User.get(1)
    if level > 1:
        await smithing.add_smithing_xp(user, User.level_to_xp(level) + 50)
    return user


async def give_part(user: User, slot: str, tier: int = 1, traits: list[str] | None = None):
    return await user.give_instance(f"part_{slot}", rolled={"tier": tier}, traits=traits or [])


def traits_fitting(kind: str) -> list[str]:
    return [t.id for t in RULES.traits_for(kind)]


async def three_parts(user: User, tiers=(1, 1, 1), traits=(None, None, None)) -> dict[str, int]:
    ids = {}
    for slot, tier, trait in zip(PARTS, tiers, traits, strict=True):
        part = await give_part(user, slot, tier, [trait] if trait else [])
        ids[slot] = part.id
    return ids


async def smith_with(user: User, ids: dict[str, int], picks=None, kind="pickaxe", seed=0):
    return await smithing.smith(
        user, kind, ids["base"], ids["trim"], ids["accent"], picks or {}, random.Random(seed), registry=REG
    )


def test_tool_power_sums_the_three_parts_times_quality():
    parts = {"base": {"tier": 1}, "trim": {"tier": 3}, "accent": {"tier": 7}}
    for grade in RULES.grades:
        expected = (RULES.tier_power(1) + RULES.tier_power(3) + RULES.tier_power(7)) * grade.mult
        assert smithing.tool_power(parts, grade.name, RULES) == pytest.approx(expected)


async def test_smith_refuses_two_picks_from_one_part():
    user = await player(level=10)
    kind = "pickaxe"
    a, b = traits_fitting(kind)[:2]
    ids = await three_parts(user, traits=(a, None, None))
    base = await user.instance(ids["base"])
    assert base.traits == [a]  # the part really has the trait
    with pytest.raises(GameRuleError):
        await smith_with(user, ids, picks={ids["base"]: [a, b]})


async def test_smith_refuses_a_trait_the_part_does_not_carry():
    # every part trait fits every kind now, so the rule that still matters is: pick only what the part holds
    user = await player(level=10)
    a, b = traits_fitting("pickaxe")[:2]
    ids = await three_parts(user, traits=(a, None, None))
    with pytest.raises(GameRuleError):
        await smith_with(user, ids, picks={ids["base"]: b}, kind="pickaxe")


async def test_smith_refuses_a_part_of_the_wrong_type():
    user = await player(level=10)
    ids = await three_parts(user)
    swapped = {"base": ids["trim"], "trim": ids["base"], "accent": ids["accent"]}
    with pytest.raises(GameRuleError):
        await smith_with(user, swapped)


async def test_level_1_can_smith_with_any_part_tier():
    user = await player(level=1)
    ids = await three_parts(user, tiers=(PART_TIERS, 2, 1))
    assert await smith_with(user, ids) is not None


async def test_smith_consumes_parts_and_records_smith_id_parts_and_quality():
    user = await player(level=10)
    kind = "pickaxe"
    trait = traits_fitting(kind)[0]
    ids = await three_parts(user, tiers=(2, 3, 1), traits=(trait, None, None))
    tool = await smith_with(user, ids, picks={ids["base"]: trait}, kind=kind)
    # ids can be reused by SQLite after a delete, so check that no part is left, not the old ids
    assert not [i for i in await user.instances() if i.template_id.startswith("part_")]
    assert tool.smith_id == user.id
    assert tool.quality in {q.name for q in RULES.grades}
    assert tool.parts["base"] == {"tier": 2, "trait": trait}
    assert tool.parts["trim"]["tier"] == 3
    assert tool.parts["accent"]["tier"] == 1
    assert REG.item(tool.template_id).tool.kind == kind
    assert await smithing.smithing_xp(user) > 0


async def test_a_bow_is_smithed_from_a_core_and_a_binding():
    user = await player(level=10)
    core, binding = await give_part(user, "core", 2), await give_part(user, "binding", 3)
    await user.add_item(REG.smithing.extras.nit, 100_000)  # weapons cost nits
    tool = await smithing.smith_weapon(user, "bow", core.id, binding.id, {}, random.Random(0), registry=REG)
    assert REG.item(tool.template_id).tool.kind == "bow"
    assert set(tool.parts) == {"core", "binding"}  # two parts, not three
    assert smithing.tool_power(tool.parts, "Crude", RULES) == RULES.tier_power(2) + RULES.tier_power(3)
    assert not [i for i in await user.instances() if i.template_id.startswith("part_")]  # both parts used up


async def test_a_smithed_tool_is_named_by_its_part_tiers():
    """Owner: a maxed weapon must not read "Starter Sword". A player's tool is "2/3/1 Pickaxe", a weapon "2/5 Bow"; the game's free
    starters (no smith) keep their template names."""
    from cococap.services.inventory import instance_label

    user = await player(level=10)
    tool = await smith_with(user, await three_parts(user, tiers=(2, 3, 1)))
    assert instance_label(tool) == "2/3/1 Pickaxe"
    core, binding = await give_part(user, "core", 2), await give_part(user, "binding", 5)
    await user.add_item(REG.smithing.extras.nit, 100_000)  # weapons cost nits
    bow = await smithing.smith_weapon(user, "bow", core.id, binding.id, {}, random.Random(0), registry=REG)
    assert instance_label(bow) == "2/5 Bow"
    core, binding = await give_part(user, "core", 5), await give_part(user, "binding", 7)
    await user.add_item(REG.smithing.extras.nit, 100_000)  # weapons cost nits
    wand = await smithing.build_weapon(user, "battleaxe", core.id, binding.id, {}, random.Random(0), registry=REG)
    assert instance_label(wand) == "5/7 Battle Axe"
    starter = await user.give_instance("tool_pickaxe_rookie", parts={s: {"tier": 1, "trait": None} for s in PARTS})
    assert instance_label(starter) == REG.item("tool_pickaxe_rookie").name  # game-made: no smith, keeps its name


def test_a_part_always_rolls_at_least_the_traits_it_can_keep():
    """Owner: a T8 part keeps 4 traits, so it always comes with 4, whether dropped, bought or granted."""
    for tier in range(1, PART_TIERS + 1):
        kept = RULES.kept_count(tier)
        assert RULES.rolled_range(tier)[0] >= kept and RULES.fresh_trait_count(tier) >= kept
    assert RULES.rolled_range(PART_TIERS) == (4, 4) and RULES.fresh_trait_count(PART_TIERS) == 4 == RULES.kept_count(PART_TIERS)


async def test_weapons_and_tools_do_not_share_parts():
    user = await player(level=10)
    ids = await three_parts(user)
    with pytest.raises(GameRuleError):  # a weapon cannot be smithed from tool parts (the old three-part call)
        await smith_with(user, ids, kind="sword")
    core, binding = await give_part(user, "core"), await give_part(user, "binding")
    with pytest.raises(GameRuleError):  # and a tool cannot take weapon parts
        await user.add_item(REG.smithing.extras.nit, 100_000)  # weapons cost nits
        await smithing.smith_weapon(user, "pickaxe", core.id, binding.id, {}, random.Random(0), registry=REG)
    with pytest.raises(GameRuleError):
        await smithing.smith(user, "pickaxe", core.id, binding.id, ids["accent"], {}, random.Random(0), registry=REG)
    # tool traits never fit a weapon, weapon traits never fit a tool
    assert not {t.id for t in RULES.trait_pool} & {t.id for t in RULES.traits_for("sword")}
    assert not {t.id for t in RULES.weapon_trait_pool} & {t.id for t in RULES.traits_for("pickaxe")}


async def test_weapon_parts_roll_weapon_traits_by_tier():
    user = await player()
    weapon_traits = {t.id for t in RULES.weapon_trait_pool}
    for tier_seed in range(60):
        part = await smithing.roll_part(user, 7, random.Random(tier_seed), "core", registry=REG)
        lo, hi = RULES.rolled_range(part.rolled["tier"])
        assert part.template_id == "part_core" and lo <= len(part.traits) <= hi
        assert set(part.traits) <= weapon_traits and len(set(part.traits)) == len(part.traits)


async def test_weapon_trait_picked_at_smithing_is_added_to_the_weapon_stats():
    from cococap.services import equipment

    user = await player(level=10)
    trait = RULES.weapon_trait_pool[0]
    core, binding = await give_part(user, "core", 1, [trait.id]), await give_part(user, "binding")
    await user.add_item(REG.smithing.extras.nit, 100_000)  # weapons cost nits
    tool = await smithing.smith_weapon(user, "sword", core.id, binding.id, {core.id: trait.id}, random.Random(0), registry=REG)
    assert tool.parts["core"]["trait"] == trait.id
    stats = equipment.effective_stats(tool, REG).stats
    grade = [q.name for q in RULES.grades].index(tool.quality)
    assert stats[trait.stat] == pytest.approx(trait.amounts[grade] * RULES.quality(tool.quality).mult)


async def test_salvaging_a_weapon_gives_back_its_two_weapon_parts():
    user = await player()
    sword = await user.give_instance(
        "tool_sword_starter", smith_id=user.id + 1000,
        parts={"core": {"tier": 4, "trait": None}, "binding": {"tier": 2, "trait": None}}, quality="Crude")
    parts = await smithing.salvage(user, sword.id, registry=REG)
    assert [p.template_id for p in parts] == ["part_core", "part_binding"]
    assert [p.rolled["tier"] for p in parts] == [4, 2]


async def test_gathering_drops_weapon_parts_at_the_trickle_rate(monkeypatch):
    rules = RULES.model_copy(update={"part_drop_chance": 0.5, "weapon_trickle": 0.2})
    monkeypatch.setattr(smithing, "_rules", lambda registry=None: rules)
    user = await player()
    kinds = {"tool": 0, "weapon": 0, "none": 0}
    for seed in range(400):
        part = await smithing.maybe_drop_part(user, random.Random(seed), REG)
        slot = None if part is None else part.template_id.removeprefix("part_")
        kinds["none" if slot is None else "weapon" if smithing.is_weapon_part(slot) else "tool"] += 1
    assert kinds["tool"] > kinds["weapon"] > 0  # about 5 tool parts for every weapon part (0.5 vs 0.1)


async def test_a_won_fight_can_drop_a_weapon_part(monkeypatch):
    rules = RULES.model_copy(update={"combat_part_drop_chance": 1.0})
    monkeypatch.setattr(smithing, "_rules", lambda registry=None: rules)
    user = await player()
    part = await smithing.maybe_drop_weapon_part(user, random.Random(1), REG)
    assert part is not None and smithing.is_weapon_part(part.template_id.removeprefix("part_"))
    rules0 = RULES.model_copy(update={"combat_part_drop_chance": 0.0})
    monkeypatch.setattr(smithing, "_rules", lambda registry=None: rules0)
    assert await smithing.maybe_drop_weapon_part(user, random.Random(1), REG) is None


async def test_bonus_trait_only_when_fewer_than_max_traits_are_picked():
    kinds = traits_fitting("pickaxe")
    user = await player(level=10)
    for seed in range(40):
        full = {p: kinds[i] for i, p in enumerate(PARTS)}
        ids = await three_parts(user, traits=tuple(full[p] for p in PARTS))
        tool = await smith_with(user, ids, picks={ids[p]: full[p] for p in PARTS}, seed=seed)
        assert sum(1 for p in PARTS if tool.parts[p]["trait"]) == RULES.max_traits
        await user.delete_instance(tool.id)

    seen_bonus = False
    for seed in range(40):
        ids = await three_parts(user)
        tool = await smith_with(user, ids, picks={}, seed=seed)
        n = sum(1 for p in PARTS if tool.parts[p]["trait"])
        assert n <= 1
        seen_bonus = seen_bonus or n == 1
        await user.delete_instance(tool.id)
    assert seen_bonus  # with no picks the bonus can land on one slot


async def test_roll_part_never_exceeds_area_plus_cap():
    user = await player()
    rng = random.Random(7)
    for area in range(1, len(RULES.area_weights) + 1):
        for _ in range(25):
            part = await smithing.roll_part(user, area, rng, registry=REG)
            tier = part.rolled["tier"]
            assert 1 <= tier <= min(PART_TIERS, area + RULES.area_cap)
            lo, hi = RULES.rolled_range(tier)
            assert lo <= len(part.traits) <= hi
            assert len(set(part.traits)) == len(part.traits)
            await user.delete_instance(part.id)


async def test_salvage_keeps_only_the_picked_trait_per_part():
    user = await player()
    trait = traits_fitting("axe")[0]
    tool = await user.give_instance(
        "tool_axe_starter",
        smith_id=user.id + 1000,
        parts={"base": {"tier": 2, "trait": trait}, "trim": {"tier": 3, "trait": None}, "accent": {"tier": 1, "trait": None}},
        quality="Crude",
    )
    parts = await smithing.salvage(user, tool.id, registry=REG)
    assert [p.template_id for p in parts] == ["part_base", "part_trim", "part_accent"]
    assert [p.rolled["tier"] for p in parts] == [2, 3, 1]
    assert parts[0].traits == [trait]
    assert parts[1].traits == [] and parts[2].traits == []
    assert await user.instance(tool.id) is None


async def test_salvage_refuses_game_made_and_own_smithed_tools():
    user = await player()
    parts = {"base": {"tier": 1, "trait": None}, "trim": {"tier": 1, "trait": None}, "accent": {"tier": 1, "trait": None}}
    game = await user.give_instance("tool_axe_starter", parts=parts, quality="Crude")
    own = await user.give_instance("tool_axe_starter", smith_id=user.id, parts=parts, quality="Crude")
    with pytest.raises(GameRuleError):
        await smithing.salvage(user, game.id, registry=REG)
    with pytest.raises(GameRuleError):
        await smithing.salvage(user, own.id, registry=REG)


async def test_swap_part_is_blocked_below_the_unlock_level():
    user = await player(level=1)
    assert RULES.levels.swap_unlock_level > 1
    parts = {"base": {"tier": 1, "trait": None}, "trim": {"tier": 1, "trait": None}, "accent": {"tier": 1, "trait": None}}
    tool = await user.give_instance("tool_axe_starter", smith_id=user.id + 1000, parts=parts, quality="Crude")
    new = await give_part(user, "base", 1)
    with pytest.raises(GameRuleError):
        await smithing.swap_part(user, tool.id, "base", new.id, registry=REG)


# ---- a smithed tool's stats come from its parts (equipment.effective_stats) -------------------------------------------

from cococap.services import enchanting  # noqa: E402
from cococap.services.equipment import effective_stats  # noqa: E402

GRADE_NAMES = [q.name for q in RULES.grades]


async def smithed_pickaxe(user: User, grade: str, traits=(None, None, None), tiers=(1, 1, 1)):
    parts = {
        slot: {"tier": tier, "trait": trait}
        for slot, tier, trait in zip(PARTS, tiers, traits, strict=True)
    }
    return await user.give_instance(
        "tool_pickaxe_rookie", parts=parts, quality=grade, smith_id=user.id
    )


async def test_smithed_tool_power_is_tool_power_and_scales_with_quality():
    user = await player()
    powers = []
    for grade in GRADE_NAMES:
        tool = await smithed_pickaxe(user, grade, tiers=(2, 4, 6))
        expected = smithing.tool_power(tool.parts, grade, RULES)
        assert effective_stats(tool, REG).power == round(expected)
        powers.append(expected)
    assert powers == sorted(powers) and len(set(powers)) == len(powers)


async def test_a_picked_trait_adds_its_amount_times_the_grade_mult_to_its_stat():
    user = await player()
    trait = RULES.traits_for("pickaxe")[0]
    for grade in GRADE_NAMES:
        idx = GRADE_NAMES.index(grade)
        tool = await smithed_pickaxe(user, grade, traits=(trait.id, None, None))
        base = await smithed_pickaxe(user, grade)
        mult = RULES.quality(grade).mult
        gained = effective_stats(tool, REG).stats.get(trait.stat, 0.0) - effective_stats(base, REG).stats.get(trait.stat, 0.0)
        assert gained == pytest.approx(trait.amounts[idx] * mult)


async def test_the_same_trait_picked_from_two_parts_stacks():
    # two parts can carry the same trait; picking it from both doubles the bonus
    trait = next(t for t in RULES.traits_for("pickaxe") if t.stat != "power")
    user = await player()
    grade = GRADE_NAMES[-1]
    both = await smithed_pickaxe(user, grade, traits=(trait.id, trait.id, None))
    one = await smithed_pickaxe(user, grade, traits=(trait.id, None, None))
    mult = RULES.quality(grade).mult
    gained = effective_stats(both, REG).stats[trait.stat] - effective_stats(one, REG).stats[trait.stat]
    assert gained == pytest.approx(trait.amounts[GRADE_NAMES.index(grade)] * mult)


async def test_an_old_tool_without_parts_keeps_its_template_stats():
    user = await player()
    tool = await user.give_instance("tool_pickaxe_rookie")
    template = REG.item("tool_pickaxe_rookie").tool
    stats = effective_stats(tool, REG)
    assert stats.power == template.power
    for stat, value in template.stats.items():
        assert stats.stats[stat] == pytest.approx(value)


async def test_an_old_tool_still_keeps_both_enchants():
    user = await player()
    tool = await user.give_instance("tool_rod_starter")
    await user.add_item("scroll_double_hook", 1)
    await user.add_item("scroll_steady_line", 1)
    await enchanting.apply_scroll(user, "scroll_double_hook", tool.id, REG)
    done = await enchanting.apply_scroll(user, "scroll_steady_line", tool.id, REG)
    assert set(done.enchants) == {"double_hook", "steady_line"}


def test_part_rarity_is_its_tier_and_celestial_is_incredibly_rare():
    """Owner rule: tier = rarity (1 Common .. 8 Celestial). Tier 8 never drops early and stays below 1 part in 500."""
    assert PART_TIERS == 8
    assert [RULES.part_rarity(t) for t in range(1, PART_TIERS + 1)] == list(range(1, 9))
    for row in RULES.area_weights:
        weights = RULES.weights_for_area(row.area)
        share = weights[-1] / sum(weights)
        assert share < 1 / 500
        if row.area + RULES.area_cap < PART_TIERS:
            assert weights[-1] == 0
    assert "T8" in smithing.part_label("base", 8)


def test_tier_pace():
    """Owner pacing: tier 7 is end game (none before area 6; a full tier-7 set takes many dozens of parts in the last
    area) and tier 8 is near mythical (at most 1 part in 4000 anywhere)."""
    last = max(w.area for w in RULES.area_weights)
    for row in RULES.area_weights:
        w = RULES.weights_for_area(row.area)
        share = [x / sum(w) for x in w]
        assert share[7] <= 1 / 4000
        if row.area < last - 1:
            assert share[6] == 0, f"area {row.area} must not drop tier 7"
    w = RULES.weights_for_area(last)
    t7 = w[6] / sum(w)
    # one of each part type from random tier-7 drops: 3 * (1 + 1/2 + 1/3) = 5.5 tier-7 drops on average
    assert 5.5 / t7 >= 60, "a full tier-7 tool should take at least ~60 parts in the last area"


async def test_tool_detail_page_lists_parts_tiers_traits_and_smith():
    """Tools page: the tool on screen lists its parts (tier + rarity), the picked traits and who smithed it."""
    from tests.test_hub import all_text, hub

    user = await player()
    trait = RULES.trait_pool[0]
    tool = await smithed_pickaxe(user, RULES.grades[0].name, traits=(trait.id, None, None), tiers=(8, 3, 1))
    nav, _ = await hub("tools", skill="mining")
    page = all_text(nav)
    assert "T8" in page and "T3" in page and "T1" in page
    assert smithing.trait_icons([trait.id], RULES) in page and f"<@{user.id}>" in page and "<t:" in page
    assert nav.screen.id == "tools"


async def test_parts_show_in_the_inventory(db):
    from tests.test_hub import all_text, hub

    user = await User.get(1)
    await give_part(user, "trim", 2)
    nav, _ = await hub("inventory")
    text = all_text(nav)
    assert "Trim Part (T2)" in text


# ---- restricted parts, enchant refunds, enchant removal ----

def scrolls_for(kind: str) -> list[str]:
    return [i.id for i in REG.items.values() if i.scroll and kind in REG.enchant(i.scroll.enchant).applies_to]


async def restricted_part(user: User, slot: str, tier: int = 1):
    return await user.give_instance(f"part_{slot}", rolled={"tier": tier, "restricted": 1}, traits=[])


async def smithed(user: User, restricted: bool = False):
    ids = await three_parts(user)
    if restricted:
        await user.delete_instance(ids["base"])
        ids["base"] = (await restricted_part(user, "base")).id
    return await smith_with(user, ids)


async def test_restricted_roll_follows_the_configured_chance(monkeypatch):
    user = await player()
    always = RULES.model_copy(update={"restricted": RULES.restricted.model_copy(update={"chance": 1.0})})
    never = RULES.model_copy(update={"restricted": RULES.restricted.model_copy(update={"chance": 0.0})})
    monkeypatch.setattr(REG, "smithing", always, raising=False)
    part = await smithing.roll_part(user, 1, random.Random(1), "base", registry=REG)
    assert part.rolled["restricted"] == 1 and smithing.is_restricted(part)
    monkeypatch.setattr(REG, "smithing", never, raising=False)
    part = await smithing.roll_part(user, 1, random.Random(1), "base", registry=REG)
    assert not smithing.is_restricted(part)


async def test_two_restricted_parts_cannot_be_smithed_or_swapped_into_one_tool():
    user = await player(level=RULES.levels.swap_unlock_level)
    a, b = await restricted_part(user, "base"), await restricted_part(user, "trim")
    c = await give_part(user, "accent")
    with pytest.raises(smithing.RestrictedPartError):
        await smithing.smith(user, "pickaxe", a.id, b.id, c.id, {}, random.Random(0), registry=REG)
    tool = await smithed(user, restricted=True)
    assert smithing.enchant_cap_of(tool.parts) == 2
    with pytest.raises(smithing.RestrictedPartError):
        await smithing.swap_part(user, tool.id, "trim", b.id, registry=REG)


async def test_restricted_tool_holds_one_more_enchant_and_replace_returns_the_scroll():
    from cococap.services import enchanting

    s = scrolls_for("pickaxe")
    assert len(s) >= 3
    user = await player()
    plain, rest = await smithed(user), await smithed(user, restricted=True)
    for sid in s[:3]:
        await user.add_item(sid, 1)
    await enchanting.apply_scroll(user, s[0], plain.id, REG)
    await enchanting.apply_scroll(user, s[1], plain.id, REG)  # replaces s[0]
    assert len((await user.instance(plain.id)).enchants) == 1
    assert (await user.items()).get(s[2]) == 1 and (await user.items()).get(s[0]) == 1
    await user.add_item(s[1], 1)
    await enchanting.apply_scroll(user, s[0], rest.id, REG)
    await enchanting.apply_scroll(user, s[1], rest.id, REG)
    assert len((await user.instance(rest.id)).enchants) == 2


async def test_salvage_returns_a_scroll_per_enchant():
    user = await player()
    sid = scrolls_for("pickaxe")[0]
    enchant = REG.item(sid).scroll.enchant
    parts = {s: {"tier": 1, "trait": None} for s in PARTS}
    tool = await user.give_instance("tool_pickaxe_rookie", smith_id=user.id + 1000, parts=parts, quality="Crude")
    await user.set_enchant_level(tool.id, enchant, 1)
    await smithing.salvage(user, tool.id, registry=REG)
    assert (await user.items()).get(sid) == 1


async def test_remove_enchant_is_gated_by_level_and_returns_the_scroll():
    user = await player()
    sid = scrolls_for("pickaxe")[0]
    enchant = REG.item(sid).scroll.enchant
    tool = await smithed(user)
    await user.set_enchant_level(tool.id, enchant, 1)
    with pytest.raises(GameRuleError):
        await smithing.remove_enchant(user, tool.id, enchant, REG)
    await smithing.add_smithing_xp(user, User.level_to_xp(RULES.removal.enchant_unlock_level) + 50)
    await smithing.remove_enchant(user, tool.id, enchant, REG)
    assert not (await user.instance(tool.id)).enchants
    assert (await user.items()).get(sid) == 1


async def test_grant_tool_gives_finished_tool_without_using_parts():
    """Admin helper: a finished tool of one tier with chosen traits; fitting kinds only, distinct, within the cap."""
    user = await player()
    kind = "pickaxe"
    fit = traits_fitting(kind)[: RULES.max_traits]
    tool = await smithing.grant_tool(user, kind, 5, fit, quality="Fine")
    assert tool.quality == "Fine"
    assert [tool.parts[s]["tier"] for s in PARTS] == [5, 5, 5]
    assert [t for s in PARTS for t in smithing.part_traits(tool.parts[s])] == fit  # tier 5 parts keep two traits each
    assert smithing.tool_power(tool.parts, tool.quality, RULES) == RULES.tier_power(5) * 3 * RULES.quality("Fine").mult


async def test_grant_tool_rejects_bad_input():
    user = await player()
    fit = traits_fitting("sword")
    with pytest.raises(GameRuleError):
        await smithing.grant_tool(user, "spoon", 5)
    with pytest.raises(GameRuleError):
        await smithing.grant_tool(user, "sword", PART_TIERS + 1)
    with pytest.raises(GameRuleError):
        await smithing.grant_tool(user, "sword", 5, [fit[0], fit[0]])
    with pytest.raises(GameRuleError):
        await smithing.grant_tool(user, "sword", 5, ["not_a_trait"])
    with pytest.raises(GameRuleError):
        await smithing.grant_tool(user, "sword", 5, quality="Shiny")


# ---- 2b: the shared tier table and the 11 tool traits ---------------------------------------------------------
def test_there_are_eleven_tool_traits_three_generic_and_two_per_kind():
    kinds_of = {t.id: set(t.kinds) for t in RULES.trait_pool}
    assert len(kinds_of) == 11
    tool_kinds = {"pickaxe", "rod", "axe", "can"}
    assert sum(1 for k in kinds_of.values() if k == tool_kinds) == 3
    for kind in tool_kinds:
        assert sum(1 for k in kinds_of.values() if k == {kind}) == 2
    assert not any(k & {"sword", "bow", "staff", "shield"} for k in kinds_of.values())


async def test_tool_parts_keep_as_many_traits_as_their_tier_allows_and_the_tool_has_no_total_cap():
    user = await player(level=10)
    pool = [t.id for t in RULES.trait_pool]
    tier = 8
    keep = RULES.kept_count(tier)
    assert keep > 1
    ids, picks = {}, {}
    for slot in PARTS:
        part = await give_part(user, slot, tier, pool[:keep])
        ids[slot], picks[part.id] = part.id, pool[:keep]  # stacking: every part gives the same traits
    too_many = {ids["base"]: pool[: keep + 1]}
    with pytest.raises(GameRuleError):
        await smith_with(user, ids, picks=too_many, kind="can")
    wanted = [t for t in pool if "can" in RULES.trait(t).kinds][:keep]
    ids2 = {}
    picks = {}
    for slot in PARTS:
        part = await give_part(user, slot, tier, wanted)
        ids2[slot], picks[part.id] = part.id, wanted
    tool = await smith_with(user, ids2, picks=picks, kind="can")
    assert sum(len(smithing.part_traits(tool.parts[s])) for s in PARTS) == 3 * keep  # more than the old cap of three


async def test_a_signature_trait_only_fits_its_own_kind():
    user = await player(level=10)
    ids = await three_parts(user, traits=("vein_sense", None, None))
    with pytest.raises(GameRuleError):
        await smith_with(user, ids, picks={ids["base"]: "vein_sense"}, kind="axe")
    await smith_with(user, ids, picks={ids["base"]: "vein_sense"}, kind="pickaxe")


# ---- nits: every skill action drops a few, a weapon costs them ---------------------------------------------------------------------------
NIT = RULES.extras.nit


@pytest.mark.nits
def test_every_roll_drops_a_few_nits():
    for seed in range(20):
        found = smithing.roll_extras(random.Random(seed), REG)
        assert RULES.extras.nit_min <= found[NIT] <= RULES.extras.nit_max


@pytest.mark.nits
def test_nit_cost_by_tier_is_a_table_in_the_config():
    assert smithing.nit_cost((1, 1), REG) == 2 * RULES.nit_cost[0]
    assert smithing.nit_cost((3, 5), REG) == RULES.nit_cost[2] + RULES.nit_cost[4]
    assert all(a < b for a, b in zip(RULES.nit_cost, RULES.nit_cost[1:], strict=False))  # better parts cost more


async def test_a_weapon_takes_its_nits_and_a_tool_takes_none():
    user = await player()
    core, binding = await give_part(user, "core", 3), await give_part(user, "binding", 2)
    cost = smithing.nit_cost((3, 2), REG)
    await user.add_item(NIT, cost + 7)
    await smithing.smith_weapon(user, "sword", core.id, binding.id, {}, random.Random(0), registry=REG)
    assert await user.item_quantity(NIT) == 7
    await smith_with(user, await three_parts(user, (3, 3, 3)))
    assert await user.item_quantity(NIT) == 7


async def test_a_weapon_is_refused_when_nits_are_short_and_nothing_is_used_up():
    user = await player()
    core, binding = await give_part(user, "core", 4), await give_part(user, "binding", 4)
    cost = smithing.nit_cost((4, 4), REG)
    await user.add_item(NIT, cost - 1)
    with pytest.raises(GameRuleError, match="nits"):
        await smithing.smith_weapon(user, "sword", core.id, binding.id, {}, random.Random(0), registry=REG)
    assert await user.item_quantity(NIT) == cost - 1
    assert {core.id, binding.id} <= {i.id for i in await user.instances()}
