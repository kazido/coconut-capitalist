"""The Forge: the specialty weapon types are made only there, in its area, for nits (services/forge.py)."""

import random

import pytest

from cococap.constants import WEAPON_KINDS
from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.services import community, forge, smithing
from cococap.user import User
from tests.test_hub import all_text, hub

REG = get_registry()
NIT = REG.smithing.extras.nit
SPECIAL = smithing.forge_kinds()
BASIC = smithing.basic_kinds()


async def stand_in(user: User, area_id: str, highest: str | None = None) -> None:
    """Put the player in `area_id` (their furthest reached area is `highest`, default the same)."""
    here = REG.areas.area_index(area_id)
    top = REG.areas.area_index(highest) if highest else here
    await community.update(f"ship:{user.id}", {"tier": 0, "current": 0, "highest": 0}, lambda d: d.update(highest=top, current=here))


async def stocked(tier=1, nits=True):
    user = await User.get(1)
    core = await user.give_instance("part_core", rolled={"tier": tier})
    binding = await user.give_instance("part_binding", rolled={"tier": tier})
    if nits:
        await user.add_item(NIT, 100_000)
    return user, core, binding


def test_the_forge_and_the_smithing_page_split_the_twelve_weapon_types():
    assert set(SPECIAL) | set(BASIC) == set(WEAPON_KINDS) and not set(SPECIAL) & set(BASIC)
    assert len(BASIC) == len(REG.combat.classes)  # one basic weapon per class
    assert all(any(k in c.weapons for k in BASIC) for c in REG.combat.classes.values())


@pytest.mark.parametrize("kind", SPECIAL)
async def test_the_smithing_page_refuses_a_specialty_weapon_and_uses_nothing_up(db, kind):
    user, core, binding = await stocked()
    with pytest.raises(GameRuleError, match="Forge"):
        await smithing.smith_weapon(user, kind, core.id, binding.id, {}, random.Random(0), registry=REG)
    assert await user.item_quantity(NIT) == 100_000
    assert {core.id, binding.id} <= {i.id for i in await user.instances()}


@pytest.mark.parametrize("kind", BASIC)
async def test_the_forge_does_not_make_the_basic_weapons(db, kind):
    user, core, binding = await stocked()
    with pytest.raises(GameRuleError, match="Smithing"):
        await forge.forge_weapon(user, kind, core.id, binding.id, {}, random.Random(0), REG)


@pytest.mark.parametrize("kind", SPECIAL)
async def test_the_forge_makes_each_specialty_weapon_and_charges_nits(db, kind):
    user, core, binding = await stocked(tier=2)
    weapon = await forge.forge_weapon(user, kind, core.id, binding.id, {}, random.Random(0), REG)
    assert REG.item(weapon.template_id).tool.kind == kind and set(weapon.parts) == {"core", "binding"}
    assert await user.item_quantity(NIT) == 100_000 - smithing.nit_cost((2, 2), REG)
    assert await user.get_stat("forged") == 1 and await user.get_stat("smithed_weapons") == 1  # (quests)


async def test_the_forge_refuses_when_nits_are_short_and_keeps_the_parts(db):
    user, core, binding = await stocked(tier=3, nits=False)
    with pytest.raises(GameRuleError, match="nits"):
        await forge.forge_weapon(user, SPECIAL[0], core.id, binding.id, {}, random.Random(0), REG)
    assert {core.id, binding.id} <= {i.id for i in await user.instances()}


@pytest.mark.world
async def test_the_forge_is_shut_until_its_gate_area_and_works_only_there(db):
    user, core, binding = await stocked()
    gate = REG.areas.gate("forge")
    assert not await forge.is_here(user)
    with pytest.raises(GameRuleError, match=REG.areas.areas[REG.areas.area_index(gate.area)].name):
        await forge.forge_weapon(user, SPECIAL[0], core.id, binding.id, {}, random.Random(0), REG)
    await stand_in(user, REG.areas.areas[REG.areas.area_index(gate.area) + 1].id, highest=REG.areas.areas[-1].id)  # reached, but far away
    with pytest.raises(GameRuleError, match="is in"):
        await forge.forge_weapon(user, SPECIAL[0], core.id, binding.id, {}, random.Random(0), REG)
    await stand_in(user, gate.area, highest=REG.areas.areas[-1].id)
    assert await forge.is_here(user)
    await forge.forge_weapon(user, SPECIAL[0], core.id, binding.id, {}, random.Random(0), REG)


@pytest.mark.world
async def test_the_map_shows_the_forge_only_in_its_area(db):
    user = await User.get(1)
    gate = REG.areas.gate("forge")
    after = REG.areas.areas[REG.areas.area_index(gate.area) + 1].id
    await stand_in(user, gate.area, highest=after)
    nav, _ = await hub("map", tab="shops")
    assert REG.forge.name in all_text(nav)
    await stand_in(user, after)
    nav, _ = await hub("map", tab="shops")
    assert REG.forge.name not in all_text(nav)


@pytest.mark.world
async def test_the_forge_screen_says_why_it_is_shut(db):
    nav, _ = await hub("forge")
    assert nav.screen.id == "forge" and REG.areas.areas[REG.areas.area_index(REG.areas.gate("forge").area)].name in all_text(nav)
