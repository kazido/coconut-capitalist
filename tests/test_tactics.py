"""Tile combat: patterns, the speed-meter turn order, act validation, charged hits and presses (cococap/services/tactics.py)."""

import random

import pytest

from cococap.registry import get_registry
from cococap.services import tactics
from cococap.services.combat import CombatError, Unit
from cococap.services.tactics import TacticalBattle, rotate, skill_pattern

RULES = get_registry().combat
REG_LAST = get_registry().locations["combat"][-1].id


class Fixed(random.Random):
    def __init__(self, value):
        super().__init__(0)
        self.value = value

    def random(self):
        return self.value


def hero(**kw) -> Unit:
    args = dict(id="p1", name="Hero", side="player", max_hp=500, attack=20, defense=0, speed=100, skills=["slash", "cleave", "lunge", "guard_stance", "quick_step", "rampage"])
    return Unit(**{**args, **kw})


def foe(uid="e1", **kw) -> Unit:
    args = dict(id=uid, name=uid, side="enemy", max_hp=100, attack=10, defense=0, speed=50, skills=["strike"])
    return Unit(**{**args, **kw})


def battle(*units, rng=None, place=None) -> TacticalBattle:
    b = TacticalBattle(RULES, list(units), rng or Fixed(0.99))
    for uid, (tile, facing) in (place or {}).items():
        b.pos[uid], b.facing[uid] = tile, facing
    return b


def test_patterns_rotate_with_the_facing():
    cleave = RULES.skills["cleave"]
    assert sorted(rotate((5, 2), "right", skill_pattern(cleave))) == [(6, 1), (6, 2), (6, 3)]
    assert sorted(rotate((5, 2), "left", skill_pattern(cleave))) == [(4, 1), (4, 2), (4, 3)]
    assert sorted(rotate((5, 2), "up", skill_pattern(cleave))) == [(4, 1), (5, 1), (6, 1)]
    assert len(skill_pattern(RULES.skills["rampage"])) == 8
    assert skill_pattern(RULES.skills["guard_stance"]) == []  # a self skill hits nothing


def test_sword_skills_have_distinct_patterns_and_one_moves_you():
    sword = [k.skill for k in RULES.weapons["sword"].kit][:5]
    patterns = {s: tuple(skill_pattern(RULES.skills[s])) for s in sword}
    assert len(set(patterns.values())) >= 3
    assert any(RULES.skills[s].move for s in sword)


def test_player_goes_first_by_speed_and_the_order_follows_the_meter():
    b = battle(hero(speed=200), foe(speed=100))
    assert b.actor_id == "p1" and b.turns == 1
    order = [u.id for u in b.turn_order(6)]
    assert order[:3] == ["p1", "e1", "p1"]  # twice as fast: two turns for each of the foe's


def test_foe_walks_into_reach_and_attacks():
    b = battle(hero(speed=200), foe(speed=100), place={"p1": ((3, 2), "right"), "e1": ((8, 2), "left")})
    b.act(None)
    b.act(None)  # the foe's turn comes after the player's two
    assert b.pos["e1"] == (6, 2) and b.player.hp == b.player.max_hp  # walked its enemy_move tiles, still out of reach
    b.act(None)
    b.act(None)
    assert b.pos["e1"] == (4, 2) and b.player.hp < b.player.max_hp  # walked up and hit in the same turn


def test_act_walks_then_hits_the_patterned_tiles_only():
    b = battle(hero(), foe("e1", speed=1), foe("e2", speed=1), place={"p1": ((1, 2), "right"), "e1": ((3, 1), "left"), "e2": ((3, 3), "left")})
    b.act("cleave", move=(2, 2), facing="right")
    assert b.pos["p1"] == (2, 2)
    assert b.unit("e1").hp < 100 and b.unit("e2").hp < 100  # both in the arc in front of (2, 2)
    b2 = battle(hero(), foe("e1", speed=1), foe("e2", speed=1), place={"p1": ((1, 2), "right"), "e1": ((2, 2), "left"), "e2": ((2, 4), "left")})
    b2.act("slash", facing="right")
    assert b2.unit("e1").hp < 100 and b2.unit("e2").hp == 100


def test_lunge_dashes_forward_and_stops_before_a_unit():
    b = battle(hero(), foe(speed=1), place={"p1": ((1, 2), "right"), "e1": ((3, 2), "left")})
    b.act("lunge", facing="right")
    assert b.pos["p1"] == (2, 2) and b.unit("e1").hp < 100  # blocked after one tile, still hits the tile in front
    b = battle(hero(), foe(speed=1), place={"p1": ((1, 2), "right"), "e1": ((9, 4), "left")})
    b.act("lunge", facing="right")
    assert b.pos["p1"] == (3, 2)


