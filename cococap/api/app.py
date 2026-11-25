"""Build the FastAPI app: routes, error handling and which client origins may call it."""

import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from cococap.api import auth, dev, fishing, islands, items, live, mining, player, areas, stations, tactics, world
from cococap.errors import GameRuleError, NoToolError

API_VERSION = 1  # bumped when a change would break an older client, so the client can say "please update"

# The Vite dev server and the Tauri app's own page (Mac: tauri://localhost, Windows: http(s)://tauri.localhost). A hosted
# browser build adds its site through the env var (comma separated).
DEFAULT_ORIGINS = ("http://localhost:5173", "http://127.0.0.1:5173", "tauri://localhost", "http://tauri.localhost",
                   "https://tauri.localhost")


def allowed_origins() -> list[str]:
    raw = os.getenv("API_CORS_ORIGINS", "")
    extra = [o.strip() for o in raw.split(",") if o.strip()]
    return [*DEFAULT_ORIGINS, *extra]


def create_app(lifespan=None) -> FastAPI:
    """`lifespan` opens and closes the save around the server (the dev server passes one; `python -m cococap.api` opens it itself)."""
    app = FastAPI(title="Coconut Capitalist", version=str(API_VERSION), lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins(),
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(GameRuleError)
    async def game_rule_error(request: Request, exc: GameRuleError) -> JSONResponse:
        # The message is written for the player (see cococap/errors.py), so the client shows it as-is.
        # Anything else is a bug and falls through to FastAPI's plain 500.
        content = {"error": str(exc)}
        if isinstance(exc, NoToolError):  # the app offers Coco's tool for that skill instead of a plain warning
            content["no_tool"] = exc.skill
        return JSONResponse(status_code=400, content=content)

    for router in (auth.router, player.router, items.router, mining.router, fishing.router, live.router, world.router, stations.router, islands.router, areas.router, tactics.router, dev.router):
        app.include_router(router)

    @app.get("/health")
    async def health() -> dict:
        """The client calls this first: is the server up, and does it speak the client's API version?"""
        return {"ok": True, "api_version": API_VERSION, "dev": dev.enabled()}  # dev: the log-in page offers the dev account

    return app
