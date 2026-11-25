"""The Smithing and Parts tabs of the Tools page (screens/smithing.py)."""

import pytest

from cococap.constants import STARTER_TOOLS, WEAPON_KINDS
from cococap.registry import get_registry
from cococap.services import combat, smithing
from cococap.user import User
from tests.test_hub import all_text, buttons, choose, click, hub, select_named, selects

RULES = get_registry().smithing
COMBAT = get_registry().combat


def _kind_tool(kind: str) -> str:
    return next(i for i in STARTER_TOOLS if get_registry().item(i).tool.kind == kind)


def _pane_selects(nav):
    # The tab dropdown ("Choose a tab") is not part of the smithing pane.
    return [s for s in selects(nav) if not s.placeholder.startswith("Choose a tab")]


async def _give_part(user: User, slot: str, tier: int = 1, traits: list[str] | None = None):
    return await user.give_instance(f"part_{slot}", rolled={"tier": tier}, traits=traits or [])


async def test_smithing_tab_builds_a_tool_from_two_parts(db):
    user_1 = await User.get(1)
    kind = RULES.traits_for("pickaxe")[0].id
    base = await _give_part(user_1, "base", 1, [kind])
    trim = await _give_part(user_1, "trim", 1)

    nav, inter = await hub("smithing", tab="smithing")
    assert nav.screen.tab == "smithing"
    await choose(nav, inter, select_named(nav, "Pick a tool or a weapon"), "pickaxe")
    await click(nav, inter, "Pick")
    await choose(nav, inter, select_named(nav, "Base trait"), kind)
    await click(nav, inter, "Pick")
    assert "Preview" in all_text(nav) and "power" in all_text(nav)
    await click(nav, inter, "Smith")

    tools = [i for i in await user_1.instances() if i.smith_id == user_1.id]
    assert len(tools) == 1
    assert tools[0].parts["base"]["trait"] == kind
    assert not [i for i in await user_1.instances() if i.template_id.startswith("part_")]
    assert nav.screen.step == 0


async def _forge_one(screen: str, kind: str, via_class: bool):
    """Smith/forge one weapon of `kind` through the screens; returns the new weapon and the player."""
    user_1 = await User.get(1)
    trait = RULES.weapon_trait_pool[0].id
    await _give_part(user_1, "core", 1, [trait])
    await _give_part(user_1, "binding", 1)
    await _give_part(user_1, "base", 1)  # a tool part must not be asked for
    await user_1.add_item(RULES.extras.nit, 100_000)  # weapons cost nits

    nav, inter = await (hub("smithing", tab="smithing") if screen == "smithing" else hub("forge"))
    klass = next(cid for cid, c in COMBAT.classes.items() if kind in c.weapons)
    if via_class:  # the Forge: a class opens a second dropdown of its specialty weapon types
        await choose(nav, inter, select_named(nav, "Pick a class"), f"class:{klass}")
        assert nav.screen.step == 0 and len(_pane_selects(nav)) == 2
        await choose(nav, inter, select_named(nav, "Pick a weapon type"), kind)
    else:
        await choose(nav, inter, select_named(nav, "Pick a tool or a weapon"), kind)
    assert "Step 1/2" in all_text(nav) and "Core" in all_text(nav)
    await click(nav, inter, "Pick")
    await choose(nav, inter, select_named(nav, "Core trait"), trait)
    await click(nav, inter, "Pick")
    assert "Preview" in all_text(nav) and "nits" in all_text(nav)
    await click(nav, inter, "Smith")
    weapons = [i for i in await user_1.instances() if i.smith_id == user_1.id]
    assert len(weapons) == 1 and set(weapons[0].parts) == {"core", "binding"} and weapons[0].parts["core"]["trait"] == trait
    assert get_registry().item(weapons[0].template_id).tool.kind == kind
    assert combat.class_for(kind) is COMBAT.classes[klass]
    assert [i.template_id for i in await user_1.instances() if i.template_id.startswith("part_")] == ["part_base"]


@pytest.mark.parametrize("kind", smithing.basic_kinds())
async def test_smithing_tab_builds_each_basic_weapon_from_two_parts(db, kind):
    await _forge_one("smithing", kind, via_class=False)


@pytest.mark.parametrize("kind", smithing.forge_kinds())
async def test_the_forge_builds_each_specialty_weapon_from_two_parts(db, kind):
    await _forge_one("forge", kind, via_class=True)


async def test_the_smithing_tab_lists_only_the_basic_weapons_and_points_to_the_forge(db):
    user_1 = await User.get(1)
    await _give_part(user_1, "core", 1)
    nav, _ = await hub("smithing", tab="smithing")
    values = {o.value for o in select_named(nav, "Pick a tool or a weapon").options}
    assert set(smithing.basic_kinds()) <= values and not values & set(smithing.forge_kinds())
    assert "Forge" in all_text(nav)


async def test_no_smithing_step_shows_more_than_two_dropdowns(db):
    user_1 = await User.get(1)
    kind = RULES.traits_for("pickaxe")[0].id
    base = await _give_part(user_1, "base", 1, [kind])
    await _give_part(user_1, "trim", 1)

    nav, inter = await hub("smithing", tab="smithing")
    assert len(_pane_selects(nav)) <= 2
    await choose(nav, inter, select_named(nav, "Pick a tool or a weapon"), "pickaxe")
    assert len(_pane_selects(nav)) <= 2
    assert len(_pane_selects(nav)) == 1
    await click(nav, inter, "Pick")
    assert len(_pane_selects(nav)) == 1
    await choose(nav, inter, select_named(nav, "Base trait"), kind)
    await click(nav, inter, "Pick")
    assert len(_pane_selects(nav)) <= 2


