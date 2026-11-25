"""Sign-up, log-in, log-out, and `current_user`: the dependency every logged-in route takes."""

from dataclasses import dataclass

from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel

from cococap.services import app_accounts
from cococap.user import User

router = APIRouter(prefix="/auth", tags=["auth"])


class SignUp(BaseModel):
    username: str
    password: str
    code: str


class LogIn(BaseModel):
    username: str
    password: str


@dataclass
class Player:
    """Who is calling: their save and their app username (shown in chat)."""

    user: User
    username: str
    token: str


def _bearer(authorization: str | None) -> str:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Log in first.")
    return authorization.split(" ", 1)[1].strip()


async def player_for_token(token: str) -> Player | None:
    discord_id = await app_accounts.session_user(token)
    if discord_id is None:
        return None
    return Player(await User.get(discord_id), await app_accounts.username_of(discord_id) or "player", token)


async def current_user(authorization: str | None = Header(default=None)) -> Player:
    player = await player_for_token(_bearer(authorization))
    if player is None:
        raise HTTPException(status_code=401, detail="Your session ended. Log in again.")
    return player


@router.post("/signup")
async def sign_up(body: SignUp) -> dict:
    token = await app_accounts.sign_up(body.username, body.password, body.code)
    return {"token": token, "username": app_accounts.normalise_username(body.username)}


@router.post("/login")
async def log_in(body: LogIn) -> dict:
    token = await app_accounts.log_in(body.username, body.password)
    return {"token": token, "username": app_accounts.normalise_username(body.username)}


@router.post("/logout")
async def log_out(player: Player = Depends(current_user)) -> dict:
    await app_accounts.log_out(player.token)
    return {"ok": True}
