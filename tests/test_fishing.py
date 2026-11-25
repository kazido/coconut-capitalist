import datetime
from collections import Counter
from random import Random

import pytest

from cococap.registry import get_registry
from cococap.services import areas
from cococap.services import fishing as f
from cococap.services import mining
from cococap.services import shop
from cococap.services.equipment import EffectiveStats, effective_stats, equip
from cococap.services.party import Party
from cococap.user import User
from tests.conftest import set_columns

REG = get_registry()
RULES = REG.fishing
T0 = 1_000_000.0


def rod(power=3):
    return EffectiveStats(power=power, requirement=0, stats={"power": float(power)})


# a smithed rod: the starter template with three high-tier parts (the old upgrade chain is gone)
SMITHED = {"base": {"tier": 4, "trait": None}, "trim": {"tier": 4, "trait": None}}


async def give_rod(user, rod_name):
    if rod_name == "tool_rod_starter":
        return await user.give_instance(rod_name)
    return await user.give_instance("tool_rod_starter", parts=SMITHED, quality="Crude")


async def player(user_id=1, rod_name="tool_rod_starter"):
    user = await User.get(user_id)
    if rod_name:
        inst = await give_rod(user, rod_name)
        await equip(user, "fishing", inst.id)
    return user


def cast_of(fish_id="fish_cod", pattern=None, slips=0, wait=10.0, hooked=True):
    """A cast whose fish has bitten and (by default) been pulled up, so tests can go straight to reeling."""
    pattern = pattern or [f.LEFT, f.RIGHT, f.LEFT]
    return f.Cast(REG.item(fish_id), T0 + wait, T0 + wait + RULES.bite.window, list(pattern), slips, hooked=hooked)


# ---- the fish ---------------------------------------------------------------------------------------------------
def test_the_pool_is_rarest_first_ends_with_a_sure_catch_and_holds_only_fish():
    pool = f.fish_pool(REG)
    rates = [i.drop.rate for i in pool]
    assert rates == sorted(rates, reverse=True) and rates[-1] == 1
    assert all(i.category == "fish" for i in pool)
    assert all(i.sell_price > 0 and i.skill == "fishing" for i in pool)


def test_every_cast_catches_something_and_rarer_fish_are_rarer():
    rng, seen = Random(1), Counter()
    for _ in range(20_000):
        seen[f.roll_fish(rng, REG).id] += 1
    assert sum(seen.values()) == 20_000
    by_rarity = Counter()
    for fish_id, n in seen.items():
        by_rarity[REG.item(fish_id).rarity] += n
    assert by_rarity[1] > by_rarity[2] > by_rarity[3] > by_rarity[4] > by_rarity[5]
    assert seen["fish_cod"] > 0 and seen["fish_bass"] > 0


def test_a_cast_pays_about_what_it_should_at_starter_gear():
    """A guard against the payout drifting: the average catch's value, and so bits per minute, at a Starter Rod."""
    rng = Random(2)
    n = 40_000
    worth = sum(f.roll_fish(rng, REG).sell_price for _ in range(n)) / n
    assert 4_000 <= worth <= 7_000, worth  # (a single 450,000-bit mega shark in the 40,000 draws moves this by ~11, so the top has some room)
    power = REG.item("tool_rod_starter").tool.power
    seconds = sum(f.wait_seconds(power, RULES, rng) for _ in range(2000)) / 2000 + 1.5 * (RULES.reel.base_length + 2)
    assert 22 <= seconds <= 36, seconds  # a catch every ~25-30 seconds: about what mining and foraging pay per active minute


# ---- the rod ----------------------------------------------------------------------------------------------------
def test_a_stronger_rod_bites_sooner_but_never_instantly():
    mean = lambda p: sum(f.wait_seconds(p, RULES, Random(i)) for i in range(400)) / 400
    assert mean(1) > mean(3) > mean(8) > mean(18)
    assert all(f.wait_seconds(10_000, RULES, Random(i)) >= RULES.bite.wait_min * RULES.bite.min_wait_factor for i in range(50))
    assert all(RULES.bite.wait_min <= f.wait_seconds(1, RULES, Random(i)) <= RULES.bite.wait_max for i in range(50))


def test_rod_power_forgives_wrong_arrows():
    assert f.slips_allowed(3, RULES) == 0
    assert f.slips_allowed(RULES.reel.power_per_slip, RULES) == 1
    assert f.slips_allowed(18, RULES) == 2


def test_rarer_fish_take_longer_to_reel_in():
    lengths = [len(f.reel_pattern(r, RULES, Random(1))) for r in range(1, 8)]
    assert lengths == sorted(lengths) and lengths[0] == RULES.reel.base_length + 1 and len(set(lengths)) == 7
    assert set(f.reel_pattern(7, RULES, Random(1))) <= {f.LEFT, f.RIGHT}


# ---- a cast -----------------------------------------------------------------------------------------------------
def test_a_line_waits_then_bites_then_the_fish_gets_away_if_you_dawdle():
    cast = cast_of(hooked=False)
    assert cast.status(T0) == "waiting"
    assert cast.status(T0 + 10) == "bite"
    assert cast.status(T0 + 10 + RULES.bite.window) == "bite"
    assert cast.status(T0 + 10 + RULES.bite.window + 1) == "escaped"
    with pytest.raises(f.FishingError):
        cast.hook(T0 + 99)


def test_a_bite_only_lasts_six_seconds():
    assert RULES.bite.window == 6


def test_you_must_pull_up_the_line_before_you_can_reel():
    cast = cast_of(hooked=False)
    with pytest.raises(f.FishingError, match="biting"):
        cast.hook(T0 + 1)  # nothing yet
    with pytest.raises(f.FishingError, match="Pull up"):
        cast.press(f.LEFT, T0 + 11)  # it's biting, but the game doesn't start by itself
    assert cast.progress == 0 and not cast.hooked
    cast.hook(T0 + 11)
    assert cast.hooked and cast.status(T0 + 11) == "reeling"
    assert cast.press(f.LEFT, T0 + 11) == "ok"


def test_pulling_up_late_is_too_late():
    cast = cast_of(hooked=False)
    with pytest.raises(f.FishingError, match="got away"):
        cast.hook(T0 + 10 + RULES.bite.window + 0.1)
    assert cast.escaped


def test_pressing_the_right_arrows_in_order_lands_the_fish():
    cast = cast_of()
    assert [cast.press(a, T0 + 11) for a in (f.LEFT, f.RIGHT, f.LEFT)] == ["ok", "ok", "landed"]
    assert cast.status(T0 + 11) == "landed"
    with pytest.raises(f.FishingError, match="already landed"):
        cast.press(f.LEFT, T0 + 11)


def test_a_wrong_arrow_loses_the_fish_unless_the_rod_forgives_it():
    strict = cast_of()
    assert strict.press(f.RIGHT, T0 + 11) == "escaped" and strict.escaped
    kind = cast_of(slips=1)
    assert kind.press(f.RIGHT, T0 + 11) == "slip" and kind.progress == 0 and not kind.escaped
    assert kind.press(f.RIGHT, T0 + 11) == "escaped"  # the second slip is one too many


def test_once_you_are_reeling_the_clock_no_longer_loses_the_fish():
    cast = cast_of(hooked=False)
    cast.hook(T0 + 11)
    cast.press(f.LEFT, T0 + 11)
    assert cast.status(T0 + 10_000) == "reeling"  # only pulling up the line has a deadline


def test_casting_fixes_everything_up_front():
    first = f.cast_line(rod(3), Random(7), T0, REG)
    again = f.cast_line(rod(3), Random(7), T0, REG)
    assert (first.fish.id, first.bite_at, first.pattern) == (again.fish.id, again.bite_at, again.pattern)
    assert first.bite_at > T0 and first.expires_at == first.bite_at + RULES.bite.window
    assert sum(t != f.REEL for t in first.pattern) == RULES.reel.base_length + first.fish.rarity  # (plus Reel breaks)


# ---- paying out -------------------------------------------------------------------------------------------------
async def test_you_need_a_rod(db):
    user = await player(rod_name=None)
    with pytest.raises(f.FishingError, match="rod"):
        await f.rod_stats(user)


async def test_landing_a_fish_pays_once(db):
    user = await player()
    cast = cast_of("fish_salmon", slips=0)
    for arrow in cast.pattern:
        cast.press(arrow, T0 + 11)
    caught = await f.land(user, cast, REG)
    assert caught.xp == RULES.xp_per_catch and caught.fish.id == "fish_salmon"
    assert await user.item_quantity("fish_salmon") == 1
    skill = await user.skill("fishing")
    assert skill.xp == caught.xp and skill.stats.fish_caught == 1
    with pytest.raises(f.FishingError, match="already"):
        await f.land(user, cast, REG)
    assert await user.item_quantity("fish_salmon") == 1


async def test_an_unfinished_or_escaped_fish_pays_nothing(db):
    user = await player()
    with pytest.raises(f.FishingError):
        await f.land(user, cast_of(), REG)
    gone = cast_of()
    gone.press(f.RIGHT, T0 + 11)
    with pytest.raises(f.FishingError):
        await f.land(user, gone, REG)
    assert await user.item_quantity("fish_cod") == 0 and (await user.skill("fishing")).xp == 0


async def test_fishing_xp_is_boosted_in_a_party(db):
    user = await player(1)

    async def catch():
        cast = cast_of()
        for arrow in cast.pattern:
            cast.press(arrow, T0 + 11)
        return (await f.land(user, cast, REG)).xp

    base = await catch()
    party = await Party.create(1)
    await party.add_member(2)
    assert await catch() == round(base * (1 + REG.economy.party_xp_bonus_by_size[0]))


async def test_the_fish_stock_counts_fish_only_and_what_they_would_sell_for(db):
    user = await player()
    await user.add_item("fish_cod", 3)
    await user.add_item("fish_salmon", 1)
    await user.add_item("crop_apple", 5)  # not a fish
    haul = await f.stock(user, REG)
    assert haul.count == 4 and haul.worth == 3 * REG.item("fish_cod").sell_price + REG.item("fish_salmon").sell_price


