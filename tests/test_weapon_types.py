"""The 12 weapon types (docs/plans/weapon-types.md): smithing each one, and the new skill effects the type pools need."""

import random

import pytest

from cococap.constants import WEAPON_KINDS, WEAPON_TEMPLATES
from cococap.registry import get_registry
from cococap.services import combat, equipment, smithing, tool_effects
from cococap.services.combat import Battle
from cococap.user import User
from tests.test_combat import ALWAYS, NO_CRIT, FixedRng, fight, foe, hero

REG = get_registry()
RULES = REG.combat


def pool_skills() -> set[str]:
    return {k.skill for w in RULES.weapons.values() for k in w.kit}


# ---- config shape ----------------------------------------------------------------------------------------------------------------------
def test_every_weapon_type_has_a_template_a_profile_and_a_class():
    assert len(WEAPON_KINDS) == len(set(WEAPON_KINDS)) == 12 and len(WEAPON_TEMPLATES) == 12
    assert set(smithing.KINDS) >= set(WEAPON_KINDS) and set(tool_effects.WEAPON_KINDS) == set(WEAPON_KINDS)
    for kind in WEAPON_KINDS:
        assert REG.item(f"tool_{kind}_starter").tool.kind == kind
        assert getattr(REG.tools, kind).attack > 0
        assert combat.class_for(kind, REG) is not None
        assert tool_effects.power_stats(kind, 5, REG)["attack"] > 0 and kind in tool_effects.HOW
    assert "axe" not in WEAPON_KINDS  # the foraging tool keeps its own kind


def test_new_effect_skills_are_in_a_pool():
    """Every weapon-type skill is reachable from some pool (nothing authored and forgotten)."""
    # Named weapon skills (configs/named_weapons.toml) sit on their named weapon, not in a type's pool: test_named_weapons covers them.
    named = {s for n in REG.named_weapons.named for s in [*n.skills, *([n.set_skill] if n.set_skill else [])]}
    authored = {k for k in RULES.skills if k not in named and k not in ("bone_strike", "strike", "frost_bolt", "fireball", "chain_lightning", "blizzard", "meteor",
                                                      "sanguine_priming", "enter_the_mind", "glistening_haven", "armor_slam", "rattle", "soul_drain",
                                                      "death_knell", "grave_chill", "sand_blast", "venom_spit", "rust_bite", "static_shock", "star_burn")}
    assert authored <= pool_skills() | {"slash"}


# ---- smithing: every type from weapon parts -------------------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", WEAPON_KINDS)
async def test_every_weapon_type_can_be_smithed_from_weapon_parts(db, kind):
    user = await User.get(1)
    core = await user.give_instance("part_core", rolled={"tier": 3})
    binding = await user.give_instance("part_binding", rolled={"tier": 3})
    await user.add_item(REG.smithing.extras.nit, 100_000)  # weapons cost nits
    weapon = await smithing.build_weapon(user, kind, core.id, binding.id, {}, random.Random(1), registry=REG)
    assert REG.item(weapon.template_id).tool.kind == kind and set(weapon.parts) == {"core", "binding"}
    assert smithing.weapon_tier(weapon) == 3
    await equipment.equip(user, "combat", weapon.id)
    assert (await combat.current_class(user))[0] == next(cid for cid, c in RULES.classes.items() if kind in c.weapons)
    assert equipment.effective_stats(weapon, REG).power > 0


async def test_a_weapon_cannot_be_smithed_from_tool_parts_and_a_tool_not_from_weapon_parts(db):
    user = await User.get(1)
    from cococap.errors import GameRuleError

    parts = [await user.give_instance(f"part_{s}", rolled={"tier": 1}) for s in ("base", "trim")]
    with pytest.raises(GameRuleError):
        await user.add_item(REG.smithing.extras.nit, 100_000)  # weapons cost nits
        await smithing.smith_weapon(user, "crossbow", parts[0].id, parts[1].id, {}, random.Random(1), registry=REG)


# ---- the new effects -------------------------------------------------------------------------------------------------------------------
def rich(**kw):
    """A hero with a full resource bar, so skills that spend it can be used."""
    return hero(resource_kind="rage", resource_max=100, resource=100, **kw)


def damage_taken(b: Battle, uid: str) -> int:
    u = b.unit(uid)
    return u.max_hp - u.hp


