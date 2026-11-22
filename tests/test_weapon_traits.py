"""Weapon traits in a fight (services/combat.py) and several traits per weapon part (services/smithing.py)."""

import random

import pytest

from cococap.errors import GameRuleError
from cococap.registry import get_registry
from cococap.services import combat, smithing
from cococap.services.combat import Battle, Unit
from cococap.user import User

REG = get_registry()
RULES = REG.smithing
CRULES = REG.combat


class FixedRng(random.Random):
    def __init__(self, value: float):
        super().__init__(0)
        self.value = value

    def random(self):
        return self.value


def hero(**kw) -> Unit:
    args = dict(id="p1", name="Hero", side="player", max_hp=100, attack=20, defense=0, speed=100, skills=["slash"])
    return Unit(**{**args, **kw})


def foe(**kw) -> Unit:
    args = dict(id="e1", name="Foe", side="enemy", max_hp=1000, attack=10, defense=0, speed=1, skills=["strike"])
    return Unit(**{**args, **kw})


def fight(*units, rng) -> Battle:
    battle = Battle(CRULES, list(units), rng)
    battle.start()
    return battle


def last_damage(battle: Battle, unit: Unit) -> int:
    return unit.max_hp - unit.hp


# ---- the engine hooks -----------------------------------------------------------------------------------
def test_crit_bonus_makes_a_hit_crit_and_crit_damage_makes_it_hurt_more():
    plain = foe()
    b = fight(hero(), plain, rng=FixedRng(0.5))  # 0.5 -> 50: above the base crit chance
    b._hit(b.units[0], plain, 1.0)
    assert not any("CRIT" in line for line in b.log)
    keen, brutal = foe(), foe()
    k = fight(hero(crit_bonus=100), keen, rng=FixedRng(0.5))
    k._hit(k.units[0], keen, 1.0)
    assert any("CRIT" in line for line in k.log)
    r = fight(hero(crit_bonus=100, crit_dmg_bonus=0.5), brutal, rng=FixedRng(0.5))
    r._hit(r.units[0], brutal, 1.0)
    assert last_damage(r, brutal) > last_damage(k, keen) > last_damage(b, plain)


def test_leech_heals_a_share_of_damage_dealt():
    h, target = hero(leech=0.5, hp=10), foe()
    b = fight(h, target, rng=FixedRng(0.99))
    b._hit(h, target, 1.0)
    assert h.hp == 10 + round(last_damage(b, target) * 0.5)


def test_thorns_hurl_a_share_of_the_damage_taken_back():
    h, attacker = hero(thorns=0.5), foe(attack=100)
    b = fight(h, attacker, rng=FixedRng(0.99))
    b._hit(attacker, h, 1.0)
    assert attacker.hp == attacker.max_hp - round(last_damage(b, h) * 0.5)


def test_thorns_do_not_ping_pong_off_a_counter_attack():
    h, attacker = hero(thorns=1.0), foe(attack=100, thorns=1.0)
    b = fight(h, attacker, rng=FixedRng(0.99))
    b._hit(attacker, h, 1.0)  # thorns hurt the attacker once; the attacker's own thorns are not triggered by a lose_hp
    assert h.hp == h.max_hp - last_damage(b, h)


def test_regen_recovers_max_hp_at_the_start_of_your_turn():
    h = hero(regen=0.1)
    b = fight(h, foe(), rng=FixedRng(0.99))
    h.hp = 50
    b._start_turn(h)
    assert h.hp == 50 + round(h.max_hp * 0.1)


def test_violent_gives_one_bonus_move_that_cannot_chain():
    h, target = hero(extra_turn=1.0, skills=["slash", "cleave"]), foe()
    b = fight(h, target, rng=FixedRng(0.0))  # every roll hits
    assert b.active is h
    b.play("slash", "e1")
    assert b.active is h and h.bonus_turn  # acted again at once
    b.play("cleave", "e1")
    assert not h.bonus_turn  # the bonus move did not roll another


def test_without_violent_there_is_no_bonus_move():
    h, target = hero(), foe()
    b = fight(h, target, rng=FixedRng(0.0))
    b.play("slash", "e1")
    assert not h.bonus_turn


# ---- building the player from a weapon -----------------------------------------------------------------------
async def _equipped_sword(user: User, traits: list[str], tier: int = 8):
    sword = await smithing.grant_tool(user, "sword", tier, traits, registry=REG)
    await user.equip("combat", sword.id)
    return sword


