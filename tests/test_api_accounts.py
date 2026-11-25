"""App accounts (services/app_accounts.py) and the /auth routes: link codes, sign-up, log-in, sessions."""

import httpx
import pytest

from cococap.api import create_app
from cococap.services import app_accounts as acc
from cococap.services.app_accounts import AccountError

PASSWORD = "x" * acc.PASSWORD_MIN


async def test_a_link_code_signs_up_once_and_the_session_is_that_save(db):
    code = await acc.make_link_code(111)
    token = await acc.sign_up("Bry", PASSWORD, code.lower())  # (codes are typed by hand: case does not matter)
    assert await acc.session_user(token) == 111
    assert await acc.username_of(111) == "bry"
    with pytest.raises(AccountError, match="wrong or has expired"):
        await acc.sign_up("other", PASSWORD, code)  # one use only


async def test_an_expired_code_or_a_newer_one_makes_the_old_one_stop_working(db):
    old = await acc.make_link_code(111, now=1000)
    with pytest.raises(AccountError, match="expired"):
        await acc.sign_up("bry", PASSWORD, old, now=1000 + acc.CODE_SECONDS)
    first = await acc.make_link_code(111)
    await acc.make_link_code(111)
    with pytest.raises(AccountError):
        await acc.sign_up("bry", PASSWORD, first)


@pytest.mark.parametrize(("username", "password", "message"), [
    ("ab", PASSWORD, "Usernames"), ("bad name!", PASSWORD, "Usernames"), ("good_name", "x" * (acc.PASSWORD_MIN - 1), "Passwords"),
])
async def test_bad_usernames_and_short_passwords_are_refused(db, username, password, message):
    with pytest.raises(AccountError, match=message):
        await acc.sign_up(username, password, await acc.make_link_code(111))


async def test_a_username_belongs_to_one_save(db):
    await acc.sign_up("bry", PASSWORD, await acc.make_link_code(111))
    with pytest.raises(AccountError, match="taken"):
        await acc.sign_up("BRY", PASSWORD, await acc.make_link_code(222))


async def test_a_new_code_replaces_the_account_and_logs_old_devices_out(db):
    """The forgot-my-password path: /applink again, sign up again."""
    old_token = await acc.sign_up("bry", PASSWORD, await acc.make_link_code(111))
    new_token = await acc.sign_up("bryson", "y" * acc.PASSWORD_MIN, await acc.make_link_code(111))
    assert await acc.session_user(old_token) is None
    assert await acc.session_user(new_token) == 111
    with pytest.raises(AccountError):
        await acc.log_in("bry", PASSWORD)
    assert await acc.session_user(await acc.log_in("bryson", "y" * acc.PASSWORD_MIN)) == 111


async def test_log_in_checks_the_password_and_never_says_which_half_was_wrong(db):
    await acc.sign_up("bry", PASSWORD, await acc.make_link_code(111))
    assert await acc.session_user(await acc.log_in(" Bry ", PASSWORD)) == 111
    for username, password in (("bry", PASSWORD + "!"), ("nobody", PASSWORD)):
        with pytest.raises(AccountError, match="^Wrong username or password.$"):
            await acc.log_in(username, password)


async def test_the_dev_switch_lets_any_password_in_but_never_an_unknown_name(db, monkeypatch):
    await acc.sign_up("bry", PASSWORD, await acc.make_link_code(111))
    monkeypatch.setenv("APP_SKIP_PASSWORD", "1")
    assert await acc.session_user(await acc.log_in("bry", "anything")) == 111
    with pytest.raises(AccountError, match="^Wrong username or password.$"):
        await acc.log_in("nobody", "anything")
    monkeypatch.setenv("APP_SKIP_PASSWORD", "0")
    with pytest.raises(AccountError, match="^Wrong username or password.$"):
        await acc.log_in("bry", "anything")


async def test_sessions_expire_and_log_out_ends_one(db):
    token = await acc.sign_up("bry", PASSWORD, await acc.make_link_code(111), now=1000)
    assert await acc.session_user(token, now=1000 + acc.SESSION_SECONDS - 1) == 111
    assert await acc.session_user(token, now=1000 + acc.SESSION_SECONDS) is None
    token = await acc.log_in("bry", PASSWORD)
    await acc.log_out(token)
    assert await acc.session_user(token) is None


async def test_nothing_secret_is_stored_in_the_clear(db):
    from sqlalchemy import text

    from cococap.db import get_database

    code = await acc.make_link_code(111)
    token = await acc.sign_up("bry", PASSWORD, code)
    values = []
    async with get_database().session() as session:
        for table in ("app_accounts", "app_sessions", "app_link_codes"):
            values += [str(v) for row in (await session.execute(text(f"SELECT * FROM {table}"))).all() for v in row]
    dump = " ".join(values)
    assert values and PASSWORD not in dump and token not in dump and code not in dump


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app()), base_url="http://test")


async def test_the_auth_routes_end_to_end(db):
    async with client() as c:
        assert (await c.get("/me")).status_code == 401
        r = await c.post("/auth/signup", json={"username": "bry", "password": PASSWORD, "code": "WRONG"})
        assert r.status_code == 400 and "code" in r.json()["error"]
        r = await c.post("/auth/signup", json={"username": "bry", "password": PASSWORD, "code": await acc.make_link_code(111)})
        token = r.json()["token"]
        me = (await c.get("/me", headers={"Authorization": f"Bearer {token}"})).json()
        assert me["username"] == "bry" and {s["skill"] for s in me["skills"]} >= {"mining", "fishing"}
        assert (await c.post("/auth/login", json={"username": "bry", "password": "nope-nope"})).status_code == 400
        assert (await c.post("/auth/logout", headers={"Authorization": f"Bearer {token}"})).status_code == 200
        assert (await c.get("/me", headers={"Authorization": f"Bearer {token}"})).status_code == 401
