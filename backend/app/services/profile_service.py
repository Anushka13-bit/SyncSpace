"""Domain service for user profile retrieval and updates."""

import re
from fastapi import HTTPException, status

from app.core.supabase import AuthenticatedUser
from app.schemas.profile import ProfileResponse, ProfileUpdateRequest
from app.services.repository import DataRepository


def _derive_username(email: str, user_id: str) -> str:
    """Build a valid default username from an email address and user ID."""
    local_part = email.split("@", 1)[0]
    sanitized = re.sub(r"[^a-zA-Z0-9_-]", "_", local_part)[:22]
    if len(sanitized) < 3:
        sanitized = f"user_{user_id.replace('-', '')[:6]}"
    return sanitized


class ProfileService:
    """Manages authenticated user profile operations."""

    def __init__(self, repo: DataRepository) -> None:
        self._repo = repo

    def get_or_create_profile(self, user: AuthenticatedUser) -> ProfileResponse:
        """Return the user's profile, provisioning one if missing."""
        profile = self._repo.get_profile(user.id)
        if profile is None:
            candidate = _derive_username(user.email, user.id)
            if self._repo.get_profile_by_username(candidate) is not None:
                candidate = f"{candidate[:22]}_{user.id.replace('-', '')[:6]}"
            profile = self._repo.create_profile(user.id, candidate)

        return ProfileResponse(**profile, email=user.email)

    def update_profile(
        self, user: AuthenticatedUser, payload: ProfileUpdateRequest
    ) -> ProfileResponse:
        """Update username and/or avatar_url for the authenticated user."""
        self.get_or_create_profile(user)

        updates: dict[str, str | None] = {}
        if payload.username is not None:
            existing = self._repo.get_profile_by_username(payload.username)
            if existing is not None and existing["id"] != user.id:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="That username is already taken.",
                )
            updates["username"] = payload.username

        if "avatar_url" in payload.model_fields_set:
            updates["avatar_url"] = payload.avatar_url

        if not updates:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No profile fields provided to update.",
            )

        updated = self._repo.update_profile(user.id, updates)
        return ProfileResponse(**updated, email=user.email)
