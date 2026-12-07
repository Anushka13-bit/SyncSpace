"""REST and WebSocket endpoints for workspace tasks, activity history, and live sync."""

from __future__ import annotations

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, WebSocket, WebSocketDisconnect, status
from fastapi.requests import HTTPConnection

from app.api.deps import get_notification_service, get_repository
from app.api.ws_chat import get_ws_user
from app.core.supabase import AuthenticatedUser, get_current_user
from app.schemas.task import (
    TaskActivityResponse,
    TaskCreateRequest,
    TaskResponse,
    TaskUpdateRequest,
)
from app.services.notification_service import NotificationService
from app.services.repository import DataRepository
from app.services.task_hub import TaskHub
from app.services.task_service import TaskService
from app.services.workspace_service import WorkspaceService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["tasks"])


def get_task_service(
    repo: Annotated[DataRepository, Depends(get_repository)],
    notifications: Annotated[NotificationService, Depends(get_notification_service)],
) -> TaskService:
    return TaskService(repo, notifications)


def get_task_hub(conn: HTTPConnection) -> TaskHub | None:
    return getattr(conn.app.state, "task_hub", None)


@router.get("/api/workspaces/{workspace_id}/tasks", response_model=list[TaskResponse])
def list_workspace_tasks(
    workspace_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[TaskService, Depends(get_task_service)],
) -> list[TaskResponse]:
    """List tasks inside a workspace."""
    return service.list_tasks(str(workspace_id), current_user)


@router.post(
    "/api/workspaces/{workspace_id}/tasks",
    response_model=TaskResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_workspace_task(
    workspace_id: UUID,
    payload: TaskCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[TaskService, Depends(get_task_service)],
    hub: Annotated[TaskHub | None, Depends(get_task_hub)],
) -> TaskResponse:
    """Create a task, notify assignee, and broadcast to workspace members."""
    task = await service.create_task(str(workspace_id), current_user, payload)
    if hub is not None:
        await hub.publish(
            str(workspace_id),
            {"type": "task.created", "task": task.model_dump(mode="json")},
        )
    return task


@router.patch("/api/workspaces/{workspace_id}/tasks/{task_id}", response_model=TaskResponse)
async def update_workspace_task(
    workspace_id: UUID,
    task_id: UUID,
    payload: TaskUpdateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[TaskService, Depends(get_task_service)],
    hub: Annotated[TaskHub | None, Depends(get_task_hub)],
) -> TaskResponse:
    """Update/move/assign a task and broadcast the change to workspace members."""
    task = await service.update_task(str(workspace_id), str(task_id), current_user, payload)
    if hub is not None:
        await hub.publish(
            str(workspace_id),
            {"type": "task.updated", "task": task.model_dump(mode="json")},
        )
    return task


@router.delete(
    "/api/workspaces/{workspace_id}/tasks/{task_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_workspace_task(
    workspace_id: UUID,
    task_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[TaskService, Depends(get_task_service)],
    hub: Annotated[TaskHub | None, Depends(get_task_hub)],
) -> Response:
    """Delete a workspace task and broadcast deletion to workspace members."""
    service.delete_task(str(workspace_id), str(task_id), current_user)
    if hub is not None:
        await hub.publish(
            str(workspace_id),
            {"type": "task.deleted", "task_id": str(task_id)},
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/api/workspaces/{workspace_id}/tasks/{task_id}/activities",
    response_model=list[TaskActivityResponse],
)
def list_task_activities(
    workspace_id: UUID,
    task_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[TaskService, Depends(get_task_service)],
) -> list[TaskActivityResponse]:
    """Fetch audit activity history for a task."""
    return service.list_activities(str(workspace_id), str(task_id), current_user)


@router.websocket("/ws/workspaces/{workspace_id}/tasks")
async def workspace_tasks_socket(
    websocket: WebSocket,
    workspace_id: UUID,
    user: Annotated[AuthenticatedUser, Depends(get_ws_user)],
    repo: Annotated[DataRepository, Depends(get_repository)],
    hub: Annotated[TaskHub | None, Depends(get_task_hub)],
) -> None:
    """Authenticated WebSocket streaming real-time Kanban task updates."""
    workspace_key = str(workspace_id)
    await websocket.accept()

    try:
        WorkspaceService(repo)._require_member(workspace_key, user.id)
    except Exception as exc:
        detail = getattr(exc, "detail", "You are not a member of this workspace.")
        await websocket.send_json({"type": "error", "detail": str(detail)})
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    if hub is not None:
        await hub.register(workspace_key, websocket)

    await websocket.send_json({"type": "tasks.ready", "workspace_id": workspace_key})

    try:
        while True:
            data = await websocket.receive_json()
            if isinstance(data, dict) and data.get("type") == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        logger.debug("Task socket disconnected for workspace %s", workspace_key)
    finally:
        if hub is not None:
            await hub.unregister(workspace_key, websocket)
