"""API endpoints for authenticated user profiles."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.deps import get_repository
from app.core.supabase import AuthenticatedUser, get_current_user
from app.schemas.profile import ProfileResponse, ProfileUpdateRequest
from app.services.profile_service import ProfileService
from app.services.repository import DataRepository

router = APIRouter(prefix="/api/profiles", tags=["profiles"])


def get_profile_service(
    repo: Annotated[DataRepository, Depends(get_repository)],
) -> ProfileService:
    return ProfileService(repo)


@router.get("/me", response_model=ProfileResponse)
def read_my_profile(
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[ProfileService, Depends(get_profile_service)],
) -> ProfileResponse:
    """Fetch (or auto-provision) the authenticated user's profile."""
    return service.get_or_create_profile(current_user)


@router.patch("/me", response_model=ProfileResponse)
def update_my_profile(
    payload: ProfileUpdateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[ProfileService, Depends(get_profile_service)],
) -> ProfileResponse:
    """Update username and/or avatar URL for the authenticated user."""
    return service.update_profile(current_user, payload)
