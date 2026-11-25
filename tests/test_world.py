"""The world grid: the tile legend and the hand-made maps (configs/world.toml, configs/maps/*.json)."""

import pytest

from cococap.registry import get_registry
from cococap.registry.models import HandMap
from cococap.services import world

REG = get_registry()
WORLD = REG.world


def test_every_shipped_map_is_valid():
    areas = {a.id for a in REG.areas.areas}
    assert WORLD.maps, "at least one hand-made map ships"
    for m in WORLD.maps.values():
        assert WORLD.problems(m, areas) == []


def test_the_first_area_has_a_hub():
    assert WORLD.hub_of(REG.areas.areas[0].id) is not None


def _small(**over) -> HandMap:
    grass, none = WORLD.tiles["grass"].code, WORLD.tiles["none"].code
    fields = {"id": "t", "area": REG.areas.areas[0].id, "width": 3, "height": 2, "ground": [grass * 3] * 2,
              "objects": [none * 3] * 2, "spawn": (0, 0)}
    return HandMap(**{**fields, **over})


def test_problems_catch_bad_maps():
    tree, person = WORLD.tiles["tree"].code, WORLD.tiles["npc"].code
    none = WORLD.tiles["none"].code
    assert WORLD.problems(_small()) == []
    assert WORLD.problems(_small(ground=["?" * 3] * 2))  # an unknown code
    assert WORLD.problems(_small(width=4))  # rows too short
    assert WORLD.problems(_small(objects=[tree + none * 2, none * 3]))  # spawn on a tree
    assert WORLD.problems(_small(npcs={"1,1": next(iter(WORLD.npcs))}))  # a person on a tile that is not a Person tile
    assert WORLD.problems(_small(objects=[none * 3, none + person + none], npcs={"1,1": next(iter(WORLD.npcs))})) == []
    assert WORLD.problems(_small(area="nowhere"), {a.id for a in REG.areas.areas})


# ---- walking an area and acting on its tiles (services/world.py) ----------------------------------------------------------------
from random import Random  # noqa: E402

import pytest  # noqa: E402

from cococap.services import world, world_gen  # noqa: E402
from cococap.user import User  # noqa: E402


@pytest.fixture(autouse=True)
def _clock(monkeypatch):
    """The world's clock steps a second each time it is read, so back-to-back hits are a tick apart (the tick limit)."""
    t = iter(range(1_000_000_000, 2_000_000_000))
    monkeypatch.setattr(world.time, "time", lambda: float(next(t)))


async def chopper(uid: int) -> User:
    user = await User.get(uid)
    await user.give_instance("tool_axe_starter")  # not equipped: the world holds it for you
    return user


def _beside(v: world.Visit, kind: str) -> tuple[tuple[int, int], tuple[int, int]]:
    """A tile of `kind` (a node, a ladder...) and a walkable tile next to it."""
    code = WORLD.tiles[kind].code
    for y in range(v.map.height):
        for x in range(v.map.width):
            if v.map.object_at(x, y) == code and not (v.nodes.get((x, y)) and v.nodes[(x, y)].gone):
                for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    if world.walkable(v, x + dx, y + dy, REG):
                        return (x + dx, y + dy), (x, y)
    raise AssertionError(f"no reachable {kind}")


def test_a_generated_forest_is_a_valid_map_with_a_way_back():
    for seed in range(5):
        m = world_gen.forest(WORLD, REG.areas.areas[0].id, Random(seed))
        assert WORLD.problems(m) == []
        assert WORLD.tiles["exit"].code in m.objects[-1]


