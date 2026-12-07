"""Domain service for persistent notifications and real-time delivery."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import HTTPException, status

from app.core.supabase import AuthenticatedUser
from app.schemas.notification import (
    NotificationListResponse,
    NotificationResponse,
    NotificationType,
)
from app.services.notification_hub import NotificationHub
from app.services.repository import DataRepository

logger = logging.getLogger(__name__)


class NotificationService:
    """Persists notifications in PostgreSQL and pushes them over NotificationHub."""

    def __init__(
        self, repo: DataRepository, hub: NotificationHub | None = None
    ) -> None:
        self._repo = repo
        self._hub = hub

    def list_notifications(
        self,
        user: AuthenticatedUser,
        *,
        unread_only: bool = False,
        limit: int = 50,
    ) -> NotificationListResponse:
        clamped = max(1, min(limit, 100))
        rows = self._repo.list_notifications(
            user.id, unread_only=unread_only, limit=clamped
        )
        unread_count = self._repo.count_unread_notifications(user.id)
        return NotificationListResponse(
            items=[NotificationResponse(**row) for row in rows],
            unread_count=unread_count,
        )

    def mark_as_read(
        self, notification_id: str, user: AuthenticatedUser
    ) -> NotificationResponse:
        existing = self._repo.get_notification(notification_id)
        if existing is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Notification not found.",
            )
        if str(existing["recipient_id"]) != user.id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You cannot modify another user's notification.",
            )
        updated = self._repo.mark_notification_read(notification_id)
        return NotificationResponse(**updated)

    def mark_all_as_read(self, user: AuthenticatedUser) -> NotificationListResponse:
        self._repo.mark_all_notifications_read(user.id)
        return self.list_notifications(user, limit=50)

    async def notify_user(
        self,
        *,
        recipient_id: str,
        notification_type: NotificationType,
        title: str,
        body: str = "",
        workspace_id: str | None = None,
        actor_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> NotificationResponse | None:
        """Persist a notification and publish it over Redis Pub/Sub."""
        if actor_id and recipient_id == actor_id:
            return None

        created = self._repo.create_notification(
            recipient_id=recipient_id,
            workspace_id=workspace_id,
            actor_id=actor_id,
            notification_type=notification_type,
            title=title,
            body=body,
            metadata=metadata or {},
        )
        notification = NotificationResponse(**created)

        if self._hub is not None:
            try:
                await self._hub.publish_to_user(
                    recipient_id,
                    {
                        "type": "notification.new",
                        "notification": notification.model_dump(mode="json"),
                    },
                )
            except Exception:
                logger.warning(
                    "Failed to publish real-time notification %s; persisted for catch-up.",
                    notification.id,
                    exc_info=True,
                )

        return notification

    async def notify_workspace_members(
        self,
        *,
        workspace_id: str,
        actor_id: str,
        notification_type: NotificationType,
        title: str,
        body: str = "",
        metadata: dict[str, Any] | None = None,
    ) -> list[NotificationResponse]:
        """Persist and push a notification to every workspace member except the actor."""
        members = self._repo.list_members(workspace_id)
        results: list[NotificationResponse] = []
        for member in members:
            recipient_id = str(member["user_id"])
            if recipient_id == actor_id:
                continue
            item = await self.notify_user(
                recipient_id=recipient_id,
                notification_type=notification_type,
                title=title,
                body=body,
                workspace_id=workspace_id,
                actor_id=actor_id,
                metadata=metadata,
            )
            if item is not None:
                results.append(item)
        return results

    async def notify_invitation_by_email(
        self,
        *,
        invitee_email: str,
        workspace_id: str,
        workspace_name: str,
        actor_id: str,
        actor_username: str,
        invitation_id: str,
        role: str,
    ) -> NotificationResponse | None:
        """Notify a registered user when they receive a workspace invitation."""
        recipient_id = self._repo.find_user_id_by_email(invitee_email)
        if not recipient_id:
            return None
        return await self.notify_user(
            recipient_id=recipient_id,
            notification_type="workspace_invitation",
            title=f"Invited to {workspace_name}",
            body=f"{actor_username} invited you to join {workspace_name} as {role}.",
            workspace_id=workspace_id,
            actor_id=actor_id,
            metadata={
                "invitation_id": invitation_id,
                "workspace_id": workspace_id,
                "role": role,
                "path": "/workspaces",
            },
        )
