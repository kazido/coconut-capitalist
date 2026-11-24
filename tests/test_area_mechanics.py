"""Skill mechanics open by area, not by level (docs/plans/area-mechanics.md): the placement table, the locks and the Pet Dealer."""

import random

import pytest

from cococap.registry import get_registry
from cococap.registry.models import MECHANICS
from cococap.services import areas, mining, party_tree, pets, releaf
from cococap.user import User
from tests.conftest import reach_area, set_columns

REG = get_registry()
pytestmark = pytest.mark.world

# The approved placement (the owner's decisions, 2026-11-24). A test pins it so a stray edit to areas.toml shows up.
PLACEMENT = {
    "fishing_quests": "slime_hill", "fishing_pots": "twilight_desert", "fishing_book": "twilight_desert", "fishing_radar": "cadrega_city",
    "fishing_community": "cadrega_city", "magnet": "rust_belt", "reactor": "cadrega_city", "party_tree": "star_kingdom", "releaf": "star_kingdom",
    "farmers_market": "cadrega_city", "pet_house": "twilight_desert", "pet_dealer": "star_kingdom",
}


def test_every_mechanic_has_a_gate_in_its_approved_area_and_no_level():
    for feature, area in PLACEMENT.items():
        gate = REG.areas.gate(feature)
        assert gate.area == area and gate.skill is None and gate.level is None, feature
    assert set(MECHANICS) - set(PLACEMENT) == {f"shipments_hard_{s}" for s in ("fishing", "mining", "foraging", "farming")}


def test_a_hard_crate_opens_at_the_second_area_that_has_the_skill():
    for skill in ("fishing", "mining", "foraging", "farming"):
        assert REG.areas.gate(f"shipments_hard_{skill}").area == REG.areas.areas[REG.areas.host_areas(skill)[1]].id


async def test_the_magnet_and_the_reactor_wait_for_their_areas(db):
    user = await User.get(1)
    gem = REG.mining.reactor.core_gems[0]
    await user.add_item(gem, 1)
    with pytest.raises(mining.MiningError, match="Cadrega City"):
        await mining.place_gem(user, gem, REG)
    with pytest.raises(mining.MiningError, match="Cadrega City"):
        await mining.prestige(user, REG)
    with pytest.raises(mining.MiningError, match="Rust Belt"):
        await mining.deposit_ore(user, "material_iron_ore", 1, REG)
    await reach_area(user, "rust_belt")
    assert await areas.is_open(user, "magnet", REG) and not await areas.is_open(user, "reactor", REG)
    await reach_area(user, "cadrega_city")
    assert await mining.place_gem(user, gem, REG) == 1


async def test_the_party_tree_and_releaf_wait_for_the_star_kingdom(db):
    user = await User.get(1)
    with pytest.raises(party_tree.PartyTreeError, match="Star Kingdom"):
        await party_tree.start(user, 1, registry=REG)
    gift = next(i.id for i in REG.items.values() if releaf.can_give(i, REG.foraging.releaf))
    await user.add_item(gift, 1)
    with pytest.raises(releaf.ReleafError, match="Star Kingdom"):
        await releaf.donate(user, gift, 1)
    await reach_area(user, "star_kingdom")
    assert await areas.is_open(user, "party_tree", REG) and await areas.is_open(user, "releaf", REG)


# ---- the pet house and the Pet Dealer -------------------------------------------------------------------------------------------------------
def test_the_dealer_sells_only_the_priced_rarities_for_price_times_premium():
    offers = pets.dealer_offers(REG)
    rules = REG.economy.pets.dealer
    assert offers and all(p.rarity in rules.price for p, _ in offers)
    assert all(price == round(rules.price[p.rarity] * rules.premium) for p, price in offers)
    assert [price for _, price in offers] == sorted(price for _, price in offers)


async def test_buying_a_pet_needs_the_star_kingdom_and_the_bits(db):
    pet, price = pets.dealer_offers(REG)[0]
    user = await User.get(1)
    await set_columns(user, purse=price * 3)
    with pytest.raises(pets.PetError, match="Star Kingdom"):
        await pets.buy_from_dealer(user, pet.id, REG)
    assert user.purse == price * 3
    await reach_area(user, "star_kingdom")
    found = await pets.buy_from_dealer(user, pet.id, REG)
    await user.refresh()
    assert found.is_new and found.stars == 1 and user.purse == price * 2 and user.pethouse.pets[pet.id].stars == 1
    again = await pets.buy_from_dealer(user, pet.id, REG)  # a second one adds a star
    assert not again.is_new and again.stars == 2
    poor = await User.get(2)
    await reach_area(poor, "star_kingdom")
    with pytest.raises(pets.PetError, match="still need"):
        await pets.buy_from_dealer(poor, pet.id, REG)
    with pytest.raises(pets.PetError, match="does not sell"):
        await pets.buy_from_dealer(user, "cinder", REG)


async def test_no_wild_pets_turn_up_before_the_pet_house_opens(db):
    user = await User.get(1)
    rng = random.Random(1)
    assert [await pets.maybe_find_wild(user, "fishing", 1, rng, REG) for _ in range(200)] == [None] * 200
    await reach_area(user, "twilight_desert")
    assert await areas.is_open(user, "pet_house", REG)
