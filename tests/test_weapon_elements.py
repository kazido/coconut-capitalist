"""Weapon elements in a fight: riders on every hit, Resonances and the three special pairs (services/weapon_elements.py)."""

import random

import pytest

from cococap.registry import get_registry
from cococap.services import combat, equipment, forge, smithing, weapon_elements
from cococap.services.combat import Battle
from cococap.user import User
from tests.test_combat import ALWAYS, NO_CRIT, FixedRng, foe, hero

REG = get_registry()
RULES = REG.combat
W = RULES.weapon_elements


def fight(*units, rng=NO_CRIT) -> Battle:
    battle = Battle(RULES, list(units), rng)
    battle.start()
    return battle


def armed(*elements, **kw):
    return hero(elements=list(elements), **kw)


def hit(player, *foes, rng=NO_CRIT, skill="slash", target="e1"):
    battle = fight(player, *foes, rng=rng)
    battle.play(skill, target)
    return battle


# ---- the data ------------------------------------------------------------------------------------------------------------
def test_every_pair_of_elements_that_is_named_in_the_config_names_a_real_pair():
    ids = {e.id for e in REG.forge.elements}
    for key in W.names:
        a, b = key.split("+")
        assert a in ids and b in ids and a <= b  # sorted pairs
    assert {W.names[f"{e}+{e}"] for e in ids} == {"Glacial", "Inferno", "Tempest", "Radiant", "Umbral", "Tectonic"}
    assert weapon_elements.bonus_name(["frost", "fire"], W) == "Firefrost"
    assert weapon_elements.bonus_name(["fire", "earth"], W) is None  # any other mixed pair is unnamed


# ---- no element, no rider ------------------------------------------------------------------------------------------------
def test_a_weapon_without_elements_does_nothing_extra():
    b = hit(hero(), foe(max_hp=500), rng=ALWAYS)
    assert not b.unit("e1").effects and b.unit("p1").hp == b.unit("p1").max_hp


# ---- single elements ------------------------------------------------------------------------------------------------------
def test_frost_chills_on_a_proc_and_only_on_a_proc():
    assert hit(armed("frost"), foe(max_hp=500), rng=ALWAYS).unit("e1").has("chill")
    assert not hit(armed("frost"), foe(max_hp=500), rng=NO_CRIT).unit("e1").has("chill")


def test_fire_burns_on_a_proc():
    b = hit(armed("fire"), foe(max_hp=500), rng=ALWAYS)
    burn = next(e for e in b.unit("e1").effects if e.kind == "burn")
    assert burn.turns == W.burn_turns and burn.value > 0 and not burn.explodes
    assert not hit(armed("fire"), foe(max_hp=500)).unit("e1").has("burn")


def test_storm_chains_a_smaller_hit_to_another_foe_or_into_the_same_one():
    b = hit(armed("storm", attack=100), foe(max_hp=1000), foe("e2", max_hp=1000, defense=0), rng=ALWAYS)
    main, other = b.unit("e1").max_hp - b.unit("e1").hp, b.unit("e2").max_hp - b.unit("e2").hp
    assert other > 0 and other < main  # hit for chain_mult of the original (crits aside)
    solo = hit(armed("storm", attack=100), foe(max_hp=1000), rng=FixedRng(0.2))  # 0.2 < chance: procs, no crit
    assert W.chance > 0.2 and solo.unit("e1").max_hp - solo.unit("e1").hp > 100 * 1.0  # the main hit plus chained hits into the same foe


def test_light_heals_you_a_little_on_a_proc():
    b = fight(armed("light", hp=50), foe(max_hp=1000), rng=ALWAYS)
    b.play("slash", "e1")
    assert b.unit("p1").hp > 50
    quiet = hit(armed("light", hp=50), foe(max_hp=1000))
    assert quiet.unit("p1").hp <= 50


def test_shadow_builds_a_threshold_and_executes_a_foe_at_or_under_it_but_never_a_boss():
    weak = foe(max_hp=1000, hp=120)  # at 12% of max hp already: the first hit puts it at 12%-ish; the threshold is only 2%/hit
    b = hit(armed("shadow", attack=1), weak)
    assert b.unit("e1").execute_pct == pytest.approx(W.shadow_step) and b.unit("e1").alive
    close = foe(max_hp=1000, hp=int(1000 * W.shadow_step) + 1)
    assert not hit(armed("shadow", attack=1), close).unit("e1").alive  # 1 damage takes it to the threshold
    boss = foe(max_hp=1000, hp=int(1000 * W.shadow_step) + 1)
    boss.boss = True
    assert hit(armed("shadow", attack=1), boss).unit("e1").alive
    big = fight(armed("shadow", attack=1), foe(max_hp=100000), rng=NO_CRIT)
    for _ in range(10):
        big.play("slash", "e1")
    assert big.unit("e1").execute_pct == pytest.approx(W.shadow_cap)  # it builds up to the cap and no further


