import pytest

from cococap.registry import get_registry
from cococap.services import areas, community
from cococap.services.areas import AreaError
from cococap.user import User
from tests.conftest import set_columns

REG = get_registry()
RULES = REG.areas


async def level_all(user, level):
    xp = User.level_to_xp(level + 1)  # (level_to_xp(n) is just short of level n)
    for skill in areas.SKILLS:
        await user.update_skill(skill, lambda s: setattr(s, "xp", xp))


async def stock_tier(user, n):
    tier = RULES.ship_tiers[n - 1]
    for item_id, qty in tier.parts.items():
        await user.add_item(item_id, qty)
    await set_columns(user, purse=tier.bits)
    await level_all(user, max(tier.skill_floors.values()))


async def stock_fuel(user, area_index):
    for item_id, qty in RULES.areas[area_index].fuel.items():
        await user.add_item(item_id, qty)


# ---- the data ----------------------------------------------------------------------------------------------------------------------------
def test_there_are_seven_areas_and_one_ship_tier_per_trip():
    assert [a.name for a in RULES.areas][0] == "Slime Hill" and len(RULES.areas) == 7
    assert len(RULES.ship_tiers) == 6


def _gettable_by(area_index: int) -> set[str]:
    """What a player who has reached area `area_index` can gather: items of skills that are open by then, plus what the
    combat zones with fixed spots in those areas drop (combat zones also drop gathering materials)."""
    open_skills = {g.feature for g in RULES.gates if RULES.area_index(g.area) <= area_index}
    items = {i.id for i in REG.items.values() if i.skill in open_skills}
    for loc in REG.locations["combat"]:
        if loc.fixed and RULES.area_index(loc.area) <= area_index and loc.id in REG.drop_tables:
            items |= {e.item for e in REG.drop_tables[loc.id].entries if e.item}
    return items


def test_every_fuel_and_ship_part_comes_from_skills_already_open():
    # You craft area N's fuel and build ship tier N while you can only reach areas 0..N-1: no input may need a later skill.
    crafted = {r.output: r for r in REG.recipes.values()}
    all_fuels = {f for a in RULES.areas for f in a.fuel}
    for n, area in enumerate(RULES.areas[1:], 1):
        gettable = _gettable_by(n - 1)
        for fuel in area.fuel:
            assert {i for i in crafted[fuel].inputs if i not in all_fuels} <= gettable, fuel
        assert set(RULES.ship_tiers[n - 1].parts) <= gettable, n


def test_skills_open_one_at_a_time_and_each_first_spot_is_where_it_opens():
    assert RULES.gate("fishing").area == RULES.areas[0].id and RULES.gate("fishing").skill is None
    assert RULES.gate("combat").skill == "fishing"  # the second skill of an area waits on a level in the first
    assert RULES.gate("smithing").skill == "mining"
    assert RULES.area_index(RULES.gate("shop").area) == 1
    for skill in ("mining", "fishing", "foraging", "farming", "combat"):
        assert RULES.areas[RULES.host_areas(skill)[0]].id == RULES.gate(skill).area
        # a skill is NOT in every area after it opens: some of its locations are left for the rotating pool
        assert any(not loc.fixed for loc in REG.locations[skill]) or len(RULES.host_areas(skill)) == len(RULES.areas)


def test_every_priced_item_is_sold_by_exactly_one_area_shop_after_the_shop_opens():
    shop_at = RULES.area_index(RULES.gate("shop").area)
    sold = [i for a in RULES.areas for i in a.shop]
    assert len(sold) == len(set(sold))
    assert set(sold) == {i.id for i in REG.items.values() if i.price}
    assert all(not a.shop for a in RULES.areas[:shop_at])


def test_the_location_schedule_has_two_locations_per_area_and_ends_at_level_50():
    levels = RULES.location_levels
    assert len(levels) == 2 * len(RULES.areas) and levels[0] == 1 and levels == sorted(set(levels))
    assert levels[-1] <= 50
    assert [areas.area_of_location(n) for n in (1, 2, 3, 4, 13, 14)] == [0, 0, 1, 1, 6, 6]


