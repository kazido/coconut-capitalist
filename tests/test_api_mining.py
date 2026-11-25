"""The mine over the app's API (cococap/api/mining.py), the strike bonus (MineRun.dig's `strike`), and the live drop feed."""

from random import Random

import httpx
import pytest

from cococap.api import create_app, live
from cococap.api import mining as api_mining
from cococap.registry import get_registry
from cococap.services import app_accounts as acc
from cococap.services import mining as m
from cococap.user import User

REG = get_registry()
RULES = REG.mining


def test_a_perfect_strike_takes_the_configured_share_off_the_digs_pressure():
    d = RULES.descent
    plain, struck, half = (m.MineRun(RULES, REG, Random(7), cursors=[2]) for _ in range(3))
    plain.dig()
    struck.dig(strike=1.0)
    half.dig(strike=0.5)
    assert plain.danger > 0
    assert struck.danger == pytest.approx(plain.danger * (1 - d.strike_shave))
    assert half.danger == pytest.approx(plain.danger * (1 - d.strike_shave / 2))


def test_a_strike_never_counts_for_more_than_perfect_and_a_miss_is_a_plain_dig():
    plain, cheat, miss = (m.MineRun(RULES, REG, Random(7), cursors=[2]) for _ in range(3))
    plain.dig(strike=1.0)
    cheat.dig(strike=50.0)
    miss.dig(strike=-3.0)
    reference = m.MineRun(RULES, REG, Random(7), cursors=[2])
    reference.dig()
    assert cheat.danger == pytest.approx(plain.danger)
    assert miss.danger == pytest.approx(reference.danger)


@pytest.fixture(autouse=True)
def _fresh_api_state():
    api_mining._runs.clear()
    api_mining._summaries.clear()
    live.hub.history.clear()
    yield
    m._LIVE_RUNS.clear()


async def logged_in(c: httpx.AsyncClient, discord_id: int = 111) -> dict:
    token = await acc.sign_up(f"p{discord_id}", "password1", await acc.make_link_code(discord_id))
    return {"Authorization": f"Bearer {token}"}


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://test")


async def test_a_whole_mine_from_the_app_is_banked_like_one_from_discord(db):
    async with client() as c:
        auth = await logged_in(c)
        assert (await c.get("/mining/run", headers=auth)).json()["run"] is None
        listing = (await c.get("/mining/sites", headers=auth)).json()
        sites = listing["sites"]
        assert sites and "hint" in listing
        state = (await c.post("/mining/start", json={"location": sites[0]["id"]}, headers=auth)).json()
        run = state["run"]
        assert run["depth"] == 0 and run["floor"] == RULES.descent.floor and len(run["ahead"]) == RULES.descent.lookahead
        assert run["strike"] == {"shave": RULES.descent.strike_shave, "window": RULES.descent.strike_window, "seconds": RULES.descent.strike_seconds,
                                "chain_window": RULES.descent.chain_window, "chain_cap": RULES.descent.chain_cap}
        before = run["cursors"]
        moved = (await c.post("/mining/move", json={"step": 1}, headers=auth)).json()["run"]["cursors"]
        assert moved == sorted((col + 1) % run["columns"] for col in before)
        state = (await c.post("/mining/dig", json={"strike": 1.0}, headers=auth)).json()
        assert state["event"]["kind"] == "dig" and state["run"]["depth"] in (1, 0)  # (0 only if it broke straight into a wyrmhole)
        if not state["run"]["finished"]:
            state = (await c.post("/mining/leave", headers=auth)).json()
        assert state["run"]["finished"] and state["summary"] is not None
        user = await User.get(111)
        owned = await user.items()
        for stack in state["summary"]["haul"]:
            assert owned.get(stack["id"], 0) >= stack["quantity"]  # banked into the save the bot uses
        r = await c.post("/mining/dig", json={"strike": 0}, headers=auth)
        assert r.status_code == 400 and r.json()["error"]  # a finished mine refuses more, with the player's message


async def test_mine_actions_need_a_run_and_a_log_in(db):
    async with client() as c:
        assert (await c.post("/mining/dig", json={})).status_code == 401
        auth = await logged_in(c)
        r = await c.post("/mining/dig", json={}, headers=auth)
        assert r.status_code == 400 and "not in a mine" in r.json()["error"]
        assert (await c.post("/mining/dig", json={"strike": 2}, headers=auth)).status_code == 422  # out of range is refused outright


async def test_a_mine_started_on_discord_carries_on_in_the_app(db):
    user = await User.get(111)
    run = await m.start_run(user, Random(1))
    async with client() as c:
        auth = await logged_in(c)
        state = (await c.get("/mining/run", headers=auth)).json()
    assert state["run"]["site"]["id"] == run.site.id and api_mining._runs[111] is run


class FakeSocket:
    def __init__(self):
        self.sent = []

    async def send_json(self, event):
        self.sent.append(event)


async def test_only_rare_finds_go_to_the_live_feed():
    ws = FakeSocket()
    live.hub.clients[ws] = "watcher"
    try:
        await live.announce_drops("bry", [{"id": "plain", "rare": 0}, {"id": "gem", "rare": 2}])
    finally:
        live.hub.clients.pop(ws)
    assert [e["item"]["id"] for e in ws.sent] == ["gem"]
    assert ws.sent[0]["type"] == "drop" and ws.sent[0]["name"] == "bry" and ws.sent[0]["level"] == 2
    assert list(live.hub.history) == ws.sent  # a newly opened app sees it too


@pytest.mark.world
async def test_a_player_whose_area_has_no_mine_is_told_where_mining_opens(db):
    async with client() as c:
        auth = await logged_in(c)
        listing = (await c.get("/mining/sites", headers=auth)).json()
    assert listing["sites"] == []
    assert listing["hint"]  # e.g. "Mining opens when you reach Rust Belt."


def _clocked(start=100.0):
    run = m.MineRun(RULES, REG, Random(7), cursors=[2])
    now = [start]
    run.clock = lambda: now[0]
    return run, now


def test_good_strikes_inside_the_window_build_a_chain_up_to_the_cap():
    d = RULES.descent
    run, now = _clocked()
    for i in range(d.chain_cap + 3):
        if run.finished:
            break
        now[0] += d.chain_window / 2
        run.dig(strike=0.6)
        assert run.chain == min(d.chain_cap, i + 1)


def test_a_miss_or_a_pause_breaks_the_chain():
    d = RULES.descent
    run, now = _clocked()
    run.dig(strike=0.9)
    now[0] += 1
    run.dig(strike=0.9)
    assert run.chain == 2
    now[0] += 1
    run.dig(strike=0.0)
    assert run.chain == 0
    run.dig(strike=0.9)
    now[0] += d.chain_window + 1
    run.dig(strike=0.9)
    assert run.chain == 1  # the pause restarted it
