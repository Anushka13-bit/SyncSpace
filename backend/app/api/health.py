"""Health, readiness, and lightweight monitoring endpoints."""

import time
from typing import Any

from fastapi import APIRouter, Request

from app.core.config import get_settings
from app.core.pubsub import RedisBus

router = APIRouter(tags=["health"])
_STARTED_AT = time.monotonic()


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Liveness check for container orchestration and load balancers."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": "syncspace-backend",
        "environment": settings.app_env,
    }


@router.get("/health/ready")
async def readiness_check(request: Request) -> dict[str, Any]:
    """Readiness check reporting Redis Pub/Sub bus status."""
    bus = getattr(request.app.state, "chat_bus", None)
    redis_status = "disconnected"
    if isinstance(bus, RedisBus) and bus._redis is not None:
        try:
            await bus._redis.ping()
            redis_status = "connected"
        except Exception:
            redis_status = "error"
    elif bus is not None:
        redis_status = "in_process_fallback"

    return {
        "status": "ready",
        "service": "syncspace-backend",
        "redis": redis_status,
    }


@router.get("/metrics")
async def service_metrics(request: Request) -> dict[str, Any]:
    """Lightweight operational metrics for monitoring."""
    chat_hub = getattr(request.app.state, "chat_hub", None)
    notif_hub = getattr(request.app.state, "notification_hub", None)
    presence_hub = getattr(request.app.state, "presence_hub", None)

    return {
        "service": "syncspace-backend",
        "uptime_seconds": round(time.monotonic() - _STARTED_AT, 2),
        "active_chat_rooms": len(getattr(chat_hub, "_rooms", {})),
        "active_notification_users": len(getattr(notif_hub, "_users", {})),
        "active_presence_rooms": len(getattr(presence_hub, "_rooms", {})),
    }
