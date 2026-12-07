"""Pydantic schemas for workspace collaborative code documents."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator

from app.schemas.workspace import WorkspaceRole

DocumentLanguage = Literal[
    "typescript",
    "javascript",
    "python",
    "json",
    "html",
    "css",
    "markdown",
    "plaintext",
]


def _validate_document_title(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Document title cannot be empty.")
    if len(cleaned) > 120:
        raise ValueError("Document title must be 120 characters or fewer.")
    return cleaned


class DocumentCreateRequest(BaseModel):
    """Payload for creating a collaborative code document in a workspace."""

    title: str = Field(min_length=1, max_length=120)
    language: DocumentLanguage = "typescript"

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        return _validate_document_title(value)


class DocumentUpdateRequest(BaseModel):
    """Payload for renaming or changing the language of a document."""

    title: str | None = Field(default=None, min_length=1, max_length=120)
    language: DocumentLanguage | None = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_document_title(value)


class DocumentResponse(BaseModel):
    """Workspace document metadata returned by REST endpoints."""

    id: UUID
    workspace_id: UUID
    title: str
    language: DocumentLanguage
    created_by: UUID
    created_at: datetime
    updated_at: datetime


class DocumentCollabAccessResponse(BaseModel):
    """Authorization context returned to Hocuspocus during WebSocket handshake."""

    user_id: str
    username: str
    avatar_url: str | None = None
    workspace_id: str
    document_id: str
    role: WorkspaceRole
    can_edit: bool = True
