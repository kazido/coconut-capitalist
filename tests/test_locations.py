import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest

from cococap.registry import Registry, RegistryError, get_registry, load_registry
from cococap.registry.loader import CONFIG_DIR
from cococap.registry.models import LOCATIONS_PER_AREA
from cococap.services import areas, community
from cococap.services.areas import AreaError
from cococap.user import User

REG = get_registry()
RULES = REG.areas
SKILLS = ("mining", "fishing", "foraging", "farming")


async def level_all(user, level):
    xp = User.level_to_xp(level + 1)  # (level_to_xp(n) is just short of level n)
    for skill in SKILLS:
        await user.update_skill(skill, lambda s: setattr(s, "xp", xp))


# ---- the data ----------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("skill", SKILLS)
def test_every_skill_has_two_locations_per_area_with_unique_ids(skill):
    locs = REG.locations[skill]
    assert len(locs) == LOCATIONS_PER_AREA * len(RULES.areas)
    assert len({loc.id for loc in locs}) == len(locs)


def test_every_location_is_numbered_in_unlock_order():
    for skill in SKILLS:
        assert [loc.n for loc in REG.locations[skill]] == list(range(1, len(REG.locations[skill]) + 1))


@pytest.mark.parametrize("skill", SKILLS)
def test_each_location_sits_in_its_area_and_opens_at_its_scheduled_level(skill):
    for index, loc in enumerate(REG.locations[skill]):
        assert loc.skill == skill
        hosts = RULES.host_areas(skill)
        assert loc.fixed == (loc.n <= LOCATIONS_PER_AREA * len(hosts))
        if loc.fixed:  # spots go in order to the host areas, two each
            assert loc.area == RULES.areas[hosts[(loc.n - 1) // LOCATIONS_PER_AREA]].id
        else:  # the rotating pool shows in its themed area and keeps the ladder level of its n
            assert loc.area == RULES.areas[(loc.n - 1) // LOCATIONS_PER_AREA].id
            assert loc.min_level == RULES.location_levels[loc.n - 1]
        assert loc.n == index + 1


@pytest.mark.parametrize("skill", SKILLS)
def test_a_skills_fixed_spots_climb_the_whole_ladder_from_level_1(skill):
    # so a skill that opens late (mining in Rust Belt) still starts at level 1, and its last fixed spot is the top of the ladder
    levels = [loc.min_level for loc in REG.locations[skill] if loc.fixed]
    assert levels[0] == 1 and levels[-1] == RULES.location_levels[-1] and levels == sorted(set(levels))


def test_fishing_starts_with_the_ids_saved_in_player_state():
    assert [loc.id for loc in REG.locations["fishing"][:4]] == ["pond", "river", "reef", "deep_sea"]


# ---- lookup ------------------------------------------------------------------------------------------------------------------------------
def test_location_returns_the_named_location_by_id():
    for skill in SKILLS:
        for loc in REG.locations[skill]:
            found = areas.location(skill, loc.id)
            assert (found.skill, found.id, found.n) == (skill, loc.id, loc.n)


def test_an_unknown_location_id_raises_area_error():
    with pytest.raises(AreaError, match="no such"):
        areas.location("mining", "atlantis")
    with pytest.raises(AreaError, match="no such"):
        areas.location("mining", REG.locations["fishing"][0].id)  # a fishing id is not a mining one


# ---- what the player can use (the real map rules) ---------------------------------------------------------------------------------------
async def go_to(user, index):
    await community.update(f"ship:{user.id}", {}, lambda d: d.update(tier=len(RULES.ship_tiers), current=index, highest=max(index, d.get("highest", 0))))


def quiet_day(skill):
    """A day whose rotating spot is NOT of `skill`, so only fixed spots show."""
    return next(d for d in range(1000) if areas.rotating_location(REG, d).skill != skill)


@pytest.mark.world
async def test_a_new_player_can_only_fish_and_only_at_the_first_spot(db):
    user = await User.get(1)
    for skill in SKILLS:
        opened = await areas.open_location_list(user, skill, day=quiet_day(skill))
        first_fixed = next(loc for loc in REG.locations[skill] if loc.fixed)
        assert [loc.id for loc in opened] == ([first_fixed.id] if skill == "fishing" else [])
    assert "Mining opens when you reach Rust Belt" in await areas.next_location_hint(user, "mining")


@pytest.mark.world
async def test_a_skill_only_has_spots_in_the_areas_that_host_it(db):
    user = await User.get(1)
    await level_all(user, 50)
    await go_to(user, len(RULES.areas) - 1)  # reached everywhere, so every skill is open
    for skill in SKILLS:
        day = quiet_day(skill)
        for index, area in enumerate(RULES.areas):
            await go_to(user, index)
            ids = [loc.id for loc in await areas.open_location_list(user, skill, day=day)]
            assert ids == [loc.id for loc in REG.locations[skill] if loc.fixed and loc.area == area.id], (skill, area.id)
            if not ids:
                assert f"No {skill} here" in await areas.next_location_hint(user, skill, day=day)


@pytest.mark.world
async def test_the_rotating_spot_opens_at_its_own_area_on_its_day(db):
    user = await User.get(1)
    await level_all(user, 50)
    await go_to(user, len(RULES.areas) - 1)
    bonus = areas.rotating_location(REG, 3)
    assert not bonus.fixed
    await go_to(user, RULES.area_index(bonus.area))
    assert bonus.id in [loc.id for loc in await areas.open_location_list(user, bonus.skill, day=3)]
    other = next(d for d in range(1000) if areas.rotating_location(REG, d).id != bonus.id)
    assert bonus.id not in [loc.id for loc in await areas.open_location_list(user, bonus.skill, day=other)]


@pytest.mark.world
async def test_the_second_skill_of_an_area_waits_on_a_level_in_the_first(db):
    user = await User.get(1)
    gate = RULES.gate("combat")
    assert await areas.gate_problem(user, "combat") == f"Combat opens when you {gate.skill} level {gate.level}."
    await user.update_skill(gate.skill, lambda s: setattr(s, "xp", User.level_to_xp(gate.level + 1)))
    assert await areas.is_open(user, "combat")


# ---- registry validation -----------------------------------------------------------------------------------------------------------------
@pytest.fixture
def data(tmp_path: Path) -> Path:
    for f in CONFIG_DIR.glob("*.toml"):
        shutil.copy(f, tmp_path / f.name)
    return tmp_path


def write_locations(path: Path, table: dict[str, list[tuple[str, str, str]]]):
    """Write locations.toml from (id, name, emoji) rows, in order. Tables are keyed by id, so a file cannot hold a duplicate id."""
    text = "".join(
        f"[{skill}.{loc_id}]\nname = {json.dumps(name, ensure_ascii=False)}\nemoji = {json.dumps(emoji, ensure_ascii=False)}\n\n"
        for skill, rows in table.items() for loc_id, name, emoji in rows
    )
    path.write_text(text, encoding="utf-8")


def shipped_table() -> dict[str, list[tuple[str, str, str]]]:
    return {skill: [(loc.id, loc.name, loc.emoji) for loc in REG.locations[skill]] for skill in SKILLS}


def test_a_skill_with_too_few_locations_is_rejected(data):
    table = shipped_table()
    table["farming"] = table["farming"][:-1]
    write_locations(data / "locations.toml", table)
    with pytest.raises(RegistryError, match="farming"):
        load_registry(data)


def test_a_missing_skill_is_rejected(data):
    table = shipped_table()
    del table["foraging"]
    write_locations(data / "locations.toml", table)
    with pytest.raises(RegistryError, match="foraging"):
        load_registry(data)


def test_fishing_with_different_first_ids_is_rejected(data):
    table = shipped_table()
    table["fishing"][0] = ("lake", *table["fishing"][0][1:])  # pond renamed: saved player state would break
    write_locations(data / "locations.toml", table)
    with pytest.raises(RegistryError, match="fishing"):
        load_registry(data)


def test_the_validator_reports_duplicate_ids_within_a_skill():
    # A TOML table cannot hold two ids with the same key, so the duplicate check is exercised on the built rows directly.
    locs = list(REG.locations["mining"])
    dup = locs[:-1] + [locs[0].model_copy(update={"n": len(locs)})]
    fake = SimpleNamespace(farming=REG.farming, items=REG.items, locations={**{s: REG.locations[s] for s in SKILLS if s != "mining"}, "mining": dup})
    problems = Registry._validate_locations(fake, RULES)
    assert any("mining" in p and "duplicate" in p for p in problems)
