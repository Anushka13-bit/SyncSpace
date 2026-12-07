"""FastAPI application entrypoint for SyncSpace."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.chat import router as chat_router
from app.api.documents import router as documents_router
from app.api.health import router as health_router
from app.api.invitations import router as invitations_router
from app.api.profiles import router as profiles_router
from app.api.workspaces import router as workspaces_router
from app.api.ws_chat import router as chat_ws_router
from app.core.config import get_settings
from app.core.pubsub import create_bus
from app.services.chat_hub import ChatHub


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Connect the chat hub to Redis Pub/Sub (or an in-process fallback)."""
    settings = get_settings()
    bus = await create_bus(settings.redis_url)
    hub = ChatHub(bus)
    await hub.start()
    application.state.chat_hub = hub
    application.state.chat_bus = bus
    try:
        yield
    finally:
        await hub.close()
        await bus.close()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        version="0.3.0",
        description="Main API backend for SyncSpace.",
        lifespan=lifespan,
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
    application.include_router(chat_router)
    application.include_router(chat_ws_router)
    application.include_router(documents_router)
    return application


app = create_app()
