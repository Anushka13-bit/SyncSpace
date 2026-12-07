"""Pydantic schemas for persistent and real-time user notifications."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

NotificationType = Literal[
    "workspace_invitation",
    "task_assigned",
    "workspace_message",
    "workspace_activity",
]


class NotificationResponse(BaseModel):
    """A persisted notification delivered to a specific user."""

    id: UUID
    recipient_id: UUID
    workspace_id: UUID | None = None
    actor_id: UUID | None = None
    actor_username: str | None = None
    type: NotificationType
    title: str
    body: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)
    is_read: bool = False
    read_at: datetime | None = None
    created_at: datetime


class NotificationListResponse(BaseModel):
    """Paginated notification list paired with current unread count."""

    items: list[NotificationResponse]
    unread_count: int