async def test_a_tree_falls_after_the_hits_its_hp_needs_and_pays_once(db):
    user = await chopper(1)
    v = await world.enter(user, "wild:forest", Random(1))
    stand, tree_at = _beside(v, "tree")
    node = v.nodes[tree_at]
    hits = 0
    while True:
        r = await world.act(user, stand, tree_at, Random(2), now=100.0 + hits)
        hits += 1
        if r.reward is not None:
            break
        assert r.kind == "hit" and hits < 1000
    assert node.tree.felled and r.reward.xp > 0
    with pytest.raises(world.WorldError, match="growing back"):
        await world.act(user, stand, tree_at, Random(2), now=100.0 + hits)
    # it grows back after its respawn time, as a fresh tree
    await world.act(user, stand, tree_at, Random(2), now=100.0 + hits + node.kind.respawn)
    assert not node.tree.felled


async def test_you_must_stand_next_to_what_you_act_on(db):
    user = await chopper(1)
    v = await world.enter(user, "wild:forest", Random(1))
    stand, tree_at = _beside(v, "tree")
    with pytest.raises(world.WorldError, match="too far"):
        await world.act(user, (stand[0] + (stand[0] - tree_at[0]), stand[1] + (stand[1] - tree_at[1])), tree_at, Random(1))
    with pytest.raises(world.WorldError, match="stand there"):
        await world.act(user, tree_at, stand, Random(1))  # standing inside the tree


async def test_the_hub_opens_its_stations_and_people(db):
    user = await chopper(1)
    v = await world.enter(user, "hub", Random(1))
    key, npc = next(iter(v.map.npcs.items()))
    x, y = (int(n) for n in key.split(","))
    stand = next((x + dx, y + dy) for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)) if world.walkable(v, x + dx, y + dy, REG))
    r = await world.act(user, stand, (x, y), Random(1))
    assert r.kind == "open" and r.opens == "npc" and r.npc == npc


async def _at_the_shore(uid: int):
    user = await User.get(uid)
    await user.give_instance("tool_rod_starter")
    v = await world.enter(user, "hub", Random(1))
    v.swirls.clear()  # (a plain cast, not the fight)
    for y in range(v.map.height):
        for x in range(v.map.width):
            if world.fishable(v, x, y, REG):
                for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0)):
                    if world.walkable(v, x + dx, y + dy, REG):
                        return user, v, (x + dx, y + dy), (x, y)
    raise AssertionError("no shore on the hub")


def _answer(cast) -> list[str]:
    """The right press for every step of a cast's reel (what a player who reads it perfectly presses)."""
    names = {v: k for k, v in world.PRESSES.items()}
    return [names[cast.wanted(i)] for i in range(len(cast.pattern))]


async def test_a_quick_cast_is_hooked_on_the_bite_and_landed_with_its_combo(db, monkeypatch):
    monkeypatch.setattr(world, "_refill_swirls", lambda *a: None)  # no swirl may land on our water
    user, v, stand, water = await _at_the_shore(1)
    r = await world.act(user, stand, water, Random(3), now=100.0)
    assert r.kind == "cast" and r.line is not None
    line = await world.hook(user, now=r.line.cast.bite_at)
    catch = await world.land(user, _answer(line.cast), now=line.hooked_at + 1, rng=Random(3))
    assert await user.item_quantity(catch.fish.id) >= 1
    with pytest.raises(world.WorldError, match="Nothing is on the line"):
        await world.land(user, _answer(line.cast), now=line.hooked_at + 1)  # once


async def test_a_combo_with_more_slips_than_the_slack_loses_the_fish(db, monkeypatch):
    monkeypatch.setattr(world, "_refill_swirls", lambda *a: None)
    user, v, stand, water = await _at_the_shore(1)
    r = await world.act(user, stand, water, Random(3), now=100.0)
    line = await world.hook(user, now=r.line.cast.bite_at)
    wrong = {"left": "right", "right": "left", "reel": "left"}
    with pytest.raises(world.WorldError, match="slipped the hook"):
        await world.land(user, [wrong[p] for p in _answer(line.cast)], now=line.hooked_at + 1)