# ---- starting out: tools cost money, and your first one equips itself -------------------------------------------
async def test_claiming_your_starter_tools_equips_them(db):
    user = await User.get(1)
    await shop.claim_starter_tools(user, REG)
    for skill in ("fishing", "foraging", "mining", "farming"):
        assert await user.equipped_instance(skill) is not None


async def test_starter_tools_are_free_not_for_sale(db):
    for item_id in ("tool_rod_starter", "tool_axe_starter", "tool_pickaxe_rookie", "tool_can_tin"):
        assert not REG.item(item_id).buyable


@pytest.mark.bare_hands
async def test_you_cannot_mine_without_a_pickaxe(db):
    user = await User.get(1)
    with pytest.raises(mining.MiningError, match="pickaxe"):
        await mining.start_run(user, Random(1))
    inst = await user.give_instance("tool_pickaxe_rookie")
    await equip(user, "mining", inst.id)
    assert (await mining.start_run(user, Random(1))).depth == 0


# ---- the screen -------------------------------------------------------------------------------------------------
class NoLuck(Random):
    """Ordinary dice, except no 1-in-N chance ever hits: no hallucinations, chests or surprise drops to flake a test."""

    def randint(self, a, b):
        return b


# ---- quests -----------------------------------------------------------------------------------------------------
DAY0 = 19_996 * f.DAY  # the start of a UTC day that is a Monday
Q = RULES.quests


async def level_up(user, level=Q.min_level):
    await user.add_xp("fishing", User.level_to_xp(level) + 1)
    assert User.xp_to_level((await user.skill("fishing")).xp) == level


async def catch(user, fish_id, now):
    cast = cast_of(fish_id)
    for arrow in cast.pattern:
        cast.press(arrow, T0 + 11)
    return await f.land(user, cast, REG, now=now)


def test_weeks_run_monday_to_sunday():
    assert f.week_of(DAY0) == f.week_of(DAY0 + 6.9 * f.DAY) != f.week_of(DAY0 + 7 * f.DAY)
    assert f.week_of(DAY0 - 1) != f.week_of(DAY0)


@pytest.mark.world
async def test_quests_open_in_slime_hill_so_a_new_player_has_them(db):
    user = await player()
    assert len(await f.quests(user, DAY0, REG)) > 0


async def test_you_get_a_quest_per_slot_each_asking_for_a_specific_fish_and_they_stay_put_all_period(db):
    user = await player()
    await level_up(user)
    first = await f.quests(user, DAY0, REG)
    assert [q.kind for q in first] == ["daily"] * len(Q.daily) + ["weekly"] * len(Q.weekly)
    for quest, slot in zip(first, [*Q.daily, *Q.weekly], strict=False):
        assert quest.fish.rarity == slot.rarity and slot.min_count <= quest.count <= slot.max_count
        assert quest.fish.id in {i.id for i in f.fish_pool(REG)}
    mult = {"daily": Q.daily_bits_multiplier, "weekly": Q.weekly_bits_multiplier}
    assert all(q.bits == round(q.fish.sell_price * q.count * mult[q.kind]) for q in first)
    assert all(q.xp == q.fish.rarity * q.count * Q.xp_per_rarity for q in first)
    assert "Catch" in first[0].text and first[0].fish.name in first[0].text
    assert [(q.fish.id, q.count) for q in await f.quests(user, DAY0 + 3600, REG)] == [(q.fish.id, q.count) for q in first]
    days = {tuple(q.fish.id for q in await f.quests(user, DAY0 + d * f.DAY, REG) if q.kind == "daily") for d in range(8)}
    assert len(days) > 1  # a different set on different days
    others = {tuple(q.fish.id for q in await f.quests(await level_up_player(uid), DAY0, REG)) for uid in range(10, 16)}
    assert len(others) > 1  # and different players get different fish


async def level_up_player(user_id):
    user = await player(user_id)
    await level_up(user)
    return user


async def test_the_two_common_slots_ask_for_different_fish_where_they_can(db):
    user = await player()
    await level_up(user)
    for day in range(30):
        commons = [q.fish.id for q in await f.quests(user, DAY0 + day * f.DAY, REG) if q.kind == "daily" and q.fish.rarity == 1]
        assert len(commons) == len(set(commons))


async def test_only_the_asked_for_fish_counts_and_finishing_pays_once(db):
    user = await player()
    await level_up(user)
    daily = next(q for q in await f.quests(user, DAY0, REG) if q.kind == "daily" and q.fish.rarity == 1)
    other = next(i.id for i in f.fish_pool(REG) if i.rarity == 1 and i.id != daily.fish.id)
    got = await catch(user, other, DAY0 + 5)
    assert not got.finished
    assert next(q for q in await f.quests(user, DAY0 + 6, REG) if q.index == daily.index and q.kind == "daily").progress == 0
    before, paid = user.purse, 0
    for _ in range(daily.count + 2):
        paid += (await catch(user, daily.fish.id, DAY0 + 10)).quest_bits
    await user.refresh()
    assert paid == daily.bits and user.purse == before + paid  # paid once, however many more you catch
    after = next(q for q in await f.quests(user, DAY0 + 20, REG) if q.index == daily.index and q.kind == "daily")
    assert after.done and (await user.skill("fishing")).stats.quests_completed >= 1


async def test_a_new_day_starts_fresh_but_the_week_carries_on_and_a_new_week_resets(db):
    user = await player()
    await level_up(user)
    weekly = next(q for q in await f.quests(user, DAY0, REG) if q.kind == "weekly")
    daily = next(q for q in await f.quests(user, DAY0, REG) if q.kind == "daily")
    await catch(user, weekly.fish.id, DAY0)
    await catch(user, daily.fish.id, DAY0)
    today, tomorrow = await f.quests(user, DAY0, REG), await f.quests(user, DAY0 + f.DAY, REG)
    assert any(q.progress or q.done for q in today if q.kind == "daily")
    assert not any(q.progress or q.done for q in tomorrow if q.kind == "daily")
    assert [(q.fish.id, q.progress) for q in tomorrow if q.kind == "weekly"] == [(q.fish.id, q.progress) for q in today if q.kind == "weekly"]
    assert not any(q.progress or q.done for q in await f.quests(user, DAY0 + 7 * f.DAY, REG))


async def test_quest_xp_is_added_on_top_of_the_catch(db):
    user = await player()
    await level_up(user)
    weekly = next(q for q in await f.quests(user, DAY0, REG) if q.kind == "weekly")
    before = (await user.skill("fishing")).xp
    got = None
    for _ in range(weekly.count):
        got = await catch(user, weekly.fish.id, DAY0)
    gained = (await user.skill("fishing")).xp - before
    assert got.finished and gained >= weekly.count * RULES.xp_per_catch + weekly.xp


# ---- more fish ---------------------------------------------------------------------------------------------------
def test_every_rarity_has_fish_and_the_rare_ones_exist():
    by_rarity = Counter(i.rarity for i in f.fish_pool(REG))
    assert set(by_rarity) == set(range(1, 8))
    assert by_rarity[7] >= 2 and by_rarity[6] >= 2 and by_rarity[5] >= 3
    assert all(i.category == "fish" for i in f.fish_pool(REG))


def test_rare_fish_really_can_be_caught_and_are_worth_the_wait():
    rng, seen = Random(5), Counter()
    for _ in range(200_000):
        seen[f.roll_fish(rng, REG).rarity] += 1
    assert all(seen[r] > 0 for r in range(1, 8))
    worth = {i.rarity: i.sell_price for i in f.fish_pool(REG)}
    assert worth[7] > worth[6] > worth[5] > worth[4] > worth[3] > worth[2]


# ---- things that come up with a catch -----------------------------------------------------------------------------
def test_coral_comes_up_now_and_then_but_only_with_a_catch():
    rng = Random(1)
    got = Counter()
    for _ in range(6000):
        got += f.catch_extras(rng, REG)
    assert {i for i in got if REG.item(i).category != "pet_food"} == {"material_coral_shard"} and 600 < got["material_coral_shard"] < 1400  # about 1 in 6
    assert {i for i in got if REG.item(i).category == "pet_food"} <= {"food_fish_flakes", "food_dried_squid", "food_sea_feast"}  # (and pet food)


async def test_landing_a_fish_can_bring_coral_with_it(db):
    class Lucky(Random):
        def randint(self, a, b):
            return 1  # every drop table hits

    user = await player()
    cast = cast_of()
    for arrow in cast.pattern:
        cast.press(arrow, T0 + 11)
    got = await f.land(user, cast, REG, now=T0, rng=Lucky(1))
    assert got.extras["material_coral_shard"] == 1 and await user.item_quantity("material_coral_shard") == 1


# ---- the pickaxe: the first upgrade is plain ore, later ones add a little from other skills ----------------------------------
async def test_a_harvest_can_bring_plant_fiber(db):
    from cococap.services import farming

    class Lucky(Random):
        def randint(self, a, b):
            return 1

        def random(self):
            return 0.0

    assert farming.harvest_extras(Lucky(1), REG, cycles=REG.farming.drop_cycles_per_roll)["material_plant_fiber"] == 1
    rng = Random(2)  # one stream for all rolls: a fresh Random(2) per call would repeat the same roll
    assert sum(farming.harvest_extras(rng, REG, cycles=REG.farming.drop_cycles_per_roll)["material_plant_fiber"] for _ in range(1000)) > 500


# ---- the collection book ----------------------------------------------------------------------------------------------
B = RULES.book


async def book_player(user_id=1, fish=None):
    user = await player(user_id)
    await user.add_xp("fishing", User.level_to_xp(1) + 1)
    for fish_id, quantity in (fish or {}).items():
        await user.add_item(fish_id, quantity)
    return user


def test_the_book_holds_common_to_super_rare_fish_only():
    book = f.book_fish(REG)
    assert {i.rarity for i in book} == set(range(1, B.max_rarity + 1)) and len(book) >= 8
    assert [i.rarity for i in book] == sorted(i.rarity for i in book)
    assert all(i.rarity <= B.max_rarity for i in book)


