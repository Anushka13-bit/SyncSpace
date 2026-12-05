"""Pydantic schemas for workspace presence."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


class PresenceSessionView(BaseModel):
    """A single browser/tab session in a workspace."""

    session_id: str
    user_id: UUID
    username: str
    avatar_url: str | None = None
    document_id: str | None = None
    document_title: str | None = None
    connected_at: datetime
    last_seen_at: datetime


class PresenceMemberView(BaseModel):
    """Aggregated online user. Online if at least one session is alive."""

    user_id: UUID
    username: str
    avatar_url: str | None = None
    session_count: int
    sessions: list[PresenceSessionView]
    document_id: str | None = None
    document_title: str | None = None
    last_seen_at: datetime


class PresenceSnapshotResponse(BaseModel):
    workspace_id: UUID
    members: list[PresenceMemberView]


class PresenceSetDocumentRequest(BaseModel):
    type: Literal["presence.set_document"] = "presence.set_document"
    document_id: str | None = Field(default=None, max_length=200)
    document_title: str | None = Field(default=None, max_length=200)

    @field_validator("document_id", "document_title")
    @classmethod
    def empty_to_none(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None
