"""Tests for workspace code documents CRUD and Hocuspocus access verification."""

from fastapi.testclient import TestClient

from tests.conftest import InMemoryRepository, USERS
from tests.test_workspaces import _seed_workspace_with_roles


def test_document_crud_lifecycle_and_permissions(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    # Owner creates a TypeScript document
    create_res = client.post(
        f"/api/workspaces/{ws_id}/documents",
        json={"title": "  server.ts  ", "language": "typescript"},
    )
    assert create_res.status_code == 201
    doc = create_res.json()
    assert doc["title"] == "server.ts"
    assert doc["language"] == "typescript"

    # Member can list, view, and rename documents in their workspace
    active_user_holder["user"] = USERS["member"]
    list_res = client.get(f"/api/workspaces/{ws_id}/documents")
    assert list_res.status_code == 200
    assert len(list_res.json()) == 1

    rename_res = client.patch(
        f"/api/workspaces/{ws_id}/documents/{doc['id']}",
        json={"title": "main.py", "language": "python"},
    )
    assert rename_res.status_code == 200
    assert rename_res.json()["title"] == "main.py"
    assert rename_res.json()["language"] == "python"

    # Regular member cannot delete a document created by owner
    assert (
        client.delete(f"/api/workspaces/{ws_id}/documents/{doc['id']}").status_code == 403
    )

    # Admin can delete
    active_user_holder["user"] = USERS["admin"]
    assert (
        client.delete(f"/api/workspaces/{ws_id}/documents/{doc['id']}").status_code == 204
    )
    assert (
        client.get(f"/api/workspaces/{ws_id}/documents/{doc['id']}").status_code == 404
    )


def test_document_access_and_collab_authorization_check(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)
    other_ws_id = client.post("/api/workspaces", json={"name": "Private WS"}).json()["id"]

    doc = client.post(
        f"/api/workspaces/{ws_id}/documents",
        json={"title": "index.tsx", "language": "typescript"},
    ).json()

    # Member gets collaboration access context
    active_user_holder["user"] = USERS["member"]
    access_res = client.get(
        f"/api/documents/{doc['id']}/access",
        params={"workspace_id": ws_id},
    )
    assert access_res.status_code == 200
    access = access_res.json()
    assert access["user_id"] == USERS["member"].id
    assert access["username"] == "member_user"
    assert access["workspace_id"] == ws_id
    assert access["document_id"] == doc["id"]
    assert access["can_edit"] is True

    # Mismatched workspace_id fails with 404
    assert (
        client.get(
            f"/api/documents/{doc['id']}/access",
            params={"workspace_id": other_ws_id},
        ).status_code
        == 404
    )

    # Outsider is rejected with 403 on both workspace routes and collab access check
    active_user_holder["user"] = USERS["outsider"]
    assert client.get(f"/api/workspaces/{ws_id}/documents").status_code == 403
    assert client.get(f"/api/documents/{doc['id']}/access").status_code == 403


def test_document_input_validation(client: TestClient, repo: InMemoryRepository) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    assert (
        client.post(
            f"/api/workspaces/{ws_id}/documents",
            json={"title": "   ", "language": "typescript"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/workspaces/{ws_id}/documents",
            json={"title": "app.rb", "language": "ruby"},
        ).status_code
        == 422
    )
