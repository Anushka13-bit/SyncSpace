"""Per-process WebSocket registry plus pub/sub fan-out for workspace chat."""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import WebSocket
from starlette.websockets import WebSocketState

from app.core.pubsub import PubSubBus, chat_channel, workspace_id_from_channel

logger = logging.getLogger(__name__)


class ChatHub:
    """Tracks local WebSocket clients and relays messages via the pub/sub bus.

    Lifecycle:
    1. A client connects and, after auth + membership checks, is registered here.
    2. This process publishes chat events to Redis (or an in-process bus).
    3. Every FastAPI instance subscribed to the channel receives the event
       and forwards it to sockets connected to *that* instance.
    """

    def __init__(self, bus: PubSubBus) -> None:
        self._bus = bus
        self._rooms: dict[str, set[WebSocket]] = {}
        self._lock = asyncio.Lock()
        self._listener: asyncio.Task[None] | None = None

    async def start(self) -> None:
        if self._listener is None or self._listener.done():
            ready = asyncio.Event()
            self._listener = asyncio.create_task(
                self._run_listener(ready), name="chat-hub-listener"
            )
            await ready.wait()

    async def close(self) -> None:
        if self._listener is not None:
            self._listener.cancel()
            try:
                await self._listener
            except asyncio.CancelledError:
                pass
            self._listener = None
        async with self._lock:
            self._rooms.clear()

    async def register(self, workspace_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            self._rooms.setdefault(workspace_id, set()).add(websocket)

    async def unregister(self, workspace_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            sockets = self._rooms.get(workspace_id)
            if not sockets:
                return
            sockets.discard(websocket)
            if not sockets:
                self._rooms.pop(workspace_id, None)

    async def publish(self, workspace_id: str, payload: dict[str, Any]) -> None:
        """Publish to the bus so every backend instance can deliver the event."""
        encoded = json.dumps(payload, default=str)
        await self._bus.publish(chat_channel(workspace_id), encoded)

    async def broadcast_local(self, workspace_id: str, payload: dict[str, Any]) -> None:
        async with self._lock:
            sockets = list(self._rooms.get(workspace_id, set()))

        stale: list[WebSocket] = []
        for websocket in sockets:
            if websocket.client_state != WebSocketState.CONNECTED:
                stale.append(websocket)
                continue
            try:
                await websocket.send_json(payload)
            except Exception:
                logger.debug("Dropping failed chat socket for workspace %s", workspace_id, exc_info=True)
                stale.append(websocket)

        for websocket in stale:
            await self.unregister(workspace_id, websocket)

    async def _run_listener(self, ready: asyncio.Event) -> None:
        backoff = 0.5
        try:
            while True:
                try:
                    async for channel, raw in self._bus.listen(ready=ready):
                        backoff = 0.5
                        workspace_id = workspace_id_from_channel(channel)
                        if not workspace_id:
                            continue
                        try:
                            payload = json.loads(raw)
                        except json.JSONDecodeError:
                            logger.warning("Ignoring malformed chat payload on %s", channel)
                            continue
                        if not isinstance(payload, dict):
                            continue
                        await self.broadcast_local(workspace_id, payload)
                    break
                except asyncio.CancelledError:
                    raise
                except Exception:
                    logger.exception("Chat hub listener error; retrying in %.1fs.", backoff)
                    ready.set()
                    await asyncio.sleep(backoff)
                    backoff = min(backoff * 2, 10.0)
        finally:
            ready.set()
