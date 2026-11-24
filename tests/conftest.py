import os

os.environ["COCOCAP_NO_LOCAL_CONFIG"] = "1"  # the tests run on the shared numbers, never a personal configs/local/ overlay

import pytest
import pytest_asyncio
from sqlalchemy import update

from cococap.ui.nav import stop_all_tickers
from cococap.db import Database, close_database, get_database, init_database
from cococap.db.tables import UserRow
from cococap.registry import get_registry

# The tests are written against the shipped economy numbers. Tuning these in configs/economy.toml (a quick idle limit to try the party
# sweep, no starting luckbucks, ...) must not break them, so they run with these values whatever the file says.
_economy = get_registry().economy
for _name, _value in (("starting_luckbucks", 100), ("weekly_luckbucks", 100), ("party_idle_hours", 24)):
    _economy.__dict__[_name] = _value


@pytest_asyncio.fixture
async def db(tmp_path):
    """A fresh real SQLite database (file in a temp dir) with the production schema."""
    database = await init_database(Database.from_path(tmp_path / "test.db"))
    yield database
    await stop_all_tickers()  # a panel's self-refresh must not be mid-query when the database closes
    await close_database()


async def reach_area(user, area_id: str, go: bool = False) -> None:
    """Test helper for ``@pytest.mark.world`` tests: the player's ship has reached this area, so its gates open. The ship stays where it is
    (the starting area) unless ``go``, so the skill pages keep working at level 1."""
    from cococap.services import community

    reg = get_registry()
    index = next(i for i, a in enumerate(reg.areas.areas) if a.id == area_id)
    await community.update(f"ship:{user.id}", {"tier": 0, "current": 0, "highest": 0}, lambda d: d.update(highest=max(d.get("highest", 0), index), **({"current": index} if go else {})))


async def set_columns(user, **columns):
    """Test helper: write columns straight into a user's row and refresh the handle."""
    async with get_database().session() as session:
        await session.execute(update(UserRow).where(UserRow.discord_id == user.id).values(**columns))
    await user.refresh()


@pytest.fixture(autouse=True)
def _no_legacy_reset_in_ui_tests(request, monkeypatch):
    """Opening a screen runs the one-time tools reset, which would swap the tools a UI test sets up. Only
    test_legacy_tools.py runs the reset (it calls it directly)."""
    if request.module.__name__ == "test_legacy_tools":
        return
    from cococap.services import legacy_tools

    async def skip(user, rng, registry=None):
        return None

    monkeypatch.setattr(legacy_tools, "reset_player", skip)


@pytest.fixture(autouse=True)
def _tool_images_in_tmp(tmp_path, monkeypatch):
    """The Tools and Mastery pages cache pictures on disk; tests must not write into the real data/ folder."""
    from cococap import art_runtime, mastery_art

    monkeypatch.setattr(art_runtime, "CACHE_DIR", tmp_path / "tool_images")
    monkeypatch.setattr(mastery_art, "CACHE_DIR", tmp_path / "mastery_images")


@pytest.fixture(autouse=True)
def _no_fight_pauses(monkeypatch):
    """The fight screen sleeps between the steps of a round; tests don't wait."""
    from cococap.screens import fight

    monkeypatch.setattr(fight, "PAUSE", 0)


@pytest.fixture(autouse=True)
def _no_leftover_invites():
    """Pending party invites live in memory: never let one test's invite show up in the next."""
    from cococap.services import party_invites

    party_invites.clear()
    yield
    party_invites.clear()


@pytest.fixture(autouse=True)
def _no_leftover_mines():
    """Who is in a mine lives in memory (the magnet cannot be fed down there): never let one test's run block the next."""
    from cococap.services import mining

    mining._LIVE_RUNS.clear()
    yield
    mining._LIVE_RUNS.clear()


