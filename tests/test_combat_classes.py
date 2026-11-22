"""The four combat classes: the weapon in the combat slot picks the kit (configs/combat.toml [classes])."""

import pytest

from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.registry.loader import _validate_combat
from cococap.constants import WEAPON_KINDS
from cococap.registry.models import KitSkill
from cococap.services import combat, equipment
from cococap.user import User

REG = get_registry()
WEAPONS = {kind: f"tool_{kind}_starter" for kind in WEAPON_KINDS}
CLASS_OF = {kind: cid for cid, c in REG.combat.classes.items() for kind in c.weapons}


def _tiered(tier_core: int, tier_binding: int | None = None) -> dict:
    return {"core": {"tier": tier_core, "trait": None}, "binding": {"tier": tier_binding or tier_core, "trait": None}}


async def test_each_weapon_equips_into_combat_and_picks_its_own_kit(db):
    for kind, template in WEAPONS.items():
        user = await User.get(1)
        item = await user.give_instance(template)
        await equipment.equip(user, "combat", item.id)
        cls = REG.combat.classes[CLASS_OF[kind]]
        unit = await combat.build_player(user)
        kit = REG.combat.weapons[kind].kit
        assert unit.skills == [k.skill for k in kit if k.level <= 1 and k.tier <= 1][: combat.LOADOUT_SIZE]  # class level 1, tier 1 on a fresh account
        assert combat.class_for(kind) is cls and unit.resource_kind == cls.resource
        assert (await combat.current_class(user))[0] == CLASS_OF[kind]  # the class follows the weapon type


def test_the_twelve_weapon_types_cover_the_four_classes_three_each():
    assert len(WEAPON_KINDS) == 12 and set(REG.combat.weapons) == set(WEAPON_KINDS)
    assert {cid: len(c.weapons) for cid, c in REG.combat.classes.items()} == {"melee": 3, "archer": 3, "wizard": 3, "tank": 3}
    for kind in WEAPON_KINDS:
        assert len(REG.combat.weapons[kind].kit) == 8
        assert [(k.level, k.tier) for k in REG.combat.weapons[kind].kit][4:] == [(6, 3), (10, 5), (15, 7), (20, 8)]  # slots 5-8 open by tier


async def test_a_weapon_types_pool_unlocks_by_weapon_tier_and_class_level(db):
    """A T1 weapon has slots 1-4; class level alone does not open slot 5 (it needs a T3 weapon); both together do."""
    from cococap.services import smithing

    user = await User.get(1)
    kind = "battleaxe"
    kit = REG.combat.weapons[kind].kit
    await user.update_skill("combat", lambda s: s.class_xp.__setitem__("melee", User.level_to_xp(max(k.level for k in kit)) + 1))
    assert combat.unlocked_skills(kind, 99, 1) == [k.skill for k in kit[:4]]
    for tier, slots in ((3, 5), (5, 6), (7, 7), (8, 8)):
        assert combat.unlocked_skills(kind, 99, tier) == [k.skill for k in kit[:slots]]
    assert combat.unlocked_skills(kind, 0, 8) == [k.skill for k in kit[:4]]  # tier alone does not skip the class level
    t1 = await user.give_instance(WEAPONS[kind])
    t3 = await user.give_instance(WEAPONS[kind], parts=_tiered(3), quality="Crude")
    mixed = await user.give_instance(WEAPONS[kind], parts=_tiered(8, 3), quality="Crude")
    low = await user.give_instance(WEAPONS[kind], parts=_tiered(8, 2), quality="Crude")
    assert [smithing.weapon_tier(w) for w in (t1, t3, mixed, low)] == [1, 3, 3, 2]  # a weapon's tier is its lowest part tier
    await equipment.equip(user, "combat", t1.id)
    assert (await combat.build_player(user)).skills == [k.skill for k in kit[:4]]
    await equipment.equip(user, "combat", t3.id)
    await combat.set_loadout(user, [kit[0].skill, kit[4].skill])  # the tier-3 slot is pickable now
    assert (await combat.build_player(user)).skills == [kit[0].skill, kit[4].skill]
    await equipment.equip(user, "combat", t1.id)
    with pytest.raises(GameRuleError):
        await combat.set_loadout(user, [kit[0].skill, kit[4].skill])  # ... but not with the tier-1 weapon


async def test_switching_weapon_type_inside_a_class_keeps_the_class_level(db):
    user = await User.get(1)
    sword = await user.give_instance(WEAPONS["sword"])
    daggers = await user.give_instance(WEAPONS["daggers"])
    await user.update_skill("combat", lambda s: s.class_xp.__setitem__("melee", 500))
    await combat.switch_weapon(user, "daggers")
    assert (await user.equipped_instance("combat")).id == daggers.id
    level = (await combat.current_class(user))[1]
    await combat.switch_weapon(user, "sword")
    assert (await user.equipped_instance("combat")).id == sword.id and (await combat.current_class(user)) == ("melee", level)
    with pytest.raises(GameRuleError):
        await combat.switch_weapon(user, "orb")


async def test_kit_skills_unlock_with_combat_level(db):
    user = await User.get(1)
    item = await user.give_instance(WEAPONS["bow"], parts=_tiered(8), quality="Crude")
    await equipment.equip(user, "combat", item.id)
    kit = REG.combat.weapons["bow"].kit
    unit = await combat.build_player(user)
    assert all(k.skill not in unit.skills for k in kit if k.level > 0)
    xp = User.level_to_xp(max(k.level for k in kit)) + 1  # +1: float rounding
    await user.update_skill("combat", lambda s: s.class_xp.__setitem__("archer", xp))
    assert (await combat.build_player(user)).skills == [k.skill for k in kit][: combat.LOADOUT_SIZE]


async def test_loadout_picks_which_unlocked_skills_are_on_the_buttons(db):
    user = await User.get(1)
    await equipment.equip(user, "combat", (await user.give_instance(WEAPONS["bow"], parts=_tiered(8), quality="Crude")).id)
    kit = REG.combat.weapons["bow"].kit
    await user.update_skill("combat", lambda s: s.class_xp.__setitem__("archer", User.level_to_xp(max(k.level for k in kit)) + 1))
    last = kit[-1].skill
    await combat.set_loadout(user, [kit[0].skill, last])
    assert (await combat.build_player(user)).skills == [kit[0].skill, last]
    with pytest.raises(GameRuleError):
        await combat.set_loadout(user, [])
    with pytest.raises(GameRuleError):
        await combat.set_loadout(user, ["not_a_skill"])


async def test_bare_hands_use_the_default_kit(db):
    user = await User.get(1)
    assert (await combat.build_player(user)).skills == REG.combat.kits["default"]
    assert combat.class_for(None) is None


def test_loader_rejects_a_weapon_whose_first_skill_has_a_cooldown():
    rules = REG.combat
    sword = rules.weapons["sword"]
    bad = sword.model_copy(update={"kit": [KitSkill(skill="cleave", level=0), *sword.kit[1:]]})
    problems = _validate_combat(REG, rules.model_copy(update={"weapons": {**rules.weapons, "sword": bad}}))
    assert any("sword" in p and "no cooldown" in p for p in problems)
    assert _validate_combat(REG, rules) == []