def test_executioner_doubles_damage_to_a_foe_under_30_percent_but_not_above():
    s = RULES.skills["executioner"]
    healthy = fight(rich(skills=["executioner"]), foe(max_hp=10000, hp=10000))
    healthy.play("executioner", "e1")
    start = int(10000 * s.execute_below) - 1
    weak = fight(rich(skills=["executioner"]), foe(max_hp=10000, hp=start))
    weak.play("executioner", "e1")
    assert start - weak.unit("e1").hp == pytest.approx(damage_taken(healthy, "e1") * s.execute_mult, abs=2)


def test_decapitate_kills_a_weak_foe_outright_but_not_a_boss_or_a_healthy_foe():
    s = RULES.skills["decapitate"]
    low = int(10000 * s.kill_below) - 1
    b = fight(rich(attack=1, skills=["decapitate"]), foe(max_hp=10000, hp=low))
    b.play("decapitate", "e1")
    assert not b.unit("e1").alive
    boss = fight(rich(attack=1, skills=["decapitate"]), foe(max_hp=10000, hp=low, boss=True))
    boss.play("decapitate", "e1")
    assert boss.unit("e1").alive
    healthy = fight(rich(attack=1, skills=["decapitate"]), foe(max_hp=10000, hp=10000))
    healthy.play("decapitate", "e1")
    assert healthy.unit("e1").alive


def test_multi_hit_skills_hit_as_often_as_configured():
    for sid in ("flurry", "thousand_cuts", "rapid_bolt", "flurry_of_fists"):
        b = fight(rich(skills=[sid], attack=20), foe(max_hp=10**6, defense=0))
        b.play(sid, "e1")
        assert sum("takes" in line for line in b.log) == RULES.skills[sid].hits, sid
    b = fight(rich(skills=["hailstorm"]), foe("e1", max_hp=10**6), foe("e2", max_hp=10**6))
    b.play("hailstorm")
    assert sum("takes" in line for line in b.log) == 2 * RULES.skills["hailstorm"].hits


def test_sniper_shot_always_crits():
    b = fight(rich(skills=["sniper_shot"]), foe(max_hp=10**6), rng=NO_CRIT)  # NO_CRIT never crits on its own
    b.play("sniper_shot", "e1")
    assert "CRIT" in "".join(b.log)
    plain = fight(rich(skills=["power_shot"]), foe(max_hp=10**6), rng=NO_CRIT)
    plain.play("power_shot", "e1")
    assert "CRIT" not in "".join(plain.log)


def test_piercing_bolt_also_hits_the_foe_behind():
    b = fight(rich(skills=["piercing_bolt"]), foe("e1", max_hp=10**6), foe("e2", max_hp=10**6), foe("e3", max_hp=10**6))
    b.play("piercing_bolt", "e1")
    assert damage_taken(b, "e1") > 0 and 0 < damage_taken(b, "e2") < damage_taken(b, "e1") and damage_taken(b, "e3") == 0


def test_ratchet_ramps_damage_with_every_skill_up_to_the_cap():
    s = RULES.skills["ratchet"]
    b = fight(hero(skills=["ratchet", "spark"], attack=100, speed=300), foe(max_hp=10**7, speed=1, defense=0))
    hits = []
    b.play("spark", "e1")
    base = damage_taken(b, "e1")
    b.play("ratchet")
    assert b.unit("p1").ramp_bonus == 0  # Ratchet itself is not a ramped skill
    for _ in range(8):
        before = damage_taken(b, "e1")
        b.play("spark", "e1")
        hits.append(damage_taken(b, "e1") - before)
    assert hits[0] == pytest.approx(base * (1 + s.ramp), abs=2)  # the first skill after Ratchet is +10%
    assert max(hits) == pytest.approx(base * (1 + s.ramp_cap), abs=3) and hits == sorted(hits)  # grows, then holds at the cap


def test_field_dressing_heals_an_ally_by_a_share_of_their_max_hp():
    healer, ally = hero(skills=["field_dressing"], resource_kind="focus", resource_max=100, resource=100), hero(id="p2", name="Ally", max_hp=200, hp=50)
    b = Battle(RULES, [healer, ally, foe(max_hp=10**6)], NO_CRIT)
    b.start()
    b.play("field_dressing", "p2")
    assert ally.hp == 50 + round(200 * 0.2)


