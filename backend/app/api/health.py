"""Health-check router for service readiness monitoring."""

from fastapi import APIRouter

from app.core.config import get_settings

router = APIRouter(tags=["health"])


@router.get("/health")
async def health_check() -> dict[str, str]:
    """Return basic service health metadata."""
    settings = get_settings()
    return {
        "status": "ok",
        "service": "syncspace-backend",
        "environment": settings.app_env,
    }
