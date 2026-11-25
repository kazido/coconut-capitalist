"""The live feed: one websocket per open app, carrying chat, rare drops and who is online.

Messages are JSON objects with a `type`:
  from the client: {"type": "chat", "text": "..."}
  to the client:   {"type": "chat", "name", "text", "at"}, {"type": "drop", "name", "item", "level", "at"},
                   {"type": "presence", "online": [names]}, {"type": "history", "events": [...]} (sent once, on connect)
Everything lives in memory: a restart clears the chat, which is fine for a friends' game.
"""

import asyncio
import time
from collections import deque
from logging import getLogger

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from cococap.api.auth import player_for_token

log = getLogger("api.live")
router = APIRouter()

CHAT_MAX = 300  # characters in one chat line
HISTORY = 50  # events a newly opened app sees


class Hub:
    def __init__(self) -> None:
        self.clients: dict[WebSocket, str] = {}
        self.history: deque[dict] = deque(maxlen=HISTORY)

    def online(self) -> list[str]:
        return sorted(set(self.clients.values()))

    async def broadcast(self, event: dict, *, remember: bool = True) -> None:
        if remember:
            self.history.append(event)
        dead = []
        for ws in list(self.clients):
            try:
                await ws.send_json(event)
            except Exception:  # noqa: BLE001 - a closed socket; it is dropped below
                dead.append(ws)
        for ws in dead:
            self.clients.pop(ws, None)

    async def presence(self) -> None:
        await self.broadcast({"type": "presence", "online": self.online()}, remember=False)


hub = Hub()


async def announce_drops(name: str, items: list[dict]) -> None:
    """Tell everyone online about a player's rare finds (`items` are item views with `rare` > 0, see views.item_view)."""
    for item in items:
        if item.get("rare"):
            await hub.broadcast({"type": "drop", "name": name, "item": item, "level": item["rare"], "at": time.time()})


@router.websocket("/ws")
async def live(ws: WebSocket, token: str = "") -> None:
    player = await player_for_token(token) if token else None
    if player is None:
        await ws.close(code=4401)  # (the client sends you back to log in)
        return
    await ws.accept()
    hub.clients[ws] = player.username
    await ws.send_json({"type": "history", "events": list(hub.history)})
    await hub.presence()
    try:
        while True:
            message = await ws.receive_json()
            if not isinstance(message, dict) or message.get("type") != "chat":
                continue
            text = str(message.get("text", "")).strip()[:CHAT_MAX]
            if text:
                await hub.broadcast({"type": "chat", "name": player.username, "text": text, "at": time.time()})
    except (WebSocketDisconnect, asyncio.CancelledError):
        pass
    except Exception:  # noqa: BLE001 - a bad message must not crash the server
        log.exception("Live socket for %s failed", player.username)
    finally:
        hub.clients.pop(ws, None)
        await hub.presence()
