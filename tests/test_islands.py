"""Islands as painted scenes (configs/islands.toml, cococap/api/islands.py)."""

from cococap.registry import get_registry
from cococap.registry.models import Island
from tests.test_api_mining import client, logged_in

REG = get_registry()


def test_every_island_is_valid_and_the_first_area_has_one():
    areas, npcs = {a.id for a in REG.areas.areas}, set(REG.world.npcs)
    assert REG.areas.areas[0].id in REG.islands
    for island in REG.islands.values():
        assert island.problems(areas, npcs) == []


def test_problems_catch_a_bad_island():
    first = REG.areas.areas[0].id
    spot = {"id": "a", "kind": "dock", "name": "A", "key": "1", "x": 0, "y": 0, "w": 10, "h": 10}
    ok = Island(id=first, name="T", width=20, height=20, spot=[spot])
    assert ok.problems({first}, set()) == []
    assert Island(id=first, name="T", width=20, height=20, spot=[spot, {**spot, "id": "b"}]).problems({first}, set())  # a key twice
    assert Island(id=first, name="T", width=5, height=5, spot=[spot]).problems({first}, set())  # off the scene
    assert Island(id=first, name="T", width=20, height=20, spot=[{**spot, "kind": "npc:nobody"}]).problems({first}, set())


async def test_the_island_api_gives_the_scene_its_spots_and_the_peoples_lines(db):
    async with client() as c:
        auth = await logged_in(c)
        r = (await c.get("/island", headers=auth)).json()
        assert r["island"]["id"] == REG.areas.areas[0].id
        people = [s for s in r["island"]["spots"] if s["kind"].startswith("npc:")]
        assert people and all(p["npc"]["lines"] for p in people)
        assert {t["skill"] for t in r["tools"]} >= {"fishing", "mining", "foraging"}
