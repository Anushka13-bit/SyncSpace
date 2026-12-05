"""Pydantic schemas for workspace chat messages."""

from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field, field_validator


def _validate_chat_content(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Message cannot be empty.")
    if len(cleaned) > 4000:
        raise ValueError("Message must be 4000 characters or fewer.")
    return cleaned


class ChatMessageResponse(BaseModel):
    """A persisted workspace chat message with sender display fields."""

    id: UUID
    workspace_id: UUID
    sender_id: UUID
    sender_name: str
    client_message_id: UUID | None = None
    content: str
    created_at: datetime


class ChatMessageCreateRequest(BaseModel):
    """Payload for sending a chat message over REST or WebSocket."""

    content: str = Field(min_length=1, max_length=4000)
    client_message_id: UUID | None = None

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        return _validate_chat_content(value)


class ChatWsSendRequest(BaseModel):
    """Inbound WebSocket send frame."""

    type: str = "chat.send"
    content: str = Field(min_length=1, max_length=4000)
    client_message_id: UUID | None = None

    @field_validator("content")
    @classmethod
    def validate_content(cls, value: str) -> str:
        return _validate_chat_content(value)
