"""API endpoints for workspace code documents and collaboration authorization."""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response, status

from app.api.deps import get_repository
from app.core.supabase import AuthenticatedUser, get_current_user
from app.schemas.document import (
    DocumentCollabAccessResponse,
    DocumentCreateRequest,
    DocumentResponse,
    DocumentUpdateRequest,
)
from app.services.document_service import DocumentService
from app.services.repository import DataRepository

router = APIRouter(tags=["documents"])


def get_document_service(
    repo: Annotated[DataRepository, Depends(get_repository)],
) -> DocumentService:
    return DocumentService(repo)


@router.get(
    "/api/workspaces/{workspace_id}/documents",
    response_model=list[DocumentResponse],
)
def list_workspace_documents(
    workspace_id: UUID,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> list[DocumentResponse]:
    """List collaborative documents inside a workspace."""
    return service.list_documents(str(workspace_id), current_user)


@router.post(
    "/api/workspaces/{workspace_id}/documents",
    response_model=DocumentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_workspace_document(
    workspace_id: UUID,
    payload: DocumentCreateRequest,
    current_user: Annotated[AuthenticatedUser, Depends(get_current_user)],
    service: Annotated[DocumentService, Depends(get_document_service)],
) -> DocumentResponse:
    """Create a new collaborative code document inside a workspace."""
    return service.create_document(str(workspace_id), current_user, payload)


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
    """Verify whether the authenticated user may edit a document in Hocuspocus."""
    return service.check_collaboration_access(
        str(document_id),
        current_user,
        expected_workspace_id=str(workspace_id) if workspace_id else None,
    )