def test_each_book_level_needs_more_but_common_fish_grow_fastest():
    need = lambda level, rarity: f.book_need(level, rarity, RULES)
    assert [need(1, r) for r in range(1, 5)] == [B.need_base] * 4  # level 1: one of each
    assert [need(2, r) for r in range(1, 5)] == [5, 3, 1, 1]  # level 2: 5 common, 3 uncommon, 1 rare, 1 super rare
    for rarity in range(1, 5):
        assert [need(level, rarity) for level in range(1, 11)] == sorted(need(level, rarity) for level in range(1, 11))
    for level in range(2, 11):
        assert need(level, 1) > need(level, 2) > need(level, 3) >= need(level, 4)
    assert need(10, 1) > need(5, 1) > need(2, 1)


@pytest.mark.world
async def test_the_book_is_locked_until_the_twilight_desert(db):
    user = await player()
    with pytest.raises(f.FishingError, match="Twilight Desert"):
        await f.turn_in(user, "fish_cod", REG)


async def test_turning_in_fish_pays_a_bonus_and_fills_the_page(db):
    user = await book_player(fish={"fish_cod": 3})
    before_xp, before_bits = (await user.skill("fishing")).xp, user.purse
    done = await f.turn_in(user, "fish_cod", REG)
    assert done.quantity == B.need_base  # only as many as the page needs (level 1: one)
    assert done.bits == round(REG.item("fish_cod").sell_price * B.bits_per_sell * done.quantity)
    assert await user.item_quantity("fish_cod") == 3 - done.quantity  # the rest stay in the bag
    await user.refresh()
    assert user.purse == before_bits + done.bits and (await user.skill("fishing")).xp == before_xp + done.xp
    page = next(e for e in (await f.book(user, REG)).entries if e.fish.id == "fish_cod")
    assert page.done
    with pytest.raises(f.FishingError, match="already has"):
        await f.turn_in(user, "fish_cod", REG)


async def test_you_cannot_turn_in_fish_you_do_not_have_or_that_the_book_does_not_hold(db):
    user = await book_player()
    with pytest.raises(f.FishingError, match="don't have any"):
        await f.turn_in(user, "fish_cod", REG)
    await user.add_item("fish_marlin", 1)  # legendary: not in the personal book
    with pytest.raises(f.FishingError, match="no page"):
        await f.turn_in(user, "fish_marlin", REG)
    assert await user.item_quantity("fish_marlin") == 1


async def test_two_clicks_at_once_cannot_turn_in_more_than_the_page_needs(db):
    import asyncio

    user = await book_player(fish={"fish_cod": 5})
    results = await asyncio.gather(f.turn_in(user, "fish_cod", REG), f.turn_in(user, "fish_cod", REG), return_exceptions=True)
    assert sum(not isinstance(r, Exception) for r in results) == 1
    page = next(e for e in (await f.book(user, REG)).entries if e.fish.id == "fish_cod")
    assert page.given == page.need
    assert await user.item_quantity("fish_cod") == 5 - page.need  # nothing was eaten for nothing


async def test_a_full_book_can_be_finished_and_starts_over_a_level_up(db):
    user = await book_player(fish={i.id: 5 for i in f.book_fish(REG)})
    with pytest.raises(f.FishingError, match="isn't full"):
        await f.complete_book(user, REG)
    for item in f.book_fish(REG):
        await f.turn_in(user, item.id, REG)
    assert (await f.book(user, REG)).complete
    before = user.purse
    done = await f.complete_book(user, REG)
    await user.refresh()
    assert done.new_level == 2 and done.bits == B.completion_bits and user.purse >= before + done.bits
    again = await f.book(user, REG)
    assert again.level == 2 and not again.complete and all(e.given == 0 and e.need == f.book_need(2, e.fish.rarity, RULES) for e in again.entries)
    with pytest.raises(f.FishingError, match="isn't full"):
        await f.complete_book(user, REG)  # no double payout


async def test_the_book_stops_at_its_top_level(db):
    user = await book_player()
    await user.update_skill("fishing", lambda s: setattr(s.book, "level", B.max_level))
    await user.update_skill("fishing", lambda s: s.book.given.update(
        {i.id: f.book_need(B.max_level, i.rarity, RULES) for i in f.book_fish(REG)}))
    with pytest.raises(f.FishingError, match="highest level"):
        await f.complete_book(user, REG)


async def test_a_stale_second_click_gets_its_fish_back_when_the_page_filled_in_the_meantime(db, monkeypatch):
    user = await book_player(fish={"fish_cod": 5})
    stale = await f.book(user, REG)  # what the second click saw before the first one landed
    await f.turn_in(user, "fish_cod", REG)

    async def old_view(*_args, **_kwargs):
        return stale

    monkeypatch.setattr(f, "book", old_view)
    before = await user.item_quantity("fish_cod")
    with pytest.raises(f.FishingError, match="already has"):
        await f.turn_in(user, "fish_cod", REG)
    assert await user.item_quantity("fish_cod") == before  # nothing was eaten
    page = next(e for e in stale.entries if e.fish.id == "fish_cod")
    monkeypatch.undo()
    assert next(e for e in (await f.book(user, REG)).entries if e.fish.id == "fish_cod").given == page.need


# ---- treasure ------------------------------------------------------------------------------------------------------
T = RULES.treasure


class Lucky(Random):
    """Every 1-in-N roll hits, every chance succeeds."""

    def randint(self, a, b):
        return a  # the 1 in 1-in-N rolls, and the smallest sum of bits

    def random(self):
        return 0.0

    def choice(self, seq):
        return seq[min(7, len(seq) - 1)]  # every digit is a 7: the numbers are 7777


class LuckyButNoBoss(Lucky):
    """Lucky with hallucinations and chests, but no boss turns up."""

    def randint(self, a, b):
        return b if b == RULES.boss.odds else a


class Unlucky(Random):
    def randint(self, a, b):
        return b

    def random(self):
        return 0.999


def test_hallucinations_are_a_little_rarer_than_the_wiki_and_chests_match_them():
    assert T.hallucination_odds > 25  # the wiki says 1 in 25
    assert T.chest_odds == T.hallucination_odds
    assert T.code_length == 4 and T.attempts >= 1
    assert not any(loot.item.startswith("spirit_of") for loot in T.loot)  # spirits come from the shared extras roll now, in every skill


def test_a_chest_can_only_turn_up_while_a_hallucination_lasts():
    assert not f.cast_line(rod(), Lucky(1), T0, REG).chest
    assert f.cast_line(rod(), Lucky(1), T0, REG, armed=True).chest
    assert not f.cast_line(rod(), Unlucky(1), T0, REG, armed=True).chest
    chest = f.cast_line(rod(), Lucky(1), T0, REG, armed=True)
    assert chest.attempts_left == T.attempts


def test_a_chest_is_hooked_like_a_fish_but_then_wants_numbers_not_arrows():
    chest = f.cast_line(rod(), Lucky(1), T0, REG, armed=True)
    assert chest.status(chest.bite_at + 1) == "bite"  # looks exactly like any bite
    chest.hook(chest.bite_at + 1)
    assert chest.status(chest.bite_at + 1) == "chest"
    with pytest.raises(f.FishingError, match="chest"):
        chest.press(f.LEFT, chest.bite_at + 1)


async def test_a_catch_can_trigger_a_hallucination_and_only_one_at_a_time(db):
    user = await player()
    cast = cast_of()
    for arrow in cast.pattern:
        cast.press(arrow, T0 + 11)
    got = await f.land(user, cast, REG, now=T0, rng=Lucky(1))
    assert got.hallucination and len(got.hallucination) == T.code_length and got.hallucination.isdigit()
    state = (await user.skill("fishing")).treasure
    assert state.code == got.hallucination and state.armed_until == T0 + T.armed_minutes * 60
    assert await f.chests_possible(user, T0 + 60) and not await f.chests_possible(user, T0 + T.armed_minutes * 60 + 1)
    again = cast_of()
    for arrow in again.pattern:
        again.press(arrow, T0 + 11)
    second = await f.land(user, again, REG, now=T0 + 30, rng=Lucky(2))
    assert second.hallucination is None and (await user.skill("fishing")).treasure.code == got.hallucination
    quiet = cast_of()
    for arrow in quiet.pattern:
        quiet.press(arrow, T0 + 11)
    other = await player(2)
    assert (await f.land(other, quiet, REG, now=T0, rng=Unlucky(1))).hallucination is None


async def armed_chest(user, code="4815"):
    await user.update_skill("fishing", lambda s: setattr(s, "treasure", __import__("cococap.models.skills.fishing", fromlist=["x"]).TreasureState(code=code, armed_until=T0 + 600)))
    chest = f.cast_line(rod(), Lucky(1), T0, REG, armed=True)
    chest.hook(chest.bite_at + 1)
    return chest


async def test_the_right_numbers_open_the_chest_once_and_pay(db):
    user = await player()
    chest = await armed_chest(user)
    before = user.purse
    opened = await f.open_chest(user, chest, "4 8 1 5", Lucky(3), chest.bite_at + 2, REG)
    await user.refresh()
    assert opened.opened and T.bits_min <= opened.bits <= T.bits_max and user.purse == before + opened.bits
    rarest = T.loot[-1].item
    assert opened.items["material_coral_shard"] >= 2 and opened.items[rarest] >= 1  # a lucky chest has everything
    held = await user.item_quantity(rarest)
    skill = await user.skill("fishing")
    assert skill.stats.treasures_found == 1 and skill.treasure.code == "" and skill.xp >= T.xp
    with pytest.raises(f.FishingError, match="no chest"):
        await f.open_chest(user, chest, "4815", Lucky(3), chest.bite_at + 3, REG)
    assert await user.item_quantity(rarest) == held  # not paid twice


