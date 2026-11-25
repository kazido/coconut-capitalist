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
