"""Pydantic schemas for workspaces, members, roles, and invitations."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

WorkspaceRole = Literal["owner", "admin", "member"]
AssignableRole = Literal["admin", "member"]
InvitationStatus = Literal["pending", "accepted", "declined", "revoked"]


def _validate_workspace_name(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Workspace name cannot be empty.")
    if len(cleaned) > 100:
        raise ValueError("Workspace name must be 100 characters or fewer.")
    return cleaned


class WorkspaceCreateRequest(BaseModel):
    """Validated payload for creating a workspace."""

    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _validate_workspace_name(value)


class WorkspaceUpdateRequest(BaseModel):
    """Validated payload for renaming a workspace."""

    name: str = Field(min_length=1, max_length=100)

    @field_validator("name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        return _validate_workspace_name(value)


class WorkspaceResponse(BaseModel):
    """Workspace representation including the requesting user's role."""

    id: str
    name: str
    owner_id: str
    role: WorkspaceRole
    created_at: datetime | str
    updated_at: datetime | str


class WorkspaceMemberResponse(BaseModel):
    """Workspace member with profile details."""

    id: str
    workspace_id: str
    user_id: str
    role: WorkspaceRole
    joined_at: datetime | str
    username: str
    avatar_url: str | None = None


class MemberRoleUpdateRequest(BaseModel):
    """Validated payload for updating a member's role."""

    role: AssignableRole


class InvitationCreateRequest(BaseModel):
    """Validated payload for inviting a user to a workspace by email."""

    email: EmailStr
    role: AssignableRole = "member"

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class InvitationResponse(BaseModel):
    """Workspace invitation representation."""

    id: str
    workspace_id: str
    workspace_name: str | None = None
    invited_by: str
    invitee_email: str
    role: AssignableRole
    status: InvitationStatus
    created_at: datetime | str
    updated_at: datetime | str
