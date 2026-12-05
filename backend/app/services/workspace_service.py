"""Domain service for workspace management, roles, and invitations."""

from typing import Any

from fastapi import HTTPException, status

from app.core.supabase import AuthenticatedUser
from app.schemas.workspace import (
    AssignableRole,
    InvitationCreateRequest,
    InvitationResponse,
    WorkspaceCreateRequest,
    WorkspaceMemberResponse,
    WorkspaceResponse,
    WorkspaceRole,
    WorkspaceUpdateRequest,
)
from app.services.profile_service import ProfileService
from app.services.repository import DataRepository


class WorkspaceService:
    """Enforces workspace membership, role permissions, and invitation flows."""

    def __init__(self, repo: DataRepository) -> None:
        self._repo = repo
        self._profiles = ProfileService(repo)

    def _get_workspace_or_404(self, workspace_id: str) -> dict[str, Any]:
        workspace = self._repo.get_workspace(workspace_id)
        if workspace is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Workspace not found.",
            )
        return workspace

    def _require_member(
        self, workspace_id: str, user_id: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        workspace = self._get_workspace_or_404(workspace_id)
        member = self._repo.get_member(workspace_id, user_id)
        if member is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You are not a member of this workspace.",
            )
        return workspace, member

    def _require_role(
        self,
        workspace_id: str,
        user_id: str,
        allowed_roles: set[WorkspaceRole],
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        workspace, member = self._require_member(workspace_id, user_id)
        if member["role"] not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient workspace permissions for this action.",
            )
        return workspace, member

    # --- Workspaces ---
    def list_workspaces(self, user: AuthenticatedUser) -> list[WorkspaceResponse]:
        rows = self._repo.list_workspaces_for_user(user.id)
        return [WorkspaceResponse(**row) for row in rows]

    def create_workspace(
        self, user: AuthenticatedUser, payload: WorkspaceCreateRequest
    ) -> WorkspaceResponse:
        # Guarantee owner has a profile row before creating workspace
        self._profiles.get_or_create_profile(user)
        workspace = self._repo.create_workspace(payload.name, user.id)
        self._repo.add_member(workspace["id"], user.id, "owner")
        return WorkspaceResponse(**workspace, role="owner")

    def get_workspace(self, workspace_id: str, user: AuthenticatedUser) -> WorkspaceResponse:
        workspace, member = self._require_member(workspace_id, user.id)
        return WorkspaceResponse(**workspace, role=member["role"])

    def rename_workspace(
        self,
        workspace_id: str,
        user: AuthenticatedUser,
        payload: WorkspaceUpdateRequest,
    ) -> WorkspaceResponse:
        _, member = self._require_role(workspace_id, user.id, {"owner", "admin"})
        updated = self._repo.update_workspace(workspace_id, {"name": payload.name})
        return WorkspaceResponse(**updated, role=member["role"])

    def delete_workspace(self, workspace_id: str, user: AuthenticatedUser) -> None:
        self._require_role(workspace_id, user.id, {"owner"})
        self._repo.delete_workspace(workspace_id)

    # --- Members & Roles ---
    def list_members(
        self, workspace_id: str, user: AuthenticatedUser
    ) -> list[WorkspaceMemberResponse]:
        self._require_member(workspace_id, user.id)
        members = self._repo.list_members(workspace_id)
        return [WorkspaceMemberResponse(**m) for m in members]

    def update_member_role(
        self,
        workspace_id: str,
        actor: AuthenticatedUser,
        target_user_id: str,
        new_role: AssignableRole,
    ) -> WorkspaceMemberResponse:
        self._require_role(workspace_id, actor.id, {"owner"})
        target_member = self._repo.get_member(workspace_id, target_user_id)
        if target_member is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target user is not a member of this workspace.",
            )
        if target_member["role"] == "owner":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Workspace owner role cannot be changed.",
            )
        self._repo.update_member_role(workspace_id, target_user_id, new_role)
        # Fetch full member view with profile fields
        for member in self._repo.list_members(workspace_id):
            if member["user_id"] == target_user_id:
                return WorkspaceMemberResponse(**member)
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Member not found.")

    def remove_member(
        self,
        workspace_id: str,
        actor: AuthenticatedUser,
        target_user_id: str,
    ) -> None:
        _, actor_member = self._require_member(workspace_id, actor.id)
        target_member = self._repo.get_member(workspace_id, target_user_id)
        if target_member is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Target user is not a member of this workspace.",
            )
        if target_member["role"] == "owner":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Workspace owner cannot be removed. Delete the workspace instead.",
            )

        is_self = actor.id == target_user_id
        actor_role = actor_member["role"]
        target_role = target_member["role"]

        if not is_self:
            if actor_role == "member":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Members cannot remove other members.",
                )
            if actor_role == "admin" and target_role != "member":
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail="Admins can only remove regular members.",
                )

        self._repo.remove_member(workspace_id, target_user_id)

    # --- Invitations ---
    def create_invitation(
        self,
        workspace_id: str,
        actor: AuthenticatedUser,
        payload: InvitationCreateRequest,
    ) -> InvitationResponse:
        workspace, _ = self._require_role(workspace_id, actor.id, {"owner", "admin"})

        if payload.email.lower() == actor.email.lower():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="You cannot invite yourself to a workspace.",
            )

        existing = self._repo.find_pending_invitation(workspace_id, payload.email)
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A pending invitation already exists for this email.",
            )

        inv = self._repo.create_invitation(
            workspace_id=workspace_id,
            invited_by=actor.id,
            invitee_email=payload.email,
            role=payload.role,
        )
        inv.setdefault("workspace_name", workspace["name"])
        return InvitationResponse(**inv)

    def list_workspace_invitations(
        self, workspace_id: str, actor: AuthenticatedUser
    ) -> list[InvitationResponse]:
        workspace, _ = self._require_role(workspace_id, actor.id, {"owner", "admin"})
        rows = self._repo.list_workspace_invitations(workspace_id)
        return [
            InvitationResponse(**{**row, "workspace_name": workspace["name"]})
            for row in rows
        ]

    def list_my_invitations(self, user: AuthenticatedUser) -> list[InvitationResponse]:
        rows = self._repo.list_invitations_for_email(user.email)
        return [InvitationResponse(**row) for row in rows]

    def _get_invite_for_recipient(
        self, invitation_id: str, user: AuthenticatedUser
    ) -> dict[str, Any]:
        invitation = self._repo.get_invitation(invitation_id)
        if invitation is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation not found.",
            )
        if invitation["invitee_email"].lower() != user.email.lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This invitation belongs to a different email address.",
            )
        if invitation["status"] != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invitation has already been {invitation['status']}.",
            )
        return invitation

    def accept_invitation(
        self, invitation_id: str, user: AuthenticatedUser
    ) -> InvitationResponse:
        invitation = self._get_invite_for_recipient(invitation_id, user)
        self._profiles.get_or_create_profile(user)

        existing_member = self._repo.get_member(invitation["workspace_id"], user.id)
        if existing_member is None:
            self._repo.add_member(
                invitation["workspace_id"],
                user.id,
                invitation["role"],
            )

        updated = self._repo.update_invitation_status(invitation_id, "accepted")
        return InvitationResponse(**updated)

    def decline_invitation(
        self, invitation_id: str, user: AuthenticatedUser
    ) -> InvitationResponse:
        self._get_invite_for_recipient(invitation_id, user)
        updated = self._repo.update_invitation_status(invitation_id, "declined")
        return InvitationResponse(**updated)

    def revoke_invitation(
        self, workspace_id: str, invitation_id: str, actor: AuthenticatedUser
    ) -> InvitationResponse:
        self._require_role(workspace_id, actor.id, {"owner", "admin"})
        invitation = self._repo.get_invitation(invitation_id)
        if invitation is None or invitation["workspace_id"] != workspace_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Invitation not found in this workspace.",
            )
        if invitation["status"] != "pending":
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Only pending invitations can be revoked.",
            )
        updated = self._repo.update_invitation_status(invitation_id, "revoked")
        return InvitationResponse(**updated)