def test_earth_ignores_part_of_the_defense_every_hit_and_may_stun():
    plain = hit(hero(attack=100), foe(defense=100, max_hp=10000))
    earthy = hit(armed("earth", attack=100), foe(defense=100, max_hp=10000))
    assert earthy.unit("e1").hp < plain.unit("e1").hp
    assert hit(armed("earth"), foe(max_hp=10000), rng=ALWAYS).unit("e1").has("stun")
    assert not hit(armed("earth"), foe(max_hp=10000)).unit("e1").has("stun")


def test_two_different_elements_without_a_name_both_apply():
    b = hit(armed("frost", "earth"), foe(max_hp=10000), rng=ALWAYS)
    assert b.unit("e1").has("chill") and b.unit("e1").has("stun")


# ---- resonances (the same element on both parts) --------------------------------------------------------------------------
def test_a_doubled_element_procs_more_often():
    one = armed("fire")
    two = armed("fire", "fire")
    rng_value = (W.chance + W.chance_double) / 2  # procs only for the doubled element
    assert not hit(one, foe(max_hp=500), rng=FixedRng(rng_value)).unit("e1").has("burn")
    assert hit(two, foe(max_hp=500), rng=FixedRng(rng_value)).unit("e1").has("burn")


def test_glacial_freezes_a_chilled_foe_solid():
    b = fight(armed("frost", "frost"), foe(max_hp=10000), rng=ALWAYS)
    b.play("slash", "e1")
    assert not b.unit("e1").has("stun")  # the first proc only chills
    b2 = fight(armed("frost", "frost", speed=1000), foe(max_hp=10000, speed=1), rng=ALWAYS)
    b2.play("slash", "e1")
    b2.play("slash", "e1")
    assert b2.unit("e1").has("stun")  # the second proc finds it chilled


def test_inferno_explodes_when_its_foe_dies_hitting_the_others():
    b = fight(armed("fire", "fire", attack=100), foe(max_hp=1000, hp=300), foe("e2", max_hp=1000), rng=ALWAYS)
    b.play("slash", "e1")  # burn lands (it survives), then burn ticks kill it later; force the death directly
    e1 = b.unit("e1")
    assert next(e for e in e1.effects if e.kind == "burn").explodes
    before = b.unit("e2").hp
    b._lose_hp(e1, e1.hp)
    assert not e1.alive and b.unit("e2").hp < before


def test_tempest_chains_twice_as_often_as_a_single_storm():
    def damage_to_other(player):
        b = hit(player, foe(max_hp=100000), foe("e2", max_hp=100000), rng=ALWAYS)
        return b.unit("e2").max_hp - b.unit("e2").hp

    assert damage_to_other(armed("storm", "storm", attack=100)) == pytest.approx(W.tempest_repeat * damage_to_other(armed("storm", attack=100)), rel=0.01)


def test_radiant_doubles_light_healing_and_heals_the_lowest_ally():
    def healed(player, ally=None):
        units = [player, foe(max_hp=1000)] + ([ally] if ally else [])
        b = fight(*units, rng=ALWAYS)
        b.play("slash", "e1")
        return b

    single = healed(armed("light", hp=10, max_hp=1000))
    double = healed(armed("light", "light", hp=10, max_hp=1000))
    assert double.unit("p1").hp - 10 == pytest.approx(W.radiant_heal_mult * (single.unit("p1").hp - 10), abs=1)
    ally = hero(id="p2", name="Friend", hp=1, max_hp=1000)
    assert healed(armed("light", "light", hp=10, max_hp=1000), ally).unit("p2").hp > 1


def test_umbral_has_a_bigger_threshold_and_may_execute_outright():
    b = hit(armed("shadow", "shadow", attack=1), foe(max_hp=100000), rng=NO_CRIT)
    assert b.unit("e1").execute_pct == pytest.approx(W.umbral_step) and W.umbral_step > W.shadow_step
    assert not hit(armed("shadow", "shadow", attack=1), foe(max_hp=100000), rng=ALWAYS).unit("e1").alive  # the outright chance procs
    boss = foe(max_hp=100000)
    boss.boss = True
    assert hit(armed("shadow", "shadow", attack=1), boss, rng=ALWAYS).unit("e1").alive


