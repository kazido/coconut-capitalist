"""The part market: the Travelling Merchant and the Black Market (services/market.py, screens/shop.py MarketPane).

Numbers come from the registry (configs/market.toml), never hard-coded here.
"""

import pytest

from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.services import community, market
from cococap.user import User
from tests.conftest import set_columns
from tests.test_hub import all_text, choose, click, hub, select_named

REG = get_registry()
MERCHANT = REG.market.merchant
BLACK = REG.market.black_market
NOW = 300 * MERCHANT.refresh_seconds + 10  # well inside one window


@pytest.fixture(autouse=True)
async def _real_db(db):
    yield


async def reach(user: User, area_id: str) -> None:
    """Give the player a ship that has reached this area (the shops open on your furthest area)."""
    index = next(i for i, a in enumerate(REG.areas.areas) if a.id == area_id)
    await community.update(f"ship:{user.id}", {"tier": 0, "current": 0, "highest": 0},
                           lambda d: d.update(highest=index, current=index))


async def rich(purse=10_000_000) -> User:
    user = await User.get(1)
    await set_columns(user, purse=purse)
    return user


def shape(offers):
    return [(o.part_type, o.tier, o.traits, o.price) for o in offers]


async def test_the_same_stock_inside_one_window_and_new_stock_after_it(db):
    user = await rich()
    first = await market.stock(user, "merchant", NOW)
    assert shape(first) == shape(await market.stock(user, "merchant", NOW + 1))
    assert len(first) == MERCHANT.slots
    later = [shape(await market.stock(user, "merchant", NOW + k * MERCHANT.refresh_seconds)) for k in range(1, 6)]
    assert any(s != shape(first) for s in later)


@pytest.mark.world
async def test_the_merchant_is_closed_until_its_gate_area(db):
    user = await rich()
    gate = REG.areas.gate("traveling_merchant")
    assert not await market.unlocked(user, "merchant")
    with pytest.raises(GameRuleError, match=REG.areas.areas[REG.areas.area_index(gate.area)].name):
        await market.buy(user, "merchant", 0, NOW)
    await reach(user, gate.area)
    assert await market.unlocked(user, "merchant")


@pytest.mark.world
async def test_the_merchant_stands_in_one_reached_area_a_day_and_you_buy_there(db):
    from cococap.services import areas, community

    user = await rich()
    await reach(user, "the_void")
    first = REG.areas.area_index(REG.areas.gate("traveling_merchant").area)
    days = {await market.area_of(user, "merchant", REG, NOW + d * 86400) for d in range(30)}
    assert days <= set(range(first, len(REG.areas.areas))) and len(days) > 1  # it moves, never before its gate's area
    where = await market.area_of(user, "merchant", REG, NOW)
    away = first if where != first else first + 1
    await community.update(areas._key(user.id), areas._DEFAULT, lambda d: d.update(current=away))
    with pytest.raises(GameRuleError, match="today"):
        await market.buy(user, "merchant", 0, NOW)
    await community.update(areas._key(user.id), areas._DEFAULT, lambda d: d.update(current=where))
    assert (await market.buy(user, "merchant", 0, NOW)).bought


@pytest.mark.world
async def test_the_black_market_needs_its_gate_area_and_rolls_rich_parts(db):
    user = await rich()
    await reach(user, "rust_belt")
    assert not await market.unlocked(user, "black_market")
    await reach(user, REG.areas.gate("black_market").area)
    assert await market.unlocked(user, "black_market")
    offers = await market.stock(user, "black_market", NOW)
    assert len(offers) == BLACK.slots
    assert all(o.tier >= 4 for o in offers)  # the black market only rolls the rich tiers (weights 0 below 4)


