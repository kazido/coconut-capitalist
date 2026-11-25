"""Accounts for the standalone app: username + password, tied to a player's existing save.

How a player gets an account: `/applink` on Discord gives a one-time code (`make_link_code`), and the app's sign-up form takes a
username, a password and that code (`sign_up`). The code proves the person owns that Discord save. A code for a save that already
has an account replaces its username and password: that is also the "forgot my password" path.

Passwords are hashed with argon2. Session tokens and link codes are random and only their SHA-256 is stored, so a copy of the
database cannot log anyone in. Plan: docs/plans/standalone-app.md.
"""

import hashlib
import os
import re
import secrets
import time

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import delete, select

from cococap.db import get_database
from cococap.db.tables import AppAccountRow, AppLinkCodeRow, AppSessionRow
from cococap.errors import GameRuleError
from cococap.user import User

USERNAME_RE = re.compile(r"^[a-z0-9_]{3,20}$")
PASSWORD_MIN = 8
CODE_SECONDS = 10 * 60  # a link code works for 10 minutes
SESSION_SECONDS = 30 * 24 * 3600  # a device stays logged in for 30 days
CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I/L: the player types it from Discord
CODE_LENGTH = 8

_hasher = PasswordHasher()


class AccountError(GameRuleError):
    """A sign-up or log-in was refused; the message is shown to the player."""


def _digest(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def normalise_username(username: str) -> str:
    return username.strip().lower()


def normalise_code(code: str) -> str:
    return re.sub(r"[\s-]", "", code).upper()


async def make_link_code(discord_id: int, now: float | None = None) -> str:
    """A fresh one-time code for this player's save. Any older code of theirs stops working."""
    now = time.time() if now is None else now
    await User.get(discord_id)  # (makes sure the save exists: the code's row points at it)
    code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
    async with get_database().session() as session:
        await session.execute(delete(AppLinkCodeRow).where(AppLinkCodeRow.discord_id == discord_id))
        session.add(AppLinkCodeRow(code_hash=_digest(code), discord_id=discord_id, expires=now + CODE_SECONDS))
    return code


async def _new_session(session, discord_id: int, now: float) -> str:
    token = secrets.token_urlsafe(32)
    await session.execute(delete(AppSessionRow).where(AppSessionRow.discord_id == discord_id, AppSessionRow.expires <= now))  # (tidy up old ones)
    session.add(AppSessionRow(token_hash=_digest(token), discord_id=discord_id, expires=now + SESSION_SECONDS))
    return token


async def sign_up(username: str, password: str, code: str, now: float | None = None) -> str:
    """Create (or, for a save that has one, replace) the app account for the save the code belongs to. Returns a session token."""
    now = time.time() if now is None else now
    username = normalise_username(username)
    if not USERNAME_RE.match(username):
        raise AccountError("Usernames are 3 to 20 letters, numbers or underscores.")
    if len(password) < PASSWORD_MIN:
        raise AccountError(f"Passwords need at least {PASSWORD_MIN} characters.")
    async with get_database().session() as session:
        link = await session.get(AppLinkCodeRow, _digest(normalise_code(code)))
        if link is None or link.expires <= now:
            raise AccountError("That code is wrong or has expired. Use /applink on Discord for a new one.")
        taken = await session.get(AppAccountRow, username)
        if taken is not None and taken.discord_id != link.discord_id:
            raise AccountError("That username is taken.")
        discord_id = link.discord_id
        await session.delete(link)  # one use only
        # A save has one account: replacing it logs every old device out too.
        await session.execute(delete(AppAccountRow).where(AppAccountRow.discord_id == discord_id))
        await session.execute(delete(AppSessionRow).where(AppSessionRow.discord_id == discord_id))
        await session.flush()
        session.add(AppAccountRow(username=username, password_hash=_hasher.hash(password), discord_id=discord_id, created=now))
        return await _new_session(session, discord_id, now)


async def log_in(username: str, password: str, now: float | None = None) -> str:
    """Check the password and return a new session token. The error never says which half was wrong."""
    now = time.time() if now is None else now
    async with get_database().session() as session:
        account = await session.get(AppAccountRow, normalise_username(username))
        try:
            if account is None:
                raise VerificationError
            # Dev only: ./play sets APP_SKIP_PASSWORD=1 so the owner can log in with any password while testing.
            # Never set on a hosted server. The username must still exist.
            if os.getenv("APP_SKIP_PASSWORD", "").strip() == "1":
                return await _new_session(session, account.discord_id, now)
            _hasher.verify(account.password_hash, password)
        except (VerificationError, InvalidHashError):
            raise AccountError("Wrong username or password.") from None
        if _hasher.check_needs_rehash(account.password_hash):
            account.password_hash = _hasher.hash(password)
        return await _new_session(session, account.discord_id, now)


async def session_user(token: str, now: float | None = None) -> int | None:
    """The Discord id (the save) a session token is logged in as, or None if it is unknown or expired."""
    now = time.time() if now is None else now
    async with get_database().session() as session:
        row = await session.get(AppSessionRow, _digest(token))
        if row is None or row.expires <= now:
            return None
        return row.discord_id


async def username_of(discord_id: int) -> str | None:
    async with get_database().session() as session:
        return (await session.execute(select(AppAccountRow.username).where(AppAccountRow.discord_id == discord_id))).scalar()


async def log_out(token: str) -> None:
    async with get_database().session() as session:
        await session.execute(delete(AppSessionRow).where(AppSessionRow.token_hash == _digest(token)))
