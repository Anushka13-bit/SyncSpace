"""REST and WebSocket endpoints for distributed workspace presence."""

from __future__ import annotations

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from fastapi.requests import HTTPConnection
from pydantic import ValidationError

from app.api.deps import get_repository
from app.api.ws_chat import get_ws_user
from app.core.supabase import AuthenticatedUser, get_current_user
from app.schemas.presence import PresenceSetDocumentRequest, PresenceSnapshotResponse
from app.services.presence_hub import PresenceHub
from app.services.presence_service import PresenceService
from app.services.profile_service import ProfileService
from app.services.repository import DataRepository
from app.services.workspace_service import WorkspaceService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["presence"])


def get_presence_service(conn: HTTPConnection) -> PresenceService:
    return conn.app.state.presence_service


def get_presence_hub(conn: HTTPConnection) -> PresenceHub:
    return conn.app.state.presence_hub


@router.get(
    "/api/workspaces/{workspace_id}/presence",
    response_model=PresenceSnapshotResponse,
)
async def get_workspace_presence(
    workspace_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    repo: Annotated[DataRepository, Depends(get_repository)],
    presence: Annotated[PresenceService, Depends(get_presence_service)],
) -> PresenceSnapshotResponse:
    """Return currently online members in a workspace across all FastAPI instances."""
    WorkspaceService(repo)._require_member(str(workspace_id), current_user.id)
    members = await presence.snapshot(str(workspace_id))
    return PresenceSnapshotResponse(workspace_id=workspace_id, members=members)


@router.websocket("/ws/workspaces/{workspace_id}/presence")
async def workspace_presence_socket(
    websocket: WebSocket,
    workspace_id: UUID,
    user: Annotated[AuthenticatedUser, Depends(get_ws_user)],
    repo: Annotated[DataRepository, Depends(get_repository)],
    presence: Annotated[PresenceService, Depends(get_presence_service)],
    hub: Annotated[PresenceHub, Depends(get_presence_hub)],
) -> None:
    """Authenticated workspace presence WebSocket synchronized via Redis."""
    workspace_key = str(workspace_id)
    await websocket.accept()

    try:
        WorkspaceService(repo)._require_member(workspace_key, user.id)
        profile = ProfileService(repo).get_or_create_profile(user)
    except Exception as exc:
        detail = getattr(exc, "detail", "Unable to join workspace presence.")
        await websocket.send_json({"type": "error", "detail": str(detail)})
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    await hub.register(workspace_key, websocket)
    session_id, members = await presence.join(
        workspace_id=workspace_key,
        user_id=user.id,
        username=profile.username,
        avatar_url=profile.avatar_url,
    )
    serialized = [m.model_dump(mode="json") for m in members]
    await websocket.send_json(
        {
            "type": "presence.ready",
            "session_id": session_id,
            "workspace_id": workspace_key,
            "members": serialized,
        }
    )
    await hub.publish_snapshot(workspace_key, serialized)

    active_doc_id: str | None = None
    active_doc_title: str | None = None

    try:
        while True:
            data = await websocket.receive_json()
            if not isinstance(data, dict):
                continue
            msg_type = data.get("type")
            if msg_type == "ping":
                members = await presence.heartbeat(
                    workspace_id=workspace_key,
                    session_id=session_id,
                    user_id=user.id,
                    username=profile.username,
                    avatar_url=profile.avatar_url,
                    document_id=active_doc_id,
                    document_title=active_doc_title,
                )
                await websocket.send_json({"type": "pong"})
                continue
            if msg_type == "presence.set_document":
                try:
                    req = PresenceSetDocumentRequest.model_validate(data)
                except ValidationError:
                    continue
                active_doc_id = req.document_id
                active_doc_title = req.document_title
                members = await presence.heartbeat(
                    workspace_id=workspace_key,
                    session_id=session_id,
                    user_id=user.id,
                    username=profile.username,
                    avatar_url=profile.avatar_url,
                    document_id=active_doc_id,
                    document_title=active_doc_title,
                )
                await hub.publish_snapshot(
                    workspace_key, [m.model_dump(mode="json") for m in members]
                )
    except WebSocketDisconnect:
        logger.debug("Presence socket disconnected for workspace %s", workspace_key)
    finally:
        await hub.unregister(workspace_key, websocket)
        remaining = await presence.leave(workspace_key, session_id)
        await hub.publish_snapshot(
            workspace_key, [m.model_dump(mode="json") for m in remaining]
        )