async def test_buying_charges_the_listed_price_and_gives_the_part_as_rolled(db):
    user = await rich()
    await reach(user, "rust_belt")
    offer = (await market.stock(user, "merchant", NOW))[0]
    before = await user.get_bits()
    bought = await market.buy(user, "merchant", 0, NOW)
    assert await user.get_bits() == before - offer.price == before - bought.price
    assert await user.get_stat("market_bought:merchant") == 1  # (quests)
    part = (await user.instances())[-1]
    assert part.template_id == f"part_{offer.part_type}"
    assert int(part.rolled["tier"]) == offer.tier
    assert sorted(part.traits) == sorted(offer.traits)


async def test_a_slot_can_be_bought_only_once_per_restock(db):
    user = await rich()
    await reach(user, "rust_belt")
    await market.buy(user, "merchant", 1, NOW)
    with pytest.raises(GameRuleError, match="already"):
        await market.buy(user, "merchant", 1, NOW)
    assert (await market.stock(user, "merchant", NOW))[1].bought
    assert await market.stock(user, "merchant", NOW + MERCHANT.refresh_seconds)  # the next restock is open again


async def test_too_poor_is_refused_and_nothing_changes(db):
    user = await rich(purse=0)
    await reach(user, "rust_belt")
    with pytest.raises(GameRuleError, match="bits"):
        await market.buy(user, "merchant", 0, NOW)
    assert await user.get_bits() == 0
    assert not (await market.stock(user, "merchant", NOW))[0].bought


async def test_both_market_panes_show_the_offers_and_buy(db):
    user = await rich()
    await reach(user, "rust_belt")
    nav, inter = await hub("shop", tab="merchant")
    assert "Restocks in" in all_text(nav)
    await choose(nav, inter, select_named(nav, "Pick a part"), "2")
    await click(nav, inter, "Buy")
    assert "Bought" in all_text(nav)
    assert (await market.stock(user, "merchant", NOW))[2] is not None
    nav, _ = await hub("shop", tab="black_market")
    assert "Restocks in" in all_text(nav)  # (the test world opens every shop; the gate is tested above)


def test_markets_never_sell_end_game_parts():
    """Owner: tier 7 and 8 parts come from drops only; no shop stocks them."""
    for cfg in (MERCHANT, BLACK):
        assert cfg.tier_weights[6] == 0 and cfg.tier_weights[7] == 0


# ---- area shops sell parts of the area's tier (map world) ------------------------------------------------------------------
async def test_each_area_shop_sells_its_own_tier_with_one_random_trait_at_a_premium(db):
    user = await rich()
    rules = REG.market.area_parts
    await reach(user, REG.areas.areas[0].id)
    assert await market.area_parts(user) is None  # the starting area sells no parts
    for index in range(1, len(REG.areas.areas)):
        await reach(user, REG.areas.areas[index].id)
        offer = await market.area_parts(user)
        assert offer.tier == index < 7 and offer.price == round(MERCHANT.tier_price[index - 1] * rules.premium)
    await reach(user, REG.areas.areas[1].id)
    before = user.purse
    shown = await market.area_next(user, "base")
    assert shown == await market.area_next(user, "base")  # looking again does not reroll it
    part = await market.buy_area_part(user, "base")
    assert await user.get_stat("area_parts_bought") == 1  # (quests)
    await user.refresh()
    assert part.template_id == "part_base" and part.rolled["tier"] == 1 and len(part.traits) == rules.traits
    assert tuple(part.traits) == shown  # you get exactly the traits you were shown
    assert before - user.purse == (await market.area_parts(user)).price


async def test_the_area_shop_shows_each_parts_traits_before_you_buy(db):
    user = await rich()
    await reach(user, REG.areas.areas[1].id)
    nav, inter = await hub("shop", tab="parts")
    names = [REG.smithing.trait(t).name for t in await market.area_next(user, "trim")]
    assert all(n in all_text(nav) for n in names)


async def test_wild_drops_never_give_tier_one():
    rules = REG.smithing
    assert all(rules.weights_for_area(w.area)[0] == 0 for w in rules.area_weights)
