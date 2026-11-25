"""The game server for development, with hot reload: `./play` runs

    uvicorn cococap.api.devserver:app --factory --reload --reload-dir cococap --reload-dir configs --reload-include '*.toml' --reload-include '*.json'

so an edit to the rules (cococap/) or the data (configs/*.toml, configs/maps/*.json from the Map Editor) restarts the server by itself in about a second. The client (app/src)
already hot-reloads through Vite. A reload starts a fresh process, so live runs kept in memory (a mine, a fishing line) are dropped:
fine while developing. `python -m cococap.api` is the plain, non-reloading server.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from cococap import constants, logs
from cococap.api.app import create_app
from cococap.db import Database, close_database, init_database


@asynccontextmanager
async def _database(_app: FastAPI):
    await init_database(Database.from_path(constants.DATABASE_PATH), migrate=True)
    try:
        yield
    finally:
        await close_database()


def app() -> FastAPI:
    """The app factory uvicorn calls in each (re)started process: logging, then the save opened for the server's lifetime."""
    logs.setup()
    return create_app(lifespan=_database)
