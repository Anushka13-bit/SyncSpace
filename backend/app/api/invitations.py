"""API endpoints for workspace invitations."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, status

from app.api.deps import get_repository
from app.core.supabase import AuthenticatedUser, get_current_user
from app.schemas.workspace import InvitationCreateRequest, InvitationResponse
from app.services.repository import DataRepository
from app.services.workspace_service import WorkspaceService

router = APIRouter(tags=["invitations"])


def get_workspace_service(
    repo: Annotated[DataRepository, Depends(get_repository)],
) -> WorkspaceService:
    return WorkspaceService(repo)


@router.get("/api/invitations/me", response_model=list[InvitationResponse])
def list_my_invitations(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> list[InvitationResponse]:
    """List pending workspace invitations for the authenticated user's email."""
    return service.list_my_invitations(current_user)


@router.post("/api/invitations/{invitation_id}/accept", response_model=InvitationResponse)
def accept_invitation(
    invitation_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> InvitationResponse:
    """Accept a pending invitation and join the workspace."""
    return service.accept_invitation(str(invitation_id), current_user)


@router.post("/api/invitations/{invitation_id}/decline", response_model=InvitationResponse)
def decline_invitation(
    invitation_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> InvitationResponse:
    """Decline a pending invitation."""
    return service.decline_invitation(str(invitation_id), current_user)


@router.get("/api/workspaces/{workspace_id}/invitations", response_model=list[InvitationResponse])
def list_workspace_invitations(
    workspace_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> list[InvitationResponse]:
    """List invitations for a workspace (owner or admin only)."""
    return service.list_workspace_invitations(str(workspace_id), current_user)


@router.post(
    "/api/workspaces/{workspace_id}/invitations",
    response_model=InvitationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_workspace_invitation(
    workspace_id: UUID,
    payload: InvitationCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> InvitationResponse:
    """Invite a user by email to join a workspace with an assigned role."""
    return service.create_invitation(str(workspace_id), current_user, payload)


@router.delete(
    "/api/workspaces/{workspace_id}/invitations/{invitation_id}",
    response_model=InvitationResponse,
)
def revoke_workspace_invitation(
    workspace_id: UUID,
    invitation_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[WorkspaceService, Depends(get_workspace_service)],
) -> InvitationResponse:
    """Revoke a pending workspace invitation (owner or admin only)."""
    return service.revoke_invitation(str(workspace_id), str(invitation_id), current_user)
