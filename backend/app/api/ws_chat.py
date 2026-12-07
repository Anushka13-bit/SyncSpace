"""Authenticated WebSocket endpoint for workspace-specific chat rooms."""

from __future__ import annotations

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, WebSocketException, status
from pydantic import ValidationError

from app.api.deps import get_notification_service, get_repository
from app.core.supabase import AuthenticatedUser, get_supabase_admin, verify_supabase_token
from app.schemas.chat import ChatMessageCreateRequest, ChatWsSendRequest
from app.services.chat_hub import ChatHub
from app.services.chat_service import ChatService
from app.services.notification_service import NotificationService
from app.services.repository import DataRepository
from supabase import Client

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat-ws"])


async def get_ws_user(
    websocket: WebSocket,
    supabase: Annotated[Client, Depends(get_supabase_admin)],
) -> AuthenticatedUser:
    """Authenticate a WebSocket using `?token=` or `Authorization: Bearer <token>`."""
    token = websocket.query_params.get("token")
    if not token:
        auth_header = websocket.headers.get("authorization", "")
        if auth_header.lower().startswith("bearer "):
            token = auth_header[7:].strip()
    if not token:
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Missing authentication token.",
        )
    try:
        return verify_supabase_token(token, supabase)
    except Exception as exc:
        logger.debug("WebSocket authentication failed: %s", exc)
        raise WebSocketException(
            code=status.WS_1008_POLICY_VIOLATION,
            reason="Invalid or expired authentication token.",
        ) from exc


def get_chat_service(
    repo: Annotated[DataRepository, Depends(get_repository)],
) -> ChatService:
    return ChatService(repo)


@router.websocket("/ws/workspaces/{workspace_id}/chat")
async def workspace_chat_socket(
    websocket: WebSocket,
    workspace_id: UUID,
    user: Annotated[AuthenticatedUser, Depends(get_ws_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
    notifications: Annotated[NotificationService, Depends(get_notification_service)],
) -> None:
    """Workspace chat WebSocket.

    Handshake:
    1. Client opens `/ws/workspaces/{id}/chat?token=<jwt>&after_id=<optional>`.
    2. Server authenticates the JWT and verifies workspace membership.
    3. Connection is registered on this process and catch-up history is sent.
    4. Client frames `chat.send` are persisted then published to Redis.
    5. Disconnect unregisters the socket; the client may reconnect later.
    """
    hub: ChatHub = websocket.app.state.chat_hub
    workspace_key = str(workspace_id)

    await websocket.accept()

    try:
        after_raw = websocket.query_params.get("after_id")
        after_id = UUID(after_raw) if after_raw else None
        missed = service.catch_up(workspace_key, user, after_id)
    except Exception as exc:
        detail = getattr(exc, "detail", None)
        status_code = getattr(exc, "status_code", None)
        if status_code == 403:
            await websocket.send_json({"type": "error", "detail": "You are not a member of this workspace."})
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        if status_code == 404:
            await websocket.send_json({"type": "error", "detail": "Workspace not found."})
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return
        logger.debug("Workspace chat handshake failed: %s", detail or exc)
        await websocket.send_json({"type": "error", "detail": "Unable to join workspace chat."})
        await websocket.close(code=status.WS_1011_INTERNAL_ERROR)
        return

    await hub.register(workspace_key, websocket)
    await websocket.send_json(
        {
            "type": "chat.ready",
            "messages": [item.model_dump(mode="json") for item in missed],
        }
    )

    try:
        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict):
                await websocket.send_json({"type": "error", "detail": "Invalid chat frame."})
                continue

            frame_type = data.get("type")
            if frame_type == "ping":
                await websocket.send_json({"type": "pong"})
                continue
            if frame_type != "chat.send":
                await websocket.send_json({"type": "error", "detail": "Unsupported chat frame type."})
                continue

            try:
                incoming = ChatWsSendRequest.model_validate(data)
            except ValidationError as exc:
                await websocket.send_json(
                    {"type": "error", "detail": exc.errors()[0].get("msg", "Invalid message.")}
                )
                continue

            try:
                message, is_new = service.send_message_with_status(
                    workspace_key,
                    user,
                    ChatMessageCreateRequest(
                        content=incoming.content,
                        client_message_id=incoming.client_message_id,
                    ),
                )
            except Exception as exc:
                status_code = getattr(exc, "status_code", None)
                detail = getattr(exc, "detail", "Unable to send message.")
                await websocket.send_json({"type": "error", "detail": str(detail)})
                if status_code in (403, 404):
                    await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
                    return
                continue

            if is_new:
                envelope = {"type": "chat.message", "message": message.model_dump(mode="json")}
                await hub.publish(workspace_key, envelope)
                await notifications.notify_workspace_members(
                    workspace_id=workspace_key,
                    actor_id=user.id,
                    notification_type="workspace_message",
                    title=f"New message from {message.sender_name}",
                    body=message.content[:140],
                    metadata={
                        "message_id": str(message.id),
                        "workspace_id": workspace_key,
                        "path": f"/workspaces/{workspace_key}",
                    },
                )
            await websocket.send_json(
                {"type": "chat.ack", "message": message.model_dump(mode="json")}
            )
    except WebSocketDisconnect:
        logger.debug("Chat socket disconnected for workspace %s", workspace_key)
    finally:
        await hub.unregister(workspace_key, websocket)
