"""Domain service for workspace chat history and message persistence."""

from uuid import UUID

from fastapi import HTTPException, status

from app.core.supabase import AuthenticatedUser
from app.schemas.chat import ChatMessageCreateRequest, ChatMessageResponse
from app.services.profile_service import ProfileService
from app.services.repository import DataRepository
from app.services.workspace_service import WorkspaceService


class ChatService:
    """Enforces membership and persists workspace chat messages."""

    def __init__(self, repo: DataRepository) -> None:
        self._repo = repo
        self._workspaces = WorkspaceService(repo)
        self._profiles = ProfileService(repo)

    def list_messages(
        self,
        workspace_id: str,
        user: AuthenticatedUser,
        *,
        limit: int = 50,
        after_id: str | None = None,
        before_id: str | None = None,
    ) -> list[ChatMessageResponse]:
        self._workspaces._require_member(workspace_id, user.id)
        clamped = max(1, min(limit, 200))
        rows = self._repo.list_chat_messages(
            workspace_id,
            limit=clamped,
            after_id=after_id,
            before_id=before_id,
        )
        return [ChatMessageResponse(**row) for row in rows]

    def send_message_with_status(
        self,
        workspace_id: str,
        user: AuthenticatedUser,
        payload: ChatMessageCreateRequest,
    ) -> tuple[ChatMessageResponse, bool]:
        """Persist a chat message and return `(message, is_new)` for dedup."""
        self._workspaces._require_member(workspace_id, user.id)
        self._profiles.get_or_create_profile(user)

        if payload.client_message_id is not None:
            existing = self._repo.get_chat_message_by_client_id(
                workspace_id,
                user.id,
                str(payload.client_message_id),
            )
            if existing is not None:
                return ChatMessageResponse(**existing), False

        created = self._repo.create_chat_message(
            workspace_id=workspace_id,
            sender_id=user.id,
            content=payload.content,
            client_message_id=str(payload.client_message_id) if payload.client_message_id else None,
        )
        return ChatMessageResponse(**created), True

    def send_message(
        self,
        workspace_id: str,
        user: AuthenticatedUser,
        payload: ChatMessageCreateRequest,
    ) -> ChatMessageResponse:
        message, _ = self.send_message_with_status(workspace_id, user, payload)
        return message

    def catch_up(
        self,
        workspace_id: str,
        user: AuthenticatedUser,
        after_id: UUID | None,
    ) -> list[ChatMessageResponse]:
        """Return messages a reconnecting client may have missed."""
        if after_id is None:
            return self.list_messages(workspace_id, user, limit=50)
        return self.list_messages(workspace_id, user, limit=200, after_id=str(after_id))