def test_tectonic_shred_stacks_and_heavy_skills_always_stun():
    b = fight(armed("earth", "earth", attack=1), foe(max_hp=10**6, defense=100), rng=NO_CRIT)
    for _ in range(3):
        b.play("slash", "e1")
    assert b.unit("e1").shred == pytest.approx(3 * W.tectonic_pierce_step)
    assert weapon_elements.pierce(armed("earth", "earth"), b.unit("e1"), W) > W.earth_pierce
    assert weapon_elements.pierce(armed("earth"), b.unit("e1"), W) == W.earth_pierce  # a single earth does not stack
    heavy = next((s for s in RULES.skills.values() if s.power >= W.tectonic_heavy_power and not s.cost and not s.cooldown), None)
    if heavy:  # (the stun comes from the skill being heavy, not from chance)
        c = fight(armed("earth", "earth", attack=1, skills=[heavy.id]), foe(max_hp=10**6), rng=NO_CRIT)
        c.play(heavy.id, "e1")
        assert c.unit("e1").has("stun")


# ---- the special pairs -----------------------------------------------------------------------------------------------------
def test_firefrost_blasts_every_foe_when_one_is_chilled_and_burning():
    b = fight(armed("fire", "frost", attack=100), foe(max_hp=100000), foe("e2", max_hp=100000), rng=ALWAYS)
    b.play("slash", "e1")
    assert any("Firefrost" in line for line in b.log)
    assert not b.unit("e1").has("chill") and b.unit("e2").hp < b.unit("e2").max_hp  # the blast reached the other foe
    assert b.unit("e2").has("speed_down") and b.unit("e2").has("burn")


def test_a_fire_and_frost_that_are_not_both_on_the_foe_make_no_blast():
    b = hit(armed("fire", "frost"), foe(max_hp=100000), rng=NO_CRIT)
    assert not any("Firefrost" in line for line in b.log)


def test_eclipse_grows_each_turn_you_act_up_to_a_cap():
    unit = armed("light", "shadow")
    for _ in range(W.eclipse_cap + 3):
        weapon_elements.on_skill(unit, W)
    assert unit.eclipse == W.eclipse_cap
    plain = armed("light")
    weapon_elements.on_skill(plain, W)
    assert plain.eclipse == 0  # only the pair has it


def test_eclipse_raises_the_shadow_threshold_step():
    grown = armed("light", "shadow", attack=1)
    grown.eclipse = W.eclipse_cap
    fresh = armed("light", "shadow", attack=1)
    assert (hit(grown, foe(max_hp=10**6)).unit("e1").execute_pct > hit(fresh, foe(max_hp=10**6)).unit("e1").execute_pct)


def test_maelstrom_chains_to_every_foe_and_can_stun_them():
    foes = [foe(f"e{i}", max_hp=10**6) for i in range(1, 5)]
    b = hit(armed("storm", "earth", attack=100), *foes, rng=ALWAYS)
    assert all(b.unit(f"e{i}").hp < b.unit(f"e{i}").max_hp for i in range(2, 5))  # all three others were reached (a plain storm reaches two)
    assert all(b.unit(f"e{i}").has("stun") for i in range(2, 5))
    assert b.unit("e2").shred > 0


# ---- from the weapon to the unit ------------------------------------------------------------------------------------------
async def test_build_player_reads_the_equipped_weapons_elements(db):
    user = await User.get(1)
    core = await user.give_instance("part_core", rolled={"tier": 1})
    binding = await user.give_instance("part_binding", rolled={"tier": 1})
    for e in ("fire", "frost"):
        await user.add_item(forge.spirit_of(e), 1)
    await user.add_bits(10**9)
    await forge.imbue(user, "dune_wizard", core.id, "fire", REG)
    await forge.imbue(user, "glade_wizard", binding.id, "frost", REG)
    await user.add_item(REG.smithing.extras.nit, 10_000)
    weapon = await smithing.smith_weapon(user, smithing.basic_kinds()[0], core.id, binding.id, {}, random.Random(0), registry=REG)
    await equipment.equip(user, "combat", weapon.id)
    unit = await combat.build_player(user, REG)
    assert unit.elements == ["fire", "frost"]


async def test_bare_hands_have_no_elements(db):
    user = await User.get(1)
    assert (await combat.build_player(user, REG)).elements == []