async def test_a_combo_too_slow_loses_the_fish_and_hooking_early_scares_it(db, monkeypatch):
    monkeypatch.setattr(world, "_refill_swirls", lambda *a: None)
    user, v, stand, water = await _at_the_shore(1)
    r = await world.act(user, stand, water, Random(3), now=100.0)
    line = await world.hook(user, now=r.line.cast.bite_at)
    with pytest.raises(world.WorldError, match="Too slow"):
        await world.land(user, _answer(line.cast), now=line.hooked_at + world.combo_seconds(line) + 5)
    r = await world.act(user, stand, water, Random(4), now=200.0)
    with pytest.raises(world.WorldError, match="Too early"):
        await world.hook(user, now=r.line.cast.bite_at - 0.5)


async def test_a_swirl_opens_the_fight(db):
    user, v, stand, water = await _at_the_shore(1)
    v.swirls = {water: 10**12}
    r = await world.act(user, stand, water, Random(3), now=100.0)
    assert r.kind == "open" and r.opens == "swirl" and water not in v.swirls


# ---- the cave (a mine run broken a tile at a time) ------------------------------------------------------------------------------
from cococap.services import mining  # noqa: E402


async def _in_the_cave(uid: int):
    user = await User.get(uid)
    await user.give_instance(PICK)
    v = await world.enter(user, "cave", Random(5))
    return user, v


PICK = next(i.id for i in REG.items.values() if i.tool and i.tool.kind == "pickaxe")


async def _break(user, v, kind: str, rng: Random) -> world.ActResult:
    stand, at = _beside(v, kind)
    while True:
        r = await world.act(user, stand, at, rng)
        if r.mined is not None:
            return r


async def test_breaking_cave_rock_adds_pressure_and_opens_the_tile(db, monkeypatch):
    monkeypatch.setattr(mining.MineRun, "risk", property(lambda self: 0.0))  # the roof holds
    user, v = await _in_the_cave(1)
    stand, at = _beside(v, "ore")
    hits = 0
    while (r := await world.act(user, stand, at, Random(1))).mined is None:
        hits += 1
    assert hits + 1 == WORLD.cave.ore_hits
    assert v.run.danger > 0 and v.nodes[at].gone and world.walkable(v, *at, REG)
    assert sum(v.run.haul.values()) >= 1  # the vein's ore is in the pack, not the bag yet


async def test_climbing_out_banks_the_pack_once(db, monkeypatch):
    monkeypatch.setattr(mining.MineRun, "risk", property(lambda self: 0.0))
    user, v = await _in_the_cave(1)
    await _break(user, v, "ore", Random(1))
    pack = dict(v.run.haul)
    stand, ladder = _beside(v, "ladder_up")
    r = await world.act(user, stand, ladder, Random(1))
    assert r.moved and r.banked is not None and world.visit_of(user.id).wild == ""
    for item_id, n in pack.items():
        assert await user.item_quantity(item_id) >= n
    assert await world.bank_cave(user) is None  # nothing left to bank


async def test_a_collapse_loses_part_of_the_pack(db, monkeypatch):
    user, v = await _in_the_cave(1)
    monkeypatch.setattr(mining.MineRun, "risk", property(lambda self: 0.0))
    await _break(user, v, "ore", Random(1))
    before = sum(v.run.haul.values())
    monkeypatch.setattr(mining.MineRun, "risk", property(lambda self: 1.0 / WORLD.cave.risk_scale))  # it comes down
    r = await _break(user, v, "rock", Random(1))
    assert r.mined.collapsed and r.banked is not None and r.moved
    assert sum(r.banked.haul.values()) <= before


async def test_the_ladder_down_goes_a_floor_deeper(db):
    user, v = await _in_the_cave(1)
    stand, ladder = _beside(v, "ladder_down")
    r = await world.act(user, stand, ladder, Random(1))
    assert r.moved and v.floor == 1 and v.run.depth == WORLD.cave.rows_per_floor


