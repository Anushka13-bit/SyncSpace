"""Pub/Sub backends for distributing chat events across FastAPI instances."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from typing import Protocol

logger = logging.getLogger(__name__)

CHAT_CHANNEL_PREFIX = "syncspace:chat:"
PRESENCE_CHANNEL_PREFIX = "syncspace:presence:"
NOTIFICATION_CHANNEL_PREFIX = "syncspace:notifications:"
TASKS_CHANNEL_PREFIX = "syncspace:tasks:"
BUS_PATTERNS = (
    f"{CHAT_CHANNEL_PREFIX}*",
    f"{PRESENCE_CHANNEL_PREFIX}*",
    f"{NOTIFICATION_CHANNEL_PREFIX}*",
    f"{TASKS_CHANNEL_PREFIX}*",
)


def chat_channel(workspace_id: str) -> str:
    """Return the Redis channel name for a workspace chat room."""
    return f"{CHAT_CHANNEL_PREFIX}{workspace_id}"


def presence_channel(workspace_id: str) -> str:
    """Return the Redis channel name for workspace presence events."""
    return f"{PRESENCE_CHANNEL_PREFIX}{workspace_id}"


def notification_channel(user_id: str) -> str:
    """Return the Redis channel name for a user's real-time notifications."""
    return f"{NOTIFICATION_CHANNEL_PREFIX}{user_id}"


def workspace_id_from_channel(channel: str) -> str | None:
    """Extract a workspace id from a chat channel name."""
    if not channel.startswith(CHAT_CHANNEL_PREFIX):
        return None
    return channel[len(CHAT_CHANNEL_PREFIX) :]


def workspace_id_from_presence_channel(channel: str) -> str | None:
    """Extract a workspace id from a presence channel name."""
    if not channel.startswith(PRESENCE_CHANNEL_PREFIX):
        return None
    return channel[len(PRESENCE_CHANNEL_PREFIX) :]


def user_id_from_notification_channel(channel: str) -> str | None:
    """Extract a recipient user id from a notification channel name."""
    if not channel.startswith(NOTIFICATION_CHANNEL_PREFIX):
        return None
    return channel[len(NOTIFICATION_CHANNEL_PREFIX) :]


def task_channel(workspace_id: str) -> str:
    """Return the Redis channel name for workspace task updates."""
    return f"{TASKS_CHANNEL_PREFIX}{workspace_id}"


def workspace_id_from_task_channel(channel: str) -> str | None:
    """Extract a workspace id from a task channel name."""
    if not channel.startswith(TASKS_CHANNEL_PREFIX):
        return None
    return channel[len(TASKS_CHANNEL_PREFIX) :]


class PubSubBus(Protocol):
    """Minimal publish/subscribe contract used by ChatHub."""

    async def connect(self) -> None: ...
    async def close(self) -> None: ...
    async def publish(self, channel: str, message: str) -> None: ...
    def listen(self, ready: asyncio.Event | None = None) -> AsyncIterator[tuple[str, str]]: ...


class InProcessBus:
    """In-memory fan-out bus used in tests and when Redis is unavailable.

    Multiple ChatHub instances can share one InProcessBus to simulate
    several FastAPI processes receiving the same published payload.
    """

    def __init__(self) -> None:
        self._subscribers: list[asyncio.Queue[tuple[str, str]]] = []
        self._closed = False

    async def connect(self) -> None:
        self._closed = False

    async def close(self) -> None:
        self._closed = True
        for queue in self._subscribers:
            await queue.put(("", ""))

    def subscribe(self) -> asyncio.Queue[tuple[str, str]]:
        queue: asyncio.Queue[tuple[str, str]] = asyncio.Queue()
        self._subscribers.append(queue)
        return queue

    async def publish(self, channel: str, message: str) -> None:
        if self._closed:
            return
        for queue in list(self._subscribers):
            await queue.put((channel, message))

    def listen(self, ready: asyncio.Event | None = None) -> AsyncIterator[tuple[str, str]]:
        queue = self.subscribe()
        if ready is not None:
            ready.set()

        async def iterator() -> AsyncIterator[tuple[str, str]]:
            try:
                while not self._closed:
                    channel, payload = await queue.get()
                    if not channel and not payload:
                        break
                    yield channel, payload
            finally:
                if queue in self._subscribers:
                    self._subscribers.remove(queue)

        return iterator()


class RedisBus:
    """Redis Pub/Sub implementation for multi-instance chat fan-out."""

    def __init__(self, redis_url: str) -> None:
        self._redis_url = redis_url
        self._redis = None
        self._pubsub = None

    async def connect(self) -> None:
        from redis.asyncio import Redis

        self._redis = Redis.from_url(self._redis_url, decode_responses=True)
        assert self._redis is not None
        await self._redis.ping()
        logger.info("Connected to Redis Pub/Sub for chat and presence.")

    async def close(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    async def publish(self, channel: str, message: str) -> None:
        if self._redis is None:
            raise RuntimeError("Redis bus is not connected.")
        await self._redis.publish(channel, message)

    async def listen(self, ready: asyncio.Event | None = None) -> AsyncIterator[tuple[str, str]]:
        """Each listener gets its own Pub/Sub connection so chat and presence can share a bus."""
        if self._redis is None:
            raise RuntimeError("Redis bus is not connected.")
        pubsub = self._redis.pubsub()
        await pubsub.psubscribe(*BUS_PATTERNS)
        if ready is not None:
            ready.set()
        try:
            async for raw in pubsub.listen():
                if raw.get("type") != "pmessage":
                    continue
                channel = raw.get("channel")
                data = raw.get("data")
                if isinstance(channel, bytes):
                    channel = channel.decode()
                if isinstance(data, bytes):
                    data = data.decode()
                if not channel or data is None:
                    continue
                yield str(channel), str(data)
        finally:
            try:
                await pubsub.punsubscribe(*BUS_PATTERNS)
            finally:
                await pubsub.aclose()


async def create_bus(redis_url: str) -> InProcessBus | RedisBus:
    """Connect to Redis when possible; otherwise use an in-process bus."""
    if redis_url.strip():
        bus = RedisBus(redis_url)
        try:
            await bus.connect()
            return bus
        except Exception:
            logger.warning(
                "Redis is unavailable at %s; workspace chat will stay local to this process.",
                redis_url,
                exc_info=True,
            )
            try:
                await bus.close()
            except Exception:
                logger.debug("Failed to close unused Redis bus.", exc_info=True)

    local = InProcessBus()
    await local.connect()
    return local