# ---- the ship ----------------------------------------------------------------------------------------------------------------------------
async def test_a_new_player_starts_in_the_first_area_with_no_ship(db):
    user = await User.get(1)
    st = await areas.state(user)
    assert (st.tier, st.current, st.highest) == (0, 0, 0)
    assert (await areas.current_area(user)).id == RULES.areas[0].id


async def test_building_the_ship_needs_levels_then_takes_bits_and_parts(db):
    user = await User.get(1)
    tier = RULES.ship_tiers[0]
    await stock_tier(user, 1)
    for skill in areas.SKILLS:
        await user.update_skill(skill, lambda s: setattr(s, "xp", 0))
    with pytest.raises(AreaError, match="any one skill"):
        await areas.upgrade_ship(user)
    assert await user.item_quantity(next(iter(tier.parts))) == tier.parts[next(iter(tier.parts))]  # nothing was taken
    # ANY ONE skill at the floor is enough, the others can stay at level 1
    await user.update_skill(next(iter(tier.skill_floors)), lambda s: setattr(s, "xp", User.level_to_xp(max(tier.skill_floors.values()) + 1)))
    await areas.upgrade_ship(user)
    assert (await areas.state(user)).tier == 1
    await user.refresh()
    assert user.purse == 0 and await user.item_quantity(next(iter(tier.parts))) == 0


async def test_a_short_part_changes_nothing(db):
    user = await User.get(1)
    await stock_tier(user, 1)
    first = next(iter(RULES.ship_tiers[0].parts))
    await user.remove_item(first, 1)
    with pytest.raises(AreaError):
        await areas.upgrade_ship(user)
    assert (await areas.state(user)).tier == 0


async def test_the_last_tier_is_the_end(db):
    user = await User.get(1)
    for n in range(1, 7):
        await stock_tier(user, n)
        await areas.upgrade_ship(user)
    assert (await areas.state(user)).tier == 6
    with pytest.raises(AreaError, match="fully"):
        await areas.upgrade_ship(user)


# ---- travel ------------------------------------------------------------------------------------------------------------------------------
async def test_the_first_trip_needs_the_ship_and_burns_the_fuel_then_going_back_and_forth_is_free(db):
    user = await User.get(1)
    nxt = RULES.areas[1]
    with pytest.raises(AreaError, match="ship tier"):
        await areas.travel(user, nxt.id)
    await stock_tier(user, 1)
    await areas.upgrade_ship(user)
    with pytest.raises(AreaError):  # no fuel yet
        await areas.travel(user, nxt.id)
    await stock_fuel(user, 1)
    assert (await areas.travel(user, nxt.id)).id == nxt.id
    fuel = next(iter(nxt.fuel))
    assert await user.item_quantity(fuel) == 0
    await areas.travel(user, RULES.areas[0].id)  # back: free
    await areas.travel(user, nxt.id)  # forward to a reached area: free
    assert await user.item_quantity(fuel) == 0 and (await areas.state(user)).highest == 1


async def test_you_cannot_skip_an_area_or_travel_where_you_already_are(db):
    user = await User.get(1)
    await stock_tier(user, 1)
    await areas.upgrade_ship(user)
    with pytest.raises(AreaError, match="first"):
        await areas.travel(user, RULES.areas[2].id)
    with pytest.raises(AreaError, match="already"):
        await areas.travel(user, RULES.areas[0].id)
    with pytest.raises(AreaError, match="no such"):
        await areas.travel(user, "atlantis")


async def test_the_next_area_needs_the_next_ship_tier(db):
    user = await User.get(1)
    await stock_tier(user, 1)
    await areas.upgrade_ship(user)
    await stock_fuel(user, 1)
    await areas.travel(user, RULES.areas[1].id)
    await stock_fuel(user, 2)
    with pytest.raises(AreaError, match="ship tier 2"):
        await areas.travel(user, RULES.areas[2].id)
    assert await user.item_quantity(next(iter(RULES.areas[2].fuel))) == 1  # fuel kept


# ---- the map: you use the spots of the area you are in (more in tests/test_locations.py) --------------------------------------------------
def quiet_day(skill):
    return next(d for d in range(1000) if areas.rotating_location(REG, d).skill != skill)


