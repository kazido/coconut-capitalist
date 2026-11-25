"""Item details for the app's detail card: cococap/services/item_info.py (where it drops, what uses it) and GET /items/{id}."""

import httpx
import pytest

from cococap.api import create_app
from cococap.api.views import item_view
from cococap.registry import get_registry
from cococap.services import app_accounts as acc
from cococap.services import item_info
from cococap.user import User

REG = get_registry()


def texts(lines) -> list[str]:
    return [line.text for line in lines]


def test_every_item_can_be_described():
    for item_id in REG.items:
        info = item_info.info(item_id, REG)
        assert info.item.id == item_id


def test_a_fish_says_which_waters_it_is_caught_in():
    water = next(w for w in REG.fishing.waters if w.fish)
    fish_id = next(iter(water.fish))
    waters = [w for w in REG.fishing.waters if fish_id in w.fish]
    line = next(t for t in texts(item_info.info(fish_id, REG).sources) if t.startswith("Caught at"))
    assert water.name in line
    assert len(waters) <= 3 or f"{len(waters)} waters" in line


def test_ore_says_which_mines_it_is_dug_in():
    site = REG.mining.mines[0]
    ore = REG.mining.tables_of(site)[0][0]
    place = next(loc for loc in REG.locations["mining"] if loc.id == site.id)
    line = next(t for t in texts(item_info.info(ore, REG).sources) if t.startswith("Mined at"))
    assert place.name in line


def test_a_recipe_shows_on_its_inputs_and_its_output():
    recipe = next(iter(REG.recipes.values()))
    some_input = next(iter(recipe.inputs))
    assert any(recipe.name in t for t in texts(item_info.info(some_input, REG).uses))
    assert any("Workbench" in t for t in texts(item_info.info(recipe.output, REG).sources))


def test_a_seed_says_what_it_grows_and_the_crop_where_it_comes_from():
    seed = next(i for i in REG.items.values() if i.seed)
    crop = REG.item(seed.seed.grows_into)
    assert f"Plant it to grow {crop.name}" in texts(item_info.info(seed.id, REG).uses)
    grower = REG.item(crop.crop.seed)
    assert f"Grown from {grower.name}" in texts(item_info.info(crop.id, REG).sources)


def test_ship_parts_say_which_ship_they_build():
    tier = next(t for t in REG.areas.ship_tiers if t.parts)
    part, count = next(iter(tier.parts.items()))
    assert f"{count} to build the {tier.name}" in texts(item_info.info(part, REG).uses)


def test_a_starred_variant_comes_from_where_its_base_item_does():
    starred = next(i for i in REG.items.values() if i.star_of and item_info.sources(REG.item(i.star_of), REG))
    base_lines = item_info.sources(REG.item(starred.star_of), REG)
    lines = item_info.info(starred.id, REG).sources
    assert REG.item(starred.star_of).name in lines[0].text
    assert all(line in lines for line in base_lines)


def test_item_json_names_its_bundled_art_best_first():
    starred = next(i for i in REG.items.values() if i.star_of)
    assert item_view(starred)["art"] == [starred.id, starred.star_of]
    plain = next(i for i in REG.items.values() if not i.star_of and not i.is_quest)
    assert item_view(plain)["art"] == [plain.id]


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://test")


async def logged_in(discord_id: int = 222) -> dict:
    token = await acc.sign_up(f"p{discord_id}", "password1", await acc.make_link_code(discord_id))
    return {"Authorization": f"Bearer {token}"}


async def test_the_detail_route_shows_how_many_you_own_and_where_it_comes_from(db):
    water = next(w for w in REG.fishing.waters if w.fish)
    fish = REG.item(next(iter(water.fish)))
    headers = await logged_in()
    user = await User.get(222)
    await user.add_item(fish.id, 3)
    async with client() as c:
        r = await c.get(f"/items/{fish.id}", headers=headers)
    assert r.status_code == 200
    body = r.json()
    assert body["item"]["quantity"] == 3
    assert body["sell_price"] == fish.sell_price
    assert any(s["kind"] == "fishing" and water.name in s["text"] for s in body["sources"])
    assert "<:" not in body["wiki"] and "<:" not in body["description"]


@pytest.mark.parametrize("path", ["/items/no_such_item"])
async def test_an_unknown_item_is_a_404_and_details_need_a_log_in(db, path):
    async with client() as c:
        assert (await c.get(path)).status_code == 401
        assert (await c.get(path, headers=await logged_in(333))).status_code == 404


async def test_selling_from_the_card_pays_what_the_shop_pays_and_takes_the_items(db):
    fish = next(i for i in REG.items.values() if i.category == "fish" and i.sellable and not i.is_instance)
    headers = await logged_in(555)
    user = await User.get(555)
    await user.add_item(fish.id, 5)
    before = user.purse
    async with client() as c:
        detail = (await c.get(f"/items/{fish.id}", headers=headers)).json()
        r = await c.post(f"/items/{fish.id}/sell", json={"quantity": 2}, headers=headers)
        too_many = await c.post(f"/items/{fish.id}/sell", json={"quantity": 99}, headers=headers)
    assert detail["sellable"] and detail["shop_problem"] is None
    assert r.status_code == 200
    body = r.json()
    assert body["earned"] == detail["sell_here"] * 2
    assert body["left"] == 3
    await user.refresh()
    assert user.purse == before + body["earned"]
    assert too_many.status_code == 400  # the shop's own message ("You don't have 99 ...")
