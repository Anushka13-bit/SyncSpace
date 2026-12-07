"""FastAPI application entrypoint for SyncSpace."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.chat import router as chat_router
from app.api.documents import router as documents_router
from app.api.health import router as health_router
from app.api.invitations import router as invitations_router
from app.api.notifications import router as notifications_router
from app.api.presence import router as presence_router
from app.api.profiles import router as profiles_router
from app.api.tasks import router as tasks_router
from app.api.workspaces import router as workspaces_router
from app.api.ws_chat import router as chat_ws_router
from app.core.config import get_settings
from app.core.pubsub import create_bus
from app.services.chat_hub import ChatHub
from app.services.notification_hub import NotificationHub
from app.services.presence_hub import PresenceHub
from app.services.presence_service import PresenceService, create_presence_store


@asynccontextmanager
async def lifespan(application: FastAPI):
    """Connect chat, notification, and presence hubs to Redis Pub/Sub."""
    settings = get_settings()
    bus = await create_bus(settings.redis_url)
    presence_store = await create_presence_store(settings.redis_url)
    presence_service = PresenceService(
        presence_store, ttl_seconds=settings.presence_ttl_seconds
    )
    chat_hub = ChatHub(bus)
    notification_hub = NotificationHub(bus)
    presence_hub = PresenceHub(bus)
    await chat_hub.start()
    await notification_hub.start()
    await presence_hub.start()
    application.state.chat_hub = chat_hub
    application.state.notification_hub = notification_hub
    application.state.presence_hub = presence_hub
    application.state.presence_service = presence_service
    application.state.presence_store = presence_store
    application.state.chat_bus = bus
    try:
        yield
    finally:
        await chat_hub.close()
        await notification_hub.close()
        await presence_hub.close()
        close_store = getattr(presence_store, "close", None)
        if close_store is not None:
            await close_store()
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
    application.include_router(tasks_router)
    application.include_router(notifications_router)
    application.include_router(presence_router)
    return application


app = create_app()