async def test_wrong_numbers_cost_a_try_and_too_many_sink_the_chest(db):
    user = await player()
    chest = await armed_chest(user)
    for tries_left in range(T.attempts - 1, 0, -1):
        tried = await f.open_chest(user, chest, "0000", Lucky(3), chest.bite_at + 2, REG)
        assert not tried.opened and not tried.sunk and tried.attempts_left == tries_left
    last = await f.open_chest(user, chest, "1111", Lucky(3), chest.bite_at + 2, REG)
    assert last.sunk and not last.opened and chest.escaped
    assert (await user.skill("fishing")).treasure.code == ""  # the hallucination is spent
    assert await user.get_bits() == user.purse and await user.item_quantity("material_coral_shard") == 0
    with pytest.raises(f.FishingError, match="no chest"):
        await f.open_chest(user, chest, "4815", Lucky(3), chest.bite_at + 3, REG)


async def test_the_numbers_cannot_be_guessed_after_they_are_used_up(db):
    user = await player()
    chest = await armed_chest(user)
    await user.update_skill("fishing", lambda s: setattr(s.treasure, "code", ""))  # e.g. opened by another click
    gone = await f.open_chest(user, chest, "4815", Lucky(3), chest.bite_at + 2, REG)
    assert gone.sunk and not gone.opened


async def test_the_second_book_asks_for_more_common_fish_than_rare_ones(db):
    user = await book_player(fish={i.id: 10 for i in f.book_fish(REG)})
    for item in f.book_fish(REG):
        await f.turn_in(user, item.id, REG)
    await f.complete_book(user, REG)
    second = await f.book(user, REG)
    needs = {e.fish.rarity: e.need for e in second.entries}
    assert needs == {1: 5, 2: 3, 3: 1, 4: 1}
    assert not second.complete
    common = next(e for e in second.entries if e.fish.rarity == 1)
    done = await f.turn_in(user, common.fish.id, REG)
    assert done.quantity == 5  # the page takes five, not one
    assert await user.item_quantity(common.fish.id) == 10 - 1 - 5  # one went in at level 1, five now


# ---- not losing the fish to lag ---------------------------------------------------------------------------------------
def laggy_cast(**kw):
    cast = cast_of(hooked=False, **kw)
    cast.grace, cast.echo_window = RULES.bite.grace, RULES.reel.echo_window
    return cast


def test_a_laggy_click_in_the_quiet_grace_still_lands_the_fish():
    cast = laggy_cast()
    late = T0 + 10 + RULES.bite.window + RULES.bite.grace - 0.1
    cast.hook(late)  # past the six seconds, inside the grace
    assert cast.hooked and cast.status(late) == "reeling"


def test_a_click_that_was_made_in_time_saves_a_fish_the_bot_already_wrote_off():
    cast = laggy_cast()
    assert cast.status(T0 + 10 + RULES.bite.window + RULES.bite.grace + 1) == "escaped" and cast.timed_out
    assert cast.salvage(T0 + 10 + RULES.bite.window - 1)  # the click itself was made in the window
    assert cast.hooked and not cast.escaped and cast.status(T0 + 99) == "reeling"


def test_a_click_that_really_was_late_does_not_save_it():
    cast = laggy_cast()
    cast.status(T0 + 100)
    assert not cast.salvage(T0 + 10 + RULES.bite.window + RULES.bite.grace + 0.5)
    assert not cast.salvage(T0 + 5)  # nor one from before it bit
    assert cast.escaped


def test_a_fish_lost_to_a_wrong_arrow_cannot_be_salvaged():
    cast = cast_of(hooked=True)
    cast.press(f.RIGHT, T0 + 11)  # wrong (the pattern starts with LEFT) and no slips: it escapes
    assert cast.escaped and not cast.timed_out and not cast.salvage(T0 + 11)


def test_pressing_the_arrow_you_just_pressed_again_is_ignored_when_it_is_a_repeat():
    cast = cast_of(pattern=[f.LEFT, f.RIGHT, f.LEFT])
    cast.echo_window = 2.0
    assert cast.press(f.LEFT, T0 + 11) == "ok"
    assert cast.press(f.LEFT, T0 + 11.5) == "echo"  # the panel was slow to show the first press
    assert cast.progress == 1 and not cast.escaped and cast.slips_left == 0
    assert cast.press(f.RIGHT, T0 + 12) == "ok"  # and the game carries on


def test_a_real_mistake_is_still_a_mistake():
    cast = cast_of(pattern=[f.LEFT, f.RIGHT, f.LEFT])
    cast.echo_window = 2.0
    cast.press(f.LEFT, T0 + 11)
    assert cast.press(f.LEFT, T0 + 14) == "escaped"  # the same arrow, but much later: it was a real slip
    other = cast_of(pattern=[f.LEFT, f.RIGHT, f.LEFT])
    other.echo_window = 2.0
    assert other.press(f.RIGHT, T0 + 11) == "escaped"  # nothing was pressed before: not an echo
    third = cast_of(pattern=[f.LEFT, f.LEFT, f.RIGHT])
    third.echo_window = 2.0
    third.press(f.LEFT, T0 + 11)
    third.press(f.LEFT, T0 + 11.2)  # a genuine second left, as the pattern asks
    assert third.press(f.LEFT, T0 + 11.4) == "echo" and third.progress == 2


def clicked(inter, at):
    inter.created_at = datetime.datetime.fromtimestamp(at, datetime.timezone.utc)


# ---- record fish ------------------------------------------------------------------------------------------------------
def test_every_fish_has_a_size_range_and_catches_vary_within_it():
    for fish in f.fish_pool(REG):
        assert fish.size is not None and fish.size.min < fish.size.max
        sizes = [f.roll_size(fish, Random(i)) for i in range(300)]
        assert min(sizes) >= fish.size.min and max(sizes) <= fish.size.max
        assert len(set(sizes)) > 100 and sum(sizes) / 300 < fish.size.min + 0.42 * (fish.size.max - fish.size.min)  # mostly smaller, a few giants


def test_a_cast_fixes_its_size_up_front():
    first = f.cast_line(rod(3), Random(7), T0, REG)
    again = f.cast_line(rod(3), Random(7), T0, REG)
    assert first.size == again.size and first.fish.size.min <= first.size <= first.fish.size.max


async def test_your_biggest_catch_of_each_fish_is_kept_and_beating_it_pays_xp(db):
    user = await player()
    first = cast_of("fish_cod")
    first.size = 50.0
    for arrow in first.pattern:
        first.press(arrow, T0 + 11)
    got = await f.land(user, first, REG, now=T0)
    assert got.size == 50 and got.personal_best  # the first of a fish is a best
    assert (await user.skill("fishing")).records == {"fish_cod": 50.0}
    xp_after_first = (await user.skill("fishing")).xp
    smaller = cast_of("fish_cod")
    smaller.size = 40.0
    for arrow in smaller.pattern:
        smaller.press(arrow, T0 + 11)
    small = await f.land(user, smaller, REG, now=T0)
    assert not small.personal_best and (await user.skill("fishing")).records["fish_cod"] == 50.0
    bigger = cast_of("fish_cod")
    bigger.size = 90.0
    for arrow in bigger.pattern:
        bigger.press(arrow, T0 + 11)
    assert (await f.land(user, bigger, REG, now=T0)).personal_best
    assert (await user.skill("fishing")).records["fish_cod"] == 90.0 and (await user.skill("fishing")).xp > xp_after_first


async def test_the_biggest_fish_on_the_server_is_a_record_that_pays_and_names_the_old_holder(db):
    alice, bob = await player(1), await player(2)
    await alice.set_name("Alice")
    await bob.set_name("Bob")

    async def land_size(user, size, fish="fish_salmon"):
        cast = cast_of(fish)
        cast.size = size
        for arrow in cast.pattern:
            cast.press(arrow, T0 + 11)
        return await f.land(user, cast, REG, now=T0)

    first = await land_size(alice, 80.0)
    assert first.server_record and first.record_holder is None
    assert first.record_bits == round(REG.item("fish_salmon").sell_price * RULES.records.server_bits_multiplier)
    smaller = await land_size(bob, 70.0)
    assert smaller.personal_best and not smaller.server_record and smaller.record_bits == 0  # his best, not the server's
    before = bob.purse
    beaten = await land_size(bob, 95.0)
    await bob.refresh()
    assert beaten.server_record and beaten.record_holder == "Alice" and bob.purse >= before + beaten.record_bits
    assert (await f.server_records())["fish_salmon"] == {"size": 95.0, "uid": 2, "name": "Bob"}
    tie = await land_size(alice, 95.0)
    assert not tie.server_record  # you have to beat it, not match it


# ---- bosses ---------------------------------------------------------------------------------------------------------
BOSS = RULES.boss


def test_a_boss_is_rarer_than_a_fish_and_takes_a_long_reel():
    assert BOSS.odds >= 40 and BOSS.length == 15
    assert BOSS.bits_min < BOSS.bits_max and BOSS.loot[0].chance == 1.0
    assert BOSS.length > max(len(f.reel_pattern(i.rarity, RULES, Random(1))) for i in f.fish_pool(REG))  # longer than any fish


def test_now_and_then_a_cast_is_a_boss_with_a_fifteen_arrow_reel_and_a_name():
    boss = f.cast_line(rod(), Lucky(1), T0, REG)
    assert boss.boss in {b.name for b in BOSS.bosses} and sum(t != f.REEL for t in boss.pattern) == BOSS.length and not boss.chest
    assert not f.cast_line(rod(), Unlucky(1), T0, REG).boss
    hits = sum(bool(f.cast_line(rod(), Random(i), T0, REG).boss) for i in range(6000))
    assert 0.5 * 6000 / BOSS.odds < hits < 1.6 * 6000 / BOSS.odds


def test_a_chest_beats_a_boss_when_both_come_up_and_a_boss_bites_like_any_fish():
    armed = f.cast_line(rod(), Lucky(1), T0, REG, armed=True)
    assert armed.chest and not armed.boss
    boss = f.cast_line(rod(), Lucky(1), T0, REG)
    assert boss.status(boss.bite_at + 1) == "bite"  # nothing gives it away
    boss.hook(boss.bite_at + 1)
    assert boss.status(boss.bite_at + 1) == "reeling"


