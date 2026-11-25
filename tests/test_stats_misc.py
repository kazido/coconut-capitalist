"""The Pets, Shipments and Casino (inside Minigames) stat pages: existing numbers show at once, new counters start from the update and count once per record."""

import pathlib
import random

import pytest

from cococap.models.pethouse import OwnedPet
from cococap.registry import get_registry
from cococap.services import pets, shipments as sh
from cococap.services.stats import stat_pages
from cococap.services.stats_pets import page as pets_page
from cococap.services.stats_shipments import page as shipments_page
from cococap.user import User
from tests.conftest import set_columns
from tests.test_shipments import level_up

SERVICES = pathlib.Path(__file__).resolve().parents[1] / "cococap" / "services"


@pytest.fixture(autouse=True)
def stake_bits(monkeypatch):
    """Bets are placed in purse here, so the casino tests don't depend on the luckbucks setting."""
    monkeypatch.setattr("cococap.constants.CASINO_CURRENCY", "purse")


async def casino_page(user, _stats):
    """The casino numbers now sit in the Minigames page."""
    return next(p for p in await stat_pages(user) if p.key == "minigames")


def rows(page):
    """(label, value) pairs of a stat page, as a dict."""
    return {label: value for _group, lines in page.groups for label, value in lines}


async def with_pet(user, stars=1, xp=0):
    pet_id = next(iter(get_registry().pets))

    def add(house):
        house.pets[pet_id] = OwnedPet(stars=stars, xp=xp)
        house.active = pet_id

    await user.update_pethouse(add)
    return pet_id


# ---- pets ---------------------------------------------------------------------------------------------
async def test_pets_page_shows_the_pethouse_for_an_existing_player_with_no_counters(db):
    user = await User.get(1)
    pet_id = await with_pet(user, xp=500)
    stats = await user.stats()
    assert stats.get("wild_pets_found", 0) == 0 and "pet_foods_fed" not in stats  # no counter rows yet
    got = rows(await pets_page(user, stats))
    reg = get_registry()
    assert got["Pets owned"] == 1 and got["Active pet"] == reg.pets[pet_id].name
    assert got["Highest pet level"] >= 1
    assert got["Wild pets found"] == 0 and got["Pet foods fed"] == 0


async def test_a_wild_pet_find_adds_exactly_one(db):
    user = await User.get(1)
    always = random.Random(3)
    always.random = lambda: 0.0
    await pets.maybe_find_wild(user, "fishing", 1, always)
    assert rows(await pets_page(user, await user.stats()))["Wild pets found"] == 1
    await pets.maybe_find_wild(user, "mining", 1, always)
    assert rows(await pets_page(user, await user.stats()))["Wild pets found"] == 2


async def test_feeding_a_pet_adds_the_amount_fed_once(db):
    user = await User.get(1)
    await with_pet(user)
    crop = next(i for i, item in get_registry().items.items() if item.category == "pet_food")
    await user.add_item(crop, 3)
    await pets.feed(user, crop, 3)
    assert rows(await pets_page(user, await user.stats()))["Pet foods fed"] == 3


# ---- shipments ----------------------------------------------------------------------------------------


# ---- casino -------------------------------------------------------------------------------------------
async def test_casino_page_shows_the_existing_game_count_for_an_existing_player(db):
    user = await User.get(1)
    await user.inc_stat("highlow_games", 4)
    await user.inc_stat("blackjack_games", 2)
    got = rows(await casino_page(user, await user.stats()))
    assert got["Games played"] == 6
    assert got["Biggest bet"] == 0 and got["Total won"] == 0 and got["Net"] == 0


# ---- the pages render in the Stats tab ----------------------------------------------------------------


# ---- every new counter is written in the services ----------------------------------------------------
@pytest.mark.parametrize("needle", [
    "wild_pets_found", "pet_foods_fed", "shipments_shipped", "shipped_{crate.theme}", "shipment_bits",
    "casino_wagered", "biggest_bet", "casino_won", "casino_lost",
])
def test_each_counter_is_recorded_in_a_service(needle):
    source = "".join(p.read_text(encoding="utf-8") for p in SERVICES.glob("*.py"))
    assert needle in source
