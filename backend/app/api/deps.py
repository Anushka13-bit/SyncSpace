"""FastAPI dependency providers for repository and domain services."""

from typing import Annotated

from fastapi import Depends
from supabase import Client

from app.core.supabase import get_supabase_admin
from app.services.repository import DataRepository, SupabaseRepository


def get_repository(
    supabase: Annotated[Client, Depends(get_supabase_admin)],
) -> DataRepository:
    """Return a DataRepository backed by the server-side Supabase client."""
    return SupabaseRepository(supabase)
