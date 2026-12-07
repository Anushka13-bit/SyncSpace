"""Distributed workspace presence state backed by Redis (with in-memory fallback)."""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, Protocol
from uuid import uuid4

from app.schemas.presence import PresenceMemberView, PresenceSessionView

logger = logging.getLogger(__name__)

PRESENCE_HASH_PREFIX = "syncspace:presence:sessions:"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _parse_dt(value: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed


class PresenceStore(Protocol):
    """Storage contract for active workspace presence sessions."""

    async def upsert_session(
        self, workspace_id: str, session: dict[str, Any], ttl_seconds: int
    ) -> None: ...
    async def remove_session(self, workspace_id: str, session_id: str) -> None: ...
    async def list_sessions(
        self, workspace_id: str, ttl_seconds: int
    ) -> list[dict[str, Any]]: ...


class InMemoryPresenceStore:
    """Process-local fallback when Redis is unavailable."""

    def __init__(self) -> None:
        self._rooms: dict[str, dict[str, dict[str, Any]]] = {}

    async def upsert_session(
        self, workspace_id: str, session: dict[str, Any], ttl_seconds: int
    ) -> None:
        self._rooms.setdefault(workspace_id, {})[session["session_id"]] = dict(session)

    async def remove_session(self, workspace_id: str, session_id: str) -> None:
        room = self._rooms.get(workspace_id)
        if not room:
            return
        room.pop(session_id, None)
        if not room:
            self._rooms.pop(workspace_id, None)

    async def list_sessions(
        self, workspace_id: str, ttl_seconds: int
    ) -> list[dict[str, Any]]:
        room = self._rooms.get(workspace_id, {})
        cutoff = _now() - timedelta(seconds=ttl_seconds)
        alive: list[dict[str, Any]] = []
        expired: list[str] = []
        for sid, row in room.items():
            if _parse_dt(row["last_seen_at"]) >= cutoff:
                alive.append(dict(row))
            else:
                expired.append(sid)
        for sid in expired:
            room.pop(sid, None)
        return alive


class RedisPresenceStore:
    """Shared Redis hash store so all FastAPI instances observe the same online users."""

    def __init__(self, redis_url: str) -> None:
        self._redis_url = redis_url
        self._redis = None

    async def connect(self) -> None:
        from redis.asyncio import Redis

        self._redis = Redis.from_url(self._redis_url, decode_responses=True)
        await self._redis.ping()

    async def close(self) -> None:
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    def _key(self, workspace_id: str) -> str:
        return f"{PRESENCE_HASH_PREFIX}{workspace_id}"

    async def upsert_session(
        self, workspace_id: str, session: dict[str, Any], ttl_seconds: int
    ) -> None:
        if self._redis is None:
            return
        key = self._key(workspace_id)
        await self._redis.hset(key, session["session_id"], json.dumps(session))
        await self._redis.expire(key, max(ttl_seconds * 2, 60))

    async def remove_session(self, workspace_id: str, session_id: str) -> None:
        if self._redis is None:
            return
        await self._redis.hdel(self._key(workspace_id), session_id)

    async def list_sessions(
        self, workspace_id: str, ttl_seconds: int
    ) -> list[dict[str, Any]]:
        if self._redis is None:
            return []
        key = self._key(workspace_id)
        raw_map = await self._redis.hgetall(key)
        cutoff = _now() - timedelta(seconds=ttl_seconds)
        alive: list[dict[str, Any]] = []
        expired: list[str] = []
        for sid, raw in raw_map.items():
            try:
                row = json.loads(raw)
                if _parse_dt(row["last_seen_at"]) >= cutoff:
                    alive.append(row)
                else:
                    expired.append(sid)
            except Exception:
                expired.append(sid)
        if expired:
            await self._redis.hdel(key, *expired)
        return alive


async def create_presence_store(redis_url: str) -> InMemoryPresenceStore | RedisPresenceStore:
    """Create a Redis presence store when reachable, falling back to in-memory."""
    if redis_url.strip():
        store = RedisPresenceStore(redis_url)
        try:
            await store.connect()
            return store
        except Exception:
            logger.warning("Redis unavailable for presence store; using in-memory fallback.")
            await store.close()
    return InMemoryPresenceStore()


class PresenceService:
    """Manages active sessions per workspace and aggregates member presence."""

    def __init__(self, store: PresenceStore, ttl_seconds: int = 45) -> None:
        self._store = store
        self._ttl_seconds = ttl_seconds

    async def join(
        self,
        *,
        workspace_id: str,
        user_id: str,
        username: str,
        avatar_url: str | None = None,
        document_id: str | None = None,
        document_title: str | None = None,
        session_id: str | None = None,
    ) -> tuple[str, list[PresenceMemberView]]:
        sid = session_id or str(uuid4())
        now_iso = _now().isoformat()
        await self._store.upsert_session(
            workspace_id,
            {
                "session_id": sid,
                "user_id": user_id,
                "username": username,
                "avatar_url": avatar_url,
                "document_id": document_id,
                "document_title": document_title,
                "connected_at": now_iso,
                "last_seen_at": now_iso,
            },
            self._ttl_seconds,
        )
        return sid, await self.snapshot(workspace_id)

    async def heartbeat(
        self,
        *,
        workspace_id: str,
        session_id: str,
        user_id: str,
        username: str,
        avatar_url: str | None = None,
        document_id: str | None = None,
        document_title: str | None = None,
        connected_at: str | None = None,
    ) -> list[PresenceMemberView]:
        now_iso = _now().isoformat()
        await self._store.upsert_session(
            workspace_id,
            {
                "session_id": session_id,
                "user_id": user_id,
                "username": username,
                "avatar_url": avatar_url,
                "document_id": document_id,
                "document_title": document_title,
                "connected_at": connected_at or now_iso,
                "last_seen_at": now_iso,
            },
            self._ttl_seconds,
        )
        return await self.snapshot(workspace_id)

    async def leave(self, workspace_id: str, session_id: str) -> list[PresenceMemberView]:
        await self._store.remove_session(workspace_id, session_id)
        return await self.snapshot(workspace_id)

    async def snapshot(self, workspace_id: str) -> list[PresenceMemberView]:
        raw_sessions = await self._store.list_sessions(workspace_id, self._ttl_seconds)
        by_user: dict[str, list[PresenceSessionView]] = {}
        for row in raw_sessions:
            session = PresenceSessionView(**row)
            by_user.setdefault(str(session.user_id), []).append(session)

        members: list[PresenceMemberView] = []
        for uid, sessions in by_user.items():
            sessions.sort(key=lambda s: s.last_seen_at, reverse=True)
            latest = sessions[0]
            members.append(
                PresenceMemberView(
                    user_id=latest.user_id,
                    username=latest.username,
                    avatar_url=latest.avatar_url,
                    session_count=len(sessions),
                    sessions=sessions,
                    document_id=latest.document_id,
                    document_title=latest.document_title,
                    last_seen_at=latest.last_seen_at,
                )
            )
        members.sort(key=lambda m: m.username.lower())
        return members