async def test_a_boss_pays_a_pile_and_no_fish_and_only_once(db):
    user = await player()
    boss = f.cast_line(rod(), Lucky(1), T0, REG)
    boss.hook(boss.bite_at + 1)
    with pytest.raises(f.FishingError, match="isn't beaten"):
        await f.defeat_boss(user, boss, Lucky(2), REG)
    for arrow in list(boss.truth):
        boss.press(arrow, boss.bite_at + 2)
    with pytest.raises(f.FishingError, match="boss, not a fish"):
        await f.land(user, boss, REG, now=T0)  # a boss is not a fish
    before = user.purse
    won = await f.defeat_boss(user, boss, Lucky(2), REG)
    await user.refresh()
    assert won.name == boss.boss and won.bits == BOSS.bits_min and user.purse == before + won.bits
    assert won.items["material_coral_shard"] == BOSS.loot[0].min and won.items["fish_sturgeon"] == 1  # a lucky boss pays everything
    assert await user.item_quantity("fish_sturgeon") == 1
    assert await user.item_quantity(boss.fish.id) == won.items[boss.fish.id]  # no fish of its own: only what the loot gave
    skill = await user.skill("fishing")
    assert skill.stats.bosses_beaten == 1 and skill.stats.fish_caught == 0 and skill.xp >= BOSS.xp
    assert skill.stats.bosses == {boss.boss: 1} and skill.stats.caught == {}  # the Bestiary counts the boss by name, and no fish
    with pytest.raises(f.FishingError, match="already"):
        await f.defeat_boss(user, boss, Lucky(2), REG)


async def test_a_real_fish_is_not_a_boss(db):
    user = await player()
    with pytest.raises(f.FishingError, match="isn't a boss"):
        await f.defeat_boss(user, cast_of(), Lucky(1), REG)


# ---- waters -----------------------------------------------------------------------------------------------------------
WATERS = RULES.waters


def test_waters_open_in_order_and_every_fish_has_a_home():
    fixed = {loc.id for loc in REG.locations["fishing"] if loc.fixed}
    levels = [f.water_level(REG, w.id) for w in WATERS if w.id in fixed]  # (rotating-pool waters keep the ladder level of their place)
    assert levels == sorted(levels) and levels[0] == 1
    assert [w.id for w in WATERS] == [loc.id for loc in REG.locations["fishing"]]  # one water per location, in order
    assert [w.wait_multiplier for w in WATERS] == sorted(w.wait_multiplier for w in WATERS)
    in_some_water = {fish_id for w in WATERS for fish_id in w.fish}
    assert in_some_water == {i.id for i in f.fish_pool(REG)}  # nothing is uncatchable, nothing is homeless


def test_each_water_only_gives_its_own_fish_and_rarest_first():
    for water in WATERS:
        seen = {f.roll_fish(Random(i), REG, water).id for i in range(4000)}
        assert seen <= set(water.fish) and len(seen) >= 3, water.id
    deep = f.water_by_id(REG, "deep_sea")
    assert "fish_cod" not in {f.roll_fish(Random(i), REG, deep).id for i in range(2000)}


def test_deeper_water_pays_more_per_cast_and_takes_longer_to_bite():
    def worth(water, n=30_000):
        rng = Random(3)
        return sum(f.roll_fish(rng, REG, water).sell_price for _ in range(n)) / n

    averages = [worth(w) for w in WATERS]
    assert averages == sorted(averages) and averages[-1] > 3 * averages[0], averages
    assert 2_000 < averages[0] < 5_000  # the starting water is a gentle start
    def mean_wait(water):
        return sum(f.cast_line(rod(), Random(i), 0, REG, water=water).bite_at for i in range(600)) / 600

    assert mean_wait(WATERS[-1]) / mean_wait(WATERS[0]) == pytest.approx(WATERS[-1].wait_multiplier, rel=0.06)


def test_quests_and_community_goals_only_ask_for_fish_from_the_first_waters():
    pool = {i.id for i in f.quest_pool(REG)}
    first = {fish_id for w in WATERS if f.water_level(REG, w.id) <= RULES.quests.min_level for fish_id in w.fish}
    assert pool == first and "fish_marlin" not in pool and "fish_tuna" not in pool
    for slot in (*RULES.quests.daily, *RULES.quests.weekly, *[s for s in RULES.community.monthly if s.kind == "fish"]):
        assert any(REG.item(i).rarity == slot.rarity for i in pool), slot
    from cococap.services import fishing_community as c

    for period in range(400, 460):
        assert all(q[0].id in pool for kind in ("daily", "weekly") for q in f._chosen(kind, 1, period, REG))
        assert next(g for g in c.goals(period, REG) if g.slot.kind == "fish").fish.id in pool


# ---- a reel with more to it: breaks and mystery arrows --------------------------------------------------------------------
RL = RULES.reel


def fish_of(rarity, tell=None):
    return next(i for i in f.fish_pool(REG) if i.rarity == rarity and (tell is None or (i.reel and i.reel.tell == tell)))


def test_easy_fish_are_plain_arrows_and_tougher_ones_make_you_stop_and_reel():
    shown, actual = f.build_reel(fish_of(1), RULES, Random(1))
    assert f.REEL not in shown and f.MYSTERY not in shown and len(shown) == RL.base_length + 1
    seen, ends, many = set(), False, False
    for seed in range(300):
        for rarity in range(RL.break_from_rarity, 8):
            fish = fish_of(rarity)
            shown, actual = f.build_reel(fish, RULES, Random(seed))
            assert len(shown) == RL.base_length + rarity  # a Reel replaces an arrow, it never adds a step
            assert shown == actual or all(s == a or s == f.MYSTERY for s, a in zip(shown, actual, strict=True))
            if fish.reel is None:
                continue
            seen.add(shown.count(f.REEL))
            ends |= shown[0] == f.REEL or shown[-1] == f.REEL
            many |= shown.count(f.REEL) > 1
            for i, step in enumerate(shown):  # a Reel never takes a ❓ or an arrow a ❓ is worked out from
                if step == f.MYSTERY:
                    assert actual[i] != f.REEL
                    if fish.reel.tell in ("last", "opposite"):
                        assert actual[i - 1] != f.REEL
                    if fish.reel.tell == "first":
                        assert actual[0] != f.REEL
    assert ends and many  # first/last arrows can be Reels, and there is no cap of one


def test_only_the_toughest_fish_hide_arrows_and_more_of_them_the_rarer_they_are():
    assert RL.mystery_from_rarity == 4
    for rarity in range(1, 4):
        assert f.MYSTERY not in f.build_reel(fish_of(rarity), RULES, Random(3))[0]
    for rarity in range(4, 8):
        shown, actual = f.build_reel(fish_of(rarity), RULES, Random(3))
        fish = fish_of(rarity)
        most = rarity - RL.mystery_from_rarity + 1
        assert shown.count(f.MYSTERY) == most
        assert shown.index(f.MYSTERY) > 0 and next(a for a, t in zip(shown, actual, strict=True) if a == f.MYSTERY) is not None
        assert all(t in (f.LEFT, f.RIGHT, f.REEL) for t in actual)  # what is really wanted is never a ❓
        assert [s for s in shown if s != f.MYSTERY] == [t for s, t in zip(shown, actual, strict=True) if s != f.MYSTERY]


def test_reels_really_vary_from_cast_to_cast():
    shapes = {tuple(f.build_reel(fish_of(5), RULES, Random(i))[0]) for i in range(60)}
    assert len(shapes) > 50
    layouts = {tuple(s == f.REEL for s in f.build_reel(fish_of(6), RULES, Random(i))[0]) for i in range(60)}
    assert len(layouts) > 10  # the breaks land in different places too


def test_every_super_rare_or_better_fish_has_a_tell_and_both_kinds_exist():
    tells = {i.id: i.reel.tell for i in f.fish_pool(REG) if i.rarity >= RL.mystery_from_rarity}
    assert all(i.reel is not None for i in f.fish_pool(REG) if i.rarity >= RL.mystery_from_rarity)
    assert {"left", "right", "last", "first", "opposite"} == set(tells.values())
    assert all(i.reel is None for i in f.fish_pool(REG) if i.rarity < RL.mystery_from_rarity)


@pytest.mark.parametrize("tell", ["left", "right", "last", "first", "opposite"])
def test_a_learnable_tell_always_does_the_same_thing(tell):
    fish = next(i for i in f.fish_pool(REG) if i.reel and i.reel.tell == tell)
    for seed in range(80):
        shown, actual = f.build_reel(fish, RULES, Random(seed))
        arrows = [a for a in actual if a != f.REEL]
        shown_arrows = [a for a in shown if a != f.REEL]
        for i, s in enumerate(shown_arrows):
            if s != f.MYSTERY:
                continue
            before = arrows[i - 1]
            expected = {"left": f.LEFT, "right": f.RIGHT, "last": before, "first": arrows[0], "opposite": f.RIGHT if before == f.LEFT else f.LEFT}[tell]
            assert arrows[i] == expected


def test_a_player_can_work_out_every_learnable_tell_from_a_few_catches():
    """The field notes are enough: after a handful of ❓s exactly one rule fits what was seen."""
    rules = {"left": lambda b, first: f.LEFT, "right": lambda b, first: f.RIGHT, "last": lambda b, first: b, "first": lambda b, first: first,
             "opposite": lambda b, first: f.RIGHT if b == f.LEFT else f.LEFT}
    for tell in ("left", "right", "last", "first", "opposite"):
        fish = next(i for i in f.fish_pool(REG) if i.reel and i.reel.tell == tell)
        notes = []
        for seed in range(6):  # six casts
            cast = f.cast_line(rod(), Random(seed), 0, REG)
            shown, actual = f.build_reel(fish, RULES, Random(seed))
            arrows = [a for a in actual if a != f.REEL]
            for i, s in enumerate([a for a in shown if a != f.REEL]):
                if s == f.MYSTERY:
                    notes.append(f"{arrows[i - 1]}>{arrows[i]}|{arrows[0]}")
            assert cast
        fits = [name for name, rule in rules.items() if all(rule(n[0], n[4]) == n[2] for n in notes)]
        assert fits == [tell], (tell, notes, fits)