def test_act_validation():
    b = battle(hero(), foe(speed=1), place={"p1": ((1, 2), "right"), "e1": ((8, 2), "left")})
    with pytest.raises(CombatError):
        b.act("slash", move=(9, 0))  # too far
    with pytest.raises(CombatError):
        b.act("slash", move=(8, 2))  # occupied (and too far)
    with pytest.raises(CombatError):
        b.act("meteor")  # not your skill
    with pytest.raises(CombatError):
        b.act("slash", facing="sideways")
    b.act("lunge", facing="right")
    assert "lunge" in b.player.cooldowns and b.player.cooldowns["lunge"] > 0
    assert b.actor_id == "p1"  # the foe is slow: it is our turn again
    with pytest.raises(CombatError):
        b.act("lunge")  # still recharging


def test_act_is_refused_after_the_fight():
    b = battle(hero(), foe(speed=1))
    b.outcome = "win"
    with pytest.raises(CombatError):
        b.act("slash")


def test_a_crit_opens_a_press_whose_quality_scales_the_extra_damage():
    def run(q):
        b = battle(hero(), foe(speed=1), rng=Fixed(0.0), place={"p1": ((1, 2), "right"), "e1": ((2, 2), "left")})
        b.act("slash", facing="right")
        assert b.pending and b.pending.kind == "crit"
        with pytest.raises(CombatError):
            b.act("slash")  # must press first
        b.press(q)
        return b.unit("e1").hp

    assert run(1.0) < run(0.5) < run(0.0)
    assert run(0.0) == run(0.1)  # below crit_press_min nothing is added


def test_a_charged_hit_is_telegraphed_one_turn_then_lands_with_a_block_press():
    golem = foe(speed=100, skills=["armor_slam"], attack=50)
    b = battle(hero(speed=100), golem, place={"p1": ((4, 2), "right"), "e1": ((6, 2), "left")})
    b.act(None)
    assert "e1" in b.charges
    tiles = b.charges["e1"].tiles
    assert tiles and b.player.hp == b.player.max_hp  # nothing landed yet
    b.act(None)  # stay in the tinted tiles
    assert b.pending and b.pending.kind == "block"
    full = b.pending.damage
    b.press(1.0)
    assert b.player.max_hp - b.player.hp == round(full * (1 - RULES.block_cut))


def test_stepping_out_of_a_charged_hit_dodges_it():
    golem = foe(speed=100, skills=["armor_slam"], attack=50)
    b = battle(hero(speed=100), golem, place={"p1": ((4, 2), "right"), "e1": ((6, 2), "left")})
    b.act(None)
    b.act(None, move=(4, 0)) if (4, 0) in b.reachable(b.player, 3) else b.act(None, move=(3, 2))
    assert b.pending is None and b.player.hp == b.player.max_hp


def test_win_and_loss_and_forfeit():
    b = battle(hero(attack=1000), foe(speed=1), place={"p1": ((1, 2), "right"), "e1": ((2, 2), "left")})
    b.act("slash", facing="right")
    assert b.outcome == "win" and b.xp_earned == 0 and b.kills == 1
    b = battle(hero(max_hp=1), foe(speed=500, attack=999), place={"p1": ((1, 2), "right"), "e1": ((2, 2), "left")})
    assert b.outcome == "loss"
    b = battle(hero(), foe(speed=1))
    b.forfeit()
    assert b.outcome == "loss"


@pytest.mark.asyncio
async def test_a_battle_from_a_zone_pays_xp_once(db):
    from cococap.user import User

    user = await User.get(1)
    with pytest.raises(CombatError, match="not open"):
        await tactics.start(user, REG_LAST)
    b = await tactics.start(user, "graveyard", rng=random.Random(1))
    assert b.living("enemy") and b.zone == "graveyard"
    b.units = [b.player, *b.living("enemy")]
    for f in b.living("enemy"):
        f.hp = 0
    b._check_end()
    assert b.outcome == "win"
    summary = await tactics.settle(user, b)
    assert summary["xp"] == b.xp_earned and summary["kills"] == b.kills
    again = await tactics.settle(user, b)
    assert again is summary and (await user.skill("combat")).xp == summary["xp"]  # paid once
