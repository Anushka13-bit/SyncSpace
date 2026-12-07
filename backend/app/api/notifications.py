"""REST and WebSocket endpoints for persistent and real-time notifications."""

from __future__ import annotations

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

from app.api.deps import get_notification_hub, get_notification_service
from app.api.ws_chat import get_ws_user
from app.core.supabase import AuthenticatedUser, get_current_user
from app.schemas.notification import NotificationListResponse, NotificationResponse
from app.services.notification_hub import NotificationHub
from app.services.notification_service import NotificationService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["notifications"])


@router.get("/api/notifications", response_model=NotificationListResponse)
def list_notifications(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[NotificationService, Depends(get_notification_service)],
    unread_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> NotificationListResponse:
    """Fetch persisted notifications and current unread count for the authenticated user."""
    return service.list_notifications(
        current_user, unread_only=unread_only, limit=limit
    )


@router.patch(
    "/api/notifications/{notification_id}/read",
    response_model=NotificationResponse,
)
def mark_notification_read(
    notification_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[NotificationService, Depends(get_notification_service)],
) -> NotificationResponse:
    """Mark a single notification as read."""
    return service.mark_as_read(str(notification_id), current_user)


@router.post("/api/notifications/read-all", response_model=NotificationListResponse)
def mark_all_notifications_read(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[NotificationService, Depends(get_notification_service)],
) -> NotificationListResponse:
    """Mark all unread notifications for the authenticated user as read."""
    return service.mark_all_as_read(current_user)


@router.websocket("/ws/notifications")
async def notifications_socket(
    websocket: WebSocket,
    user: Annotated[AuthenticatedUser, Depends(get_ws_user)],
    service: Annotated[NotificationService, Depends(get_notification_service)],
    hub: Annotated[NotificationHub | None, Depends(get_notification_hub)],
) -> None:
    """Authenticated user notification stream.

    On connect, delivers any pending unread notifications created while the user
    was offline, then streams real-time `notification.new` events from Redis Pub/Sub.
    """
    await websocket.accept()
    if hub is not None:
        await hub.register(user.id, websocket)

    pending = service.list_notifications(user, unread_only=True, limit=50)
    await websocket.send_json(
        {
            "type": "notifications.ready",
            "unread_count": pending.unread_count,
            "items": [item.model_dump(mode="json") for item in pending.items],
        }
    )

    try:
        while True:
            data = await websocket.receive_json()
            if isinstance(data, dict) and data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        logger.debug("Notification socket disconnected for user %s", user.id)
    finally:
        if hub is not None:
            await hub.unregister(user.id, websocket)