def test_a_boss_has_breaks_but_no_hidden_arrows():
    boss = f.cast_line(rod(), Lucky(1), T0, REG)
    assert boss.boss and f.MYSTERY not in boss.pattern and len(boss.pattern) == BOSS.length


# ---- pressing the new steps -------------------------------------------------------------------------------------------------
def tricky_cast(pattern, truth, slips=0):
    cast = cast_of(pattern=pattern, slips=slips)
    cast.truth = truth
    return cast


def test_a_reel_step_wants_the_reel_button_and_an_arrow_step_does_not_accept_it():
    cast = tricky_cast([f.LEFT, f.REEL, f.RIGHT], [f.LEFT, f.REEL, f.RIGHT])
    assert cast.press(f.LEFT, T0 + 11) == "ok"
    assert cast.press(f.LEFT, T0 + 20) == "escaped"  # an arrow where a Reel was wanted
    fresh = tricky_cast([f.LEFT, f.REEL, f.RIGHT], [f.LEFT, f.REEL, f.RIGHT])
    fresh.press(f.LEFT, T0 + 11)
    assert fresh.press(f.REEL, T0 + 12) == "ok" and fresh.press(f.RIGHT, T0 + 13) == "landed"
    wrong = tricky_cast([f.LEFT, f.RIGHT], [f.LEFT, f.RIGHT])
    wrong.press(f.LEFT, T0 + 11)
    assert wrong.press(f.REEL, T0 + 20) == "escaped"  # Reel where an arrow was wanted


def test_a_mystery_arrow_is_secretly_an_arrow_and_pressing_it_teaches_you_what_it_was():
    cast = tricky_cast([f.LEFT, f.MYSTERY, f.RIGHT], [f.LEFT, f.RIGHT, f.RIGHT])
    assert cast.next_arrow == f.LEFT
    cast.press(f.LEFT, T0 + 11)
    assert cast.next_arrow == f.RIGHT and cast.pattern[1] == f.MYSTERY  # shown as ❓, wanted as ►
    assert cast.press(f.RIGHT, T0 + 12) == "ok" and cast.reveals == [(f.LEFT, f.RIGHT, f.LEFT)]
    assert cast.press(f.RIGHT, T0 + 13) == "landed"


def test_a_wrong_guess_at_a_mystery_still_shows_you_the_answer_but_only_once():
    cast = tricky_cast([f.LEFT, f.MYSTERY, f.RIGHT], [f.LEFT, f.RIGHT, f.RIGHT], slips=2)
    cast.press(f.LEFT, T0 + 11)
    assert cast.press(f.LEFT, T0 + 20) == "slip" and cast.reveals == [(f.LEFT, f.RIGHT, f.LEFT)]  # wrong, but now you know
    assert cast.press(f.LEFT, T0 + 30) == "slip" and len(cast.reveals) == 1  # guessing again learns nothing new
    assert cast.press(f.RIGHT, T0 + 31) == "ok"


def test_a_double_press_on_a_mystery_does_not_count_as_learning_twice():
    cast = tricky_cast([f.RIGHT, f.MYSTERY, f.LEFT], [f.RIGHT, f.RIGHT, f.LEFT])
    cast.echo_window = 2.0
    cast.press(f.RIGHT, T0 + 11)
    assert cast.press(f.RIGHT, T0 + 11.5) == "ok" and len(cast.reveals) == 1  # this one is the real answer to the ❓
    assert cast.press(f.RIGHT, T0 + 11.8) == "echo" and len(cast.reveals) == 1


async def test_landing_a_fish_writes_what_its_mystery_was_in_the_field_notes(db):
    user = await player()
    cast = tricky_cast([f.LEFT, f.MYSTERY, f.RIGHT], [f.LEFT, f.RIGHT, f.RIGHT])
    cast.fish = REG.item("fish_pufferfish")
    for step in cast.truth:
        cast.press(step, T0 + 11)
    got = await f.land(user, cast, REG, now=T0)
    assert got.reveals == ((f.LEFT, f.RIGHT, f.LEFT),)
    assert (await user.skill("fishing")).notes == {"fish_pufferfish": [f"{f.LEFT}>{f.RIGHT}|{f.LEFT}"]}


async def test_a_fish_that_got_away_still_teaches_you_and_the_notes_stay_short(db):
    user = await player()
    cast = tricky_cast([f.LEFT, f.MYSTERY], [f.LEFT, f.LEFT])
    cast.fish = REG.item("fish_moray_eel")
    cast.press(f.LEFT, T0 + 11)
    assert cast.press(f.RIGHT, T0 + 12) == "escaped"
    await f.note_tells(user, cast)
    assert (await user.skill("fishing")).notes == {"fish_moray_eel": [f"{f.LEFT}>{f.LEFT}|{f.LEFT}"]}
    for i in range(30):
        again = tricky_cast([f.LEFT, f.MYSTERY], [f.LEFT, f.RIGHT])
        again.fish = REG.item("fish_moray_eel")
        again.press(f.LEFT, T0 + 11)
        again.press(f.RIGHT, T0 + 12)
        await f.note_tells(user, again)
    assert len((await user.skill("fishing")).notes["fish_moray_eel"]) == f.NOTES_KEPT


async def test_a_chests_xp_grows_with_your_level_but_never_drops_below_the_floor(db):
    async def open_one(user_id, level):
        user = await player(user_id)
        if level > 1:
            await user.add_xp("fishing", User.level_to_xp(level) + 1)
        chest = await armed_chest(user)
        before = (await user.skill("fishing")).xp
        got = await f.open_chest(user, chest, "4815", Lucky(3), chest.bite_at + 2, REG)
        return got.xp, (await user.skill("fishing")).xp - before, before

    low, low_gain, _ = await open_one(1, 1)
    mid, mid_gain, mid_before = await open_one(2, 10)
    high, high_gain, high_before = await open_one(3, 30)
    assert low == low_gain >= T.xp  # a new angler still gets the floor
    assert mid == mid_gain and high == high_gain and low < mid < high
    _, needed = User.xp_for_next_level(high_before)
    assert high == round(needed * T.xp_level_fraction)  # a quarter of the level you are on
    assert high > 5 * T.xp  # and it is worth something at level 30
    assert mid_before < high_before


# ---- surprises in the reel: Reel steps that turn up, a window of steps, and the fish you can see ---------------------------
def reel_cast(pattern, decoys=None, truth=None, modifiers=(), progress=0, boss=""):
    cast = cast_of(pattern=pattern, hooked=True)
    cast.truth = truth or list(pattern)
    cast.decoys = decoys or []
    cast.modifiers, cast.progress, cast.boss = list(modifiers), progress, boss
    return cast


def test_a_reel_step_looks_like_an_ordinary_arrow_until_you_reach_it():
    cast = reel_cast([f.LEFT, f.REEL, f.RIGHT, f.REEL], decoys=["", f.RIGHT, "", f.LEFT])
    assert [cast.display(i) for i in range(4)] == [f.LEFT, f.RIGHT, f.RIGHT, f.LEFT]  # no sign of a Reel anywhere yet
    cast.press(f.LEFT, T0 + 11)
    assert cast.display(1) == f.REEL  # it turns into the Reel symbol the moment you get to it
    assert cast.display(3) == f.LEFT  # the later one is still hidden
    cast.press(f.REEL, T0 + 12)
    cast.press(f.RIGHT, T0 + 13)
    assert cast.display(3) == f.REEL
    assert cast.display(1) == f.REEL  # and what you have done stays as it was


def test_every_reel_in_a_real_cast_has_a_decoy_arrow_and_pressing_the_decoy_is_wrong():
    cast = f.cast_line(rod(), Random(11), 0, REG, water=f.water_by_id(REG, "deep_sea"))
    reels = [i for i, step in enumerate(cast.pattern) if step == f.REEL]
    assert reels and all(cast.decoys[i] in (f.LEFT, f.RIGHT) for i in reels)
    assert all(cast.display(i) != f.REEL for i in reels if i > cast.progress)
    cast.hook(cast.bite_at + 1)
    for index, step in enumerate(cast.truth):
        if step == f.REEL:  # arrive at a reel: it has turned, and an arrow is now the wrong thing to press
            assert cast.display(index) == f.REEL
            assert cast.press(f.LEFT, cast.bite_at + 20) in ("escaped", "slip")  # (well after the last press, so it isn't an echo)
            return
        cast.press(step, cast.bite_at + 2)


# ---- bosses with a twist ----------------------------------------------------------------------------------------------------------
def boss_with(modifier):
    entry = next(b for b in BOSS.bosses if modifier in b.modifiers)
    fixed = Lucky(1)
    fixed.choice = lambda seq: entry if seq is BOSS.bosses or (list(seq) == list(BOSS.bosses)) else (seq[-1] if isinstance(seq, range) else seq[0])  # (a range is the Reel-or-arrow roll: keep arrows)
    return f.cast_line(rod(), fixed, T0, REG), entry


def test_every_boss_has_a_twist_and_every_twist_is_explained_and_used():
    assert all(b.modifiers for b in BOSS.bosses) and len({b.name for b in BOSS.bosses}) == len(BOSS.bosses)
    used = {m for b in BOSS.bosses for m in b.modifiers}
    assert used == {"mirror", "reverse", "shuffle", "fog", "wild"} == set(BOSS.modifier_text)
    assert len({tuple(b.modifiers) for b in BOSS.bosses}) == len(BOSS.bosses)  # no two bosses fight the same


def test_a_mirror_boss_wants_the_opposite_of_every_arrow_but_not_of_reels():
    cast, entry = boss_with("mirror")
    assert "mirror" in cast.modifiers and cast.boss == entry.name
    for shown, wanted in zip(cast.pattern, cast.truth, strict=True):
        if shown == f.REEL:
            assert wanted == f.REEL
        else:
            assert wanted == (f.RIGHT if shown == f.LEFT else f.LEFT)
    cast.hook(cast.bite_at + 1)
    first = cast.pattern[0]
    assert cast.press(first, cast.bite_at + 2) == "escaped"  # pressing what it SHOWS is the mistake
    fresh, _ = boss_with("mirror")
    fresh.hook(fresh.bite_at + 1)
    assert fresh.press(f.RIGHT if fresh.pattern[0] == f.LEFT else f.LEFT, fresh.bite_at + 2) == "ok"


