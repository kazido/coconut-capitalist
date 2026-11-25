"""Run the game server the app talks to (`./play` starts it).

    python -m cococap.api                 serve (API_HOST / API_PORT, default 127.0.0.1:8765)
    python -m cococap.api code <id>       print a one-time sign-up code for the save with that player id

One server per database: it keeps live runs (mines, fishing lines) in memory.
"""

import asyncio
import sys
from logging import getLogger


from cococap import constants, logs
from cococap.api import server
from cococap.db import Database, close_database, init_database

log = getLogger("api")


async def serve() -> None:
    logs.setup()
    await init_database(Database.from_path(constants.DATABASE_PATH), migrate=True)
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
