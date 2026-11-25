"""Run ONLY the API, without Discord: `python -m cococap.api`. For building the client locally.

Do not run this next to the bot on the same database: each process would keep its own live runs in memory. In production the
bot serves the API itself (API_ENABLED=1).
"""

import asyncio

from cococap.api import server
from cococap.constants import DATABASE_PATH
from cococap.db import Database, close_database, init_database
from utils import logs


async def main() -> None:
    logs.setup()
    await init_database(Database.from_path(DATABASE_PATH), migrate=True)
    api = server.build_server(own_signals=True)
    try:
        await api.serve()  # until Ctrl+C
    finally:
        await close_database()


if __name__ == "__main__":
    asyncio.run(main())
