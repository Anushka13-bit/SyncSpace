"""Pydantic schemas for user profiles."""

import re
from datetime import datetime
from pydantic import BaseModel, Field, field_validator

USERNAME_PATTERN = re.compile(r"^[a-zA-Z0-9_-]{3,30}$")


class ProfileUpdateRequest(BaseModel):
    """Validated payload for updating the authenticated user's profile."""

    username: str | None = Field(default=None, min_length=3, max_length=30)
    avatar_url: str | None = Field(default=None, max_length=500)

    @field_validator("username")
    @classmethod
    def validate_username(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not USERNAME_PATTERN.match(cleaned):
            raise ValueError(
                "Username must be 3-30 characters and contain only letters, numbers, underscores, or hyphens."
            )
        return cleaned

    @field_validator("avatar_url")
    @classmethod
    def validate_avatar_url(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if cleaned == "":
            return None
        if not (cleaned.startswith("https://") or cleaned.startswith("http://")):
            raise ValueError("Avatar URL must start with http:// or https://.")
        return cleaned


class ProfileResponse(BaseModel):
    """Public/authenticated profile representation."""

    id: str
    email: str | None = None
    username: str
    avatar_url: str | None = None
    created_at: datetime | str
    updated_at: datetime | str
