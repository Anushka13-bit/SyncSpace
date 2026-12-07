"""FastAPI dependency providers for repository and domain services."""

from typing import Annotated

from fastapi import Depends, Request
from fastapi.requests import HTTPConnection
from supabase import Client

from app.core.supabase import get_supabase_admin
from app.services.notification_hub import NotificationHub
from app.services.notification_service import NotificationService
from app.services.repository import DataRepository, SupabaseRepository


def get_repository(
    supabase: Annotated[Client, Depends(get_supabase_admin)],
) -> DataRepository:
    """Return a DataRepository backed by the server-side Supabase client."""
    return SupabaseRepository(supabase)


def get_notification_hub(conn: HTTPConnection) -> NotificationHub | None:
    """Return the application-wide NotificationHub if lifespan initialized it."""
    return getattr(conn.app.state, "notification_hub", None)


def get_notification_service(
    repo: Annotated[DataRepository, Depends(get_repository)],
    hub: Annotated[NotificationHub | None, Depends(get_notification_hub)],
) -> NotificationService:
    """Return NotificationService wired to PostgreSQL repository and Redis Pub/Sub hub."""
    return NotificationService(repo, hub)
