"""Run the API on the bot's own event loop.

One process serves both front-ends on purpose: live state (mining runs in `services.mining._LIVE_RUNS`, open sessions, the
websocket hub later) lives in memory, and two processes would each have their own copy. The bot starts it from `setup_hook`.

Settings (env / .env):
  API_ENABLED  "1" to serve the API (off by default, so the bot never opens a port nobody asked for)
  API_HOST     default 127.0.0.1 (this machine only; use 0.0.0.0 behind a proxy when hosting)
  API_PORT     default 8765
"""

import asyncio
import os
from logging import getLogger

import uvicorn

from cococap.api.app import create_app

log = getLogger("api")

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8765


def enabled() -> bool:
    return os.getenv("API_ENABLED", "0").strip().lower() in ("1", "true", "yes", "on")


def build_server(host: str | None = None, port: int | None = None, *, own_signals: bool = False) -> uvicorn.Server:
    """`own_signals` lets uvicorn handle Ctrl+C itself: only when the API runs alone (`python -m cococap.api`)."""
    config = uvicorn.Config(
        create_app(),
        host=host or os.getenv("API_HOST", DEFAULT_HOST),
        port=port or int(os.getenv("API_PORT", DEFAULT_PORT)),
        log_config=None,  # keep the bot's logging setup (utils/logs.py) instead of uvicorn's own
        lifespan="off",  # the bot owns startup and shutdown (database, emojis); the API only borrows them
    )
    server = uvicorn.Server(config)
    if not own_signals:
        server.install_signal_handlers = lambda: None  # the bot handles Ctrl+C; uvicorn must not steal the signal
    return server


def start(server: uvicorn.Server) -> asyncio.Task:
    """Serve in the background on the running loop. A crash is logged, never takes the bot down."""
    task = asyncio.create_task(server.serve(), name="api")

    def report(t: asyncio.Task) -> None:
        if not t.cancelled() and t.exception() is not None:
            log.error("The API stopped", exc_info=t.exception())

    task.add_done_callback(report)
    log.info("API serving on http://%s:%s", server.config.host, server.config.port)
    return task


async def stop(server: uvicorn.Server, task: asyncio.Task) -> None:
    server.should_exit = True
    try:
        await asyncio.wait_for(task, timeout=5)
    except (TimeoutError, asyncio.CancelledError):
        task.cancel()
    except Exception:  # noqa: BLE001 - shutting down; the done callback already logged it
        pass
