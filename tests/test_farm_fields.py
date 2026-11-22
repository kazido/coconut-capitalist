"""Farming fields: each of the 14 fields opens one crop, and the seed shop only sells seeds of fields you have reached."""

import pytest

from cococap.registry import get_registry
from cococap.services import areas, community, farming
from cococap.services.shop import ShopError, buy
from cococap.user import User
from tests.conftest import set_columns

REG = get_registry()
SEEDS = REG.farming.field_seeds
LEVELS = REG.areas.location_levels


async def go_to(user, area_index, level):
    await community.update(areas._key(user.id), areas._DEFAULT, lambda d: d.update(current=area_index, highest=area_index))
    await user.update_skill("farming", lambda s: setattr(s, "xp", User.level_to_xp(level + 1)))
    await set_columns(user, purse=10**12)


def test_every_field_opens_a_different_buyable_or_dropped_seed():
    assert len(SEEDS) == len(REG.locations["farming"]) == len(set(SEEDS))
    assert all(REG.item(s).seed for s in SEEDS)


def test_every_crop_has_a_field():
    crops = {i.seed.grows_into for i in REG.items.values() if i.seed}
    assert crops == {REG.item(s).seed.grows_into for s in SEEDS}


def test_fields_run_from_cheap_crops_to_dear_ones():
    sells = [REG.item(REG.item(s).seed.grows_into).sell_price for s in SEEDS]
    assert sells == sorted(sells)


async def test_new_player_can_only_buy_the_first_fields_seed(db):
    user = await User.get(1)
    await set_columns(user, purse=10**12)
    locked = await farming.locked_seeds(user)
    assert SEEDS[0] not in locked and SEEDS[1] in locked
    await buy(user, SEEDS[0], 1)
    with pytest.raises(ShopError, match="Reach"):
        await buy(user, SEEDS[1], 1)


async def test_a_fields_seed_unlocks_at_the_fields_level(db):
    # Which area SELLS a seed is the area shop's rule (configs/areas.toml); the field only asks for its farming level.
    user = await User.get(1)
    field = REG.locations["farming"][2]
    await go_to(user, 0, field.min_level - 1)
    assert SEEDS[2] in await farming.locked_seeds(user)
    await go_to(user, 0, field.min_level)
    assert SEEDS[2] not in await farming.locked_seeds(user)


@pytest.mark.world
async def test_no_seed_unlocks_before_farming_opens(db):
    user = await User.get(1)
    await go_to(user, 0, 50)  # a high level, but farming opens in a later area
    assert set(await farming.locked_seeds(user)) == set(SEEDS)


async def open_all_zones(user):
    """Reach the last field's area and level so every farm zone is open, then work the last zone (zone gating has its own tests)."""
    n = len(SEEDS)
    await go_to(user, areas.area_of_location(n), LEVELS[n - 1])
    await user.update_skill("farming", lambda s: setattr(s, "zone", n))


def skip_zone_gate(monkeypatch):
    """Harvest and planting tests that are not about zones: every field counts as open (test_farm_zones.py tests the real gate)."""
    async def all_open(user, registry=None):
        return list(range(1, len(SEEDS) + 1))

    monkeypatch.setattr(farming, "open_zones", all_open)


async def work_zone(user, zone):
    await user.update_skill("farming", lambda s: setattr(s, "zone", zone))


async def test_owned_seeds_still_plant_whatever_the_field(db):
    user = await User.get(1)
    await open_all_zones(user)
    await user.add_item("seed_voidbloom", 1)
    await farming.plant(user, 1, "seed_voidbloom")
