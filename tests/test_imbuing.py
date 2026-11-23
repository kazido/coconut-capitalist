"""Imbuing: two wizards put an element on loose weapon parts (services/forge.py, screens/imbue.py)."""

import random

import pytest

from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.services import community, forge, smithing
from cococap.user import User
from tests.test_hub import all_text, choose, click, hub, select_named

REG = get_registry()
NIT = REG.smithing.extras.nit
DUNE = REG.forge.imbuer("dune_wizard")
GLADE = REG.forge.imbuer("glade_wizard")
ELEMENTS = [e.id for e in REG.forge.elements]


async def stand_in(user: User, area_id: str) -> None:
    index = REG.areas.area_index(area_id)
    await community.update(f"ship:{user.id}", {"tier": 0, "current": 0, "highest": 0},
                           lambda d: d.update(highest=len(REG.areas.areas) - 1, current=index))


async def ready(slot="core", tier=2, spirits=("fire",), bits=10**9):
    user = await User.get(1)
    part = await user.give_instance(f"part_{slot}", rolled={"tier": tier})
    for e in spirits:
        await user.add_item(forge.spirit_of(e), 1)
    await user.add_bits(bits)
    return user, part


def test_the_two_wizards_split_the_weapon_parts_and_every_element_has_a_spirit():
    assert {DUNE.part, GLADE.part} == {"core", "binding"}
    assert all(forge.spirit_of(e) in REG.items for e in ELEMENTS) and len(ELEMENTS) == 6


async def test_the_dune_wizard_imbues_a_core_for_a_spirit_and_a_fee(db):
    user, core = await ready("core", tier=3)
    bits = await user.get_bits()
    imbued = await forge.imbue(user, "dune_wizard", core.id, "fire", REG)
    assert smithing.element_of(imbued) == "fire" and imbued.rolled["tier"] == 3  # the tier is kept
    assert await user.item_quantity(forge.spirit_of("fire")) == 0
    assert await user.get_bits() == bits - DUNE.fee[2]
    assert await user.get_stat("imbued:core") == 1 and await user.get_stat("imbued:binding") == 0  # (quests)


async def test_each_wizard_takes_only_his_own_part_type(db):
    user, core = await ready("core", spirits=("fire", "fire"))
    binding = await user.give_instance("part_binding", rolled={"tier": 1})
    base = await user.give_instance("part_base", rolled={"tier": 1})
    for who, wrong in (("dune_wizard", binding), ("dune_wizard", base), ("glade_wizard", core)):
        with pytest.raises(GameRuleError, match="only imbues"):
            await forge.imbue(user, who, wrong.id, "fire", REG)
    assert await user.item_quantity(forge.spirit_of("fire")) == 2  # nothing was used
    assert smithing.element_of(await forge.imbue(user, "glade_wizard", binding.id, "fire", REG)) == "fire"


async def test_imbuing_needs_the_matching_spirit_and_takes_nothing_without_it(db):
    user, core = await ready("core", spirits=("frost",))
    bits = await user.get_bits()
    with pytest.raises(GameRuleError, match="Spirit of Fire"):
        await forge.imbue(user, "dune_wizard", core.id, "fire", REG)
    assert await user.item_quantity(forge.spirit_of("frost")) == 1 and await user.get_bits() == bits
    assert smithing.element_of(await user.instance(core.id)) is None


async def test_imbuing_needs_the_fee_and_keeps_the_spirit_when_short(db):
    user, core = await ready("core", tier=4, bits=0)
    await user.remove_bits(await user.get_bits())
    with pytest.raises(GameRuleError, match="bits"):
        await forge.imbue(user, "dune_wizard", core.id, "fire", REG)
    assert await user.item_quantity(forge.spirit_of("fire")) == 1


async def test_a_part_holds_one_element_and_imbuing_again_replaces_it(db):
    user, core = await ready("core", spirits=("fire", "fire", "storm"))
    await forge.imbue(user, "dune_wizard", core.id, "fire", REG)
    with pytest.raises(GameRuleError, match="already imbued"):
        await forge.imbue(user, "dune_wizard", core.id, "fire", REG)
    assert smithing.element_of(await forge.imbue(user, "dune_wizard", core.id, "storm", REG)) == "storm"
    assert await user.item_quantity(forge.spirit_of("fire")) == 1  # (the refused try cost nothing)


async def test_unknown_element_and_parts_you_do_not_own_are_refused(db):
    user, core = await ready("core")
    with pytest.raises(GameRuleError):
        await forge.imbue(user, "dune_wizard", core.id, "poison", REG)
    with pytest.raises(GameRuleError):
        await forge.imbue(user, "dune_wizard", 99999, "fire", REG)


