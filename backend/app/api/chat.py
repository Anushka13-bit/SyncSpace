"""REST endpoints for workspace chat history and send fallback."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Request, status

from app.api.deps import get_notification_service, get_repository
from app.core.supabase import AuthenticatedUser, get_current_user
from app.schemas.chat import ChatMessageCreateRequest, ChatMessageResponse
from app.services.chat_hub import ChatHub
from app.services.chat_service import ChatService
from app.services.notification_service import NotificationService
from app.services.repository import DataRepository

router = APIRouter(prefix="/api/workspaces", tags=["chat"])


def get_chat_service(
    repo: Annotated[DataRepository, Depends(get_repository)],
) -> ChatService:
    return ChatService(repo)


def get_chat_hub(request: Request) -> ChatHub:
    return request.app.state.chat_hub


@router.get("/{workspace_id}/messages", response_model=list[ChatMessageResponse])
def list_chat_messages(
    workspace_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    after_id: UUID | None = None,
    before_id: UUID | None = None,
) -> list[ChatMessageResponse]:
    """Load previous messages for a workspace the user belongs to."""
    return service.list_messages(
        str(workspace_id),
        current_user,
        limit=limit,
        after_id=str(after_id) if after_id else None,
        before_id=str(before_id) if before_id else None,
    )


@router.post(
    "/{workspace_id}/messages",
    response_model=ChatMessageResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_chat_message(
    workspace_id: UUID,
    payload: ChatMessageCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[ChatService, Depends(get_chat_service)],
    hub: Annotated[ChatHub, Depends(get_chat_hub)],
    notifications: Annotated[NotificationService, Depends(get_notification_service)],
) -> ChatMessageResponse:
    """Persist a chat message and fan it out over Redis Pub/Sub.

    Used as a fallback when the WebSocket is temporarily disconnected.
    Duplicate `client_message_id` values return the original message.
    """
    message, is_new = service.send_message_with_status(str(workspace_id), current_user, payload)
    if is_new:
        await hub.publish(
            str(workspace_id),
            {"type": "chat.message", "message": message.model_dump(mode="json")},
        )
        await notifications.notify_workspace_members(
            workspace_id=str(workspace_id),
            actor_id=current_user.id,
            notification_type="workspace_message",
            title=f"New message from {message.sender_name}",
            body=message.content[:140],
            metadata={
                "message_id": str(message.id),
                "workspace_id": str(workspace_id),
                "path": f"/workspaces/{workspace_id}",
            },
        )
    return message
