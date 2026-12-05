"""FastAPI application entrypoint for SyncSpace."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.invitations import router as invitations_router
from app.api.profiles import router as profiles_router
from app.api.workspaces import router as workspaces_router
from app.core.config import get_settings


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Main API backend for SyncSpace.",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    application.include_router(health_router)
    application.include_router(profiles_router)
    application.include_router(workspaces_router)
    application.include_router(invitations_router)
    return application


app = create_app()