@pytest.mark.world
async def test_a_wizard_works_only_in_his_own_area(db):
    user, core = await ready("core")
    gate = REG.areas.gate("dune_wizard")
    with pytest.raises(GameRuleError, match=REG.areas.areas[REG.areas.area_index(gate.area)].name):
        await forge.imbue(user, "dune_wizard", core.id, "fire", REG)  # not reached yet
    await stand_in(user, "slime_hill")
    with pytest.raises(GameRuleError, match="is in"):
        await forge.imbue(user, "dune_wizard", core.id, "fire", REG)
    assert await user.item_quantity(forge.spirit_of("fire")) == 1
    await stand_in(user, gate.area)
    await forge.imbue(user, "dune_wizard", core.id, "fire", REG)
    # his brother stands in a later area
    binding = await user.give_instance("part_binding", rolled={"tier": 1})
    await user.add_item(forge.spirit_of("fire"), 1)
    with pytest.raises(GameRuleError, match="is in"):
        await forge.imbue(user, "glade_wizard", binding.id, "fire", REG)
    await stand_in(user, REG.areas.gate("glade_wizard").area)
    await forge.imbue(user, "glade_wizard", binding.id, "fire", REG)


async def test_a_forged_weapon_carries_its_parts_elements_and_salvage_gives_them_back(db):
    user, core = await ready("core", spirits=("fire", "frost"))
    binding = await user.give_instance("part_binding", rolled={"tier": 2})
    await forge.imbue(user, "dune_wizard", core.id, "fire", REG)
    await forge.imbue(user, "glade_wizard", binding.id, "frost", REG)
    await user.add_item(NIT, 100_000)
    weapon = await smithing.smith_weapon(user, smithing.basic_kinds()[0], core.id, binding.id, {}, random.Random(0), registry=REG)
    assert weapon.parts["core"]["element"] == "fire" and weapon.parts["binding"]["element"] == "frost"
    assert forge.weapon_elements(weapon) == ["fire", "frost"]
    assert "element" not in weapon.rolled
    # someone else's smithing: salvage returns parts that still hold their elements
    await user.set_instance_parts(weapon.id, weapon.parts)
    other = await user.give_instance(weapon.template_id, smith_id=user.id + 1000, parts=weapon.parts, quality="Crude")
    parts = await smithing.salvage(user, other.id, REG)
    assert sorted(smithing.element_of(p) for p in parts) == ["fire", "frost"]


async def test_swapping_a_part_moves_elements_with_the_parts(db):
    user, core = await ready("core", spirits=("fire", "shadow"))
    binding = await user.give_instance("part_binding", rolled={"tier": 1})
    await forge.imbue(user, "dune_wizard", core.id, "fire", REG)
    await user.add_item(NIT, 100_000)
    weapon = await smithing.smith_weapon(user, smithing.basic_kinds()[0], core.id, binding.id, {}, random.Random(0), registry=REG)
    new_core = await user.give_instance("part_core", rolled={"tier": 1})
    await forge.imbue(user, "dune_wizard", new_core.id, "shadow", REG)
    await smithing.add_smithing_xp(user, 10**9)
    old = await smithing.swap_part(user, weapon.id, "core", new_core.id, None, REG)
    assert smithing.element_of(old) == "fire"  # the old core comes back with its element
    assert forge.weapon_elements(await user.instance(weapon.id)) == ["shadow"]


def test_part_labels_show_the_element():
    plain = smithing.part_label("core", 3)
    assert smithing.part_label("core", 3, element="fire", plain=True) == f"{plain} {REG.forge.element('fire').glyph}"


async def test_the_wizard_screen_imbues_the_picked_part_with_the_picked_element(db):
    user, core = await ready("core", spirits=("light",))
    nav, inter = await hub("imbue", imbuer="dune_wizard")
    assert DUNE.name in all_text(nav)
    await choose(nav, inter, select_named(nav, "Pick a core"), str(core.id))
    await choose(nav, inter, select_named(nav, "Pick an element"), "light")
    await click(nav, inter, "Imbue")
    assert smithing.element_of(await user.instance(core.id)) == "light"
    assert "Imbued" in all_text(nav)


async def test_the_wizard_screen_lists_only_his_part_type(db):
    user, core = await ready("core")
    await user.give_instance("part_binding", rolled={"tier": 1})
    nav, _ = await hub("imbue", imbuer="dune_wizard")
    options = select_named(nav, "Pick a core").options
    assert [o.value for o in options] == [str(core.id)]


@pytest.mark.world
async def test_the_map_shows_a_wizard_only_in_his_area_and_he_greets_you_first(db):
    user = await User.get(1)
    await stand_in(user, "twilight_desert")
    nav, inter = await hub("map", tab="shops")
    assert DUNE.name in all_text(nav) and GLADE.name not in all_text(nav)
    from tests.test_hub import buttons

    section_buttons = [b for b in buttons(nav) if b.label == "Open"]
    assert section_buttons
