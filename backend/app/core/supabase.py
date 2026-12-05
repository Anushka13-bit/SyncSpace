"""Supabase authentication verification and server-side client management."""

from dataclasses import dataclass
from functools import lru_cache
from typing import Annotated

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from supabase import Client, create_client

from app.core.config import Settings, get_settings

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class AuthenticatedUser:
    """Verified user identity extracted from a Supabase Auth JWT."""

    id: str
    email: str


@lru_cache
def _create_cached_supabase_client(url: str, key: str) -> Client:
    """Create and cache a Supabase client for the given URL and key."""
    return create_client(url, key)


def get_supabase_admin(
    settings: Annotated[Settings, Depends(get_settings)],
) -> Client:
    """Return a server-side Supabase client authenticated with the service-role key.

    Never expose this client or its key to the frontend.
    """
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase server configuration is incomplete.",
        )
    if (
        "your-project-ref" in settings.supabase_url
        or "your-supabase-service-role-key" in settings.supabase_service_role_key
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase credentials are still set to placeholder values.",
        )
    return _create_cached_supabase_client(
        settings.supabase_url,
        settings.supabase_service_role_key,
    )


def verify_supabase_token(token: str, supabase: Client) -> AuthenticatedUser:
    """Validate a Supabase JWT via Supabase Auth and return the verified user."""
    try:
        response = supabase.auth.get_user(token)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc

    user = getattr(response, "user", None)
    if user is None or not getattr(user, "id", None) or not getattr(user, "email", None):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Unable to verify user identity from token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return AuthenticatedUser(id=str(user.id), email=str(user.email))


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    supabase: Annotated[Client, Depends(get_supabase_admin)],
) -> AuthenticatedUser:
    """FastAPI dependency that enforces a valid Supabase Bearer token."""
    if credentials is None or credentials.scheme.lower() != "bearer" or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authentication credentials.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return verify_supabase_token(credentials.credentials, supabase)
