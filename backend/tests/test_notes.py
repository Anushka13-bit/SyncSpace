"""Tests for collaborative workspace notes, permissions, and activity metadata."""

from fastapi.testclient import TestClient

from tests.conftest import InMemoryRepository, USERS
from tests.test_workspaces import _seed_workspace_with_roles


def test_notes_crud_and_type_isolation(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)

    # Create one code doc and one note in the same workspace
    code_doc = client.post(
        f"/api/workspaces/{ws_id}/documents",
        json={"title": "main.ts", "language": "typescript"},
    ).json()
    note_res = client.post(
        f"/api/workspaces/{ws_id}/notes",
        json={"title": "  Architecture Notes  "},
    )
    assert note_res.status_code == 201
    note = note_res.json()
    assert note["title"] == "Architecture Notes"
    assert note["doc_type"] == "note"
    assert note["created_by_username"] == "owner"
    assert note["last_edited_by_username"] == "owner"

    # /notes lists only notes, /documents?doc_type=code lists only code docs
    notes = client.get(f"/api/workspaces/{ws_id}/notes").json()
    assert [n["id"] for n in notes] == [note["id"]]

    code_docs = client.get(
        f"/api/workspaces/{ws_id}/documents", params={"doc_type": "code"}
    ).json()
    assert [d["id"] for d in code_docs] == [code_doc["id"]]

    # Accessing a code doc via /notes/{id} returns 404
    assert client.get(f"/api/workspaces/{ws_id}/notes/{code_doc['id']}").status_code == 404

    # Member can rename note and last_edited_by updates
    active_user_holder["user"] = USERS["member"]
    renamed = client.patch(
        f"/api/workspaces/{ws_id}/notes/{note['id']}",
        json={"title": "Sprint Design Notes"},
    )
    assert renamed.status_code == 200
    assert renamed.json()["title"] == "Sprint Design Notes"
    assert renamed.json()["last_edited_by_username"] == "member_user"

    # Non-creator regular member cannot delete note created by owner
    assert (
        client.delete(f"/api/workspaces/{ws_id}/notes/{note['id']}").status_code == 403
    )

    # Admin can delete note
    active_user_holder["user"] = USERS["admin"]
    assert (
        client.delete(f"/api/workspaces/{ws_id}/notes/{note['id']}").status_code == 204
    )
    assert client.get(f"/api/workspaces/{ws_id}/notes/{note['id']}").status_code == 404


def test_note_collab_access_and_outsider_restriction(
    client: TestClient, repo: InMemoryRepository, active_user_holder: dict
) -> None:
    ws_id = _seed_workspace_with_roles(client, repo)
    note = client.post(
        f"/api/workspaces/{ws_id}/notes",
        json={"title": "Meeting Notes"},
    ).json()

    # Member passes unified Hocuspocus access check with doc_type == "note"
    active_user_holder["user"] = USERS["member"]
    access = client.get(
        f"/api/documents/{note['id']}/access",
        params={"workspace_id": ws_id},
    )
    assert access.status_code == 200
    assert access.json()["doc_type"] == "note"
    assert access.json()["can_edit"] is True

    # Outsider is blocked from notes endpoints and Hocuspocus access check
    active_user_holder["user"] = USERS["outsider"]
    assert client.get(f"/api/workspaces/{ws_id}/notes").status_code == 403
    assert client.post(f"/api/workspaces/{ws_id}/notes", json={"title": "x"}).status_code == 403
    assert client.get(f"/api/documents/{note['id']}/access").status_code == 403