async def test_a_weapon_trait_changes_the_player_unit(db):
    user = await User.get(1)
    bare = await combat.build_player(user)
    await _equipped_sword(user, [])
    plain = await combat.build_player(user)
    sword = await _equipped_sword(user, ["vital", "bulwark", "swift", "keen_edge", "leech", "thorns", "second_wind", "brutal"])
    unit = await combat.build_player(user)
    assert unit.max_hp > plain.max_hp and unit.defense > plain.defense and unit.speed > plain.speed
    assert unit.crit_bonus > 0 and unit.leech > 0 and unit.thorns > 0 and unit.regen > 0 and unit.crit_dmg_bonus > 0
    assert bare.crit_bonus == 0 and bare.leech == 0  # bare hands carry none
    assert sword.parts["core"].get("traits")  # several traits live on one part


async def test_violent_is_capped_in_total(db):
    user = await User.get(1)
    # stack Violent on both parts
    sword = await user.give_instance(
        "tool_sword_starter", smith_id=user.id,
        parts={"core": {"tier": 8, "trait": "violent"}, "binding": {"tier": 8, "trait": "violent"}}, quality="Masterwork")
    await user.equip("combat", sword.id)
    unit = await combat.build_player(user)
    assert unit.extra_turn == pytest.approx(min(2 * 0.05 * RULES.quality("Masterwork").mult, RULES.violent_cap))
    assert unit.extra_turn < RULES.violent_cap  # (two Masterwork tier-8 Violents sit below the cap)
    old = RULES.violent_cap
    object.__setattr__(RULES, "violent_cap", 0.05)  # the config model is frozen: lower the cap just for this check
    try:
        assert (await combat.build_player(user)).extra_turn == pytest.approx(0.05)
    finally:
        object.__setattr__(RULES, "violent_cap", old)


# ---- several traits per part ---------------------------------------------------------------------------------
async def test_a_part_keeps_as_many_traits_as_its_tier_allows(db):
    user = await User.get(1)
    await smithing.add_smithing_xp(user, User.level_to_xp(10) + 50)
    pool = [t.id for t in RULES.weapon_trait_pool]
    for tier in (1, 4, 8):
        keep = RULES.kept_count(tier)
        core = await user.give_instance("part_core", rolled={"tier": tier}, traits=pool[:4])
        binding = await user.give_instance("part_binding", rolled={"tier": tier}, traits=pool[4:8])
        with pytest.raises(GameRuleError):  # one more than the tier allows
            await user.add_item(REG.smithing.extras.nit, 100_000)  # weapons cost nits
            await smithing.smith_weapon(user, "sword", core.id, binding.id, {core.id: pool[: keep + 1]}, random.Random(0), registry=REG)
        sword = await smithing.smith_weapon(
            user, "sword", core.id, binding.id, {core.id: pool[:keep], binding.id: pool[4:4 + keep]}, random.Random(0), registry=REG)
        assert smithing.part_traits(sword.parts["core"]) == pool[:keep]
        assert smithing.part_traits(sword.parts["binding"]) == pool[4:4 + keep]


async def test_stacking_the_same_trait_on_both_parts_adds_up(db):
    from cococap.services import equipment

    user = await User.get(1)
    trait = RULES.weapon_trait_pool[0]
    sword = await smithing.grant_tool(user, "sword", 1, [trait.id, trait.id][:1], registry=REG)
    both = await user.give_instance(
        "tool_sword_starter", smith_id=user.id,
        parts={"core": {"tier": 1, "trait": trait.id}, "binding": {"tier": 1, "trait": trait.id}}, quality="Crude")
    one = equipment.effective_stats(sword, REG).stats[trait.stat]
    assert equipment.effective_stats(both, REG).stats[trait.stat] == pytest.approx(one * 2)


async def test_salvage_returns_every_kept_trait(db):
    user = await User.get(1)
    sword = await user.give_instance(
        "tool_sword_starter", smith_id=user.id + 1000,
        parts={"core": {"tier": 8, "trait": "vital", "traits": ["vital", "leech"]}, "binding": {"tier": 2, "trait": None}}, quality="Crude")
    core, _binding = await smithing.salvage(user, sword.id, registry=REG)
    assert core.traits == ["vital", "leech"]