@pytest.fixture(autouse=True)
def _free_pickaxe(request, monkeypatch):
    """Mining needs a pickaxe. Most mining tests are about the mine itself, so they get a power-1 pickaxe for free,
    unless the player really has one equipped. Mark a test ``bare_hands`` to see the real no-pickaxe behaviour."""
    if request.node.get_closest_marker("bare_hands"):
        return
    from cococap.services import equipment

    real = equipment.equipped_stats

    async def with_default(user, skill, registry=None):
        found = await real(user, skill, registry)
        if found is None and skill == "mining":
            return equipment.EffectiveStats(power=1, requirement=0, stats={"power": 1.0})
        return found

    from cococap.screens import mining as mining_screen
    from cococap.services import mining as mining_service

    monkeypatch.setattr(mining_service, "equipped_stats", with_default)
    monkeypatch.setattr(mining_screen, "equipped_stats", with_default)


@pytest.fixture(autouse=True)
def _open_world(request, monkeypatch):
    """The map (docs/plans/map-world.md) opens skills and sites by area, puts each skill's spots in only some areas and gives
    every area its own merchant. Most tests are about a skill or a page, not the map, so by default every skill and site is
    open, every location of a skill is usable at its level wherever you are, and every merchant (and part shop) sells everything, anywhere.
    Mark a test ``world`` to run the real map rules."""
    if request.node.get_closest_marker("world"):
        return
    from cococap.services import areas

    async def no_problem(user, feature, registry=None):
        return None

    async def every_spot(user, skill, registry=None, day=None):
        reg = registry or get_registry()
        level = await areas.skill_level(user, skill)
        return [loc for loc in reg.locations.get(skill, []) if loc.min_level <= level]

    async def sells_all(user, item_id, registry=None):
        return True

    monkeypatch.setattr(areas, "gate_problem", no_problem)
    monkeypatch.setattr(areas, "open_location_list", every_spot)
    monkeypatch.setattr(areas, "merchant_sells", sells_all)
    from cococap.services import market

    async def anywhere(user, shop, registry=None, now=None):
        return None

    monkeypatch.setattr(market, "where_text", anywhere)  # the part shops open wherever you are
    from cococap.services import forge

    async def forge_anywhere(user, registry=None):
        return None

    monkeypatch.setattr(forge, "where_text", forge_anywhere)  # the Forge works wherever you are

    async def wizard_anywhere(user, imbuer_id, registry=None):
        return None

    monkeypatch.setattr(forge, "imbuer_where_text", wizard_anywhere)  # and so do the wizards


@pytest.fixture(autouse=True)
def _quiet_levelups(request, monkeypatch):
    """A level-up pays rewards (bits, items, parts) and opens its own Level up! screen (docs/plans/levelup-rewards.md). Most tests are
    about the click itself, not the level it happens to cross, so by default levels are tracked but nothing is paid or shown.
    Mark a test ``levelups`` for the real thing."""
    if request.node.get_closest_marker("levelups"):
        return
    from cococap.ui import levelup

    async def nothing(user, seen):
        return [], [], await levelup.snapshot(user)

    monkeypatch.setattr(levelup, "rewards", nothing)


@pytest.fixture(autouse=True)
def _no_nit_drops(request):
    """Every skill action and won fight drops a few nits (smithing.roll_extras). Most tests count or compare drops, so by default
    none drop. Mark a test ``nits`` for the real drops (the config's nit_min..nit_max)."""
    if request.node.get_closest_marker("nits"):
        yield
        return
    from cococap.registry import get_registry

    extras = get_registry().smithing.extras
    old = extras.nit_max
    object.__setattr__(extras, "nit_max", 0)  # (the models are frozen)
    yield
    object.__setattr__(extras, "nit_max", old)


def with_signature_drops(reg):
    """A copy of the registry whose tree species have two signature drops each (the shipped data has none, since the old species
    materials were removed). Lets the tests keep covering the mechanic: birch drops clay/sapphire, every other species coal/emerald."""
    import copy

    from cococap.registry.models import SpeciesDrop

    pairs = {"birch": ("material_clay", "material_sapphire")}
    species = []
    for sp in reg.foraging.species:
        common, rare = pairs.get(sp.id, ("material_coal", "material_emerald"))
        drops = [SpeciesDrop(item=common, rate=0.3, min=1, max=2), SpeciesDrop(item=rare, rate=0.02, min=1, max=1)]
        species.append(sp.model_copy(update={"drops": drops}))
    other = copy.copy(reg)
    other.foraging = reg.foraging.model_copy(update={"species": species})
    return other
