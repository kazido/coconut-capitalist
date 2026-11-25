"""The player over the app's API (cococap/api/player.py): /me carries the current area for the Map hub."""

import httpx

from cococap.api import create_app
from cococap.services import app_accounts as acc
from cococap.services import areas
from cococap.user import User


async def test_me_says_which_area_you_are_in_and_its_skills(db):
    token = await acc.sign_up("p444", "password1", await acc.make_link_code(444))
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://test") as c:
        r = await c.get("/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 200
    area = await areas.current_area(await User.get(444))
    body = r.json()["area"]
    assert body["id"] == area.id and body["name"] == area.name
    assert body["skills"] == list(area.skills)
    assert body["art"] == [f"area_{area.id}"]
