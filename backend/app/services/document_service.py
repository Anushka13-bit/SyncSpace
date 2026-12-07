"""Domain service for workspace code documents and collaboration access checks."""

from typing import Any

from fastapi import HTTPException, status

from app.core.supabase import AuthenticatedUser
from app.schemas.document import (
    DocumentCollabAccessResponse,
    DocumentCreateRequest,
    DocumentResponse,
    DocumentUpdateRequest,
)
from app.services.profile_service import ProfileService
from app.services.repository import DataRepository
from app.services.workspace_service import WorkspaceService


class DocumentService:
    """Manages collaborative document metadata and permission enforcement."""

    def __init__(self, repo: DataRepository) -> None:
        self._repo = repo
        self._workspaces = WorkspaceService(repo)
        self._profiles = ProfileService(repo)

    def _get_document_or_404(
        self, document_id: str, expected_workspace_id: str | None = None
    ) -> dict[str, Any]:
        doc = self._repo.get_document(document_id)
        if doc is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found.",
            )
        if expected_workspace_id is not None and str(doc["workspace_id"]) != expected_workspace_id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Document not found in this workspace.",
            )
        return doc

    def list_documents(
        self, workspace_id: str, user: AuthenticatedUser
    ) -> list[DocumentResponse]:
        self._workspaces._require_member(workspace_id, user.id)
        rows = self._repo.list_documents(workspace_id)
        return [DocumentResponse(**row) for row in rows]

    def create_document(
        self,
        workspace_id: str,
        user: AuthenticatedUser,
        payload: DocumentCreateRequest,
    ) -> DocumentResponse:
        self._workspaces._require_member(workspace_id, user.id)
        self._profiles.get_or_create_profile(user)
        created = self._repo.create_document(
            workspace_id=workspace_id,
            title=payload.title,
            language=payload.language,
            created_by=user.id,
        )
        return DocumentResponse(**created)

    def get_document(
        self, workspace_id: str, document_id: str, user: AuthenticatedUser
    ) -> DocumentResponse:
        self._workspaces._require_member(workspace_id, user.id)
        doc = self._get_document_or_404(document_id, workspace_id)
        return DocumentResponse(**doc)

    def update_document(
        self,
        workspace_id: str,
        document_id: str,
        user: AuthenticatedUser,
        payload: DocumentUpdateRequest,
    ) -> DocumentResponse:
        self._workspaces._require_member(workspace_id, user.id)
        self._get_document_or_404(document_id, workspace_id)

        updates: dict[str, Any] = {}
        if payload.title is not None:
            updates["title"] = payload.title
        if payload.language is not None:
            updates["language"] = payload.language

        if not updates:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No document fields provided to update.",
            )

        updated = self._repo.update_document(document_id, updates)
        return DocumentResponse(**updated)

    def delete_document(
        self, workspace_id: str, document_id: str, user: AuthenticatedUser
    ) -> None:
        _, member = self._workspaces._require_member(workspace_id, user.id)
        doc = self._get_document_or_404(document_id, workspace_id)

        if doc["created_by"] != user.id and member["role"] not in {"owner", "admin"}:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Only document creators, workspace owners, or admins can delete documents.",
            )

        self._repo.delete_document(document_id)

    def check_collaboration_access(
        self,
        document_id: str,
        user: AuthenticatedUser,
        expected_workspace_id: str | None = None,
    ) -> DocumentCollabAccessResponse:
        """Verify workspace membership & document ownership for Hocuspocus handshake."""
        doc = self._get_document_or_404(document_id, expected_workspace_id)
        workspace_id = str(doc["workspace_id"])
        _, member = self._workspaces._require_member(workspace_id, user.id)
        profile = self._profiles.get_or_create_profile(user)

        return DocumentCollabAccessResponse(
            user_id=user.id,
            username=profile.username,
            avatar_url=profile.avatar_url,
            workspace_id=workspace_id,
            document_id=str(doc["id"]),
            role=member["role"],
            can_edit=True,
        )