@pytest.mark.world
async def test_sailing_to_an_area_without_fishing_leaves_no_water_and_sailing_back_brings_it_back(db):
    user = await User.get(1)
    await stock_tier(user, 1)
    await areas.upgrade_ship(user)
    await level_all(user, 50)
    await stock_fuel(user, 1)
    day = quiet_day("fishing")
    here = [loc.id for loc in await areas.open_location_list(user, "fishing", day=day)]
    await areas.travel(user, RULES.areas[1].id)
    there = [loc.id for loc in await areas.open_location_list(user, "fishing", day=day)]
    assert here and there and set(here).isdisjoint(there)  # every area has its OWN spots
    await areas.travel(user, RULES.areas[0].id)
    assert [loc.id for loc in await areas.open_location_list(user, "fishing", day=day)] == here


@pytest.mark.world
async def test_a_spot_here_still_needs_its_level(db):
    user = await User.get(1)
    day = quiet_day("fishing")
    second = [loc for loc in REG.locations["fishing"] if loc.fixed][1]
    await user.update_skill("fishing", lambda s: setattr(s, "xp", User.level_to_xp(second.min_level)))  # one short
    assert second.id not in [loc.id for loc in await areas.open_location_list(user, "fishing", day=day)]
    assert await areas.next_location_hint(user, "fishing", day=day) == f"Needs level {second.min_level} fishing for {second.name}"
    await user.update_skill("fishing", lambda s: setattr(s, "xp", User.level_to_xp(second.min_level + 1)))
    assert second.id in [loc.id for loc in await areas.open_location_list(user, "fishing", day=day)]


async def test_every_ship_tier_adds_xp_to_every_skill(db):
    from cococap.services.party import xp_multiplier

    user = await User.get(1)
    before = await xp_multiplier(user.id, REG, "fishing")
    await community.update(areas._key(user.id), areas._DEFAULT, lambda d: d.update(tier=3))
    assert await areas.ship_xp_bonus(user) == pytest.approx(3 * RULES.ship_xp_per_tier)
    assert await xp_multiplier(user.id, REG, "fishing") == pytest.approx(before * (1 + 3 * RULES.ship_xp_per_tier))


def _flat(tables) -> set[str]:
    out = set()
    for x in tables or []:
        out |= _flat(x) if isinstance(x, list) else {x}
    return out


def test_nothing_drops_only_at_rotating_spots():
    # Owner rule (map world): every material must be gettable at a FIXED spot; a rotating spot's day is a better rate, never
    # the only source. Covers what each skill's spots hold: fish, mining tables, farm-zone materials and combat drops.
    loot = {
        "fishing": [set(w.fish) for w in REG.fishing.waters],
        "mining": [_flat(m.tables) for m in REG.mining.mines],
        "farming": [set(z) for z in REG.farming.zone_materials],
        "combat": [{e.item for e in REG.drop_tables[loc.id].entries if e.item} if loc.id in REG.drop_tables else set()
                   for loc in REG.locations["combat"]],
    }
    fixed, rotating = set(), set()
    # foraging's drops come from one shared pool any forest can give (not per forest), and foraging has fixed forests
    fixed |= {i.id for i in REG.items.values() if i.skill == "foraging" and i.drop}
    for skill, per_spot in loot.items():
        for loc, items in zip(REG.locations[skill], per_spot, strict=True):
            (fixed if loc.fixed else rotating).update(items)
    assert not rotating - fixed, sorted(rotating - fixed)


async def test_area_page_lists_only_the_skills_the_area_hosts_with_its_locations(db):
    from cococap.registry import get_registry
    from tests.test_api_mining import client, logged_in
    reg = get_registry()
    async with client() as c:
        auth = await logged_in(c)
        for area in reg.areas.areas:
            page = (await c.get(f"/areas/{area.id}", headers=auth)).json()
            assert [s["skill"] for s in page["sections"]] == list(dict.fromkeys(area.skills))
            assert not any(s["paused"] for s in page["sections"])  # (combat is on again: tile battles)
        first = (await c.get(f"/areas/{reg.areas.areas[0].id}", headers=auth)).json()
        assert "mining" not in {s["skill"] for s in first["sections"]} or "mining" in reg.areas.areas[0].skills
