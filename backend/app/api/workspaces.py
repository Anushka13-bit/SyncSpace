"""API endpoints for workspaces, roles, and membership management."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_notification_service, get_repository
from app.core.supabase import AuthenticatedUser, get_current_user
from app.schemas.workspace import (
    MemberRoleUpdateRequest,
    WorkspaceCreateRequest,
    WorkspaceMemberResponse,
    WorkspaceResponse,
    WorkspaceUpdateRequest,
)
from app.services.notification_service import NotificationService
from app.services.repository import DataRepository
from app.services.workspace_service import WorkspaceService

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


def get_workspace_service(
    repo: Annotated[DataRepository, Depends(get_repository)],
) -> WorkspaceService:
    return WorkspaceService(repo)


@router.get("", response_model=list[WorkspaceResponse])
def list_workspaces(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> list[WorkspaceResponse]:
    """List all workspaces the authenticated user belongs to."""
    return service.list_workspaces(current_user)


@router.post("", response_model=WorkspaceResponse, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> WorkspaceResponse:
    """Create a new workspace and assign the creator as owner."""
    return service.create_workspace(current_user, payload)


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
def get_workspace(
    workspace_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> WorkspaceResponse:
    """Fetch a single workspace if the user is a member."""
    return service.get_workspace(str(workspace_id), current_user)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
def rename_workspace(
    workspace_id: UUID,
    payload: WorkspaceUpdateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> WorkspaceResponse:
    """Rename a workspace (owner or admin only)."""
    return service.rename_workspace(str(workspace_id), current_user, payload)


@router.delete("/{workspace_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_workspace(
    workspace_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> Response:
    """Delete a workspace (owner only)."""
    service.delete_workspace(str(workspace_id), current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{workspace_id}/members", response_model=list[WorkspaceMemberResponse])
def list_workspace_members(
    workspace_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> list[WorkspaceMemberResponse]:
    """List all members of a workspace (members only)."""
    return service.list_members(str(workspace_id), current_user)


@router.patch("/{workspace_id}/members/{member_user_id}", response_model=WorkspaceMemberResponse)
async def update_member_role(
    workspace_id: UUID,
    member_user_id: UUID,
    payload: MemberRoleUpdateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
    notifications: Annotated[NotificationService, Depends(get_notification_service)],
) -> WorkspaceMemberResponse:
    """Change a member's role between admin and member (owner only)."""
    updated = service.update_member_role(
        str(workspace_id), current_user, str(member_user_id), payload.role
    )
    await notifications.notify_user(
        recipient_id=str(member_user_id),
        notification_type="workspace_activity",
        title="Workspace role updated",
        body=f"Your role was updated to {payload.role}.",
        workspace_id=str(workspace_id),
        actor_id=current_user.id,
        metadata={"workspace_id": str(workspace_id), "path": f"/workspaces/{workspace_id}"},
    )
    return updated


@router.delete("/{workspace_id}/members/{member_user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_workspace_member(
    workspace_id: UUID,
    member_user_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> Response:
    """Remove a member or leave a workspace."""
    service.remove_member(str(workspace_id), current_user, str(member_user_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