def test_a_wild_boss_hides_coin_flip_arrows_and_the_others_do_not():
    wild, _ = boss_with("wild")
    assert wild.pattern.count(f.MYSTERY) == BOSS.wild_mysteries
    plain, _ = boss_with("fog")
    assert f.MYSTERY not in plain.pattern and "wild" not in plain.modifiers


# ---- the field notes page -----------------------------------------------------------------------------------------------------------------
def test_a_pattern_is_only_written_down_once_it_is_confirmed():
    need = f.MIN_NOTES_FOR_VERDICT
    # a note is "before>truth|first arrow of the reel"
    assert f.notes_verdict(["◄>►|◄"] * (need - 1)) is None  # too few to say anything
    assert "always ►" in f.notes_verdict(["◄>►|◄", "►>►|►", "◄>►|►", "►>►|◄"] * need)
    assert "always ◄" in f.notes_verdict(["◄>◄|◄", "►>◄|►", "◄>◄|►", "►>◄|◄"] * need)
    assert "last arrow" in f.notes_verdict(["◄>◄|►", "►>►|◄"] * need)
    assert "opposite" in f.notes_verdict(["◄>►|◄", "►>◄|►"] * need)
    assert "FIRST" in f.notes_verdict(["◄>◄|◄", "◄>►|►", "►>◄|◄", "►>►|►"] * need)
    assert f.notes_verdict(["◄>►|◄"] * need) is None  # "always ►" and "opposite" both still fit: not confirmed
    assert "no pattern fits" in f.notes_verdict(["◄>►|◄", "◄>◄|◄", "►>►|◄", "►>◄|◄"])  # contradictions need no minimum
    assert f.notes_verdict(["◄>►", "►>◄"] * need) is None  # older notes (no first arrow) cannot rule "first" out, so it stays unconfirmed


# ---- a better rod is a noticeably faster rod ----------------------------------------------------------------------------------------------------


# ---- xp is for the catch, not the fish or the rod ------------------------------------------------------------------------
async def test_every_landed_fish_pays_the_same_xp_whatever_its_rarity(db):
    paid = {}
    for fish_id in ("fish_cod", "fish_salmon", "fish_pike"):  # rarities 1, 3, 4
        user = await player()
        cast = cast_of(fish_id, slips=0)
        for arrow in cast.pattern:
            cast.press(arrow, T0 + 11)
        paid[fish_id] = (await f.land(user, cast, REG)).xp
    assert len(set(paid.values())) == 1 and paid["fish_cod"] == RULES.xp_per_catch


async def test_the_water_sets_the_xp_and_a_better_rod_does_not_change_it(db):
    deep = f.water_by_id(REG, "deep_sea")
    pond = f.water_by_id(REG, "pond")
    assert deep.xp > pond.xp
    results = {}
    for power in (3, 120):
        stats = EffectiveStats(power=power, requirement=0)
        cast = f.cast_line(stats, Random(1), T0, REG, water=deep)
        assert cast.xp == deep.xp
        results[power] = cast.xp
    assert results[3] == results[120]


# ---- a clean reel pays, and a cast tells you how long to wait ---------------------------------------------------------------------------
async def land_with(user, slips_left, fish_id="fish_cod", extra=0):
    cast = cast_of(fish_id, slips=slips_left)
    cast.extra_fish = extra
    for arrow in cast.pattern:
        cast.press(arrow, T0 + 11)
    return await f.land(user, cast, REG)


async def test_every_slack_you_did_not_need_pays_a_bonus(db):
    user = await player(1)
    start = (await User.get(1)).purse
    none = await land_with(user, 0)
    assert none.slack_bits == 0 and none.slack_left == 0
    two = await land_with(user, 2)
    assert two.slack_left == 2 and two.slack_bits == round(REG.item("fish_cod").sell_price * RULES.reel.slack_bonus * 2)
    four = await land_with(user, 4)
    assert four.slack_bits == 2 * two.slack_bits  # it adds up: the more slack to spare, the cleaner the reel
    await user.refresh()
    assert user.purse == start + two.slack_bits + four.slack_bits


async def test_a_slack_bonus_counts_the_extra_fish_a_good_rod_hauls_in(db):
    user = await player(1)
    plain = await land_with(user, 1)
    hauled = await land_with(user, 1, extra=2)
    assert hauled.slack_bits == 3 * plain.slack_bits


async def test_slack_you_used_is_not_paid_for(db):
    user = await player(1)
    cast = cast_of("fish_cod", slips=2)
    steps = list(cast.pattern)
    assert cast.press(f.RIGHT if steps[0] == f.LEFT else f.LEFT, T0 + 11) == "slip" and cast.slips_left == 1
    for step in steps:
        cast.press(step, T0 + 12)
    caught = await f.land(user, cast, REG)
    assert caught.slack_left == 1 and caught.slack_bits == round(REG.item("fish_cod").sell_price * RULES.reel.slack_bonus)


async def test_a_boss_reel_with_slack_left_pays_a_bonus_on_its_bits(db):
    user = await player(1)
    for left, expect_bonus in ((0, False), (3, True)):
        boss = cast_of("fish_cod", slips=left)
        boss.boss, boss.modifiers = "Old Whiskers", []
        for arrow in boss.pattern:
            boss.press(arrow, T0 + 11)
        won = await f.defeat_boss(user, boss, Random(1), REG)
        assert (won.slack_bits > 0) == expect_bonus and won.slack_left == left
        if expect_bonus:
            assert won.slack_bits == round(won.bits * RULES.reel.slack_bonus * 3)


# ---- rod abilities: the Angler's Auto-Reel and the Treasure Hunter's Bycatch -----------------------------------------------------------
def test_auto_reel_presses_the_first_plain_arrows_when_you_pull_up_the_line():
    cast = cast_of("fish_cod", pattern=[f.LEFT, f.RIGHT, f.LEFT, f.RIGHT, f.LEFT], hooked=False)
    cast.auto_steps = 2
    cast.hook(T0 + 11)
    assert cast.hooked and cast.progress == 2 and cast.next_arrow == f.LEFT  # the first two are done for you


def test_auto_reel_stops_at_a_reel_break_a_mystery_and_the_last_step_and_never_lands_the_fish_by_itself():
    cast = cast_of("fish_cod", pattern=[f.LEFT, f.REEL, f.LEFT], hooked=False)
    cast.auto_steps = 3
    cast.hook(T0 + 11)
    assert cast.progress == 1  # a Reel break is yours to press
    short = cast_of("fish_cod", pattern=[f.LEFT, f.RIGHT], hooked=False)
    short.auto_steps = 9
    short.hook(T0 + 11)
    assert short.progress == 1 and short.status(T0 + 12) == "reeling"  # always leaves you the last press
    mystery = cast_of("fish_cod", pattern=[f.LEFT, f.MYSTERY, f.LEFT, f.RIGHT], hooked=False)
    mystery.truth = [f.LEFT, f.RIGHT, f.LEFT, f.RIGHT]
    mystery.auto_steps = 3
    mystery.hook(T0 + 11)
    assert mystery.progress == 1


def test_without_auto_reel_you_start_at_the_first_arrow():
    cast = cast_of("fish_cod", hooked=False)
    cast.hook(T0 + 11)
    assert cast.progress == 0


async def test_bycatch_brings_a_second_different_fish_and_counts_it(db):
    user = await player(1)
    cast = cast_of("fish_cod", slips=0)
    cast.bycatch, cast.water = 1.0, next(w for w in RULES.waters if w.id == "river")
    for arrow in cast.pattern:
        cast.press(arrow, T0 + 11)
    caught = await f.land(user, cast, REG, rng=Random(3))
    assert caught.bycatch is not None and caught.bycatch.id != "fish_cod"
    assert await user.item_quantity(caught.bycatch.id) == 1 and (await user.skill("fishing")).stats.caught[caught.bycatch.id] == 1
    none = cast_of("fish_cod")
    none.bycatch = 0.0
    for arrow in none.pattern:
        none.press(arrow, T0 + 11)
    assert (await f.land(user, none, REG, rng=Random(3))).bycatch is None


async def test_bycatch_is_never_a_second_helping_of_the_same_fish(db, monkeypatch):
    monkeypatch.setattr(f, "roll_fish", lambda rng, reg=None, water=None, rare_luck=0.0: REG.item("fish_cod"))  # the water only ever gives cod
    user = await player(1)
    cast = cast_of("fish_cod")
    cast.bycatch, cast.water = 1.0, next(w for w in RULES.waters if w.id == "pond")
    for arrow in cast.pattern:
        cast.press(arrow, T0 + 11)
    caught = await f.land(user, cast, REG, rng=Random(3))
    assert caught.bycatch is None and await user.item_quantity("fish_cod") == 1  # (it gives up rather than hand you the same fish again)


def test_big_accomplishments_pay_well_in_xp():
    """Quests, books, community goals and bosses are accomplishments: they pay in xp (still bits too), enough to matter next to an hour of play (about 8,000 xp)."""
    assert RULES.boss.xp >= 2000
    assert RULES.book.completion_xp >= 2000 and RULES.community.book.completion_xp >= 4000
    assert all(goal.xp >= 1500 for goal in RULES.community.monthly)
    assert RULES.quests.xp_per_rarity >= 60
    assert RULES.boss.bits_max > 0 and RULES.book.completion_bits > 0  # (and they still pay bits too: bits are not being removed)


# ---- Mastery capstones: Hot Streak, Salvage, Chum Slick ------------------------------------------------------------------------------------------
async def landed(user, rod_template="tool_rod_starter", slips_used=0, seed=1):
    from random import Random as R

    stats = await f.rod_stats(user)
    cast = f.cast_line(stats, R(seed), 1_000_000.0, REG, water=f.water_by_id(REG, "pond"))
    cast.progress, cast.hooked, cast.slips_left = len(cast.pattern), True, cast.slips_start - slips_used
    return cast, await f.land(user, cast, REG, now=1_000_000.0, rng=R(seed))


