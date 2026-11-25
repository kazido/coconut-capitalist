"""Run ONLY the API, without the Discord gateway. For building and testing the client locally.

    python -m cococap.api                 serve (API_HOST / API_PORT, default 127.0.0.1:8765)
    python -m cococap.api code <id>       print a one-time sign-up code for the save with that Discord id (what /applink gives)

Do not serve this next to the bot on the same database: each process would keep its own live runs in memory. In production the
bot serves the API itself (API_ENABLED=1). If BOT_TOKEN is set, the bot's emoji are fetched once over Discord's REST API so items
show their real art; without it the client shows plain emoji.
"""

import asyncio
import sys
from dataclasses import dataclass
from logging import getLogger

import httpx

from cococap import constants, emojis
from cococap.api import server
from cococap.db import Database, close_database, init_database
from utils import logs

log = getLogger("api")


@dataclass
class _Emoji:
    """The shape `emojis.load` takes (name, id, animated, and str() = the mention)."""

    name: str
    id: int
    animated: bool

    def __str__(self) -> str:
        return f"<{'a' if self.animated else ''}:{self.name}:{self.id}>"


async def load_emojis() -> None:
    if not constants.TOKEN:
        log.info("No BOT_TOKEN: items use plain emoji")
        return
    headers = {"Authorization": f"Bot {constants.TOKEN}"}
    try:
        async with httpx.AsyncClient(base_url="https://discord.com/api/v10", headers=headers, timeout=15) as c:
            app = (await c.get("/applications/@me")).raise_for_status().json()
            found = (await c.get(f"/applications/{app['id']}/emojis")).raise_for_status().json()
        emojis.load(_Emoji(e["name"], int(e["id"]), bool(e.get("animated"))) for e in found.get("items", []))
        log.info("Loaded %d application emojis over REST", len(found.get("items", [])))
    except Exception:  # noqa: BLE001 - art is optional; the game works without it
        log.exception("Could not fetch the bot's emojis; using plain emoji")


async def serve() -> None:
    logs.setup()
    await init_database(Database.from_path(constants.DATABASE_PATH), migrate=True)
    await load_emojis()
    api = server.build_server(own_signals=True)
    try:
        await api.serve()  # until Ctrl+C
    finally:
        await close_database()


async def code(discord_id: int) -> None:
    from cococap.services import app_accounts

    await init_database(Database.from_path(constants.DATABASE_PATH), migrate=True)
    try:
        print(await app_accounts.make_link_code(discord_id))
    finally:
        await close_database()


if __name__ == "__main__":
    if len(sys.argv) == 3 and sys.argv[1] == "code":
        asyncio.run(code(int(sys.argv[2])))
    elif len(sys.argv) == 1:
        asyncio.run(serve())
    else:
        sys.exit(__doc__)
