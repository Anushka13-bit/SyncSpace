"""API endpoints for workspace tasks and assignment notifications."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_notification_service, get_repository
from app.core.supabase import AuthenticatedUser, get_current_user
from app.schemas.task import TaskCreateRequest, TaskResponse, TaskUpdateRequest
from app.services.notification_service import NotificationService
from app.services.repository import DataRepository
from app.services.task_service import TaskService

router = APIRouter(prefix="/api/workspaces/{workspace_id}/tasks", tags=["tasks"])


def get_task_service(
    repo: Annotated[DataRepository, Depends(get_repository)],
    notifications: Annotated[NotificationService, Depends(get_notification_service)],
) -> TaskService:
    return TaskService(repo, notifications)


@router.get("", response_model=list[TaskResponse])
def list_workspace_tasks(
    workspace_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[TaskService, Depends(get_task_service)],
) -> list[TaskResponse]:
    """List tasks inside a workspace."""
    return service.list_tasks(str(workspace_id), current_user)


@router.post("", response_model=TaskResponse, status_code=status.HTTP_201_CREATED)
async def create_workspace_task(
    workspace_id: UUID,
    payload: TaskCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[TaskService, Depends(get_task_service)],
) -> TaskResponse:
    """Create a task and notify the assignee if assigned."""
    return await service.create_task(str(workspace_id), current_user, payload)


@router.patch("/{task_id}", response_model=TaskResponse)
async def update_workspace_task(
    workspace_id: UUID,
    task_id: UUID,
    payload: TaskUpdateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[TaskService, Depends(get_task_service)],
) -> TaskResponse:
    """Update a task and notify a newly assigned workspace member."""
    return await service.update_task(str(workspace_id), str(task_id), current_user, payload)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace_task(
    workspace_id: UUID,
    task_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[TaskService, Depends(get_task_service)],
) -> Response:
    """Delete a workspace task."""
    service.delete_task(str(workspace_id), str(task_id), current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
