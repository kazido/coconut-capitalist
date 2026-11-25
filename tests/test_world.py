"""The world grid: the tile legend and the hand-made maps (configs/world.toml, configs/maps/*.json)."""

from cococap.registry import get_registry
from cococap.registry.models import HandMap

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


async def chopper(uid: int) -> User:
    user = await User.get(uid)
    await user.give_instance("tool_axe_starter")  # not equipped: the world holds it for you
    return user


def _beside(v: world.Visit, kind: str) -> tuple[tuple[int, int], tuple[int, int]]:
    """A node of `kind` and a walkable tile next to it."""
    for (x, y), node in v.nodes.items():
        if node.kind.id == kind:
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
        r = await world.act(user, stand, tree_at, Random(2), now=100.0)
        hits += 1
        if r.reward is not None:
            break
        assert r.kind == "hit" and hits < 1000
    assert node.tree.felled and r.reward.xp > 0 and hits == -(-node.tree.max_hp // REG.item("tool_axe_starter").tool.power)
    with pytest.raises(world.WorldError, match="growing back"):
        await world.act(user, stand, tree_at, Random(2), now=100.0)
    # it grows back after its respawn time, as a fresh tree
    await world.act(user, stand, tree_at, Random(2), now=100.0 + node.kind.respawn)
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


async def test_a_quick_cast_lands_a_fish_on_the_bite_without_a_fight(db, monkeypatch):
    monkeypatch.setattr(world, "_refill_swirls", lambda *a: None)  # no swirl may land on our water
    user, v, stand, water = await _at_the_shore(1)
    r = await world.act(user, stand, water, Random(3), now=100.0)
    assert r.kind == "cast" and r.line is not None
    catch = await world.reel(user, now=r.line.cast.bite_at, rng=Random(3))
    assert await user.item_quantity(catch.fish.id) >= 1
    with pytest.raises(world.WorldError, match="isn't in the water"):
        await world.reel(user, now=r.line.cast.bite_at)  # once


async def test_pulling_up_before_the_bite_loses_the_fish(db, monkeypatch):
    monkeypatch.setattr(world, "_refill_swirls", lambda *a: None)
    user, v, stand, water = await _at_the_shore(1)
    r = await world.act(user, stand, water, Random(3), now=100.0)
    with pytest.raises(world.WorldError, match="Too early"):
        await world.reel(user, now=r.line.cast.bite_at - 0.5)


async def test_a_swirl_opens_the_fight(db):
    user, v, stand, water = await _at_the_shore(1)
    v.swirls = {water: 10**12}
    r = await world.act(user, stand, water, Random(3), now=100.0)
    assert r.kind == "open" and r.opens == "swirl" and water not in v.swirls