async def test_smithing_back_returns_to_previous_step_and_keeps_picks(db):
    user_1 = await User.get(1)
    kind = RULES.traits_for("pickaxe")[0].id
    base = await _give_part(user_1, "base", 1, [kind])
    trim = await _give_part(user_1, "trim", 1)

    nav, inter = await hub("smithing", tab="smithing")
    await choose(nav, inter, select_named(nav, "Pick a tool or a weapon"), "pickaxe")
    await click(nav, inter, "Pick")
    await choose(nav, inter, select_named(nav, "Base trait"), kind)
    await click(nav, inter, "Back")

    assert nav.screen.step == 1
    assert "Step 1/2" in all_text(nav)
    assert nav.screen.chosen["base"] == base.id and nav.screen.picks[base.id] == [kind]
    await click(nav, inter, "Back")
    assert nav.screen.step == 0 and nav.screen.kind == "pickaxe"


async def test_smithing_tab_without_parts_says_where_parts_come_from(db):
    user_1 = await User.get(1)
    nav, _ = await hub("smithing", tab="smithing")
    assert "skill actions" in all_text(nav)


async def test_parts_tab_lists_parts_by_type(db):
    user_1 = await User.get(1)
    trait = RULES.trait_pool[0].id
    await _give_part(user_1, "base", 2, [trait])
    nav, _ = await hub("smithing", tab="parts")
    text = all_text(nav)
    assert "Base" in text and "T2" in text and smithing.trait_icons([trait], RULES, plain=True) in text
    assert RULES.trait(trait).name in text


async def test_parts_tab_shows_one_part_type_and_one_trait_at_a_time(db):
    """The page lists one part type (picked from a dropdown) and shows a trait's full text only once it is picked, so it stays
    short however many parts and traits there are. Weapon part types offer the weapon traits."""
    user_1 = await User.get(1)
    await _give_part(user_1, "base", 1)
    await _give_part(user_1, "core", 3)
    nav, inter = await hub("smithing", tab="parts")
    assert "Tool base parts" in all_text(nav) and "Weapon core parts" not in all_text(nav)
    tool_trait = RULES.trait_pool[0]
    assert [o.value for o in select_named(nav, "What does a trait do?").options] == [t.id for t in RULES.trait_pool[:25]]
    assert smithing.trait_effect(tool_trait.id, RULES) not in all_text(nav)  # no trait text until one is picked

    await choose(nav, inter, select_named(nav, "What does a trait do?"), tool_trait.id)
    assert smithing.trait_effect(tool_trait.id, RULES) in all_text(nav)

    await choose(nav, inter, select_named(nav, "Show parts"), "core")
    text = all_text(nav)
    assert "Weapon core parts" in text and "T3" in text
    assert [o.value for o in select_named(nav, "What does a trait do?").options] == [t.id for t in RULES.weapon_trait_pool[:25]]
    assert smithing.trait_effect(tool_trait.id, RULES) not in text  # a tool trait's text goes when weapon parts are shown


async def test_parts_tab_salvages_a_tool_smithed_by_someone_else(db):
    user_1 = await User.get(1)
    tool = await user_1.give_instance(
        _kind_tool("pickaxe"), smith_id=user_1.id + 1000,
        parts={s: {"tier": 1, "trait": None} for s in smithing.PART_TYPES}, quality=RULES.grades[0].name,
    )
    nav, inter = await hub("smithing", tab="parts")
    await choose(nav, inter, select_named(nav, "Pick a tool to salvage"), str(tool.id))
    await click(nav, inter, "Salvage")

    assert await user_1.instance(tool.id) is None
    got = [i.template_id for i in await user_1.instances() if i.template_id.startswith("part_")]
    assert sorted(got) == ["part_base", "part_trim"]


async def test_tools_list_shows_quality_and_trait_of_smithed_tool(db):
    user_1 = await User.get(1)
    trait = RULES.traits_for("pickaxe")[0].id
    await user_1.give_instance(
        _kind_tool("pickaxe"), smith_id=user_1.id,
        parts={"base": {"tier": 1, "trait": trait}, "trim": {"tier": 1, "trait": None}},
        quality=RULES.grades[0].name,
    )
    nav, _ = await hub("tools")
    text = all_text(nav)
    assert RULES.grades[0].name in text and smithing.trait_icons([trait], RULES) in text


async def test_parts_tab_hides_salvage_when_nothing_can_be_salvaged(db):
    user_1 = await User.get(1)
    nav, _ = await hub("smithing", tab="parts")
    assert "Salvage" not in [b.label for b in buttons(nav)]
    assert not any(sel.placeholder.startswith("Pick a tool to salvage") for sel in selects(nav))


async def test_the_tools_page_shows_a_big_picture_of_a_smithed_tool(db, monkeypatch):
    """Each part is drawn in its own tier's colour (art_runtime); a weapon has no layered art yet, so it shows no picture."""
    from cococap import art_runtime

    drawn = []
    real = art_runtime.render_tool
    monkeypatch.setattr(art_runtime, "render_tool", lambda kind, *t, **kw: drawn.append((kind, t)) or real(kind, *t, scale=2, cache_dir=None))
    user = await User.get(1)
    await smithing.grant_tool(user, "pickaxe", 4)
    nav, _ = await hub("tools")
    assert drawn == [("pickaxe", (4, 4, 4))]
    assert any(name == "tool.png" and data.startswith(b"\x89PNG") for name, data in nav._files)