async def test_the_hub_quarry_starts_a_run_on_the_first_swing_and_the_minecart_banks_it(db, monkeypatch):
    monkeypatch.setattr(mining.MineRun, "risk", property(lambda self: 0.0))
    user = await User.get(1)
    await user.give_instance(PICK)
    v = await world.enter(user, "hub", Random(5))
    assert v.run is None
    r = await _break(user, v, "ore", Random(1))
    assert v.run is not None and sum(v.run.haul.values()) >= 1 and r.node.gone
    pack = dict(v.run.haul)
    stand, cart = _beside(v, "minecart")
    r = await world.act(user, stand, cart, Random(1))
    assert r.opens == "bank" and r.banked is not None and v.run is None
    for item_id, n in pack.items():
        assert await user.item_quantity(item_id) >= n
    with pytest.raises(world.WorldError, match="pack is empty"):
        await world.act(user, stand, cart, Random(1))


async def test_hub_stone_grows_back_but_not_under_your_feet(db, monkeypatch):
    monkeypatch.setattr(mining.MineRun, "risk", property(lambda self: 0.0))
    user = await User.get(1)
    await user.give_instance(PICK)
    v = await world.enter(user, "hub", Random(5))
    stand, at = _beside(v, "rock")
    t = 100.0
    while (await world.act(user, stand, at, Random(1), now=t)).mined is None:
        t += 1
    node = v.nodes[at]
    assert world.walkable(v, *at, REG)
    v.stood = at  # you walked onto the rubble
    world.regrow(v, t + node.kind.respawn, Random(1))
    assert node.gone
    v.stood = stand
    world.regrow(v, t + node.kind.respawn, Random(1))
    assert not node.gone and not world.walkable(v, *at, REG)



class _Dice(Random):
    """Rigged luck: random() always says `roll` (0: every crit lands; 0.99: none does)."""

    def __init__(self, roll: float):
        super().__init__(1)
        self.roll = roll

    def random(self) -> float:
        return self.roll


async def test_chops_wear_their_spot_and_a_fresh_spot_hits_full_again(db):
    user = await chopper(1)
    v = await world.enter(user, "wild:forest", Random(1))
    stand, at = _beside(v, "tree")
    node = v.nodes[at]
    node.tree.hp = node.tree.max_hp = 100_000  # (it must not fall)
    no_crit = _Dice(0.99)
    first = await world.act(user, stand, at, no_crit, now=500.0, spot=0)
    for n in range(1, 4):
        await world.act(user, stand, at, no_crit, now=500.0 + n * REG.world.min_gap * 1.01, spot=0)
    worn = await world.act(user, stand, at, no_crit, now=500.0 + 4 * REG.world.min_gap * 1.01, spot=0)
    fresh = await world.act(user, stand, at, no_crit, now=500.0 + 5 * REG.world.min_gap * 1.01, spot=1)
    assert worn.damage < first.damage and fresh.damage == first.damage
    # worn spots heal with time
    world.heal_wear(node, 500.0 + 1000, REG)
    assert node.wear[0] == 0


async def test_hits_faster_than_the_cap_are_refused_and_crits_count_more(db):
    user = await chopper(1)
    v = await world.enter(user, "wild:forest", Random(1))
    stand, at = _beside(v, "tree")
    v.nodes[at].tree.hp = v.nodes[at].tree.max_hp = 100_000
    plain = await world.act(user, stand, at, _Dice(0.99), now=500.0, spot=0)
    with pytest.raises(world.WorldError, match="one swing at a time"):
        await world.act(user, stand, at, _Dice(0.99), now=500.0 + REG.world.min_gap * 0.5, spot=1)
    crit = await world.act(user, stand, at, _Dice(0.0), now=500.0 + REG.world.min_gap * 2, spot=1)  # (a fresh spot, like the first)
    assert crit.crit and not plain.crit and crit.damage == round(plain.damage * REG.world.crit_mult)


