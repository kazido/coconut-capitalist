"""The world's stations over HTTP (cococap/api/stations.py): the farm sign, the workbench and the anvil."""

from cococap.registry import get_registry
from cococap.user import User
from tests.test_api_mining import client, logged_in

REG = get_registry()


async def test_the_farm_gives_its_seeds_once_and_plants_even_on_an_island_with_no_field(db):
    async with client() as c:
        auth = await logged_in(c)
        first = (await c.get("/farm", headers=auth)).json()
        assert (await c.get("/farm", headers=auth)).json()["gift"] == []  # (the gift comes once)
        seed = next((s for s in first["seeds"] if s["grows"]), None)
        assert seed is not None, "the starter gift has a seed that grows in field 1"
        plot = next(p for p in first["plots"] if p["unlocked"])
        r = await c.post("/farm/plant", json={"plot": plot["number"], "seed": seed["id"]}, headers=auth)
        assert r.status_code == 200, r.text
        assert next(p for p in r.json()["plots"] if p["number"] == plot["number"])["seed"]["id"] == seed["id"]


async def test_the_workbench_lists_recipes_and_refuses_what_you_cannot_make(db):
    async with client() as c:
        auth = await logged_in(c)
        bench = (await c.get("/bench", headers=auth)).json()
        assert len(bench["recipes"]) == len(REG.recipes)
        cant = next(r for r in bench["recipes"] if r["can_make"] == 0)
        assert (await c.post("/bench/craft", json={"recipe": cant["id"]}, headers=auth)).status_code == 400


async def test_the_anvil_smiths_a_tool_from_a_base_and_a_trim(db):
    from random import Random

    from cococap.services import smithing

    async with client() as c:
        auth = await logged_in(c)
        user = await User.get(111)
        base = await smithing.give_part(user, "base", 1, Random(1))
        trim = await smithing.give_part(user, "trim", 1, Random(2))
        anvil = (await c.get("/anvil", headers=auth)).json()
        assert {p["id"] for p in anvil["parts"]} >= {base.id, trim.id}
        r = await c.post("/anvil/smith", json={"kind": "axe", "base": base.id, "trim": trim.id}, headers=auth)
        assert r.status_code == 200, r.text
        assert r.json()["made"]["power"] > 0 and not r.json()["parts"]


async def test_the_sea_map_shows_where_you_are_and_what_the_next_island_needs(db):
    async with client() as c:
        auth = await logged_in(c)
        sea = (await c.get("/sea", headers=auth)).json()
        here = [i for i in sea["islands"] if i["here"]]
        assert len(here) == 1 and here[0]["id"] == REG.areas.areas[0].id and here[0]["has_map"]
        nxt = next(i for i in sea["islands"] if i["next"])
        assert nxt["needs"]  # (a new island needs a ship and fuel)
        assert (await c.post("/sea/sail", json={"area": nxt["id"]}, headers=auth)).status_code == 400