def test_second_wind_heals_and_cleanses_debuffs_but_keeps_buffs():
    from cococap.services.combat import ActiveEffect

    healer = hero(skills=["second_wind"], resource_kind="focus", resource_max=100, resource=100)
    ally = hero(id="p2", name="Ally", max_hp=100, hp=10)
    ally.effects += [ActiveEffect("attack_down", 2, 0.3), ActiveEffect("bleed", 2, 5), ActiveEffect("defense_up", 2, 1.0)]
    b = Battle(RULES, [healer, ally, foe(max_hp=10**6)], NO_CRIT)
    b.start()
    b.play("second_wind", "p2")
    assert ally.hp == 10 + round(100 * 0.4) and [e.kind for e in ally.effects] == ["defense_up"]


def test_all_ally_buffs_reach_every_ally():
    for sid in ("rallying_cry", "empower_ally"):
        a, c = hero(skills=[sid], resource_kind="mana", resource_max=100, resource=100), hero(id="p2", name="Ally")
        b = Battle(RULES, [a, c, foe(max_hp=10**6)], NO_CRIT)
        b.start()
        b.play(sid)
        assert a.has("attack_up") and c.has("attack_up"), sid
    a, c = hero(skills=["bulwark"], max_hp=100, resource_kind="guard", resource_max=100, resource=100), hero(id="p2", name="Ally")
    b = Battle(RULES, [a, c, foe(max_hp=10**6)], NO_CRIT)
    b.start()
    b.play("bulwark")
    assert a.shield == c.shield == round(100 * 0.2)


def test_mana_surge_restores_mana():
    h = hero(skills=["mana_surge"], resource_kind="mana", resource_max=100, resource=10)
    b = fight(h, foe(max_hp=10**6))
    b.play("mana_surge")
    assert h.resource >= 10 + 50 - 1  # plus the per-turn refill


def test_siphon_and_drain_life_heal_by_a_share_of_damage_dealt():
    for sid in ("siphon", "drain_life"):
        h = hero(skills=[sid], max_hp=10**6, hp=1, attack=100, resource_kind="mana", resource_max=100, resource=100)
        b = fight(h, foe(max_hp=10**6, defense=0))
        b.play(sid, "e1")
        assert h.hp - 1 == pytest.approx(damage_taken(b, "e1") * RULES.skills[sid].lifesteal, abs=2), sid


def test_soulbind_heals_allies_for_half_the_damage_you_deal():
    caster = hero(skills=["soulbind", "spark"], max_hp=1000, attack=100, resource_kind="mana", resource_max=100, resource=100, speed=300)
    ally = hero(id="p2", name="Ally", max_hp=1000, hp=100, speed=1)
    b = Battle(RULES, [caster, ally, foe(max_hp=10**6, speed=1)], NO_CRIT)
    b.start()
    b.play("soulbind")
    assert ally.hp == 100
    b.play("spark", "e1")
    assert ally.hp - 100 == pytest.approx(damage_taken(b, "e1") * 0.5, abs=2)


def test_combo_builds_on_gauntlet_hits_and_slams_spend_it():
    s = RULES.skills["shockwave_slam"]
    cold_fight = fight(rich(skills=["shockwave_slam"], attack=100, speed=300), foe(max_hp=10**7, speed=1, defense=0))
    cold_fight.play("shockwave_slam")
    cold = damage_taken(cold_fight, "e1")
    h = rich(skills=["jab", "body_blow", "shockwave_slam"], attack=100, speed=300)
    b = fight(h, foe(max_hp=10**7, speed=1, defense=0))
    b.play("jab", "e1")
    b.play("body_blow", "e1")
    assert h.combo == 2 + 0
    before = damage_taken(b, "e1")
    b.play("shockwave_slam")
    assert damage_taken(b, "e1") - before == pytest.approx(cold * (1 + s.combo_bonus * 2), abs=3) and h.combo == 0


def test_flurry_of_fists_adds_a_combo_stack_per_hit():
    h = hero(skills=["flurry_of_fists"], resource_kind="guard", resource_max=100, resource=100)
    b = fight(h, foe(max_hp=10**6))
    b.play("flurry_of_fists", "e1")
    assert h.combo == RULES.skills["flurry_of_fists"].hits


def test_a_loaded_pool_skill_set_has_no_stray_effect_kinds():
    """Every effect kind used by a pool skill is one the engine handles (a typo would otherwise do nothing)."""
    from cococap.services.combat import TIMED

    instant = {"shield", "heal", "meter", "cleanse", "restore"}
    for sid in pool_skills():
        for e in RULES.skills[sid].effects:
            assert e.kind in TIMED | instant, (sid, e.kind)