async def test_the_mining_bar_takes_more_hits_the_closer_to_its_centre(db, monkeypatch):
    monkeypatch.setattr(mining.MineRun, "risk", property(lambda self: 0.0))
    user = await User.get(1)
    await user.give_instance(PICK)
    v = await world.enter(user, "hub", Random(5))
    stand, at = _beside(v, "ore")
    node = v.nodes[at]
    node.hits = node.max_hits = 100
    out = []
    for i, q in enumerate((0.0, REG.world.bar.good, 5.0)):  # (5.0 is clamped: no more than perfect)
        v.bar_at = (node.anchor, 10**9)
        out.append((await world.act(user, stand, at, Random(1), now=600.0 + i, quality=q, bar=True)).damage)
    assert out == [1, 2, 3]


# ---- mining crits and the timing bar; 2x2 nodes ---------------------------------------------------------------------------------
async def test_a_pick_strike_is_one_hit_and_a_crit_opens_the_bar_that_only_the_next_bar_press_scores(db, monkeypatch):
    monkeypatch.setattr(mining.MineRun, "risk", property(lambda self: 0.0))
    monkeypatch.setitem(WORLD.__dict__, "mine_crit_chance", 1.0)
    user, v = await _in_the_cave(1)
    stand, at = _beside(v, "rock")
    node, t = v.nodes[at], 100.0
    node.hits = node.max_hits = 100
    r = await world.act(user, stand, at, Random(1), now=t, quality=1.0)  # a perfect number without a bar open counts for nothing
    assert r.crit and r.damage == 1 and node.hits == node.max_hits - 1
    t += 1
    r = await world.act(user, stand, at, Random(1), now=t, quality=1.0, bar=True)
    assert not r.crit and r.damage == 3 and node.hits == node.max_hits - 4  # perfect
    t += 1
    r = await world.act(user, stand, at, Random(1), now=t, quality=1.0, bar=True)  # the bar closed: a plain strike (and a new crit)
    assert r.damage == 1
    t += WORLD.bar_window + 1  # an unanswered bar is forgotten
    assert v.bar_at is not None and t > v.bar_at[1]
    r = await world.act(user, stand, at, Random(1), now=t, quality=1.0, bar=True)
    assert r.damage == 1


async def test_a_missed_bar_press_is_one_hit_and_a_good_one_two(db, monkeypatch):
    monkeypatch.setattr(mining.MineRun, "risk", property(lambda self: 0.0))
    monkeypatch.setitem(WORLD.__dict__, "mine_crit_chance", 1.0)
    user, v = await _in_the_cave(1)
    stand, at = _beside(v, "rock")
    for q, want in ((0.0, 1), (WORLD.bar.good, 2)):
        v.bar_at = (v.nodes[at].anchor, 10**9)
        assert (await world.act(user, stand, at, Random(1), now=v.last_hit + 1, quality=q, bar=True)).damage == want


async def test_a_big_rock_is_one_node_on_four_tiles_with_more_hits_and_more_pay(db, monkeypatch):
    monkeypatch.setattr(mining.MineRun, "risk", property(lambda self: 0.0))
    monkeypatch.setitem(WORLD.__dict__, "mine_crit_chance", 0.0)
    user = await User.get(1)
    await user.give_instance(PICK)
    v = await world.enter(user, "hub", Random(1))
    kind = WORLD.tiles["big_rock"]
    anchor = next(at for at, n in v.nodes.items() if n.kind is kind)
    block = [(anchor[0] + dx, anchor[1] + dy) for dx in (0, 1) for dy in (0, 1)]
    assert len({id(v.nodes[b]) for b in block}) == 1 and v.nodes[anchor].max_hits == kind.hits > WORLD.cave.rock_hits
    assert not any(world.walkable(v, *b, REG) for b in block)
    stand = (anchor[0] - 1, anchor[1])
    t, dug = 100.0, None
    while dug is None:
        t += 1
        dug = (await world.act(user, stand, anchor, Random(1), now=t)).mined
    assert all(world.walkable(v, *b, REG) for b in block) and v.run.cells_mined == kind.pay
