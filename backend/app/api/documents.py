"""API endpoints for workspace code documents, rich-text notes, and Hocuspocus auth."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_notification_service, get_repository
from app.core.supabase import AuthenticatedUser, get_current_user
from app.schemas.document import (
    DocumentCollabAccessResponse,
    DocumentCreateRequest,
    DocumentResponse,
    DocumentType,
    DocumentUpdateRequest,
    NoteCreateRequest,
)
from app.services.document_service import DocumentService
from app.services.notification_service import NotificationService
from app.services.repository import DataRepository

router = APIRouter(tags=["documents"])


def get_document_service(
    repo: Annotated[DataRepository, Depends(get_repository)],
) -> DocumentService:
    return DocumentService(repo)


# ---------------------------------------------------------------------------
# Code Documents & Unified Documents
# ---------------------------------------------------------------------------
@router.get(
    "/api/workspaces/{workspace_id}/documents",
    response_model=list[DocumentResponse],
)
def list_workspace_documents(
    workspace_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
    doc_type: DocumentType | None = None,
) -> list[DocumentResponse]:
    """List collaborative documents (optionally filtered by doc_type) in a workspace."""
    return service.list_documents(str(workspace_id), current_user, doc_type=doc_type)


@router.post(
    "/api/workspaces/{workspace_id}/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_workspace_document(
    workspace_id: UUID,
    payload: DocumentCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
    notifications: Annotated[NotificationService, Depends(get_notification_service)],
) -> DocumentResponse:
    """Create a new collaborative document or note inside a workspace."""
    doc = service.create_document(str(workspace_id), current_user, payload)
    label = "note" if doc.doc_type == "note" else "code document"
    segment = "notes" if doc.doc_type == "note" else "documents"
    await notifications.notify_workspace_members(
        workspace_id=str(workspace_id),
        actor_id=current_user.id,
        notification_type="workspace_activity",
        title=f"New {label}: {doc.title}",
        body=f"{doc.created_by_username or 'A member'} created {doc.title}.",
        metadata={
            "document_id": str(doc.id),
            "workspace_id": str(workspace_id),
            "path": f"/workspaces/{workspace_id}/{segment}/{doc.id}",
        },
    )
    return doc


@router.get(
    "/api/workspaces/{workspace_id}/documents/{document_id}",
    response_model=DocumentResponse,
)
def get_workspace_document(
    workspace_id: UUID,
    document_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentResponse:
    """Fetch metadata for a specific workspace document."""
    return service.get_document(str(workspace_id), str(document_id), current_user)


@router.patch(
    "/api/workspaces/{workspace_id}/documents/{document_id}",
    response_model=DocumentResponse,
)
def update_workspace_document(
    workspace_id: UUID,
    document_id: UUID,
    payload: DocumentUpdateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentResponse:
    """Rename or update the language of a workspace document."""
    return service.update_document(
        str(workspace_id), str(document_id), current_user, payload
    )


@router.delete(
    "/api/workspaces/{workspace_id}/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_workspace_document(
    workspace_id: UUID,
    document_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> Response:
    """Delete a workspace document (creator, owner, or admin only)."""
    service.delete_document(str(workspace_id), str(document_id), current_user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Workspace Notes (reusing DocumentService with doc_type="note")
# ---------------------------------------------------------------------------
@router.get(
    "/api/workspaces/{workspace_id}/notes",
    response_model=list[DocumentResponse],
)
def list_workspace_notes(
    workspace_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> list[DocumentResponse]:
    """List collaborative rich-text notes inside a workspace."""
    return service.list_documents(str(workspace_id), current_user, doc_type="note")


@router.post(
    "/api/workspaces/{workspace_id}/notes",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_workspace_note(
    workspace_id: UUID,
    payload: NoteCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
    notifications: Annotated[NotificationService, Depends(get_notification_service)],
) -> DocumentResponse:
    """Create a new collaborative rich-text note inside a workspace."""
    note = service.create_document(
        str(workspace_id),
        current_user,
        DocumentCreateRequest(title=payload.title, language="markdown", doc_type="note"),
    )
    await notifications.notify_workspace_members(
        workspace_id=str(workspace_id),
        actor_id=current_user.id,
        notification_type="workspace_activity",
        title=f"New note: {note.title}",
        body=f"{note.created_by_username or 'A member'} created note {note.title}.",
        metadata={
            "document_id": str(note.id),
            "workspace_id": str(workspace_id),
            "path": f"/workspaces/{workspace_id}/notes/{note.id}",
        },
    )
    return note


@router.get(
    "/api/workspaces/{workspace_id}/notes/{note_id}",
    response_model=DocumentResponse,
)
def get_workspace_note(
    workspace_id: UUID,
    note_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentResponse:
    """Fetch metadata and last activity for a specific workspace note."""
    return service.get_document(
        str(workspace_id),
        str(note_id),
        current_user,
        expected_doc_type="note",
    )


@router.patch(
    "/api/workspaces/{workspace_id}/notes/{note_id}",
    response_model=DocumentResponse,
)
def rename_workspace_note(
    workspace_id: UUID,
    note_id: UUID,
    payload: DocumentUpdateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentResponse:
    """Rename a collaborative note."""
    return service.update_document(
        str(workspace_id),
        str(note_id),
        current_user,
        payload,
        expected_doc_type="note",
    )


@router.delete(
    "/api/workspaces/{workspace_id}/notes/{note_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_workspace_note(
    workspace_id: UUID,
    note_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> Response:
    """Delete a workspace note (creator, owner, or admin only)."""
    service.delete_document(
        str(workspace_id),
        str(note_id),
        current_user,
        expected_doc_type="note",
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------------------------------------------------------------------------
# Unified Hocuspocus Collaboration Authorization
# ---------------------------------------------------------------------------
@router.get(
    "/api/documents/{document_id}/access",
    response_model=DocumentCollabAccessResponse,
)
def verify_document_collaboration_access(
    document_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
    workspace_id: UUID | None = None,
) -> DocumentCollabAccessResponse:
    """Verify whether the authenticated user may edit a code document or note in Hocuspocus."""
    return service.check_collaboration_access(
        str(document_id),
        current_user,
        expected_workspace_id=str(workspace_id) if workspace_id else None,
    )
