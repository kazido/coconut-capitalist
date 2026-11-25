"""The app's web API skeleton (cococap/api/): health, error handling, CORS, and serving on the bot's loop."""

import asyncio
import socket

import httpx
import pytest

from cococap.api import create_app, server
from cococap.api.app import API_VERSION, DEFAULT_ORIGINS
from cococap.errors import GameRuleError


def client(app=None) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app or create_app()), base_url="http://test")


async def test_health_reports_the_api_version():
    async with client() as c:
        r = await c.get("/health")
    assert r.status_code == 200
    assert r.json() == {"ok": True, "api_version": API_VERSION}


async def test_a_broken_game_rule_is_a_400_with_the_players_message():
    app = create_app()

    @app.get("/boom")
    async def boom():
        raise GameRuleError("You don't have a bomb.")

    async with client(app) as c:
        r = await c.get("/boom")
    assert r.status_code == 400
    assert r.json() == {"error": "You don't have a bomb."}


async def test_any_other_error_is_not_shown_to_the_player():
    app = create_app()

    @app.get("/bug")
    async def bug():
        raise RuntimeError("internal detail")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app, raise_app_exceptions=False), base_url="http://test") as c:
        r = await c.get("/bug")
    assert r.status_code == 500
    assert "internal detail" not in r.text


async def test_only_known_client_origins_may_call_it(monkeypatch):
    monkeypatch.setenv("API_CORS_ORIGINS", "tauri://localhost")
    async with client() as c:
        for origin in (*DEFAULT_ORIGINS, "tauri://localhost"):
            r = await c.get("/health", headers={"Origin": origin})
            assert r.headers.get("access-control-allow-origin") == origin
        r = await c.get("/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


@pytest.mark.parametrize(("value", "on"), [(None, False), ("0", False), ("", False), ("1", True), ("true", True), ("ON", True)])
def test_the_api_is_off_unless_asked_for(monkeypatch, value, on):
    if value is None:
        monkeypatch.delenv("API_ENABLED", raising=False)
    else:
        monkeypatch.setenv("API_ENABLED", value)
    assert server.enabled() is on


async def test_it_serves_on_the_running_loop_and_stops_cleanly():
    with socket.socket() as s:  # a free port on this machine
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    api = server.build_server(host="127.0.0.1", port=port)
    task = server.start(api)
    for _ in range(100):  # wait for it to bind
        if api.started:
            break
        await asyncio.sleep(0.02)
    async with httpx.AsyncClient() as c:
        r = await c.get(f"http://127.0.0.1:{port}/health")
    assert r.json()["ok"] is True
    await server.stop(api, task)
    assert task.done()