async def test_hot_streak_pays_more_for_every_clean_reel_in_a_row_and_a_slip_or_escape_ends_it(db):
    user = await User.get(1)
    await equip(user, "fishing", (await user.give_instance("tool_rod_starter")).id)
    await user.update_skill("fishing", lambda s: s.mastery.append("hot_streak"))
    paid = []
    for n in range(7):
        cast, catch = await landed(user, seed=n)
        paid.append(catch.streak_bits / max(1, cast.fish.sell_price * (1 + cast.extra_fish)))
    assert paid[0] == 0 and abs(paid[1] - 0.08) < 0.01 and abs(paid[5] - 0.4) < 0.01 and abs(paid[6] - 0.4) < 0.01  # (up to five in a row)
    cast, catch = await landed(user, slips_used=1, seed=9)  # a slip: this catch still rides the streak, then it starts over
    assert catch.streak_bits > 0 and (await user.skill("fishing")).streak == 0
    _, catch = await landed(user, seed=10)
    assert catch.streak_bits == 0
    await landed(user, seed=11)
    await f.lose_streak(user)  # a fish gets away
    assert (await user.skill("fishing")).streak == 0


async def test_without_the_capstone_nothing_is_paid_for_a_streak(db):
    user = await User.get(1)
    await equip(user, "fishing", (await user.give_instance("tool_rod_starter")).id)
    for n in range(4):
        _, catch = await landed(user, seed=n)
        assert catch.streak_bits == 0


async def test_salvage_brings_up_a_chest_haul_every_nth_fish_and_chum_slick_makes_a_boss_pay_twice(db):
    from random import Random as R

    user = await User.get(1)
    await equip(user, "fishing", (await user.give_instance("tool_rod_starter")).id)
    await user.update_skill("fishing", lambda s: s.mastery.extend(["salvage", "chum_slick"]))
    every = int(REG.mastery.node("salvage").effects[0].amount)
    hauls = []
    for n in range(every * 2):
        _, catch = await landed(user, seed=n)
        hauls.append("material_coral_shard" in catch.extras and catch.extras["material_coral_shard"] >= 2)  # (the chest loot always has coral)
    assert hauls.count(True) >= 2
    cast = f.cast_line(await f.rod_stats(user), R(3), 1_000_000.0, REG, water=f.water_by_id(REG, "pond"))
    f.make_boss(cast, REG.fishing.boss.bosses[0].name, REG.fishing, R(3))
    cast.progress, cast.hooked = len(cast.pattern), True
    plain = await User.get(2)
    await equip(plain, "fishing", (await plain.give_instance("tool_rod_starter")).id)
    cast2 = f.cast_line(await f.rod_stats(plain), R(3), 1_000_000.0, REG, water=f.water_by_id(REG, "pond"))
    f.make_boss(cast2, REG.fishing.boss.bosses[0].name, REG.fishing, R(3))
    cast2.progress, cast2.hooked = len(cast2.pattern), True
    doubled, normal = await f.defeat_boss(user, cast, R(5), REG), await f.defeat_boss(plain, cast2, R(5), REG)
    assert doubled.bits > 1.4 * normal.bits


def test_the_three_fishing_capstones_are_about_equally_strong():
    """Each adds about a fifth to a deep-sea cast's worth (estimated: the streak at an 85% clean-reel rate, the chest haul spread over its interval, a boss's worth over its odds)."""
    from random import Random as R

    rng = R(4)
    price = lambda i: 0 if REG.item(i).category == "scroll" else REG.item(i).sell_price  # noqa: E731  (scrolls are for using, not selling: leave them out of the comparison)
    water = f.water_by_id(REG, "deep_sea")
    per_cast = sum(f.roll_fish(rng, REG, water, f.rod_luck(30, REG.fishing)).sell_price for _ in range(4000)) / 4000 * (1 + REG.fishing.rod.extra_fish_per_power * 27)
    node = lambda nid: REG.mastery.node(nid).effects[0].amount  # noqa: E731
    p = 0.85
    streak = node("hot_streak") * sum(p**k for k in range(1, f.HOT_STREAK_MAX + 1))
    salvage = sum(sum(price(i) * q for i, q in f.salvage_loot(rng, REG).items()) for _ in range(8000)) / 8000 / node("salvage") / per_cast
    boss = sum((lambda r: r[0] + sum(price(i) * q for i, q in r[1].items()))(f.roll_boss_reward(REG, rng)) for _ in range(4000)) / 4000
    chum = boss * node("chum_slick") / REG.fishing.boss.odds / per_cast
    gains = {"hot_streak": streak, "salvage": salvage, "chum": chum}
    assert all(0.1 <= g <= 0.4 for g in gains.values()), gains
    assert max(gains.values()) - min(gains.values()) <= 0.15, gains


# ---- Double Hook: a free Quick cast after a plain landing ---------------------------------------------------------------------------------------
DH = RULES.double_hook


class Always(NoLuck):
    """No 1-in-N chance hits (no boss, no hallucination), but every plain 0..1 roll comes up lucky: a Double Hook offer always lands."""

    def random(self):
        return 0.0


def hook_rod(chance):
    return EffectiveStats(power=3, requirement=0, stats={"power": 3.0, "double_hook": chance})


def test_double_hook_config_is_sane_and_does_nothing_by_itself():
    assert DH.base_chance == 0 and DH.window_seconds > 0 and 0 < DH.cap <= 1


def test_the_roll_respects_the_stat():
    assert f.roll_double_hook(None, Always(1), RULES) is None  # no rod stats
    assert f.roll_double_hook(rod(), Always(1), RULES) is None  # no stat, no chance (even on a perfect roll)
    assert f.roll_double_hook(hook_rod(0.1), Always(1), RULES) == DH.window_seconds
    rng = Random(7)
    hits = sum(f.roll_double_hook(hook_rod(0.1), rng, RULES) is not None for _ in range(20_000))
    assert hits / 20_000 == pytest.approx(0.1, abs=0.01)
    rng = Random(7)
    capped = sum(f.roll_double_hook(hook_rod(5.0), rng, RULES) is not None for _ in range(20_000))
    assert capped / 20_000 == pytest.approx(DH.cap, abs=0.01)  # however it stacks, never above the cap


async def test_the_enchant_and_the_mastery_node_both_reach_the_rod_stat(db):
    user = await player()
    rod_item = await user.equipped_instance("fishing")
    await user.set_enchant_level(rod_item.id, "double_hook", 3)
    enchant = REG.enchants["double_hook"]
    assert enchant.applies_to == ["rod"] and enchant.max_level == 3
    assert (await f.rod_stats(user)).stats["double_hook"] == pytest.approx(3 * enchant.effects[0].amount)
    await user.update_skill("fishing", lambda s: s.mastery.append("double_hook"))
    node = REG.mastery.node("double_hook")
    assert (await f.rod_stats(user)).stats["double_hook"] == pytest.approx(3 * enchant.effects[0].amount + node.effects[0].amount)


def test_double_hook_is_worth_about_a_tenth_more_fish_per_cast_from_each_source():
    """An offer is a free extra cast (never chained), so the chance IS the extra fish per cast: each source should add roughly 8-15%."""
    enchant = REG.enchants["double_hook"]
    from_enchant = enchant.effects[0].amount * enchant.max_level
    from_node = next(e.amount for e in REG.mastery.node("double_hook").effects if e.stat == "double_hook")
    assert 0.08 <= from_enchant <= 0.15 and 0.08 <= from_node <= 0.15, (from_enchant, from_node)
    assert from_enchant + from_node <= DH.cap  # even both together are not clipped


async def test_a_quick_cast_is_always_a_plain_fish_in_the_same_water(db):
    user = await player()
    stats = await f.rod_stats(user)
    water = f.water_by_id(REG, "pond")
    class Boss(Random):
        def randint(self, a, b):
            return a  # every 1-in-N chance hits
    cast = f.quick_cast(stats, Boss(1), T0, water, REG)
    assert not cast.boss and not cast.chest and cast.quick and cast.water is water
    assert cast.bite_at == T0 and cast.expires_at == T0 + RULES.bite.window


# ---- every chest button answers the click ------------------------------------------------------------------------------


# ---- Megaladegalodon (Ahna's mega shark) -------------------------------------------------------------------------------------------------
def test_megaladegalodon_is_a_rare_deep_sea_fish_priced_between_its_neighbours():
    shark = REG.item("fish_megaladegalodon")
    assert shark.name == "Megaladegalodon" and shark.rarity in (5, 6) and shark.category == "fish" and shark.emoji == "🦈"
    assert "Ahna" in shark.description
    deep = next(w for w in RULES.waters if w.id == "deep_sea")
    assert "fish_megaladegalodon" in deep.fish and shark in f.fish_pool(REG)
    same_rarity = [i.sell_price for i in f.fish_pool(REG) if i.rarity == shark.rarity and i.id != shark.id]
    assert min(same_rarity) / 4 < shark.sell_price <= max(same_rarity)
    assert "deep_sea" in [w.id for w, _ in f.where_to_catch("fish_megaladegalodon", REG)]


def test_a_repeated_arrow_on_a_reel_step_costs_slack_not_ignored():
    from cococap.services.fishing import LEFT, REEL, Cast
    cast = Cast(fish=None, bite_at=0, expires_at=100, pattern=[LEFT, REEL, LEFT], truth=[LEFT, REEL, LEFT], slips_left=2, hooked=True, echo_window=2.0)
    assert cast.press(LEFT, 0.0) == "ok"
    assert cast.press(LEFT, 0.5) == "slip" and cast.slips_left == 1  # the Reel step is up: pressing the arrow again is a miss, not an echo


async def test_restart_does_not_use_up_a_live_hallucination(db):
    user = await player(1)
    await armed_chest(user)  # live until T0 + 600
    assert await f.pause_treasure(T0 + 100, T0 + 400) == 1  # down for 300 s
    assert (await user.skill("fishing")).treasure.armed_until == T0 + 900
    assert await f.pause_treasure(T0 + 2000, T0 + 2300) == 0  # a window that had already ended is left alone
