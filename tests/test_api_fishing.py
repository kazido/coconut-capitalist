"""Fishing over the app's API (cococap/api/fishing.py): cast -> hook -> land, and what the app is (and is not) told."""

import pytest

from cococap.api import fishing as api_fishing
from cococap.api import live
from cococap.registry import get_registry
from cococap.services import fishing as f
from cococap.services import fishing_fight as ff
from cococap.services.equipment import equip
from cococap.user import User
from tests.test_api_mining import client, logged_in

REG = get_registry()
FIGHT = REG.fishing.fight
T0 = 2_000_000_000.0


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    api_fishing._lines.clear()
    live.hub.history.clear()
    clock = {"now": T0}
    monkeypatch.setattr(api_fishing, "_now", lambda: clock["now"])
    yield clock
    api_fishing._lines.clear()


async def with_rod(discord_id=111):
    user = await User.get(discord_id)
    await equip(user, "fishing", (await user.give_instance("tool_rod_starter")).id)
    return user


async def test_a_whole_catch_from_the_app_is_paid_like_one_from_discord(db, _fresh):
    async with client() as c:
        auth = await logged_in(c)
        user = await with_rod()
        listing = (await c.get("/fishing/waters", headers=auth)).json()
        water = listing["waters"][0]
        assert water["fish"][0]["distance"] == 0 and water["fish"][-1]["distance"] == 1
        line = (await c.post("/fishing/cast", json={"water": water["id"], "power": 1.0}, headers=auth)).json()["line"]
        assert line["fish"] is None and line["fight"] is None  # what bit is only shown once the line is up
        _fresh["now"] = T0 + line["bite_in"] + 0.2
        line = (await c.post("/fishing/hook", headers=auth)).json()["line"]
        fight = line["fight"]
        assert line["hooked"] and line["fish"]["id"] and fight["runs"]
        cast = api_fishing._lines[user.id].cast
        steer = ["left" if cast.wanted(i) == f.LEFT else "right" if cast.wanted(i) == f.RIGHT else "" for i in range(cast.progress, len(cast.pattern))]
        _fresh["now"] += fight["reel_seconds"] + 0.5
        before = (await user.skill("fishing")).stats.fish_caught
        out = (await c.post("/fishing/land", json={"reeled": 1, "strain_peaks": 0, "seconds": fight["reel_seconds"], "steer": steer},
                            headers=auth)).json()
        assert out["caught"] and out["catch"]["fish"]["id"] == line["fish"]["id"]
        assert (await user.skill("fishing")).stats.fish_caught == before + 1
        again = await c.post("/fishing/land", json={"reeled": 1, "seconds": 99, "steer": steer}, headers=auth)
        assert again.status_code == 400  # paid once


async def test_the_app_is_never_told_what_a_hidden_run_is(db, _fresh, monkeypatch):
    fish = next(i for i in f.fish_pool(REG) if i.rarity >= REG.fishing.reel.mystery_from_rarity and i.reel)
    monkeypatch.setattr(f, "roll_fish", lambda *a, **k: fish)
    async with client() as c:
        auth = await logged_in(c)
        await with_rod()
        line = (await c.post("/fishing/cast", json={"power": 1.0}, headers=auth)).json()["line"]
        _fresh["now"] = T0 + line["bite_in"]
        runs = (await c.post("/fishing/hook", headers=auth)).json()["line"]["fight"]["runs"]
        assert "hidden" in runs and set(runs) <= {"left", "right", "tired", "hidden"}


async def test_a_snapped_line_over_the_api_pays_nothing(db, _fresh):
    async with client() as c:
        auth = await logged_in(c)
        user = await with_rod()
        line = (await c.post("/fishing/cast", json={"power": 0.2}, headers=auth)).json()["line"]
        _fresh["now"] = T0 + line["bite_in"]
        fight = (await c.post("/fishing/hook", headers=auth)).json()["line"]["fight"]
        items, purse = await user.items(), user.purse
        _fresh["now"] += fight["reel_seconds"]
        out = (await c.post("/fishing/land", json={"reeled": 1, "strain_peaks": fight["slack"] + 1, "seconds": fight["reel_seconds"]},
                            headers=auth)).json()
        assert not out["caught"] and out["catch"] is None and out["reason"] in ("snapped",)
        assert await user.items() == items and (await User.get(user.id)).purse == purse


async def test_you_cannot_cast_over_a_fish_on_the_line(db, _fresh):
    async with client() as c:
        auth = await logged_in(c)
        await with_rod()
        line = (await c.post("/fishing/cast", json={}, headers=auth)).json()["line"]
        _fresh["now"] = T0 + line["bite_in"]
        await c.post("/fishing/hook", headers=auth)
        assert (await c.post("/fishing/cast", json={}, headers=auth)).status_code == 400
        assert ff.min_seconds(REG.item("fish_cod"), FIGHT) > 0
